"""Кабинет преподавателя (CONTRACT.md §4.4, §11.2–11.5, §11.6). Роль teacher|admin, только свои группы.

CSV — модуль csv (docs.python.org/3/library/csv.html), кодировка utf-8-sig (BOM — Excel узнаёт UTF-8),
разделитель «;», CRLF. Ячейки с = + - @ в начале экранируются апострофом (формулы в Excel).
"""
from __future__ import annotations

import csv
import io
import json
import re
import secrets
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from urllib.parse import quote

from . import bank as bankmod
from . import grading, guard, security, settings
from .auth import (audit, check_new_password, create_student, end_sessions, login_conflict, login_taken, name_part,
                   person_name, user_names, require_group,
                   require_staff, require_student_of_mine, teacher_group_ids, ONLINE_MIN)
from .core import (LOCAL_TZ, ApiError, Raw, Request, bad, check_group_name, check_login, forbidden, id_list, iso,
                   local_str, ms_between, not_found, now, now_dt, opt_str, parse_iso, req_str, search_norm)
from . import flags as flagsmod
from . import checks12, config, locks, photos, timing  # checks12 — раунд B 30.12
from .play import (CROCKFORD, act_code, act_json, exam_result, exam_summary, norm_code,
                   recompute_progress, settle_exams, wo_card)

SORTS = {"name", "group", "progress", "date", "lastLogin"}
FILTERS = {"all", "blocked", "active"}


def _in(ids) -> str:
    return "(" + ",".join("?" * len(ids)) + ")" if ids else "(NULL)"


def _name(u) -> dict:
    return {"last": u["last_name"], "first": u["first_name"], "middle": u["middle_name"]}


def _fio(u) -> str:
    return " ".join(x for x in (u["last_name"], u["first_name"], u["middle_name"]) if x)


def _chapter(req: Request, b):
    cid = req.query.get("chapter") or (b.chapters[0]["id"] if b.chapters else "")
    return b.chapter(cid)


def _group_ids(req: Request) -> list[int]:
    """{groupId} = id или all (все мои группы)."""
    g = req.params.get("groupId", "")
    mine = teacher_group_ids(req.con, req.user)
    if g == "all":
        return mine
    if not g.isdigit():
        raise not_found()
    gid = int(g)
    require_group(req, gid)
    return [gid]


# ---------- область проверки (единый кабинет: глава → работа → задание, период) ----------
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _day(v: str, field: str) -> date:
    if not DATE_RE.match(v):
        raise bad(f"{field} — дата ГГГГ-ММ-ДД", field=field)
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise bad(f"{field} — нет такой даты", field=field)


def _scope(req: Request, b, ch: dict) -> dict:
    """?wo=&task=&from=&to= (CONTRACT §11.7). Период — даты по Москве включительно, по времени ответа."""
    wo = req.query.get("wo") or None
    task = req.query.get("task") or None
    wo_ids = [w["id"] for w in ch["workOrders"]]
    if wo and wo not in wo_ids:
        raise bad("wo — работа выбранной главы", field="wo")
    if task:
        t = b.tasks.get(task)
        if not t or t.get("workOrder") not in wo_ids or (wo and t.get("workOrder") != wo):
            raise bad("task — задание выбранной работы", field="task")
        wo = t["workOrder"]
    f, to = req.query.get("from") or "", req.query.get("to") or ""
    lo = hi = None
    if f:
        d = _day(f, "from")
        lo = iso(datetime(d.year, d.month, d.day, tzinfo=LOCAL_TZ))
    if to:
        d = _day(to, "to") + timedelta(days=1)
        hi = iso(datetime(d.year, d.month, d.day, tzinfo=LOCAL_TZ))
    if lo and hi and lo >= hi:
        raise bad("Период: «с» позже «по»", field="from")
    level = "task" if task else "wo" if wo else "chapter"
    return {"chapter": ch["id"], "wo": wo, "task": task, "from": f or None, "to": to or None,
            "lo": lo, "hi": hi, "level": level}


def _period_sql(sc: dict, col: str = "a.answered_at") -> tuple[str, list]:
    sql, args = "", []
    if sc["lo"]:
        sql += f" AND {col} >= ?"
        args.append(sc["lo"])
    if sc["hi"]:
        sql += f" AND {col} < ?"
        args.append(sc["hi"])
    return sql, args


def _scope_sql(sc: dict) -> tuple[str, list]:
    """Попытки области: глава — все режимы; работа/задание — тренировка этой работы (неархивные прохождения)."""
    sql, args = " AND r.chapter_id = ?", [sc["chapter"]]
    if sc["wo"]:
        sql += " AND r.mode = 'train' AND r.archived = 0 AND r.work_order_id = ?"
        args.append(sc["wo"])
    if sc["task"]:
        sql += " AND a.task_key = ?"
        args.append(sc["task"])
    p, pa = _period_sql(sc)
    return sql + p, args + pa


def _public_scope(sc: dict) -> dict:
    return {k: sc[k] for k in ("chapter", "wo", "task", "from", "to", "level")}


def answer_text(b, t: dict, item: dict, response: dict | None, marks: list | None) -> str:
    """Последний ответ студента словами (для таблицы задания и CSV): что выбрал, без верного ответа."""
    if response is None:
        return ""
    p = item["public"]["payload"]
    opt = lambda lst, i: next((o.get("text", i) for o in (lst or []) if o.get("id") == i), i)
    e = t["engine"]
    if e == "find":
        if not marks:
            return "нет отметок"
        return "; ".join(b.zone_name(item["photo"], m.get("zoneId")) or "?" for m in marks)
    if e == "label":
        n = len(p.get("zones", []))
        return f"подписано {len(response.get('assign') or {})} из {n}"
    if e == "choice":
        return "; ".join(opt(p.get("options"), x) for x in response.get("selected") or []) or "ничего не выбрано"
    if e == "match":
        return "; ".join(f"{opt(p.get('left'), l)} → {opt(p.get('right'), r)}" for l, r in (response.get("pairs") or {}).items())
    if e in ("input", "uart"):
        return str(response.get("value", ""))
    if e == "diag":
        return f"{opt(p.get('causes'), response.get('cause'))} / {opt(p.get('actions'), response.get('action'))}"
    if e in checks12.ENGINES:   # раунд B 30.12: движки работы 1.2
        return checks12.answer_text(e, p, response)
    if e == "pinout":
        if p.get("mode") == "short":
            return "замкнул контакты " + " и ".join(str(x) for x in response.get("pins") or []) if response.get("pins") else "ничего не выбрано"
        a = response.get("assign") or {}
        n = sum(1 for q in (p.get("connector") or {}).get("pins", []) if "given" not in q)
        return f"подписано {len(a)} из {n}: " + "; ".join(f"{k} → {opt(p.get('labels'), v)}" for k, v in sorted(a.items(), key=lambda kv: int(kv[0])))
    return ""


# ---------- группы ----------
def groups(req: Request):
    u = require_staff(req)
    con = req.con
    ids = teacher_group_ids(con, u)
    since = iso(now_dt() - timedelta(minutes=ONLINE_MIN))
    out = []
    for g in con.execute(f"SELECT * FROM study_group WHERE id IN {_in(ids)} ORDER BY name", ids):
        n = con.execute("SELECT COUNT(*), COALESCE(SUM(blocked_at IS NOT NULL), 0) FROM user "
                        "WHERE group_id = ? AND role = 'student' AND deleted_at IS NULL", (g["id"],)).fetchone()
        online = con.execute("SELECT COUNT(DISTINCT s.user_id) FROM session s JOIN user u ON u.id = s.user_id "
                             "WHERE u.group_id = ? AND u.deleted_at IS NULL AND s.last_seen >= ?", (g["id"], since)).fetchone()[0]
        trash = con.execute("SELECT COUNT(*) FROM user WHERE group_id = ? AND role = 'student' AND deleted_at IS NOT NULL",
                            (g["id"],)).fetchone()[0]
        out.append({"id": g["id"], "name": g["name"], "specialty": g["specialty"], "students": n[0],
                    "online": online, "blocked": n[1], "deleted": trash})   # правка 30.12: в корзине
    return 200, {"groups": out}


def group_create(req: Request):
    u = require_staff(req)
    con = req.con
    name = check_group_name(req.json().get("name"))
    if con.execute("SELECT 1 FROM study_group WHERE name = ?", (name,)).fetchone():
        raise ApiError(409, "conflict", f"Группа {name} уже есть. Привязать её к вам может администратор.")
    cur = con.execute("INSERT INTO study_group(name, created_at) VALUES (?, ?)", (name, now()))
    con.execute("INSERT INTO teacher_group(teacher_id, group_id) VALUES (?, ?)", (u["id"], cur.lastrowid))
    audit(con, u["id"], "group_create", f"group:{cur.lastrowid}", {"name": name})
    return 200, {"group": {"id": cur.lastrowid, "name": name}}


# ---------- таблица группы (К2) ----------
def _task_cell(lst: list) -> dict:
    """Ячейка задания (уровень «работа»): попытки тренировки в области; total = число попыток."""
    if not lst:
        return {"status": "not_started", "firstTryPct": None, "correct": 0, "total": 0, "flags": 0,
                "closedAt": None, "attempts": 0, "lastAt": None}
    ok = [a for a in lst if a["result"] == "correct"]
    return {"status": "closed" if ok else "in_progress", "firstTryPct": 100 if lst[0]["result"] == "correct" else 0,
            "correct": len(ok), "total": len(lst), "flags": 0, "closedAt": ok[0]["answered_at"] if ok else None,
            "attempts": len(lst), "lastAt": lst[-1]["answered_at"]}


def _task_stat(con, lst: list) -> dict:
    """Строка уровня «задание»: попыток, верно с первой, последний ответ словами, дата, ссылка на разбор."""
    if not lst:
        return {"attempts": 0, "firstTry": None, "correct": 0, "lastResult": None, "lastAnswer": None, "lastAt": None,
                "lastAttemptId": None, "solvedAt": None, "hintMax": 0}
    last = lst[-1]
    bb = bankmod.by_id(con, last["bank_version_id"])
    t = bb.task(last["task_key"])
    item = bb.item(last["task_key"], last["instance_no"])
    ok = [a for a in lst if a["result"] == "correct"]
    return {"attempts": len(lst), "firstTry": lst[0]["result"] == "correct", "correct": len(ok),
            "lastResult": last["result"],
            "lastAnswer": answer_text(bb, t, item, json.loads(last["response_json"]) if last["response_json"] else None,
                                      json.loads(last["marks_json"]) if last["marks_json"] else None),
            "lastAt": last["answered_at"], "lastAttemptId": last["id"], "solvedAt": ok[0]["answered_at"] if ok else None,
            "hintMax": max(a["hint_level"] or 0 for a in lst)}


def flag_kind(b, kind: str, task_key: str | None) -> str:
    """Вид флага для кабинета: too_fast на распиновке (движок pinout) — отдельный вид too_fast_pin (раунд C, свой цвет)."""
    return flagsmod.view_kind(b, kind, task_key)


def _table_data(req: Request, gids: list[int], ch: dict, ids_filter: list[int] | None = None,
                sc: dict | None = None) -> dict:
    con = req.con
    b = bankmod.current(con)
    sc = sc or {"chapter": ch["id"], "wo": None, "task": None, "from": None, "to": None, "lo": None, "hi": None,
                "level": "chapter"}
    params: list = list(gids)
    sql = (f"SELECT u.*, g.name AS gname FROM user u JOIN study_group g ON g.id = u.group_id "
           f"WHERE u.role = 'student' AND u.deleted_at IS NULL AND u.group_id IN {_in(gids)}")
    if ids_filter is not None:
        sql += f" AND u.id IN {_in(ids_filter)}"
        params += ids_filter
    students = con.execute(sql, params).fetchall()
    uids = [s["id"] for s in students]
    settle_exams(con, uids)  # §13.2: истёкшие аттестации сдаются при любом запросе
    wo_ids = [w["id"] for w in ch["workOrders"]]
    times = work_times(con, uids, ch)
    prog: dict = defaultdict(dict)
    for p in con.execute(f"SELECT * FROM progress WHERE user_id IN {_in(uids)} AND work_order_id IN {_in(wo_ids)}",
                         uids + wo_ids):
        prog[p["user_id"]][p["work_order_id"]] = p
    flags: dict = defaultdict(Counter)
    kinds: dict = defaultdict(Counter)      # раунд C: флаги по видам (свой цвет и буква у каждого вида в кабинете)
    for f in con.execute(f"SELECT f.user_id, f.kind, a.task_key, SUM(f.count) AS n FROM flag f "
                         f"LEFT JOIN attempt a ON a.id = f.attempt_id WHERE f.user_id IN {_in(uids)} "
                         f"GROUP BY f.user_id, f.kind, a.task_key", uids):
        kinds[f["user_id"]][flag_kind(b, f["kind"], f["task_key"])] += f["n"]
    for f in con.execute(f"SELECT f.user_id, r.work_order_id, r.mode, r.chapter_id, SUM(f.count) AS n FROM flag f "
                         f"LEFT JOIN run r ON r.id = f.run_id WHERE f.user_id IN {_in(uids)} "
                         f"GROUP BY f.user_id, r.work_order_id, r.mode, r.chapter_id", uids):
        flags[f["user_id"]]["total"] += f["n"]
        if f["work_order_id"]:
            flags[f["user_id"]][f["work_order_id"]] += f["n"]
        elif f["mode"] == "exam" and f["chapter_id"] == ch["id"]:
            flags[f["user_id"]]["attestation"] += f["n"]
    rows = []
    orals = grading.oral_map(con, uids, ch["id"])   # §26: устный ответ — третья оценка
    gset = grading.load()
    for s in students:
        cells = {}
        closed = 0
        for w in ch["workOrders"]:
            p = prog[s["id"]].get(w["id"])
            if p and p["status"] == "closed":
                closed += 1
            cells[w["id"]] = {"status": p["status"] if p else "not_started",
                              "firstTryPct": round(p["first_try_pct"]) if p and p["first_try_pct"] is not None else None,
                              "correct": p["correct"] if p else 0,
                              "total": p["total"] if p and p["total"] else int(w.get("perRun") or len(w["tasks"])),   # §27
                              "flags": flags[s["id"]][w["id"]], "closedAt": p["closed_at"] if p else None,
                              "time": times.get((s["id"], w["id"])),
                              "lock": _cell_lock(con, s["id"], w["id"]) if p and p["status"] == "closed" else None}
        ex = exam_summary(con, s["id"], ch["id"])
        last = ex["last"]
        lr = exam_result(con, last) if last else None
        cells["attestation"] = {"status": "not_started" if ex["passed"] is None else ("passed" if ex["passed"] else "failed"),
                                "firstTryPct": None, "correct": lr["correct"] if lr else 0,
                                "total": lr["total"] if lr else 0, "flags": flags[s["id"]]["attestation"],
                                "closedAt": ex["completedAt"] or (last["finished_at"] if last else None),
                                "scorePct": ex["scorePct"], "time": times.get((s["id"], "attestation"))}
        rows.append({"student": {"id": s["id"], "login": s["login"], "name": _name(s),
                                 "variant": bankmod.student_variant(con, s, ch["id"])},
                     "group": {"id": s["group_id"], "name": s["gname"]}, "blocked": s["blocked_at"] is not None,
                     "progressPct": round(100 * closed / len(wo_ids)) if wo_ids else 0,
                     "completedAt": ex["completedAt"], "lastLoginAt": s["last_login_at"], "cells": cells,
                     "flags": flags[s["id"]]["total"], "flagKinds": dict(kinds[s["id"]]),
                     "final": grading.final(grading.lab_pct([cells[w["id"]] for w in ch["workOrders"] if w["tasks"]]),
                                            ex["scorePct"], orals.get(s["id"]), gset),
                     "_search": search_norm(f"{_fio(s)} {s['login']}"), "_exam": last, "_row": s})
    columns = [{"id": w["id"], "no": w["no"], "title": w["title"], "kind": "wo"} for w in ch["workOrders"]]
    columns.append({"id": "attestation", "no": "А", "title": "Аттестация", "kind": "attestation"})
    # §11.7: работа / задание / период — по попыткам области
    if sc["level"] != "chapter" or sc["lo"] or sc["hi"]:
        by: dict = defaultdict(lambda: defaultdict(list))
        sql_s, args_s = _scope_sql(sc)
        for a in con.execute(f"SELECT a.id, a.user_id, a.task_key, a.instance_no, a.result, a.answered_at, a.hint_level, "
                             f"a.response_json, a.marks_json, r.bank_version_id FROM attempt a JOIN run r ON r.id = a.run_id "
                             f"WHERE a.user_id IN {_in(uids)} AND a.answered_at IS NOT NULL{sql_s} ORDER BY a.id",
                             uids + args_s):
            by[a["user_id"]][a["task_key"]].append(a)
        if sc["lo"] or sc["hi"]:  # период сужает список до тех, кто отвечал в эти даты
            rows = [r for r in rows if r["student"]["id"] in by]
        if sc["level"] == "wo":
            w = b.wo[sc["wo"]]
            keys = w["tasks"]
            columns = [{"id": k, "no": str(b.task(k)["no"]), "title": bankmod.plain_rich(b.task(k)["title"]), "kind": "task",
                        "type": b.task(k)["type"]} for k in keys]
            for r in rows:
                woc = r["cells"][sc["wo"]]
                r["cells"] = {k: _task_cell(by[r["student"]["id"]].get(k, [])) for k in keys}
                r["cells"]["wo"] = woc
                solved = sum(1 for k in keys if r["cells"][k]["status"] == "closed")
                # §27: у студента выдано perRun заданий из базы — процент от выданных (ячейка работы), не от всей базы
                den = woc.get("total") or len(keys)
                r["progressPct"] = min(100, round(100 * solved / den)) if den else 0
        elif sc["level"] == "task":
            t = b.task(sc["task"])
            columns = [{"id": sc["task"], "no": str(t["no"]), "title": bankmod.plain_rich(t["title"]), "kind": "task", "type": t["type"]}]
            for r in rows:
                lst = by[r["student"]["id"]].get(sc["task"], [])
                woc = r["cells"][sc["wo"]]
                r["cells"] = {sc["task"]: _task_cell(lst), "wo": woc}
                r["task"] = _task_stat(con, lst)
                r["progressPct"] = 100 if r["cells"][sc["task"]]["status"] == "closed" else 0
    return {"columns": columns, "rows": rows, "bank": b}


def work_times(con, uids: list[int], ch: dict) -> dict:
    """§13.2: время выполнения (начал, закончил, сколько ушло, превышение) по работам и последней аттестации главы.
    Работа — то же прохождение, что в сводке (первое закрывшее, иначе последнее неархивное)."""
    out: dict = {}
    if not uids:
        return out
    ph = _in(uids)
    runs: dict = defaultdict(list)
    for r in con.execute(f"SELECT * FROM run WHERE user_id IN {ph} AND chapter_id = ? AND archived = 0 "
                         f"AND mode IN ('train', 'exam') ORDER BY id", uids + [ch["id"]]):
        runs[(r["user_id"], r["work_order_id"] if r["mode"] == "train" else "attestation")].append(r)
    fin = {r["run_id"]: r["finished_at"] for r in con.execute(
        f"SELECT run_id, finished_at FROM exam_attempt WHERE user_id IN {ph}", uids)}
    for key, lst in runs.items():
        if key[1] == "attestation":
            base = lst[-1]
            out[key] = timing.work_time(con, base, fin.get(base["id"]))
        else:
            closed = [r for r in lst if r["status"] == "closed"]
            out[key] = timing.work_time(con, closed[0] if closed else lst[-1])
    return out


def _sort_filter(rows: list[dict], q: str, sort: str, direction: str, flt: str) -> list[dict]:
    if search_norm(q):
        if re.match(r"[0-9]", q.lstrip()):  # §11.2: с цифры — префикс номера группы по цифрам («52-5», «5255»)
            d = re.sub(r"[^0-9]", "", q)
            rows = [r for r in rows if re.sub(r"[^0-9]", "", r["group"]["name"]).startswith(d)]
        else:
            nq = search_norm(q)
            rows = [r for r in rows if nq in r["_search"]]
    if flt == "blocked":
        rows = [r for r in rows if r["blocked"]]
    elif flt == "active":
        rows = [r for r in rows if not r["blocked"]]
    name_key = lambda r: (search_norm(r["student"]["name"]["last"]), search_norm(r["student"]["name"]["first"]),
                          search_norm(r["student"]["name"]["middle"]), r["student"]["login"].lower())
    rev = direction == "desc"
    if sort in ("date", "lastLogin"):  # пустые даты — всегда в конце
        f = "completedAt" if sort == "date" else "lastLoginAt"
        have = sorted([r for r in rows if r[f]], key=lambda r: (r[f], name_key(r)), reverse=rev)
        return have + sorted([r for r in rows if not r[f]], key=name_key)
    key = {"name": name_key, "group": lambda r: (r["group"]["name"], name_key(r)),
           "progress": lambda r: (r["progressPct"], name_key(r))}[sort]
    return sorted(rows, key=key, reverse=rev)


def _public_row(r: dict) -> dict:
    return {k: v for k, v in r.items() if not k.startswith("_")}


def table(req: Request):
    u = require_staff(req)
    gids = _group_ids(req)
    b = bankmod.current(req.con)
    ch = _chapter(req, b)
    sort = req.query.get("sort") or "name"
    direction = req.query.get("dir") or "asc"
    flt = req.query.get("filter") or "all"
    if sort not in SORTS or direction not in ("asc", "desc") or flt not in FILTERS:
        raise bad("sort: name|group|progress|date|lastLogin, dir: asc|desc, filter: all|blocked|active")
    q = (req.query.get("q") or "")[:100]
    sc = _scope(req, b, ch)
    data = _table_data(req, gids, ch, None, sc)
    rows = _sort_filter(data["rows"], q, sort, direction, flt)
    mine = teacher_group_ids(req.con, u)
    groups_ = [{"id": g["id"], "name": g["name"]} for g in
               req.con.execute(f"SELECT id, name FROM study_group WHERE id IN {_in(mine)} ORDER BY name", mine)]
    return 200, {"columns": data["columns"], "groups": groups_, "total": len(rows), "level": sc["level"],
                 "scope": _public_scope(sc), "rows": [_public_row(r) for r in rows]}


def outline(req: Request):
    """Дерево для панели выбора области: главы → работы → задания (+ будущие главы «скоро» из плана банка)."""
    require_staff(req)
    b = bankmod.current(req.con)
    chapters = [{"id": c["id"], "no": c["no"], "title": c["title"], "available": True,
                 "workOrders": [{"id": w["id"], "no": w["no"], "title": w["title"],
                                 "tasks": [{"key": k, "no": b.task(k)["no"], "title": bankmod.plain_rich(b.task(k)["title"]),
                                            "type": b.task(k)["type"], "engine": b.task(k)["engine"]}
                                           for k in w["tasks"] if k in b.tasks]}
                                for w in c["workOrders"]]} for c in b.chapters]
    have = {c["no"] for c in b.chapters}
    soon = [{"no": p["no"], "title": p["title"]} for p in b.plan if p.get("no") not in have]
    return 200, {"chapters": chapters, "soon": soon}


# ---------- карточка студента и разбор попытки (К3, К4) ----------
def _attempt_row(b, a, mode: str) -> dict:
    return {"id": a["id"], "taskKey": a["task_key"], "label": b.task_label(a["task_key"]), "mode": mode,
            "attemptNo": a["attempt_no"], "isReturn": bool(a["is_return"]), "result": a["result"],
            "errorCode": a["error_code"], "hintLevel": a["hint_level"], "shownAt": a["shown_at"],
            "answeredAt": a["answered_at"], "durationMs": ms_between(a["shown_at"], a["answered_at"]),
            "variant": a["variant"], "late": bool(a["after_deadline"]),   # §13.2: ответ после срока
            "pass": a["pass_no"] if "pass_no" in a.keys() else 1,         # §14.2: номер прохождения работы
            "photoRepeat": bool(a["photo_repeat"])}                       # §14.1: выдано уже виденное фото


def student(req: Request):
    require_staff(req)
    con = req.con
    s = require_student_of_mine(req, req.int_param("userId"))
    settle_exams(con, [s["id"]])
    b = bankmod.current(con)
    ch = _chapter(req, b)
    g = con.execute("SELECT id, name FROM study_group WHERE id = ?", (s["group_id"],)).fetchone()
    sc = _scope(req, b, ch)
    sql_s, args_s = _scope_sql(sc)
    attempts = []
    for a in con.execute(f"SELECT a.*, r.mode, r.bank_version_id, r.pass_no FROM attempt a JOIN run r ON r.id = a.run_id "
                         f"WHERE a.user_id = ? AND a.answered_at IS NOT NULL{sql_s} ORDER BY a.id",
                         [s["id"]] + args_s):
        attempts.append(_attempt_row(bankmod.by_id(con, a["bank_version_id"]), a, a["mode"]))
    flags = flagsmod.flag_rows(con, s["id"])   # §25: у каждого флага — место (работа · задание) и попытка для ссылки
    ex = exam_summary(con, s["id"], ch["id"])
    return 200, {"student": {"id": s["id"], "login": s["login"], "name": _name(s),
                             "variant": bankmod.student_variant(con, s, ch["id"])},
                 "account": account_json(con, s),
                 "group": {"id": g["id"], "name": g["name"]}, "blocked": s["blocked_at"] is not None,
                 "lastLoginAt": s["last_login_at"], "completedAt": ex["completedAt"],
                 "workOrders": [wo_card(con, b, s["id"], w) for w in ch["workOrders"]],
                 "attempts": attempts, "flags": flags, "flagCounts": flagsmod.counts(con, s["id"]),
                 "exams": [exam_result(con, r) for r in ex["rows"]],
                 "times": {k[1]: v for k, v in work_times(con, [s["id"]], ch).items()},   # §13.2
                 "photos": photos.stats(con, s["id"]),                                   # §14.1: счётчик «повтор фото»
                 "scope": _public_scope(sc)}


def attempt(req: Request):
    from .play import _zones_for
    require_staff(req)
    con = req.con
    a = con.execute("SELECT a.*, r.mode, r.bank_version_id, r.pass_no, r.work_order_id, r.chapter_id FROM attempt a "
                    "JOIN run r ON r.id = a.run_id WHERE a.id = ?", (req.int_param("attemptId"),)).fetchone()
    if not a:
        raise not_found("Нет такой попытки")
    require_student_of_mine(req, a["user_id"])
    b = bankmod.by_id(con, a["bank_version_id"])
    t = b.task(a["task_key"])
    item = b.item(a["task_key"], a["instance_no"])
    ans = item["answer"]
    zones, _, _ = _zones_for(b, t, item)
    zone_out = []
    if t["engine"] == "find":
        targets = set(ans.get("targets", []))
        zone_out = [{"id": z["id"], "name": z.get("name", z["id"]), "poly": z["poly"], "target": z["id"] in targets}
                    for z in zones if z.get("poly")]
    elif t["engine"] == "label":
        zone_out = [{**z, "target": True} for z in zones]
    names = {z["id"]: z.get("name", z["id"]) for z in zones}
    if t["engine"] == "diag":
        names.update({p["id"]: p["label"] for p in item["public"]["payload"].get("points", [])})
    actions = [{"seq": x["seq"], "kind": x["kind"], "tMs": x["t_ms"],
                **({"x": x["x"], "y": x["y"]} if x["x"] is not None else {}),
                **({"zoom": x["zoom"]} if x["zoom"] is not None else {}),
                **({"data": json.loads(x["data_json"])} if x["data_json"] else {}),
                "zoneName": names.get(x["zone_id"], "фон" if x["zone_id"] == "background" else x["zone_id"])
                if x["zone_id"] else None}
               for x in con.execute("SELECT * FROM action WHERE attempt_id = ? ORDER BY t_ms, seq", (a["id"],))]
    prev = con.execute("SELECT MAX(id) FROM attempt WHERE user_id = ? AND id < ? AND answered_at IS NOT NULL",
                       (a["user_id"], a["id"])).fetchone()[0]
    nxt = con.execute("SELECT MIN(id) FROM attempt WHERE user_id = ? AND id > ? AND answered_at IS NOT NULL",
                      (a["user_id"], a["id"])).fetchone()[0]
    pub = item["public"]
    detail = {**_attempt_row(b, a, a["mode"]),
              "task": {"key": t["key"], "no": flagsmod.slot_no(con, a["run_id"], a["task_key"]) or a["queue_pos"] + 1,
                       "of": None, "type": t["type"], "engine": t["engine"],
                       "level": t.get("level", ""), "pk": t.get("pk", []), "title": pub.get("title") or t["title"],
                       "sub": pub.get("sub", t.get("sub"))},
              "photo": b.photo_view(item["photo"]), "zones": zone_out, "payload": pub["payload"],
              "response": json.loads(a["response_json"]) if a["response_json"] else None, "answer": ans,
              "marks": json.loads(a["marks_json"]) if a["marks_json"] else None,
              "inspected": json.loads(a["inspected_json"] or "[]"),
              "actions": actions, "neighbors": {"prevId": prev, "nextId": nxt}}
    detail["task"]["of"] = con.execute("SELECT COUNT(DISTINCT task_key) FROM queue WHERE run_id = ?", (a["run_id"],)).fetchone()[0]
    # §25: где это было (как у флагов) — «1.1 · задание 15»; есть ли ответ (по ссылке с флага можно открыть и неотвеченную)
    w = b.wo.get(a["work_order_id"]) if "work_order_id" in a.keys() else None
    detail["place"] = flagsmod.place_label(a["mode"], str(w["no"]) if w else None, flagsmod.ch_number(b, a["chapter_id"]),
                                           detail["task"]["no"], a["pass_no"] or 1)
    detail["answered"] = a["answered_at"] is not None
    return 200, {"attempt": detail}


# ---------- частые ошибки группы (К5) ----------
def frequent_errors(req: Request):
    require_staff(req)
    con = req.con
    gids = _group_ids(req)
    b = bankmod.current(con)
    ch = _chapter(req, b)
    sc = _scope(req, b, ch)
    sql_s, args_s = _scope_sql(sc)
    tried: dict = defaultdict(set)
    wrong: dict = defaultdict(set)
    top: dict = defaultdict(Counter)
    for a in con.execute(f"SELECT a.user_id, a.task_key, a.instance_no, a.result, a.error_code, a.marks_json, "
                         f"r.bank_version_id FROM attempt a JOIN run r ON r.id = a.run_id JOIN user u ON u.id = a.user_id "
                         f"WHERE u.role = 'student' AND u.deleted_at IS NULL AND u.group_id IN {_in(gids)} "
                         f"AND a.answered_at IS NOT NULL{sql_s}",
                         gids + args_s):
        k = a["task_key"]
        tried[k].add(a["user_id"])
        if a["result"] == "correct":
            continue
        wrong[k].add(a["user_id"])
        label = a["error_code"] or "без кода"
        if a["marks_json"]:
            bb = bankmod.by_id(con, a["bank_version_id"])
            item = bb.item(k, a["instance_no"])
            targets = set(item["answer"].get("targets", []))
            miss = next((m["zoneId"] for m in json.loads(a["marks_json"]) if m["zoneId"] not in targets), None)
            if miss:
                label += " · " + (bb.zone_name(item["photo"], miss) or miss)
            elif not json.loads(a["marks_json"]):
                label += " · нет отметок"
            else:
                label += " · найдено не всё"
        top[k][label] += 1
    rows = [{"taskKey": k, "label": b.task_label(k) if k in b.tasks else k, "wrongStudents": len(wrong[k]),
             "totalStudents": len(tried[k]),
             "top": [{"label": lab, "count": n} for lab, n in top[k].most_common(8 if sc["task"] else 3)]} for k in wrong]
    rows.sort(key=lambda r: (-r["wrongStudents"], -r["totalStudents"], r["taskKey"]))
    return 200, {"rows": rows[:10] if sc["level"] == "chapter" else rows, "scope": _public_scope(sc)}


# ---------- CSV (К8) ----------
def _cell(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


STATUS_RU = {"not_started": "не начата", "in_progress": "в работе", "closed": "закрыта",
             "passed": "допуск", "failed": "нет допуска"}
RESULT_RU = {"correct": "верно", "wrong": "неверно", "partial": "частично"}
MODE_RU = {"train": "работа", "endless": "бесконечный тест", "exam": "аттестация"}


def export_csv(req: Request):
    u = require_staff(req)
    con = req.con
    gids = _group_ids(req)
    b = bankmod.current(con)
    ch = _chapter(req, b)
    kind = req.query.get("kind") or "grades"
    if kind not in ("grades", "attempts"):
        raise bad("kind: grades|attempts")
    ids = None
    if req.query.get("ids"):
        try:
            ids = [int(x) for x in req.query["ids"].split(",") if x.strip()][:500]
        except ValueError:
            raise bad("ids — числа через запятую")
    sc = _scope(req, b, ch)
    data = _table_data(req, gids, ch, ids, sc)
    rows = _sort_filter(data["rows"], "", "name", "asc", "all")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    if kind == "grades" and sc["level"] == "wo":
        keys = [c["id"] for c in data["columns"]]
        wo = b.wo[sc["wo"]]
        head = ["ФИО", "Группа", "Логин", "Вариант"]
        for k in keys:
            no = b.task(k)["no"]
            head += [f"№{no}: попыток", f"№{no}: верно с 1-й", f"№{no}: решено"]
        head += [f"Работа {wo['no']}: статус", f"Работа {wo['no']}: закрыта", "Решено заданий, %"]
        w.writerow(head)
        for r in rows:
            s = r["_row"]
            line = [_fio(s), r["group"]["name"], s["login"], r["student"]["variant"]]
            for k in keys:
                c = r["cells"][k]
                line += [c["attempts"], "" if c["firstTryPct"] is None else ("да" if c["firstTryPct"] == 100 else "нет"),
                         local_str(c["closedAt"])]
            woc = r["cells"]["wo"]
            line += [STATUS_RU[woc["status"]], local_str(woc["closedAt"]), r["progressPct"]]
            w.writerow([_cell(x) for x in line])
    elif kind == "grades" and sc["level"] == "task":
        w.writerow(["ФИО", "Группа", "Логин", "Вариант", "Попыток", "Верно с первой", "Последний результат",
                    "Последний ответ", "Дата последнего ответа", "Решено", "Подсказка ТАКТ (макс.)"])
        for r in rows:
            s, t = r["_row"], r["task"]
            w.writerow([_cell(x) for x in (
                _fio(s), r["group"]["name"], s["login"], r["student"]["variant"], t["attempts"],
                "" if t["firstTry"] is None else ("да" if t["firstTry"] else "нет"),
                RESULT_RU.get(t["lastResult"], ""), t["lastAnswer"] or "", local_str(t["lastAt"]),
                local_str(t["solvedAt"]), t["hintMax"])])
    elif kind == "grades":
        head = ["ФИО", "Группа", "Логин", "Вариант"]
        for wo in ch["workOrders"]:
            head += [f"Работа {wo['no']}: статус", f"Работа {wo['no']}: закрыта"]
        head += ["Прогресс, %", "Аттестация, %", "Допуск", "Дата аттестации", "Устно", "Итог", "Пройдено",
                 "Последний вход", "Заблокирован"]
        w.writerow(head)
        for r in rows:
            s, ex = r["_row"], r["_exam"]
            line = [_fio(s), r["group"]["name"], s["login"], r["student"]["variant"]]
            for wo in ch["workOrders"]:
                c = r["cells"][wo["id"]]
                line += [STATUS_RU[c["status"]], local_str(c["closedAt"])]
            att = r["cells"]["attestation"]
            line += [r["progressPct"], att["scorePct"] if att["scorePct"] is not None else "",
                     {"passed": "да", "failed": "нет"}.get(att["status"], ""),
                     local_str(ex["finished_at"]) if ex else "",
                     grading.oral_text(r["final"]), grading.total_text(r["final"]),
                     local_str(r["completedAt"]), local_str(r["lastLoginAt"]), "да" if r["blocked"] else ""]
            w.writerow([_cell(x) for x in line])
    else:
        w.writerow(["ФИО", "Группа", "Логин", "Режим", "Задание", "Тип", "Вариант", "№ попытки", "Возврат", "Результат",
                    "Код ошибки", "Подсказка ТАКТ", "Показано", "Ответ дан", "Длительность, с", "Ответ студента",
                    "Действий"])
        by_id = {r["student"]["id"]: r for r in rows}
        uids = list(by_id)
        sql_s, args_s = _scope_sql(sc)
        for a in con.execute(f"SELECT a.*, r.mode, r.bank_version_id, (SELECT COUNT(*) FROM action x "
                             f"WHERE x.attempt_id = a.id) AS nact FROM attempt a JOIN run r ON r.id = a.run_id "
                             f"WHERE a.user_id IN {_in(uids)} AND a.answered_at IS NOT NULL{sql_s} "
                             f"ORDER BY a.user_id, a.id", uids + args_s):
            r = by_id[a["user_id"]]
            bb = bankmod.by_id(con, a["bank_version_id"])
            t = bb.task(a["task_key"])
            w.writerow([_cell(x) for x in (
                _fio(r["_row"]), r["group"]["name"], r["_row"]["login"], MODE_RU[a["mode"]], bb.task_label(a["task_key"]),
                t["type"], a["variant"], a["attempt_no"], "да" if a["is_return"] else "", RESULT_RU[a["result"]],
                a["error_code"] or "", a["hint_level"], local_str(a["shown_at"]), local_str(a["answered_at"]),
                f"{ms_between(a['shown_at'], a['answered_at']) / 1000:.0f}", a["response_json"], a["nact"])])
    gname = "all" if req.params.get("groupId") == "all" else data["rows"][0]["group"]["name"] if data["rows"] else "group"
    part = sc["task"].rsplit("/", 2)[-2] + "-" + sc["task"].rsplit("/", 1)[-1] if sc["task"] else (sc["wo"] or ch["id"])
    period = f"-{sc['from'] or ''}_{sc['to'] or ''}" if sc["from"] or sc["to"] else ""
    fname = f"ksik-{gname}-{part}{period}-{kind}.csv"
    audit(con, u["id"], "export_csv", f"groups:{','.join(map(str, gids))}",
          {"kind": kind, "rows": len(rows), "scope": _public_scope(sc)})
    return 200, Raw(buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8",
                    [("Content-Disposition", f"attachment; filename=\"{fname}\"; filename*=UTF-8''{quote(fname)}")])


# ---------- управление студентами ----------
HISTORY_ACTIONS = {"register": "Зарегистрировался", "student_created": "Создан преподавателем",
                   "set_password": "Пароль задан преподавателем", "reset_password": "Пароль задан преподавателем",
                   "reset_link_issued": "Выдана ссылка сброса пароля", "reset_link_used": "Пароль сброшен по ссылке",
                   "change_password": "Сменил пароль сам", "student_update": "Данные изменены преподавателем",
                   "grade_set": "Итоговая оценка", "set_variant": "Вариант назначен", "set_login": "Логин изменён",
                   "wo_reopen": "Работа открыта снова", "wo_merge": "Работы главы объединены",
                   "student_deleted": "Удалён в корзину", "student_restored": "Восстановлен из корзины",
                   "oral_set": "Устный ответ"}


def oral_hist_text(d: dict) -> str:
    """§26: строка истории устного ответа (зеркало oralHistText демо). Записи до перехода на баллы — с процентами."""
    ch = d.get("chapter") or ""
    to = d.get("to")
    where = f" (глава {ch.removeprefix('ch')})" if ch else ""
    if to is None:
        return f"Устный ответ{where}: отметка снята — ждёт устного ответа"
    if to.get("noAnswer"):
        return f"Устный ответ{where}: не ответил — результаты главы аннулированы"
    cnt = d.get("counted")
    if "points" in to:
        txt = f"Устный ответ{where}: {to.get('points')} из {d.get('max') or 5}"
        if cnt is not None and to.get("points") is not None and cnt < to["points"]:
            txt += f", учтено {cnt} (не выше лаб и аттестации)"
        return txt
    txt = f"Устный ответ{where}: {to.get('pct')} %"
    if cnt is not None and to.get("pct") is not None and cnt < to["pct"]:
        txt += f", учтено {str(cnt).removesuffix('.0').replace('.', ',')} % (не выше лаб и аттестации)"
    return txt


def merge_text(d: dict) -> str:
    """Правка 30.12 (§23.1): строка истории «работы объединены» — что было закрыто и зачтено до слияния (зеркало mergeText демо)."""
    parts = []
    for w in d.get("works") or []:
        st = (f"закрыта {w['firstTryPct']} %" if w.get("firstTryPct") is not None else "закрыта") if w.get("status") == "closed" else "начата"
        if w.get("locked"):
            st += ", зачтена 80 %"
        title = f" «{w['title']}»" if w.get("title") else ""   # правка 31.12: номер прежний — с названием, чтобы не путать с новой 1.3
        parts.append(f"{w.get('no') or w.get('workOrder')}{title} {st}")
    return "Работы главы объединены — прежние прохождения в архиве" + (f" (номера до объединения: {'; '.join(parts)})" if parts else "")


def account_json(con, s) -> dict:
    """§12.2/§22: всё о пользователе для карточки преподавателя. Самого пароля здесь нет и быть не может — в БД только
    scrypt-хеш; видно лишь, кто задал пароль, и есть ли действующая ссылка сброса."""
    g = con.execute("SELECT id, name FROM study_group WHERE id = ?", (s["group_id"],)).fetchone()
    by = con.execute("SELECT last_name, first_name, middle_name FROM user WHERE id = ?",
                     (s["teacher_pw_by"],)).fetchone() if s["teacher_pw_by"] else None
    hist = []
    for a in con.execute("SELECT a.at, a.action, a.details_json, u.last_name, u.first_name, u.middle_name, a.actor_id "
                         "FROM audit_log a LEFT JOIN user u ON u.id = a.actor_id WHERE a.target = ? AND a.action IN "
                         f"{_in(list(HISTORY_ACTIONS))} ORDER BY a.id DESC LIMIT 30",
                         [f"user:{s['id']}"] + list(HISTORY_ACTIONS)):
        d = json.loads(a["details_json"]) if a["details_json"] else {}
        hist.append({"at": a["at"], "action": a["action"],
                     "text": merge_text(d) if a["action"] == "wo_merge" else oral_hist_text(d) if a["action"] == "oral_set"
                     else HISTORY_ACTIONS[a["action"]],
                     "by": _fio(a) if a["last_name"] and a["actor_id"] != s["id"] else None,
                     "fields": d.get("fields")})
    return {"id": s["id"], "login": s["login"], "name": _name(s),
            "group": {"id": g["id"], "name": g["name"]} if g else None,
            "blocked": s["blocked_at"] is not None, "blockedAt": s["blocked_at"],
            "createdAt": s["created_at"], "lastLoginAt": s["last_login_at"],
            "password": {"source": "teacher" if s["teacher_pw_at"] is not None else "student",
                         "setAt": s["teacher_pw_at"], "setBy": _fio(by) if by else None,
                         "resetLink": _reset_state(con, s["id"])},
            "history": hist}


def _reset_state(con, uid: int) -> dict | None:
    r = con.execute("SELECT created_at, expires_at FROM password_reset WHERE user_id = ? AND used_at IS NULL "
                    "AND expires_at > ? ORDER BY created_at DESC LIMIT 1", (uid, now())).fetchone()
    return {"createdAt": r["created_at"], "expiresAt": r["expires_at"]} if r else None


def set_password(req: Request):
    """§12.2/§22: POST /t/students/{u}/password {password} — преподаватель сам вводит пароль (8–1024) и сам сообщает
    его студенту. Хранится только scrypt-хеш; в ответе пароля нет. Сгенерированного пароля больше нет — вместо
    него одноразовая ссылка сброса (POST …/reset-link)."""
    u = require_staff(req)
    con = req.con
    s = require_student_of_mine(req, req.int_param("userId"))
    pw = req.json().get("password")
    if not isinstance(pw, str) or not pw:
        raise bad("Введите пароль или выдайте ссылку сброса", field="password")
    check_new_password(pw, "password", login=s["login"], names=user_names(s))   # §24: то же правило, что у студента
    con.execute("UPDATE user SET pw_hash = ?, must_change_pw = 0, failed_logins = 0, locked_until = NULL, fails_streak = 0, "
                "teacher_pw_by = ?, teacher_pw_at = ? WHERE id = ?", (security.hash_password(pw), u["id"], now(), s["id"]))
    con.execute("DELETE FROM password_reset WHERE user_id = ?", (s["id"],))
    end_sessions(con, s["id"])
    audit(con, u["id"], "set_password", f"user:{s['id']}", {"generated": False})  # сам пароль — не в журнал
    s = con.execute("SELECT * FROM user WHERE id = ?", (s["id"],)).fetchone()
    return 200, {"login": s["login"], "account": account_json(con, s)}


def reset_link(req: Request):
    """§22: POST /t/students/{u}/reset-link → {login, token, expiresAt, ttlMin, account}. Одноразовая ссылка сброса:
    32 случайных байта, в БД только SHA-256, срок KSIK_RESET_TTL_MIN (30 мин), прежние ссылки гаснут. Токен
    показывается ОДИН раз (клиент строит адрес …#/reset/<token>). Сессии студента не трогаем до использования
    ссылки. Лимиты: 60 ссылок в час на преподавателя, 5 в час на студента (429)."""
    u = require_staff(req)
    con = req.con
    s = require_student_of_mine(req, req.int_param("userId"))
    guard.hit(req, "reset_issue_teacher", str(u["id"]), "Слишком много ссылок сброса за час. Подождите.")
    guard.hit(req, "reset_issue_user", str(s["id"]), "Для этого студента уже выдано 5 ссылок за час. Подождите.")
    tok, sha = security.new_reset_token()
    t = now_dt()
    ttl = settings.reset_ttl_min()
    con.execute("DELETE FROM password_reset WHERE user_id = ?", (s["id"],))
    con.execute("INSERT INTO password_reset(token_sha256, user_id, created_by, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                (sha, s["id"], u["id"], iso(t), iso(t + timedelta(minutes=ttl))))
    guard.event(con, "reset_link_issued", s["id"], req, {"ttlMin": ttl}, actor_id=u["id"])
    return 200, {"login": s["login"], "token": tok, "expiresAt": iso(t + timedelta(minutes=ttl)), "ttlMin": ttl,
                 "account": account_json(con, s)}


def reset_password(req: Request):
    """Старый путь (§4.4) POST /t/students/{u}/reset-password: с §22 — то же, что reset-link (временного пароля нет)."""
    return reset_link(req)


SEC_TEXT = guard.EVENTS
SEC_KINDS = list(guard.EVENTS)


def security_log(req: Request):
    """§22: GET /t/security-log?group=<id|all>&days=7 → {events:[…], kinds:{вид: текст}}. Подозрительные входы
    студентов моих групп (+ события по адресу без учётки: перебор логинов, лимиты). Паролей и токенов в журнале нет."""
    u = require_staff(req)
    con = req.con
    gids = teacher_group_ids(con, u)
    graw = req.query.get("group") or "all"
    if graw != "all":
        try:
            g = int(graw)
        except ValueError:
            raise bad("group — id группы или all", field="group") from None
        require_group(req, g)
        gids = [g]
    try:
        days = min(90, max(1, int(req.query.get("days") or 7)))
    except ValueError:
        days = 7
    since = iso(now_dt() - timedelta(days=days))
    rows = con.execute(
        "SELECT a.id, a.at, a.action, a.target, a.details_json, a.actor_id FROM audit_log a "
        f"WHERE a.at >= ? AND a.action IN {_in(SEC_KINDS)} ORDER BY a.id DESC LIMIT 2000", [since] + SEC_KINDS).fetchall()
    users = {}
    out = []
    for a in rows:
        uid = int(a["target"].split(":", 1)[1]) if a["target"] and a["target"].startswith("user:") else None
        if uid is not None:
            if uid not in users:
                users[uid] = con.execute("SELECT id, login, role, group_id, last_name, first_name, middle_name FROM user "
                                         "WHERE id = ?", (uid,)).fetchone()
            su = users[uid]
            if su is None or su["role"] != "student" or su["group_id"] not in gids:
                continue
        elif a["action"] not in ("ip_many_logins", "rate_limited", "login_unknown", "reset_link_bad"):
            continue
        d = json.loads(a["details_json"]) if a["details_json"] else {}
        g = None
        stu = None
        if uid is not None:
            su = users[uid]
            gr = con.execute("SELECT id, name FROM study_group WHERE id = ?", (su["group_id"],)).fetchone()
            g = {"id": gr["id"], "name": gr["name"]} if gr else None
            stu = {"id": su["id"], "login": su["login"], "name": _name(su), "group": g}
        out.append({"id": a["id"], "at": a["at"], "kind": a["action"], "text": SEC_TEXT[a["action"]],
                    "student": stu, "ip": d.get("ip"), "device": d.get("device"),
                    "details": {k: v for k, v in d.items() if k not in ("ip", "device")}})
        if len(out) >= 500:
            break
    return 200, {"events": out, "kinds": SEC_TEXT, "days": days}


def update_student(req: Request):
    """§12.2: PATCH /t/students/{u} — фамилия, имя, отчество, группа (из моих), логин (уникальный), блокировка."""
    u = require_staff(req)
    con = req.con
    s = require_student_of_mine(req, req.int_param("userId"))
    body = req.json()
    if isinstance(body.get("name"), dict):  # {name:{last,first,middle}} или плоские поля
        body = {**{k: v for k, v in body.items() if k != "name"}, **body["name"]}
    sets: dict = {}
    changed: list[str] = []
    details: dict = {}
    for key, col, label in (("last", "last_name", "Фамилия"), ("first", "first_name", "Имя")):
        if key in body:
            v = name_part(body, key, f"name.{key}", label)   # §24: только буквы, пробел, дефис, апостроф
            if v != s[col]:
                sets[col] = v
                changed.append(key)
    if "middle" in body:
        v = name_part(body, "middle", "name.middle", "Отчество", required=False)
        if v != s["middle_name"]:
            sets["middle_name"] = v
            changed.append("middle")
    if "login" in body:
        lg = check_login(body.get("login"))
        if lg != s["login"]:
            if login_taken(con, lg, except_id=s["id"]):
                raise login_conflict(lg)
            for ch in bankmod.current(con).chapters:  # вариант считается от логина (§6.2) — закрепляем текущий
                bankmod.student_variant(con, s, ch["id"])
            sets["login"] = lg
            changed.append("login")
            details["login"] = {"from": s["login"], "to": lg}
    new_group = None
    if "group" in body:
        gname = check_group_name(body.get("group"))
        g = con.execute("SELECT id FROM study_group WHERE name = ?", (gname,)).fetchone()
        if not g:
            raise not_found(f"Группы {gname} нет. Создайте её в кабинете")
        if g["id"] not in teacher_group_ids(con, u):
            raise forbidden("Перевести можно только в свою группу")
        if g["id"] != s["group_id"]:
            sets["group_id"] = g["id"]
            new_group = g["id"]
            changed.append("group")
            old = con.execute("SELECT name FROM study_group WHERE id = ?", (s["group_id"],)).fetchone()
            details["group"] = {"from": old["name"] if old else None, "to": gname}
    closed = 0
    if "blocked" in body:
        bl = body.get("blocked")
        if not isinstance(bl, bool):
            raise bad("blocked — true или false", field="blocked")
        if bl != (s["blocked_at"] is not None):
            sets["blocked_at"], sets["blocked_by"] = (now(), u["id"]) if bl else (None, None)
            changed.append("blocked")
            if bl:
                closed = end_sessions(con, s["id"])
    if sets:
        cols = ", ".join(f"{c} = ?" for c in sets)  # имена столбцов — из списка выше, не из запроса
        try:
            con.execute(f"UPDATE user SET {cols} WHERE id = ?", list(sets.values()) + [s["id"]])
        except sqlite3.IntegrityError:
            raise login_conflict(sets.get("login", ""))
        if new_group is not None:
            t = now()
            con.execute("UPDATE enrollment SET to_date = ? WHERE user_id = ? AND to_date IS NULL", (t, s["id"]))
            con.execute("INSERT INTO enrollment(user_id, group_id, from_date) VALUES (?, ?, ?)", (s["id"], new_group, t))
        audit(con, u["id"], "student_update", f"user:{s['id']}", {"fields": changed, **details,
                                                                   **({"sessionsClosed": closed} if closed else {})})
    s = con.execute("SELECT * FROM user WHERE id = ?", (s["id"],)).fetchone()
    return 200, {"account": account_json(con, s), "changed": changed}


TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s",
                     "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"]))


def translit(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", "".join(TRANSLIT.get(ch, ch) for ch in (s or "").lower()))


def make_login(con, last: str, first: str, middle: str | None) -> str:
    """§12: логин уникален для всех — ivanov.ii, ivanov.ii2, …"""
    base = translit(last)[:24] or "student"
    ini = translit(first)[:1] + translit(middle or "")[:1]
    base = f"{base}.{ini}" if ini else base
    if len(base) < 3:
        base = (base + "student")[:8]
    cand, n = base, 1
    while login_taken(con, cand):
        n += 1
        cand = f"{base}{n}"
    return cand


def add_students(req: Request):
    u = require_staff(req)
    con = req.con
    gid = req.int_param("groupId")
    require_group(req, gid)
    lst = req.json().get("students")
    if not isinstance(lst, list) or not (1 <= len(lst) <= 200):
        raise bad("students — список (1–200)", field="students")
    created = []
    for i, st in enumerate(lst):
        if not isinstance(st, dict):
            raise bad("студент — объект", field=f"students.{i}")
        last, first, middle = person_name(st, f"students.{i}.")
        lg = check_login(st["login"], f"students.{i}.login") if st.get("login") else make_login(con, last, first, middle)
        tmp = security.temp_password(login=lg, names=(last, first, middle))
        uid = create_student(con, gid, lg, last, first, middle, tmp, teacher_id=u["id"])
        audit(con, u["id"], "student_created", f"user:{uid}")
        created.append({"id": uid, "login": lg, "tempPassword": tmp})
    audit(con, u["id"], "students_create", f"group:{gid}", {"count": len(created), "ids": [c["id"] for c in created]})
    return 200, {"created": created}


def _my_students(req: Request, ids: list[int], deleted: bool = False) -> list:
    """Студенты моих групп. deleted=False — только действующие (не в корзине), True — только из корзины."""
    mine = teacher_group_ids(req.con, req.user)
    cond = "deleted_at IS NOT NULL" if deleted else "deleted_at IS NULL"
    rows = req.con.execute(f"SELECT * FROM user WHERE role = 'student' AND {cond} AND id IN {_in(ids)}", ids).fetchall()
    if len(rows) != len(ids) or any(r["group_id"] not in mine for r in rows):
        raise forbidden("В корзине нет таких студентов из ваших групп — ничего не изменено" if deleted
                        else "В списке есть студенты не из ваших групп — ничего не изменено")
    return rows


def purge_users(con, ids: list[int]) -> int:
    """Окончательное удаление каскадом (как было в §11.4): попытки, действия, прохождения, прогресс, журналы."""
    if not ids:
        return 0
    ph = _in(ids)
    con.executemany("INSERT OR IGNORE INTO purge_user(user_id) VALUES (?)", [(i,) for i in ids])
    runs = f"(SELECT id FROM run WHERE user_id IN {ph})"
    atts = f"(SELECT id FROM attempt WHERE user_id IN {ph})"
    con.execute(f"DELETE FROM flag WHERE user_id IN {ph} OR run_id IN {runs} OR attempt_id IN {atts}", ids * 3)
    con.execute(f"DELETE FROM action WHERE attempt_id IN {atts}", ids)
    con.execute(f"DELETE FROM answer_draft WHERE attempt_id IN {atts}", ids)
    con.execute(f"DELETE FROM attempt WHERE user_id IN {ph}", ids)
    con.execute(f"DELETE FROM exam_attempt WHERE user_id IN {ph}", ids)
    con.execute(f"DELETE FROM queue WHERE run_id IN {runs}", ids)
    for t in ("run", "progress", "variant_assignment", "session", "enrollment", "grade_override", "photo_seen", "wo_reopen",
              "password_reset", "login_seen", "oral_grade"):
        con.execute(f"DELETE FROM {t} WHERE user_id IN {ph}", ids)
    cur = con.execute(f"DELETE FROM user WHERE id IN {ph}", ids)
    con.execute(f"DELETE FROM purge_user WHERE user_id IN {ph}", ids)
    return cur.rowcount


def delete_students(req: Request):
    """POST /t/students/delete {ids} — правка 30.12: МЯГКОЕ удаление в корзину «Удалённые студенты».
    Вход запрещён (сессии закрыты), в списках и статистике не виден; прогресс, оценки, попытки, закрытия 80 % и журналы
    целы и возвращаются «Восстановить». В audit_log — кто, когда, сколько (+ id), без ФИО."""
    u = require_staff(req)
    con = req.con
    ids = id_list(req.json())
    _my_students(req, ids)
    t = now()
    cur = con.execute(f"UPDATE user SET deleted_at = ?, deleted_by = ? WHERE deleted_at IS NULL AND id IN {_in(ids)}",
                      [t, u["id"]] + ids)
    closed = con.execute(f"DELETE FROM session WHERE user_id IN {_in(ids)}", ids).rowcount
    audit(con, u["id"], "students_delete", f"users:{len(ids)}", {"count": cur.rowcount, "ids": ids, "soft": True,
                                                                 "sessionsClosed": closed})
    for i in ids:   # история карточки: «Удалён в корзину»
        audit(con, u["id"], "student_deleted", f"user:{i}")
    return 200, {"deleted": cur.rowcount, "trash": True, "keepDays": config.TRASH_KEEP_DAYS}


def _purge_at(deleted_at: str | None) -> str | None:
    d = parse_iso(deleted_at)
    return iso(d + timedelta(days=config.TRASH_KEEP_DAYS)) if d else None


def purge_expired(con, actor_id: int | None = None) -> int:
    """Автоочистка корзины (config.TRASH_AUTOPURGE, по умолчанию выключена): записи старше TRASH_KEEP_DAYS — навсегда."""
    if not config.TRASH_AUTOPURGE:
        return 0
    edge = iso(now_dt() - timedelta(days=config.TRASH_KEEP_DAYS))
    ids = [r[0] for r in con.execute("SELECT id FROM user WHERE role = 'student' AND deleted_at IS NOT NULL AND deleted_at < ?",
                                     (edge,))]
    n = purge_users(con, ids)
    if n:
        audit(con, actor_id, "students_purge_auto", f"users:{len(ids)}", {"count": n, "ids": ids,
                                                                         "keepDays": config.TRASH_KEEP_DAYS})
    return n


def deleted_students(req: Request):
    """GET /t/groups/{groupId|all}/deleted-students — корзина: ФИО, группа, когда и кем удалён, «хранится до»."""
    u = require_staff(req)
    con = req.con
    purge_expired(con, u["id"])
    gids = _group_ids(req)
    rows = []
    for r in con.execute(f"SELECT s.*, g.name AS gname, t.last_name AS tl, t.first_name AS tf, t.middle_name AS tm "
                         f"FROM user s JOIN study_group g ON g.id = s.group_id LEFT JOIN user t ON t.id = s.deleted_by "
                         f"WHERE s.role = 'student' AND s.deleted_at IS NOT NULL AND s.group_id IN {_in(gids)} "
                         f"ORDER BY s.deleted_at DESC, s.last_name, s.first_name", gids):
        runs = con.execute("SELECT COUNT(*) FROM run WHERE user_id = ? AND archived = 0", (r["id"],)).fetchone()[0]
        closed = con.execute("SELECT COUNT(*) FROM progress WHERE user_id = ? AND status = 'closed'", (r["id"],)).fetchone()[0]
        rows.append({"id": r["id"], "login": r["login"], "name": _name(r),
                     "group": {"id": r["group_id"], "name": r["gname"]},
                     "deletedAt": r["deleted_at"], "purgeAt": _purge_at(r["deleted_at"]),
                     "deletedBy": f"{r['tl']} {r['tf'][:1]}." if r["tl"] else None,
                     "runs": runs, "closed": closed})
    return 200, {"rows": rows, "keepDays": config.TRASH_KEEP_DAYS, "autoPurge": config.TRASH_AUTOPURGE,
                 "purgeWord": config.PURGE_WORD}


def restore_students(req: Request):
    """POST /t/students/restore {ids} — вернуть из корзины вместе со всем прогрессом (данные не трогались)."""
    u = require_staff(req)
    con = req.con
    ids = id_list(req.json())
    _my_students(req, ids, deleted=True)
    cur = con.execute(f"UPDATE user SET deleted_at = NULL, deleted_by = NULL WHERE deleted_at IS NOT NULL AND id IN {_in(ids)}",
                      ids)
    audit(con, u["id"], "students_restore", f"users:{len(ids)}", {"count": cur.rowcount, "ids": ids})
    for i in ids:
        audit(con, u["id"], "student_restored", f"user:{i}")
    return 200, {"restored": cur.rowcount}


def purge_students(req: Request):
    """POST /t/students/purge {ids, confirm} — удалить НАВСЕГДА (только из корзины). confirm — слово config.PURGE_WORD."""
    u = require_staff(req)
    con = req.con
    body = req.json()
    ids = id_list(body)
    word = body.get("confirm")
    if not isinstance(word, str) or word.strip().casefold() != config.PURGE_WORD.casefold():
        raise bad(f"Для окончательного удаления введите слово {config.PURGE_WORD}", field="confirm")
    _my_students(req, ids, deleted=True)
    n = purge_users(con, ids)
    audit(con, u["id"], "students_purge", f"users:{len(ids)}", {"count": n, "ids": ids})
    return 200, {"purged": n}


def block_students(req: Request):
    u = require_staff(req)
    con = req.con
    body = req.json()
    ids = id_list(body)
    blocked = body.get("blocked")
    if not isinstance(blocked, bool):
        raise bad("blocked — true или false", field="blocked")
    _my_students(req, ids)
    if blocked:
        cur = con.execute(f"UPDATE user SET blocked_at = ?, blocked_by = ? WHERE blocked_at IS NULL AND id IN {_in(ids)}",
                          [now(), u["id"]] + ids)
        closed = con.execute(f"DELETE FROM session WHERE user_id IN {_in(ids)}", ids).rowcount
    else:
        cur = con.execute(f"UPDATE user SET blocked_at = NULL, blocked_by = NULL WHERE blocked_at IS NOT NULL "
                          f"AND id IN {_in(ids)}", ids)
        closed = 0
    audit(con, u["id"], "students_block" if blocked else "students_unblock", f"users:{len(ids)}",
          {"count": cur.rowcount, "ids": ids, "sessionsClosed": closed})
    return 200, {"updated": cur.rowcount, "sessionsClosed": closed}


def set_variant(req: Request):
    u = require_staff(req)
    con = req.con
    s = require_student_of_mine(req, req.int_param("userId"))
    body = req.json()
    b = bankmod.current(con)
    ch = b.chapter(body.get("chapterId") if isinstance(body.get("chapterId"), str) else "")
    v = body.get("variant")
    if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 100:
        raise bad("variant — 1..100", field="variant")
    con.execute("INSERT INTO variant_assignment(user_id, chapter_id, variant, assigned_by, at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(user_id, chapter_id) DO UPDATE SET variant = excluded.variant, "
                "assigned_by = excluded.assigned_by, at = excluded.at", (s["id"], ch["id"], v, u["id"], now()))
    audit(con, u["id"], "set_variant", f"user:{s['id']}", {"chapter": ch["id"], "variant": v})
    return 200, {"ok": True}


# ---------- §17 закрытие работы на 80 %: «Открыть снова», журнал, совпадения неверных ответов ----------
def _cell_lock(con, user_id: int, wo_id: str) -> dict | None:
    st = locks.lock_state(con, user_id, wo_id)
    if not (st["locked"] or st["reopens"] or st.get("mandatory")):
        return None
    out = {"locked": st["locked"], "scorePct": st["scorePct"], "reopens": st["reopens"]}
    if st.get("mandatory"):   # правка 30.12: «обяз. 5/6» в ячейке; needMandatory — ≥ 80 %, но обязательные с ошибкой
        ms = st["mandatory"]
        out["mandatory"] = {"total": ms["total"], "firstOk": ms["firstOk"], "failed": ms["failed"]}
        out["needMandatory"] = bool(st.get("needMandatory"))
    return out


def reopen_wo(req: Request):
    """POST /t/work-orders/{woId}/reopen {ids?: [студенты], groupId?: id} — открыть закрытую (≥ 80 %) работу снова.
    Только студенты моих групп; открываются только закрытые, остальные — в skipped. Журнал wo_reopen + audit_log."""
    u = require_staff(req)
    con = req.con
    b = bankmod.current(con)
    wo = b.wo.get(req.params["woId"])
    if not wo:
        raise not_found("Нет такой работы")
    body = req.json()
    reason = body.get("reason")
    if reason is not None and (not isinstance(reason, str) or len(reason) > 200):
        raise bad("reason — строка до 200 символов", field="reason")
    reason = (reason or "").strip() or None
    if body.get("groupId") is not None:
        gid = body["groupId"]
        if not isinstance(gid, int) or gid not in teacher_group_ids(con, u):
            raise forbidden("Это не ваша группа")
        ids = [r["id"] for r in con.execute("SELECT id FROM user WHERE role = 'student' AND group_id = ? "
                                            "AND deleted_at IS NULL", (gid,))]
    else:
        ids = id_list(body)
        _my_students(req, ids)
    t = now()
    done, skipped = [], []
    for sid in ids:
        st = locks.lock_state(con, sid, wo["id"])
        if not st["locked"]:
            skipped.append(sid)
            continue
        last_run = con.execute("SELECT MAX(id) FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train'",
                               (sid, wo["id"])).fetchone()[0]
        con.execute("INSERT INTO wo_reopen(user_id, wo_id, teacher_id, at, score_pct, last_run_id, reason) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (sid, wo["id"], u["id"], t, st["scorePct"], last_run, reason))
        # прохождения — в архив (не удаляются, результат и журнал остаются); в зачёт пойдёт следующее прохождение
        con.execute("UPDATE run SET archived = 1 WHERE user_id = ? AND work_order_id = ? AND mode = 'train' AND archived = 0",
                    (sid, wo["id"]))
        recompute_progress(con, sid, wo["id"])
        audit(con, u["id"], "wo_reopen", f"user:{sid}", {"workOrder": wo["id"], "scorePct": st["scorePct"], "reason": reason})
        done.append(sid)
    return 200, {"reopened": len(done), "skipped": len(skipped), "ids": done}


def reopen_log(req: Request):
    """GET /t/groups/{g|all}/reopen-log?chapter=ch1 — кто, кому и когда открыл работу снова (новые сверху)."""
    require_staff(req)
    con = req.con
    b = bankmod.current(con)
    ch = _chapter(req, b)
    gids = _group_ids(req)
    wo_ids = [w["id"] for w in ch["workOrders"]]
    rows = []
    for r in con.execute(f"SELECT r.*, s.last_name, s.first_name, s.middle_name, s.login, g.name AS gname, "
                         f"t.last_name AS tl, t.first_name AS tf FROM wo_reopen r JOIN user s ON s.id = r.user_id "
                         f"JOIN study_group g ON g.id = s.group_id LEFT JOIN user t ON t.id = r.teacher_id "
                         f"WHERE s.group_id IN {_in(gids)} AND s.deleted_at IS NULL AND r.wo_id IN {_in(wo_ids)} "
                         f"ORDER BY r.id DESC LIMIT 500",
                         gids + wo_ids):
        w = b.wo[r["wo_id"]]
        rows.append({"at": r["at"], "student": {"id": r["user_id"], "login": r["login"], "name": _name(r)},
                     "group": r["gname"], "wo": {"id": w["id"], "no": w["no"], "title": w["title"]},
                     "scorePct": r["score_pct"], "by": f"{r['tl']} {r['tf'][:1]}." if r["tl"] else None,
                     "reason": r["reason"]})
    return 200, {"rows": rows, "lockPct": locks.LOCK_PCT}


def coincidences(req: Request):
    """GET /t/groups/{g|all}/coincidences?chapter=ch1 — одинаковые неверные ответы одногруппников на одно задание за
    короткое время (флаги same_errors). Группы совпадений: задание + ответ → студенты, время. Без верного ответа."""
    require_staff(req)
    con = req.con
    b = bankmod.current(con)
    ch = _chapter(req, b)
    gids = _group_ids(req)
    keys = set()
    for w in ch["workOrders"]:
        keys.update(w["tasks"])
    groups: dict = {}
    waves: dict = {}
    for f in con.execute(f"SELECT f.*, a.task_key, a.instance_no, a.answer_sig, a.response_json, a.marks_json, a.answered_at, "
                         f"r.bank_version_id, r.mode, r.work_order_id AS r_wo, r.chapter_id AS r_ch, r.pass_no AS r_pass, s.last_name, s.first_name, s.middle_name, "
                         f"s.login, g.name AS gname "
                         f"FROM flag f JOIN attempt a ON a.id = f.attempt_id JOIN run r ON r.id = a.run_id "
                         f"JOIN user s ON s.id = f.user_id JOIN study_group g ON g.id = s.group_id "
                         f"WHERE f.kind = 'same_errors' AND s.group_id IN {_in(gids)} AND s.deleted_at IS NULL "
                         f"AND r.chapter_id = ? ORDER BY a.answered_at",
                         gids + [ch["id"]]):
        if f["task_key"] in b.mandatory:
            continue   # правка 30.12: обязательные вопросы у всех одинаковые — совпадения ничего не говорят
        # одно и то же задание и ответ в разные дни — разные строки: новая «волна», если пауза больше окна
        base = (f["task_key"], f["instance_no"], f["answer_sig"])
        cl = waves.get(base)
        gap = cl and (parse_iso(f["answered_at"]) - parse_iso(cl[1])).total_seconds() > 60 * locks.SAME_WINDOW_MIN
        cl = (cl[0] + (1 if gap else 0), f["answered_at"]) if cl else (0, f["answered_at"])
        waves[base] = cl
        k = base + (cl[0],)
        bb = bankmod.by_id(con, f["bank_version_id"])
        g = groups.setdefault(k, {"taskKey": f["task_key"], "group": f["gname"], "students": {}, "first": f["answered_at"],
                                  "last": f["answered_at"], "mode": f["mode"]})
        if f["user_id"] not in g["students"]:
            t = bb.task(f["task_key"])
            item = bb.item(f["task_key"], f["instance_no"])
            w = bb.wo.get(f["task_key"].split("/")[1]) if f["task_key"].count("/") >= 2 else None
            g["label"] = f"{'Работа ' + w['no'] + ' · ' if w else ''}№{t['no']} {bankmod.plain_rich(t['title'])}"
            g["answer"] = answer_text(bb, t, item, json.loads(f["response_json"]) if f["response_json"] else None,
                                      json.loads(f["marks_json"]) if f["marks_json"] else None)
            pw = bb.wo.get(f["r_wo"]) if f["r_wo"] else None
            g["students"][f["user_id"]] = {"id": f["user_id"], "login": f["login"], "name": _name(f), "at": f["answered_at"],
                                           "attemptId": f["attempt_id"],
                                           "place": flagsmod.place_label(f["mode"], str(pw["no"]) if pw else None,
                                                                         flagsmod.ch_number(bb, f["r_ch"]), f["task_no"],
                                                                         f["r_pass"] or 1)}
        g["first"] = min(g["first"], f["answered_at"])
        g["last"] = max(g["last"], f["answered_at"])
    rows = [{**{k: v for k, v in g.items() if k != "students"}, "students": sorted(g["students"].values(), key=lambda x: x["at"]),
             "count": len(g["students"])} for g in groups.values() if len(g["students"]) >= 2]
    rows.sort(key=lambda r: r["last"], reverse=True)
    # «цепочка»: пары студентов и сколько раз совпали; ≥ SAME_CHAIN_MIN — повышенный уровень
    pairs: dict = {}
    for r in rows:
        ss = r["students"]
        for i in range(len(ss)):
            for j in range(i + 1, len(ss)):
                a, b2 = sorted((ss[i], ss[j]), key=lambda x: x["id"])
                p = pairs.setdefault((a["id"], b2["id"]), {"a": {k: a[k] for k in ("id", "login", "name")},
                                                         "b": {k: b2[k] for k in ("id", "login", "name")}, "count": 0, "tasks": []})
                p["count"] += 1
                p["tasks"].append(r["label"])
    plist = sorted(pairs.values(), key=lambda p: -p["count"])
    for p in plist:
        p["high"] = p["count"] >= locks.SAME_CHAIN_MIN
    return 200, {"rows": rows[:300], "pairs": plist[:100], "windowMin": locks.SAME_WINDOW_MIN, "chainMin": locks.SAME_CHAIN_MIN}


def reset_run(req: Request):
    u = require_staff(req)
    con = req.con
    r = con.execute("SELECT * FROM run WHERE id = ?", (req.int_param("runId"),)).fetchone()
    if not r:
        raise not_found("Нет такого прохождения")
    require_student_of_mine(req, r["user_id"])
    con.execute("UPDATE run SET archived = 1 WHERE id = ?", (r["id"],))
    if r["mode"] == "train" and r["work_order_id"]:
        recompute_progress(con, r["user_id"], r["work_order_id"])
    audit(con, u["id"], "reset_run", f"run:{r['id']}")
    return 200, {"ok": True}


# ---------- аттестация и акты ----------
def act_check(req: Request):
    require_staff(req)
    con = req.con
    c = norm_code(req.params.get("code", ""))
    if len(c) != 10:
        return 200, {"valid": False}
    ea = con.execute("SELECT * FROM exam_attempt WHERE act_code = ?", (c[:5] + "-" + c[5:],)).fetchone()
    if not ea or act_code(con, ea) != ea["act_code"]:
        return 200, {"valid": False}
    owner = con.execute("SELECT group_id FROM user WHERE id = ?", (ea["user_id"],)).fetchone()
    if owner["group_id"] in teacher_group_ids(con, req.user):
        return 200, {"valid": True, "act": act_json(con, ea)}
    return 200, {"valid": True}


def set_oral(req: Request):
    """PUT /t/students/{userId}/oral {chapterId, points: 0..5 | null, noAnswer?: bool, comment?} (§26, §26.4) — устный
    ответ, третья оценка главы, балл от 0 до 5 (верх — oral.max в server/grading.json). noAnswer: true — «не ответил»:
    все результаты по главе аннулируются (данные не удаляются); points: null и без noAnswer — снять оценку/отметку
    («ждёт устного ответа»). Балл выше меньшей из оценок за лабы и аттестацию (в баллах) учитывается ограниченным
    (видно и введённое, и учтённое) — ответ несёт подсказку `hint`."""
    from .profile import chapter_final
    u = require_staff(req)
    con = req.con
    s = require_student_of_mine(req, req.int_param("userId"))
    body = req.json()
    b = bankmod.current(con)
    cid = body.get("chapterId")
    ch = b.chapter(cid if isinstance(cid, str) else "")
    no_answer = body.get("noAnswer", False)
    if "pct" in body:   # до 31.12.2026 (вечер) — проценты; шкала теперь 0..5
        raise bad("Устная оценка теперь балл от 0 до 5 (поле points)", field="points")
    points = body.get("points")
    top = grading.load()["oral"]["max"]
    if not isinstance(no_answer, bool):
        raise bad("noAnswer — true или false", field="noAnswer")
    if points is not None and (not isinstance(points, int) or isinstance(points, bool) or not 0 <= points <= top):
        raise bad(f"Устная оценка — целый балл от 0 до {top}", field="points")
    comment = opt_str(body, "comment", max_len=500, label="Комментарий")
    settle_exams(con, [s["id"]])
    old = grading.oral_row(con, s["id"], ch["id"])
    if no_answer:
        new = {"enteredPoints": None, "noAnswer": True}
    elif points is not None:
        new = {"enteredPoints": points, "noAnswer": False}
    else:
        new = None
    if new is None:
        con.execute("DELETE FROM oral_grade WHERE user_id = ? AND chapter_id = ?", (s["id"], ch["id"]))
    else:
        con.execute("INSERT INTO oral_grade(user_id, chapter_id, entered_points, legacy_pct, no_answer, comment, set_by, set_at) "
                    "VALUES (?, ?, ?, NULL, ?, ?, ?, ?) ON CONFLICT(user_id, chapter_id) DO UPDATE SET "
                    "entered_points = excluded.entered_points, legacy_pct = NULL, no_answer = excluded.no_answer, "
                    "comment = excluded.comment, set_by = excluded.set_by, set_at = excluded.set_at",
                    (s["id"], ch["id"], new["enteredPoints"], int(new["noAnswer"]), comment, u["id"], now()))
    fin = chapter_final(con, s["id"], ch)
    audit(con, u["id"], "oral_set", f"user:{s['id']}", {
        "chapter": ch["id"],
        "from": None if old is None else {"points": old["enteredPoints"], "noAnswer": old["noAnswer"]},
        "to": None if new is None else {"points": new["enteredPoints"], "noAnswer": new["noAnswer"]},
        "counted": fin["oral"]["countedPoints"], "cap": fin["oral"]["capPoints"], "max": top})
    return 200, {"final": fin, "hint": grading.cap_hint(fin)}
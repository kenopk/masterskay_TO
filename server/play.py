"""Студент: главы, наряды, бесконечный тест, задания, ответы, аттестация, акт (CONTRACT.md §4.2–4.3, §6, §7).

Правила:
- проверка — только здесь (server/checks.py); answer_json и имена зон цели в ответ студенту не попадают;
- попытка (attempt) после ответа неизменяема (триггер БД); повтор того же ответа — тот же результат (replayed);
- очередь run: done 0 — ждёт, 1 — решено, 2 — ушло на возврат другим вариантом, 3 — отвечено в аттестации.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math

from . import bank as bankmod
from . import checks, config
from .auth import audit, require_user
from .core import ApiError, Request, bad, canon, dumps, forbidden, ms_between, not_found, now, parse_iso

PENDING, SOLVED, REQUEUED, ANSWERED = 0, 1, 2, 3
MAX_ACTIONS = 2000
SERVER_SEQ = 1_000_000          # seq действий, записанных сервером (осмотр в diag); клиентские seq < этого
TOO_FAST_MS = 3000
SPRAY_MISSES = 5
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PHOTO_ENGINES = {"find", "label", "diag"}


# ---------- состояние прохождения ----------
def _queue(con, run_id: int):
    return con.execute("SELECT * FROM queue WHERE run_id = ? ORDER BY pos", (run_id,)).fetchall()


def _exam_attempt_of_run(con, run_id: int):
    return con.execute("SELECT * FROM exam_attempt WHERE run_id = ?", (run_id,)).fetchone()


def run_stats(con, run) -> dict:
    q = _queue(con, run["id"])
    atts = con.execute("SELECT task_key, result, is_return FROM attempt WHERE run_id = ? AND answered_at IS NOT NULL "
                       "ORDER BY id", (run["id"],)).fetchall()
    tasks = list(dict.fromkeys(r["task_key"] for r in q if not r["is_return"]))
    solved = {a["task_key"] for a in atts if a["result"] == "correct"}
    first: dict[str, str] = {}
    for a in atts:
        first.setdefault(a["task_key"], a["result"])
    first_ok = sum(1 for k, r in first.items() if r == "correct")
    if run["status"] == "closed" and tasks:
        ftp = round(100 * first_ok / len(tasks))
    else:
        ftp = round(100 * first_ok / len(first)) if first else None
    return {"queue": q, "tasks": tasks, "solved": solved, "correct": len(solved & set(tasks)),
            "returns": sum(1 for r in q if r["is_return"]), "position": sum(1 for r in q if r["done"]),
            "total": len(q), "firstTryPct": ftp}


def run_state(con, run) -> dict:
    st = run_stats(con, run)
    hide = False
    if run["mode"] == "exam":
        ea = _exam_attempt_of_run(con, run["id"])
        hide = not (ea and ea["finished_at"])
    return {"id": run["id"], "mode": run["mode"], "workOrderId": run["work_order_id"], "chapterId": run["chapter_id"],
            "status": run["status"], "position": st["position"], "total": st["total"],
            "correct": 0 if hide else st["correct"], "returns": 0 if hide else st["returns"],
            "firstTryPct": None if hide else st["firstTryPct"], "variant": run["variant"]}


def recompute_progress(con, user_id: int, wo_id: str) -> None:
    """Сводка наряда для К2/карточек из неархивных прохождений train (кэш, всегда выводится заново)."""
    runs = con.execute("SELECT * FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train' AND archived = 0 "
                       "ORDER BY id", (user_id, wo_id)).fetchall()
    if not runs:
        con.execute("DELETE FROM progress WHERE user_id = ? AND work_order_id = ?", (user_id, wo_id))
        return
    closed = [r for r in runs if r["status"] == "closed"]
    base = closed[0] if closed else runs[-1]
    st = run_stats(con, base)
    con.execute(
        "INSERT INTO progress(user_id, work_order_id, status, correct, total, first_try_pct, closed_at, returns, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(user_id, work_order_id) DO UPDATE SET status = excluded.status, "
        "correct = excluded.correct, total = excluded.total, first_try_pct = excluded.first_try_pct, "
        "closed_at = excluded.closed_at, returns = excluded.returns, updated_at = excluded.updated_at",
        (user_id, wo_id, "closed" if closed else "in_progress", st["correct"], len(st["tasks"]),
         base["first_try_pct"] if closed else st["firstTryPct"], min(r["closed_at"] for r in closed) if closed else None,
         st["returns"], now()))


# ---------- карточки глав и нарядов ----------
def wo_card(con, b, user_id: int, wo: dict) -> dict:
    p = con.execute("SELECT * FROM progress WHERE user_id = ? AND work_order_id = ?", (user_id, wo["id"])).fetchone()
    return {"id": wo["id"], "no": wo["no"], "title": wo["title"], "client": wo["client"], "request": wo["request"],
            "types": wo["types"], "taskCount": len(wo["tasks"]),
            "status": p["status"] if p else "not_started", "correct": p["correct"] if p else 0,
            "total": len(wo["tasks"]), "returns": p["returns"] if p else 0,
            "firstTryPct": (round(p["first_try_pct"]) if p and p["first_try_pct"] is not None else None),
            "closedAt": p["closed_at"] if p else None,
            "lectureId": wo.get("lectureId"),   # §12.4: наряд N.M ↔ лекция N.M (кнопка «Лекция» в наряде)
            "draft": bool(wo.get("draft"))}     # §12.6: в наряде есть задания-черновики  # §12.4: наряд N.M ↔ лекция N.M (кнопка «Лекция» в наряде)


def exam_summary(con, user_id: int, chapter_id: str) -> dict:
    rows = con.execute("SELECT ea.* FROM exam_attempt ea JOIN exam e ON e.id = ea.exam_id "
                       "WHERE ea.user_id = ? AND e.chapter_id = ? AND ea.finished_at IS NOT NULL ORDER BY ea.id",
                       (user_id, chapter_id)).fetchall()
    passed = [r for r in rows if r["passed"]]
    return {"rows": rows, "passed": bool(passed) if rows else None,
            "scorePct": max(round(r["score_pct"]) for r in rows) if rows else None,
            "completedAt": passed[0]["finished_at"] if passed else None,
            "last": rows[-1] if rows else None}


def _exam_open_for(con, user, chapter_id: str) -> bool:
    if user["group_id"] is None:
        return False
    t = now()
    for e in con.execute("SELECT * FROM exam WHERE group_id = ? AND chapter_id = ? AND opens_at <= ? AND closes_at > ?",
                         (user["group_id"], chapter_id, t, t)):
        n = con.execute("SELECT COUNT(*) FROM exam_attempt WHERE exam_id = ? AND user_id = ? AND finished_at IS NOT NULL",
                        (e["id"], user["id"])).fetchone()[0]
        if n < e["max_attempts"]:
            return True
    return False


def chapter_state(con, b, user, ch: dict) -> str:
    """§12.6: первая глава банка открыта; следующая — после допуска по предыдущей; preview — открыта без допуска."""
    if ch.get("preview"):
        return "open"
    prev = [c for c in b.chapters if c["no"] < ch["no"]]
    if not prev:
        return "open"
    last = max(prev, key=lambda c: c["no"])
    return "open" if exam_summary(con, user["id"], last["id"])["completedAt"] else "locked"


def _require_open(con, b, user, ch: dict) -> None:
    if user["role"] == "student" and chapter_state(con, b, user, ch) != "open":
        raise forbidden(f"Глава {ch['no']} откроется после аттестации главы {ch['no'] - 1}")


def chapter_card(con, b, user, ch: dict) -> dict:
    cards = [wo_card(con, b, user["id"], w) for w in ch["workOrders"]]
    closed = sum(1 for c in cards if c["status"] == "closed")
    ex = exam_summary(con, user["id"], ch["id"])
    return {"id": ch["id"], "no": ch["no"], "title": ch["title"], "room": ch["room"],
            "state": chapter_state(con, b, user, ch),
            "draft": ch.get("draft") or None, "preview": bool(ch.get("preview")),
            "progressPct": round(100 * closed / len(cards)) if cards else 0, "completedAt": ex["completedAt"],
            "attestation": {"available": _exam_open_for(con, user, ch["id"]), "passed": ex["passed"],
                            "scorePct": ex["scorePct"]}}


def chapters(req: Request):
    u = require_user(req)
    con = req.con
    b = bankmod.current(con)
    cards = [chapter_card(con, b, u, ch) for ch in b.chapters]
    for p in b.plan:
        cards.append({"id": f"plan-{p['no']}", "no": p["no"], "title": p["title"], "room": p.get("room", ""),
                      "state": p["state"], "progressPct": 0, "completedAt": None,
                      "attestation": {"available": False, "passed": None, "scorePct": None}})
    cards.sort(key=lambda c: c["no"])
    return 200, {"chapters": cards}


def chapter(req: Request):
    u = require_user(req)
    con = req.con
    b = bankmod.current(con)
    ch = b.chapter(req.params["chapterId"])
    bankmod.student_variant(con, u, ch["id"])
    card = chapter_card(con, b, u, ch)
    wos = {w["id"]: w for w in ch["workOrders"]}
    card.update({"pk": ch.get("pk", []),
                 # §12.6: есть ли тренировка и аттестация (у черновых глав их пока нет)
                 "hasEndless": bool((ch.get("endless") or {}).get("tasks")),
                 "hasAttestation": bool((ch.get("attestation") or {}).get("tasks")), "sections": [
        {"id": s["id"], "no": s["no"], "title": s["title"], "lecture": s.get("lecture"),
         "workOrders": [wo_card(con, b, u["id"], wos[w]) for w in s.get("workOrders", []) if w in wos]}
        for s in ch["sections"]]})
    return 200, {"chapter": card}


# ---------- прохождения ----------
def _own_run(req: Request, run_id: int):
    r = req.con.execute("SELECT * FROM run WHERE id = ? AND user_id = ?", (run_id, req.user["id"])).fetchone()
    if not r:
        raise not_found("Нет такого прохождения")
    return r


def _new_run(con, b, user, mode: str, chapter_id: str, wo_id: str | None, variant: int, keys: list[str],
             round_no: int = 1, item_variant=None) -> int:
    cur = con.execute("INSERT INTO run(user_id, bank_version_id, mode, chapter_id, work_order_id, round_no, variant, "
                      "started_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (user["id"], b.id, mode, chapter_id, wo_id, round_no, variant, now()))
    rid = cur.lastrowid
    con.executemany("INSERT INTO queue(run_id, pos, task_key, variant, is_return) VALUES (?, ?, ?, ?, 0)",
                    [(rid, i, k, item_variant or variant) for i, k in enumerate(keys)])
    return rid


def start_work_order(req: Request):
    u = require_user(req)
    con = req.con
    b = bankmod.current(con)
    wo = b.wo.get(req.params["woId"])
    if not wo:
        raise not_found("Нет такого наряда")
    ch = b.wo_chapter[wo["id"]]
    _require_open(con, b, u, ch)
    r = con.execute("SELECT * FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train' AND archived = 0 "
                    "AND status = 'in_progress' AND bank_version_id = ? ORDER BY id DESC LIMIT 1",
                    (u["id"], wo["id"], b.id)).fetchone()
    if not r:
        v = bankmod.student_variant(con, u, ch["id"])
        rid = _new_run(con, b, u, "train", ch["id"], wo["id"], v, wo["tasks"])
        r = con.execute("SELECT * FROM run WHERE id = ?", (rid,)).fetchone()
        recompute_progress(con, u["id"], wo["id"])
    return 200, {"run": run_state(con, r)}


def start_endless(req: Request):
    u = require_user(req)
    con = req.con
    b = bankmod.current(con)
    ch = b.chapter(req.params["chapterId"])
    _require_open(con, b, u, ch)
    pool = ch.get("endless") or {}
    keys = pool.get("tasks") or []
    if not keys:
        raise not_found("В главе нет бесконечного теста")
    r = con.execute("SELECT * FROM run WHERE user_id = ? AND chapter_id = ? AND mode = 'endless' AND archived = 0 "
                    "AND status = 'in_progress' AND bank_version_id = ? ORDER BY id DESC LIMIT 1",
                    (u["id"], ch["id"], b.id)).fetchone()
    if not r:
        v = bankmod.student_variant(con, u, ch["id"])
        last = con.execute("SELECT MAX(round_no) FROM run WHERE user_id = ? AND chapter_id = ? AND mode = 'endless'",
                           (u["id"], ch["id"])).fetchone()[0] or 0
        rnd = last + 1
        size = min(int(pool.get("roundSize", 10)), len(keys))
        chosen = sorted(keys, key=lambda k: (bankmod.H(f"round|{k}|{v}|{rnd}"), k))[:size]
        rid = _new_run(con, b, u, "endless", ch["id"], None, v, chosen, round_no=rnd,
                       item_variant=bankmod.return_variant(v, rnd - 1))
        r = con.execute("SELECT * FROM run WHERE id = ?", (rid,)).fetchone()
    return 200, {"run": run_state(con, r)}


def get_run(req: Request):
    require_user(req)
    r = _own_run(req, req.int_param("runId"))
    return 200, {"run": run_state(req.con, r)}


def _close_run(con, run) -> None:
    if run["status"] == "closed":
        return
    con.execute("UPDATE run SET status = 'closed', closed_at = ? WHERE id = ?", (now(), run["id"]))
    run2 = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
    ftp = run_stats(con, run2)["firstTryPct"]
    con.execute("UPDATE run SET first_try_pct = ? WHERE id = ?", (ftp, run["id"]))
    if run["mode"] == "train" and run["work_order_id"]:
        recompute_progress(con, run["user_id"], run["work_order_id"])


def _exam_time_over(con, run) -> bool:
    ea = _exam_attempt_of_run(con, run["id"])
    if not ea:
        return True
    if ea["finished_at"]:
        return True
    e = con.execute("SELECT closes_at FROM exam WHERE id = ?", (ea["exam_id"],)).fetchone()
    return now() >= e["closes_at"]


def attempt_view(con, b, run, att, total: int) -> dict:
    t = b.task(att["task_key"])
    item = b.item(att["task_key"], att["instance_no"])
    pub = item["public"]
    return {"id": att["id"], "runId": run["id"], "mode": run["mode"], "isReturn": bool(att["is_return"]),
            "task": {"key": t["key"], "no": att["queue_pos"] + 1, "of": total, "type": t["type"],
                     "engine": t["engine"], "level": t.get("level", ""), "pk": t.get("pk", []),
                     "title": pub.get("title") or t["title"], "sub": pub.get("sub", t.get("sub")),
                     "draft": bool(t.get("draft"))},  # §12.6: плашка «Черновик на проверку»
            "variant": att["variant"], "bankVersion": b.label, "hintLevel": att["hint_level"],
            "photo": b.photo_view(item["photo"]), "payload": pub["payload"]}


def _create_attempt(con, b, run, qrow, hint_level: int, inspected: str | None = None) -> int:
    inst = b.instance_for(qrow["task_key"], qrow["variant"])
    n = con.execute("SELECT COUNT(*) FROM attempt WHERE run_id = ? AND task_key = ?",
                    (run["id"], qrow["task_key"])).fetchone()[0]
    cur = con.execute(
        "INSERT INTO attempt(run_id, user_id, queue_pos, task_key, instance_no, variant, attempt_no, is_return, "
        "hint_level, shown_at, inspected_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (run["id"], run["user_id"], qrow["pos"], qrow["task_key"], inst, qrow["variant"], n + 1, qrow["is_return"],
         hint_level, now(), inspected))
    return cur.lastrowid


def next_task(req: Request):
    require_user(req)
    con = req.con
    run = _own_run(req, req.int_param("runId"))
    if run["archived"]:
        raise ApiError(409, "conflict", "Прохождение сброшено преподавателем — начни заново")
    if run["status"] == "in_progress" and run["mode"] == "exam" and _exam_time_over(con, run):
        _close_run(con, run)
        run = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
    if run["status"] == "closed":
        return 200, {"done": True, "run": run_state(con, run)}
    b = bankmod.by_id(con, run["bank_version_id"])
    q = _queue(con, run["id"])
    pending = [r for r in q if r["done"] == PENDING]
    if not pending:
        _close_run(con, run)
        run = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
        return 200, {"done": True, "run": run_state(con, run)}
    qrow = pending[0]
    att = con.execute("SELECT * FROM attempt WHERE run_id = ? AND queue_pos = ? AND answered_at IS NULL "
                      "ORDER BY id DESC LIMIT 1", (run["id"], qrow["pos"])).fetchone()
    if not att:
        wrong = con.execute("SELECT COUNT(*) FROM attempt WHERE run_id = ? AND queue_pos = ? AND answered_at IS NOT NULL",
                            (run["id"], qrow["pos"])).fetchone()[0]
        aid = _create_attempt(con, b, run, qrow, min(wrong, 2) if run["mode"] == "train" else 0)
        att = con.execute("SELECT * FROM attempt WHERE id = ?", (aid,)).fetchone()
    return 200, {"attempt": attempt_view(con, b, run, att, len(q))}


# ---------- ответ ----------
def _num01(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0 <= v <= 1


def validate_response(engine: str, payload: dict, resp) -> dict:
    if not isinstance(resp, dict):
        raise bad("response — объект", field="response")
    if engine == "find":
        marks = resp.get("marks")
        if not isinstance(marks, list) or len(marks) > 50 or not all(
                isinstance(m, dict) and _num01(m.get("x")) and _num01(m.get("y")) for m in marks):
            raise bad("marks — список точек {x, y} в долях 0..1", field="response")
        return {"marks": [{"x": float(m["x"]), "y": float(m["y"])} for m in marks]}
    if engine == "label":
        a = resp.get("assign")
        ids = {z["id"] for z in payload.get("zones", [])}
        if not isinstance(a, dict) or not all(isinstance(k, str) and isinstance(v, str) and k in ids for k, v in a.items()):
            raise bad("assign — {зона: подпись}", field="response")
        return {"assign": a}
    if engine == "diag":
        if not isinstance(resp.get("cause"), str) or not isinstance(resp.get("action"), str):
            raise bad("Выбери причину и действие", field="response")
        return {"cause": resp["cause"], "action": resp["action"]}
    if engine == "choice":
        sel = resp.get("selected")
        if not isinstance(sel, list) or len(sel) > 50 or not all(isinstance(s, str) for s in sel):
            raise bad("selected — список id", field="response")
        return {"selected": sel}
    if engine == "match":
        pairs = resp.get("pairs")
        if not isinstance(pairs, dict) or len(pairs) > 50 or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in pairs.items()):
            raise bad("pairs — {левый: правый}", field="response")
        return {"pairs": pairs}
    if engine in ("input", "uart"):
        v = resp.get("value")
        if not isinstance(v, str) or len(v) > 100:
            raise bad("value — строка до 100 символов", field="response")
        return {"value": v}
    raise bad("неизвестный движок")


def validate_actions(actions) -> list[dict]:
    if actions is None:
        return []
    if not isinstance(actions, list) or len(actions) > MAX_ACTIONS:
        raise bad(f"actions — список до {MAX_ACTIONS}", field="actions")
    out, seen = [], set()
    kinds = {"click", "unmark", "assign", "select", "input", "zoom", "inspect"}
    for a in actions:
        if not isinstance(a, dict):
            raise bad("action — объект", field="actions")
        seq, kind, t = a.get("seq"), a.get("kind"), a.get("tMs")
        if (not isinstance(seq, int) or isinstance(seq, bool) or not 0 <= seq < SERVER_SEQ or seq in seen
                or kind not in kinds or not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= t < 864e5):
            raise bad("action: seq (уникальный), kind, tMs", field="actions")
        seen.add(seq)
        x, y, z = a.get("x"), a.get("y"), a.get("zoom")
        if (x is not None and not _num01(x)) or (y is not None and not _num01(y)):
            raise bad("action: x, y в долях 0..1", field="actions")
        if z is not None and not (isinstance(z, (int, float)) and not isinstance(z, bool) and 0 < z <= 64):
            raise bad("action: zoom 0..64", field="actions")
        data = a.get("data")
        if data is not None and (not isinstance(data, dict) or len(dumps(data)) > 2000):
            raise bad("action: data — объект до 2 КБ", field="actions")
        out.append({"seq": seq, "kind": kind, "tMs": int(t), "x": x, "y": y, "zoom": z, "data": data})
    return out


def _zones_for(b, task: dict, item: dict) -> tuple[list[dict], int, int]:
    """Зоны для проверки и разбора: find — зоны фото; label — зоны из payload с именами из ключа."""
    ph = b.photos.get(item["photo"] or "")
    w, h = (ph["width"], ph["height"]) if ph else (1, 1)
    if task["engine"] == "label":
        names = item["answer"].get("zoneNames", {})
        return [{"id": z["id"], "name": names.get(z["id"], z["id"]), "poly": z["poly"]}
                for z in item["public"]["payload"].get("zones", [])], w, h
    return b.zone_list(item["photo"]), w, h


TEXT_BY_CODE = {
    "E-UART-MSB": "Похоже, биты прочитаны старшим вперёд. В UART первым после старт-бита идёт младший бит.",
    "E-DIAG-NOINSPECT": "Сначала осмотри нужные места — без осмотра вывод не засчитывается.",
}
TEXT_BY_ENGINE = {
    "label": "Не все зоны подписаны верно. Проверь каждую подпись.",
    "choice": "Неверно. Перечитай вопрос и подумай ещё раз.",
    "match": "Не все пары верные. Проверь каждую связь.",
    "input": "Неверно. Проверь расчёт и единицы.",
    "uart": "Неверно. Разбери кадр бит за битом.",
    "diag": "Причина или действие выбраны неверно. Сверь то, что увидел при осмотре.",
}


def _feedback(b, task, item, r: dict, level: int) -> dict:
    """Лестница ТАКТ. Тексты: takt1 экземпляра (find) → словарь МЕТОДИСТА errors.json по коду → общие фразы."""
    ans = item["answer"]
    engine = task["engine"]
    fb: dict = {"level": level, "text": ""}
    entry = b.error_codes.get(r.get("errorCode") or "") or {}
    takt = entry.get("takt") or {}
    if level == 0:
        fb["text"] = ans.get("okText") or "Верно."
        if engine == "find":
            fb["marks"] = [{"index": m["index"], "verdict": "hit", "zoneName": b.zone_name(item["photo"], m["zoneId"])}
                           for m in r.get("marks", [])]
        return fb
    if engine == "find":
        targets = set(ans["targets"])
        fb["marks"] = [{"index": m["index"], "verdict": "hit" if m["zoneId"] in targets else "miss",
                        "zoneName": b.zone_name(item["photo"], m["zoneId"])} for m in r.get("marks", [])]
        misses = [m["zoneId"] for m in r.get("marks", []) if m["zoneId"] not in targets]
        said = next((ans["takt1"][z] for z in misses if z in (ans.get("takt1") or {})), None)
        if said:
            text = said
        elif takt.get("1"):
            text = takt["1"]
        elif misses:
            names = list(dict.fromkeys(b.zone_name(item["photo"], z) for z in misses))
            text = "Ты отметил: " + ", ".join(names) + ". Это не то, что нужно."
        elif not r.get("marks"):
            text = "Ты ничего не отметил."
        else:
            text = "Найдено не всё. Посмотри на снимок ещё раз."
    else:
        text = takt.get("1") or TEXT_BY_CODE.get(r.get("errorCode") or "", TEXT_BY_ENGINE.get(engine, "Неверно."))
    lec = entry.get("lecture") or b.lecture_for(task["key"])
    if level == 2:
        if engine == "find" and ans.get("focus"):
            fb["focus"] = ans["focus"]
        if takt.get("2"):
            text += " " + takt["2"]
        elif engine == "find" and ans.get("focus"):
            text += " Подсказка: ищи в выделенной части снимка."
        elif lec:
            text += f" Подсказка: {lec['label']}."
    if level == 3:
        if lec:
            fb["lecture"] = lec
        if takt.get("3"):
            text += " " + takt["3"]
        else:
            text += " Задание вернётся позже в другом варианте." + (f" Повтори: {lec['label']}." if lec else "")
    fb["text"] = text
    return fb


def _own_attempt(req: Request, aid: int):
    a = req.con.execute("SELECT * FROM attempt WHERE id = ? AND user_id = ?", (aid, req.user["id"])).fetchone()
    if not a:
        raise not_found("Нет такого задания")
    return a


def answer(req: Request):
    require_user(req)
    con = req.con
    att = _own_attempt(req, req.int_param("attemptId"))
    run = con.execute("SELECT * FROM run WHERE id = ?", (att["run_id"],)).fetchone()
    body = req.json()
    b = bankmod.by_id(con, run["bank_version_id"])
    task = b.task(att["task_key"])
    item = b.item(att["task_key"], att["instance_no"])
    payload = item["public"]["payload"]
    resp = validate_response(task["engine"], payload, body.get("response"))
    if att["answered_at"]:  # повтор: тот же ответ → тот же результат, другой — конфликт
        if canon(resp) != att["response_json"]:
            raise ApiError(409, "conflict", "Ответ на это задание уже принят")
        stored = json.loads(att["feedback_json"])
        nxt = con.execute("SELECT id, hint_level FROM attempt WHERE run_id = ? AND queue_pos = ? AND id > ? ORDER BY id "
                          "LIMIT 1", (run["id"], att["queue_pos"], att["id"])).fetchone()
        if run["mode"] == "train" and stored.get("result") != "correct" and not stored.get("requeued") and nxt:
            stored["retry"] = {"attemptId": nxt["id"], "hintLevel": nxt["hint_level"]}
        stored.update({"run": run_state(con, run), "replayed": True})
        return 200, stored
    if run["archived"]:
        raise ApiError(409, "conflict", "Прохождение сброшено преподавателем — начни заново")
    if run["status"] == "closed":
        raise ApiError(409, "conflict", "Прохождение уже закрыто")
    qrow = con.execute("SELECT * FROM queue WHERE run_id = ? AND pos = ?", (run["id"], att["queue_pos"])).fetchone()
    newer = con.execute("SELECT 1 FROM attempt WHERE run_id = ? AND queue_pos = ? AND id > ?",
                        (run["id"], att["queue_pos"], att["id"])).fetchone()
    if qrow["done"] != PENDING or newer:
        raise ApiError(409, "conflict", "Это задание уже пройдено — открой следующее")
    if run["mode"] == "exam" and _exam_time_over(con, run):
        raise ApiError(409, "conflict", "Время аттестации вышло")
    actions = validate_actions(body.get("actions"))

    zones, w, h = _zones_for(b, task, item)
    ctx = {"zones": zones, "width": w, "height": h, "inspected": json.loads(att["inspected_json"] or "[]")}
    r = checks.check(task["engine"], payload, item["answer"], resp, ctx)
    t_now = now()
    duration = ms_between(att["shown_at"], t_now)

    # действия: каждый клик с зоной попадания (для разбора К4 и тепловой карты)
    prefer = item["answer"].get("targets", []) if task["engine"] == "find" else []
    tol = item["answer"].get("tol", checks.DEFAULT_TOL)
    misses = 0
    for a in actions:
        zid = None
        if a["x"] is not None and a["y"] is not None and zones:
            zid = checks.zone_at(a["x"], a["y"], zones, w, h, tol, prefer)
            if a["kind"] == "click" and task["engine"] == "find" and zid not in prefer:
                misses += 1
        elif isinstance(a["data"], dict) and isinstance(a["data"].get("zoneId"), str):
            zid = a["data"]["zoneId"][:40]
        con.execute("INSERT INTO action(attempt_id, seq, kind, t_ms, x, y, zoom, zone_id, data_json) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (att["id"], a["seq"], a["kind"], a["tMs"], a["x"], a["y"], a["zoom"], zid,
                     dumps(a["data"]) if a["data"] is not None else None))
    if task["engine"] in PHOTO_ENGINES and duration < TOO_FAST_MS:
        con.execute("INSERT INTO flag(user_id, run_id, attempt_id, kind, at, count, details_json) "
                    "VALUES (?, ?, ?, 'too_fast', ?, 1, ?)", (run["user_id"], run["id"], att["id"], t_now,
                                                              dumps({"ms": duration})))
    if misses >= SPRAY_MISSES:
        con.execute("INSERT INTO flag(user_id, run_id, attempt_id, kind, at, count, details_json) "
                    "VALUES (?, ?, ?, 'spray', ?, ?, NULL)", (run["user_id"], run["id"], att["id"], t_now, misses))
    marks_json = None
    if task["engine"] == "find":
        marks_json = dumps([{"index": m["index"], "x": resp["marks"][m["index"] - 1]["x"],
                             "y": resp["marks"][m["index"] - 1]["y"], "zoneId": m["zoneId"]} for m in r["marks"]])
    first_ms = min((a["tMs"] for a in actions), default=None)

    def save(result_obj: dict) -> None:
        con.execute("UPDATE attempt SET answered_at = ?, response_json = ?, result = ?, score = ?, error_code = ?, "
                    "feedback_json = ?, marks_json = ?, first_action_ms = ? WHERE id = ?",
                    (t_now, canon(resp), r["result"], r["score"], r["errorCode"], dumps(result_obj), marks_json,
                     first_ms, att["id"]))

    if run["mode"] == "exam":
        save({"accepted": True})
        con.execute("UPDATE queue SET done = ? WHERE run_id = ? AND pos = ?", (ANSWERED, run["id"], qrow["pos"]))
        return 200, {"accepted": True, "run": run_state(con, run)}

    retry = None
    requeued = False
    if r["result"] == "correct":
        level = 0
        con.execute("UPDATE queue SET done = ? WHERE run_id = ? AND pos = ?", (SOLVED, run["id"], qrow["pos"]))
    else:
        wrong_before = con.execute("SELECT COUNT(*) FROM attempt WHERE run_id = ? AND queue_pos = ? AND "
                                   "answered_at IS NOT NULL", (run["id"], qrow["pos"])).fetchone()[0]
        level = 1 if run["mode"] == "endless" else min(wrong_before + 1, 3)
        if run["mode"] == "endless" or level == 3:
            requeued = True
    fb = _feedback(b, task, item, r, level)
    if run["mode"] == "endless" and requeued:
        lec = b.lecture_for(task["key"])
        fb["text"] += " Вопрос вернётся в этом раунде в другом варианте."
        if lec:
            fb["lecture"] = lec
    result_obj = {"result": r["result"], "score": r["score"], "errorCode": r["errorCode"], "feedback": fb,
                  "retry": None, "requeued": requeued}
    if requeued:
        con.execute("UPDATE queue SET done = ? WHERE run_id = ? AND pos = ?", (REQUEUED, run["id"], qrow["pos"]))
        shown = {x["instance_no"] for x in con.execute(
            "SELECT DISTINCT instance_no FROM attempt WHERE run_id = ? AND task_key = ?", (run["id"], task["key"]))}
        base_v = qrow["variant"]
        vk = bankmod.pick_return(base_v, b.vmap[task["key"]], shown)
        pos = con.execute("SELECT MAX(pos) FROM queue WHERE run_id = ?", (run["id"],)).fetchone()[0] + 1
        con.execute("INSERT INTO queue(run_id, pos, task_key, variant, is_return) VALUES (?, ?, ?, ?, 1)",
                    (run["id"], pos, task["key"], vk))
    elif level in (1, 2):
        retry = level
    save(result_obj)  # retry в сохранённом виде — null: при повторе берётся из следующей попытки
    if retry is not None:  # новая попытка того же экземпляра со следующей ступенью подсказки
        aid = _create_attempt(con, b, run, qrow, retry, att["inspected_json"])
        result_obj = {**result_obj, "retry": {"attemptId": aid, "hintLevel": retry}}
    if not con.execute("SELECT 1 FROM queue WHERE run_id = ? AND done = 0", (run["id"],)).fetchone():
        _close_run(con, run)
    elif run["mode"] == "train" and run["work_order_id"]:
        recompute_progress(con, run["user_id"], run["work_order_id"])
    run = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
    return 200, {**result_obj, "run": run_state(con, run)}


def inspect(req: Request):
    require_user(req)
    con = req.con
    att = _own_attempt(req, req.int_param("attemptId"))
    if att["answered_at"]:
        raise ApiError(409, "conflict", "Ответ уже принят")
    run = con.execute("SELECT * FROM run WHERE id = ?", (att["run_id"],)).fetchone()
    if run["archived"] or run["status"] == "closed":
        raise ApiError(409, "conflict", "Прохождение закрыто")
    b = bankmod.by_id(con, run["bank_version_id"])
    task = b.task(att["task_key"])
    if task["engine"] != "diag":
        raise bad("Осмотр есть только в заданиях «Нет связи»")
    item = b.item(att["task_key"], att["instance_no"])
    pid = req.json().get("pointId")
    point = next((p for p in item["public"]["payload"].get("points", []) if p["id"] == pid), None)
    if not isinstance(pid, str) or point is None:
        raise bad("Нет такой точки осмотра", field="pointId")
    fact = (item["answer"].get("facts") or {}).get(pid) or {"text": "Ничего необычного.", "norm": True}
    inspected = json.loads(att["inspected_json"] or "[]")
    if pid not in inspected:
        inspected.append(pid)
        con.execute("UPDATE attempt SET inspected_json = ? WHERE id = ?", (dumps(inspected), att["id"]))
        con.execute("INSERT INTO action(attempt_id, seq, kind, t_ms, zone_id, data_json) VALUES (?, ?, 'inspect', ?, ?, ?)",
                    (att["id"], SERVER_SEQ + len(inspected), max(0, ms_between(att["shown_at"], now())), pid,
                     dumps({"pointId": pid})))
    return 200, {"fact": {"pointId": pid, "label": point["label"], "text": fact["text"], "norm": bool(fact.get("norm")),
                          "extra": fact.get("extra")}}


def events(req: Request):
    require_user(req)
    con = req.con
    run = _own_run(req, req.int_param("runId"))
    evs = req.json().get("events")
    if not isinstance(evs, list) or len(evs) > 200:
        raise bad("events — список до 200", field="events")
    att = con.execute("SELECT id FROM attempt WHERE run_id = ? AND answered_at IS NULL ORDER BY id DESC LIMIT 1",
                      (run["id"],)).fetchone()
    n = 0
    for e in evs:
        if not isinstance(e, dict) or e.get("kind") not in ("tab_hidden", "tab_visible", "copy", "paste"):
            raise bad("событие: kind tab_hidden|tab_visible|copy|paste", field="events")
        if e["kind"] == "tab_visible":
            continue
        at = e.get("at") if isinstance(e.get("at"), str) and parse_iso(e.get("at")) else now()
        data = e.get("data")
        con.execute("INSERT INTO flag(user_id, run_id, attempt_id, kind, at, count, details_json) VALUES (?, ?, ?, ?, ?, 1, ?)",
                    (run["user_id"], run["id"], att["id"] if att else None, e["kind"], at,
                     dumps(data)[:500] if isinstance(data, dict) else None))
        n += 1
    return 200, {"ok": True}


# ---------- аттестация ----------
def norm_code(code: str) -> str:
    c = (code or "").upper().replace(" ", "").replace("-", "")
    return c.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))


def code_hash(code: str) -> str:
    return hashlib.sha256(norm_code(code).encode("ascii", "ignore")).hexdigest()


def exam_state(con, ea) -> dict:
    run = con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone()
    e = con.execute("SELECT * FROM exam WHERE id = ?", (ea["exam_id"],)).fetchone()
    q = _queue(con, run["id"])
    return {"id": ea["id"], "runId": run["id"], "chapterId": run["chapter_id"], "total": len(q),
            "answered": sum(1 for r in q if r["done"]), "startedAt": ea["started_at"], "closesAt": e["closes_at"],
            "timePerTaskSec": None}


def attestation_join(req: Request):
    u = require_user(req)
    con = req.con
    code = req.json().get("code")
    if not isinstance(code, str) or not (4 <= len(code) <= 20):
        raise ApiError(400, "code_invalid", "Неверный или просроченный код")
    t = now()
    e = con.execute("SELECT * FROM exam WHERE code_sha256 = ? AND opens_at <= ? AND closes_at > ?",
                    (code_hash(code), t, t)).fetchone()
    if not e or u["group_id"] != e["group_id"]:
        raise ApiError(400, "code_invalid", "Неверный или просроченный код")
    ea = con.execute("SELECT * FROM exam_attempt WHERE exam_id = ? AND user_id = ? AND finished_at IS NULL",
                     (e["id"], u["id"])).fetchone()
    if not ea:
        n = con.execute("SELECT COUNT(*) FROM exam_attempt WHERE exam_id = ? AND user_id = ?",
                        (e["id"], u["id"])).fetchone()[0]
        if n >= e["max_attempts"]:
            raise ApiError(409, "conflict", "Попытки аттестации по этому коду исчерпаны")
        b = bankmod.current(con)
        ch = b.chapter(e["chapter_id"])
        pool = ch.get("attestation") or {}
        keys = pool.get("tasks") or []
        if not keys:
            raise not_found("В главе нет аттестации")
        v = bankmod.student_variant(con, u, ch["id"])
        # черновики и «факт на проверку» — в последнюю очередь (CONTRACT §6, SCHEMA.md: в аттестацию колледжа не брать)
        chosen = sorted(keys, key=lambda k: (bool(b.task(k).get("draft") or b.task(k).get("verify")),
                                             bankmod.H(f"exam|{k}|{v}"), k))[:int(pool.get("size", 20))]
        rid = _new_run(con, b, u, "exam", ch["id"], None, v, chosen)
        cur = con.execute("INSERT INTO exam_attempt(exam_id, user_id, run_id, started_at) VALUES (?, ?, ?, ?)",
                          (e["id"], u["id"], rid, t))
        audit(con, u["id"], "exam_join", f"exam:{e['id']}")
        ea = con.execute("SELECT * FROM exam_attempt WHERE id = ?", (cur.lastrowid,)).fetchone()
    return 200, {"exam": exam_state(con, ea)}


def act_code(con, ea) -> str:
    key = bankmod.setting(con, "act_key", "KSIK_ACT_KEY").encode("utf-8")
    u = con.execute("SELECT * FROM user WHERE id = ?", (ea["user_id"],)).fetchone()
    g = con.execute("SELECT name FROM study_group WHERE id = ?", (u["group_id"],)).fetchone() if u["group_id"] else None
    run = con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone()
    s = "|".join(str(x) for x in ("act", "v1", ea["id"], u["login"], u["last_name"], u["first_name"],
                                    u["middle_name"] or "", g["name"] if g else "", run["chapter_id"],
                                    ea["finished_at"], run["variant"], round(ea["score_pct"])))
    n = int.from_bytes(hmac.new(key, s.encode("utf-8"), hashlib.sha256).digest()[:7], "big") >> 6  # 50 бит
    chars = "".join(CROCKFORD[(n >> (5 * i)) & 31] for i in reversed(range(10)))
    return chars[:5] + "-" + chars[5:]


def exam_result(con, ea) -> dict | None:
    if not ea["finished_at"]:
        return None
    run = con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone()
    b = bankmod.by_id(con, run["bank_version_id"])
    q = _queue(con, run["id"])
    res = {r["queue_pos"]: r["result"] for r in con.execute(
        "SELECT queue_pos, result FROM attempt WHERE run_id = ? AND answered_at IS NOT NULL", (run["id"],))}
    wrong = [{"no": r["pos"] + 1, "lecture": b.lecture_for(r["task_key"])} for r in q if res.get(r["pos"]) != "correct"]
    pass_pct = config.admit_pct((b.chapter(run["chapter_id"]).get("attestation") or {}).get("passPct"))
    return {"examAttemptId": ea["id"], "scorePct": round(ea["score_pct"]), "correct": len(q) - len(wrong),
            "total": len(q), "passPct": pass_pct, "passed": bool(ea["passed"]), "wrong": wrong,
            "actId": ea["id"] if ea["passed"] else None, "finishedAt": ea["finished_at"]}


def _own_exam_attempt(req: Request, eid: int):
    ea = req.con.execute("SELECT * FROM exam_attempt WHERE id = ? AND user_id = ?", (eid, req.user["id"])).fetchone()
    if not ea:
        raise not_found("Нет такой аттестации")
    return ea


def attestation_finish(req: Request):
    require_user(req)
    con = req.con
    ea = _own_exam_attempt(req, req.int_param("examAttemptId"))
    if not ea["finished_at"]:
        run = con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone()
        b = bankmod.by_id(con, run["bank_version_id"])
        q = _queue(con, run["id"])
        correct = con.execute("SELECT COUNT(*) FROM attempt WHERE run_id = ? AND result = 'correct'",
                              (run["id"],)).fetchone()[0]
        pct = round(100 * correct / len(q)) if q else 0
        pass_pct = config.admit_pct((b.chapter(run["chapter_id"]).get("attestation") or {}).get("passPct"))
        t = now()
        con.execute("UPDATE exam_attempt SET finished_at = ?, score_pct = ?, passed = ? WHERE id = ?",
                    (t, pct, int(pct >= pass_pct), ea["id"]))
        _close_run(con, run)
        ea = con.execute("SELECT * FROM exam_attempt WHERE id = ?", (ea["id"],)).fetchone()
        if ea["passed"]:
            con.execute("UPDATE exam_attempt SET act_code = ? WHERE id = ?", (act_code(con, ea), ea["id"]))
            ea = con.execute("SELECT * FROM exam_attempt WHERE id = ?", (ea["id"],)).fetchone()
        audit(con, ea["user_id"], "exam_finish", f"exam_attempt:{ea['id']}", {"scorePct": pct})
    return 200, {"result": exam_result(con, ea)}


def attestation_get(req: Request):
    require_user(req)
    ea = _own_exam_attempt(req, req.int_param("examAttemptId"))
    return 200, {"exam": exam_state(req.con, ea), "result": exam_result(req.con, ea)}


def oral_questions(con, b, run, ch: dict) -> list[str]:
    """Вопросы устной защиты по своему варианту (М08): из oral.json МЕТОДИСТА по заданиям, которые студент
    решал (сначала с ошибкой), выбор детерминирован по варианту; не хватило — общий вопрос по заданию."""
    v = run["variant"]
    res: dict[str, list] = {}
    inst: dict[str, int] = {}
    for a in con.execute("SELECT a.task_key, a.result, a.instance_no FROM attempt a JOIN run r ON r.id = a.run_id "
                         "WHERE r.user_id = ? AND r.chapter_id = ? AND a.answered_at IS NOT NULL AND r.archived = 0 "
                         "ORDER BY a.id", (run["user_id"], ch["id"])):
        res.setdefault(a["task_key"], []).append(a["result"])
        inst.setdefault(a["task_key"], a["instance_no"])
    if not res:
        res = {r["task_key"]: [] for r in _queue(con, run["id"])}
    oral = b.oral.get(ch["id"]) or {}
    pick = int(oral.get("pick", 3)) or 3

    def fill(text: str, key: str) -> str:
        t = b.task(key) if key in b.tasks else None
        title = t["title"] if t else ""
        if t and key in inst:
            title = b.item(key, inst[key])["public"].get("title") or title
        return text.replace("{variant}", f"{v:03d}").replace("{instance}", title)

    had_error = lambda k: any(x != "correct" for x in res.get(k, []))
    cands = [q for q in oral.get("questions", []) if q.get("task") in res]
    cands.sort(key=lambda q: (not had_error(q["task"]), bankmod.H(f"oral|{q.get('id')}|{v}")))
    out, used = [], set()
    for q in cands:  # не больше одного вопроса на задание, пока хватает заданий
        if q["task"] not in used and len(out) < pick:
            out.append(fill(q["text"], q["task"]))
            used.add(q["task"])
    for q in cands:
        if len(out) >= pick:
            break
        t = fill(q["text"], q["task"])
        if t not in out:
            out.append(t)
    for k in sorted(res, key=lambda k: (not had_error(k), bankmod.H(f"oral|{k}|{v}"))):
        if len(out) >= pick:
            break
        if k in b.tasks and k not in used:
            out.append(f"Вариант {v:03d}: «{b.task(k)['title']}» — объясни, как решал и почему ответ такой.")
            used.add(k)
    return out


def act_json(con, ea) -> dict:
    run = con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone()
    b = bankmod.by_id(con, run["bank_version_id"])
    ch = b.chapter(run["chapter_id"])
    u = con.execute("SELECT * FROM user WHERE id = ?", (ea["user_id"],)).fetchone()
    g = con.execute("SELECT name FROM study_group WHERE id = ?", (u["group_id"],)).fetchone()
    wos = [wo_card(con, b, u["id"], w) for w in ch["workOrders"]]
    return {"id": ea["id"], "code": ea["act_code"],
            "student": {"last": u["last_name"], "first": u["first_name"], "middle": u["middle_name"]},
            "group": g["name"] if g else "", "chapter": ch["title"], "date": ea["finished_at"], "variant": run["variant"],
            "scorePct": round(ea["score_pct"]),
            "workOrders": [{"no": w["no"], "title": w["title"], "firstTryPct": w["firstTryPct"]} for w in wos],
            "oral": {"questions": oral_questions(con, b, run, ch),
                     "ok": None if ea["oral_ok"] is None else bool(ea["oral_ok"]), "comment": ea["oral_comment"]}}


def act_get(req: Request):
    from .auth import teacher_group_ids
    u = require_user(req)
    con = req.con
    ea = con.execute("SELECT * FROM exam_attempt WHERE id = ? AND act_code IS NOT NULL", (req.int_param("actId"),)).fetchone()
    if not ea:
        raise not_found("Нет такого акта")
    if ea["user_id"] != u["id"]:
        owner = con.execute("SELECT group_id FROM user WHERE id = ?", (ea["user_id"],)).fetchone()
        if u["role"] not in ("teacher", "admin") or owner["group_id"] not in teacher_group_ids(con, u):
            raise not_found("Нет такого акта")
    return 200, {"act": act_json(con, ea)}

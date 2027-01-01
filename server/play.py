"""Студент: главы, работы, бесконечный тест, задания, ответы, аттестация, акт (CONTRACT.md §4.2–4.3, §6, §7).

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
import re
from datetime import timedelta

from . import bank as bankmod
from . import checks, config, flags, guard, locks, photos, pick, schedule, settings, timing
from . import checks12  # раунд B 30.12: движки работы 1.2
from .auth import audit, require_user
from .core import ApiError, Request, bad, canon, dumps, forbidden, iso, ms_between, not_found, now, parse_iso

PENDING, SOLVED, REQUEUED, ANSWERED = 0, 1, 2, 3
MAX_ACTIONS = 2000
SERVER_SEQ = 1_000_000          # seq действий, записанных сервером (осмотр в diag); клиентские seq < этого
TOO_FAST_MS = 3000
SPRAY_MISSES = 5
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PHOTO_ENGINES = {"find", "label", "diag", "series"}
GONE_FROM_RUN = "В работе теперь 100 заданий — этого задания в твоём прохождении больше нет. Открой задание по номеру."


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
    # правка 30.12: обязательные вопросы в «% с первой попытки» не входят (если в работе есть и обычные)
    mand = locks.mandatory_of(con, run)
    base = [k for k in tasks if k not in mand] or tasks
    bset = set(base)
    first_ok = sum(1 for k, r in first.items() if r == "correct" and k in bset)
    answered = sum(1 for k in first if k in bset)
    if run["status"] == "closed" and base:
        ftp = round(100 * first_ok / len(base))
    else:
        ftp = round(100 * first_ok / answered) if answered else None
    return {"queue": q, "tasks": tasks, "solved": solved, "correct": len(solved & set(tasks)),
            "returns": sum(1 for r in q if r["is_return"]), "position": sum(1 for r in q if r["done"]),
            "total": len(q), "firstTryPct": ftp,
            "mandatory": locks.mandatory_summary(con, run, tasks, first) if mand else None}


def slot_keys(q) -> list[str]:
    """Номера заданий для навигации: каждое задание прохождения — один номер (возврат другим вариантом — тот же номер)."""
    return list(dict.fromkeys(r["task_key"] for r in q if not r["is_return"]))


def slots_json(con, run, q=None) -> list[dict]:
    """§13.1: состояние каждого номера. Тренировка: solved / retry (была ошибка, ответить заново) / draft / todo.
    Аттестация (до и после сдачи): answered (есть ответ) / todo — без верно/неверно."""
    q = q if q is not None else _queue(con, run["id"])
    keys = slot_keys(q)
    atts = con.execute("SELECT a.id, a.task_key, a.queue_pos, a.result, a.answered_at, d.attempt_id AS has_draft "
                       "FROM attempt a LEFT JOIN answer_draft d ON d.attempt_id = a.id WHERE a.run_id = ? ORDER BY a.id",
                       (run["id"],)).fetchall()
    by: dict[str, list] = {}
    for a in atts:
        by.setdefault(a["task_key"], []).append(a)
    mand = locks.mandatory_of(con, run)
    b = bankmod.by_id(con, run["bank_version_id"])
    out = []
    for i, k in enumerate(keys):
        lst = by.get(k, [])
        if run["mode"] == "exam":
            st = "answered" if any(a["has_draft"] or a["answered_at"] for a in lst) else "todo"
        elif any(a["result"] == "correct" for a in lst):
            st = "solved"
        elif any(a["answered_at"] for a in lst):
            st = "retry"
        elif any(a["has_draft"] and not a["answered_at"] for a in lst):
            st = "draft"
        else:
            st = "todo"
        slot = {"no": i + 1, "status": st}
        t = b.tasks.get(k)
        if t is not None and not pick.is_interactive(t.get("engine")):
            slot["text"] = True   # §28: текстовый вопрос — без ответа (хоть какого-то) работу не закончить
        if k in mand:   # правка 30.12: обязательный вопрос; firstOk — решён с первой попытки (None — ещё не отвечен)
            fa = next((a for a in lst if a["answered_at"]), None)
            slot.update({"mandatory": True, "firstOk": None if fa is None else fa["result"] == "correct"})
        out.append(slot)
    return out


def text_todo(slots: list[dict], exam: bool = False) -> list[int]:
    """§28: номера текстовых вопросов прохождения, на которые ещё нет ответа (верного или нет). Работа — нет проверенного
    ответа (todo / draft), аттестация — нет ответа вовсе (todo)."""
    left = ("todo",) if exam else ("todo", "draft")
    return [x["no"] for x in slots if x.get("text") and x["status"] in left]


def text_todo_text(nos: list[int]) -> str:
    n = len(nos)
    w = "вопрос" if n % 10 == 1 and n % 100 != 11 else "вопроса" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "вопросов"
    return f"Осталось ответить на {n} {w}: № " + ", ".join(str(x) for x in nos[:12]) + ("…" if n > 12 else "")


def run_state(con, run) -> dict:
    st = run_stats(con, run)
    hide = False
    if run["mode"] == "exam":
        ea = _exam_attempt_of_run(con, run["id"])
        hide = not (ea and ea["finished_at"])
    return {"id": run["id"], "mode": run["mode"], "workOrderId": run["work_order_id"], "chapterId": run["chapter_id"],
            "status": run["status"], "position": st["position"], "total": st["total"],
            "correct": 0 if hide else st["correct"], "returns": 0 if hide else st["returns"],
            "firstTryPct": None if hide else st["firstTryPct"], "variant": run["variant"],
            "slots": slots_json(con, run, st["queue"]), "timer": timing.timer_json(con, run),
            "pass": run["pass_no"],   # §14.2: номер прохождения работы (1 — первое, 2.. — «Пройти заново»)
            **({"mandatory": st["mandatory"]} if st.get("mandatory") else {})}   # правка 30.12: обязательные вопросы


def recompute_progress(con, user_id: int, wo_id: str) -> None:
    """Сводка работы для К2/карточек из неархивных прохождений train (кэш, всегда выводится заново)."""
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


# ---------- карточки глав и работ ----------
def _train_runs(con, user_id: int, wo_id: str):
    return con.execute("SELECT * FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train' AND archived = 0 "
                       "ORDER BY id", (user_id, wo_id)).fetchall()


def retake_info(con, user, runs, lock: dict | None = None) -> dict:
    """§14.2: сколько раз уже проходил заново, лимит, можно ли сейчас (работа закрыта, нет начатого, лимит не исчерпан).
    §17: работа зачтена на 80 % — нельзя (открывает преподаватель: прохождения уходят в архив, счёт начинается заново)."""
    used = sum(1 for r in runs if r["pass_no"] > 1)
    limit = schedule.retake_limit(con, user["group_id"] if user else None)
    cur = runs[-1] if runs else None
    return {"used": used, "limit": limit, "left": max(0, limit - used),
            "available": bool(cur and cur["status"] == "closed" and used < limit and not (lock and lock["locked"]))}


def wo_card(con, b, user_id: int, wo: dict) -> dict:
    p = con.execute("SELECT * FROM progress WHERE user_id = ? AND work_order_id = ?", (user_id, wo["id"])).fetchone()
    user = con.execute("SELECT id, role, group_id FROM user WHERE id = ?", (user_id,)).fetchone()
    runs = _train_runs(con, user_id, wo["id"])
    acc = schedule.access(con, user, "wo", wo["id"])   # §14.3: открыт / откроется / закрыт (по серверному времени)
    lock = locks.lock_state(con, user_id, wo["id"], runs)   # §17: закрыта на 80 % — открыть может только преподаватель
    rt = retake_info(con, user, runs, lock)
    rt["available"] = rt["available"] and acc["state"] == "open"
    return {"id": wo["id"], "no": wo["no"], "title": wo["title"], "client": wo["client"], "request": wo["request"],
            "types": wo["types"], "taskCount": per_run(wo),   # §27: выдаётся за прохождение (база — bankCount)
            "bankCount": len(wo["tasks"]),
            **({"mandatoryCount": len(wo["mandatory"])} if wo.get("mandatory") else {}),   # правка 30.12
            "status": p["status"] if p else "not_started", "correct": p["correct"] if p else 0,
            "total": p["total"] if p and p["total"] else per_run(wo), "returns": p["returns"] if p else 0,
            "firstTryPct": (round(p["first_try_pct"]) if p and p["first_try_pct"] is not None else None),
            "closedAt": p["closed_at"] if p else None,
            "lectureId": wo.get("lectureId"),   # §12.4: работа N.M ↔ лекция N.M (кнопка «Лекция» в работе)
            "draft": bool(wo.get("draft")),     # §12.6: в работе есть задания-черновики
            "access": acc, "retake": rt, "lock": lock,
            "pass": runs[-1]["pass_no"] if runs else 0,
            "passes": [{"no": r["pass_no"], "status": r["status"], "startedAt": r["started_at"], "closedAt": r["closed_at"],
                        "firstTryPct": round(r["first_try_pct"]) if r["first_try_pct"] is not None else None} for r in runs]}


def exam_summary(con, user_id: int, chapter_id: str) -> dict:
    rows = con.execute("SELECT ea.* FROM exam_attempt ea JOIN exam e ON e.id = ea.exam_id "
                       "WHERE ea.user_id = ? AND e.chapter_id = ? AND ea.finished_at IS NOT NULL ORDER BY ea.id",
                       (user_id, chapter_id)).fetchall()
    passed = [r for r in rows if r["passed"]]
    return {"rows": rows, "passed": bool(passed) if rows else None,
            "scorePct": max(round(r["score_pct"]) for r in rows) if rows else None,
            "completedAt": passed[0]["finished_at"] if passed else None,
            "last": rows[-1] if rows else None}


def _exam_session(con, user, chapter_id: str, create: bool = False):
    """§26: строка exam текущего окна аттестации группы (по расписанию) или None, если аттестация закрыта."""
    w = schedule.exam_window(con, user, chapter_id)
    if not w:
        return None
    e = con.execute("SELECT * FROM exam WHERE group_id = ? AND chapter_id = ? AND opens_at = ? ORDER BY id LIMIT 1",
                    (user["group_id"], chapter_id, w["opensAt"])).fetchone()
    if e is None and create:
        cur = con.execute("INSERT INTO exam(group_id, chapter_id, teacher_id, opens_at, closes_at, max_attempts) "
                          "VALUES (?, ?, ?, ?, ?, 1)", (user["group_id"], chapter_id, w["teacherId"], w["opensAt"], w["closesAt"]))
        e = con.execute("SELECT * FROM exam WHERE id = ?", (cur.lastrowid,)).fetchone()
    elif e is not None and e["closes_at"] != w["closesAt"]:
        con.execute("UPDATE exam SET closes_at = ? WHERE id = ?", (w["closesAt"], e["id"]))
        e = con.execute("SELECT * FROM exam WHERE id = ?", (e["id"],)).fetchone()
    return e if e is not None else {"id": None, "max_attempts": 1}


def _exam_open_for(con, user, chapter_id: str) -> bool:
    """Аттестация открыта расписанием и в этой сессии у студента ещё есть попытка (одна на сессию)."""
    if user["role"] != "student" or user["group_id"] is None:
        return False
    e = _exam_session(con, user, chapter_id)
    if not e:
        return False
    if e["id"] is None:
        return True
    n = con.execute("SELECT COUNT(*) FROM exam_attempt WHERE exam_id = ? AND user_id = ? AND finished_at IS NOT NULL",
                    (e["id"], user["id"])).fetchone()[0]
    return n < e["max_attempts"]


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
    exam_acc = schedule.access(con, user, "exam", ch["id"])   # §14.3
    return {"id": ch["id"], "no": ch["no"], "title": ch["title"], "room": ch["room"],
            "state": chapter_state(con, b, user, ch),
            "draft": ch.get("draft") or None, "preview": bool(ch.get("preview")),
            "headerPhoto": ch.get("headerPhoto"),   # правка 30.12: предмет в цифре шапки (None — общий DDR4)
            "progressPct": round(100 * closed / len(cards)) if cards else 0, "completedAt": ex["completedAt"],
            "attestation": {"available": _exam_open_for(con, user, ch["id"]) and exam_acc["state"] == "open",
                            "passed": ex["passed"], "scorePct": ex["scorePct"], "access": exam_acc,
                            "inProgress": _exam_in_progress(con, user["id"], ch["id"])}}


def fit_user_runs(con, b, u) -> None:
    """§28: идущие прохождения работ со старым числом заданий — на perRun уже при показе глав (баннер «Продолжить» и
    карточки — «из 100»): не начатое — в архив (новое выдастся при входе в работу), начатое — fit_run."""
    if u["role"] != "student":
        return
    for r in con.execute("SELECT * FROM run WHERE user_id = ? AND mode = 'train' AND archived = 0 AND status = 'in_progress' "
                         "AND bank_version_id = ? AND work_order_id IS NOT NULL", (u["id"], b.id)).fetchall():
        wo = b.wo.get(r["work_order_id"])
        if not wo or not off_plan(con, b, wo, r):   # §28/§29: больше perRun или не по корзинам
            continue
        if _untouched(con, r):
            con.execute("UPDATE run SET archived = 1 WHERE id = ?", (r["id"],))
            audit(con, u["id"], "run_repick", f"run:{r['id']}", {"workOrder": wo["id"], "was": len(slot_keys(_queue(con, r["id"])))})
            recompute_progress(con, u["id"], wo["id"])
        else:
            fit_run(con, b, u, wo, r)


def chapters(req: Request):
    u = require_user(req)
    con = req.con
    settle_exams(con, [u["id"]])
    b = bankmod.current(con)
    fit_user_runs(con, b, u)   # §28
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
    settle_exams(con, [u["id"]])
    b = bankmod.current(con)
    fit_user_runs(con, b, u)   # §28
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
             round_no: int = 1, item_variant=None, pass_no: int = 1) -> int:
    cur = con.execute("INSERT INTO run(user_id, bank_version_id, mode, chapter_id, work_order_id, round_no, variant, "
                      "started_at, pass_no) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (user["id"], b.id, mode, chapter_id, wo_id, round_no, variant, now(), pass_no))
    rid = cur.lastrowid
    con.executemany("INSERT INTO queue(run_id, pos, task_key, variant, is_return) VALUES (?, ?, ?, ?, 0)",
                    [(rid, i, k, item_variant or variant) for i, k in enumerate(keys)])
    return rid


# ---------- правка 31.12 (§27): 100 заданий за прохождение ----------
def per_run(wo: dict) -> int:
    return int(wo.get("perRun") or len(wo["tasks"]))


def run_keys(con, b, user, wo: dict, pass_no: int, reopens: int, keep: list[str] | None = None) -> list[str]:
    """Задания нового прохождения (server/pick.py): все обязательные, 70 интерактивных + 30 текстовых, по участкам лекции,
    сначала невиденные студентом задания и задания с невиденными фото; порядок — вперемешку (pick.mix, §28).
    keep — уже отвеченные задания при переводе прохождения на 100 (идут первыми). В работе ≤ perRun заданий — все."""
    keys = [k for k in wo["tasks"] if k in b.tasks]
    n = per_run(wo)
    if len(keys) <= n:
        return keys
    seen = {r[0] for r in con.execute("SELECT DISTINCT task_key FROM attempt WHERE user_id = ?", (user["id"],))}
    pseen = photos.seen_map(con, user["id"])
    stale = set()
    for k in keys:
        pics = [b.photos_of(b.items[(k, i)]) for i in b.instances.get(k, [])]
        pics = [ps for ps in pics if ps]
        if pics and not any(all(p not in pseen for p in ps) for ps in pics):
            stale.add(k)
    seed = f"pick|{user['id']}|{wo['id']}|{pass_no}|{reopens}"
    info: dict = {}
    chosen = pick.pick(keys, b.tasks, n, seed, seen, stale, keep=keep, buckets=wo.get("buckets") or None, info=info,
                       kinds=wo.get("bucketKinds"))
    if info.get("short") or info.get("borrowed"):
        # §29: в корзине заданий меньше её числа — добрано из других корзин того же типа (видно в журнале аудита)
        audit(con, user["id"], "pick_short", f"wo:{wo['id']}", {"workOrder": wo["id"], **info})
    return pick.mix(chosen, b.tasks, seed, head=keep)


def off_plan(con, b, wo: dict, run, rk: list[str] | None = None) -> bool:
    """Прохождение выдано не по нынешним правилам: заданий больше perRun (до §27) или не по корзинам работы
    (до §29 — по 70/30). Такое при входе переводится: не начатое — заново, начатое — fit_run (ответы сохраняются)."""
    rk = rk if rk is not None else slot_keys(_queue(con, run["id"]))
    if len(rk) > per_run(wo):
        return True
    if not wo.get("buckets"):
        return False
    keys = [k for k in wo["tasks"] if k in b.tasks]
    return pick.off_buckets(rk, keys, b.tasks, per_run(wo), wo["buckets"], set(_touched_keys(con, run)))


def _base_order(b, wo: dict, keys: list[str]) -> bool:
    """Прохождение на 100, выданное до §28 (в порядке базы, обязательные в конце), — его можно перемешать, пока не начато."""
    pos = {k: i for i, k in enumerate(wo["tasks"])}
    return len(keys) >= 20 and len(wo["tasks"]) > len(keys) and all(k in pos for k in keys) \
        and [pos[k] for k in keys] == sorted(pos[k] for k in keys)


def _touched_keys(con, run) -> list[str]:
    """Задания прохождения, где уже есть ответ или черновик, — по времени первого такого действия."""
    rows = con.execute("SELECT a.task_key, MIN(a.id) AS first FROM attempt a LEFT JOIN answer_draft d ON d.attempt_id = a.id "
                       "WHERE a.run_id = ? AND (a.answered_at IS NOT NULL OR d.attempt_id IS NOT NULL) "
                       "GROUP BY a.task_key ORDER BY first", (run["id"],)).fetchall()
    return [r["task_key"] for r in rows]


def fit_run(con, b, user, wo: dict, run) -> dict | None:
    """§28: начатое прохождение со старым числом заданий (281, 340, 169) → perRun (100); §29: так же — прохождение,
    выданное не по корзинам работы (1.1 до 01.01.2027 — по 70/30) → по корзинам. Уже отвеченные (и с черновиком)
    остаются — первыми, в прежнем порядке, со своими попытками, черновиками, флагами и возвратами (их строки очереди
    не трогаются: попытки с ответом неизменяемы, attempt.queue_pos указывает на них). Если таких больше perRun — остаются
    первые perRun по времени ответа; у остальных попытки остаются в журнале прохождения, но из номеров они уходят
    (аудит run_fit: trimmedKeys). Остальное добирается выборкой pick (70/30 с учётом оставленных) и перемешивается —
    новые строки очереди после оставленных; у неотвеченных попыток добранных заданий queue_pos переводится на новую строку."""
    n = per_run(wo)
    q = _queue(con, run["id"])
    old = slot_keys(q)
    if run["status"] != "in_progress" or run["mode"] != "train" or not off_plan(con, b, wo, run, old):
        return None
    touched = _touched_keys(con, run)
    keep_set = set(touched[:n])
    keep = [k for k in old if k in keep_set]          # прежний порядок номеров
    k_re = con.execute("SELECT COUNT(*) FROM wo_reopen WHERE user_id = ? AND wo_id = ?", (user["id"], wo["id"])).fetchone()[0]
    new_keys = run_keys(con, b, user, wo, run["pass_no"], k_re, keep=keep)[:n]
    rest = [k for k in new_keys if k not in keep_set]
    old_rows: dict[str, list] = {}
    for r in q:
        old_rows.setdefault(r["task_key"], []).append(r)
    top = max((r["pos"] for r in q), default=-1)
    # строки заданий, которые не остаются как есть, — убрать (у добранных будет новая строка после оставленных)
    con.executemany("DELETE FROM queue WHERE run_id = ? AND pos = ?",
                    [(run["id"], r["pos"]) for r in q if r["task_key"] not in keep_set])
    for i, k in enumerate(rest):
        pos = top + 1 + i
        prim = next((r for r in old_rows.get(k, []) if not r["is_return"]), None)
        con.execute("INSERT INTO queue(run_id, pos, task_key, variant, is_return, done) VALUES (?, ?, ?, ?, 0, 0)",
                    (run["id"], pos, k, prim["variant"] if prim else run["variant"]))
        # неотвеченные попытки этого задания (было открыто, ответа нет) — на новую строку
        con.execute("UPDATE attempt SET queue_pos = ? WHERE run_id = ? AND task_key = ? AND answered_at IS NULL",
                    (pos, run["id"], k))
    nos = {k: i + 1 for i, k in enumerate(new_keys)}
    for f in con.execute("SELECT id, task_key FROM flag WHERE run_id = ? AND task_key IS NOT NULL", (run["id"],)).fetchall():
        con.execute("UPDATE flag SET task_no = ? WHERE id = ?", (nos.get(f["task_key"]), f["id"]))
    trimmed = [k for k in touched if k not in keep_set]
    info = {"workOrder": wo["id"], "was": len(old), "now": len(new_keys), "kept": len(keep), "trimmed": len(trimmed),
            "trimmedKeys": trimmed}
    audit(con, user["id"], "run_fit", f"run:{run['id']}", info)
    recompute_progress(con, user["id"], wo["id"])
    return info


def _untouched(con, run) -> bool:
    """В прохождении ничего не начато: ни ответа, ни черновика, ни осмотра (его можно тихо заменить)."""
    return not con.execute("SELECT 1 FROM attempt a LEFT JOIN answer_draft d ON d.attempt_id = a.id WHERE a.run_id = ? "
                           "AND (a.answered_at IS NOT NULL OR d.attempt_id IS NOT NULL "
                           "OR (a.inspected_json IS NOT NULL AND a.inspected_json NOT IN ('', '[]'))) "
                           "LIMIT 1", (run["id"],)).fetchone()


def start_work_order(req: Request):
    u = require_user(req)
    con = req.con
    b = bankmod.current(con)
    wo = b.wo.get(req.params["woId"])
    if not wo:
        raise not_found("Нет такой работы")
    ch = b.wo_chapter[wo["id"]]
    _require_open(con, b, u, ch)
    schedule.require_open(con, u, "wo", wo["id"], wo["no"])   # §14.3: закрыт / ещё не открыт → 403 closed
    r = con.execute("SELECT * FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train' AND archived = 0 "
                    "AND status = 'in_progress' AND bank_version_id = ? ORDER BY id DESC LIMIT 1",
                    (u["id"], wo["id"], b.id)).fetchone()
    if not r:  # §14.2: работа уже закрыта — отдаём закрытое прохождение (итог), новое — только «Пройти заново»
        r = con.execute("SELECT * FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train' AND archived = 0 "
                        "AND status = 'closed' ORDER BY id DESC LIMIT 1", (u["id"], wo["id"])).fetchone()
    pass_no = 1
    if r and r["status"] == "in_progress":
        rk = slot_keys(_queue(con, r["id"]))
        off = off_plan(con, b, wo, r, rk)   # §29: больше perRun или не по корзинам работы
        if (off or _base_order(b, wo, rk)) and _untouched(con, r):
            # §27/§28: прохождение со старым числом заданий (281, 340…) или на 100 в порядке базы, в котором ещё ничего
            # не начато, — тихо в архив (ничего не удаляется) и новое на perRun заданий вперемешку
            con.execute("UPDATE run SET archived = 1 WHERE id = ?", (r["id"],))
            audit(con, u["id"], "run_repick", f"run:{r['id']}", {"workOrder": wo["id"], "was": len(rk)})
            pass_no = r["pass_no"]
            r = None
        elif off:
            # §28/§29: начатое прохождение со старым числом заданий или не по корзинам — на 100 по правилам работы:
            # отвеченные остаются, остальное добирается
            fit_run(con, b, u, wo, r)
            r = con.execute("SELECT * FROM run WHERE id = ?", (r["id"],)).fetchone()
    if not r:
        v = bankmod.student_variant(con, u, ch["id"])
        k = con.execute("SELECT COUNT(*) FROM wo_reopen WHERE user_id = ? AND wo_id = ?", (u["id"], wo["id"])).fetchone()[0]
        v = locks.shifted_variant(v, k)   # §17: после «Открыть снова» — другой вариант
        rid = _new_run(con, b, u, "train", ch["id"], wo["id"], v, run_keys(con, b, u, wo, pass_no, k), pass_no=pass_no)
        r = con.execute("SELECT * FROM run WHERE id = ?", (rid,)).fetchone()
        recompute_progress(con, u["id"], wo["id"])
    else:
        refresh_unanswered(con, b, r)  # §14.1а: повторный вход — нетронутые задания с фото получают новые фото
    r = _live_run(con, r)  # §13.2: отсчёт — с первого открытия работы под лимитом
    return 200, {"run": run_state(con, r)}


def retake_work_order(req: Request):
    """§14.2: POST /work-orders/{woId}/retake — «Пройти работу заново»: новое прохождение закрытой работы.
    Результат первого закрытия остаётся в журнале (progress), попытки нового прохождения — отдельно (run.pass_no)."""
    u = require_user(req)
    con = req.con
    b = bankmod.current(con)
    wo = b.wo.get(req.params["woId"])
    if not wo:
        raise not_found("Нет такой работы")
    ch = b.wo_chapter[wo["id"]]
    _require_open(con, b, u, ch)
    schedule.require_open(con, u, "wo", wo["id"], wo["no"])
    runs = _train_runs(con, u["id"], wo["id"])
    if not any(r["status"] == "closed" for r in runs):
        raise ApiError(409, "conflict", "Сначала закрой работу — пройти заново можно закрытую работу")
    going = [r for r in runs if r["status"] == "in_progress"]
    if going:  # повтор запроса — то же начатое прохождение
        return 200, {"run": run_state(con, _live_run(con, going[-1]))}
    lock = locks.lock_state(con, u["id"], wo["id"], runs)
    if lock["locked"]:   # §17: ≥ 80 % с первой попытки — открыть снова может только преподаватель
        raise ApiError(403, "locked_by_score", locks.locked_error_text(lock), lock=lock)
    rt = retake_info(con, u, runs, lock)
    if rt["used"] >= rt["limit"]:
        raise ApiError(409, "conflict", f"Пройти заново можно {rt['limit']} {_times(rt['limit'])} — попытки закончились",
                       retake=rt)
    v = bankmod.student_variant(con, u, ch["id"])
    pass_no = max(r["pass_no"] for r in runs) + 1
    k = con.execute("SELECT COUNT(*) FROM wo_reopen WHERE user_id = ? AND wo_id = ?", (u["id"], wo["id"])).fetchone()[0]
    rid = _new_run(con, b, u, "train", ch["id"], wo["id"], v, run_keys(con, b, u, wo, pass_no, k), pass_no=pass_no)
    audit(con, u["id"], "wo_retake", f"run:{rid}", {"workOrder": wo["id"], "pass": pass_no})
    r = _live_run(con, con.execute("SELECT * FROM run WHERE id = ?", (rid,)).fetchone())
    return 200, {"run": run_state(con, r)}


def _times(n: int) -> str:
    return "раза" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "раз"


def _require_run_access(con, user, run) -> None:
    """§14.3: работа закрыта расписанием — задания не выдаются и ответы не принимаются (прогресс сохранён)."""
    if run["mode"] == "train" and run["work_order_id"]:
        b = bankmod.by_id(con, run["bank_version_id"])
        wo = b.wo.get(run["work_order_id"])
        schedule.require_open(con, user, "wo", run["work_order_id"], wo["no"] if wo else "")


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
    else:
        refresh_unanswered(con, bankmod.by_id(con, r["bank_version_id"]), r)  # §14.1а
    return 200, {"run": run_state(con, r)}


def get_run(req: Request):
    require_user(req)
    r = _own_run(req, req.int_param("runId"))
    if not r["archived"]:
        r = _live_run(req.con, r)
    return 200, {"run": run_state(req.con, r)}


def _close_run(con, run) -> None:
    if run["status"] == "closed":
        return
    if run["mode"] == "train" and text_todo(slots_json(con, run)):
        return   # §28: работа не закрывается, пока на какой-то текстовый вопрос нет ответа (хоть неверного)
    con.execute("UPDATE run SET status = 'closed', closed_at = ? WHERE id = ?", (now(), run["id"]))
    run2 = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
    ftp = run_stats(con, run2)["firstTryPct"]
    con.execute("UPDATE run SET first_try_pct = ? WHERE id = ?", (ftp, run["id"]))
    if run["mode"] == "train" and run["work_order_id"]:
        recompute_progress(con, run["user_id"], run["work_order_id"])


def attempt_view(con, b, run, att, total: int | None = None) -> dict:
    t = b.task(att["task_key"])
    item = b.item(att["task_key"], att["instance_no"])
    pub = item["public"]
    keys = slot_keys(_queue(con, run["id"]))  # §13.1: номер задания = номер в работе (возврат — тот же номер)
    return {"id": att["id"], "runId": run["id"], "mode": run["mode"], "isReturn": bool(att["is_return"]),
            "task": {"key": t["key"], "no": keys.index(att["task_key"]) + 1, "of": len(keys), "type": t["type"],
                     "engine": t["engine"], "level": t.get("level", ""), "pk": t.get("pk", []),
                     "title": pub.get("title") or t["title"], "sub": pub.get("sub", t.get("sub")),
                     "draft": bool(t.get("draft")),  # §12.6: плашка «Черновик на проверку»
                     **({"mandatory": True, "block": t.get("block") or "Обязательные вопросы"} if t.get("mandatory") else {})},
            "variant": att["variant"], "bankVersion": b.label, "hintLevel": att["hint_level"],
            "photo": b.photo_view(item["photo"]), "payload": locks.shuffle_payload(t["engine"], pub["payload"], run["user_id"],
                                                                                   att["task_key"], att["instance_no"]),
            **({"photos": [b.photo_view(p) for p in b.photos_of(item)]} if pub.get("photos") else {})}


def _create_attempt(con, b, run, qrow, hint_level: int, inspected: str | None = None, same=None) -> int:
    """Новая попытка номера. same — прежняя попытка: тот же экземпляр (повтор после ошибки, не новый показ фото).
    Иначе §14.1: экземпляр с фото, которого студент ещё не видел (photos.choose), и отметка «видел»."""
    t = now()
    repeat = False
    if same is not None:
        inst, variant = same["instance_no"], same["variant"]
    else:
        inst, variant, repeat = photos.choose(b, qrow["task_key"], qrow["variant"], photos.seen_map(con, run["user_id"]))
        for pid in b.photos_of(b.item(qrow["task_key"], inst)):
            photos.mark_seen(con, run["user_id"], pid, t)
    n = con.execute("SELECT COUNT(*) FROM attempt WHERE run_id = ? AND task_key = ?",
                    (run["id"], qrow["task_key"])).fetchone()[0]
    cur = con.execute(
        "INSERT INTO attempt(run_id, user_id, queue_pos, task_key, instance_no, variant, attempt_no, is_return, "
        "hint_level, shown_at, inspected_json, photo_repeat) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (run["id"], run["user_id"], qrow["pos"], qrow["task_key"], inst, variant, n + 1, qrow["is_return"],
         hint_level, t, inspected, int(repeat)))
    return cur.lastrowid


def refresh_unanswered(con, b, run) -> int:
    """§14.1а: повторный вход в работу (работа, лаба, тренировка). Выданное, но не тронутое задание с фото — без ответа,
    без черновика, без осмотренных точек и без прежнего ответа на этот номер — получает новый случайный экземпляр
    с невиденным фото (прежнее фото уже отмечено «видел»). Начатое (есть черновик/осмотр) и повтор после ошибки
    остаются как есть, чтобы не потерять ответ. Возвращает число заменённых попыток."""
    if run["status"] != "in_progress" or run["mode"] == "exam" or run["archived"]:
        return 0
    rows = con.execute(
        "SELECT a.* FROM attempt a LEFT JOIN answer_draft d ON d.attempt_id = a.id WHERE a.run_id = ? "
        "AND a.answered_at IS NULL AND d.attempt_id IS NULL ORDER BY a.id", (run["id"],)).fetchall()
    n = 0
    for a in rows:
        if a["inspected_json"] and json.loads(a["inspected_json"]):
            continue
        if con.execute("SELECT 1 FROM attempt WHERE run_id = ? AND queue_pos = ? AND answered_at IS NOT NULL LIMIT 1",
                       (run["id"], a["queue_pos"])).fetchone():
            continue
        if not b.photos_of(b.item(a["task_key"], a["instance_no"])):
            continue
        qv = con.execute("SELECT variant FROM queue WHERE run_id = ? AND pos = ?", (run["id"], a["queue_pos"])).fetchone()
        t = now()
        inst, variant, repeat = photos.choose(b, a["task_key"], qv["variant"] if qv else a["variant"],
                                              photos.seen_map(con, run["user_id"]))
        for pid in b.photos_of(b.item(a["task_key"], inst)):
            photos.mark_seen(con, run["user_id"], pid, t)
        con.execute("UPDATE attempt SET instance_no = ?, variant = ?, photo_repeat = ?, shown_at = ? WHERE id = ?",
                    (inst, variant, int(repeat), t, a["id"]))
        n += 1
    return n


def _live_run(con, run):
    """Синхронизирует таймер; аттестация после срока сдаётся автоматически (§13.2). Свежая строка run."""
    run = timing.sync_timer(con, run)
    if run["mode"] == "exam" and run["status"] == "in_progress":
        ea = _exam_attempt_of_run(con, run["id"])
        if ea and not ea["finished_at"]:
            if timing.is_late(con, run):
                finish_exam(con, ea, auto=True)
            else:  # §14.3: аттестацию закрыли расписанием во время сдачи — сдаётся сама, как при истечении времени
                user = con.execute("SELECT id, role, group_id FROM user WHERE id = ?", (run["user_id"],)).fetchone()
                since = schedule.closed_since(con, user, "exam", run["chapter_id"])
                if since is not None:
                    start = parse_iso(ea["started_at"])
                    finish_exam(con, ea, auto=True, at=iso(max(since, start)) if start else iso(since))
            run = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
    return run


def _draft_of(con, attempt_id: int):
    r = con.execute("SELECT response_json FROM answer_draft WHERE attempt_id = ?", (attempt_id,)).fetchone()
    return json.loads(r[0]) if r else None


def attempt_bundle(con, b, run, att) -> dict:
    """§13.1: задание + сохранённый черновик + последняя подсказка ТАКТ + осмотренные точки (diag) + состояние run."""
    prev = None
    if run["mode"] != "exam":
        p = con.execute("SELECT result, feedback_json FROM attempt WHERE run_id = ? AND task_key = ? AND answered_at IS NOT NULL "
                        "ORDER BY id DESC LIMIT 1", (run["id"], att["task_key"])).fetchone()
        if p and p["feedback_json"]:
            fb = json.loads(p["feedback_json"])
            prev = {"result": p["result"], "feedback": fb.get("feedback"), "requeued": bool(fb.get("requeued"))}
    facts = []
    if att["inspected_json"]:
        item = b.item(att["task_key"], att["instance_no"])
        pts = {p["id"]: p for p in item["public"]["payload"].get("points", [])}
        faults = {f"@{z['id']}": z for z in item["answer"].get("faultZones") or []}
        for pid in json.loads(att["inspected_json"]):
            if pid in pts:
                facts.append(fact_view(item, pts[pid]))
            elif pid in faults:  # найденное на фото место неисправности (стенд)
                facts.append(located_view(faults[pid]))
    return {"attempt": attempt_view(con, b, run, att), "draft": _draft_of(con, att["id"]), "prev": prev, "inspected": facts,
            "run": run_state(con, run)}


def fact_view(item: dict, point: dict) -> dict:
    """Факт осмотра: старый формат (text) и новый табличный (tool · expect · actual · why — от МЕТОДИСТА)."""
    f = (item["answer"].get("facts") or {}).get(point["id"]) or {"text": "Ничего необычного.", "norm": True}
    out = {"pointId": point["id"], "label": point["label"], "text": f.get("text") or f.get("why") or "", "norm": bool(f.get("norm")),
           "extra": f.get("extra")}
    parts = {k: f[k] for k in ("tool", "expect", "actual", "why") if f.get(k)} or split_fact(f.get("text") or "")
    out.update(parts)
    return out


FACT_PARTS = (("Чем:", "tool"), ("Должно быть:", "expect"), ("Есть:", "actual"), ("Почему:", "why"))


def split_fact(text: str) -> dict:
    """Текст МЕТОДИСТА «Чем: … · Должно быть: … · Есть: … · Почему: …» → поля таблицы (если узнано ≥ 3 части)."""
    out = {}
    for part in text.split(" · "):
        for lab, key in FACT_PARTS:
            if part.startswith(lab) and key not in out:
                out[key] = part[len(lab):].strip()
                break
        else:
            if out:  # продолжение предыдущей части (в тексте встретилось « · »)
                last = list(out)[-1]
                out[last] += " · " + part
    return out if len(out) >= 3 else {}


def located_view(z: dict) -> dict:
    """Найденное место неисправности; at — центр рамки зоны (отметка после перезагрузки; студент её уже нашёл)."""
    xs, ys = [p[0] for p in z["poly"]], [p[1] for p in z["poly"]]
    at = {"x": round((min(xs) + max(xs)) / 2, 4), "y": round((min(ys) + max(ys)) / 2, 4)}
    return {"pointId": f"@{z['id']}", "label": z.get("label") or "Место неисправности", "text": "Неисправность здесь",
            "norm": False, "extra": None, "located": True, "at": at}


def _attempt_for_row(con, b, run, qrow):
    att = con.execute("SELECT * FROM attempt WHERE run_id = ? AND queue_pos = ? AND answered_at IS NULL "
                      "ORDER BY id DESC LIMIT 1", (run["id"], qrow["pos"])).fetchone()
    if not att:
        wrong = con.execute("SELECT COUNT(*) FROM attempt WHERE run_id = ? AND queue_pos = ? AND answered_at IS NOT NULL",
                            (run["id"], qrow["pos"])).fetchone()[0]
        prev = con.execute("SELECT * FROM attempt WHERE run_id = ? AND queue_pos = ? ORDER BY id DESC LIMIT 1",
                           (run["id"], qrow["pos"])).fetchone()
        aid = _create_attempt(con, b, run, qrow, min(wrong, 2) if run["mode"] == "train" else 0, same=prev)
        att = con.execute("SELECT * FROM attempt WHERE id = ?", (aid,)).fetchone()
    return att


def _check_run_open(run) -> None:
    if run["archived"]:
        raise ApiError(409, "conflict", "Прохождение сброшено преподавателем — начни заново")


def next_task(req: Request):
    u = require_user(req)
    con = req.con
    run = _own_run(req, req.int_param("runId"))
    _check_run_open(run)
    run = _live_run(con, run)
    if run["status"] != "closed":
        _require_run_access(con, u, run)
    if run["status"] == "closed":
        return 200, {"done": True, "run": run_state(con, run)}
    b = bankmod.by_id(con, run["bank_version_id"])
    q = _queue(con, run["id"])
    pending = [r for r in q if r["done"] == PENDING]
    if not pending:
        if run["mode"] != "exam":  # аттестацию закрывает только «Сдать» (или срок)
            _close_run(con, run)
            run = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
        return 200, {"done": True, "run": run_state(con, run)}
    att = _attempt_for_row(con, b, run, pending[0])
    return 200, attempt_bundle(con, b, run, att)


def open_task(req: Request):
    """§13.1: POST /runs/{runId}/open {no} — открыть задание по номеру (Назад/Вперёд, клик по сегменту)."""
    u = require_user(req)
    con = req.con
    run = _own_run(req, req.int_param("runId"))
    _check_run_open(run)
    run = _live_run(con, run)
    if run["status"] != "closed":
        _require_run_access(con, u, run)
    if run["status"] == "closed":
        return 200, {"done": True, "run": run_state(con, run)}
    no = req.json().get("no")
    q = _queue(con, run["id"])
    keys = slot_keys(q)
    if not isinstance(no, int) or isinstance(no, bool) or not 1 <= no <= len(keys):
        raise bad(f"no — номер задания 1..{len(keys)}", field="no")
    key = keys[no - 1]
    b = bankmod.by_id(con, run["bank_version_id"])
    rows = [r for r in q if r["task_key"] == key]
    if run["mode"] == "exam":
        row = rows[0]
    else:
        pend = [r for r in rows if r["done"] == PENDING]
        if not pend:  # решено верно — задание закрыто, показываем только итог
            ok = con.execute("SELECT * FROM attempt WHERE run_id = ? AND task_key = ? AND result = 'correct' "
                             "ORDER BY id LIMIT 1", (run["id"], key)).fetchone()
            fb = json.loads(ok["feedback_json"]).get("feedback") if ok and ok["feedback_json"] else None
            t = b.task(key)
            title = b.item(key, ok["instance_no"])["public"].get("title") if ok else None
            return 200, {"solved": {"no": no, "of": len(keys), "key": key, "title": title or t["title"],
                                    "text": (fb or {}).get("text") or "Верно.", "answeredAt": ok["answered_at"] if ok else None,
                                    "attempts": con.execute("SELECT COUNT(*) FROM attempt WHERE run_id = ? AND task_key = ? "
                                                            "AND answered_at IS NOT NULL", (run["id"], key)).fetchone()[0]},
                         "run": run_state(con, run)}
        row = pend[0]
    att = _attempt_for_row(con, b, run, row)
    return 200, attempt_bundle(con, b, run, att)


def validate_draft(engine: str, payload: dict, resp) -> dict:
    """Черновик может быть неполным: diag — без причины/действия, match — не все пары."""
    if engine == "series" and isinstance(resp, dict):
        return validate_response(engine, payload, resp)
    if engine == "diag" and isinstance(resp, dict):
        resp = {"cause": resp.get("cause") or "", "action": resp.get("action") or ""}
        if not isinstance(resp["cause"], str) or not isinstance(resp["action"], str) or max(len(resp["cause"]), len(resp["action"])) > 100:
            raise bad("cause, action — строки", field="response")
        return resp
    return validate_response(engine, payload, resp)


def save_draft(req: Request):
    """§13.1: PUT /attempts/{id}/draft {response|null} — запомнить выбранный ответ до проверки/сдачи (null — стереть)."""
    u = require_user(req)
    con = req.con
    att = _own_attempt(req, req.int_param("attemptId"))
    run = con.execute("SELECT * FROM run WHERE id = ?", (att["run_id"],)).fetchone()
    _check_run_open(run)
    run = _live_run(con, run)
    if run["status"] != "closed":
        _require_run_access(con, u, run)
    if run["status"] == "closed":
        raise ApiError(409, "conflict", "Время аттестации вышло — ответы сданы" if run["mode"] == "exam" else "Прохождение уже закрыто")
    if att["answered_at"]:
        raise ApiError(409, "conflict", "Ответ на это задание уже проверен")
    qrow = con.execute("SELECT * FROM queue WHERE run_id = ? AND pos = ?", (run["id"], att["queue_pos"])).fetchone()
    if qrow is None:   # §28: задание ушло из прохождения при переводе на 100
        raise ApiError(409, "conflict", GONE_FROM_RUN)
    newer = con.execute("SELECT 1 FROM attempt WHERE run_id = ? AND queue_pos = ? AND id > ?",
                        (run["id"], att["queue_pos"], att["id"])).fetchone()
    if newer or (run["mode"] != "exam" and qrow["done"] != PENDING):
        raise ApiError(409, "conflict", "Это задание уже пройдено — открой его заново")
    body = req.json()
    resp = body.get("response")
    t = now()
    if resp is None:
        con.execute("DELETE FROM answer_draft WHERE attempt_id = ?", (att["id"],))
    else:
        b = bankmod.by_id(con, run["bank_version_id"])
        task = b.task(att["task_key"])
        item = b.item(att["task_key"], att["instance_no"])
        resp = validate_draft(task["engine"], item["public"]["payload"], resp)
        con.execute("INSERT INTO answer_draft(attempt_id, response_json, saved_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(attempt_id) DO UPDATE SET response_json = excluded.response_json, saved_at = excluded.saved_at",
                    (att["id"], canon(resp), t))
    if run["mode"] == "exam":
        con.execute("UPDATE queue SET done = ? WHERE run_id = ? AND pos = ?",
                    (ANSWERED if resp is not None else PENDING, run["id"], qrow["pos"]))
    return 200, {"ok": True, "savedAt": t if resp is not None else None, "run": run_state(con, run)}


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
    if engine == "series":
        marks = resp.get("marks")
        n = len(payload.get("steps") or [])
        if not isinstance(marks, list) or len(marks) != n or not all(
                m is None or (isinstance(m, dict) and _num01(m.get("x")) and _num01(m.get("y"))) for m in marks):
            raise bad(f"marks — список из {n} отметок {{x, y}} или null", field="response")
        return {"marks": [None if m is None else {"x": float(m["x"]), "y": float(m["y"])} for m in marks]}
    if engine == "order":
        order = resp.get("order")
        ids = [i["id"] for i in payload.get("items") or []]
        if not isinstance(order, list) or sorted(map(str, order)) != sorted(ids):
            raise bad("order — все шаги по одному разу", field="response")
        return {"order": order}
    if engine == "uartbuild" and payload.get("mode") in ("line", "spi"):    # раунд B: «линия данных» / SPI
        bits, n = resp.get("bits"), payload.get("n") or 1
        if not isinstance(bits, list) or len(bits) != 8 * n or not all(b in (0, 1) and not isinstance(b, bool) for b in bits):
            raise bad(f"bits — {8 * n} значений 0/1", field="response")
        return {"bits": bits}
    if engine == "uartbuild":
        bits = resp.get("bits")
        if not isinstance(bits, list) or len(bits) != 10 or not all(b in (0, 1) and not isinstance(b, bool) for b in bits):
            raise bad("bits — 10 значений 0/1 (старт, 8 бит, стоп)", field="response")
        return {"bits": bits}
    if engine == "pinout":
        nos = {p["no"] for p in (payload.get("connector") or {}).get("pins", [])}
        if payload.get("mode") == "short":
            pins = resp.get("pins")
            if not isinstance(pins, list) or len(pins) > 2 or not all(
                    isinstance(x, int) and not isinstance(x, bool) and x in nos for x in pins):
                raise bad("pins — два номера контактов", field="response")
            return {"pins": pins}
        a = resp.get("assign")
        ask = {str(p["no"]) for p in (payload.get("connector") or {}).get("pins", []) if "given" not in p}
        if not isinstance(a, dict) or not all(isinstance(k, str) and k in ask and isinstance(v, str) and len(v) <= 40
                                              for k, v in a.items()):
            raise bad("assign — {номер контакта: подпись}", field="response")
        return {"assign": a}
    if engine in checks12.ENGINES:   # раунд B 30.12: движки работы 1.2 (server/checks12.py)
        try:
            return checks12.validate(engine, payload, resp)
        except ValueError as e:
            raise bad(str(e), field="response") from None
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


def check_ctx(b, task: dict, item: dict, att) -> dict:
    zones, w, h = _zones_for(b, task, item)
    ctx = {"zones": zones, "width": w, "height": h, "inspected": json.loads(att["inspected_json"] or "[]")}
    if item["public"].get("photos"):
        ctx["photos"] = b.photo_ctx(item)
    return ctx


TEXT_BY_CODE = {
    "E-UART-MSB": "Похоже, биты прочитаны старшим вперёд. В UART первым после старт-бита идёт младший бит.",
    "E-DIAG-NOINSPECT": "Сначала осмотри нужные места — без осмотра вывод не засчитывается.",
    "E-DIAG-NOLOCATE": "Покажи на фото место неисправности: кликни туда, где ошибка в проводке. Если ошибка в программе, на фото её нет.",
    "E-UART-LINE": "Ты записал биты в том порядке, как они идут по линии. Первым идёт младший бит — в записи числа он справа. Переверни порядок.",
    "E-UART-NEEDBIN": "Здесь нужен ответ в двоичном виде: 8 цифр 0 и 1, старший бит слева.",
    "E-UART-START": "Кадр начинается со старт-бита: линия уходит из 1 в 0. Проверь первую клетку.",
    "E-UART-STOP": "Кадр заканчивается стоп-битом: линия возвращается в 1. Проверь последнюю клетку.",
    "E-SERIES-MISS": "Не все узлы найдены. Красные отметки — мимо. Вопросы с ошибкой можно поправить.",
}
TEXT_BY_ENGINE = {
    "label": "Не все зоны подписаны верно. Проверь каждую подпись.",
    "choice": "Неверно. Перечитай вопрос и подумай ещё раз.",
    "match": "Не все пары верные. Проверь каждую связь.",
    "input": "Неверно. Проверь расчёт и единицы.",
    "uart": "Неверно. Разбери кадр бит за битом.",
    "diag": "Причина или действие выбраны неверно. Сверь то, что увидел при осмотре.",
    "uartbuild": "Кадр собран неверно. Старт — 0, затем 8 бит младшим вперёд, стоп — 1.",
    "order": "Порядок неверный. Подумай, что нельзя поставить, пока не установлено предыдущее.",
    "series": "Не все узлы найдены. Проверь отмеченные красным.",
    "pinout": "Не все контакты подписаны верно. Сверь с распиновкой разъёма.",
}


def hex_bin_text(raw: str) -> str:
    """E-HEX-BIN: студент ввёл верную двоичную запись вместо HEX — объясняем и показываем перевод его же числа."""
    v = checks.parse_bin(raw) or 0
    t = re.sub(r"\s+", "", raw or "")
    return (f"{t} — это двоичная запись (система счисления по основанию 2). Здесь нужен HEX — шестнадцатеричная система: "
            f"{t[:4]} = {v >> 4:X}, {t[4:8]} = {v & 15:X}, ответ 0x{v:02X}. Двоичное число верное, запиши его в HEX.")


def pinout_feedback(d: dict, level: int, takt1: str | None, key: dict | None = None) -> tuple[str, dict]:
    """Распиновка: short — что случилось (запуск / ничего / КЗ), текст исхода всегда. assign — «неверно N из M» без номеров
    контактов (защита от обмена ответами); со 2-й ступени — ряд разъёма с первой ошибкой (зеркало mock-server pinoutFeedback)."""
    if "result" in d:
        text = d.get("text") or "Неверно."
        return (text + (f" {takt1}" if takt1 else "")), {"result": d["result"], "text": d.get("text") or "", "pins": d.get("pins") or []}
    bad = d.get("total", 0) - d.get("right", 0)
    text = f"Неверно {bad} из {d.get('total', 0)} контактов." + (f" {takt1}" if takt1 else "")
    view = {"right": d.get("right", 0), "total": d.get("total", 0)}
    wrong = d.get("wrong") or []
    key = key or {}
    rows, cols, ncols = key.get("pinRows") or {}, key.get("pinCols") or {}, key.get("connCols") or 0
    if level >= 2 and wrong and str(wrong[0]) in rows:
        view["row"] = rows[str(wrong[0])]
        col = cols.get(str(wrong[0]))
        if key.get("connRows") == 1 and col is not None and ncols >= 4:   # однорядный: ряд один — подсказка «половина»
            half = ncols // 2
            left = col < half                                            # столбцы с 0
            view["span"] = [0, half - 1] if left else [half, ncols - 1]
            text += f" Первая ошибка — в {'левой' if left else 'правой'} половине разъёма (подсвечена)."
        else:
            text += f" Первая ошибка — в {view['row'] + 1}-м ряду сверху (подсвечен)."
    return text, view


def _feedback(b, task, item, r: dict, level: int) -> dict:
    """Лестница ТАКТ. Тексты: takt1 экземпляра (find) → словарь МЕТОДИСТА errors.json по коду → общие фразы."""
    ans = item["answer"]
    engine = task["engine"]
    fb: dict = {"level": level, "text": ""}
    entry = b.error_codes.get(r.get("errorCode") or "") or {}
    takt = entry.get("takt") or {}
    if engine == "series":
        names = []
        photos_ = item["public"]["payload"].get("photos") or []
        steps = item["public"]["payload"].get("steps") or []
        for m in r.get("marks", []):
            st = ans["steps"][m["index"] - 1]
            pid = photos_[steps[m["index"] - 1]["photo"]]
            names.append({"index": m["index"], "verdict": "hit" if m["zoneId"] in st["targets"] else "miss",
                          "zoneName": b.zone_name(pid, m["zoneId"]) if m["zoneId"] else None})
        fb["marks"] = names
    if level == 0:
        fb["text"] = ans.get("okText") or "Верно."
        if engine == "pinout":
            pt = (r.get("pinout") or {}).get("text")
            fb["text"] = " ".join(x for x in (pt, ans.get("okText")) if x) or "Верно."
            d = r.get("pinout") or {}
            fb["pinout"] = {k: v for k, v in d.items() if k != "wrong"}
        if engine in checks12.ENGINES:
            fb["info"] = checks12.ok_info(engine, r)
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
    elif r.get("errorCode") == "E-HEX-BIN":
        text = hex_bin_text((r.get("_response") or {}).get("value", ""))
    elif engine in checks12.ENGINES:   # раунд B 30.12: «верно N из M» без раскрытия ответа, со 2-й ступени — где ошибка
        text, fb["info"] = checks12.feedback(engine, r, level, takt.get("1"), ans, item["public"]["payload"])
    elif engine == "pinout":
        text, fb["pinout"] = pinout_feedback(r.get("pinout") or {}, level, takt.get("1"), ans)
    elif engine == "series":
        bad_n = [m["index"] for m in fb["marks"] if m["verdict"] != "hit"]
        text = (f"Мимо в вопросах {', '.join(map(str, bad_n))} из {len(fb['marks'])}: отмеченное красным — не тот узел. "
                "Остальные ответы верны." + (f" {takt['1']}" if takt.get("1") else ""))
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
    u = require_user(req)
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
    _check_run_open(run)
    run = _live_run(con, run)
    if run["status"] == "closed":
        raise ApiError(409, "conflict", "Время аттестации вышло — ответы сданы" if run["mode"] == "exam"
                       else "Прохождение уже закрыто")
    _require_run_access(con, u, run)
    qrow = con.execute("SELECT * FROM queue WHERE run_id = ? AND pos = ?", (run["id"], att["queue_pos"])).fetchone()
    if qrow is None:   # §28: задание ушло из прохождения при переводе на 100
        raise ApiError(409, "conflict", GONE_FROM_RUN)
    newer = con.execute("SELECT 1 FROM attempt WHERE run_id = ? AND queue_pos = ? AND id > ?",
                        (run["id"], att["queue_pos"], att["id"])).fetchone()
    if (qrow["done"] != PENDING and run["mode"] != "exam") or newer:
        raise ApiError(409, "conflict", "Это задание уже пройдено — открой следующее")
    if run["mode"] == "exam":
        # §13.1: в аттестации ответ — черновик до «Сдать аттестацию» (менять можно сколько угодно), проверка при сдаче
        con.execute("INSERT INTO answer_draft(attempt_id, response_json, saved_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(attempt_id) DO UPDATE SET response_json = excluded.response_json, saved_at = excluded.saved_at",
                    (att["id"], canon(resp), now()))
        con.execute("UPDATE queue SET done = ? WHERE run_id = ? AND pos = ?", (ANSWERED, run["id"], qrow["pos"]))
        return 200, {"accepted": True, "run": run_state(con, run)}
    actions = validate_actions(body.get("actions"))
    late = timing.is_late(con, run)  # §13.2: работа не блокируется, ответ после срока помечается

    ctx = check_ctx(b, task, item, att)
    zones, w, h = ctx["zones"], ctx["width"], ctx["height"]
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
    pin_n = len(item["answer"].get("accept") or {}) if task["engine"] == "pinout" else 0
    if task.get("mandatory"):
        pass   # правка 30.12: обязательный вопрос у всех одинаковый — «слишком быстро» и «совпадения» ничего не говорят
    elif (task["engine"] in PHOTO_ENGINES and duration < TOO_FAST_MS) or (pin_n and duration < 1000 * pin_n):  # §17: распиновка — < 1 с на контакт
        flags.insert(con, run["user_id"], run["id"], att["id"], "too_fast", t_now, 1, {"ms": duration})
    if misses >= SPRAY_MISSES:
        flags.insert(con, run["user_id"], run["id"], att["id"], "spray", t_now, misses)
    marks_json = None
    if task["engine"] == "find":
        marks_json = dumps([{"index": m["index"], "x": resp["marks"][m["index"] - 1]["x"],
                             "y": resp["marks"][m["index"] - 1]["y"], "zoneId": m["zoneId"]} for m in r["marks"]])
    first_ms = min((a["tMs"] for a in actions), default=None)

    sig = (locks.answer_sig(task["engine"], resp, r.get("marks"))
           if r["result"] != "correct" and not task.get("mandatory") else None)

    def save(result_obj: dict) -> None:
        con.execute("UPDATE attempt SET answered_at = ?, response_json = ?, result = ?, score = ?, error_code = ?, "
                    "feedback_json = ?, marks_json = ?, first_action_ms = ?, after_deadline = ?, answer_sig = ? WHERE id = ?",
                    (t_now, canon(resp), r["result"], r["score"], r["errorCode"], dumps(result_obj), marks_json,
                     first_ms, int(late), sig, att["id"]))
        con.execute("DELETE FROM answer_draft WHERE attempt_id = ?", (att["id"],))
        if sig:   # §17: такой же неверный ответ у одногруппника за короткое время → флаг same_errors обоим
            locks.flag_same_errors(con, att, run, sig, t_now)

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
    fb = _feedback(b, task, item, {**r, "_response": resp}, level)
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
        aid = _create_attempt(con, b, run, qrow, retry, att["inspected_json"], same=att)
        # §13.1: прежний ответ остаётся черновиком новой попытки — после «Назад/Вперёд» его можно поправить
        con.execute("INSERT INTO answer_draft(attempt_id, response_json, saved_at) VALUES (?, ?, ?)", (aid, canon(resp), t_now))
        result_obj = {**result_obj, "retry": {"attemptId": aid, "hintLevel": retry}}
    if not con.execute("SELECT 1 FROM queue WHERE run_id = ? AND done = 0", (run["id"],)).fetchone():
        _close_run(con, run)
    elif run["mode"] == "train" and run["work_order_id"]:
        recompute_progress(con, run["user_id"], run["work_order_id"])
    run = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
    return 200, {**result_obj, "late": late, "run": run_state(con, run)}


def inspect(req: Request):
    u = require_user(req)
    con = req.con
    att = _own_attempt(req, req.int_param("attemptId"))
    if att["answered_at"]:
        raise ApiError(409, "conflict", "Ответ уже принят")
    run = con.execute("SELECT * FROM run WHERE id = ?", (att["run_id"],)).fetchone()
    if run["archived"] or run["status"] == "closed":
        raise ApiError(409, "conflict", "Прохождение закрыто")
    _require_run_access(con, u, run)
    b = bankmod.by_id(con, run["bank_version_id"])
    task = b.task(att["task_key"])
    if task["engine"] != "diag":
        raise bad("Осмотр есть только в заданиях «Нет связи»")
    item = b.item(att["task_key"], att["instance_no"])
    pid = req.json().get("pointId")
    point = next((p for p in item["public"]["payload"].get("points", []) if p["id"] == pid), None)
    if not isinstance(pid, str) or point is None:
        raise bad("Нет такой точки осмотра", field="pointId")
    inspected = json.loads(att["inspected_json"] or "[]")
    if pid not in inspected:
        inspected.append(pid)
        con.execute("UPDATE attempt SET inspected_json = ? WHERE id = ?", (dumps(inspected), att["id"]))
        con.execute("INSERT INTO action(attempt_id, seq, kind, t_ms, zone_id, data_json) VALUES (?, ?, 'inspect', ?, ?, ?)",
                    (att["id"], SERVER_SEQ + len(inspected), max(0, ms_between(att["shown_at"], now())), pid,
                     dumps({"pointId": pid})))
    return 200, {"fact": fact_view(item, point)}


def locate(req: Request):
    """POST /attempts/{id}/locate {x, y} — стенд «Нет связи»: клик по фото. Попал в зону неисправности → она отмечается
    найденной (в inspected_json как "@зона"); мимо → «Здесь ошибки нет» (где она — не раскрываем)."""
    u = require_user(req)
    con = req.con
    att = _own_attempt(req, req.int_param("attemptId"))
    if att["answered_at"]:
        raise ApiError(409, "conflict", "Ответ уже принят")
    run = con.execute("SELECT * FROM run WHERE id = ?", (att["run_id"],)).fetchone()
    if run["archived"] or run["status"] == "closed":
        raise ApiError(409, "conflict", "Прохождение закрыто")
    _require_run_access(con, u, run)
    b = bankmod.by_id(con, run["bank_version_id"])
    task = b.task(att["task_key"])
    if task["engine"] != "diag":
        raise bad("Поиск места неисправности есть только в заданиях «Нет связи»")
    body = req.json()
    x, y = body.get("x"), body.get("y")
    if not (_num01(x) and _num01(y)):
        raise bad("x, y — доли 0..1", field="x")
    item = b.item(att["task_key"], att["instance_no"])
    ph = b.photos.get(item["photo"] or "") or {}
    z = checks.locate(item["answer"], float(x), float(y), ph.get("width", 1), ph.get("height", 1))
    inspected = json.loads(att["inspected_json"] or "[]")
    t_ms = max(0, ms_between(att["shown_at"], now()))
    n_act = con.execute("SELECT COUNT(*) FROM action WHERE attempt_id = ? AND seq >= ?", (att["id"], SERVER_SEQ)).fetchone()[0]
    con.execute("INSERT INTO action(attempt_id, seq, kind, t_ms, x, y, zone_id, data_json) VALUES (?, ?, 'click', ?, ?, ?, ?, ?)",
                (att["id"], SERVER_SEQ + 100 + n_act, t_ms, float(x), float(y), z["id"] if z else "background", dumps({"locate": True})))
    if z is None:
        return 200, {"hit": False, "text": "Здесь ошибки нет"}
    key = f"@{z['id']}"
    if key not in inspected:
        inspected.append(key)
        con.execute("UPDATE attempt SET inspected_json = ? WHERE id = ?", (dumps(inspected), att["id"]))
    return 200, {"hit": True, "text": "Неисправность здесь", "fact": located_view(z)}


def events(req: Request):
    """POST /runs/{runId}/events — флаги поведения (М09, без санкций, студенту не видны). §25: у события есть место —
    attemptId (попытка этого прохождения) или no (номер задания в прохождении); номер считает сервер. Лимиты:
    settings.LIMITS["events_user"] (событий на студента за окно, сверх — 429), FLAGS_PER_RUN_MAX на прохождение
    (сверх — молча не пишем), два сигнала скриншота ближе SHOT_DEDUP_MS — один флаг."""
    u = require_user(req)
    con = req.con
    run = _own_run(req, req.int_param("runId"))
    evs = req.json().get("events")
    if not isinstance(evs, list) or len(evs) > 200:
        raise bad("events — список до 200", field="events")
    clean = []
    for e in evs:
        if not isinstance(e, dict) or e.get("kind") not in flags.CLIENT_KINDS:
            raise bad("событие: kind " + "|".join(flags.CLIENT_KINDS), field="events")
        for f in ("attemptId", "no"):
            v = e.get(f)
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 10**12):
                raise bad(f"событие: {f} — целое число", field="events")
        if e["kind"] == "screenshot" and flags.clean_details("screenshot", e.get("data")) is None:
            raise bad("событие screenshot: data.via — " + "|".join(flags.SHOT_VIA), field="events")
        if e["kind"] != "tab_visible":
            clean.append(e)
    if not clean:
        return 200, {"ok": True, "stored": 0}
    if guard.add(con, "events_user", str(u["id"]), len(clean)) > settings.LIMITS["events_user"][0]:
        raise guard.too_many(req, "events_user", str(u["id"]), "Слишком много событий — подожди немного.")
    have = con.execute("SELECT COUNT(*) FROM flag WHERE run_id = ?", (run["id"],)).fetchone()[0]
    t_now = now()
    lo = parse_iso(run["started_at"])
    hi = parse_iso(t_now)
    slot_cache: dict = {}
    keys = None
    stored = 0
    for e in clean:
        if have + stored >= flags.FLAGS_PER_RUN_MAX:
            break
        at = t_now
        raw = e.get("at") if isinstance(e.get("at"), str) else ""
        p = parse_iso(re.sub(r"\.\d{1,3}Z$", "Z", raw)) if len(raw) <= 30 else None   # toISOString() — с мс
        if p is not None and lo is not None and (lo - timedelta(minutes=1)) <= p <= (hi + timedelta(minutes=1)):
            at = iso(p)   # время события — только в пределах прохождения (иначе — время сервера)
        att, task_key, no = None, None, None
        if e.get("attemptId") is not None:
            a = con.execute("SELECT id, task_key FROM attempt WHERE id = ? AND run_id = ?", (e["attemptId"], run["id"])).fetchone()
            if a:
                att, task_key = a["id"], a["task_key"]
        if task_key is None and e.get("no") is not None:   # решённое задание (карточка «Решено») — номер без попытки
            if keys is None:
                keys = slot_keys(_queue(con, run["id"]))
            if 1 <= e["no"] <= len(keys):
                task_key, no = keys[e["no"] - 1], e["no"]
                a = con.execute("SELECT MAX(id) FROM attempt WHERE run_id = ? AND task_key = ?", (run["id"], task_key)).fetchone()
                att = a[0] if a and a[0] else None
        if task_key is None:   # прежнее поведение: текущая (последняя неотвеченная) попытка
            a = con.execute("SELECT id, task_key FROM attempt WHERE run_id = ? AND answered_at IS NULL ORDER BY id DESC LIMIT 1",
                            (run["id"],)).fetchone()
            if a:
                att, task_key = a["id"], a["task_key"]
        if no is None and task_key is not None:
            no = flags.slot_no(con, run["id"], task_key, slot_cache)
        details = flags.clean_details(e["kind"], e.get("data"))
        if e["kind"] == "screenshot":
            prev = con.execute("SELECT at FROM flag WHERE run_id = ? AND kind = 'screenshot' ORDER BY id DESC LIMIT 1",
                               (run["id"],)).fetchone()
            if prev and abs(ms_between(prev["at"], at)) < flags.SHOT_DEDUP_MS:
                continue
        flags.insert(con, run["user_id"], run["id"], att, e["kind"], at, 1, details, task_key, no)
        stored += 1
    return 200, {"ok": True, "stored": stored}


# ---------- аттестация ----------
def norm_code(code: str) -> str:
    """Код акта (XXXXX-XXXXX): регистр, пробелы и дефис не важны, O→0, I/L→1."""
    c = (code or "").upper().replace(" ", "").replace("-", "")
    return c.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))


def _exam_in_progress(con, user_id: int, chapter_id: str) -> int | None:
    """id начатой и не сданной аттестации главы (чтобы продолжить с экрана главы) или None."""
    r = con.execute("SELECT ea.id FROM exam_attempt ea JOIN run r ON r.id = ea.run_id WHERE ea.user_id = ? "
                    "AND r.chapter_id = ? AND ea.finished_at IS NULL ORDER BY ea.id DESC LIMIT 1",
                    (user_id, chapter_id)).fetchone()
    return r["id"] if r else None


def exam_state(con, ea) -> dict:
    run = con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone()
    e = con.execute("SELECT * FROM exam WHERE id = ?", (ea["exam_id"],)).fetchone()
    q = _queue(con, run["id"])
    dl = timing.deadline(con, run)
    return {"id": ea["id"], "runId": run["id"], "chapterId": run["chapter_id"], "total": len(q),
            "answered": sum(1 for r in q if r["done"]), "startedAt": ea["started_at"],
            "closesAt": iso(dl) if dl else e["closes_at"],      # §13.2/§26: срок = раньшее из лимита и «закрыть в …»
            "timePerTaskSec": None, "timer": timing.timer_json(con, run), "slots": slots_json(con, run, q)}


def attestation_join(req: Request):
    """POST /attestation/join {chapterId} (§26): кода больше нет — аттестацию открывает преподаватель расписанием
    («Открыть сейчас» или дата и время открытия/закрытия, МСК). Одна попытка на сессию; начатая — продолжается."""
    u = require_user(req)
    con = req.con
    body = req.json()
    b = bankmod.current(con)
    cid = body.get("chapterId")
    if not isinstance(cid, str) or not cid:
        raise bad("chapterId — глава", field="chapterId")
    ch = b.chapter(cid)
    if u["role"] != "student" or u["group_id"] is None:
        raise forbidden("Аттестацию проходят студенты группы")
    _require_open(con, b, u, ch)
    t = now()
    # начатая и не сданная аттестация продолжается, пока окно открыто (её закрытие сдаст ответы, §14.3)
    ea = con.execute("SELECT ea.* FROM exam_attempt ea JOIN run r ON r.id = ea.run_id WHERE ea.user_id = ? "
                     "AND r.chapter_id = ? AND ea.finished_at IS NULL ORDER BY ea.id DESC LIMIT 1", (u["id"], ch["id"])).fetchone()
    schedule.require_open(con, u, "exam", ch["id"], f"главы {ch['no']}")  # §14.3/§26
    if not ea:
        e = _exam_session(con, u, ch["id"], create=True)
        if not e:   # окно закрылось между проверками
            schedule.require_open(con, u, "exam", ch["id"], f"главы {ch['no']}")
            raise forbidden("Аттестация закрыта")
        n = con.execute("SELECT COUNT(*) FROM exam_attempt WHERE exam_id = ? AND user_id = ?",
                        (e["id"], u["id"])).fetchone()[0]
        if n >= e["max_attempts"]:
            raise ApiError(409, "conflict", "Аттестация в этот раз уже сдана. Пересдачу откроет преподаватель.")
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
    _live_run(con, con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone())
    ea = con.execute("SELECT * FROM exam_attempt WHERE id = ?", (ea["id"],)).fetchone()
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


def finish_exam(con, ea, auto: bool = False, at: str | None = None):
    """Сдача аттестации (§13.1): все черновики проверяются на сервере; без ответа — неверно. После сдачи менять нельзя.
    auto — сдана сервером по истечении времени: дата сдачи = срок (ответы те, что были к сроку);
    at — момент закрытия аттестации расписанием (§14.3)."""
    if ea["finished_at"]:
        return ea
    run = con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone()
    b = bankmod.by_id(con, run["bank_version_id"])
    q = _queue(con, run["id"])
    t = now()
    if at and parse_iso(at) and parse_iso(at) < parse_iso(t):
        t = at
    elif auto:
        dl = timing.deadline(con, run)
        t = iso(dl) if dl and parse_iso(t) > dl else t
    for qrow in q:
        att = con.execute("SELECT * FROM attempt WHERE run_id = ? AND queue_pos = ? ORDER BY id DESC LIMIT 1",
                          (run["id"], qrow["pos"])).fetchone()
        if not att or att["answered_at"]:
            continue
        resp = _draft_of(con, att["id"])
        if resp is None:
            continue
        task = b.task(att["task_key"])
        item = b.item(att["task_key"], att["instance_no"])
        ctx = check_ctx(b, task, item, att)
        try:
            resp = validate_response(task["engine"], item["public"]["payload"], resp)
            r = checks.check(task["engine"], item["public"]["payload"], item["answer"], resp, ctx)
        except ApiError:  # неполный черновик (diag без действия и т. п.) — неверно
            r = {"result": "wrong", "score": 0, "errorCode": None, "marks": []}
        marks_json = None
        if task["engine"] == "find" and r.get("marks"):
            marks_json = dumps([{"index": m["index"], "x": resp["marks"][m["index"] - 1]["x"],
                                 "y": resp["marks"][m["index"] - 1]["y"], "zoneId": m["zoneId"]} for m in r["marks"]])
        sig = locks.answer_sig(task["engine"], resp, r.get("marks")) if r["result"] != "correct" else None
        con.execute("UPDATE attempt SET answered_at = ?, response_json = ?, result = ?, score = ?, error_code = ?, "
                    "feedback_json = ?, marks_json = ?, answer_sig = ? WHERE id = ?",
                    (t, canon(resp), r["result"], r["score"], r["errorCode"], dumps({"accepted": True}), marks_json, sig, att["id"]))
        con.execute("DELETE FROM answer_draft WHERE attempt_id = ?", (att["id"],))
        if sig:   # §17: совпадения неверных ответов и в аттестации
            locks.flag_same_errors(con, att, run, sig, t)
        con.execute("UPDATE queue SET done = ? WHERE run_id = ? AND pos = ?", (ANSWERED, run["id"], qrow["pos"]))
    correct = con.execute("SELECT COUNT(*) FROM attempt WHERE run_id = ? AND result = 'correct'", (run["id"],)).fetchone()[0]
    pct = round(100 * correct / len(q)) if q else 0
    pass_pct = config.admit_pct((b.chapter(run["chapter_id"]).get("attestation") or {}).get("passPct"))
    con.execute("UPDATE exam_attempt SET finished_at = ?, score_pct = ?, passed = ?, auto_finished = ? WHERE id = ?",
                (t, pct, int(pct >= pass_pct), int(auto), ea["id"]))
    if run["status"] != "closed":
        con.execute("UPDATE run SET status = 'closed', closed_at = ? WHERE id = ?", (t, run["id"]))
    ea = con.execute("SELECT * FROM exam_attempt WHERE id = ?", (ea["id"],)).fetchone()
    if ea["passed"]:
        con.execute("UPDATE exam_attempt SET act_code = ? WHERE id = ?", (act_code(con, ea), ea["id"]))
        ea = con.execute("SELECT * FROM exam_attempt WHERE id = ?", (ea["id"],)).fetchone()
    audit(con, ea["user_id"], "exam_finish", f"exam_attempt:{ea['id']}", {"scorePct": pct, "auto": auto})
    return ea


def settle_exams(con, user_ids: list[int]) -> None:
    """Аттестации с истёкшим сроком сдаются при любом запросе (фоновых потоков нет): студент, кабинет, профиль."""
    if not user_ids:
        return
    ph = ",".join("?" * len(user_ids))
    for r in con.execute(f"SELECT r.* FROM run r JOIN exam_attempt ea ON ea.run_id = r.id WHERE r.user_id IN ({ph}) "
                         f"AND r.mode = 'exam' AND r.status = 'in_progress' AND ea.finished_at IS NULL", user_ids).fetchall():
        _live_run(con, r)


def attestation_finish(req: Request):
    require_user(req)
    con = req.con
    ea = _own_exam_attempt(req, req.int_param("examAttemptId"))
    if not ea["finished_at"]:
        run = con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone()
        _live_run(con, run)  # срок вышел — сдаётся автоматически с датой = срок
        ea = finish_exam(con, con.execute("SELECT * FROM exam_attempt WHERE id = ?", (ea["id"],)).fetchone())
    return 200, {"result": exam_result(con, ea)}


def attestation_get(req: Request):
    require_user(req)
    ea = _own_exam_attempt(req, req.int_param("examAttemptId"))
    if not ea["finished_at"]:
        _live_run(req.con, req.con.execute("SELECT * FROM run WHERE id = ?", (ea["run_id"],)).fetchone())
        ea = req.con.execute("SELECT * FROM exam_attempt WHERE id = ?", (ea["id"],)).fetchone()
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
            "oral": _act_oral(con, b, run, ch, ea)}


def _act_oral(con, b, run, ch: dict, ea) -> dict:
    """§26: устный ответ по главе — из oral_grade (третья оценка); ok — оценка поставлена (True), «не ответил» (False)."""
    from . import grading
    o = grading.oral_row(con, ea["user_id"], ch["id"])
    if o is None and ea["oral_ok"] is not None:   # отметка «защита акта» до 31.12.2026 (без процента)
        return {"questions": oral_questions(con, b, run, ch), "ok": bool(ea["oral_ok"]), "comment": ea["oral_comment"],
                "status": "legacy", "enteredPoints": None}
    return {"questions": oral_questions(con, b, run, ch),
            "ok": None if o is None else (not o["noAnswer"]), "comment": o["comment"] if o else None,
            "status": "none" if o is None else ("no_answer" if o["noAnswer"] else "graded"),
            "enteredPoints": o["enteredPoints"] if o else None}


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

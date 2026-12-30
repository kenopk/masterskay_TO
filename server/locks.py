"""Закрытие работы на 80 % и защита от обмена ответами (правка заказчика 29.12.2026, CONTRACT.md §17).

Закрытие: студент закрыл прохождение работы (все задания решены) и доля заданий, решённых с первой попытки, ≥ LOCK_PCT —
работа для него закрыта: итог виден, «Пройти заново» нельзя. Открыть снова может только преподаватель своей группы
(POST /t/work-orders/{woId}/reopen) — прохождения работы уходят в архив (не удаляются), запись в журнал wo_reopen и
audit_log; следующее прохождение — с другим вариантом (сдвиг как у возврата §6.5) и невиденными фото; в зачёт идёт оно.
Состояние не хранится, а выводится из прохождений и журнала открытий (как оценки §12.3).

Защита от обмена ответами:
- порядок вариантов, подписей, причин и шагов у каждого студента свой (shuffle_payload — детерминированно от id студента,
  попытка и перезагрузка показывают тот же порядок); id вариантов непрозрачные и одинаковые у всех — проверка не меняется;
- верный ответ после проверки не показывается (лестница ТАКТ §4.2, распиновка — только «верно N из M»);
- проверка только на сервере; время показа и ответа каждой попытки в журнале (attempt.shown_at / answered_at);
- одинаковые НЕВЕРНЫЕ ответы студентов одной группы на один и тот же экземпляр задания за SAME_WINDOW_MIN минут →
  флаг same_errors у обоих и строка в «Совпадениях» кабинета (GET /t/groups/{g}/coincidences). Это повод поговорить, не санкция.
"""
from __future__ import annotations

import hashlib
import json
from datetime import timedelta

from . import checks12, config  # checks12 — раунд B 30.12 (перемешивание списков движков 1.2)
from .core import canon, parse_iso, iso

LOCK_PCT = config.LOCK_PCT                # закрыть работу, если с первой попытки решено ≥ 80 % заданий
SAME_WINDOW_MIN = config.SAME_WINDOW_MIN  # окно «за короткое время» для совпадений неверных ответов
SAME_CHAIN_MIN = config.SAME_CHAIN_MIN    # пара с ≥ 3 совпадениями — «цепочка»


def H(s: str) -> int:
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:4], "big")


# ---------- обязательные вопросы (правка 30.12, research/metodist/mandatory.md) ----------
def mandatory_of(con, run) -> set[str]:
    """Ключи обязательных заданий банка прохождения (только для работ: в тренировке и аттестации их нет)."""
    if run["mode"] != "train":
        return set()
    from . import bank as bankmod
    return bankmod.by_id(con, run["bank_version_id"]).mandatory


def _first_results(con, run_id: int) -> tuple[list[str], dict]:
    """(задания прохождения по порядку номеров, задание → результат первой попытки)."""
    tasks = list(dict.fromkeys(r[0] for r in con.execute(
        "SELECT task_key FROM queue WHERE run_id = ? AND is_return = 0 ORDER BY pos", (run_id,))))
    first: dict = {}
    for a in con.execute("SELECT task_key, result FROM attempt WHERE run_id = ? AND answered_at IS NOT NULL ORDER BY id", (run_id,)):
        first.setdefault(a["task_key"], a["result"])
    return tasks, first


def mandatory_summary(con, run, tasks: list[str] | None = None, first: dict | None = None) -> dict | None:
    """{total, firstOk, solved, failed:[номер], todo:[номер], ok} — обязательные прохождения; None, если их нет.
    failed — первая попытка была неверной (зачёта по работе не будет), todo — ещё не отвечено."""
    mand = mandatory_of(con, run)
    if not mand:
        return None
    if tasks is None or first is None:
        tasks, first = _first_results(con, run["id"])
    mk = [k for k in tasks if k in mand]
    if not mk:
        return None
    solved = {r[0] for r in con.execute("SELECT DISTINCT task_key FROM attempt WHERE run_id = ? AND result = 'correct'", (run["id"],))}
    failed = [tasks.index(k) + 1 for k in mk if k in first and first[k] != "correct"]
    todo = [tasks.index(k) + 1 for k in mk if k not in first]
    ok_n = sum(1 for k in mk if first.get(k) == "correct")
    return {"total": len(mk), "firstOk": ok_n, "solved": sum(1 for k in mk if k in solved), "failed": failed, "todo": todo,
            "ok": ok_n == len(mk), "nos": [tasks.index(k) + 1 for k in mk]}


# ---------- закрытие работы ----------
def raw_first_pct(con, run_id: int, run=None) -> float:
    """Доля заданий, решённых с первой попытки, без округления (24 из 30 = 80 %, 23 из 30 = 76,7 %).
    Правка 30.12: обязательные вопросы в процент не входят (ни в числитель, ни в знаменатель)."""
    tasks, first = _first_results(con, run_id)
    if run is None:
        run = con.execute("SELECT * FROM run WHERE id = ?", (run_id,)).fetchone()
    mand = mandatory_of(con, run) if run is not None else set()
    tasks = [k for k in tasks if k not in mand] or tasks
    return 100 * sum(1 for k in tasks if first.get(k) == "correct") / len(tasks) if tasks else 0.0


def lock_state(con, user_id: int, wo_id: str, runs=None) -> dict:
    """{locked, scorePct, lockedAt, lockPct, reopens, reopenedAt, reopenedBy} для студента и работы."""
    if runs is None:
        runs = con.execute("SELECT * FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train' AND archived = 0 "
                           "ORDER BY id", (user_id, wo_id)).fetchall()
    ro = con.execute("SELECT r.at, r.last_run_id, u.last_name, u.first_name FROM wo_reopen r LEFT JOIN user u ON u.id = r.teacher_id "
                     "WHERE r.user_id = ? AND r.wo_id = ? ORDER BY r.id", (user_id, wo_id)).fetchall()
    last = ro[-1]["at"] if ro else None
    after = (ro[-1]["last_run_id"] or 0) if ro else 0
    score_ok = [r for r in runs if r["status"] == "closed" and r["first_try_pct"] is not None
                and r["first_try_pct"] >= LOCK_PCT - 1 and r["id"] > after and raw_first_pct(con, r["id"], r) >= LOCK_PCT]
    msum = {r["id"]: mandatory_summary(con, r) for r in score_ok}
    # правка 30.12: зачёт — ещё и все обязательные решены с первой попытки в том же прохождении
    hit = [r for r in score_ok if not msum[r["id"]] or msum[r["id"]]["ok"]]
    by = None
    if ro and ro[-1]["last_name"]:
        by = f"{ro[-1]['last_name']} {ro[-1]['first_name'][:1]}."
    out = {"locked": bool(hit), "scorePct": round(hit[-1]["first_try_pct"]) if hit else None,
           "lockedAt": hit[0]["closed_at"] if hit else None, "lockPct": LOCK_PCT,
           "reopens": len(ro), "reopenedAt": last, "reopenedBy": by}
    closed = [r for r in runs if r["status"] == "closed" and r["id"] > after]
    if closed:   # обязательные последнего закрытого прохождения (для итога, карточки и кабинета)
        ref = hit[-1] if hit else closed[-1]
        ms = msum.get(ref["id"]) if ref["id"] in msum else mandatory_summary(con, ref)
        if ms:
            out["mandatory"] = ms
            # ≥ 80 % по обычным, но обязательные не с первой попытки — не зачтена, нужно пройти заново
            out["needMandatory"] = not hit and ref["id"] in msum
    return out


def mandatory_text(ms: dict | None) -> str:
    """«Обязательные: решены с первой попытки 5 из 6, не решены № 27» — для итога и кабинета."""
    if not ms:
        return ""
    t = f"Обязательные вопросы: с первой попытки {ms['firstOk']} из {ms['total']}"
    if ms.get("failed"):
        t += ", с ошибкой № " + ", ".join(str(n) for n in ms["failed"])
    return t + "."


def locked_error_text(st: dict) -> str:
    return (f"Работа зачтена ({st['scorePct']} % с первой попытки, нужно {LOCK_PCT} %). "
            "Итог виден, пройти заново нельзя. Открыть снова может преподаватель.")


def shifted_variant(v: int, k: int) -> int:
    """Новое прохождение после k-го «Открыть снова» — другой вариант (как возврат «другим вариантом» §6.5)."""
    return 1 + (v - 1 + 37 * k) % 100 if k else v


# ---------- свой порядок вариантов у каждого студента ----------
def _shuffled(lst: list, seed: str) -> list:
    return sorted(lst, key=lambda o: H(f"{seed}|{o.get('id') if isinstance(o, dict) else o}"))


def shuffle_payload(engine: str, payload: dict, user_id: int, task_key: str, instance_no: int) -> dict:
    """Копия payload с порядком вариантов, своим для студента. «Сравни» (вариант = фото) не трогаем."""
    seed = f"pshuf|{user_id}|{task_key}|{instance_no}"
    p = dict(payload)
    if engine == "choice" and not p.get("photos") and isinstance(p.get("options"), list):
        p["options"] = _shuffled(p["options"], seed + "|options")
    elif engine == "label" and isinstance(p.get("labels"), list):
        p["labels"] = _shuffled(p["labels"], seed + "|labels")
    elif engine == "match":
        for k in ("left", "right"):
            if isinstance(p.get(k), list):
                p[k] = _shuffled(p[k], f"{seed}|{k}")
    elif engine == "diag":
        for k in ("causes", "actions"):
            if isinstance(p.get(k), list):
                p[k] = _shuffled(p[k], f"{seed}|{k}")
    elif engine == "order" and isinstance(p.get("items"), list):
        p["items"] = _shuffled(p["items"], seed + "|items")
    elif engine == "pinout" and isinstance(p.get("labels"), list):
        p["labels"] = _shuffled(p["labels"], seed + "|labels")
    elif engine in checks12.SHUFFLE:   # раунд B 30.12: причины/приборы осциллограммы, блоки согласования
        for k in checks12.SHUFFLE[engine]:
            if isinstance(p.get(k), list):
                p[k] = _shuffled(p[k], f"{seed}|{k}")
    return p


# ---------- совпадения неверных ответов ----------
def answer_sig(engine: str, response: dict, marks: list | None) -> str:
    """Подпись ответа для сравнения между студентами: find/series — по зонам отметок, остальное — канонический JSON.
    id вариантов одинаковые у всех студентов (порядок свой), поэтому одинаковый выбор даёт одинаковую подпись."""
    if engine in ("find", "series") and marks is not None:
        if engine == "find":
            body = sorted(str(m.get("zoneId")) for m in marks)
        else:
            body = [str(m.get("zoneId")) for m in marks]
        return hashlib.sha256(canon({"z": body}).encode("utf-8")).hexdigest()[:16]
    r = dict(response or {})
    if engine == "choice":
        r["selected"] = sorted(r.get("selected") or [])
    if engine in ("input", "uart"):
        r = {"value": " ".join(str(r.get("value", "")).split()).casefold().replace(",", ".")}
    return hashlib.sha256(canon(r).encode("utf-8")).hexdigest()[:16]


def flag_same_errors(con, att, run, sig: str, at: str) -> list[int]:
    """После неверного ответа: те же экземпляр и неверный ответ у студентов той же группы за окно → флаги обоим.
    → id студентов, с кем совпало."""
    u = con.execute("SELECT group_id FROM user WHERE id = ?", (att["user_id"],)).fetchone()
    if not u or u["group_id"] is None:
        return []
    since = iso(parse_iso(at) - timedelta(minutes=SAME_WINDOW_MIN))
    until = iso(parse_iso(at) + timedelta(minutes=SAME_WINDOW_MIN))
    rows = con.execute(
        "SELECT a.id, a.user_id, a.run_id FROM attempt a JOIN user s ON s.id = a.user_id "
        "WHERE a.task_key = ? AND a.instance_no = ? AND a.answer_sig = ? AND a.user_id <> ? AND s.group_id = ? AND s.deleted_at IS NULL "
        "AND a.answered_at >= ? AND a.answered_at <= ? AND a.result <> 'correct' ORDER BY a.id",
        (att["task_key"], att["instance_no"], sig, att["user_id"], u["group_id"], since, until)).fetchall()
    others = sorted({r["user_id"] for r in rows})
    if not others:
        return []
    det = {"taskKey": att["task_key"], "instance": att["instance_no"], "sig": sig, "with": others, "windowMin": SAME_WINDOW_MIN}
    con.execute("INSERT INTO flag(user_id, run_id, attempt_id, kind, at, count, details_json) VALUES (?, ?, ?, 'same_errors', ?, 1, ?)",
                (att["user_id"], run["id"], att["id"], at, json.dumps(det, ensure_ascii=False)))
    for r in rows:   # второй стороне — один флаг на её попытку
        if not con.execute("SELECT 1 FROM flag WHERE attempt_id = ? AND kind = 'same_errors'", (r["id"],)).fetchone():
            con.execute("INSERT INTO flag(user_id, run_id, attempt_id, kind, at, count, details_json) "
                        "VALUES (?, ?, ?, 'same_errors', ?, 1, ?)",
                        (r["user_id"], r["run_id"], r["id"], at,
                         json.dumps({**det, "with": [att["user_id"]]}, ensure_ascii=False)))
    return others

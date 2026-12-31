"""Время на выполнение (CONTRACT §13.2): лимиты преподавателя, отсчёт на сервере, остаток, превышение.

Правила:
- лимит задаёт преподаватель группы на работу (kind 'wo', target = id работы) и на аттестацию главы
  (kind 'exam', target = id главы); «для всех моих групп» — значение по умолчанию, групповое главнее;
  у группы с несколькими преподавателями из значений по умолчанию берётся меньшее; значение админа — для всех групп;
- отсчёт начинается при первом открытии работы/аттестации студентом, когда лимит уже есть
  (run.timer_started_at — время сервера; часы браузера ни на что не влияют);
- пока run открыт, limit_min обновляется при каждом запросе (преподаватель может добавить время), после
  закрытия — заморожен; time_up_at — когда сервер впервые увидел, что время вышло;
- фоновых потоков нет: истечение проверяется при любом запросе (sync_timer).
"""
from __future__ import annotations

import math
from datetime import timedelta

from .core import iso, now, now_dt, parse_iso

KINDS = ("wo", "exam")
MAX_MIN = 600


def kind_of(run) -> tuple[str, str] | None:
    """(kind, target) для лимита этого прохождения или None (бесконечный тест без лимита)."""
    if run["mode"] == "train" and run["work_order_id"]:
        return "wo", run["work_order_id"]
    if run["mode"] == "exam":
        return "exam", run["chapter_id"]
    return None


def default_limit(con, group_id: int, kind: str, target: str) -> int | None:
    r = con.execute("SELECT MIN(tl.minutes) FROM time_limit tl JOIN user u ON u.id = tl.teacher_id "
                    "WHERE tl.group_id IS NULL AND tl.kind = ? AND tl.target = ? AND (u.role = 'admin' OR tl.teacher_id IN "
                    "(SELECT teacher_id FROM teacher_group WHERE group_id = ?))", (kind, target, group_id)).fetchone()
    return r[0] if r and r[0] is not None else None


def group_limit(con, group_id: int, kind: str, target: str) -> int | None:
    r = con.execute("SELECT minutes FROM time_limit WHERE group_id = ? AND kind = ? AND target = ?",
                    (group_id, kind, target)).fetchone()
    return r[0] if r else None


def resolve(con, group_id: int | None, kind: str, target: str) -> tuple[int | None, str | None]:
    """(минуты, источник «group»|«default») для группы; без группы — (None, None)."""
    if group_id is None:
        return None, None
    g = group_limit(con, group_id, kind, target)
    if g is not None:
        return g, "group"
    d = default_limit(con, group_id, kind, target)
    return (d, "default") if d is not None else (None, None)


def _exam_closes(con, run):
    """§26: «закрыть в …» из расписания аттестации — тоже срок (раньше лимита, если закрывается раньше). Расписание
    читается живым: преподаватель может продлить окно во время аттестации. Нет правила — окно сессии (exam.closes_at)."""
    if run["mode"] != "exam":
        return None
    from . import schedule
    u = con.execute("SELECT * FROM user WHERE id = ?", (run["user_id"],)).fetchone()
    st = schedule.access(con, u, "exam", run["chapter_id"]) if u else None
    if st and st["state"] in ("open", "closed") and st["closesAt"]:
        return parse_iso(st["closesAt"])   # закрыли «Закрыть сейчас» или прошло «закрыть в …» — тот момент
    if st and st["state"] == "open":
        return None
    r = con.execute("SELECT e.closes_at FROM exam_attempt ea JOIN exam e ON e.id = ea.exam_id WHERE ea.run_id = ?",
                    (run["id"],)).fetchone()
    return parse_iso(r[0]) if r and r[0] else None


def sync_timer(con, run):
    """Обновляет лимит открытого прохождения, начинает отсчёт и отмечает «время вышло». Возвращает свежую строку run."""
    if run["status"] != "in_progress" or run["archived"]:
        return run
    k = kind_of(run)
    if not k:
        return run
    u = con.execute("SELECT group_id FROM user WHERE id = ?", (run["user_id"],)).fetchone()
    minutes, _src = resolve(con, u["group_id"] if u else None, *k)
    started = run["timer_started_at"]
    if minutes is not None and not started:
        started = now()
    changed = minutes != run["limit_min"] or started != run["timer_started_at"]
    time_up = run["time_up_at"]
    dl = _deadline(con, {**dict(run), "limit_min": minutes, "timer_started_at": started})
    if dl is not None and not time_up and now_dt() >= dl:
        time_up = iso(dl)
        changed = True
    if changed:
        con.execute("UPDATE run SET limit_min = ?, timer_started_at = ?, time_up_at = ? WHERE id = ?",
                    (minutes, started, time_up, run["id"]))
        run = con.execute("SELECT * FROM run WHERE id = ?", (run["id"],)).fetchone()
    return run


def _deadline(con, run):
    dl = None
    if run["limit_min"] and run["timer_started_at"]:
        dl = parse_iso(run["timer_started_at"]) + timedelta(minutes=run["limit_min"])
    closes = _exam_closes(con, run)
    if closes is not None and (dl is None or closes < dl):
        dl = closes
    return dl


def deadline(con, run):
    return _deadline(con, run)


def over_min(end, dl) -> int:
    """Превышение в минутах (вверх: 10 секунд сверх срока — уже 1 минута)."""
    if dl is None or end is None or end <= dl:
        return 0
    return math.ceil((end - dl).total_seconds() / 60)


def is_late(con, run) -> bool:
    dl = _deadline(con, run)
    return dl is not None and now_dt() >= dl


def timer_json(con, run) -> dict | None:
    """Таймер для полосы задания: остаток по серверному времени. None — без ограничения."""
    dl = _deadline(con, run)
    if dl is None:
        return None
    t = now_dt()
    end = parse_iso(run["closed_at"]) if run["status"] == "closed" and run["closed_at"] else None
    ref = end or t
    left = max(0, int((dl - t).total_seconds())) if end is None else None
    return {"limitMin": run["limit_min"], "startedAt": run["timer_started_at"] or run["started_at"],
            "deadline": iso(dl), "serverNow": iso(t), "leftSec": left, "over": ref >= dl,
            "overMin": over_min(ref, dl), "finishedAt": run["closed_at"] if end else None}


def work_time(con, run, finished_at: str | None = None) -> dict | None:
    """Время выполнения для преподавателя и профиля: начал, закончил, сколько ушло, лимит, превышение."""
    if not run:
        return None
    start = run["timer_started_at"] or run["started_at"]
    fin = finished_at or (run["closed_at"] if run["status"] == "closed" else None)
    end = parse_iso(fin) if fin else now_dt()
    spent = max(0, round((end - parse_iso(start)).total_seconds() / 60)) if start else None
    dl = None
    if run["limit_min"] and run["timer_started_at"]:
        dl = parse_iso(run["timer_started_at"]) + timedelta(minutes=run["limit_min"])
    return {"startedAt": start, "finishedAt": fin, "spentMin": spent, "limitMin": run["limit_min"],
            "overMin": over_min(end, dl) if dl else 0, "timeUp": bool(run["time_up_at"]) or (dl is not None and end >= dl)}

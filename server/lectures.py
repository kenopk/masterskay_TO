"""Лекции (CONTRACT.md §12.4): GET /api/lectures — список по главам, GET /api/lectures/{id} — текст JSON-блоками.

Источник — content/chapter-N/lectures/N.M.md (МЕТОДИСТЫ), разбор Markdown-подмножества — tools/build_bank.py
при сборке банка (content/SCHEMA.md §9). Сервер отдаёт готовые блоки: клиент рисует их без innerHTML.
"""
from __future__ import annotations

from . import bank as bankmod
from .auth import require_user
from .core import Request, not_found


def lecture_list(req: Request):
    require_user(req)
    b = bankmod.current(req.con)
    return 200, {"chapters": b.lecture_chapters}


def lecture_get(req: Request):
    require_user(req)
    b = bankmod.current(req.con)
    lec = b.lectures.get(req.params.get("lectureId", ""))
    if not lec:
        raise not_found("Нет такой лекции")
    return 200, {"lecture": lec}

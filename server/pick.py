"""Сколько и какие задания выдать за одно прохождение работы (правка заказчика 31.12.2026, CONTRACT §27).

«Давай ограничимся 100 заданиями… сделаем стандартом 100 заданий, чтобы везде оно было»: база работы не урезается,
при старте прохождения из неё выбирается perRun заданий (по умолчанию 100, bank.json → tasksPerRun):
- все обязательные вопросы;
- интерактивные (все движки, кроме choice / input / uart / scope — как считает МЕТОДИСТ) — так, чтобы их было
  не меньше interactivePct (70 %) от выданных, если хватает места и заданий;
- остальное — по участкам лекции (у задания — пункт лекции, иначе тип): каждый следующий берётся из участка, откуда
  взято меньше всего, — так выборка покрывает всю лекцию;
- сначала задания, которых студент ещё не видел (не было попытки ни в одном прохождении), затем у которых есть
  невиденное фото (§14.1а), и только потом остальные; при равенстве — порядок по H(seed|ключ): у каждого студента
  и каждого прохождения своя выборка;
- выданные идут в порядке базы (по участкам).
В работе не больше perRun заданий — выдаются все, как раньше.

Зеркало: web/src/core/pick.ts (общие случаи — tests/fixtures/pick-cases.json).
"""
from __future__ import annotations

import math

from .bank import H

TEXT_ENGINES = {"choice", "input", "uart", "scope"}
INTERACTIVE_PCT = 70


def is_interactive(engine: str | None) -> bool:
    return (engine or "") not in TEXT_ENGINES


def topic_of(meta: dict) -> str:
    lec = meta.get("lecture") or {}
    return (lec.get("label") if isinstance(lec, dict) else None) or meta.get("type") or ""


def pick(keys: list[str], meta: dict[str, dict], n: int, seed: str, seen: set[str] | None = None,
         stale: set[str] | None = None, interactive_pct: int = INTERACTIVE_PCT) -> list[str]:
    """keys — задания работы в порядке базы; meta[key] = {mandatory, engine, lecture, type};
    seen — задания, которые студент уже видел; stale — задания с фото, у которых все фото уже видены."""
    if len(keys) <= n:
        return list(keys)
    seen = seen or set()
    stale = stale or set()
    mand = [k for k in keys if meta[k].get("mandatory")]
    rest = max(0, n - len(mand))
    inter = [k for k in keys if not meta[k].get("mandatory") and is_interactive(meta[k].get("engine"))]
    text = [k for k in keys if not meta[k].get("mandatory") and not is_interactive(meta[k].get("engine"))]
    need = max(0, math.ceil(interactive_pct * n / 100) - sum(1 for k in mand if is_interactive(meta[k].get("engine"))))
    want_i = min(len(inter), rest, need)
    want_t = min(len(text), rest - want_i)
    want_i = min(len(inter), rest - want_t)   # текстовых не хватило — добираем интерактивными
    h = {k: H(f"{seed}|{k}") for k in inter + text}
    taken: dict[str, int] = {}   # общий счёт по участкам: текстовые добирают участки, не покрытые интерактивными
    chosen = set(mand) | set(_spread(inter, want_i, meta, h, seen, stale, taken)) | set(_spread(text, want_t, meta, h, seen, stale, taken))
    return [k for k in keys if k in chosen]


def _spread(cands: list[str], m: int, meta: dict[str, dict], h: dict[str, int], seen: set[str], stale: set[str],
            taken: dict[str, int]) -> list[str]:
    """m заданий из cands: (не видел → есть невиденное фото → остальные), внутри — участок, откуда взято меньше всего,
    затем H(seed|ключ), затем ключ. Жадно, детерминированно."""
    left = sorted(cands, key=lambda k: (k in seen, k in stale, h[k], k))
    out: list[str] = []
    while len(out) < m and left:
        tier = (left[0] in seen, left[0] in stale)
        best_i, best = 0, None
        for i, k in enumerate(left):
            if (k in seen, k in stale) != tier:
                break
            r = taken.get(topic_of(meta[k]), 0)
            if best is None or r < best:
                best_i, best = i, r
                if r == 0:
                    break
        k = left.pop(best_i)
        taken[topic_of(meta[k])] = taken.get(topic_of(meta[k]), 0) + 1
        out.append(k)
    return out


def summary(keys: list[str], meta: dict[str, dict]) -> dict:
    """Сколько выдано, обязательных и интерактивных (для отчётов и тестов)."""
    inter = sum(1 for k in keys if is_interactive(meta[k].get("engine")))
    return {"total": len(keys), "mandatory": sum(1 for k in keys if meta[k].get("mandatory")),
            "interactive": inter, "interactivePct": round(100 * inter / len(keys), 1) if keys else 0.0}

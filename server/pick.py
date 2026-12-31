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
- pick() возвращает выбранные в порядке базы, порядок прохождения даёт mix() (правка 31.12, вечер, §28):
  «всё вперемешку, чтобы не скучно было отвечать… у кого-то 1 интерактив 1 вопрос, у кого-то 2 интерактива 1 вопрос,
  а потом 2 вопроса 1 интерактив» — свой порядок у каждого студента: чередуются пачки интерактивных и текстовых
  по 1–3 задания (длиннее — только если одного вида намного больше), обязательные — тоже внутри, не в конце.
В работе не больше perRun заданий — выдаются все, как раньше (в порядке базы).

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
         stale: set[str] | None = None, interactive_pct: int = INTERACTIVE_PCT, keep: list[str] | None = None) -> list[str]:
    """keys — задания работы в порядке базы; meta[key] = {mandatory, engine, lecture, type};
    seen — задания, которые студент уже видел; stale — задания с фото, у которых все фото уже видены;
    keep — задания, которые обязательно остаются (перевод начатого прохождения на 100, §28: уже отвеченные),
    не больше n — их считают в доли 70/30 наравне с обязательными."""
    if len(keys) <= n:
        return list(keys)
    seen = seen or set()
    stale = stale or set()
    kset = set(keep or [])
    fixed = [k for k in keys if k in kset]
    fixed += [k for k in keys if meta[k].get("mandatory") and k not in kset][:max(0, n - len(fixed))]
    fset = set(fixed)
    mand = fixed
    rest = max(0, n - len(mand))
    inter = [k for k in keys if k not in fset and not meta[k].get("mandatory") and is_interactive(meta[k].get("engine"))]
    text = [k for k in keys if k not in fset and not meta[k].get("mandatory") and not is_interactive(meta[k].get("engine"))]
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


def _parts(total: int, runs: int, cap: int, seed: str, tag: str) -> list[int]:
    """total заданий на runs пачек по 1..cap: всем по одному, остаток раздаётся по одному в случайные неполные пачки."""
    parts = [1] * runs
    for j in range(total - runs):
        free = [i for i, v in enumerate(parts) if v < cap]
        parts[free[H(f"{seed}|part|{tag}|{j}") % len(free)]] += 1
    return parts


MAX_RUN = 3


def mix(keys: list[str], meta: dict[str, dict], seed: str, head: list[str] | None = None) -> list[str]:
    """Порядок прохождения (§28): head (уже отвеченные при переводе прохождения на 100) — первыми, как были; остальные
    вперемешку: пачки интерактивных и текстовых по 1..3 чередуются; сколько пачек и какой длины — от seed
    (у каждого студента и прохождения свой порядок, повторный вход — тот же). Внутри вида — по H(seed|mix|ключ)."""
    head = [k for k in (head or []) if k in set(keys)]
    hs = set(head)
    rest = [k for k in keys if k not in hs]
    order = lambda lst: sorted(lst, key=lambda k: (H(f"{seed}|mix|{k}"), k))
    ii = order([k for k in rest if is_interactive(meta[k].get("engine"))])
    tt = order([k for k in rest if not is_interactive(meta[k].get("engine"))])
    a, b = len(ii), len(tt)
    if not a or not b:
        return head + ii + tt
    cap_a = max(MAX_RUN, -(-a // (b + 1)))   # одного вида намного больше — пачки длиннее, но чередование остаётся
    cap_b = max(MAX_RUN, -(-b // (a + 1)))
    lo_a, lo_b = -(-a // cap_a), -(-b // cap_b)
    pairs = [(ra, rb) for ra in range(lo_a, a + 1) for rb in (ra - 1, ra, ra + 1) if lo_b <= rb <= b]
    ra, rb = pairs[H(f"{seed}|runs") % len(pairs)]
    if ra > rb:
        first_i = True
    elif rb > ra:
        first_i = False
    else:
        last = None
        if head:
            last = is_interactive(meta[head[-1]].get("engine"))
        first_i = (not last) if last is not None else H(f"{seed}|first") % 2 == 0
    pa, pb = _parts(a, ra, cap_a, seed, "i"), _parts(b, rb, cap_b, seed, "t")
    out, i, t = list(head), 0, 0
    for r in range(max(ra, rb)):
        for is_i in ((True, False) if first_i else (False, True)):
            if is_i and r < ra:
                out += ii[i:i + pa[r]]; i += pa[r]
            elif not is_i and r < rb:
                out += tt[t:t + pb[r]]; t += pb[r]
    return out


def longest_run(keys: list[str], meta: dict[str, dict]) -> int:
    """Самая длинная серия заданий одного вида подряд (для тестов и отчёта)."""
    best = cur = 0
    prev = None
    for k in keys:
        v = is_interactive(meta[k].get("engine"))
        cur = cur + 1 if v == prev else 1
        prev = v
        best = max(best, cur)
    return best


def summary(keys: list[str], meta: dict[str, dict]) -> dict:
    """Сколько выдано, обязательных и интерактивных (для отчётов и тестов)."""
    inter = sum(1 for k in keys if is_interactive(meta[k].get("engine")))
    return {"total": len(keys), "mandatory": sum(1 for k in keys if meta[k].get("mandatory")),
            "interactive": inter, "interactivePct": round(100 * inter / len(keys), 1) if keys else 0.0}

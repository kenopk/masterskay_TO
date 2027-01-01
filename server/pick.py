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
§29 (01.01.2027, решение заказчика для 1.1: 30 устно, 30 кристаллы процессора и видеокарты, 20 кристаллы чипа МК,
20 фото МК): у работы могут быть корзины buckets (id → число, сумма = perRun), у задания — bucket; тогда вместо 70/30
из каждой корзины берётся её число (_pick_buckets), порядок — тот же mix().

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
         stale: set[str] | None = None, interactive_pct: int = INTERACTIVE_PCT, keep: list[str] | None = None,
         buckets: dict[str, int] | None = None, info: dict | None = None, kinds: dict[str, str] | None = None) -> list[str]:
    """keys — задания работы в порядке базы; meta[key] = {mandatory, engine, lecture, type, bucket};
    seen — задания, которые студент уже видел; stale — задания с фото, у которых все фото уже видены;
    keep — задания, которые обязательно остаются (перевод начатого прохождения на 100, §28: уже отвеченные),
    не больше n — их считают в доли 70/30 (или в свои корзины) наравне с обязательными.
    buckets — корзины работы (§29: id → сколько выдать, сумма = n): если заданы, выборка идёт по корзинам, а не 70/30;
    info — сюда пишется раскладка по корзинам и нехватка (для аудита); kinds — тип корзины для добора, если задан
    в работе (bucketKinds: id → "text" / "interactive"), иначе — по большинству её заданий."""
    if len(keys) <= n:
        return list(keys)
    seen = seen or set()
    stale = stale or set()
    kset = set(keep or [])
    fixed = [k for k in keys if k in kset]
    fixed += [k for k in keys if meta[k].get("mandatory") and k not in kset][:max(0, n - len(fixed))]
    if buckets:
        return _pick_buckets(keys, meta, n, seed, seen, stale, fixed, buckets, info, kinds)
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


def bucket_of(meta: dict) -> str:
    return meta.get("bucket") or ""


def bucket_kinds(keys: list[str], meta: dict[str, dict], buckets: dict[str, int],
                 kinds: dict[str, str] | None = None) -> dict[str, bool | None]:
    """Тип корзины для добора (§29): True — интерактивная, False — текстовая; задан в работе (bucketKinds) —
    как задан, иначе большинство её заданий; None — пустая."""
    out: dict[str, bool | None] = {}
    for b in buckets:
        if (kinds or {}).get(b) in ("text", "interactive"):
            out[b] = kinds[b] == "interactive"
            continue
        ks = [k for k in keys if bucket_of(meta[k]) == b]
        out[b] = None if not ks else 2 * sum(1 for k in ks if is_interactive(meta[k].get("engine"))) >= len(ks)
    return out


def _pick_buckets(keys: list[str], meta: dict[str, dict], n: int, seed: str, seen: set[str], stale: set[str],
                  fixed: list[str], buckets: dict[str, int], info: dict | None,
                  kinds: dict[str, str] | None = None) -> list[str]:
    """§29: выборка по корзинам. Из каждой корзины — её число (обязательные и оставленные — в счёт своей корзины),
    внутри — как _spread (невиденные → невиденное фото → участок лекции → H). В корзине заданий меньше числа —
    недостающее добирается из остатка других корзин того же типа (интерактив/текст), не хватило и их — любого типа.
    Оставленных/обязательных в корзине больше числа — лишнее снимается с корзин, где больше всего осталось добрать."""
    fset = set(fixed)
    order = list(buckets)
    in_b = {b: [k for k in keys if bucket_of(meta[k]) == b] for b in order}
    kinds = bucket_kinds(keys, meta, buckets, kinds)
    fixed_b = {b: sum(1 for k in fixed if bucket_of(meta[k]) == b) for b in order}
    short = {b: max(0, buckets[b] - len(in_b[b])) for b in order}
    want = {b: max(0, min(buckets[b], len(in_b[b])) - fixed_b[b]) for b in order}
    deficit = {b: short[b] for b in order}
    slots = max(0, n - len(fixed))
    # места меньше, чем надо добрать (оставленных/обязательных больше своих чисел): сначала не добираем нехватку,
    # потом снимаем по одному с корзины, где осталось добрать больше всего (при равенстве — с последней)
    over = sum(want.values()) + sum(deficit.values()) - slots
    for b in reversed(order):
        cut = min(over, deficit[b]) if over > 0 else 0
        deficit[b] -= cut
        over -= cut
    while over > 0:
        b = max(reversed(order), key=lambda x: want[x])
        if want[b] <= 0:
            break
        want[b] -= 1
        over -= 1
    h = {k: H(f"{seed}|{k}") for k in keys if k not in fset}
    taken: dict[str, int] = {}
    chosen = list(fixed)
    for b in order:
        chosen += _spread([k for k in in_b[b] if k not in fset], want[b], meta, h, seen, stale, taken)
    borrowed: dict[str, int] = {}
    for b in order:
        d = deficit[b]
        if d <= 0:
            continue
        cs = set(chosen)
        pool = [k for x in order if x != b for k in in_b[x] if k not in cs]
        same = [k for k in pool if kinds[b] is None or is_interactive(meta[k].get("engine")) == kinds[b]]
        got = _spread(same, d, meta, h, seen, stale, taken)
        if len(got) < d:
            gs = set(got)
            got += _spread([k for k in pool if k not in gs], d - len(got), meta, h, seen, stale, taken)
        chosen += got
        if got:
            borrowed[b] = len(got)
    cs = set(chosen)
    if info is not None:
        counts: dict[str, int] = {}
        for k in chosen:
            counts[bucket_of(meta[k])] = counts.get(bucket_of(meta[k]), 0) + 1
        info.update({"buckets": {b: counts.get(b, 0) for b in order}, "outside": counts.get("", 0) + sum(
            v for x, v in counts.items() if x and x not in buckets),
            "short": {b: v for b, v in short.items() if v}, "borrowed": borrowed})
    return [k for k in keys if k in cs]


def bucket_caps(keys: list[str], meta: dict[str, dict], n: int, buckets: dict[str, int]) -> dict[str, int]:
    """Сколько заданий корзины может быть в прохождении, выданном по правилам §29 (без оставленных при переводе):
    её число (не больше заданий в ней), плюс возможный добор за нехватку в других корзинах, но не меньше обязательных."""
    in_b = {b: [k for k in keys if bucket_of(meta[k]) == b] for b in buckets}
    short = sum(max(0, buckets[b] - len(in_b[b])) for b in buckets)
    caps = {}
    for b in buckets:
        q = min(buckets[b], len(in_b[b]))
        caps[b] = max(q + min(len(in_b[b]) - q, short), min(n, sum(1 for k in in_b[b] if meta[k].get("mandatory"))))
    return caps


def off_buckets(run: list[str], keys: list[str], meta: dict[str, dict], n: int, buckets: dict[str, int] | None,
                touched: set[str]) -> bool:
    """§29: прохождение выдано не по корзинам (начато до §29 по 70/30): в какой-то корзине заданий больше, чем
    допускают правила, и это не объясняется уже начатыми (отвеченными/черновиком) и обязательными — их при переводе
    оставляют, так что переведённое прохождение повторно не переводится. Задания вне корзин (и ушедшие в другую работу) — корзина
    с числом 0; задания, которого нет в банке, не считается (его обрабатывает task_gone / reconcile)."""
    if not buckets or len(keys) <= n:
        return False
    caps = bucket_caps(keys, meta, n, buckets)
    kset = set(keys)
    cnt: dict[str, int] = {}
    tch: dict[str, int] = {}
    for k in run:
        if k not in meta:   # задания нет в банке — это не «не по корзинам», а task_gone (§24), его ловят отдельно
            continue
        b = bucket_of(meta[k]) if k in kset else ""   # ушло в другую работу — вне корзин
        b = b if b in buckets else ""
        cnt[b] = cnt.get(b, 0) + 1
        if k in touched or (meta.get(k) or {}).get("mandatory"):   # оставленные при переводе + обязательные
            tch[b] = tch.get(b, 0) + 1
    return any(c > max(caps.get(b, 0), tch.get(b, 0)) for b, c in cnt.items())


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

"""Серия «найди узел» (content/SCHEMA.md §12): задание из 4–5 фото одной базы, вопросы вперемешку между фото.

Поле задания `series` разворачивается сборкой детерминированно в экземпляры: в каждом — набор фото (без повтора
набора) и список шагов «найди X на фото N». Порядок шагов: соседние шаги — разные фото и разные узлы (если это возможно).
Шаг засчитывается кликом в любую зону из `accept` (kind словаря базы), например «охлаждение корпуса» = любой fan_*.
Ответы (зоны шагов) — только в bank.answers.json. Только стандартная библиотека.

Правка 30.12 (серия «5 фото = 5 разных плат»): в одном экземпляре — N разных фото И N разных плат/сборок. Плата
определяется ключом `model_key`: attrs.family (внешне одинаковые: все Uno-подобные) → attrs.model → id фото.
Каждое фото серии получает хотя бы один вопрос (шаги распределяются по фото поровну).
"""
from __future__ import annotations

from tools.pool import DEFAULT_TOL, POOL_MIN_SIDE, H, era_skipped, rank, short
from server.checks import zone_at

SERIES_PHOTOS = 4
SERIES_STEPS = 12
SERIES_INSTANCES = 60


def _targets(ph: dict, accept: list[str], min_rank: int) -> list[str] | None:
    """Зоны-ответы шага на фото: все зоны нужных kind. Черновая зона нужного kind → вопрос на этом фото не задаём
    (студент мог бы честно попасть в неуверенную зону). Хотя бы у одной цели центр должен попадать в неё же."""
    zs = [z for z in ph.get("zones", []) if not z.get("background") and z.get("poly")]
    tz = [z for z in zs if z.get("kind") in accept]
    if not tz or not all(rank(z.get("status")) >= min_rank for z in tz):
        return None
    ids = [z["id"] for z in tz]
    for z in tz:
        p = z["poly"]
        x, y = sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p)
        if zone_at(x, y, ph["zones"], ph["width"], ph["height"], DEFAULT_TOL, ids) == z["id"]:
            return ids
    return None


def model_key(pid: str, ph: dict) -> str:
    """Какая это плата/сборка: два фото с одним ключом в одной серии не встречаются (одна и та же плата с разных сторон,
    клоны одной модели). attrs.family — внешне одинаковые модели (аналитик фото), attrs.model — модель, иначе id фото."""
    a = ph.get("attrs") or {}
    for k in ("family", "model"):
        v = a.get(k)
        if isinstance(v, str) and v.strip():
            return f"{k}:{v.strip().lower()}"
    return "id:" + pid


def pick_distinct(ordered: list[str], photos: dict, n: int) -> list[str]:
    """Первые n фото из ordered с разными model_key (меньше n — сколько нашлось)."""
    out, keys = [], set()
    for p in ordered:
        k = model_key(p, photos[p])
        if k in keys:
            continue
        keys.add(k)
        out.append(p)
        if len(out) == n:
            break
    return out


def bases(spec: dict) -> list[str]:
    """base — одна база или список (Лаба 1: ["pc", "mb"] — пока база pc наполняется, берём и платы)."""
    b = spec.get("base")
    return list(b) if isinstance(b, list) else [b]


def available(spec: dict, photos: dict) -> dict[str, list[tuple[dict, list[str]]]]:
    """фото → [(формулировка, зоны-ответы)] для фото базы, где можно задать хотя бы minAsks вопросов."""
    min_rank = rank(spec.get("minStatus", "checked"))
    out = {}
    for pid in sorted(photos):
        ph = photos[pid]
        if ph.get("base") not in bases(spec) or max(ph.get("width", 0), ph.get("height", 0)) < POOL_MIN_SIDE:
            continue
        if pid in spec.get("skipPhotos", []) or set(ph.get("flags") or []) & set(spec.get("skipFlags", [])) or era_skipped(ph, spec):
            continue
        kinds_here = {z.get("kind") for z in ph.get("zones", []) if not z.get("background")}
        av, seen_t = [], set()
        for a in spec["asks"]:
            if kinds_here & set(a.get("notZones", [])) or not (t := _targets(ph, a["accept"], min_rank)):
                continue
            if frozenset(t) in seen_t:
                continue    # тот же ответ, что у вопроса выше («стабилизатор» и «стабилизатор 5 → 3,3 В»): берём первый
            seen_t.add(frozenset(t))
            av.append((a, t))
        if len(av) >= spec.get("minAsks", 2):
            out[pid] = av
    return out


def order_steps(key: str, k: int, per_photo: list[list[tuple[dict, list[str]]]], n_steps: int) -> list[tuple[int, dict, list[str]]]:
    """Перемешать вопросы между фото: следующий шаг — другое фото и другой узел, чем предыдущий (если возможно);
    из подходящих — фото, где вопросов задано меньше всего (каждое фото серии получает вопрос, правка 30.12), затем
    где вопросов осталось больше (чтобы фото не кончались неравномерно)."""
    queues = []
    for i, av in enumerate(per_photo):
        q = sorted(av, key=lambda at: H(f"series-ask|{key}|{k}|{i}|{at[0]['id']}"))
        queues.append(q)
    out: list[tuple[int, dict, list[str]]] = []
    last_photo, last_ask = None, None
    used = [0] * len(queues)
    while len(out) < n_steps and any(queues):
        cands = []
        for i, q in enumerate(queues):
            if not q:
                continue
            j = next((n for n, (a, _) in enumerate(q) if a["id"] != last_ask), None)
            if j is None:
                continue
            bad = (i == last_photo)
            cands.append((bad, used[i], -len(q), H(f"series-pick|{key}|{k}|{len(out)}|{i}"), i, j))
        if not cands:
            break
        *_, i, j = min(cands)
        a, t = queues[i].pop(j)
        used[i] += 1
        out.append((i, a, t))
        last_photo, last_ask = i, a["id"]
    return out


def expand(key: str, spec: dict, photos: dict, errors: list) -> list[tuple[dict, dict]]:
    """series → [(экземпляр, ключ)]. Экземпляр: {"id", "photo" (первое), "photos": [...], "payload": {"photos", "steps"}}."""
    av = available(spec, photos)
    n = int(spec.get("photos", SERIES_PHOTOS))
    n_steps = int(spec.get("steps", SERIES_STEPS))
    count = int(spec.get("instances", SERIES_INSTANCES))
    pids = sorted(av)
    models = {model_key(p, photos[p]) for p in pids}
    if len(models) < n:
        errors.append(f"{key}: серия — нужно {n} фото разных плат базы {'/'.join(bases(spec))} с ≥ {spec.get('minAsks', 2)} "
                      f"вопросами, есть {len(pids)} фото, {len(models)} разных плат")
        return []
    out, seen_sets = [], set()
    for k in range(count * 4):
        if len(out) >= count:
            break
        chosen = pick_distinct(sorted(pids, key=lambda p: (H(f"series|{key}|{k}|{p}"), p)), photos, n)
        sig = frozenset(chosen)
        if sig in seen_sets:
            continue
        seen_sets.add(sig)
        steps = order_steps(key, k, [av[p] for p in chosen], n_steps)
        if len(steps) < min(n_steps, 2 * n) or len({i for i, _, _ in steps}) < n:
            continue
        pub_steps, ans_steps = [], []
        for i, a, t in steps:
            pub_steps.append({"photo": i, "title": a["title"]})
            zs = {z["id"]: z for z in photos[chosen[i]]["zones"]}
            errs = {}
            for kind, code in (a.get("errors") or {}).items():
                for zid, z in zs.items():
                    if z.get("kind") == kind and zid not in t:
                        errs[zid] = code
            st = {"targets": t}
            if errs:
                st["errors"] = errs
            if a.get("defaultError"):
                st["defaultError"] = a["defaultError"]
            ans_steps.append(st)
        iid = "s-" + "-".join(short(p) for p in chosen)[:60] + f"-{k}"
        inst = {"id": iid, "photo": chosen[0], "photos": chosen, "payload": {"photos": chosen, "steps": pub_steps}}
        ans = {"steps": ans_steps, "okText": spec.get("okText", "Верно. Все узлы найдены.")}
        if spec.get("defaultError"):
            ans["defaultError"] = spec["defaultError"]
        out.append((inst, ans))
    return out


def check_spec(key: str, spec, kinds: dict, errors: list) -> None:
    if not isinstance(spec, dict) or not isinstance(spec.get("asks"), list) or len(spec["asks"]) < 2:
        errors.append(f"{key}: series — объект с base и asks (≥ 2 формулировок)")
        return
    bs = bases(spec)
    for b in bs:
        if b not in kinds:
            errors.append(f"{key}: series — нет базы {b!r}")
            return
    known = {k for b in bs for k in kinds[b]["kinds"]}
    ids = set()
    for a in spec["asks"]:
        if not a.get("id") or not a.get("title") or not a.get("accept"):
            errors.append(f"{key}: series — у формулировки нужны id, title, accept")
            continue
        if a["id"] in ids:
            errors.append(f"{key}: series — повтор id {a['id']}")
        ids.add(a["id"])
        for k in list(a["accept"]) + list((a.get("errors") or {}).keys()) + list(a.get("notZones", [])):
            if k not in known:
                errors.append(f"{key}/{a['id']}: kind {k!r} нет в словаре баз {', '.join(bs)}")

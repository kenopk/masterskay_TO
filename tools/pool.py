"""Задания на общих базах фото: поле `pool` → экземпляры (content/SCHEMA.md §10–11).

Разворачивание детерминировано: для каждого фото базы, где есть нужные зоны со статусом ≥ minStatus,
× каждая формулировка (`asks`) → экземпляр + ключ ответа в «авторском» виде (как в *.answers.json:
понятные id, сборка потом перемешает варианты и заменит id на непрозрачные).
Ответы (зоны, верные варианты) возвращаются отдельно от публичной части экземпляра.
Только стандартная библиотека + проверка попадания server.checks.zone_at (та же, что у сервера).
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
from server.checks import zone_at  # noqa: E402

STATUS_RANK = {"draft": 0, "checked": 1, "verified": 2}
STATUSES = ("draft", "checked", "verified")
POOL_PHOTO_GOAL = 100      # заказчик: «база картинок из 100 минимум на каждое задание»
POOL_LIMIT = 300           # потолок экземпляров задания с pool (в варианты 1..100 всё равно попадает ≤ 100)
POOL_MIN_SIDE = 1000       # фото с длинной стороной меньше — в pool не идут (мелко для поиска деталей)
DEFAULT_TOL = 0.006
ENGINES = {"find", "input", "choice", "label"}
_PH = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def H(s: str) -> int:
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:4], "big")


def rank(status) -> int:
    return STATUS_RANK.get(status or "draft", 0)


def short(pid: str) -> str:
    return pid.split("-", 1)[1] if "-" in pid else pid


def fmt(template, ctx: dict, missing: list) -> str | None:
    if template is None:
        return None

    def rep(m):
        k = m.group(1)
        if k in ctx and ctx[k] is not None:
            return str(ctx[k])
        missing.append(k)
        return m.group(0)
    return _PH.sub(rep, template)


def asks_of(pool: dict) -> list[dict]:
    """pool с полем asks — список формулировок; без asks — сам pool одна формулировка (короткая форма)."""
    if "asks" in pool:
        return [{**{k: v for k, v in pool.items() if k not in ("asks", "limit")}, **a} for a in pool["asks"]]
    return [dict(pool, id=pool.get("id", "p"))]


# ---------- геометрия, как в генераторах МЕТОДИСТА (gen_ch1.py: focus, _hits_ok) ----------
def focus(zones: list[dict]) -> dict:
    """Зона поиска для 2-й ступени ТАКТ: не меньше ¼ кадра по площади, цели внутри."""
    pts = [p for z in zones for p in z["poly"]]
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
    w, h = min(max(x1 - x0 + 0.1, 0.5), 1.0), min(max(y1 - y0 + 0.1, 0.5), 1.0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    x = min(max(cx - w / 2, 0.0), 1.0 - w)
    y = min(max(cy - h / 2, 0.0), 1.0 - h)
    return {"x": round(x, 3), "y": round(y, 3), "w": round(w, 3), "h": round(h, 3)}


def hits_ok(ph: dict, targets: list[str], mode: str) -> list[str] | None:
    """Центр (среднее вершин) цели должен попадать в неё же (zone_at с prefer=targets).
    single: хотя бы одна цель годится — она первой; all: все цели. None — экземпляр не годится."""
    zs = ph["zones"]
    poly = {z["id"]: z["poly"] for z in zs if z.get("poly")}
    good = []
    for t in targets:
        p = poly.get(t)
        if not p:
            continue
        x, y = sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p)
        if zone_at(x, y, zs, ph["width"], ph["height"], DEFAULT_TOL, targets) == t:
            good.append(t)
    if mode == "all":
        return list(targets) if len(good) == len(targets) else None
    if not good:
        return None
    return good[:1] + [t for t in targets if t != good[0]]


def pick(rng_key: str, texts: list[str], k: int, must: str) -> list[str]:
    """Детерминированно: must + (k-1) других без повторов (как pick в gen_ch1.py)."""
    r = random.Random(rng_key)
    rest = [p for p in texts if p != must]
    r.shuffle(rest)
    return [must] + rest[: k - 1]


# ---------- отбор фото ----------
def era_skipped(ph: dict, spec: dict) -> bool:
    """skipEra: фото с attrs.era из списка не берём (устаревшие «retro» — IDE, CD, AGP — вне Лабы 1, правка 29.12).
    Раунд B 30.12: types / skipTypes — фильтр по attrs.type (кристаллы: cpu → работа 1.1, остальные → 1.2)."""
    attrs = ph.get("attrs") or {}
    era = attrs.get("era")
    if era and era in (spec.get("skipEra") or []):
        return True
    t = attrs.get("type")
    if spec.get("types") is not None and t not in spec["types"]:
        return True
    return bool(t) and t in (spec.get("skipTypes") or [])


def type_skipped(ph: dict, spec: dict) -> bool:
    """Только фильтр по attrs.type (types / skipTypes) — для ручных экземпляров задания с pool (раунд B)."""
    t = (ph.get("attrs") or {}).get("type")
    if spec.get("types") is not None and t not in spec["types"]:
        return True
    return bool(t) and t in (spec.get("skipTypes") or [])


def match(ask: dict, pid: str, ph: dict, min_rank: int):
    """→ (целевые зоны, зоны по kind) или None, если фото не подходит под формулировку."""
    if ph.get("base") != ask.get("base") or max(ph.get("width", 0), ph.get("height", 0)) < POOL_MIN_SIDE:
        return None
    if ask.get("photos") and pid not in ask["photos"]:
        return None
    if pid in ask.get("skipPhotos", []) or set(ph.get("flags") or []) & set(ask.get("skipFlags", [])) or era_skipped(ph, ask):
        return None
    zones = [z for z in ph.get("zones", []) if not z.get("background") and z.get("poly")]
    by = defaultdict(list)
    for z in zones:
        by[z.get("kind")].append(z)
    if ask.get("engine") == "choice":
        min_rank = 0          # выбор ответа по фото: зону не кликают, статус разметки не важен
    ok = lambda z: rank(z.get("status")) >= min_rank  # noqa: E731
    need, anyof = ask.get("needZones", []), ask.get("anyOf", [])
    for k in need:
        if not any(ok(z) for z in by.get(k, [])):
            return None
    present = [k for k in anyof if any(ok(z) for z in by.get(k, []))]
    if anyof and not present:
        return None
    if any(by.get(k) for k in ask.get("notZones", [])):
        return None
    attr = ask.get("attr")
    if attr and (ph.get("attrs") or {}).get(attr) not in (ask.get("table") or {}):
        return None
    if ask.get("whatis"):
        min_rank = rank(ask.get("minStatus", "checked"))   # «что это»: подсвеченная зона должна быть проверенной
        tz = [z for z in zones if z.get("kind") in (ask.get("labels") or {}) and rank(z.get("status")) >= min_rank]
        return (tz, by) if tz else None
    # цели — все зоны нужных kind, включая черновые: если хоть одна черновая, фото не берём
    # (студент мог бы честно попасть в неуверенную зону — правило МЕТОДИСТА из gen_ch1.py)
    tkinds = set(ask.get("targets") or (need + [k for k in anyof if by.get(k)]))
    tz = [z for z in zones if z.get("kind") in tkinds]
    if tkinds and (not tz or not all(ok(z) for z in tz)):
        return None
    for k in ask.get("strict", []):
        if not all(ok(z) for z in by.get(k, [])):
            return None
    n = len(tz)
    if n < ask.get("minCount", 1 if tkinds else 0) or ("maxCount" in ask and n > ask["maxCount"]):
        return None
    return tz, by


def _ctx(pid, ph, ask, tz):
    attrs = ph.get("attrs") or {}
    c = {"subject": ph.get("subject") or ph.get("caption"), "photo": pid, "count": len(tz),
         "name": tz[0].get("name") if tz else None, **attrs}
    for var, table in (ask.get("vars") or {}).items():
        key = attrs.get(ask.get("attr")) if ask.get("attr") else None
        c[var] = table.get(key) if isinstance(table, dict) else table
    return c


def expand_ask(task_key: str, ask: dict, pid: str, ph: dict, min_rank: int, errors: list):
    """Одна формулировка × одно фото → [(экземпляр, ключ ответа)] (0, 1 или несколько — у label)."""
    m = match(ask, pid, ph, min_rank)
    if m is None:
        return []
    tz, by = m
    engine = ask["engine"]
    miss: list = []
    ctx = _ctx(pid, ph, ask, tz)
    iid = fmt(ask.get("idFormat", "{short}-{id}"), {"short": short(pid), "id": ask["id"], "photo": pid}, miss)
    out = []
    if engine == "find":
        mode = ask.get("mode", "single")
        targets = hits_ok(ph, [z["id"] for z in tz], mode)
        if targets is None:
            return []
        errs = {"background": "E-FIND-MISS"} if any(z.get("background") for z in ph["zones"]) else {}
        for kind, code in (ask.get("errors") or {}).items():
            for z in by.get(kind, []):
                if z["id"] not in targets:
                    errs[z["id"]] = code
        if ask.get("errorsOther"):
            for z in ph["zones"]:
                if not z.get("background") and z["id"] not in targets and z["id"] not in errs:
                    errs[z["id"]] = ask["errorsOther"]
        inst = {"id": iid, "photo": pid, "title": fmt(ask["title"], ctx, miss), "payload": {"mode": mode}}
        ans = {"targets": targets, "focus": focus([z for z in tz if z["id"] in targets]), "errors": errs}
        out.append((inst, ans))
    elif engine == "input":
        inst = {"id": iid, "photo": pid, "title": fmt(ask["title"], ctx, miss), "payload": {"kind": "number", "unit": None}}
        ans = {"number": {"value": len(tz), "tol": 0}}
        out.append((inst, ans))
    elif engine == "choice" and ask.get("whatis"):
        # «что это»: подсвечен один узел, выбрать его название из k вариантов (лишние — названия других узлов словаря)
        labels = ask["labels"]
        r = random.Random(f"whatis|{task_key}|{pid}|{ask['id']}")
        cands, kinds_used = [], set()
        for z in sorted(tz, key=lambda z: H(f"whatis|{task_key}|{pid}|{z['id']}")):
            if z["kind"] in kinds_used or hits_ok(ph, [z["id"]], "single") is None:
                continue
            kinds_used.add(z["kind"])
            cands.append(z)
        for z in cands[: ask.get("perPhoto", 3)]:
            right = labels[z["kind"]]
            pool_texts = sorted(set(labels.values()) - {right})
            r.shuffle(pool_texts)
            texts = [right] + pool_texts[: ask.get("k", 4) - 1]
            opts = [{"id": f"o{n + 1}", "text": t} for n, t in enumerate(texts)]
            inst = {"id": f"{iid}-{z['id']}", "photo": pid, "title": fmt(ask["title"], ctx, miss),
                    "payload": {"multiple": False, "options": opts, "highlight": z["poly"]}}
            out.append((inst, {"correct": ["o1"], "zoneKind": z["kind"]}))
    elif engine == "choice":
        val = (ph.get("attrs") or {}).get(ask["attr"])
        right = ask["table"][val]
        ctx["right"] = right
        title = fmt(ask["title"], ctx, miss)
        wrong = ask.get("wrong") or sorted(set(ask["table"].values()))
        texts = pick(f"{iid}|{title}", [right] + [w for w in wrong if w != right], ask.get("k", 4), right)
        opts = [{"id": f"o{n + 1}", "text": t} for n, t in enumerate(texts)]
        ids = {o["text"]: o["id"] for o in opts}
        errs = {}
        ebt = ask.get("errorsByText") or {}
        for t, oid in ids.items():
            if t == right:
                continue
            code = ebt.get(t, ask.get("wrongError"))
            for rule in ask.get("errorsIf") or []:   # {"when": {attr: value}, "text": "Ultra", "code": "E-…"}
                if all(str((ph.get("attrs") or {}).get(a)) == str(v) for a, v in rule["when"].items()) and rule["text"] in t:
                    code = rule["code"]
            if code:
                errs[oid] = code
        inst = {"id": iid, "photo": pid, "title": title, "payload": {"multiple": False, "options": opts}}
        ans = {"correct": [ids[right]]}
        if errs:
            ans["errors"] = errs
        out.append((inst, ans))
    elif engine == "label":
        labels = ask["labels"]                     # kind → [id подписи, текст]
        ignore = set(ask.get("ignore", []))
        allz = [z for z in ph["zones"] if not z.get("background")]
        if any(z.get("kind") not in labels and z.get("kind") not in ignore for z in allz):
            return []                              # «разметь весь кристалл»: каждая зона должна иметь подпись
        lz = [z for z in allz if z.get("kind") in labels]
        if not lz or not all(rank(z.get("status")) >= min_rank and z.get("poly") for z in lz):
            return []
        right, seen_ids = [], set()
        for z in lz:
            lid, text = labels[z["kind"]]
            if lid not in seen_ids:
                seen_ids.add(lid)
                right.append({"id": lid, "text": text})
        extra = [e for e in ask.get("extra", []) if e[0] not in seen_ids]
        r = random.Random(f"label|{pid}")
        combos, seen = [], set()
        per = ask.get("perPhoto", 16)
        while len(combos) < per and len(extra) >= 3:
            k = r.choice([3, 4]) if len(extra) >= 4 else 3
            c = tuple(sorted(r.sample(range(len(extra)), k)))
            if c not in seen:
                seen.add(c)
                combos.append(c)
            if len(seen) >= _ncomb(len(extra)):
                break
        for n, c in enumerate(combos):
            ex = [extra[i] for i in c]
            inst = {"id": f"{iid}-{n + 1}", "photo": pid,
                    "payload": {"zones": [z["id"] for z in lz],
                                "labels": right + [{"id": e[0], "text": e[1]} for e in ex],
                                **({"pins": True} if ask.get("pins") else {})}}
            ans = {"accept": {z["id"]: [labels[z["kind"]][0]] for z in lz}}
            errs = {e[0]: e[2] for e in ex if len(e) > 2 and e[2]}
            if errs:
                ans["errors"] = errs
            out.append((inst, ans))
    for inst, ans in out:
        if ask.get("sub"):
            inst["sub"] = fmt(ask["sub"], ctx, miss)
        if ask.get("defaultError"):
            ans["defaultError"] = ask["defaultError"]
        ans["okText"] = fmt(ask.get("okText", "Верно."), ctx, miss)
    if miss:
        errors.append(f"{task_key}/{ask['id']} на {pid}: неизвестные подстановки {sorted(set(miss))}")
    return out


def _ncomb(n: int) -> int:
    from math import comb
    return comb(n, 3) + (comb(n, 4) if n >= 4 else 0)


def check_pool(task_key: str, pool, engine: str, kinds: dict, errors: list) -> None:
    """Проверка описания pool (ошибки дописываются в errors)."""
    if not isinstance(pool, dict):
        errors.append(f"{task_key}: pool должен быть объектом")
        return
    if pool.get("minStatus", "checked") not in STATUS_RANK:
        errors.append(f"{task_key}: minStatus = draft | checked | verified")
    ids = Counter()
    for a in asks_of(pool):
        ids[a.get("id")] += 1
        b = a.get("base")
        if b not in kinds:
            errors.append(f"{task_key}/{a.get('id')}: нет базы {b!r} (mb, socket, io, die, mcu, stand)")
            continue
        eng = a.get("engine", engine)
        if eng not in ENGINES or eng != engine:
            errors.append(f"{task_key}/{a.get('id')}: движок {eng} не подходит для pool задания {engine}")
        if eng in ("find", "input", "choice") and not a.get("title"):
            errors.append(f"{task_key}/{a.get('id')}: нет title")
        if eng in ("find", "input") and not (a.get("needZones") or a.get("anyOf") or a.get("targets")):
            errors.append(f"{task_key}/{a.get('id')}: нужны needZones или anyOf")
        if eng == "choice" and a.get("whatis") and not a.get("labels"):
            errors.append(f"{task_key}/{a.get('id')}: «что это» — labels (kind → название)")
        if eng == "choice" and a.get("compare") and not a.get("needZones"):
            errors.append(f"{task_key}/{a.get('id')}: «сравни» — needZones (что есть только на одном фото)")
        if eng == "choice" and not a.get("whatis") and not a.get("compare") and not (a.get("attr") and a.get("table")):
            errors.append(f"{task_key}/{a.get('id')}: choice в pool — attr + table")
        if eng == "label" and not a.get("labels"):
            errors.append(f"{task_key}/{a.get('id')}: label в pool — labels")
        used = list(a.get("needZones", [])) + list(a.get("anyOf", [])) + list(a.get("targets") or []) + \
            list(a.get("notZones", [])) + list(a.get("strict", [])) + list((a.get("errors") or {}).keys()) + \
            list((a.get("labels") or {}).keys()) + list(a.get("ignore", [])) + list(a.get("bNeed", []))
        for k in used:
            if k not in kinds[b]["kinds"]:
                errors.append(f"{task_key}/{a.get('id')}: kind {k!r} нет в словаре базы {b} (content/media/zone-kinds.json)")
    for i, n in ids.items():
        if n > 1:
            errors.append(f"{task_key}: повтор id формулировки {i}")


def expand(task_key: str, task: dict, photos: dict, errors: list):
    """Весь pool задания → [(экземпляр, ответ)] в порядке: формулировка × фото (фото по id)."""
    pool = task["pool"]
    min_rank = rank(pool.get("minStatus", "checked"))
    out, seen_ids = [], set()
    for ask in asks_of(pool):
        ask = {"engine": task["engine"], **ask}
        if ask.get("compare"):
            for inst, ans in expand_compare(task_key, ask, photos, min_rank, errors):
                inst["_ask"] = ask["id"]
                seen_ids.add(inst["id"])
                out.append((inst, ans))
            continue
        for pid in sorted(photos):
            for inst, ans in expand_ask(task_key, ask, pid, photos[pid], min_rank, errors):
                base_id, n = inst["id"], 2
                while inst["id"] in seen_ids:
                    inst["id"] = f"{base_id}~{n}"
                    n += 1
                seen_ids.add(inst["id"])
                inst["_ask"] = ask["id"]
                out.append((inst, ans))
    return out


COMPARE_MIN_ZONES = 8     # «на каком фото НЕТ узла» честно только для хорошо размеченного фото


def expand_compare(task_key: str, ask: dict, photos: dict, min_rank: int, errors: list):
    """«Сравни две платы»: на фото A есть узел needZones, на фото B (та же база, размечено полностью) его нет.
    Вопрос — «на каком фото …?», ответ — тык по фото. Пары детерминированы, A не повторяется."""
    out = []
    a_ok, b_ok = [], []
    for pid in sorted(photos):
        ph = photos[pid]
        if ph.get("base") != ask.get("base") or max(ph.get("width", 0), ph.get("height", 0)) < POOL_MIN_SIDE:
            continue
        if pid in ask.get("skipPhotos", []) or set(ph.get("flags") or []) & set(ask.get("skipFlags", [])) or era_skipped(ph, ask):
            continue
        zs = [z for z in ph.get("zones", []) if not z.get("background")]
        kinds = {z.get("kind") for z in zs}
        has = all(any(z.get("kind") == k and rank(z.get("status")) >= min_rank for z in zs) for k in ask["needZones"])
        if has:
            a_ok.append(pid)
        elif not kinds & set(ask["needZones"]) and len(zs) >= COMPARE_MIN_ZONES and \
                ph.get("zonesStatus") in ("checked", "verified") and not kinds & set(ask.get("notZones", [])) and \
                all(any(z.get("kind") == k and rank(z.get("status")) >= min_rank for z in zs) for k in ask.get("bNeed", [])):
            # bNeed: на фото Б должно быть видно то, что стоит «вместо» узла (кулер вместо водоблока СЖО,
            # пустой слот PCIe x16 вместо видеокарты) — тогда «узла нет» однозначно, а не «не разметили»
            b_ok.append(pid)
    if not a_ok or not b_ok:
        return out
    for n, pa in enumerate(a_ok[: ask.get("limit", 100)]):
        pb = min(b_ok, key=lambda p: (H(f"cmp|{task_key}|{ask['id']}|{pa}|{p}"), p))
        first_a = H(f"cmp-order|{task_key}|{pa}|{pb}") % 2 == 0
        pair = [pa, pb] if first_a else [pb, pa]
        miss: list = []
        ctx = _ctx(pa, photos[pa], ask, [])
        inst = {"id": f"{short(pa)}-{short(pb)}-{ask['id']}", "photo": pair[0], "photos": pair,
                "title": fmt(ask["title"], ctx, miss),
                "payload": {"multiple": False, "photos": pair,
                            "options": [{"id": "pa", "text": "Фото А"}, {"id": "pb", "text": "Фото Б"}]}}
        ans = {"correct": ["pa" if first_a else "pb"], "okText": fmt(ask.get("okText", "Верно."), ctx, miss)}
        if ask.get("wrongError"):
            ans["errors"] = {("pb" if first_a else "pa"): ask["wrongError"]}
        if ask.get("sub"):
            inst["sub"] = fmt(ask["sub"], ctx, miss)
        if miss:
            errors.append(f"{task_key}/{ask['id']}: неизвестные подстановки {sorted(set(miss))}")
        out.append((inst, ans))
    return out


def photo_status(task: dict, photos: dict) -> dict[str, str]:
    """фото → лучший статус, при котором фото попадает в pool задания (для отчёта о покрытии)."""
    res = {}
    if task["engine"] == "choice":   # выбор по атрибуту фото: зону не кликают, статус разметки не важен → считаем checked
        return {i["photo"]: "checked" for i, _ in expand("?", task, photos, [])}
    for st in ("draft", "checked", "verified"):
        pool = {**task["pool"], "minStatus": st}
        for inst, _ in expand("?", {**task, "pool": pool}, photos, []):
            res[inst["photo"]] = st
    return res


# ---------- сравнение экземпляров ----------
def signature(engine: str, inst: dict, ans: dict):
    """Что делает экземпляр «тем же самым» (для отсева повторов: ручной экземпляр важнее сгенерированного)."""
    ph, p = inst.get("photo"), inst.get("payload") or {}
    if engine == "find":
        return ("find", ph, p.get("mode"), frozenset(ans.get("targets", [])))
    if engine == "input":
        return ("input", ph, inst.get("title"), json.dumps(ans.get("number") or ans.get("text") or ans.get("hex"), sort_keys=True))
    if engine == "choice":
        right = frozenset(o["text"] for o in p.get("options", []) if o["id"] in ans.get("correct", []))
        extra = (tuple(p["photos"]),) if p.get("photos") else (json.dumps(p["highlight"]),) if p.get("highlight") else ()
        return ("choice", ph, inst.get("title"), right) + extra
    if engine == "label":
        return ("label", ph, frozenset(p.get("zones", [])))
    return (engine, ph, inst.get("id"))


def equivalent(engine: str, old: tuple, new: tuple) -> bool:
    """Сгенерированный экземпляр не хуже ручного: тот же смысл и ответ, те же тексты, ошибки ⊇ ручных."""
    (oi, oa), (ni, na) = old, new
    if signature(engine, oi, oa) != signature(engine, ni, na):
        return False
    if (oi.get("title"), oi.get("sub")) != (ni.get("title"), ni.get("sub")):
        return False
    if oa.get("okText") != na.get("okText") or oa.get("defaultError") != na.get("defaultError"):
        return False
    if engine == "choice":
        ot = {o["id"]: o["text"] for o in oi["payload"]["options"]}
        nt = {o["id"]: o["text"] for o in ni["payload"]["options"]}
        if set(ot.values()) != set(nt.values()):
            return False
        oe = {ot[k]: v for k, v in (oa.get("errors") or {}).items()}
        ne = {nt[k]: v for k, v in (na.get("errors") or {}).items()}
    elif engine == "label":
        if oi["payload"] != ni["payload"] or oa.get("accept") != na.get("accept"):
            return False
        oe, ne = oa.get("errors") or {}, na.get("errors") or {}
    else:
        oe, ne = oa.get("errors") or {}, na.get("errors") or {}
    return all(ne.get(k) == v for k, v in oe.items())


# ---------- отбор и раскладка ----------
def select(task_key: str, explicit: list, generated: list, limit: int) -> list:
    """Ручные — все; сгенерированные — по кругу по фото (порядок фото по хэшу), пока не limit."""
    if len(explicit) + len(generated) <= limit:
        return explicit + generated
    by_photo = defaultdict(list)
    for g in generated:
        by_photo[g[0].get("photo")].append(g)
    order = sorted(by_photo, key=lambda p: H(f"photo|{task_key}|{p}"))
    out, room = [], max(0, limit - len(explicit))
    while room > 0 and any(by_photo.values()):
        for p in order:
            if by_photo[p] and room > 0:
                out.append(by_photo[p].pop(0))
                room -= 1
    return explicit + out


def arrange(key: str, items: list, variants: int = 100) -> tuple[list, str]:
    """Порядок экземпляров так, чтобы соседние варианты (v, v±1, v±2 …) получили разные фото,
    фото поровну по вариантам. Вариант → экземпляр = H("instance|ключ|v") mod n (CONTRACT §6).
    Перенос arrange() из генератора МЕТОДИСТА (gen_ch1.py), детерминированно."""
    n = len(items)
    photos = {i[0].get("photo") for i in items}
    if n < 2 or len(photos) < 2:
        return items, f"{n} экз., фото {len(photos)}: раскладка не нужна"
    vm = {v: H(f"instance|{key}|{v}") % n for v in range(1, variants + 1)}
    slot_vars = defaultdict(list)
    for v, s in vm.items():
        slot_vars[s].append(v)
    used = sorted(slot_vars)
    by_photo = defaultdict(list)
    for i in items:
        by_photo[i[0].get("photo")].append(i)
    for d in (3, 2, 1):
        for attempt in range(60 if d > 1 else 600):
            rng = random.Random(f"{key}|{d}|{attempt}")
            pools = {p: rng.sample(v, len(v)) for p, v in sorted(by_photo.items(), key=lambda kv: str(kv[0]))}
            order = sorted(used, key=lambda s: (-len(slot_vars[s]), rng.random()))
            assign, slot_inst, load = {}, {}, Counter()
            ok = True
            for s in order:
                banned = set()
                for v in slot_vars[s]:
                    for w in range(v - d, v + d + 1):
                        if 1 <= w <= variants and w != v and vm[w] != s and vm[w] in assign:
                            banned.add(assign[vm[w]])
                cands = [p for p in pools if pools[p] and p not in banned]
                if not cands:
                    ok = False
                    break
                p = min(cands, key=lambda p: (load[p], -len(pools[p]), rng.random()))
                load[p] += len(slot_vars[s])
                assign[s] = p
                slot_inst[s] = pools[p].pop()
            if not ok:
                continue
            rest = [i for p in pools for i in pools[p]]
            out, k = [], 0
            for s in range(n):
                if s in slot_inst:
                    out.append(slot_inst[s])
                else:
                    out.append(rest[k])
                    k += 1
            return out, (f"{n} экз., фото {len(photos)}: соседние варианты (±{d}) на разных фото; "
                         f"на фото от {min(load.values())} до {max(load.values())} вариантов")
    return items, f"{n} экз., фото {len(photos)}: раскладка без ограничения соседей"

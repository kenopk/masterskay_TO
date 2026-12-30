"""Распиновки разъёмов (content/pinouts.json, МЕТОДИСТ) → экземпляры движка pinout (CONTRACT.md §16, SCHEMA.md §13).

Режимы экземпляра:
  assign — «Расставь контакты»: студент ставит подписи сигналов на контакты (`ask` — какие; остальные показаны подписанными);
  short  — «Проверка БП скрепкой»: студент выбирает два контакта для замыкания; результат по правилам `short` разъёма.
В payload (браузер) — только вид разъёма: сетка, номера, форма, ключ, по желанию цвета проводов и источник.
Сигналы контактов в режиме short и верные подписи в режиме assign — только в ключе (bank.answers.json).
"""
from __future__ import annotations

import hashlib

SHAPES = {"square", "rounded", "round"}
SIDES = {"top", "bottom", "left", "right"}
CORNERS = {"tl", "tr", "bl", "br"}
RESULTS = {"start", "nothing", "short"}
KINDS = {"power", "ground", "pson", "standby", "signal", "nc", "data", "sense"}

# Правила «скрепки» по умолчанию (если у разъёма нет своих `short`). Первое совпадение; иначе «ничего не произошло».
DEFAULT_SHORT = [
    {"a": "pson", "b": "ground", "result": "start",
     "text": "Вентилятор блока питания закрутился — БП запустился: PS_ON# замкнут на землю (COM). Так проверяют блок без материнской платы."},
    {"a": "standby", "b": "ground", "result": "short",
     "text": "Короткое замыкание дежурного питания +5VSB на землю! Оно есть всегда, пока БП в розетке. Так делать нельзя — сгорит БП или скрепка."},
    {"a": "power", "b": "ground", "result": "short",
     "text": "Короткое замыкание линии питания на землю! Как только блок запустится, сработает защита или сгорит провод. Так делать нельзя."},
    {"a": "power", "b": "power", "result": "short",
     "text": "Короткое замыкание двух разных линий питания! Так делать нельзя."},
    {"a": "standby", "b": "power", "result": "short",
     "text": "Короткое замыкание дежурного питания на линию питания! Так делать нельзя."},
    {"a": "pson", "b": "standby", "result": "nothing",
     "text": "Ничего не произошло: PS_ON# и так подтянут к +5VSB внутри блока. Чтобы включить БП, PS_ON# замыкают на землю."},
]
NOTHING_TEXT = "Ничего не произошло: блок питания не запустился. Подумай, какой сигнал включает БП и с чем его замкнуть."
SAME_TEXT = "Ничего не произошло: оба контакта — одна и та же цепь."


def opaque(prefix: str, *parts: str) -> str:
    return prefix + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:6]


def H(s: str) -> int:
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:4], "big")


def check_file(data: dict, errors: list) -> dict:
    """Проверка content/pinouts.json → {id разъёма: описание}. Ошибки дописываются в errors."""
    cons = data.get("connectors") if isinstance(data, dict) else None
    if not isinstance(cons, dict):
        errors.append("pinouts.json: нужен объект connectors {id: разъём}")
        return {}
    for cid, c in cons.items():
        w = f"pinouts.json#{cid}"
        if not isinstance(c, dict):
            errors.append(f"{w}: разъём — объект")
            continue
        if not c.get("name"):
            errors.append(f"{w}: нет name")
        src = c.get("source")
        if not isinstance(src, dict) or not src.get("title"):
            errors.append(f"{w}: нет source.title (распиновка только из спецификации/даташита с источником)")
        g = c.get("grid") or {}
        rows, cols = g.get("rows"), g.get("cols")
        if not (isinstance(rows, int) and isinstance(cols, int) and 1 <= rows <= 8 and 1 <= cols <= 40):
            errors.append(f"{w}: grid {{rows 1..8, cols 1..40}}")
            continue
        if c.get("latch") is not None and c["latch"] not in SIDES:
            errors.append(f"{w}: latch = top | bottom | left | right")
        if not set(c.get("chamfer") or []) <= CORNERS:
            errors.append(f"{w}: chamfer — из tl tr bl br")
        sigs = c.get("signals") or {}
        if not isinstance(sigs, dict) or not sigs:
            errors.append(f"{w}: нет signals {{сигнал: {{text, kind}}}}")
            sigs = {}
        for sname, sd in sigs.items():
            if not isinstance(sd, dict) or not sd.get("text"):
                errors.append(f"{w}: у сигнала {sname} нет text")
            elif sd.get("kind") is not None and sd["kind"] not in KINDS:
                errors.append(f"{w}: сигнал {sname}: kind из {', '.join(sorted(KINDS))}")
        cells, nos = set(), set()
        pins = c.get("pins") or []
        if not isinstance(pins, list) or not pins:
            errors.append(f"{w}: нет pins")
            continue
        for p in pins:
            r, col = p.get("row"), p.get("col")
            if not (isinstance(r, int) and isinstance(col, int) and 0 <= r < rows and 0 <= col < cols):
                errors.append(f"{w}: контакт {p.get('no')}: row/col вне сетки")
                continue
            if (r, col) in cells:
                errors.append(f"{w}: два контакта в клетке {r},{col}")
            cells.add((r, col))
            if p.get("blocked"):
                continue
            no = p.get("no")
            if not isinstance(no, int) or no < 1:
                errors.append(f"{w}: у контакта в клетке {r},{col} нет номера no")
                continue
            if no in nos:
                errors.append(f"{w}: повтор номера контакта {no}")
            nos.add(no)
            if p.get("signal") not in sigs:
                errors.append(f"{w}: контакт {no}: сигнала {p.get('signal')!r} нет в signals")
            for a in p.get("accept") or []:
                if a not in sigs:
                    errors.append(f"{w}: контакт {no}: accept {a!r} нет в signals")
            if p.get("shape") is not None and p["shape"] not in SHAPES:
                errors.append(f"{w}: контакт {no}: shape = square | rounded | round")
        for x in c.get("extra") or []:
            if x not in sigs:
                errors.append(f"{w}: extra {x!r} нет в signals")
        for rule in c.get("short") or []:
            if rule.get("result") not in RESULTS or not rule.get("a") or not rule.get("b"):
                errors.append(f"{w}: правило short — {{a, b, result: start|nothing|short, text}}")
    return cons


def _view(c: dict, show_colors: bool) -> dict:
    g = c["grid"]
    return {"name": c["name"], "view": c.get("view") or "Вид со стороны контактов",
            "rows": g["rows"], "cols": g["cols"], "latch": c.get("latch"), "chamfer": list(c.get("chamfer") or []),
            "pins": [], "blocked": [[p["row"], p["col"]] for p in c["pins"] if p.get("blocked")],
            **({"note": c["note"]} if c.get("note") else {})}


def _pin_pub(p: dict, show_colors: bool) -> dict:
    out = {"no": p["no"], "row": p["row"], "col": p["col"], "shape": p.get("shape") or "square"}
    if p.get("label"):        # подпись контакта вместо номера (S1–S4 у 12V-2x6, P1–P15 у SATA)
        out["label"] = str(p["label"])
    if show_colors and p.get("color"):
        out["color"] = p["color"]
    return out


def compile_instance(key: str, iid: str, inst: dict, ans: dict, cons: dict, where: str, errors: list) -> tuple[dict, dict]:
    """Экземпляр задания pinout → (payload, ключ). ans — ключ автора ({okText, errors, defaultError}) или {}."""
    cid = inst.get("pinout")
    c = cons.get(cid)
    if not c:
        errors.append(f"{where}: нет разъёма {cid!r} в content/pinouts.json")
        return {}, ans
    mode = inst.get("mode")
    if mode not in ("assign", "short"):
        errors.append(f"{where}: mode = assign | short")
        return {}, ans
    sigs = c.get("signals") or {}
    pins = [p for p in c["pins"] if not p.get("blocked") and isinstance(p.get("no"), int)]
    nos = [p["no"] for p in pins]
    show = bool(inst.get("showColors", mode == "short"))
    view = _view(c, show)
    src = c.get("source") or {}
    payload = {"mode": mode, "connector": view,
               "source": {k: src[k] for k in ("title", "url", "note") if src.get(k)}}
    if mode == "short":
        view["pins"] = [_pin_pub(p, show) for p in pins]
        rules = c.get("short") or DEFAULT_SHORT
        if not any(r.get("result") == "start" for r in rules):
            errors.append(f"{where}: у разъёма {cid} нет правила short с result start — нечего найти")
        ans = {**ans, "mode": "short", "signals": {str(p["no"]): p["signal"] for p in pins},
               "kinds": {s: (sd or {}).get("kind") or "signal" for s, sd in sigs.items()},
               "names": {s: (sd or {}).get("text") or s for s, sd in sigs.items()},
               "rules": [{"a": r["a"], "b": r["b"], "result": r["result"], "text": r.get("text") or ""} for r in rules]}
        return payload, ans
    ask = inst.get("ask") or nos
    bad = [a for a in ask if a not in nos]
    if bad:
        errors.append(f"{where}: ask — нет контактов {bad}")
    ask = [a for a in ask if a in nos]
    if not ask:
        errors.append(f"{where}: ask пуст")
    asked = [p for p in pins if p["no"] in ask]
    label_sigs: list[str] = []
    for p in asked:
        if p["signal"] not in label_sigs:
            label_sigs.append(p["signal"])
    for x in inst.get("extra", c.get("extra") or []):
        if x in sigs and x not in label_sigs:
            label_sigs.append(x)
    lm = {s: opaque("o", key, iid, "pinlabel", s) for s in label_sigs}
    labels = [{"id": lm[s], "text": sigs[s]["text"]} for s in label_sigs]
    labels.sort(key=lambda o: H(f"shuffle|{key}|{iid}|pinlabels|{o['id']}"))
    for p in pins:
        pub = _pin_pub(p, show)
        if p["no"] not in ask:
            pub["given"] = sigs[p["signal"]]["text"]
        view["pins"].append(pub)
    payload["labels"] = labels
    accept = {}
    for p in asked:
        ok = [lm[s] for s in [p["signal"], *(p.get("accept") or [])] if s in lm]
        accept[str(p["no"])] = list(dict.fromkeys(ok))
    errs = ans.get("errors") or {}
    ans = {**ans, "mode": "assign", "accept": accept,
           "pinNames": {str(p["no"]): sigs[p["signal"]]["text"] for p in asked},
           "pinRows": {str(p["no"]): p["row"] for p in asked},
           "pinCols": {str(p["no"]): p["col"] for p in asked}, "connRows": c["grid"]["rows"], "connCols": c["grid"]["cols"],
           "labelNames": {lm[s]: sigs[s]["text"] for s in label_sigs}}
    if errs:  # ключ автора: {сигнал: код} → {непрозрачный id подписи: код}
        ans["errors"] = {lm.get(k, k): v for k, v in errs.items()}
    return payload, ans

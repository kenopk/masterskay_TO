"""Проверка ответов — истина для режима колледжа (CONTRACT.md §7).

Зеркало: web/src/core/check.ts (демо). Обе реализации обязаны проходить
tests/fixtures/check-cases.json. Функции чистые: без БД, без времени.

check(engine, payload, answer, response, ctx) -> dict:
  result: "correct" | "wrong" | "partial", score: 1 | 0.5 | 0, errorCode: str | None,
  marks: [{index, zoneId}]   (только find: куда попала каждая отметка; "background" — мимо всех зон)
ctx: {"zones": [...], "width": int, "height": int, "inspected": [pointId | "@зона неисправности", ...],
      "photos": {photoId: {"zones", "width", "height"}}  (series — несколько фото)}
"""
from __future__ import annotations

import math
import re

DEFAULT_TOL = 0.006


def _err(answer: dict, engine: str, key: str | None = None) -> str:
    errs = answer.get("errors") or {}
    if key is not None and key in errs:
        return errs[key]
    return answer.get("defaultError") or f"E-{engine.upper()}-WRONG"


def _res(result: str, code: str | None, **extra) -> dict:
    score = {"correct": 1, "partial": 0.5, "wrong": 0}[result]
    return {"result": result, "score": score, "errorCode": None if result == "correct" else code, **extra}


# ---------- геометрия (доли 0..1, расстояния — в пикселях исходного снимка) ----------
def point_in_poly(x: float, y: float, poly: list) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def dist_to_poly_px(x, y, poly, w, h) -> float:
    px, py = x * w, y * h
    best = math.inf
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i][0] * w, poly[i][1] * h
        bx, by = poly[(i + 1) % n][0] * w, poly[(i + 1) % n][1] * h
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
        best = min(best, math.hypot(px - (ax + t * dx), py - (ay + t * dy)))
    return best


def zone_at(x, y, zones, w, h, tol, prefer=()) -> str:
    """id зоны под точкой (с допуском у границы); при перекрытии — зона из prefer; иначе 'background'."""
    tol_px = tol * max(w, h)
    hits = [z["id"] for z in zones if z.get("poly") and (
        point_in_poly(x, y, z["poly"]) or dist_to_poly_px(x, y, z["poly"], w, h) <= tol_px)]
    for zid in hits:
        if zid in prefer:
            return zid
    return hits[0] if hits else "background"


# ---------- движки ----------
def check_find(payload, answer, response, ctx):
    marks = response.get("marks") or []
    targets = answer["targets"]
    tol = answer.get("tol", DEFAULT_TOL)
    hit = [zone_at(m["x"], m["y"], ctx["zones"], ctx["width"], ctx["height"], tol, targets) for m in marks]
    out = [{"index": i + 1, "zoneId": z} for i, z in enumerate(hit)]
    if not marks:
        return _res("wrong", _err(answer, "find"), marks=out)
    if payload["mode"] == "single":
        z = hit[-1]
        return _res("correct" if z in targets else "wrong", _err(answer, "find", z), marks=out)
    found = {z for z in hit if z in targets}
    extra = [z for z in hit if z not in targets]
    if found == set(targets) and not extra:
        return _res("correct", None, marks=out)
    code = _err(answer, "find", extra[0] if extra else None)
    return _res("partial" if found else "wrong", code, marks=out)


def check_label(payload, answer, response, ctx):
    assign = response.get("assign") or {}
    ok = 0
    first_bad = None
    for z in payload["zones"]:
        lab = assign.get(z["id"])
        if lab is not None and lab in answer["accept"].get(z["id"], []):
            ok += 1
        elif first_bad is None and lab is not None:
            first_bad = lab
    if ok == len(payload["zones"]):
        return _res("correct", None)
    return _res("partial" if ok else "wrong", _err(answer, "label", first_bad))


def check_choice(payload, answer, response, ctx):
    sel = list(dict.fromkeys(response.get("selected") or []))
    correct = set(answer["correct"])
    if set(sel) == correct:
        return _res("correct", None)
    bad = [s for s in sel if s not in correct]
    good = [s for s in sel if s in correct]
    return _res("partial" if good and payload.get("multiple") else "wrong",
                _err(answer, "choice", bad[0] if bad else None))


def check_match(payload, answer, response, ctx):
    pairs = response.get("pairs") or {}
    want = answer["pairs"]
    ok = sum(1 for k, v in want.items() if pairs.get(k) == v)
    if ok == len(want) and len(pairs) == len(want):
        return _res("correct", None)
    return _res("partial" if ok else "wrong", _err(answer, "match"))


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).casefold()


def parse_number(s: str, unit: str | None):
    t = (s or "").strip().replace("\u00a0", " ")
    if unit and t.casefold().endswith(unit.casefold()):
        t = t[: -len(unit)]
    t = t.replace(" ", "").replace(",", ".")
    if not re.fullmatch(r"[+-]?[0-9]+(\.[0-9]+)?", t):
        return None
    return float(t)


def parse_hex(s: str):
    t = (s or "").strip().lower().replace(" ", "")
    if t.startswith("0x"):
        t = t[2:]
    elif t.endswith("h"):
        t = t[:-1]
    if not t or not re.fullmatch(r"[0-9a-f]+", t):
        return None
    return int(t, 16)


def check_input(payload, answer, response, ctx):
    raw = response.get("value", "")
    kind = payload["kind"]
    if kind == "number":
        v = parse_number(raw, payload.get("unit"))
        n = answer["number"]
        if v is not None and abs(v - n["value"]) <= n["tol"]:
            return _res("correct", None)
        return _res("wrong", _err(answer, "input", norm_text(raw)))
    if kind == "hex":
        v = parse_hex(raw)
        if v == answer["hex"]:
            return _res("correct", None)
        if binary_instead_of_hex(raw, answer["hex"]) and norm_text(raw) not in (answer.get("errors") or {}):
            return _res("wrong", "E-HEX-BIN")
        return _res("wrong", _err(answer, "input", norm_text(raw)))
    ok = norm_text(raw) in {norm_text(t) for t in answer["text"]}
    return _res("correct" if ok else "wrong", _err(answer, "input", norm_text(raw)))


def bit_reverse8(b: int) -> int:
    return int(f"{b:08b}"[::-1], 2)


def parse_bin(s: str):
    """Двоичная запись: 8 цифр 0/1 (пробелы, 0b, суффикс b допускаются) → целое; иначе None."""
    t = (s or "").strip().lower().replace(" ", "").replace("_", "")
    if t.startswith("0b"):
        t = t[2:]
    elif t.endswith("b") and len(t) == 9:
        t = t[:-1]
    if not re.fullmatch(r"[01]{8}", t):
        return None
    return int(t, 2)


def binary_instead_of_hex(raw: str, want: int) -> bool:
    """Студент ввёл верную ДВОИЧНУЮ запись там, где нужен HEX (8 цифр 0/1, без 0x)."""
    t = (raw or "").strip().lower()
    return not t.startswith("0x") and parse_bin(raw) == want


def check_uart(payload, answer, response, ctx):
    raw = response.get("value", "")
    b = answer["byte"]
    if payload.get("ask") == "bin":
        v = parse_bin(raw)
        if v == b:
            return _res("correct", None)
        if v is not None and v == bit_reverse8(b):
            return _res("wrong", "E-UART-LINE")       # записал биты в порядке линии (младший слева)
        if parse_hex(raw) == b and not re.fullmatch(r"\s*[01]{8}\s*", raw or ""):
            return _res("wrong", "E-UART-NEEDBIN")    # ответил в HEX, а просили двоичный
        return _res("wrong", _err(answer, "uart"))
    v = parse_hex(raw)
    if v == b:
        return _res("correct", None)
    if binary_instead_of_hex(raw, b):
        return _res("wrong", "E-HEX-BIN")
    if v is not None and v == bit_reverse8(b):
        return _res("wrong", "E-UART-MSB")
    if parse_bin(raw) is not None and parse_bin(raw) == bit_reverse8(b):
        return _res("wrong", "E-UART-LINE")
    return _res("wrong", _err(answer, "uart"))


def check_dataline(payload, answer, response):
    """Раунд B «линия данных» / SPI (режим uartbuild): bits — 8·n бит по времени. Верно — все; байты наоборот —
    E-LINE-ORDER; всё инвертировано — E-LINE-INV; больше половины на месте — partial E-LINE-BITS. Позиции ошибок не раскрываются."""
    want = list(answer.get("bits") or [])
    bits = response.get("bits") or []
    if len(bits) != len(want) or not want:
        return _res("wrong", answer.get("defaultError") or "E-LINE-BITS")
    if bits == want:
        return _res("correct", None)
    rev = [x for k in range(0, len(want), 8) for x in want[k:k + 8][::-1]]
    if bits == rev:
        return _res("wrong", "E-LINE-ORDER")
    if bits == [1 - x for x in want]:
        return _res("wrong", "E-LINE-INV")
    ok = sum(1 for a, b in zip(bits, want) if a == b)
    return _res("partial" if 2 * ok > len(want) else "wrong", "E-LINE-BITS")


def check_uartbuild(payload, answer, response, ctx):
    """Построй кадр 8N1: bits = [старт, d0..d7 (как на линии, младший первым), стоп]."""
    if (payload or {}).get("mode") in ("line", "spi"):
        return check_dataline(payload, answer, response)
    bits = response.get("bits") or []
    if len(bits) != 10:
        return _res("wrong", _err(answer, "uartbuild"))
    b = answer["byte"]
    data = bits[1:9]
    want = [(b >> i) & 1 for i in range(8)]
    frame_ok = bits[0] == 0 and bits[9] == 1
    if frame_ok and data == want:
        return _res("correct", None)
    if data == want:
        return _res("partial", "E-UART-START" if bits[0] != 0 else "E-UART-STOP")
    if data == want[::-1]:
        return _res("wrong", "E-UART-MSB")
    if not frame_ok:
        return _res("wrong", "E-UART-START" if bits[0] != 0 else "E-UART-STOP")
    return _res("wrong", _err(answer, "uartbuild"))


def check_series(payload, answer, response, ctx):
    """Серия «найди узел»: по одной отметке на вопрос; вопрос засчитан, если отметка в любой зоне из targets шага."""
    marks = response.get("marks") or []
    steps = answer["steps"]
    photos = payload.get("photos") or []
    out, ok, first_bad = [], 0, None
    for i, st in enumerate(steps):
        m = marks[i] if i < len(marks) else None
        pid = photos[payload["steps"][i]["photo"]]
        pc = (ctx.get("photos") or {}).get(pid) or {"zones": [], "width": 1, "height": 1}
        if not isinstance(m, dict):
            out.append({"index": i + 1, "zoneId": None})
            if first_bad is None:
                first_bad = (st, None)
            continue
        z = zone_at(m["x"], m["y"], pc["zones"], pc["width"], pc["height"], answer.get("tol", DEFAULT_TOL), st["targets"])
        out.append({"index": i + 1, "zoneId": z})
        if z in st["targets"]:
            ok += 1
        elif first_bad is None:
            first_bad = (st, z)
    if ok == len(steps):
        return _res("correct", None, marks=out)
    code = answer.get("defaultError") or "E-SERIES-MISS"
    if first_bad:
        st, z = first_bad
        code = (st.get("errors") or {}).get(z or "", st.get("defaultError") or code)
    return _res("partial" if ok else "wrong", code, marks=out)


def check_order(payload, answer, response, ctx):
    got = list(response.get("order") or [])
    want = answer["order"]
    if got == want:
        return _res("correct", None)
    same = sum(1 for a, b in zip(got, want) if a == b)
    return _res("partial" if same * 2 >= len(want) and len(got) == len(want) else "wrong", _err(answer, "order"))


def check_diag(payload, answer, response, ctx):
    inspected = set(ctx.get("inspected") or [])
    cause_ok = response.get("cause") == answer["cause"]
    action_ok = response.get("action") == answer["action"]
    if not set(answer["mustInspect"]) <= inspected:
        return _res("wrong", "E-DIAG-NOINSPECT")
    faults = [f"@{z['id']}" for z in answer.get("faultZones") or []]
    if faults and not inspected.intersection(faults):
        return _res("wrong", "E-DIAG-NOLOCATE")      # место неисправности на фото не найдено
    if cause_ok and action_ok:
        return _res("correct", None)
    key = response.get("action") if not action_ok else response.get("cause")
    return _res("partial" if (cause_ok or action_ok) else "wrong", _err(answer, "diag", key))


def _rule_hit(side: str, sig: str, kind: str) -> bool:
    return side == sig or side == kind


def short_result(answer: dict, a: int, b: int) -> dict:
    """«Скрепка»: что будет, если замкнуть контакты a и b (правила разъёма, первое совпадение)."""
    sigs = answer.get("signals") or {}
    sa, sb = sigs.get(str(a)), sigs.get(str(b))
    kinds = answer.get("kinds") or {}
    ka, kb = kinds.get(sa, "signal"), kinds.get(sb, "signal")
    if sa is not None and sa == sb:
        return {"result": "nothing", "text": SAME_TEXT, "pins": [a, b]}
    for r in answer.get("rules") or []:
        if (_rule_hit(r["a"], sa, ka) and _rule_hit(r["b"], sb, kb)) or (_rule_hit(r["a"], sb, kb) and _rule_hit(r["b"], sa, ka)):
            return {"result": r["result"], "text": r.get("text") or "", "pins": [a, b]}
    return {"result": "nothing", "text": NOTHING_TEXT, "pins": [a, b]}


SAME_TEXT = "Ничего не произошло: оба контакта — одна и та же цепь."
NOTHING_TEXT = "Ничего не произошло: блок питания не запустился. Подумай, какой сигнал включает БП и с чем его замкнуть."


def check_pinout(payload, answer, response, ctx):
    """Распиновка. short: два контакта → результат по правилам (засчитано, если БП запустился).
    assign: подпись на каждом спрошенном контакте ∈ accept[контакт] (одинаковые сигналы — одна подпись к любому)."""
    if answer.get("mode") == "short":
        pins = response.get("pins") or []
        if len(pins) != 2 or pins[0] == pins[1]:
            return _res("wrong", "E-PINOUT-PICK2", pinout={"result": "nothing", "text": "Выбери два разных контакта.", "pins": list(pins)})
        out = short_result(answer, int(pins[0]), int(pins[1]))
        if out["result"] == "start":
            return _res("correct", None, pinout=out)
        code = "E-PINOUT-SHORT" if out["result"] == "short" else "E-PINOUT-NOTHING"
        return _res("wrong", (answer.get("errors") or {}).get(out["result"]) or code, pinout=out)
    acc = answer.get("accept") or {}
    got = response.get("assign") or {}
    wrong, first_bad = [], None
    for no, ok in acc.items():
        v = got.get(no)
        if v not in ok:
            wrong.append(int(no))
            if first_bad is None and v is not None:
                first_bad = v
    right = len(acc) - len(wrong)
    detail = {"right": right, "total": len(acc), "wrong": sorted(wrong)}
    if not wrong:
        return _res("correct", None, pinout=detail)
    return _res("partial" if right else "wrong", _err(answer, "pinout", first_bad), pinout=detail)


def locate(answer: dict, x: float, y: float, w: int, h: int) -> dict | None:
    """Стенд: зона неисправности под кликом (ключ faultZones) или None — «Здесь ошибки нет»."""
    zones = [z for z in answer.get("faultZones") or [] if z.get("poly")]
    zid = zone_at(x, y, zones, w, h, answer.get("tol", DEFAULT_TOL))
    return next((z for z in zones if z["id"] == zid), None)


ENGINES = {"find": check_find, "label": check_label, "choice": check_choice, "match": check_match,
           "input": check_input, "uart": check_uart, "diag": check_diag, "uartbuild": check_uartbuild,
           "series": check_series, "order": check_order, "pinout": check_pinout}
# раунд B 30.12 (ПРОГРАММИСТ-2): движки работы 1.2 — wire, slider, logic, scope, place, pinpick (server/checks12.py)
from server.checks12 import ENGINES as _ENGINES12  # noqa: E402
ENGINES.update(_ENGINES12)


def check(engine: str, payload: dict, answer: dict, response: dict, ctx: dict | None = None) -> dict:
    fn = ENGINES.get(engine)
    if fn is None:
        raise ValueError(f"неизвестный движок {engine}")
    return fn(payload, answer, response or {}, ctx or {})

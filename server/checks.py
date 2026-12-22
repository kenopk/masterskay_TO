"""Проверка ответов — истина для режима колледжа (CONTRACT.md §7).

Зеркало: web/src/core/check.ts (демо). Обе реализации обязаны проходить
tests/fixtures/check-cases.json. Функции чистые: без БД, без времени.

check(engine, payload, answer, response, ctx) -> dict:
  result: "correct" | "wrong" | "partial", score: 1 | 0.5 | 0, errorCode: str | None,
  marks: [{index, zoneId}]   (только find: куда попала каждая отметка; "background" — мимо всех зон)
ctx: {"zones": [...], "width": int, "height": int, "inspected": [pointId, ...]}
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
        return _res("correct" if v == answer["hex"] else "wrong", _err(answer, "input", norm_text(raw)))
    ok = norm_text(raw) in {norm_text(t) for t in answer["text"]}
    return _res("correct" if ok else "wrong", _err(answer, "input", norm_text(raw)))


def bit_reverse8(b: int) -> int:
    return int(f"{b:08b}"[::-1], 2)


def check_uart(payload, answer, response, ctx):
    v = parse_hex(response.get("value", ""))
    b = answer["byte"]
    if v == b:
        return _res("correct", None)
    if v is not None and v == bit_reverse8(b):
        return _res("wrong", "E-UART-MSB")
    return _res("wrong", _err(answer, "uart"))


def check_diag(payload, answer, response, ctx):
    inspected = set(ctx.get("inspected") or [])
    cause_ok = response.get("cause") == answer["cause"]
    action_ok = response.get("action") == answer["action"]
    if not set(answer["mustInspect"]) <= inspected:
        return _res("wrong", "E-DIAG-NOINSPECT")
    if cause_ok and action_ok:
        return _res("correct", None)
    key = response.get("action") if not action_ok else response.get("cause")
    return _res("partial" if (cause_ok or action_ok) else "wrong", _err(answer, "diag", key))


ENGINES = {"find": check_find, "label": check_label, "choice": check_choice, "match": check_match,
           "input": check_input, "uart": check_uart, "diag": check_diag}


def check(engine: str, payload: dict, answer: dict, response: dict, ctx: dict | None = None) -> dict:
    fn = ENGINES.get(engine)
    if fn is None:
        raise ValueError(f"неизвестный движок {engine}")
    return fn(payload, answer, response or {}, ctx or {})

"""Проверка движков работы 1.2 (CONTRACT.md §20): wire, slider, logic, scope, place, pinpick.

Зеркало: web/src/core/check12.ts (демо). Обе реализации проходят общие случаи tests/fixtures/check-cases.json.
Модуль самостоятельный (без импорта server.checks — его подключает checks.py: ENGINES.update(checks12.ENGINES)).
Функции чистые: без БД и времени. Кроме проверки здесь:
  validate(engine, payload, resp)  — нормализованный ответ студента или ValueError (сервер: 400 bad_request);
  feedback(engine, r, level, takt1, answer, payload) — текст ступени ТАКТ и что показать студенту (верный ответ не раскрывается);
  ok_info(engine, r) — что показать на верный ответ; answer_text — ответ словами для кабинета; solve — верный ответ (тесты);
  SHUFFLE — какие списки payload перемешиваются у каждого студента (§17).
"""
from __future__ import annotations

import math
import re

MAX_WIRES = 80


def _res(result: str, code: str | None, **extra) -> dict:
    score = {"correct": 1, "partial": 0.5, "wrong": 0}[result]
    return {"result": result, "score": score, "errorCode": None if result == "correct" else code, **extra}


def _err(answer: dict, engine: str, key=None) -> str:
    errs = answer.get("errors") or {}
    if key is not None and key in errs:
        return errs[key]
    return answer.get("defaultError") or f"E-{engine.upper()}-WRONG"


def parse_hex(s) -> int | None:
    t = str(s if s is not None else "").strip().lower().replace(" ", "")
    if t.startswith("0x"):
        t = t[2:]
    elif t.endswith("h"):
        t = t[:-1]
    if not t or not re.fullmatch(r"[0-9a-f]+", t) or len(t) > 8:
        return None
    return int(t, 16)


# ======================= wire: «Проведи провода» =======================
def _pin_set(payload: dict) -> tuple[set, set, dict]:
    pins, res_pins, res = {}, set(), {}   # pins — упорядоченный (dict), чтобы обход групп был детерминирован
    for d in payload.get("devices") or []:
        ids = [f"{d['id']}.{p['id']}" for p in d.get("pins") or []]
        pins.update(dict.fromkeys(ids))
        if d.get("kind") == "res":
            res_pins.update(ids)
            res[d["id"]] = {"pins": ids, "value": d.get("value")}
    return pins, res_pins, res


def wire_groups(payload: dict, wires: list) -> tuple[dict, dict]:
    """Связные группы выводов по проводам: (корень вывода, {корень: множество выводов})."""
    pins, _, _ = _pin_set(payload)
    parent = {p: p for p in pins}

    def find(p):
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p
    for w in wires or []:
        if not isinstance(w, (list, tuple)) or len(w) != 2:
            continue
        a, b = w
        if a in parent and b in parent and a != b:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
    root = {p: find(p) for p in pins}
    groups: dict = {}
    for p, r in root.items():
        groups.setdefault(r, set()).add(p)
    return root, groups


def _net_kind(n: dict) -> str | None:
    if n.get("kind") in ("power", "ground"):
        return n["kind"]
    name = str(n.get("name", "")).upper()
    if name in ("GND", "ЗЕМЛЯ"):
        return "ground"
    if name in ("VCC", "3V3", "+3V3", "5V", "+5V", "VBUS", "VDD"):
        return "power"
    return None


def check_wire(payload, answer, response, ctx):
    wires = response.get("wires") or []
    pins, res_pins, res = _pin_set(payload)
    root, groups = wire_groups(payload, wires)
    nets = answer.get("nets") or []
    bridges = answer.get("bridges") or []
    owner = {}                                   # обязательный вывод → имя цепи
    for n in nets:
        for p in n["pins"]:
            owner[p] = n["name"]
    pool_pins = {p for n in nets for p in n.get("oneOf") or []}
    codes: list[tuple[int, str]] = []            # (приоритет, код) — берётся самый важный
    bad: list[str] = []                          # имена цепей / подтяжек с ошибкой (по порядку ключа)
    kinds = {n["name"]: _net_kind(n) for n in nets}
    # КЗ питания: в одной группе обязательные выводы питания и земли
    for g in groups.values():
        ks = {kinds.get(owner[p]) for p in g if p in owner}
        if "power" in ks and "ground" in ks:
            codes.append((0, "E-WIRE-SHORT-POWER"))
            break
    for m in answer.get("mistakes") or []:       # типовые ошибки ключа: два вывода в одной группе
        a, b = m["pins"]
        if a in root and b in root and root[a] == root[b]:
            codes.append((1, m["code"]))
    net_group = {}                               # имя цепи → корень её группы (если цепь собрана в одну группу)
    for n in nets:
        req = n["pins"]
        rs = {root[p] for p in req if p in root}
        if len(rs) != 1:
            codes.append((4, "E-WIRE-OPEN"))
            bad.append(n["name"])
            continue
        r = next(iter(rs))
        g = groups[r] - res_pins
        extra = g - set(req)
        pool = set(n.get("oneOf") or [])
        picked = extra & pool
        extra -= pool
        if pool and not picked:
            codes.append((4, "E-WIRE-OPEN"))
            bad.append(n["name"])
            continue
        if len(picked) > 1:
            extra |= picked
        if extra:
            short = [p for p in extra if p in owner and owner[p] != n["name"]]
            codes.append((3, "E-WIRE-SHORT") if short else (5, "E-WIRE-EXTRA"))
            bad.append(n["name"])
            continue
        net_group[r] = n["name"]
    # лишние соединения вне цепей ключа (провод между свободными выводами)
    for r, g in groups.items():
        real = g - res_pins
        if len(g) > 1 and not any(p in owner for p in g) and len(real) > 1:
            codes.append((5, "E-WIRE-EXTRA"))
            bad.append("лишний провод")
    # резисторы — «мосты» между цепями (подтяжки, Rd на CC)
    count = [0] * len(bridges)
    for rid, rv in res.items():
        ends = rv["pins"]
        if len(ends) != 2:
            continue
        g1, g2 = groups[root[ends[0]]], groups[root[ends[1]]]
        if len(g1) == 1 and len(g2) == 1:
            continue                              # не используется
        n1 = next((owner[p] for p in sorted(g1) if p in owner), None)   # sorted — одинаково с check12.ts
        n2 = next((owner[p] for p in sorted(g2) if p in owner), None)
        if n1 is None or n2 is None or n1 == n2:
            codes.append((6, "E-WIRE-RES-BAD"))
            bad.append(f"резистор {rid.upper()}")
            continue
        hit = None
        for i, br in enumerate(bridges):
            if {br["a"], br["b"]} == {n1, n2}:
                hit = i
                break
        if hit is None:
            codes.append((6, "E-WIRE-RES-BAD"))
            bad.append(f"резистор {rid.upper()}")
        elif bridges[hit].get("value") and rv.get("value") != bridges[hit]["value"]:
            codes.append((6, bridges[hit].get("valueCode") or "E-WIRE-RES-VALUE"))
            bad.append(bridge_label(bridges[hit]))
        else:
            count[hit] += 1
    ok_bridges = 0
    for i, br in enumerate(bridges):
        need = int(br.get("count", 1))
        if count[i] == need:
            ok_bridges += 1
        else:
            codes.append((7, (br.get("missCode") or "E-WIRE-PULL-NONE") if count[i] < need
                          else (br.get("manyCode") or "E-WIRE-PULL-MANY")))
            if bridge_label(br) not in bad:
                bad.append(bridge_label(br))
    total = len(nets) + len(bridges)
    right = len(net_group) + ok_bridges
    order = [n["name"] for n in nets] + [bridge_label(b) for b in bridges]
    bad_sorted = sorted(dict.fromkeys(bad), key=lambda x: order.index(x) if x in order else len(order))
    info = {"right": right, "total": total, "bad": bad_sorted}
    if not codes:
        return _res("correct", None, info=info)
    code = sorted(codes, key=lambda c: c[0])[0][1]
    return _res("partial" if right else "wrong", code, info=info)


def bridge_label(br: dict) -> str:
    return br.get("label") or f"резистор {br['a']}–{br['b']}"


# ======================= slider: «Подбери номинал» =======================
def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def check_slider(payload, answer, response, ctx):
    v = response.get("value")
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        return _res("wrong", _err(answer, "slider"), info={})
    acc = answer.get("accept") or []
    if any(_close(v, a) for a in acc):
        return _res("correct", None, info={})
    if acc and v < min(acc):
        return _res("wrong", answer.get("lowCode") or _err(answer, "slider"), info={})
    if acc and v > max(acc):
        return _res("wrong", answer.get("highCode") or _err(answer, "slider"), info={})
    return _res("wrong", _err(answer, "slider"), info={})


# ======================= logic: «Логический анализатор I²C» =======================
def check_logic(payload, answer, response, ctx):
    ask = payload.get("ask") or ["addr", "rw", "acks"]
    fields = {}
    code = None
    for f in ask:
        if f == "addr":
            v = parse_hex(response.get("addr"))
            ok = v == answer["addr"]
            if not ok and code is None:
                eight = {(answer["addr"] << 1) | (1 if answer["rw"] == "R" else 0), answer["addr"] << 1}
                code = "E-I2C-ADDR-8BIT" if v in eight else "E-I2C-ADDR"
        elif f == "rw":
            ok = response.get("rw") == answer["rw"]
            if not ok and code is None:
                code = "E-I2C-RW"
        elif f == "acks":
            got = response.get("acks") or []
            ok = list(got) == list(answer["acks"])
            if not ok and code is None:
                code = "E-I2C-ACK"
        elif f == "data":
            got = response.get("data") or []
            ok = len(got) == len(answer["data"]) and all(parse_hex(g) == w for g, w in zip(got, answer["data"]))
            if not ok and code is None:
                code = "E-I2C-DATA"
        else:
            continue
        fields[f] = ok
    right = sum(1 for x in fields.values() if x)
    info = {"right": right, "total": len(fields), "first": next((f for f in ask if fields.get(f) is False), None)}
    if right == len(fields):
        return _res("correct", None, info=info)
    return _res("partial" if right else "wrong", (answer.get("errors") or {}).get(code, code), info=info)


# ======================= scope: «Неисправность по осциллограмме» =======================
def check_scope(payload, answer, response, ctx):
    cause_ok = response.get("cause") == answer["cause"]
    need_tool = bool(payload.get("tools"))
    tool_ok = (response.get("tool") == answer.get("tool")) if need_tool else True
    right = int(cause_ok) + (int(tool_ok) if need_tool else 0)
    info = {"right": right, "total": 2 if need_tool else 1}
    if cause_ok and tool_ok:
        return _res("correct", None, info=info)
    key = response.get("cause") if not cause_ok else response.get("tool")
    return _res("partial" if right else "wrong", _err(answer, "scope", key), info=info)


# ======================= place: «Собери согласование» =======================
def check_place(payload, answer, response, ctx):
    got = response.get("place") or {}
    acc = answer.get("accept") or {}
    right, first_bad, first_slot = 0, None, None
    for sl in payload.get("slots") or []:
        v = got.get(sl["id"])
        if v is not None and v in acc.get(sl["id"], []):
            right += 1
        elif first_slot is None:
            first_slot = sl["id"]
            first_bad = v
    total = len(payload.get("slots") or [])
    info = {"right": right, "total": total, "slot": first_slot}
    if right == total:
        return _res("correct", None, info=info)
    return _res("partial" if right else "wrong", _err(answer, "place", first_bad), info=info)


# ======================= pinpick: «Выводы на схеме модуля» =======================
def check_pinpick(payload, answer, response, ctx):
    sel = list(dict.fromkeys(response.get("pins") or []))
    want = set(answer["correct"])
    good = [p for p in sel if p in want]
    extra = [p for p in sel if p not in want]
    info = {"found": len(good), "total": len(want), "extra": len(extra)}
    if not extra and len(good) == len(want):
        return _res("correct", None, info=info)
    key = extra[0] if extra else None
    return _res("partial" if good else "wrong", _err(answer, "pinpick", key), info=info)


ENGINES = {"wire": check_wire, "slider": check_slider, "logic": check_logic, "scope": check_scope,
           "place": check_place, "pinpick": check_pinpick}
SHUFFLE = {"scope": ["causes", "tools"], "place": ["items"]}


# ======================= ответ студента (сервер) =======================
def _str(v, n=40) -> bool:
    return isinstance(v, str) and 0 < len(v) <= n


def validate(engine: str, payload: dict, resp: dict) -> dict:
    """Нормализованный ответ (черновик тоже: поля могут отсутствовать) или ValueError с текстом для человека."""
    if engine == "wire":
        pins, _, _ = _pin_set(payload)
        w = resp.get("wires", [])
        if not isinstance(w, list) or len(w) > MAX_WIRES:
            raise ValueError(f"wires — список до {MAX_WIRES} проводов")
        out = set()
        for x in w:
            if not isinstance(x, list) or len(x) != 2 or not all(isinstance(p, str) and p in pins for p in x) or x[0] == x[1]:
                raise ValueError("провод — два разных вывода схемы [\"устройство.вывод\", …]")
            out.add(tuple(sorted(x)))
        return {"wires": [list(t) for t in sorted(out)]}
    if engine == "slider":
        v = resp.get("value")
        vals = payload.get("values") or []
        if v is None:
            return {}
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not any(_close(v, x) for x in vals):
            raise ValueError("value — одно из значений ползунка")
        return {"value": float(v)}
    if engine == "logic":
        out: dict = {}
        if "addr" in resp:
            if not isinstance(resp["addr"], str) or len(resp["addr"]) > 12:
                raise ValueError("addr — строка HEX")
            out["addr"] = resp["addr"]
        if "rw" in resp:
            if resp["rw"] not in ("R", "W"):
                raise ValueError("rw — R или W")
            out["rw"] = resp["rw"]
        n = int(payload.get("nbytes", 0)) + 1
        if "acks" in resp:
            a = resp["acks"]
            if not isinstance(a, list) or len(a) != n or not all(x in ("A", "N") for x in a):
                raise ValueError(f"acks — список из {n} значений A/N")
            out["acks"] = a
        if "data" in resp:
            d = resp["data"]
            if not isinstance(d, list) or len(d) != n - 1 or not all(isinstance(x, str) and len(x) <= 12 for x in d):
                raise ValueError("data — байты HEX строками")
            out["data"] = d
        return out
    if engine == "scope":
        out = {}
        for k, lst in (("cause", "causes"), ("tool", "tools")):
            v = resp.get(k)
            if v is None or v == "":
                continue
            if not isinstance(v, str) or v not in {o["id"] for o in payload.get(lst) or []}:
                raise ValueError(f"{k} — id варианта")
            out[k] = v
        return out
    if engine == "place":
        p = resp.get("place", {})
        slots = {s["id"] for s in payload.get("slots") or []}
        items = {i["id"] for i in payload.get("items") or []}
        if not isinstance(p, dict) or not all(k in slots and v in items for k, v in p.items()):
            raise ValueError("place — {место: блок}")
        return {"place": dict(p)}
    if engine == "pinpick":
        p = resp.get("pins", [])
        ids = {x["id"] for side in (payload.get("chip") or {}).get("sides", {}).values() for x in side}
        if not isinstance(p, list) or len(p) > 80 or not all(isinstance(x, str) and x in ids for x in p):
            raise ValueError("pins — список выводов")
        return {"pins": list(dict.fromkeys(p))}
    raise ValueError("неизвестный движок")


# ======================= отклик ТАКТ =======================
CODE_TEXT = {
    "E-WIRE-SHORT-POWER": "Короткое замыкание: питание соединено с землёй. Так плата сгорит — найди провод между VCC и GND.",
    "E-WIRE-SHORT": "Две разные цепи соединены между собой. У каждого сигнала — своя линия.",
    "E-WIRE-OPEN": "Не все выводы подключены: где-то не хватает провода (питание, земля или линия данных).",
    "E-WIRE-EXTRA": "Есть лишнее соединение: провод идёт к выводу, который в этой схеме не нужен.",
    "E-WIRE-5V": "Датчик на 3,3 В подключён к 5 В. Питание датчиков — от вывода 3V3.",
    "E-WIRE-UART-SAME": "UART соединяется крест-накрест: TX одного устройства → RX другого. TX с TX не соединяют.",
    "E-WIRE-I2C-SWAP": "Линии I²C перепутаны: SDA соединяется с SDA, SCL — с SCL.",
    "E-WIRE-SPI-SWAP": "Линии данных SPI перепутаны: MOSI мастера идёт на MOSI (SDI) ведомого, MISO — на MISO (SDO).",
    "E-WIRE-SPI-CS": "У каждого ведомого SPI свой вывод CS. Общий CS включит все устройства сразу.",
    "E-WIRE-PULL-NONE": "Не хватает подтягивающего резистора: линия с открытым стоком без подтяжки к питанию не поднимется в 1.",
    "E-WIRE-PULL-MANY": "Подтяжек слишком много: на шину ставят одну пару резисторов на всю шину, а не на каждый датчик.",
    "E-WIRE-RES-BAD": "Резистор подключён не туда: подтяжка ставится между линией и питанием.",
    "E-WIRE-RES-VALUE": "Номинал резистора не тот. Посмотри, какой номинал нужен по документу.",
    "E-I2C-RP-LOW": "Сопротивление слишком маленькое: ток через открытый транзистор велик, уровень «0» (VOL) поднимается выше 0,4 В.",
    "E-I2C-RP-HIGH": "Сопротивление слишком большое: фронт нарастания tr = 0,8473·Rp·Cb длиннее допустимого для этого режима.",
    "E-XTAL-LOW": "Ёмкость нагрузки получилась меньше, чем требует кварц: CL = C/2 + Cs. Частота уйдёт вверх.",
    "E-XTAL-HIGH": "Ёмкость нагрузки получилась больше, чем требует кварц: CL = C/2 + Cs. Частота уйдёт вниз.",
    "E-ADC-LOW": "Напряжение маловато: код АЦП ещё не тот. N = floor(Uвх / Vref · 2^n).",
    "E-ADC-HIGH": "Напряжение великовато. Помни: выше Vref код не растёт — АЦП в насыщении.",
    "E-I2C-ADDR-8BIT": "Ты записал 8-битный байт вместе с битом R/W. Адрес I²C — первые 7 бит после START.",
    "E-I2C-ADDR": "Адрес прочитан неверно. Это первые 7 бит после START, старший бит первым.",
    "E-I2C-RW": "Проверь бит R/W — восьмой бит после START: 0 — запись, 1 — чтение.",
    "E-I2C-ACK": "Проверь ACK/NACK: в девятом такте ACK — приёмник прижимает SDA к 0, NACK — линия остаётся в 1.",
    "E-I2C-DATA": "Байт данных прочитан неверно: 8 бит старшим вперёд, бит читается, пока SCL = 1.",
}
ENGINE_TEXT = {
    "wire": "Схема собрана неверно.",
    "slider": "Значение не подходит. Посмотри на график.",
    "logic": "Кадр прочитан неверно.",
    "scope": "Неверно. Сверь картинку на экране прибора с признаками неисправности.",
    "place": "Не все блоки на своих местах.",
    "pinpick": "Не все выводы отмечены верно.",
}
LOGIC_FIELDS = {"addr": "адрес", "rw": "бит R/W", "acks": "ACK/NACK", "data": "байты данных"}


def feedback(engine: str, r: dict, level: int, takt1: str | None, answer: dict, payload: dict) -> tuple[str, dict]:
    """Текст 1-й ступени (+ уточнение 2-й) и что показать. Текст МЕТОДИСТА (takt1 из errors.json) главнее моего."""
    info = dict(r.get("info") or {})
    code = r.get("errorCode") or ""
    say = takt1 or CODE_TEXT.get(code) or ENGINE_TEXT.get(engine, "Неверно.")
    view: dict = {}
    if engine == "wire":
        text = f"Верно {info.get('right', 0)} из {info.get('total', 0)} цепей. {say}"
        view = {"right": info.get("right", 0), "total": info.get("total", 0)}
        if level >= 2 and info.get("bad"):
            view["net"] = info["bad"][0]
            text += f" Первая ошибка — в цепи «{info['bad'][0]}»."
    elif engine == "logic":
        bad = info.get("total", 0) - info.get("right", 0)
        text = f"Неверно {bad} из {info.get('total', 0)}. " + (say if level >= 2 else "Сверь каждое поле с диаграммой.")
        view = {"right": info.get("right", 0), "total": info.get("total", 0)}
        if level >= 2 and info.get("first"):
            view["field"] = info["first"]
    elif engine == "place":
        text = f"На месте {info.get('right', 0)} из {info.get('total', 0)} блоков. {say}"
        view = {"right": info.get("right", 0), "total": info.get("total", 0)}
        if level >= 2 and info.get("slot"):
            view["slot"] = info["slot"]
            line = next((s.get("line") for s in payload.get("slots") or [] if s["id"] == info["slot"]), None)
            if line:
                text += f" Первая ошибка — на линии «{line}»."
    elif engine == "pinpick":
        text = f"Найдено {info.get('found', 0)} из {info.get('total', 0)}" + (f", лишних {info['extra']}" if info.get("extra") else "") + f". {say}"
        view = {k: info.get(k, 0) for k in ("found", "total", "extra")}
    elif engine == "scope":
        text = say
        view = {"right": info.get("right", 0), "total": info.get("total", 0)}
    else:
        text = say
    return text.strip(), view


def ok_info(engine: str, r: dict) -> dict:
    info = r.get("info") or {}
    if engine in ("wire", "logic", "place", "scope"):
        return {"right": info.get("right", 0), "total": info.get("total", 0)}
    if engine == "pinpick":
        return {k: info.get(k, 0) for k in ("found", "total", "extra")}
    return {}


def _opt(lst, i) -> str:
    return next((o["text"] for o in lst or [] if o["id"] == i), str(i))


def answer_text(engine: str, payload: dict, response: dict) -> str:
    """Ответ студента словами для кабинета преподавателя (без верного ответа)."""
    if engine == "wire":
        names = {f"{d['id']}.{p['id']}": f"{d.get('name', d['id'])}:{p.get('name', p['id'])}"
                 for d in payload.get("devices") or [] for p in d.get("pins") or []}
        w = response.get("wires") or []
        return f"проводов {len(w)}: " + "; ".join(f"{names.get(a, a)} — {names.get(b, b)}" for a, b in w) if w else "нет проводов"
    if engine == "slider":
        return f"{response.get('value')} {payload.get('unit') or ''}".strip() if "value" in response else "не выбрано"
    if engine == "logic":
        parts = []
        if "addr" in response:
            parts.append(f"адрес {response['addr']}")
        if "rw" in response:
            parts.append(f"R/W {response['rw']}")
        if "acks" in response:
            parts.append("ACK " + " ".join(response["acks"]))
        if "data" in response:
            parts.append("данные " + " ".join(response["data"]))
        return "; ".join(parts) or "пусто"
    if engine == "scope":
        return f"{_opt(payload.get('causes'), response.get('cause'))} / {_opt(payload.get('tools'), response.get('tool'))}"
    if engine == "place":
        lines = {s["id"]: s.get("line", s["id"]) for s in payload.get("slots") or []}
        return "; ".join(f"{lines.get(k, k)} → {_opt(payload.get('items'), v)}" for k, v in (response.get("place") or {}).items()) or "пусто"
    if engine == "pinpick":
        return ", ".join(response.get("pins") or []) or "ничего не отмечено"
    return ""


def solve(engine: str, payload: dict, answer: dict) -> dict:
    """Верный ответ по ключу — только для тестов (проверка, что каждый экземпляр банка решаем)."""
    if engine == "wire":
        wires, used = [], set()
        for n in answer["nets"]:
            req = list(n["pins"])
            pool = [p for p in n.get("oneOf") or [] if p not in used]
            if pool:
                req.append(pool[0])
                used.add(pool[0])
            wires += [[req[0], p] for p in req[1:]]
        first = {n["name"]: n["pins"][0] for n in answer["nets"]}
        res = [d for d in payload["devices"] if d.get("kind") == "res"]
        for br in answer.get("bridges") or []:
            for _ in range(int(br.get("count", 1))):
                r = next(d for d in res if (not br.get("value") or d.get("value") == br["value"]))
                res.remove(r)
                wires += [[f"{r['id']}.{r['pins'][0]['id']}", first[br["a"]]], [f"{r['id']}.{r['pins'][1]['id']}", first[br["b"]]]]
        return {"wires": wires}
    if engine == "slider":
        return {"value": answer["accept"][0]}
    if engine == "logic":
        out: dict = {}
        for f in payload.get("ask") or []:
            out[f] = {"addr": f"0x{answer['addr']:02X}", "rw": answer["rw"], "acks": answer["acks"],
                      "data": [f"0x{x:02X}" for x in answer["data"]]}[f]
        return out
    if engine == "scope":
        return {"cause": answer["cause"], **({"tool": answer["tool"]} if payload.get("tools") else {})}
    if engine == "place":
        return {"place": {k: v[0] for k, v in answer["accept"].items()}}
    if engine == "pinpick":
        return {"pins": list(answer["correct"])}
    return {}

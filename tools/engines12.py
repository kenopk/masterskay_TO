"""Движки работы 1.2 (CONTRACT.md §20): экземпляр content → (payload в браузер, ключ только серверу).

Вызывается из tools/build_bank.py (compile_instance): wire, slider, logic, scope, place, pinpick.
Формулы ползунков (i2c-pullup, crystal, adc) — здесь и в web/src/core/models12.ts (зеркало, сверяется тестами):
сборка считает допустимые значения, сервер только сравнивает выбранное значение со списком.
Только стандартная библиотека.
"""
from __future__ import annotations

import copy
import hashlib
import math

ENGINES = {"wire", "slider", "logic", "scope", "place", "pinpick"}
# тип → движок (новые коды каталога, раунд B 30.12)
TYPES = {"T29": {"wire"}, "T30": {"slider"}, "T31": {"logic"}, "T32": {"scope"}, "T33": {"place"}, "T34": {"pinpick"},
         "T35": {"find"}}
# ключ в *.answers.json необязателен (ответ строится из данных экземпляра)
KEY_OPTIONAL = {"wire", "slider"}

E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
I2C_MODES = {"standard": {"tr": 1000.0, "iol": 3.0, "name": "Standard-mode, 100 кГц"},
             "fast": {"tr": 300.0, "iol": 3.0, "name": "Fast-mode, 400 кГц"},
             "fastplus": {"tr": 120.0, "iol": 20.0, "name": "Fast-mode Plus, 1 МГц"}}


def H(s: str) -> int:
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:4], "big")


def opaque(prefix: str, *parts: str) -> str:
    return prefix + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:6]


def series(base: list[float], decades: list[float], top: float | None = None) -> list[float]:
    out = [round(b * d, 6) for d in decades for b in base]
    if top is not None:
        out.append(top)
    return out


# ---------- формулы (зеркало web/src/core/models12.ts) ----------
def i2c_model(rp: float, p: dict) -> dict:
    """UM10204: tr = 0,8473·Rp·Cb (от 0,3·VDD до 0,7·VDD); VOL — делитель Rp и Rd открытого выхода."""
    vdd, cb, rd = float(p["vdd"]), float(p["cbPf"]), float(p.get("rdOhm", 0))
    tr = 0.8473 * rp * cb / 1000.0                       # нс (Ом · пФ = пс)
    vol = vdd * rd / (rp + rd) if rd > 0 else 0.0
    i = vdd / (rp + rd) * 1000.0 if rp + rd > 0 else math.inf   # мА
    m = I2C_MODES[p.get("mode", "standard")]
    volmax = 0.4 if vdd > 2 else 0.2 * vdd
    return {"tr": tr, "vol": vol, "i": i, "trMax": m["tr"], "volMax": volmax, "iolMax": m["iol"],
            "ok": tr <= m["tr"] + 1e-9 and vol <= volmax + 1e-9 and i <= m["iol"] + 1e-9}


def crystal_model(c: float, p: dict) -> dict:
    cl = c / 2.0 + float(p["csPf"])
    return {"cl": cl, "d": abs(cl - float(p["clPf"]))}


def adc_code(u: float, p: dict) -> int:
    n = int(p["bits"])
    return min(2 ** n - 1, max(0, math.floor(u * 2 ** n / float(p["vref"]) + 1e-9)))


# ---------- компиляция ----------
def compile_instance(key: str, iid: str, engine: str, inst: dict, ans: dict, where: str, errs: list) -> tuple[dict, dict]:
    fn = {"wire": _wire, "slider": _slider, "logic": _logic, "scope": _scope, "place": _place, "pinpick": _pinpick}[engine]
    # поля можно писать прямо в экземпляре или, как у других движков, в его payload
    src = inst["payload"] if isinstance(inst.get("payload"), dict) else inst
    payload = {k: copy.deepcopy(v) for k, v in src.items() if k not in ("id", "photo", "photos", "title", "sub", "payload")}
    return fn(key, iid, payload, dict(ans or {}), where, errs)


def _keep(ans: dict) -> dict:
    return {k: ans[k] for k in ("okText", "errors", "defaultError", "takt1", "focus") if k in ans}


# ===== wire =====
BUS_DEFAULT = {
    "i2c": ["BME280", "SSD1306", "BH1750", "MPU-6050", "INA219"],
    "spi": ["BME280 (SPI)", "W25Q32", "MCP3008", "SD-карта", "BMP388 (SPI)"],
    "uart": ["GPS-приёмник", "Bluetooth-модуль", "Датчик пыли", "Модем", "Считыватель RFID"],
    "onewire": ["DS18B20 №1", "DS18B20 №2", "DS18B20 №3", "DS18B20 №4", "DS18B20 №5"],
}
BUS_PINS = {"i2c": ["VCC", "GND", "SCL", "SDA"], "spi": ["VCC", "GND", "SCK", "MOSI", "MISO", "CS"],
            "uart": ["VCC", "GND", "TX", "RX"], "onewire": ["VDD", "GND", "DQ"]}
PIN_TEXT = {"MOSI": "MOSI (SDI)", "MISO": "MISO (SDO)"}
CS_POOL = ["GPIO3", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO10"]     # без strapping-выводов ESP32-C3 (GPIO2, 8, 9)


def scenario(sc: dict, where: str, errs: list) -> tuple[list, dict]:
    bus, n = sc.get("bus"), sc.get("count", 1)
    if bus not in BUS_PINS:
        errs.append(f"{where}: wire.scenario.bus — i2c | spi | uart | onewire")
        return [], {}
    if not isinstance(n, int) or not 1 <= n <= 5:
        errs.append(f"{where}: wire.scenario.count — 1…5")
        return [], {}
    names = list(sc.get("sensors") or BUS_DEFAULT[bus])
    if len(names) < n:
        errs.append(f"{where}: wire.scenario.sensors — нужно {n} названий")
        return [], {}
    mcu_name = sc.get("mcu") or ("STM32F446RE" if bus == "uart" and n > 2 else "ESP32-C3")
    five = sc.get("five", True)
    mp = [{"id": "3V3", "name": "3V3"}] + ([{"id": "5V", "name": "5V"}] if five else []) + [{"id": "GND", "name": "GND"}]
    nets = [{"name": "VCC", "kind": "power", "pins": ["mcu.3V3"]}, {"name": "GND", "kind": "ground", "pins": ["mcu.GND"]}]
    mistakes, bridges = [], []
    if bus == "i2c":
        mp += [{"id": "SDA", "name": "SDA"}, {"id": "SCL", "name": "SCL"}]
        nets += [{"name": "SDA", "pins": ["mcu.SDA"]}, {"name": "SCL", "pins": ["mcu.SCL"]}]
    elif bus == "spi":
        mp += [{"id": "SCK", "name": "SCK"}, {"id": "MOSI", "name": "MOSI"}, {"id": "MISO", "name": "MISO"}]
        mp += [{"id": g, "name": g} for g in CS_POOL[:n + 1]]
        nets += [{"name": "SCK", "pins": ["mcu.SCK"]}, {"name": "MOSI", "pins": ["mcu.MOSI"]}, {"name": "MISO", "pins": ["mcu.MISO"]}]
    elif bus == "uart":
        for k in range(1, n + 1):
            sfx = "" if n == 1 else str(k)
            mp += [{"id": f"TX{sfx}", "name": f"UART{k} TX" if n > 1 else "TX"}, {"id": f"RX{sfx}", "name": f"UART{k} RX" if n > 1 else "RX"}]
    else:
        mp += [{"id": "DQ", "name": "GPIO4 (1-Wire)"}]
        nets += [{"name": "DQ", "pins": ["mcu.DQ"]}]
    devices = [{"id": "mcu", "name": mcu_name, "kind": "mcu", "sub": "3,3 В", "col": 0, "pins": mp}]
    for k in range(1, n + 1):
        s = f"s{k}"
        devices.append({"id": s, "name": names[k - 1], "kind": "sensor", "sub": "3,3 В", "col": 2,
                        "pins": [{"id": p, "name": PIN_TEXT.get(p, p)} for p in BUS_PINS[bus]]})
        vcc = "VDD" if bus == "onewire" else "VCC"
        nets[0]["pins"].append(f"{s}.{vcc}")
        nets[1]["pins"].append(f"{s}.GND")
        if five:
            mistakes.append({"pins": ["mcu.5V", f"{s}.{vcc}"], "code": "E-WIRE-5V"})
        if bus == "i2c":
            nets[2]["pins"].append(f"{s}.SDA")
            nets[3]["pins"].append(f"{s}.SCL")
            mistakes += [{"pins": ["mcu.SDA", f"{s}.SCL"], "code": "E-WIRE-I2C-SWAP"},
                         {"pins": ["mcu.SCL", f"{s}.SDA"], "code": "E-WIRE-I2C-SWAP"}]
        elif bus == "spi":
            for i, sig in enumerate(("SCK", "MOSI", "MISO")):
                nets[2 + i]["pins"].append(f"{s}.{sig}")
            nets.append({"name": f"CS {names[k - 1]}", "pins": [f"{s}.CS"], "oneOf": [f"mcu.{g}" for g in CS_POOL[:n + 1]]})
            mistakes += [{"pins": ["mcu.MOSI", f"{s}.MISO"], "code": "E-WIRE-SPI-SWAP"},
                         {"pins": ["mcu.MISO", f"{s}.MOSI"], "code": "E-WIRE-SPI-SWAP"}]
            mistakes += [{"pins": [f"s{j}.CS", f"{s}.CS"], "code": "E-WIRE-SPI-CS"} for j in range(1, k)]
        elif bus == "uart":
            sfx = "" if n == 1 else str(k)
            nets += [{"name": f"TX МК → RX {names[k - 1]}", "pins": [f"mcu.TX{sfx}", f"{s}.RX"]},
                     {"name": f"TX {names[k - 1]} → RX МК", "pins": [f"{s}.TX", f"mcu.RX{sfx}"]}]
            mistakes += [{"pins": [f"mcu.TX{sfx}", f"{s}.TX"], "code": "E-WIRE-UART-SAME"},
                         {"pins": [f"mcu.RX{sfx}", f"{s}.RX"], "code": "E-WIRE-UART-SAME"}]
        else:
            nets[2]["pins"].append(f"{s}.DQ")
    val = sc.get("pullup", "4,7 кОм")
    if bus == "i2c":
        bridges = [{"a": "SDA", "b": "VCC", "count": 1, "label": "подтяжка SDA"}, {"a": "SCL", "b": "VCC", "count": 1, "label": "подтяжка SCL"}]
        nres = 2 + int(sc.get("spare", max(1, 2 * n - 2)))
    elif bus == "onewire":
        bridges = [{"a": "DQ", "b": "VCC", "count": 1, "label": "подтяжка DQ"}]
        nres = 1 + int(sc.get("spare", max(1, n - 1)))
    else:
        nres = int(sc.get("spare", 0))
    for k in range(1, nres + 1):
        devices.append({"id": f"r{k}", "name": f"R{k}", "kind": "res", "value": val, "col": 1,
                        "pins": [{"id": "1", "name": "1"}, {"id": "2", "name": "2"}]})
    mistakes.append({"pins": ["mcu.3V3", "mcu.GND"], "code": "E-WIRE-SHORT-POWER"})
    return devices, {"nets": nets, "bridges": bridges, "mistakes": mistakes}


def _wire(key, iid, payload, ans, where, errs):
    sc = payload.pop("scenario", None)
    if sc is not None:
        devices, gen = scenario(sc, where, errs)
        key_ = {**gen, **_keep(ans)}
        payload = {"devices": devices, "bus": sc.get("bus"), **{k: v for k, v in payload.items() if k in ("note",)}}
    else:
        devices = payload.get("devices") or []
        key_ = {k: ans[k] for k in ("nets", "bridges", "mistakes") if k in ans} | _keep(ans)
        payload = {"devices": devices, **({"bus": payload["bus"]} if payload.get("bus") else {}),
                   **({"note": payload["note"]} if payload.get("note") else {})}
    ids, pins = set(), set()
    for d in devices:
        if not d.get("id") or d["id"] in ids or "." in d["id"]:
            errs.append(f"{where}: wire: id устройства пустой, с точкой или повторяется ({d.get('id')})")
        ids.add(d.get("id"))
        if d.get("kind") not in ("mcu", "sensor", "res", "conn", "chip"):
            errs.append(f"{where}: wire: kind устройства {d.get('id')} — mcu | sensor | res | conn | chip")
        if d.get("kind") == "res" and len(d.get("pins") or []) != 2:
            errs.append(f"{where}: wire: у резистора {d.get('id')} два вывода")
        for p in d.get("pins") or []:
            pid = f"{d.get('id')}.{p.get('id')}"
            if pid in pins:
                errs.append(f"{where}: wire: повтор вывода {pid}")
            pins.add(pid)
    nets = key_.get("nets") or []
    if not nets:
        errs.append(f"{where}: wire: в ключе нет nets (или нет scenario)")
    names, seen = set(), set()
    for n in nets:
        if n.get("name") in names:
            errs.append(f"{where}: wire: повтор цепи {n.get('name')}")
        names.add(n.get("name"))
        for p in (n.get("pins") or []) + (n.get("oneOf") or []):
            if p not in pins:
                errs.append(f"{where}: wire: цепь {n.get('name')} — нет вывода {p}")
        for p in n.get("pins") or []:
            if p in seen:
                errs.append(f"{where}: wire: вывод {p} в двух цепях")
            seen.add(p)
        if not n.get("pins"):
            errs.append(f"{where}: wire: цепь {n.get('name')} без выводов")
    for b in key_.get("bridges") or []:
        if b.get("a") not in names or b.get("b") not in names:
            errs.append(f"{where}: wire: bridges — a и b должны быть именами цепей")
        have = sum(1 for d in devices if d.get("kind") == "res" and (not b.get("value") or d.get("value") == b["value"]))
        if have < int(b.get("count", 1)):
            errs.append(f"{where}: wire: резисторов для «{b.get('label') or b.get('a')}» меньше, чем нужно")
    for m in key_.get("mistakes") or []:
        if len(m.get("pins") or []) != 2 or not all(p in pins for p in m["pins"]) or not m.get("code"):
            errs.append(f"{where}: wire: mistakes — {{pins:[a, b], code}}")
    return payload, key_


# ===== slider =====
def _slider(key, iid, payload, ans, where, errs):
    model, p = payload.get("model"), dict(payload.get("params") or {})
    out = {"model": model, "params": p}
    if model == "i2c-pullup":
        if not all(isinstance(p.get(k), (int, float)) for k in ("vdd", "cbPf")) or p.get("mode", "standard") not in I2C_MODES:
            errs.append(f"{where}: slider i2c-pullup: params {{vdd, cbPf, rdOhm?, mode: standard|fast|fastplus}}")
            return out, {}
        p.setdefault("mode", "standard")
        p.setdefault("rdOhm", 133)
        vals = series(E24, [100, 1000, 10000], 100000.0)
        acc = [v for v in vals if i2c_model(v, p)["ok"]]
        out |= {"values": vals, "unit": "Ом", "label": "Rp", "modeName": I2C_MODES[p["mode"]]["name"]}
        low, high = "E-I2C-RP-LOW", "E-I2C-RP-HIGH"
    elif model == "crystal":
        if not all(isinstance(p.get(k), (int, float)) for k in ("clPf", "csPf")):
            errs.append(f"{where}: slider crystal: params {{clPf, csPf, tolPf?}}")
            return out, {}
        vals = series(E12, [1, 10], 100.0)
        best = min(crystal_model(v, p)["d"] for v in vals)
        tol = max(float(p.get("tolPf", 0)), best)
        acc = [v for v in vals if crystal_model(v, p)["d"] <= tol + 1e-9]
        out |= {"values": vals, "unit": "пФ", "label": "C1 = C2"}
        low, high = "E-XTAL-LOW", "E-XTAL-HIGH"
    elif model == "adc":
        g = p.get("goal") or {}
        if not (isinstance(p.get("bits"), int) and 4 <= p["bits"] <= 16 and isinstance(p.get("vref"), (int, float))
                and g.get("kind") in ("code", "saturation")):
            errs.append(f"{where}: slider adc: params {{bits 4..16, vref, vmax?, step?, goal:{{kind: code|saturation, code?, tol?}}}}")
            return out, {}
        step = float(p.get("step", 0.01))
        vmax = float(p.get("vmax", round(float(p["vref"]) * 1.5, 2)))
        vals = [round(i * step, 6) for i in range(int(round(vmax / step)) + 1)]
        top = 2 ** p["bits"] - 1
        if g["kind"] == "code":
            want, tol = int(g.get("code", 0)), int(g.get("tol", 0))
            acc = [v for v in vals if abs(adc_code(v, p) - want) <= tol]
            pub_goal = {"kind": "code", "code": want, "tol": tol}
        else:
            first = next((v for v in vals if adc_code(v, p) == top), None)
            acc = [first] if first is not None else []
            pub_goal = {"kind": "saturation"}
        p["goal"] = pub_goal
        out |= {"values": vals, "unit": "В", "label": "Uвх"}
        low, high = "E-ADC-LOW", "E-ADC-HIGH"
    else:
        errs.append(f"{where}: slider: model — i2c-pullup | crystal | adc")
        return out, {}
    if not acc:
        errs.append(f"{where}: slider {model}: ни одно значение ползунка не подходит — проверь params")
    start = payload.get("start")
    out["start"] = start if isinstance(start, (int, float)) and any(abs(start - v) < 1e-9 for v in out["values"]) \
        else out["values"][len(out["values"]) // 2]
    return out, {"accept": acc, "lowCode": low, "highCode": high, **_keep(ans)}


# ===== logic =====
def _logic(key, iid, payload, ans, where, errs):
    a = ans.get("addr")
    addr = int(a, 16) if isinstance(a, str) else a
    rw, data = ans.get("rw"), ans.get("data") or []
    try:
        data = [int(x, 16) if isinstance(x, str) else int(x) for x in data]
    except ValueError:
        errs.append(f"{where}: logic: data — байты HEX")
        data = []
    if not isinstance(addr, int) or not 0 <= addr <= 0x7F or rw not in ("R", "W") or any(not 0 <= x <= 255 for x in data):
        errs.append(f"{where}: logic: ключ {{addr: 0x00..0x7F, rw: R|W, data: [байты], acks?}}")
        return payload, {}
    acks = ans.get("acks") or (["A"] + ["A"] * len(data) if rw == "W" else ["A"] + ["A"] * (len(data) - 1) + ["N"] * min(1, len(data)))
    if len(acks) != len(data) + 1 or any(x not in ("A", "N") for x in acks):
        errs.append(f"{where}: logic: acks — {len(data) + 1} значений A/N (после адреса и каждого байта)")
    ask = payload.get("ask") or ["addr", "rw", "acks"]
    if any(f not in ("addr", "rw", "acks", "data") for f in ask) or ("data" in ask and not data):
        errs.append(f"{where}: logic: ask — addr | rw | acks | data")
    bits = [(addr >> (6 - i)) & 1 for i in range(7)] + [1 if rw == "R" else 0, 0 if acks[0] == "A" else 1]
    for k, b in enumerate(data):
        bits += [(b >> (7 - i)) & 1 for i in range(8)] + [0 if acks[k + 1] == "A" else 1]
    out = {"bits": bits, "nbytes": len(data), "ask": ask, "labels": bool(payload.get("labels", True)),
           **({"rate": payload["rate"]} if payload.get("rate") else {})}
    return out, {"addr": addr, "rw": rw, "data": data, "acks": acks, **_keep(ans)}


# ===== scope =====
def _remap(key, iid, lst, kind, where, errs):
    ids = [o.get("id") for o in lst]
    if len(ids) != len(set(ids)):
        errs.append(f"{where}: повтор id в {kind}")
    m = {o["id"]: opaque("o", key, iid, kind, o["id"]) for o in lst}
    out = [{"id": m[o["id"]], "text": o["text"], **({"kind": o["kind"]} if o.get("kind") else {})} for o in lst]
    out.sort(key=lambda o: H(f"shuffle|{key}|{iid}|{kind}|{o['id']}"))
    return out, m


def _scope(key, iid, payload, ans, where, errs):
    traces = payload.get("traces") or []
    if not traces or len(traces) > 4:
        errs.append(f"{where}: scope: traces — 1…4 канала")
    for t in traces:
        if not t.get("name") or not (t.get("bits") or t.get("points") or "level" in t):
            errs.append(f"{where}: scope: у канала нужны name и bits | points | level")
        if t.get("edge", "sharp") not in ("sharp", "slow", "ringing", "rc"):
            errs.append(f"{where}: scope: edge — sharp | slow | ringing | rc")
    causes, cm = _remap(key, iid, payload.get("causes") or [], "causes", where, errs)
    tools, tm = _remap(key, iid, payload.get("tools") or [], "tools", where, errs)
    if ans.get("cause") not in cm:
        errs.append(f"{where}: scope: в ключе cause — id причины")
    if tools and ans.get("tool") not in tm:
        errs.append(f"{where}: scope: в ключе tool — id прибора")
    out = {"traces": traces, "causes": causes, **({"tools": tools} if tools else {}),
           **{k: payload[k] for k in ("tdiv", "vdiv", "note") if k in payload}}
    k = {"cause": cm.get(ans.get("cause"), ""), **({"tool": tm.get(ans.get("tool"), "")} if tools else {}), **_keep(ans)}
    if "errors" in k:
        k["errors"] = {cm.get(e, tm.get(e, e)): v for e, v in k["errors"].items()}
    return out, k


# ===== place =====
def _place(key, iid, payload, ans, where, errs):
    items, im = _remap(key, iid, payload.get("items") or [], "items", where, errs)
    slots = payload.get("slots") or []
    sm = {s["id"]: opaque("s", key, iid, "slot", s["id"]) for s in slots}
    acc = ans.get("accept") or {}
    for s in slots:
        if s["id"] not in acc:
            errs.append(f"{where}: place: нет ключа для места {s['id']}")
        for i in acc.get(s["id"], []):
            if i not in im:
                errs.append(f"{where}: place: в ключе нет блока {i}")
    out = {"left": payload.get("left") or {}, "right": payload.get("right") or {}, "items": items,
           "slots": [{"id": sm[s["id"]], "line": s.get("line", ""), "dir": s.get("dir", "both")} for s in slots],
           **{k: payload[k] for k in ("note",) if k in payload}}
    k = {"accept": {sm[s]: [im.get(i, i) for i in v] for s, v in acc.items() if s in sm}, **_keep(ans)}
    if "errors" in k:
        k["errors"] = {im.get(e, e): v for e, v in k["errors"].items()}
    return out, k


# ===== pinpick =====
def _pinpick(key, iid, payload, ans, where, errs):
    chip = payload.get("chip") or {}
    sides, seen = {}, set()
    for side, short in (("left", "l"), ("right", "r"), ("top", "t"), ("bottom", "b")):
        lst = chip.get(side) or []
        sides[short] = []
        for name in lst:
            if name in seen:
                errs.append(f"{where}: pinpick: вывод {name} повторяется")
            seen.add(name)
            sides[short].append({"id": name, "name": name})
    if not seen:
        errs.append(f"{where}: pinpick: chip — {{name, left:[…], right:[…]}}")
    corr = ans.get("correct") or []
    if not corr or any(c not in seen for c in corr):
        errs.append(f"{where}: pinpick: correct — выводы с чипа")
    out = {"chip": {"name": chip.get("name", ""), "sub": chip.get("sub"), "sides": sides},
           **{k: payload[k] for k in ("source", "note") if k in payload}}
    return out, {"correct": list(corr), **_keep(ans)}

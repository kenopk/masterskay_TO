"""Общие случаи проверки движков работы 1.2 → tests/fixtures/check-cases.json (случаи с именем «12: …»).

Запуск: python3 -I tests/fixtures/make_cases12.py — пересобирает только свои случаи (остальные не трогает).
Каждый случай сначала проверяется здесь по смыслу (ожидаемый код записан вручную), затем тот же случай
гоняют tests/server/test_checks.py (Python) и tests/web/check.test.ts (TypeScript) — зеркало проверок.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from server.checks import check  # noqa: E402
from server.checks12 import solve  # noqa: E402
from tools import engines12 as e12  # noqa: E402

FX = ROOT / "tests" / "fixtures" / "check-cases.json"
cases: list[dict] = []


def comp(engine, inst, ans=None):
    errs: list[str] = []
    p, a = e12.compile_instance("ch1/wo-x/t1", inst.get("id", "i1"), engine, inst, ans or {}, "test", errs)
    assert not errs, errs
    return p, a


def add(name, engine, p, a, resp, result, code, info=None):
    r = check(engine, p, a, resp)
    assert (r["result"], r["errorCode"]) == (result, code), (name, r["result"], r["errorCode"], r.get("info"))
    exp = {"result": result, "errorCode": code, "score": r["score"]}
    if info is not None:
        for k, v in info.items():
            assert r["info"].get(k) == v, (name, k, r["info"])
        exp["info"] = info
    cases.append({"name": f"12: {name}", "engine": engine, "payload": p, "answer": a, "response": resp, "expect": exp})


def wires_without(ws, *drop):
    d = {tuple(sorted(x)) for x in drop}
    return [w for w in ws if tuple(sorted(w)) not in d]


# ---------- wire: I²C, два датчика ----------
p, a = comp("wire", {"id": "i2c2", "scenario": {"bus": "i2c", "count": 2}})
ok = solve("wire", p, a)["wires"]
add("wire i2c ×2: верно (одна пара подтяжек)", "wire", p, a, {"wires": ok}, "correct", None, {"right": 6, "total": 6, "bad": []})
add("wire i2c ×2: порядок проводов и концов не важен", "wire", p, a, {"wires": [[w[1], w[0]] for w in reversed(ok)]}, "correct", None)
# эквивалент: SDA второго датчика к SDA первого (а не к МК) — общая шина
alt = [w for w in ok if w != ["mcu.SDA", "s2.SDA"]] + [["s1.SDA", "s2.SDA"]]
add("wire i2c ×2: шина цепочкой через датчик — тоже верно", "wire", p, a, {"wires": alt}, "correct", None)
# подтяжка к VCC датчика, а не к 3V3 МК — та же цепь VCC
alt2 = [["r1.2", "s2.VCC"] if w == ["r1.2", "mcu.3V3"] else w for w in ok]
add("wire i2c ×2: подтяжка к VCC датчика — та же цепь", "wire", p, a, {"wires": alt2}, "correct", None)
extra_pair = ok + [["r3.1", "mcu.SDA"], ["r3.2", "mcu.3V3"]]
add("wire i2c ×2: вторая подтяжка на SDA — лишняя", "wire", p, a, {"wires": extra_pair}, "partial", "E-WIRE-PULL-MANY", {"right": 5, "total": 6})
no_pull = [w for w in ok if not w[0].startswith("r")]
add("wire i2c ×2: без подтяжек", "wire", p, a, {"wires": no_pull}, "partial", "E-WIRE-PULL-NONE", {"right": 4, "total": 6, "bad": ["подтяжка SDA", "подтяжка SCL"]})
swap = [["mcu.SDA", "s2.SCL"] if w == ["mcu.SDA", "s2.SDA"] else ["mcu.SCL", "s2.SDA"] if w == ["mcu.SCL", "s2.SCL"] else w for w in ok]
add("wire i2c ×2: SDA и SCL перепутаны у датчика 2", "wire", p, a, {"wires": swap}, "partial", "E-WIRE-I2C-SWAP")
add("wire i2c ×2: питание на 5 В", "wire", p, a, {"wires": [["mcu.5V", "s1.VCC"] if w == ["mcu.3V3", "s1.VCC"] else w for w in ok]},
    "partial", "E-WIRE-5V", {"bad": ["VCC"]})
add("wire i2c ×2: КЗ питания", "wire", p, a, {"wires": ok + [["s1.VCC", "s2.GND"]]}, "partial", "E-WIRE-SHORT-POWER")
add("wire i2c ×2: нет провода земли", "wire", p, a, {"wires": wires_without(ok, ["mcu.GND", "s2.GND"])}, "partial", "E-WIRE-OPEN", {"bad": ["GND"]})
add("wire i2c ×2: резистор между SDA и SCL", "wire", p, a, {"wires": ok + [["r3.1", "mcu.SDA"], ["r3.2", "mcu.SCL"]]}, "partial", "E-WIRE-RES-BAD")
add("wire i2c ×2: пусто", "wire", p, a, {"wires": []}, "wrong", "E-WIRE-OPEN", {"right": 0})
# ---------- wire: SPI, три датчика (CS — любой свободный GPIO, у каждого свой) ----------
p, a = comp("wire", {"id": "spi3", "scenario": {"bus": "spi", "count": 3}})
ok = solve("wire", p, a)["wires"]
add("wire spi ×3: верно", "wire", p, a, {"wires": ok}, "correct", None, {"total": 8})
cs_other = [["s1.CS", "mcu.GPIO6"] if w == ["s1.CS", "mcu.GPIO3"] else w for w in ok]
add("wire spi ×3: CS на другом свободном GPIO — верно", "wire", p, a, {"wires": cs_other}, "correct", None)
shared = [["s2.CS", "mcu.GPIO3"] if w == ["s2.CS", "mcu.GPIO4"] else w for w in ok]
add("wire spi ×3: общий CS у двух датчиков", "wire", p, a, {"wires": shared}, "partial", "E-WIRE-SPI-CS")
mm = [["mcu.MOSI", "s1.MISO"] if w == ["mcu.MOSI", "s1.MOSI"] else ["mcu.MISO", "s1.MOSI"] if w == ["mcu.MISO", "s1.MISO"] else w for w in ok]
add("wire spi ×3: MOSI/MISO перепутаны", "wire", p, a, {"wires": mm}, "partial", "E-WIRE-SPI-SWAP")
# ---------- wire: UART (крест) ----------
p, a = comp("wire", {"id": "u1", "scenario": {"bus": "uart", "count": 1}})
ok = solve("wire", p, a)["wires"]
add("wire uart: TX→RX крест — верно", "wire", p, a, {"wires": ok}, "correct", None, {"total": 4})
straight = [["mcu.TX", "s1.TX"] if w == ["mcu.TX", "s1.RX"] else ["s1.RX", "mcu.RX"] if w == ["s1.TX", "mcu.RX"] else w for w in ok]
add("wire uart: TX с TX", "wire", p, a, {"wires": straight}, "partial", "E-WIRE-UART-SAME")
# ---------- wire: 1-Wire, три датчика + одна подтяжка ----------
p, a = comp("wire", {"id": "ow3", "scenario": {"bus": "onewire", "count": 3}})
ok = solve("wire", p, a)["wires"]
add("wire 1-wire ×3: верно", "wire", p, a, {"wires": ok}, "correct", None, {"total": 4})
add("wire 1-wire ×3: подтяжка к 5V (вывод вне схемы)", "wire", p, a, {"wires": ok + [["mcu.5V", "r3.1"], ["r3.2", "s1.DQ"]]}, "partial", "E-WIRE-RES-BAD")
add("wire 1-wire ×3: вторая подтяжка у датчика", "wire", p, a, {"wires": ok + [["s3.VDD", "r2.1"], ["r2.2", "s3.DQ"]]}, "partial", "E-WIRE-PULL-MANY")
# ---------- wire: ручная схема USB-C (по Rd 5,1 кОм от CC1 и от CC2, D+/D−) ----------
usb = {"id": "usbc", "devices": [
    {"id": "usb", "name": "USB-C", "kind": "conn", "col": 0, "pins": [{"id": p_, "name": n_} for p_, n_ in
        [("VBUS", "VBUS"), ("CC1", "CC1 (A5)"), ("CC2", "CC2 (B5)"), ("DP1", "D+ (A6)"), ("DP2", "D+ (B6)"), ("DN1", "D− (A7)"), ("DN2", "D− (B7)"), ("GND", "GND")]]},
    {"id": "chip", "name": "ESP32-C3", "kind": "chip", "col": 2, "pins": [{"id": "DP", "name": "USB D+ (GPIO19)"}, {"id": "DN", "name": "USB D− (GPIO18)"}, {"id": "GND", "name": "GND"}]},
    {"id": "r1", "name": "R1", "kind": "res", "value": "5,1 кОм", "col": 1, "pins": [{"id": "1", "name": "1"}, {"id": "2", "name": "2"}]},
    {"id": "r2", "name": "R2", "kind": "res", "value": "5,1 кОм", "col": 1, "pins": [{"id": "1", "name": "1"}, {"id": "2", "name": "2"}]},
    {"id": "r3", "name": "R3", "kind": "res", "value": "56 кОм", "col": 1, "pins": [{"id": "1", "name": "1"}, {"id": "2", "name": "2"}]}]}
usb_key = {"nets": [{"name": "GND", "kind": "ground", "pins": ["usb.GND", "chip.GND"]}, {"name": "CC1", "pins": ["usb.CC1"]}, {"name": "CC2", "pins": ["usb.CC2"]},
                    {"name": "D+", "pins": ["usb.DP1", "usb.DP2", "chip.DP"]}, {"name": "D−", "pins": ["usb.DN1", "usb.DN2", "chip.DN"]}],
           "bridges": [{"a": "CC1", "b": "GND", "count": 1, "value": "5,1 кОм", "label": "Rd на CC1"},
                       {"a": "CC2", "b": "GND", "count": 1, "value": "5,1 кОм", "label": "Rd на CC2"}],
           "mistakes": [{"pins": ["usb.CC1", "usb.CC2"], "code": "E-WIRE-USB-CC"}, {"pins": ["usb.DP1", "usb.DN1"], "code": "E-WIRE-USB-DPDN"}]}
p, a = comp("wire", usb, usb_key)
ok = solve("wire", p, a)["wires"]
add("wire usb-c: верно", "wire", p, a, {"wires": ok}, "correct", None, {"total": 7})
one_rd = [w for w in ok if not w[0].startswith("r2")] + [["r1.1", "usb.CC2"]]
add("wire usb-c: один Rd на обе CC (CC1 и CC2 замкнуты)", "wire", p, a, {"wires": wires_without(one_rd, ["r1.1", "usb.CC1"]) + [["usb.CC1", "usb.CC2"]]},
    "partial", "E-WIRE-USB-CC")
v56 = [[w[0].replace("r2", "r3"), w[1]] if w[0].startswith("r2") else w for w in ok]
add("wire usb-c: 56 кОм вместо 5,1 кОм", "wire", p, a, {"wires": v56}, "partial", "E-WIRE-RES-VALUE", {"bad": ["Rd на CC2"]})
add("wire usb-c: D+ только с одной стороны разъёма", "wire", p, a, {"wires": wires_without(ok, ["usb.DP1", "usb.DP2"])}, "partial", "E-WIRE-OPEN", {"bad": ["D+"]})

# ---------- slider ----------
p, a = comp("slider", {"id": "rp", "model": "i2c-pullup", "params": {"vdd": 3.3, "cbPf": 200, "rdOhm": 133, "mode": "standard"}})
assert 1000.0 in a["accept"] and 4700.0 in a["accept"] and 5600.0 in a["accept"] and 6200.0 not in a["accept"] and 910.0 not in a["accept"], a["accept"]
add("slider i2c 200 пФ std: 4,7 кОм — верно", "slider", p, a, {"value": 4700.0}, "correct", None)
add("slider i2c 200 пФ std: 10 кОм — фронт длинный", "slider", p, a, {"value": 10000.0}, "wrong", "E-I2C-RP-HIGH")
add("slider i2c 200 пФ std: 470 Ом — VOL высокий", "slider", p, a, {"value": 470.0}, "wrong", "E-I2C-RP-LOW")
_e: list[str] = []   # Fast-mode, 400 пФ: Rp(max) = 300 / (0,8473·0,4) ≈ 885 Ом < Rp(min) ≈ 967 Ом — подходящих нет, сборка обязана сказать
e12.compile_instance("k", "i", "slider", {"model": "i2c-pullup", "params": {"vdd": 3.3, "cbPf": 400, "rdOhm": 133, "mode": "fast"}}, {}, "t", _e)
assert _e and "ни одно значение" in _e[0], _e
p, a = comp("slider", {"id": "xt", "model": "crystal", "params": {"clPf": 12, "csPf": 5}})
assert a["accept"] == [15.0], a["accept"]
add("slider кварц CL 12 / Cs 5: 15 пФ — верно", "slider", p, a, {"value": 15.0}, "correct", None)
add("slider кварц: 12 пФ — CL мала", "slider", p, a, {"value": 12.0}, "wrong", "E-XTAL-LOW")
add("slider кварц: 22 пФ — CL велика", "slider", p, a, {"value": 22.0}, "wrong", "E-XTAL-HIGH")
p, a = comp("slider", {"id": "adc", "model": "adc", "params": {"bits": 12, "vref": 3.3, "vmax": 5, "step": 0.01, "goal": {"kind": "saturation"}}})
assert a["accept"] == [3.3], a["accept"]
add("slider АЦП: насыщение с 3,3 В — верно", "slider", p, a, {"value": 3.3}, "correct", None)
add("slider АЦП: 3,29 В — ещё не насыщение", "slider", p, a, {"value": 3.29}, "wrong", "E-ADC-LOW")
add("slider АЦП: 4 В — уже дальше", "slider", p, a, {"value": 4.0}, "wrong", "E-ADC-HIGH")
p, a = comp("slider", {"id": "adc2", "model": "adc", "params": {"bits": 10, "vref": 3.3, "step": 0.01, "goal": {"kind": "code", "code": 512, "tol": 2}}})
add("slider АЦП 10 бит: код 512 ± 2 при 1,65 В", "slider", p, a, {"value": 1.65}, "correct", None)

# ---------- logic ----------
p, a = comp("logic", {"id": "l1", "ask": ["addr", "rw", "acks"]}, {"addr": "0x48", "rw": "R", "data": ["0x1A", "0x2B"]})
assert a["acks"] == ["A", "A", "N"] and p["bits"][:9] == [1, 0, 0, 1, 0, 0, 0, 1, 0], (a, p["bits"][:9])
add("logic: верно", "logic", p, a, {"addr": "0x48", "rw": "R", "acks": ["A", "A", "N"]}, "correct", None, {"right": 3, "total": 3})
add("logic: адрес без 0x и строчными — верно", "logic", p, a, {"addr": "48", "rw": "R", "acks": ["A", "A", "N"]}, "correct", None)
add("logic: 8-битный адрес 0x91", "logic", p, a, {"addr": "0x91", "rw": "R", "acks": ["A", "A", "N"]}, "partial", "E-I2C-ADDR-8BIT", {"right": 2, "first": "addr"})
add("logic: R/W перепутан", "logic", p, a, {"addr": "0x48", "rw": "W", "acks": ["A", "A", "N"]}, "partial", "E-I2C-RW", {"first": "rw"})
add("logic: NACK на последнем не замечен", "logic", p, a, {"addr": "0x48", "rw": "R", "acks": ["A", "A", "A"]}, "partial", "E-I2C-ACK")
add("logic: всё неверно", "logic", p, a, {"addr": "0x12", "rw": "W", "acks": ["N", "N", "N"]}, "wrong", "E-I2C-ADDR", {"right": 0})
p, a = comp("logic", {"id": "l2", "ask": ["addr", "data"]}, {"addr": 0x3C, "rw": "W", "data": ["0x00", "0xAF"]})
add("logic: данные записи", "logic", p, a, {"addr": "0x3c", "data": ["0x00", "AF"]}, "correct", None)
add("logic: байт данных неверно", "logic", p, a, {"addr": "0x3C", "data": ["0x00", "0xFA"]}, "partial", "E-I2C-DATA")

# ---------- scope ----------
sc = {"id": "s1", "traces": [{"name": "SDA", "bits": [1, 0, 1], "edge": "slow"}],
      "causes": [{"id": "nopull", "text": "нет подтяжки"}, {"id": "ring", "text": "звон"}, {"id": "swap", "text": "TX/RX"}],
      "tools": [{"id": "osc", "text": "Осциллограф"}, {"id": "dmm", "text": "Мультиметр"}]}
p, a = comp("scope", sc, {"cause": "nopull", "tool": "osc", "errors": {"ring": "E-SCOPE-RING"}})
cid = {c["text"]: c["id"] for c in p["causes"]}
tid = {c["text"]: c["id"] for c in p["tools"]}
add("scope: верно", "scope", p, a, {"cause": cid["нет подтяжки"], "tool": tid["Осциллограф"]}, "correct", None, {"right": 2, "total": 2})
add("scope: прибор не тот", "scope", p, a, {"cause": cid["нет подтяжки"], "tool": tid["Мультиметр"]}, "partial", "E-SCOPE-WRONG")
add("scope: причина — звон (код автора)", "scope", p, a, {"cause": cid["звон"], "tool": tid["Осциллограф"]}, "partial", "E-SCOPE-RING")

# ---------- place ----------
pl = {"id": "uart5", "left": {"name": "ESP32", "volt": "3,3 В"}, "right": {"name": "Arduino Uno", "volt": "5 В"},
      "slots": [{"id": "tx", "line": "TX ESP → RX Uno", "dir": "r"}, {"id": "rx", "line": "TX Uno → RX ESP", "dir": "l"}],
      "items": [{"id": "wire", "text": "Провод напрямую", "kind": "wire"}, {"id": "div", "text": "Делитель 1 кОм / 2 кОм", "kind": "divider"},
                {"id": "fet", "text": "Транслятор на MOSFET", "kind": "mosfet"}]}
p, a = comp("place", pl, {"accept": {"tx": ["wire", "fet"], "rx": ["div", "fet"]}, "errors": {"wire": "E-LVL-DIRECT"}})
iid = {i["text"]: i["id"] for i in p["items"]}
s_tx, s_rx = p["slots"][0]["id"], p["slots"][1]["id"]
add("place: верно (TX напрямую, RX через делитель)", "place", p, a, {"place": {s_tx: iid["Провод напрямую"], s_rx: iid["Делитель 1 кОм / 2 кОм"]}}, "correct", None)
add("place: эквивалент — оба через MOSFET", "place", p, a, {"place": {s_tx: iid["Транслятор на MOSFET"], s_rx: iid["Транслятор на MOSFET"]}}, "correct", None)
add("place: 5 В напрямую на вход 3,3 В", "place", p, a, {"place": {s_tx: iid["Провод напрямую"], s_rx: iid["Провод напрямую"]}}, "partial", "E-LVL-DIRECT",
    {"right": 1, "total": 2, "slot": s_rx})

# ---------- pinpick ----------
pp = {"id": "c3", "chip": {"name": "ESP32-C3-MINI-1", "left": ["GND", "3V3", "EN", "GPIO0", "GPIO1", "GPIO2", "GPIO3"],
                           "right": ["GPIO10", "GPIO9", "GPIO8", "GPIO7", "GPIO6", "GPIO5", "GPIO4"]}}
p, a = comp("pinpick", pp, {"correct": ["GPIO2", "GPIO8", "GPIO9"], "errors": {"EN": "E-STRAP-EN"}})
add("pinpick: верно (порядок не важен)", "pinpick", p, a, {"pins": ["GPIO9", "GPIO2", "GPIO8"]}, "correct", None, {"found": 3, "total": 3, "extra": 0})
add("pinpick: не все", "pinpick", p, a, {"pins": ["GPIO9", "GPIO8"]}, "partial", "E-PINPICK-WRONG", {"found": 2, "extra": 0})
add("pinpick: лишний EN (код автора)", "pinpick", p, a, {"pins": ["GPIO9", "GPIO8", "GPIO2", "EN"]}, "partial", "E-STRAP-EN", {"extra": 1})
add("pinpick: ничего верного", "pinpick", p, a, {"pins": ["GPIO4"]}, "wrong", "E-PINPICK-WRONG", {"found": 0})

# формулы ползунков: Python (сборка) = TypeScript (график) — tests/web/engines12.test.ts
models = []
for prm in ({"vdd": 3.3, "cbPf": 200, "rdOhm": 133, "mode": "standard"}, {"vdd": 5, "cbPf": 50, "rdOhm": 0, "mode": "fast"},
            {"vdd": 1.8, "cbPf": 100, "rdOhm": 60, "mode": "fastplus"}):
    for rp in (100.0, 910.0, 4700.0, 100000.0):
        m = e12.i2c_model(rp, prm)
        models.append({"model": "i2c-pullup", "params": prm, "x": rp, "out": {k: m[k] for k in ("tr", "vol", "i", "ok")}})
for prm in ({"clPf": 12, "csPf": 5}, {"clPf": 18, "csPf": 3.5}):
    for c in (1.0, 15.0, 27.0, 100.0):
        models.append({"model": "crystal", "params": prm, "x": c, "out": e12.crystal_model(c, prm)})
for prm in ({"bits": 12, "vref": 3.3}, {"bits": 10, "vref": 2.5}, {"bits": 8, "vref": 5}):
    for u in (0.0, 0.01, 1.65, 2.49, 2.5, 3.29, 3.3, 4.99, 5.0):
        models.append({"model": "adc", "params": prm, "x": u, "out": {"code": e12.adc_code(u, prm)}})
(ROOT / "tests" / "fixtures" / "models12.json").write_text(json.dumps({"about": "make_cases12.py: формулы tools/engines12.py для сверки с web/src/core/models12.ts",
                                                                          "cases": models}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
fx = json.loads(FX.read_text(encoding="utf-8"))
fx["cases"] = [c for c in fx["cases"] if not str(c.get("name", "")).startswith("12: ")] + cases
FX.write_text(json.dumps(fx, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"check-cases.json: {len(cases)} случаев «12: …», всего {len(fx['cases'])}")

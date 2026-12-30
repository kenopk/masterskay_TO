"""Раунд B 30.12: движки работы 1.2 (CONTRACT.md §20) через API сервера на мини-банке
(tests/fixtures/content + работа wo-1.12 из tests/fixtures/engines12): wire, slider, logic, scope, place, pinpick.
Проверяется: ответов нет в payload, проверка и эквиваленты, ступени ТАКТ не раскрывают ответ, сборка ловит ошибки данных."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from server import checks12
from tests.fixtures.engines12.build import build, WO_ID
from tests.server import helpers
from tests.server.test_api import Base
from tools import engines12 as e12

FX = Path(__file__).resolve().parent.parent / "fixtures"


class Engines12(Base):
    @classmethod
    def setUpClass(cls):
        cls._old = helpers._BANK_DIR
        cls._tmp = Path(tempfile.mkdtemp(prefix="ksik-e12-"))
        helpers._BANK_DIR = build(FX / "content", cls._tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmp, ignore_errors=True)    # не оставлять папки в /tmp
        helpers._BANK_DIR = cls._old

    def _open(self, c, no):
        run = self.s_ok(c, "POST", f"/api/work-orders/{WO_ID}/run", {})["run"]
        return run, self.s_ok(c, "POST", f"/api/runs/{run['id']}/open", {"no": no})["attempt"]

    def _key(self, att):
        return self.w.bank().item(att["task"]["key"], 0)["answer"]   # у демо-заданий по одному экземпляру

    def _answer(self, c, att, resp):
        return self.s_ok(c, "POST", f"/api/attempts/{att['id']}/answer", {"response": resp, "actions": []})

    def test_wire_i2c_flow_takt_and_no_leak(self):
        c = self.student()
        _, att = self._open(c, 2)                                    # три датчика I²C
        self.assertEqual(att["task"]["engine"], "wire")
        p = att["payload"]
        blob = json.dumps(p, ensure_ascii=False)
        for leak in ("nets", "bridges", "mistakes", "oneOf"):
            self.assertNotIn(leak, blob)
        self.assertEqual(sum(1 for d in p["devices"] if d["kind"] == "sensor"), 3)
        key = self._key(att)
        ok = checks12.solve("wire", p, key)["wires"]
        # 1-я попытка: подтяжки на каждый датчик — «верно N из M» + текст, без названия цепи
        many = ok + [["r3.1", "s2.SDA"], ["r3.2", "s2.VCC"]]
        r = self._answer(c, att, {"wires": many})
        self.assertEqual((r["result"], r["errorCode"]), ("partial", "E-WIRE-PULL-MANY"))
        self.assertEqual(r["feedback"]["info"], {"right": 5, "total": 6})
        self.assertIn("одну пару", r["feedback"]["text"])
        # 2-я попытка: со 2-й ступени — где ошибка (название цепи), но не что поставить
        r = self._answer(c, {"id": r["retry"]["attemptId"]}, {"wires": many})
        self.assertEqual(r["feedback"]["info"]["net"], "подтяжка SDA")
        r = self._answer(c, {"id": r["retry"]["attemptId"]}, {"wires": ok})
        self.assertEqual(r["result"], "correct")
        self.assertEqual(r["feedback"]["info"], {"right": 6, "total": 6})

    def test_wire_validation(self):
        c = self.student()
        _, att = self._open(c, 4)
        err = c.call("POST", f"/api/attempts/{att['id']}/answer", {"response": {"wires": [["mcu.TX", "nope.X"]]}, "actions": []})
        self.assertEqual(err[0], 400)
        err = c.call("POST", f"/api/attempts/{att['id']}/answer", {"response": {"wires": [["mcu.TX", "mcu.TX"]]}, "actions": []})
        self.assertEqual(err[0], 400)
        r = self._answer(c, att, {"wires": [["mcu.TX", "s1.TX"], ["mcu.RX", "s1.RX"], ["mcu.3V3", "s1.VCC"], ["mcu.GND", "s1.GND"]]})
        self.assertEqual(r["errorCode"], "E-WIRE-UART-SAME")

    def test_wire_usbc_manual(self):
        c = self.student()
        _, att = self._open(c, 6)
        key = self._key(att)
        ok = checks12.solve("wire", att["payload"], key)["wires"]
        bad = [[w[0].replace("r2", "r3"), w[1]] if w[0].startswith("r2") else w for w in ok]   # 56 кОм вместо 5,1 кОм
        r = self._answer(c, att, {"wires": bad})
        self.assertEqual(r["errorCode"], "E-WIRE-RES-VALUE")
        r = self._answer(c, {"id": r["retry"]["attemptId"]}, {"wires": ok})
        self.assertEqual(r["result"], "correct")

    def test_slider_values_and_codes(self):
        c = self.student()
        _, att = self._open(c, 7)
        p = att["payload"]
        self.assertEqual((p["model"], p["unit"]), ("i2c-pullup", "Ом"))
        self.assertIn(4700.0, p["values"])
        self.assertNotIn("accept", json.dumps(p))
        self.assertEqual(c.call("POST", f"/api/attempts/{att['id']}/answer", {"response": {"value": 4701}, "actions": []})[0], 400)
        r = self._answer(c, att, {"value": 22000.0})
        self.assertEqual(r["errorCode"], "E-I2C-RP-HIGH")
        r = self._answer(c, {"id": r["retry"]["attemptId"]}, {"value": 4700.0})
        self.assertEqual(r["result"], "correct")

    def test_logic_8bit_address_and_partial(self):
        c = self.student()
        _, att = self._open(c, 10)
        p = att["payload"]
        self.assertEqual(len(p["bits"]), 9 + 9 * p["nbytes"])
        self.assertEqual(p["bits"][:7], [1, 0, 0, 1, 0, 0, 0])      # 0x48 старшим вперёд
        r = self._answer(c, att, {"addr": "0x91", "rw": "R", "acks": ["A", "A", "N"]})
        self.assertEqual((r["result"], r["errorCode"]), ("partial", "E-I2C-ADDR-8BIT"))
        self.assertNotIn("field", r["feedback"]["info"])             # 1-я ступень: только «неверно N из M»
        r = self._answer(c, {"id": r["retry"]["attemptId"]}, {"addr": "0x48", "rw": "R", "acks": ["A", "A", "N"]})
        self.assertEqual(r["result"], "correct")

    def test_scope_place_pinpick(self):
        c = self.student()
        _, att = self._open(c, 11)
        p = att["payload"]
        self.assertTrue(all(o["id"].startswith("o") for o in p["causes"] + p["tools"]))   # непрозрачные id
        key = self._key(att)
        r = self._answer(c, att, {"cause": key["cause"], "tool": next(t["id"] for t in p["tools"] if t["id"] != key["tool"])})
        self.assertEqual((r["result"], r["feedback"]["info"]), ("partial", {"right": 1, "total": 2}))
        _, att = self._open(c, 13)
        key = self._key(att)
        resp = checks12.solve("place", att["payload"], key)
        self.assertEqual(self._answer(c, att, resp)["result"], "correct")
        _, att = self._open(c, 14)
        self.assertEqual(sorted(x["id"] for side in att["payload"]["chip"]["sides"].values() for x in side)[:3], ["3V3", "EN", "GND"])
        r = self._answer(c, att, {"pins": ["GPIO9", "GPIO8"]})
        self.assertEqual((r["result"], r["feedback"]["info"]), ("partial", {"found": 2, "total": 3, "extra": 0}))

    def test_teacher_sees_answer_text(self):
        c = self.student()
        _, att = self._open(c, 14)
        self._answer(c, att, {"pins": ["GPIO2"]})
        from server import teacher
        b = self.w.bank()
        t = b.task(att["task"]["key"])
        item = b.item(att["task"]["key"], 0)
        self.assertEqual(teacher.answer_text(b, t, item, {"pins": ["GPIO2", "EN"]}, None), "GPIO2, EN")


class Compile12(unittest.TestCase):
    def comp(self, engine, inst, ans=None):
        errs: list[str] = []
        p, a = e12.compile_instance("k", "i", engine, inst, ans or {}, "w", errs)
        return p, a, errs

    def test_build_errors(self):
        self.assertTrue(self.comp("wire", {"scenario": {"bus": "can", "count": 1}})[2])
        self.assertTrue(self.comp("wire", {"scenario": {"bus": "i2c", "count": 7}})[2])
        self.assertTrue(self.comp("wire", {"devices": [{"id": "a", "kind": "mcu", "pins": [{"id": "1"}]}]}, {"nets": [{"name": "X", "pins": ["a.2"]}]})[2])
        self.assertTrue(self.comp("slider", {"model": "crystal", "params": {}})[2])
        self.assertTrue(self.comp("logic", {"ask": ["addr"]}, {"addr": "0x90", "rw": "W"})[2])   # адрес больше 7 бит
        self.assertTrue(self.comp("pinpick", {"chip": {"left": ["A", "A"]}}, {"correct": ["A"]})[2])
        self.assertTrue(self.comp("place", {"slots": [{"id": "s"}], "items": [{"id": "x", "text": "X"}]}, {"accept": {}})[2])

    def test_scenarios_all_counts_solvable(self):
        for bus in ("i2c", "spi", "uart", "onewire"):
            for n in range(1, 6):
                p, a, errs = self.comp("wire", {"scenario": {"bus": bus, "count": n}})
                self.assertEqual(errs, [], (bus, n))
                r = checks12.check_wire(p, a, checks12.solve("wire", p, a), {})
                self.assertEqual(r["result"], "correct", (bus, n, r))
                self.assertEqual(r["info"]["total"], len(a["nets"]) + len(a["bridges"]))

    def test_feedback_never_reveals(self):
        p, a, _ = self.comp("wire", {"scenario": {"bus": "spi", "count": 2}})
        r = checks12.check_wire(p, a, {"wires": []}, {})
        for lvl in (1, 2, 3):
            text, view = checks12.feedback("wire", r, lvl, None, a, p)
            self.assertNotIn("GPIO", text)                            # какой GPIO под CS — не подсказываем
            self.assertNotIn("mcu.", text)
            self.assertEqual(set(view) - {"right", "total", "net"}, set())
        self.assertNotIn("net", checks12.feedback("wire", r, 1, None, a, p)[1])

    def test_logic_bits_and_default_acks(self):
        p, a, errs = self.comp("logic", {"ask": ["addr", "rw", "acks", "data"]}, {"addr": 0x3C, "rw": "W", "data": [0x00, 0xAF]})
        self.assertEqual(errs, [])
        self.assertEqual(a["acks"], ["A", "A", "A"])                 # запись: приёмник подтверждает каждый байт
        self.assertEqual(p["bits"][:9], [0, 1, 1, 1, 1, 0, 0, 0, 0])  # 0x3C, W, ACK
        self.assertEqual(p["bits"][-9:], [1, 0, 1, 0, 1, 1, 1, 1, 0])  # 0xAF, ACK


if __name__ == "__main__":
    unittest.main()

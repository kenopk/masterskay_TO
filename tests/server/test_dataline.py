"""Раунд B: «линия данных» / SPI (режимы uartbuild), фильтр фото по attrs.type, деление кристаллов (tools/split_dies.py)."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from server import checks, play
from server.core import ApiError
from tools import dataline, pool, split_dies


class DataLine(unittest.TestCase):
    def test_generator_msb_lsb_spi(self):
        errs: list = []
        insts, ans = dataline.expand({"kind": "data-line", "mode": "line", "order": "msb", "bytes": 1, "show": "bin", "count": 50, "seed": "x"}, errs.append)
        self.assertEqual((len(insts), errs), (50, []))
        p = insts[0]["payload"]
        self.assertRegex(p["bytes"][0], r"^[01]{4} [01]{4}$")
        self.assertEqual(ans[0]["bits"], [int(c) for c in p["bytes"][0].replace(" ", "")])
        self.assertNotIn("bits", json.dumps(insts))          # ответ — только в ключе
        self.assertEqual(len({i["id"] for i in insts}), 50)
        insts, ans = dataline.expand({"kind": "data-line", "mode": "line", "order": "lsb", "bytes": 2, "show": "hex", "count": 10}, errs.append)
        b = int(insts[0]["payload"]["bytes"][1], 16)
        self.assertEqual(ans[0]["bits"][8:], [(b >> k) & 1 for k in range(8)])
        insts, _ = dataline.expand({"kind": "data-line", "mode": "spi", "count": 8, "spi": [[0, 0], [1, 1]]}, errs.append)
        self.assertEqual([(i["payload"]["cpol"], i["payload"]["cpha"]) for i in insts[:4]], [(0, 0), (1, 1), (0, 0), (1, 1)])
        self.assertEqual(errs, [])
        dataline.expand({"kind": "data-line", "mode": "xx"}, errs.append)
        dataline.expand({"kind": "data-line", "bytes": 9}, errs.append)
        self.assertEqual(len(errs), 2)

    def test_check_and_validate(self):
        p = {"mode": "line", "n": 1, "order": "msb", "bytes": ["1001 0101"], "show": "bin"}
        a = {"bits": [1, 0, 0, 1, 0, 1, 0, 1]}
        r = lambda bits: checks.check_uartbuild(p, a, {"bits": bits}, {})
        self.assertEqual(r([1, 0, 0, 1, 0, 1, 0, 1])["result"], "correct")
        self.assertEqual(r([1, 0, 1, 0, 1, 0, 0, 1])["errorCode"], "E-LINE-ORDER")
        self.assertEqual(r([0, 1, 1, 0, 1, 0, 1, 0])["errorCode"], "E-LINE-INV")
        x = r([1, 0, 0, 1, 0, 1, 1, 1])
        self.assertEqual((x["result"], x["errorCode"]), ("partial", "E-LINE-BITS"))
        self.assertEqual(r([0, 0, 0, 0, 0, 0, 0, 0])["result"], "wrong")
        self.assertEqual(r([1, 0])["result"], "wrong")
        # обычный кадр UART не сломан
        self.assertEqual(checks.check_uartbuild({"format": "8N1"}, {"byte": 0x41}, {"bits": [0, 1, 0, 0, 0, 0, 0, 1, 0, 1]}, {})["result"], "correct")
        self.assertEqual(play.validate_response("uartbuild", p, {"bits": [0] * 8}), {"bits": [0] * 8})
        with self.assertRaises(ApiError):
            play.validate_response("uartbuild", p, {"bits": [0] * 10})
        with self.assertRaises(ApiError):
            play.validate_response("uartbuild", p, {"bits": [True] * 8})
        self.assertIsNone(dataline.check_key(p, a))
        self.assertIsNotNone(dataline.check_key(p, {"bits": [1, 0]}))


class TypeFilter(unittest.TestCase):
    def test_types_skiptypes(self):
        cpu, mcu, none = {"attrs": {"type": "cpu"}}, {"attrs": {"type": "mcu"}}, {"attrs": {}}
        self.assertFalse(pool.era_skipped(cpu, {"types": ["cpu"]}))
        self.assertTrue(pool.era_skipped(mcu, {"types": ["cpu"]}))
        self.assertTrue(pool.era_skipped(none, {"types": ["cpu"]}))
        self.assertTrue(pool.era_skipped(cpu, {"skipTypes": ["cpu"]}))
        self.assertFalse(pool.era_skipped(mcu, {"skipTypes": ["cpu"]}))
        self.assertTrue(pool.era_skipped({"attrs": {"era": "retro"}}, {"skipEra": ["retro"]}))
        self.assertTrue(pool.type_skipped(mcu, {"types": ["cpu"]}))
        self.assertFalse(pool.type_skipped({"attrs": {"era": "retro"}}, {"skipEra": ["retro"]}))


class SplitDies(unittest.TestCase):
    def test_split_moves_and_remaps(self):
        tmp = Path(tempfile.mkdtemp(prefix="ksik-split-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        ch = tmp / "chapter-1"
        ch.mkdir()
        w = lambda n, d: (ch / n).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        w("wo-1.1.json", {"id": "wo-1.1", "tasks": [
            {"id": "t1", "no": 1, "pool": {"base": "die"}}, {"id": "t4", "no": 2},
            {"id": "s", "no": 3, "series": {"base": "die", "asks": []}},
            {"id": "c", "no": 4, "pool": {"base": "die", "compare": True}},
            {"id": "a", "no": 5, "pool": {"asks": [{"base": "die"}]}}]})
        w("wo-1.1.answers.json", {"answers": {"t1": {"x": 1}, "t4": {}}})
        w("wo-1.9.json", {"id": "wo-1.9", "tasks": [{"id": "q", "no": 1}, {"id": "m", "no": 2, "mandatory": True}]})
        w("wo-1.9.answers.json", {"answers": {}})
        w("wo-1.10.json", {"id": "wo-1.10", "tasks": [{"id": "z", "no": 1}]})
        w("wo-1.10.answers.json", {"answers": {}})
        w("attestation.json", {"tasks": ["wo-1.1/t1", "wo-1.1/t4"]})
        w("oral.json", {"q": [{"task": "ch1/wo-1.1/t1"}]})
        old = split_dies.CH1
        split_dies.CH1 = ch
        self.addCleanup(setattr, split_dies, "CH1", old)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(split_dies.main(), 0)
        r = lambda n: json.loads((ch / n).read_text(encoding="utf-8"))
        self.assertEqual([t["id"] for t in r("wo-1.1.json")["tasks"]], ["t4"])
        w19 = r("wo-1.9.json")["tasks"]
        self.assertEqual([t["id"] for t in w19], ["q", "cpu-t1", "cpu-s", "cpu-a", "m"])     # перед обязательными, без «сравни»
        self.assertEqual([t["no"] for t in w19], [1, 2, 3, 4, 5])
        self.assertEqual(w19[1]["pool"]["types"], ["cpu"])
        self.assertEqual(w19[2]["series"]["types"], ["cpu"])
        w110 = {t["id"]: t for t in r("wo-1.10.json")["tasks"]}
        self.assertEqual(set(w110), {"z", "chip-t1", "chip-s", "chip-c", "chip-a"})
        self.assertEqual(w110["chip-c"]["pool"]["skipTypes"], ["cpu"])
        self.assertEqual(r("wo-1.10.answers.json")["answers"]["chip-t1"], {"x": 1})
        self.assertEqual(r("attestation.json")["tasks"], ["wo-1.10/chip-t1", "wo-1.1/t4"])
        self.assertEqual(r("oral.json")["q"][0]["task"], "ch1/wo-1.10/chip-t1")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(split_dies.main(), 0)          # повторный запуск ничего не ломает
        self.assertEqual(len(r("wo-1.9.json")["tasks"]), 5)

"""Сборка банка из content/ и загрузка в SQLite; варианты и отсутствие ответов в публичной части."""
import json
import tempfile
import unittest
from pathlib import Path

from server import db
from server.manage import load_bank
from tools.build_bank import H, Build, main as build_main

ROOT = Path(__file__).resolve().parent.parent.parent
FX = json.loads((ROOT / "tests" / "fixtures" / "hash-cases.json").read_text(encoding="utf-8"))


class Bank(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "bank"
        assert build_main(["--content", str(ROOT / "content"), "--out", str(cls.out)]) == 0
        cls.pub = json.loads((cls.out / "bank.public.json").read_text(encoding="utf-8"))
        cls.ans = json.loads((cls.out / "bank.answers.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_hash_matches_fixture(self):
        for c in FX["cases"]:
            self.assertEqual(H(c["s"]), c["H"], c["s"])

    def test_content_has_no_errors(self):
        b = Build(ROOT / "content")
        b.run()
        self.assertEqual(b.errors, [])

    def test_variant_map(self):
        for key, t in self.pub["tasks"].items():
            self.assertEqual(len(t["variantMap"]), 100, key)
            self.assertTrue(all(0 <= i < len(t["instances"]) for i in t["variantMap"]), key)
            self.assertEqual(len(self.ans["answers"][key]), len(t["instances"]), key)

    def test_public_has_no_answers_or_find_zones(self):
        text = (self.out / "bank.public.json").read_text(encoding="utf-8")
        for word in ('"targets"', '"accept"', '"correct"', '"pairs":{"o', '"byte"', '"facts"', '"zones":{'):
            self.assertNotIn(word, text)
        for key, t in self.pub["tasks"].items():
            if t["engine"] == "find":
                for inst in t["instances"]:
                    self.assertEqual(set(inst["payload"]), {"mode"}, key)

    def test_option_ids_are_opaque(self):
        q = self.pub["tasks"]["ch1/endless/q1"]["instances"][0]["payload"]["options"]
        self.assertTrue(all(o["id"].startswith("o") and len(o["id"]) == 7 for o in q))
        self.assertNotIn("lga1700", {o["id"] for o in q})

    def test_uart_generator(self):
        t = self.pub["tasks"]["ch1/wo-1.2/t2"]
        i = next(n for n, inst in enumerate(t["instances"]) if inst["id"] == "b41")
        self.assertEqual(t["instances"][i]["payload"]["bits"], [1, 0, 0, 0, 0, 0, 1, 0])
        self.assertEqual(self.ans["answers"]["ch1/wo-1.2/t2"][i]["byte"], 0x41)

    def test_load_into_sqlite(self):
        con = db.connect(":memory:")
        db.migrate(con)
        self.assertEqual(load_bank(con, self.out), self.pub["bankVersion"])
        self.assertEqual(db.current_bank(con), self.pub["bankVersion"])
        n = con.execute("SELECT COUNT(*) FROM variant_map").fetchone()[0]
        self.assertEqual(n, 100 * len(self.pub["tasks"]))
        load_bank(con, self.out)  # повторная загрузка той же версии — без ошибок и дублей
        self.assertEqual(con.execute("SELECT COUNT(*) FROM bank_version").fetchone()[0], 1)

    def test_live_bank_answers_pass_server_validation(self):
        """Каждый экземпляр живого банка: верный ответ проходит валидацию формы сервера и checks → correct."""
        from server.checks import check
        from server.play import validate_response
        zones = self.ans["zones"]
        for key, t in self.pub["tasks"].items():
            for i, inst in enumerate(t["instances"]):
                a, p, e = self.ans["answers"][key][i], inst["payload"], t["engine"]
                if e == "find":
                    zs = {z["id"]: z for z in zones[inst["photo"]]}
                    tg = a["targets"][:1] if p["mode"] == "single" else a["targets"]
                    resp = {"marks": [{"x": sum(q[0] for q in zs[z]["poly"]) / len(zs[z]["poly"]),
                                       "y": sum(q[1] for q in zs[z]["poly"]) / len(zs[z]["poly"])} for z in tg]}
                elif e == "label":
                    resp = {"assign": {z: v[0] for z, v in a["accept"].items()}}
                elif e == "diag":
                    resp = {"cause": a["cause"], "action": a["action"]}
                elif e == "choice":
                    resp = {"selected": a["correct"]}
                elif e == "match":
                    resp = {"pairs": a["pairs"]}
                elif e == "uart":
                    resp = {"value": f"{a['byte']:08b}" if p.get("ask") == "bin" else hex(a["byte"])}
                elif e == "uartbuild":
                    resp = {"bits": [0] + [(a["byte"] >> k) & 1 for k in range(8)] + [1]}
                elif e == "order":
                    resp = {"order": a["order"]}
                elif e == "series":
                    marks = []
                    for st, ps in zip(a["steps"], p["steps"]):
                        zs = {z["id"]: z for z in zones[p["photos"][ps["photo"]]]}
                        poly = zs[st["targets"][0]]["poly"]
                        marks.append({"x": sum(q[0] for q in poly) / len(poly), "y": sum(q[1] for q in poly) / len(poly)})
                    resp = {"marks": marks}
                else:
                    resp = {"value": str(a["number"]["value"]) if "number" in a else
                            (hex(a["hex"]) if "hex" in a else a["text"][0])}
                ph = self.pub["photos"].get(inst.get("photo") or "", {"width": 1, "height": 1})
                ctx = {"zones": zones.get(inst.get("photo") or "", []), "width": ph["width"], "height": ph["height"],
                       "inspected": a.get("mustInspect", []) + [f"@{z['id']}" for z in a.get("faultZones") or []]}
                if inst.get("photos"):
                    ctx["photos"] = {pid: {"zones": zones.get(pid, []), "width": self.pub["photos"][pid]["width"],
                                           "height": self.pub["photos"][pid]["height"]} for pid in inst["photos"]}
                r = check(e, p, a, validate_response(e, p, resp), ctx)
                self.assertEqual(r["result"], "correct", f"{key}#{inst.get('id')}")


if __name__ == "__main__":
    unittest.main()

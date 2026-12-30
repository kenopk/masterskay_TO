"""Сборка банка из content/ и загрузка в SQLite; варианты и отсутствие ответов в публичной части."""
import json
import tempfile
import unittest
from pathlib import Path

from server import checks12, db  # checks12 — раунд B 30.12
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

    def test_series_distinct_photos_and_boards(self):
        """Правка 30.12: в каждом экземпляре каждой серии — N разных фото, N разных плат (attrs.family/model), вопрос на каждом фото."""
        from tools.series import model_key
        reg = json.loads((ROOT / "content" / "media" / "photos.json").read_text(encoding="utf-8"))["photos"]
        n = 0
        for key, t in self.pub["tasks"].items():
            if t["engine"] != "series":
                continue
            for inst in t["instances"]:
                ps = inst["payload"]["photos"]
                self.assertEqual(len(set(ps)), len(ps), f"{key}#{inst['id']}")
                self.assertEqual(len({model_key(p, reg[p]) for p in ps}), len(ps), f"{key}#{inst['id']}")
                self.assertEqual({s["photo"] for s in inst["payload"]["steps"]}, set(range(len(ps))), f"{key}#{inst['id']}")
                n += 1
        self.assertGreater(n, 0)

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
        # правка 30.12 (§23.1): задание прежней wo-1.2/t2 — на своём месте после слияния работ (карта chapter.merge)
        ch1 = next(c for c in self.pub["chapters"] if c["id"] == "ch1")
        key = (ch1.get("merge") or {}).get("tasks", {}).get("ch1/wo-1.2/t2", "ch1/wo-1.2/t2")
        t = self.pub["tasks"][key]
        i = next(n for n, inst in enumerate(t["instances"]) if inst["id"] == "b41")
        self.assertEqual(t["instances"][i]["payload"]["bits"], [1, 0, 0, 0, 0, 0, 1, 0])
        self.assertEqual(self.ans["answers"][key][i]["byte"], 0x41)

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
                elif e == "uartbuild" and p.get("mode") in ("line", "spi"):     # раунд B: «линия данных» / SPI
                    resp = {"bits": list(a["bits"])}
                elif e == "uartbuild":
                    resp = {"bits": [0] + [(a["byte"] >> k) & 1 for k in range(8)] + [1]}
                elif e == "order":
                    resp = {"order": a["order"]}
                elif e == "pinout":   # §16: скрепка — PS_ON# + COM; расставь — первая допустимая подпись у каждого контакта
                    if a["mode"] == "short":
                        sig = a["signals"]
                        ps = next(n for n, v in sig.items() if a["kinds"].get(v) == "pson")
                        gnd = next(n for n, v in sig.items() if a["kinds"].get(v) == "ground")
                        resp = {"pins": [int(ps), int(gnd)]}
                    else:
                        resp = {"assign": {n: v[0] for n, v in a["accept"].items()}}
                elif e in checks12.ENGINES:   # раунд B 30.12: движки работы 1.2 — верный ответ по ключу
                    resp = checks12.solve(e, p, a)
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

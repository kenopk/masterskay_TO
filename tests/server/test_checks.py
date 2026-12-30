"""Общие случаи проверки ответов (те же гоняет tests/web/check.test.ts)."""
import json
import unittest
from pathlib import Path

from server.checks import check

FX = json.loads((Path(__file__).resolve().parent.parent / "fixtures" / "check-cases.json").read_text(encoding="utf-8"))


class CheckCases(unittest.TestCase):
    def test_cases(self):
        for c in FX["cases"]:
            with self.subTest(c["name"]):
                ctx = {**(FX["ctxPhoto"] if c.get("photo") else {}), "inspected": c.get("inspected", [])}
                if c.get("photos"):
                    ctx["photos"] = {"p1": FX["ctxPhoto"], "p2": FX["ctxPhoto"]}
                r = check(c["engine"], c["payload"], c["answer"], c["response"], ctx)
                self.assertEqual(r["result"], c["expect"]["result"])
                self.assertEqual(r["errorCode"], c["expect"]["errorCode"])
                self.assertEqual(r["score"], c["expect"]["score"])
                if "marks" in c["expect"]:
                    self.assertEqual([m["zoneId"] for m in r["marks"]], c["expect"]["marks"])
                for k, v in (c["expect"].get("pinout") or {}).items():   # распиновка: result/pins или right/total/wrong
                    self.assertEqual(r["pinout"][k], v, k)
                for k, v in (c["expect"].get("info") or {}).items():     # движки 1.2 (§20): right/total/bad/first/slot/found/extra
                    self.assertEqual(r["info"][k], v, k)


if __name__ == "__main__":
    unittest.main()

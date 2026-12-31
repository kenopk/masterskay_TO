"""Правка заказчика 31.12.2026 (CONTRACT §27): за прохождение выдаётся perRun заданий из базы (по умолчанию 100).

Мини-банк: фикстура + wo-1.4 из 4 обычных и 2 обязательных вопросов (как test_mandatory), bank.json → tasksPerRun = 4:
в прохождение идут оба обязательных и 2 обычных; повторное прохождение — сначала обычные, которых студент не видел."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from server import pick
from tests.server import helpers
from tests.server.test_api import Base
from tests.server.test_mandatory import Mandatory, mand_content
from tools.build_bank import main as build_main

FX = Path(__file__).resolve().parent.parent / "fixtures"


def pick_bank(per_run: int = 4) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="ksik-pick-"))
    content = mand_content(tmp)
    bj = json.loads((content / "bank.json").read_text(encoding="utf-8"))
    bj["tasksPerRun"] = per_run
    (content / "bank.json").write_text(json.dumps(bj, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        assert build_main(["--content", str(content), "--out", str(tmp / "bank")]) == 0
    return tmp / "bank"


class PickPure(unittest.TestCase):
    def test_golden_cases(self):
        for c in json.loads((FX / "pick-cases.json").read_text(encoding="utf-8")):
            out = pick.pick(c["keys"], c["meta"], c["n"], c["seed"], set(c["seen"]), set(c["stale"]))
            self.assertEqual(out, c["expect"], c["title"])

    def test_rules(self):
        for c in json.loads((FX / "pick-cases.json").read_text(encoding="utf-8")):
            out, meta, keys = c["expect"], c["meta"], c["keys"]
            self.assertEqual(len(out), min(c["n"], len(keys)), c["title"])
            self.assertEqual(out, [k for k in keys if k in set(out)], "порядок базы")
            mand = [k for k in keys if meta[k]["mandatory"]]
            self.assertTrue(set(mand) <= set(out), "все обязательные")
            if len(keys) > c["n"]:
                inter = sum(1 for k in out if pick.is_interactive(meta[k]["engine"]))
                room = c["n"] - len(mand)
                self.assertGreaterEqual(inter, min(room, -(-70 * c["n"] // 100)), c["title"])
                # сначала невиденные
                seen = set(c["seen"])
                if seen:
                    unseen_left = [k for k in keys if k not in seen and k not in out and not meta[k]["mandatory"]]
                    seen_in = [k for k in out if k in seen and not meta[k]["mandatory"]]
                    if seen_in:
                        # невиденные того же класса (интерактив/текст) не остались за бортом
                        cls = {pick.is_interactive(meta[k]["engine"]) for k in seen_in}
                        self.assertFalse([k for k in unseen_left if pick.is_interactive(meta[k]["engine"]) in cls], c["title"])

    def test_topics_spread(self):
        c = next(x for x in json.loads((FX / "pick-cases.json").read_text(encoding="utf-8")) if x["title"].startswith("340"))
        m = c["meta"]
        inter = [k for k in c["keys"] if not m[k]["mandatory"] and pick.is_interactive(m[k]["engine"])]
        topics_all = {pick.topic_of(m[k]) for k in inter}
        topics_out = {pick.topic_of(m[k]) for k in c["expect"] if k in set(inter)}
        self.assertLess(len(topics_all), 70)
        self.assertEqual(topics_out, topics_all, "каждый участок лекции с интерактивными заданиями попал в выборку")

    def test_different_seed_different_pick(self):
        c = next(x for x in json.loads((FX / "pick-cases.json").read_text(encoding="utf-8")) if x["title"].startswith("281"))
        a = pick.pick(c["keys"], c["meta"], 100, "pick|1|wo|1|0")
        b = pick.pick(c["keys"], c["meta"], 100, "pick|2|wo|1|0")
        self.assertNotEqual(a, b)
        self.assertEqual(a, pick.pick(c["keys"], c["meta"], 100, "pick|1|wo|1|0"), "детерминированно")


class PickRun(Base):
    WO = "wo-1.4"
    play = Mandatory.play
    card = Mandatory.card

    @classmethod
    def setUpClass(cls):
        cls._old = helpers._BANK_DIR
        helpers._BANK_DIR = pick_bank(4)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(helpers._BANK_DIR.parent, ignore_errors=True)
        helpers._BANK_DIR = cls._old

    def keys_of(self, run_id: int) -> list[str]:
        return [r[0] for r in self.w.q("SELECT task_key FROM queue WHERE run_id = ? AND is_return = 0 ORDER BY pos", run_id)]

    def test_run_gets_per_run_tasks_and_retake_prefers_unseen(self):
        c = self.student()
        card = self.card(c)
        self.assertEqual((card["taskCount"], card["bankCount"], card["total"]), (4, 6, 4))
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertEqual(len(run["slots"]), 4)
        k1 = self.keys_of(run["id"])
        self.assertEqual([k.rsplit("/", 1)[1] for k in k1 if "/m" in k], ["m1", "m2"])
        self.assertEqual([s["no"] for s in run["slots"] if s.get("mandatory")], [3, 4], "обязательные в конце, как в базе")
        regular1 = [k for k in k1 if "/q" in k]
        self.assertEqual(len(regular1), 2)
        # одна ошибка на обычном → 50 % с первой попытки от выданных (2 обычных), не зачтена → «Пройти заново»
        st = self.play(c, {regular1[0].rsplit("/", 1)[1]: 1})
        self.assertEqual((st["status"], st["firstTryPct"], st["correct"], st["total"] - st["returns"]), ("closed", 50, 4, 4))
        card = self.card(c)
        self.assertEqual((card["total"], card["correct"]), (4, 4))
        self.assertTrue(card["retake"]["available"])
        prof = self.s_ok(c, "GET", "/api/me/profile")
        prof = prof.get("profile", prof)
        wo = next(w for ch in prof["chapters"] for w in ch["workOrders"] if w["id"] == self.WO)
        self.assertEqual(([t["no"] for t in wo["tasks"]], wo["total"]), ([1, 2, 3, 4], 4))
        run2 = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/retake", {})["run"]
        k2 = self.keys_of(run2["id"])
        regular2 = [k for k in k2 if "/q" in k]
        self.assertEqual(len(k2), 4)
        self.assertFalse(set(regular1) & set(regular2), "повторное прохождение — сначала невиденные задания")
        # кабинет: ячейка работы — из выданных 4
        t = self.teacher()
        tab = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")
        self.assertEqual(tab["rows"][0]["cells"][self.WO]["total"], 4)

    def test_legacy_run_untouched_is_repicked_started_is_kept(self):
        c = self.student()
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        b = self.w.bank()
        allk = b.wo[self.WO]["tasks"]

        def make_legacy(rid: int) -> None:   # прохождение «как до §27»: вся база (6 заданий)
            have = self.keys_of(rid)
            pos = self.w.q("SELECT MAX(pos) FROM queue WHERE run_id = ?", rid)[0][0]
            for i, k in enumerate([k for k in allk if k not in have]):
                self.w.con.execute("INSERT INTO queue(run_id, pos, task_key, variant, is_return) VALUES (?, ?, ?, 1, 0)",
                                   (rid, pos + 1 + i, k))
            self.w.con.commit()

        make_legacy(run["id"])
        self.assertEqual(len(self.s_ok(c, "GET", f"/api/runs/{run['id']}")["run"]["slots"]), 6)
        run_b = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertNotEqual(run_b["id"], run["id"], "не начатое старое прохождение заменено")
        self.assertEqual(len(run_b["slots"]), 4)
        self.assertEqual(self.w.q("SELECT archived FROM run WHERE id = ?", run["id"])[0][0], 1, "старое — в архиве, не удалено")
        # начатое (есть ответ) — доводится как есть
        nx = self.s_ok(c, "POST", f"/api/runs/{run_b['id']}/next", {})
        aid = nx["attempt"]["id"]
        self.s_ok(c, "POST", f"/api/attempts/{aid}/answer", {"response": self.w.correct_response(aid), "actions": []})
        make_legacy(run_b["id"])
        run_c = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertEqual((run_c["id"], len(run_c["slots"])), (run_b["id"], 6))


if __name__ == "__main__":
    unittest.main()

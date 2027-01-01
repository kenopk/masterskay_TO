"""Решение заказчика 01.01.2027 (CONTRACT §29): выдача по корзинам — в 1.1 за прохождение 30 устных, 30 с кристаллами
процессора и видеокарты, 20 с кристаллами чипа МК, 20 с фото МК. У работы — buckets (id → число, сумма = perRun),
у задания — bucket; иначе — прежнее 70/30 (§28). Перемешивание и обязательный ответ на вопросы — как §28.

Чистая часть — общие случаи tests/fixtures/bucket-cases.json (= web/src/core/pick.ts); API — мини-банк
tests/fixtures/make_bucket_content.py (wo-1.4: корзины x = 2 и y = 2, tasksPerRun = 4)."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from server import pick
from tests.fixtures.make_bucket_content import OF, bucket_content
from tests.server import helpers
from tests.server.test_api import Base
from tests.server import test_mandatory as tm   # модулем: иначе unittest повторно гоняет тесты Mandatory
from tools.build_bank import main as build_main

FX = Path(__file__).resolve().parent.parent / "fixtures"


def cases() -> list[dict]:
    return json.loads((FX / "bucket-cases.json").read_text(encoding="utf-8"))


def build(content: Path, out: Path) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = build_main(["--content", str(content), "--out", str(out)])
    return rc, buf.getvalue()


class BucketsPure(unittest.TestCase):
    def test_golden(self):
        for c in cases():
            info: dict = {}
            out = pick.pick(c["keys"], c["meta"], c["n"], c["seed"], set(c["seen"]), set(c["stale"]), keep=c["keep"],
                            buckets=c["buckets"], info=info, kinds=c["kinds"])
            self.assertEqual(out, c["expect"], c["title"])
            self.assertEqual(info, c["info"], c["title"])
            self.assertEqual(pick.mix(out, c["meta"], c["seed"], head=c["keep"]), c["mixed"], c["title"])
            self.assertEqual(pick.bucket_caps(c["keys"], c["meta"], c["n"], c["buckets"]), c["caps"], c["title"])
            for o in c["off"]:
                self.assertEqual(pick.off_buckets(o["run"], c["keys"], c["meta"], c["n"], c["buckets"], set(o["touched"])),
                                 o["expect"], f"{c['title']}: {o['what']}")

    def test_rules(self):
        for c in cases():
            out, meta = c["expect"], c["meta"]
            self.assertEqual(len(out), 100, c["title"])
            cnt = {b: sum(1 for k in out if meta[k]["bucket"] == b) for b in c["buckets"]}
            have = {b: sum(1 for k in c["keys"] if meta[k]["bucket"] == b) for b in c["buckets"]}
            self.assertTrue(all(meta[k]["mandatory"] is False or k in out for k in c["keys"]), "все обязательные")
            self.assertTrue(set(c["keep"]) <= set(out), "оставленные при переводе — в прохождении")
            if not c["keep"] and not c["info"]["short"]:
                self.assertEqual(cnt, c["buckets"], f"{c['title']}: ровно числа корзин")
            for b, q in c["buckets"].items():
                if have[b] < q:   # нехватка: вся корзина выдана, недостающее — из других
                    self.assertEqual(cnt[b], have[b], c["title"])
                    self.assertEqual(c["info"]["short"][b], q - have[b])
            self.assertEqual(c["mixed"][:len(c["keep"])], c["keep"], "оставленные — первыми")
            self.assertEqual(sorted(c["mixed"]), sorted(out))
            if not c["keep"]:
                self.assertLessEqual(pick.longest_run(c["mixed"], meta), 4, "вперемешку (§28)")
            # выдано по корзинам — не переводится; по 70/30 до §29 (ничего не начато) — переводится, кроме нехватки
            self.assertFalse(c["off"][0]["expect"], c["title"])
            self.assertFalse(c["off"][2]["expect"], "всё начато — объясняется оставленными")

    def test_shortage_same_kind(self):
        c = next(x for x in cases() if "кристаллов МК 12" in x["title"])
        extra = [k for k in c["expect"] if c["meta"][k]["bucket"] != "die-mcu"]
        inter = [k for k in extra if pick.is_interactive(c["meta"][k]["engine"])]
        self.assertEqual(c["info"]["borrowed"], {"die-mcu": 8})
        # добор — интерактивными: интерактивных не меньше, чем без нехватки (20 МК-кристаллов интерактивны почти все)
        base = next(x for x in cases() if x["title"].startswith("1.1"))
        self.assertGreaterEqual(len(inter) + 12, sum(1 for k in base["expect"] if pick.is_interactive(base["meta"][k]["engine"])) - 12)
        self.assertEqual(c["info"]["buckets"]["oral"], 30, "текстовая корзина не тронута")

    def test_kinds_override(self):
        c = next(x for x in cases() if x["kinds"])
        extra = [k for k in c["expect"] if c["meta"][k]["bucket"] != "oral"]
        self.assertEqual(c["info"]["borrowed"], {"oral": 6})
        # добор за устные — текстовыми (choice/input из других корзин), хотя в oral больше «соедини»/«по порядку»
        self.assertTrue(pick.bucket_kinds(c["keys"], c["meta"], c["buckets"])["oral"], "по большинству — интерактивная")
        self.assertFalse(pick.bucket_kinds(c["keys"], c["meta"], c["buckets"], c["kinds"])["oral"])
        plain = pick.pick(c["keys"], c["meta"], 100, c["seed"], buckets=c["buckets"])
        txt = lambda ks: sum(1 for k in ks if not pick.is_interactive(c["meta"][k]["engine"]))
        self.assertEqual(txt(c["expect"]) - txt(plain), 6, "6 доборных — текстовые, без типа были бы интерактивные")

    def test_legacy_70_30_run_is_off(self):
        self.assertTrue(any(o["expect"] for c in cases() for o in c["off"] if o["what"].startswith("выдано по 70/30 (до")))

    def test_no_buckets_is_70_30(self):
        c = cases()[0]
        self.assertEqual(pick.pick(c["keys"], c["meta"], 100, c["seed"], buckets=None),
                         pick.pick(c["keys"], c["meta"], 100, c["seed"]))
        self.assertFalse(pick.off_buckets(c["expect"], c["keys"], c["meta"], 100, None, set()))


class BucketsBuild(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ksik-bk-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_bank_has_buckets(self):
        rc, _ = build(bucket_content(self.tmp), self.tmp / "bank")
        self.assertEqual(rc, 0)
        b = json.loads((self.tmp / "bank" / "bank.public.json").read_text(encoding="utf-8"))
        wo = next(w for ch in b["chapters"] for w in ch["workOrders"] if w["id"] == "wo-1.4")
        self.assertEqual((wo["buckets"], wo["bucketTitles"]["x"], wo["perRun"]), ({"x": 2, "y": 2}, "Корзина X", 4))
        self.assertEqual({k.rsplit("/", 1)[1]: b["tasks"][k]["bucket"] for k in wo["tasks"]}, OF)

    def test_errors(self):
        for i, (bk, of, msg) in enumerate([
            ({"x": 2, "y": 3}, None, "сумма 5 ≠ perRun 4"),
            (None, {**OF, "q2": ""}, "bucket = None"),
            (None, {**OF, "q2": "z"}, "bucket = 'z'"),
            ({"X": 4}, None, "латиница"),
        ]):
            tmp = self.tmp / str(i)
            of2 = {k: v for k, v in (of or OF).items() if v}
            rc, out = build(bucket_content(tmp, bk, of2), tmp / "bank")
            self.assertNotEqual(rc, 0, msg)
            self.assertIn(msg, out)

    def test_short_bucket_is_warning(self):
        rc, out = build(bucket_content(self.tmp, {"x": 4, "y": 0}), self.tmp / "bank")
        self.assertEqual(rc, 0)
        self.assertIn("корзина x: заданий 3 < 4", out)


class BucketsRun(Base):
    WO = "wo-1.4"
    play = tm.Mandatory.play
    card = tm.Mandatory.card

    @classmethod
    def setUpClass(cls):
        cls._old = helpers._BANK_DIR
        tmp = Path(tempfile.mkdtemp(prefix="ksik-bkr-"))
        rc, out = build(bucket_content(tmp), tmp / "bank")
        assert rc == 0, out
        helpers._BANK_DIR = tmp / "bank"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(helpers._BANK_DIR.parent, ignore_errors=True)
        helpers._BANK_DIR = cls._old

    def keys_of(self, run_id: int) -> list[str]:
        return [r[0] for r in self.w.q("SELECT task_key FROM queue WHERE run_id = ? AND is_return = 0 ORDER BY pos", run_id)]

    def per_bucket(self, keys: list[str]) -> dict[str, int]:
        out = {"x": 0, "y": 0}
        for k in keys:
            out[OF[k.rsplit("/", 1)[1]]] += 1
        return out

    def set_queue(self, rid: int, ids: list[str]) -> None:
        allk = {k.rsplit("/", 1)[1]: k for k in self.w.bank().wo[self.WO]["tasks"]}
        self.w.con.execute("DELETE FROM queue WHERE run_id = ?", (rid,))
        self.w.con.executemany("INSERT INTO queue(run_id, pos, task_key, variant, is_return) VALUES (?, ?, ?, 1, 0)",
                               [(rid, i, allk[t]) for i, t in enumerate(ids)])
        self.w.con.commit()

    def test_new_run_by_buckets_and_retake(self):
        c = self.student()
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        k1 = self.keys_of(run["id"])
        self.assertEqual(self.per_bucket(k1), {"x": 2, "y": 2})
        self.assertEqual(sorted(k.rsplit("/", 1)[1] for k in k1 if "/m" in k), ["m1", "m2"], "обязательные — в своих корзинах")
        self.assertEqual(self.card(c)["total"], 4)
        self.assertEqual(self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]["id"], run["id"], "повторный вход — то же")
        self.assertEqual(self.keys_of(run["id"]), k1)
        self.play(c, {[k for k in k1 if "/q" in k][0].rsplit("/", 1)[1]: 1})   # одна ошибка — < 80 %, «Пройти заново»
        run2 = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/retake", {})["run"]
        k2 = self.keys_of(run2["id"])
        self.assertEqual(self.per_bucket(k2), {"x": 2, "y": 2})
        self.assertFalse({k for k in k1 if "/q" in k} & {k for k in k2 if "/q" in k}, "повторное — невиденные")

    def test_untouched_70_30_run_is_repicked(self):
        c = self.student()
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.set_queue(run["id"], ["q1", "q2", "m1", "m2"])   # как выдавалось до §29: x = 3, y = 1
        self.s_ok(c, "GET", "/api/chapters")   # §28: не начатое — в архив уже на списке глав
        self.assertEqual(self.w.q("SELECT archived FROM run WHERE id = ?", run["id"])[0][0], 1)
        run_b = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertNotEqual(run_b["id"], run["id"])
        self.assertEqual(self.per_bucket(self.keys_of(run_b["id"])), {"x": 2, "y": 2})

    def test_started_70_30_run_fits_keeps_answers(self):
        c = self.student()
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        rid = run["id"]
        self.set_queue(rid, ["q1", "q2", "m1", "m2"])
        a = self.s_ok(c, "POST", f"/api/runs/{rid}/open", {"no": 2})["attempt"]   # q2 — отвечено
        self.s_ok(c, "POST", f"/api/attempts/{a['id']}/answer", {"response": self.w.correct_response(a["id"]), "actions": []})
        run2 = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertEqual(run2["id"], rid, "то же прохождение")
        keys = self.keys_of(rid)
        self.assertEqual(keys[0].rsplit("/", 1)[1], "q2", "отвеченное — первым")
        self.assertEqual(run2["slots"][0]["status"], "solved")
        self.assertEqual(self.per_bucket(keys), {"x": 2, "y": 2})
        self.assertEqual(len(self.w.q("SELECT id FROM audit_log WHERE action = 'run_fit'")), 1)
        self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})
        self.s_ok(c, "GET", "/api/chapters")
        self.assertEqual(self.keys_of(rid), keys, "повторный вход — без изменений")
        self.assertEqual(len(self.w.q("SELECT id FROM audit_log WHERE action = 'run_fit'")), 1, "второй раз не переводится")

    def test_answered_over_bucket_is_kept_and_stable(self):
        c = self.student()
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        rid = run["id"]
        self.set_queue(rid, ["q1", "q2", "m1", "m2"])
        for no in (1, 2):   # q1 и q2 отвечены — в x их уже 3 с обязательным m1
            a = self.s_ok(c, "POST", f"/api/runs/{rid}/open", {"no": no})["attempt"]
            self.s_ok(c, "POST", f"/api/attempts/{a['id']}/answer", {"response": self.w.correct_response(a["id"]), "actions": []})
        self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})
        self.assertEqual([k.rsplit("/", 1)[1] for k in self.keys_of(rid)], ["q1", "q2", "m1", "m2"], "объясняется отвеченными — не трогается")
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM audit_log WHERE action = 'run_fit'")[0][0], 0)


if __name__ == "__main__":
    unittest.main()

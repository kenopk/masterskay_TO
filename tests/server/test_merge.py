"""Правка 30.12 (structure-round п. 1, 4, 5; CONTRACT §23): глава из двух работ — слияние работ и миграция прогресса,
предмет в цифре шапки главы (headerPhoto), проверки карты переноса в build_bank. Мини-банк: tests/fixtures/content (до)
и tests/fixtures/make_merged_content.py (после: wo-1.3 влита в wo-1.2, moved.json, headerPhoto)."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from server import bank as bankmod
from server import merge as mergemod
from server.manage import load_bank
from tests.fixtures.make_merged_content import MERGE_ID, make
from tests.server.helpers import login
from tests.server.test_api import Base
from tools.build_bank import Build, main as build_main


def build(content: Path, out: Path) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = build_main(["--content", str(content), "--out", str(out)])
    return rc, buf.getvalue()


class Merge(Base):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ksik-merge-"))
        rc, log = build(make(cls.tmp / "content", header=True), cls.tmp / "bank")
        assert rc == 0, log

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _load_new(self):
        with contextlib.redirect_stdout(io.StringIO()):
            load_bank(self.w.con, self.tmp / "bank")

    def test_merge_archives_old_runs_and_keeps_login(self):
        c = self.student()
        self.play_wo(c, "wo-1.3")                         # закрыта без ошибок — зачтена на 80 %
        self.play_wo(c, "wo-1.1")                         # не участвует в слиянии — остаётся как была
        run12 = self.s_ok(c, "POST", "/api/work-orders/wo-1.2/run", {})["run"]   # начата
        nx = self.s_ok(c, "POST", f"/api/runs/{run12['id']}/next", {})
        self.s_ok(c, "POST", f"/api/attempts/{nx['attempt']['id']}/answer",
                  {"response": self.w.wrong_response(nx["attempt"]["id"]), "actions": []})
        uid = self.w.q("SELECT id FROM user WHERE login = 'ivanov'")[0][0]
        before = {r["work_order_id"]: r["status"] for r in self.w.q("SELECT * FROM progress WHERE user_id = ?", uid)}
        self.assertEqual(before, {"wo-1.1": "closed", "wo-1.2": "in_progress", "wo-1.3": "closed"})

        self._load_new()
        # прохождения wo-1.3 и wo-1.2 — в архиве (не удалены), wo-1.1 — как была
        runs = {r["work_order_id"]: r["archived"] for r in self.w.q("SELECT * FROM run WHERE user_id = ? AND mode = 'train'", uid)}
        self.assertEqual(runs, {"wo-1.1": 0, "wo-1.2": 1, "wo-1.3": 1})
        self.assertGreater(self.w.q("SELECT COUNT(*) FROM attempt WHERE user_id = ?", uid)[0][0], 0)
        after = {r["work_order_id"]: r["status"] for r in self.w.q("SELECT * FROM progress WHERE user_id = ?", uid)}
        self.assertEqual(after, {"wo-1.1": "closed"})
        # аудит: что было закрыто и зачтено (зачёт 80 % по старой работе — в журнал, на новую не переносится)
        au = self.w.q("SELECT * FROM audit_log WHERE action = 'wo_merge' AND target = ?", f"user:{uid}")
        self.assertEqual(len(au), 1)
        works = {w["workOrder"]: w for w in json.loads(au[0]["details_json"])["works"]}
        self.assertEqual(works["wo-1.3"]["status"], "closed")
        self.assertTrue(works["wo-1.3"]["locked"])
        self.assertEqual(works["wo-1.3"]["firstTryPct"], 100)
        self.assertEqual((works["wo-1.3"]["no"], works["wo-1.3"]["to"]), ("1.3", "wo-1.2"))
        self.assertEqual(works["wo-1.2"]["status"], "in_progress")
        self.assertTrue(mergemod.applied(self.w.con, MERGE_ID))

        # вход и экраны студента не ломаются; в главе две работы, новая 1.2 — не начата, 4 задания
        s = login("", "ivanov")                          # тот же студент входит заново
        self.s_ok(s, "GET", "/api/auth/me")
        self.s_ok(s, "GET", "/api/chapters")
        ch = self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]
        wos = [w for sec in ch["sections"] for w in sec["workOrders"]]
        self.assertEqual([(w["id"], w["no"], w["status"]) for w in wos],
                         [("wo-1.1", "1.1", "closed"), ("wo-1.2", "1.2", "not_started")])
        self.assertEqual(wos[1]["taskCount"], 4)
        self.assertFalse(wos[1]["lock"]["locked"])
        self.s_ok(s, "GET", "/api/me/profile")
        run = self.s_ok(s, "POST", "/api/work-orders/wo-1.2/run", {})["run"]
        self.assertEqual(run["total"], 4)
        self.assertEqual(s.post("/api/work-orders/wo-1.3/run")[0], 404)      # старой работы больше нет
        self.assert_no_answers()

        # кабинет: таблица группы, карточка (история «Работы главы объединены»), выгрузка Excel
        t = self.teacher()
        g = self.w.q("SELECT group_id FROM user WHERE id = ?", uid)[0][0]
        t.ok("GET", f"/api/t/groups/{g}/table?chapter=ch1")
        card = t.ok("GET", f"/api/t/students/{uid}")
        hist = [h for h in card["account"]["history"] if h["action"] == "wo_merge"]
        self.assertEqual(len(hist), 1)
        # правка 31.12: прежние номера помечены и подписаны названием (номер 1.3 теперь у новой работы)
        self.assertRegex(hist[0]["text"], r"\(номера до объединения: [^)]*1\.3 «[^»]+» закрыта 100 %, зачтена 80 %")
        st, body = t.call("GET", f"/api/t/groups/{g}/export.xlsx", raw=True)
        self.assertEqual(st, 200)
        self.assertTrue(body.startswith(b"PK"))
        t.ok("GET", f"/api/t/students/{uid}/profile")

    def test_merge_applies_once(self):
        c = self.student()
        self.play_wo(c, "wo-1.3")
        self._load_new()
        n = self.w.q("SELECT COUNT(*) FROM audit_log WHERE action IN ('wo_merge', 'merge_apply')")[0][0]
        self._load_new()                                  # та же версия — «уже загружен», слияние не повторяется
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM audit_log WHERE action IN ('wo_merge', 'merge_apply')")[0][0], n)
        # новое прохождение на новом банке после слияния в архив не уходит
        s = login("", "ivanov")
        run = self.s_ok(s, "POST", "/api/work-orders/wo-1.2/run", {})["run"]
        bankmod.clear_cache()
        self.assertEqual(mergemod.apply_merges(self.w.con), [])
        self.assertEqual(self.w.q("SELECT archived FROM run WHERE id = ?", run["id"])[0][0], 0)

    def test_header_photo_in_chapter(self):
        self._load_new()
        s = self.student()
        ch = self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]
        hp = ch["headerPhoto"]
        self.assertEqual(hp["src"], "media/headers/ch1-test.png")
        self.assertEqual(hp["fit"], {"x": 0.2, "y": -0.05, "h": 1.1, "rotate": -8, "band": [28, 0, 44, 50]})
        self.assertEqual(hp["credit"]["author"], "Тест Тестов")
        self.assertTrue((self.tmp / "bank" / "media" / "headers" / "ch1-test.png").is_file())
        card = next(x for x in self.s_ok(s, "GET", "/api/chapters")["chapters"] if x["id"] == "ch1")
        self.assertEqual(card["headerPhoto"]["src"], hp["src"])

    def test_no_header_photo_is_null(self):
        s = self.student()                                 # прежний мини-банк — без headerPhoto (клиент рисует DDR4)
        self.assertIsNone(self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]["headerPhoto"])


class BuildChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ksik-mcheck-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _errors(self, mutate) -> tuple[list[str], list[str]]:
        content = make(self.tmp / "content", header=True)
        mutate(content)
        b = Build(content)
        b.run()
        return b.errors, b.warnings

    def _edit(self, content: Path, rel: str, fn):
        p = content / "chapter-1" / rel
        d = json.loads(p.read_text(encoding="utf-8"))
        fn(d)
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def test_ok(self):
        errs, _ = self._errors(lambda c: None)
        self.assertEqual(errs, [])

    def test_moved_bad_target_and_source_still_present(self):
        def m(c):
            self._edit(c, "moved.json", lambda d: d["workOrders"].update({"wo-1.3": "wo-9.9", "wo-1.1": "wo-1.2"}))
        errs, _ = self._errors(m)
        self.assertTrue(any("wo-9.9" in e for e in errs), errs)
        self.assertTrue(any("wo-1.1 перенесена в wo-1.2, но всё ещё есть" in e for e in errs), errs)

    def test_moved_unknown_task(self):
        errs, _ = self._errors(lambda c: self._edit(c, "moved.json", lambda d: d["tasks"].update({"wo-1.3/t9": "wo-1.2/nope"})))
        self.assertTrue(any("wo-1.2/nope" in e for e in errs), errs)

    def test_moved_missing_line_warns_when_old_file_kept(self):
        def m(c):
            shutil.copy(Path(__file__).resolve().parent.parent / "fixtures" / "content" / "chapter-1" / "wo-1.3.json",
                        c / "chapter-1" / "wo-1.3.json")
            self._edit(c, "moved.json", lambda d: d["tasks"].pop("wo-1.3/t2"))
        errs, warns = self._errors(m)
        self.assertEqual(errs, [])
        self.assertTrue(any("wo-1.3: 1 заданий без строки" in w for w in warns), warns)

    def test_header_photo_errors(self):
        def nofile(c):
            self._edit(c, "chapter.json", lambda d: d["headerPhoto"].update({"src": "headers/none.png"}))
        self.assertTrue(any("нет файла media/headers/none.png" in e for e in self._errors(nofile)[0]))

        def noauthor(c):
            self._edit(c, "chapter.json", lambda d: (d["headerPhoto"].pop("author"), d["headerPhoto"].pop("license")))
        self.assertTrue(any("нужны автор и лицензия" in e for e in self._errors(noauthor)[0]))

        def badfit(c):
            self._edit(c, "chapter.json", lambda d: d["headerPhoto"].update({"fit": {"h": 9, "band": [1, 2]}}))
        errs = self._errors(badfit)[0]
        self.assertTrue(any("fit.h" in e for e in errs) and any("fit.band" in e for e in errs), errs)

        def traversal(c):
            self._edit(c, "chapter.json", lambda d: d["headerPhoto"].update({"src": "../bank.json"}))
        self.assertTrue(any("headerPhoto.src" in e for e in self._errors(traversal)[0]))

        def http(c):
            self._edit(c, "chapter.json", lambda d: d["headerPhoto"].update({"sourceUrl": "http://x.ru/a"}))
        self.assertTrue(any("sourceUrl" in e for e in self._errors(http)[0]))


if __name__ == "__main__":
    unittest.main()

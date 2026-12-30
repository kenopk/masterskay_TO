"""§12.6: черновые главы (draft) и просмотр без допуска (preview) — сервер согласован с демо-моком."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from server import db, play
from tools.build_bank import main as build_main

ROOT = Path(__file__).resolve().parent.parent.parent


class FakeBank:
    def __init__(self, chapters):
        self.chapters = chapters


class ChapterState(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:")
        db.migrate(self.con)
        self.user = {"id": 1, "role": "student"}

    def test_first_open_next_locked_preview_open(self):
        b = FakeBank([{"id": "ch1", "no": 1}, {"id": "ch2", "no": 2}, {"id": "ch3", "no": 3, "preview": True}])
        self.assertEqual(play.chapter_state(self.con, b, self.user, b.chapters[0]), "open")
        self.assertEqual(play.chapter_state(self.con, b, self.user, b.chapters[1]), "locked")
        self.assertEqual(play.chapter_state(self.con, b, self.user, b.chapters[2]), "open")
        with self.assertRaises(play.ApiError) as cm:
            play._require_open(self.con, b, self.user, b.chapters[1])
        self.assertEqual(cm.exception.status, 403)
        play._require_open(self.con, b, {"id": 2, "role": "teacher"}, b.chapters[1])  # преподавателю можно


class LiveDraftChapters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(prefix="ksik-live-")
        cls.addClassCleanup(shutil.rmtree, tmp, True)
        out = Path(tmp) / "bank"
        with contextlib.redirect_stdout(io.StringIO()):
            assert build_main(["--content", str(ROOT / "content"), "--out", str(out)]) == 0
        cls.pub = json.loads((out / "bank.public.json").read_text(encoding="utf-8"))

    def test_chapters_2_3_in_bank_with_draft_and_preview(self):
        chs = {c["id"]: c for c in self.pub["chapters"]}
        self.assertIsNone(chs["ch1"]["draft"])
        self.assertFalse(chs["ch1"]["preview"])
        for cid in ("ch2", "ch3"):
            self.assertTrue(chs[cid]["preview"], cid)
            self.assertIsInstance(chs[cid]["draft"], str)
            self.assertTrue(any(w["draft"] for w in chs[cid]["workOrders"]), cid)
        self.assertFalse(any(p["no"] in (2, 3) for p in self.pub["plan"]))
        keys = [k for k in self.pub["tasks"] if k.startswith(("ch2/", "ch3/"))]
        self.assertGreaterEqual(len(keys), 40)  # МЕТОДИСТ, раунд 2: число заданий растёт (было 8 × 5, стало 10–12 на наряд)
        self.assertTrue(all(self.pub["tasks"][k]["draft"] for k in keys))


if __name__ == "__main__":
    unittest.main()

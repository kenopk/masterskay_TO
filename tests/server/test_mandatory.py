"""Правка 30.12: обязательные вопросы (research/metodist/mandatory.md, доска 02:25/02:35 30.12).

Мини-банк: фикстура + wo-1.4 из 4 обычных и 2 обязательных вопросов (choice без фото, у обязательных один экземпляр).
Зачёт работы = прохождение закрыто ∧ ≥ 80 % с первой попытки ПО ОБЫЧНЫМ ∧ все обязательные с первой попытки."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import shutil
import tempfile
from pathlib import Path

from tests.server import helpers
from tests.server.test_api import Base
from tools.build_bank import Build, main as build_main

FX = Path(__file__).resolve().parent.parent / "fixtures"
OPTS = [{"id": f"o{i}", "text": f"вариант {i}"} for i in range(1, 7)]


def _q(tid: str, no: int, n_inst: int, mandatory: bool = False) -> tuple[dict, dict]:
    t = {"id": tid, "no": no, "type": "T05", "engine": "choice", "level": "Б", "pk": ["ПК 3.1"],
         "title": f"Вопрос {tid}", "instances": [{"id": f"i{k}", "title": f"{tid}: экземпляр {k}",
                                                  "payload": {"multiple": False, "options": copy.deepcopy(OPTS)}}
                                                 for k in range(n_inst)]}
    if mandatory:
        t["mandatory"] = True
        t["block"] = "Обязательные вопросы"
    ans = {f"i{k}": {"correct": ["o1"], "defaultError": "E-BUS-MIX", "okText": "Верно."} for k in range(n_inst)}
    return t, ans


def mand_content(tmp: Path, extra: dict | None = None) -> Path:
    content = tmp / "content"
    shutil.copytree(FX / "content", content)
    tasks, answers = [], {}
    for i, (tid, n, m) in enumerate([("q1", 1, False), ("q2", 3, False), ("q3", 3, False), ("q4", 3, False),
                                     ("m1", 1, True), ("m2", 1, True)]):
        t, a = _q(tid, i + 1, n, m)
        if extra and tid in extra:
            t.update(extra[tid])
        tasks.append(t)
        answers[tid] = a
    wo = {"$schema": "../schema/work-order.schema.json", "id": "wo-1.4", "section": "1.3", "no": "1.4",
          "title": "Что куда подключать", "client": "Мастерская", "request": "Проверить знания.", "tasks": tasks}
    (content / "chapter-1" / "wo-1.4.json").write_text(json.dumps(wo, ensure_ascii=False), encoding="utf-8")
    (content / "chapter-1" / "wo-1.4.answers.json").write_text(
        json.dumps({"$schema": "../schema/answers.schema.json", "for": "wo-1.4", "answers": answers}, ensure_ascii=False),
        encoding="utf-8")
    ch = json.loads((content / "chapter-1" / "chapter.json").read_text(encoding="utf-8"))
    ch["workOrders"].append("wo-1.4.json")
    (content / "chapter-1" / "chapter.json").write_text(json.dumps(ch, ensure_ascii=False), encoding="utf-8")
    return content


def mand_bank() -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="ksik-mand-"))
    content = mand_content(tmp)
    with contextlib.redirect_stdout(io.StringIO()):
        assert build_main(["--content", str(content), "--out", str(tmp / "bank")]) == 0
    return tmp / "bank"


class Mandatory(Base):
    WO = "wo-1.4"

    @classmethod
    def setUpClass(cls):
        cls._old = helpers._BANK_DIR
        helpers._BANK_DIR = mand_bank()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(helpers._BANK_DIR.parent, ignore_errors=True)
        helpers._BANK_DIR = cls._old

    def play(self, c, wrong: dict[str, int] | None = None) -> dict:
        """Проходит wo-1.4: wrong = {id задания: сколько раз ошибиться}; → итоговый RunState."""
        wrong = dict(wrong or {})
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        if run["status"] == "closed":
            run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/retake", {})["run"]
        while True:
            nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
            if nx.get("done"):
                return nx["run"]
            a = nx["attempt"]
            tid = a["task"]["key"].rsplit("/", 1)[1]
            aid = a["id"]
            while wrong.get(tid, 0) > 0:
                wrong[tid] -= 1
                good = self.w.correct_response(aid)["selected"]
                bad = min(o["id"] for o in a["payload"]["options"] if o["id"] not in good)
                r = self.s_ok(c, "POST", f"/api/attempts/{aid}/answer", {"response": {"selected": [bad]}, "actions": []})
                aid = (r.get("retry") or {}).get("attemptId") or aid
            self.s_ok(c, "POST", f"/api/attempts/{aid}/answer", {"response": self.w.correct_response(aid), "actions": []})

    def card(self, c) -> dict:
        ch = self.s_ok(c, "GET", "/api/chapters/ch1")["chapter"]
        return next(w for s in ch["sections"] for w in s["workOrders"] if w["id"] == self.WO)

    def test_bank_meta_and_same_instance_for_everyone(self):
        b = self.w.bank()
        self.assertEqual(b.mandatory, {"ch1/wo-1.4/m1", "ch1/wo-1.4/m2"})
        self.assertEqual(set(b.vmap["ch1/wo-1.4/m1"]), {0})
        self.assertEqual(b.wo["wo-1.4"]["mandatory"], ["ch1/wo-1.4/m1", "ch1/wo-1.4/m2"])
        # одинаковый вопрос у всех, порядок вариантов — свой
        orders, titles = set(), set()
        for k, lg in enumerate(["ivanov", "petrova", "sidorov"]):
            c = self.student(login_=lg, last=["Иванов", "Петрова", "Сидоров"][k], first="Тест")
            run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
            a = self.s_ok(c, "POST", f"/api/runs/{run['id']}/open", {"no": 5})["attempt"]
            self.assertTrue(a["task"]["mandatory"])
            self.assertEqual(a["task"]["block"], "Обязательные вопросы")
            self.assertIsNone(a["photo"])
            titles.add(a["task"]["title"])
            orders.add(tuple(o["id"] for o in a["payload"]["options"]))
        self.assertEqual(titles, {"m1: экземпляр 0"})
        self.assertGreater(len(orders), 1)

    def test_build_rejects_bad_mandatory(self):
        tmp = Path(tempfile.mkdtemp(prefix="ksik-mand-bad-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        content = mand_content(tmp, {"m1": {"instances": _q("m1", 5, 2)[0]["instances"]}})
        b = Build(content)
        with contextlib.redirect_stdout(io.StringIO()):
            b.run()
        self.assertTrue(any("mandatory: нужен ровно один экземпляр" in e for e in b.errors), b.errors)

    def test_mandatory_error_blocks_lock_then_retake_locks(self):
        c = self.student()
        st = self.play(c, {"m2": 1})   # обычные — все верно, обязательный m2 с ошибкой
        self.assertEqual(st["status"], "closed")
        self.assertEqual(st["firstTryPct"], 100)            # обязательные в процент не входят
        self.assertEqual(st["mandatory"]["failed"], [6])
        self.assertEqual((st["mandatory"]["total"], st["mandatory"]["firstOk"]), (2, 1))
        sl = {x["no"]: x for x in st["slots"]}
        self.assertTrue(sl[5]["mandatory"] and sl[5]["firstOk"])
        self.assertTrue(sl[6]["mandatory"])
        self.assertFalse(sl[6]["firstOk"])
        self.assertNotIn("mandatory", sl[1])
        card = self.card(c)
        self.assertFalse(card["lock"]["locked"])
        self.assertTrue(card["lock"]["needMandatory"])
        self.assertEqual(card["lock"]["mandatory"]["failed"], [6])
        self.assertTrue(card["retake"]["available"])
        self.assertEqual(card["mandatoryCount"], 2)
        # кабинет: ячейка «обяз. 1/2», не зачтена
        t = self.teacher()
        tab = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")
        cell = tab["rows"][0]["cells"][self.WO]
        self.assertEqual(cell["lock"]["mandatory"], {"total": 2, "firstOk": 1, "failed": [6]})
        self.assertTrue(cell["lock"]["needMandatory"])
        # «Пройти заново»: всё с первой попытки → зачтена и заперта
        st2 = self.play(c)
        self.assertEqual(st2["mandatory"]["failed"], [])
        card = self.card(c)
        self.assertTrue(card["lock"]["locked"])
        self.assertFalse(card["lock"]["needMandatory"])
        st, js = c.post(f"/api/work-orders/{self.WO}/retake", {})
        self.assertEqual((st, js["error"]["code"]), (403, "locked_by_score"))

    def test_regular_below_80_not_locked_even_if_mandatory_ok(self):
        """3 из 4 обычных (75 %) + 2 из 2 обязательных: с обязательными было бы 5/6 = 83 % — но они не считаются."""
        c = self.student()
        st = self.play(c, {"q2": 1})
        self.assertEqual(st["firstTryPct"], 75)
        card = self.card(c)
        self.assertFalse(card["lock"]["locked"])
        self.assertFalse(card["lock"].get("needMandatory"))

    def test_no_coincidence_flags_on_mandatory(self):
        a = self.student()
        b = self.student(login_="petrova", last="Петрова", first="Анна")
        self.play(a, {"m1": 1, "q1": 1})
        self.play(b, {"m1": 1, "q1": 1})
        kinds = [r[0] for r in self.w.q("SELECT a.task_key FROM flag f JOIN attempt a ON a.id = f.attempt_id "
                                        "WHERE f.kind = 'same_errors'")]
        self.assertTrue(kinds)
        self.assertTrue(all(k.endswith("/q1") for k in kinds), kinds)
        t = self.teacher()
        co = t.ok("GET", f"/api/t/groups/{self.w.g1}/coincidences?chapter=ch1")
        self.assertTrue(all(not r["taskKey"].endswith("/m1") for r in co["rows"]))

"""Правки 29.12: движок «распиновка» (§16), закрытие работы на 80 % и «Открыть снова» (§17), защита от обмена ответами:
свой порядок вариантов у студента, совпадения неверных ответов. Распиновка — на своём мини-банке (фикстура + wo-1.4 с
заданиями pinout и tests/fixtures/pinouts-mini.json), остальное — на общем мини-банке tests/fixtures/content."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from server import locks
from tests.server import helpers
from tests.server.test_api import Base
from tools.build_bank import main as build_main

FX = Path(__file__).resolve().parent.parent / "fixtures"

WO14 = {
    "$schema": "../schema/work-order.schema.json", "id": "wo-1.4", "section": "1.4", "no": "1.4",
    "title": "Разъёмы питания", "client": "Мастерская", "request": "Проверить блоки питания и колодки.",
    "tasks": [
        {"id": "p1", "no": 1, "type": "T27", "engine": "pinout", "level": "Б", "pk": ["ПК 3.1"],
         "title": "Расставь сигналы на контактах ATX 24-pin.",
         "instances": [{"id": "atx", "pinout": "atx24", "mode": "assign", "ask": [3, 8, 9, 10, 13, 14, 15, 16]}]},
        {"id": "p2", "no": 2, "type": "T28", "engine": "pinout", "level": "Б", "pk": ["ПК 3.1"],
         "title": "Проверка БП скрепкой: замкни два контакта.",
         "instances": [{"id": "clip", "pinout": "atx24", "mode": "short"}]},
    ]}


def pin_bank() -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="ksik-pin-"))
    content = tmp / "content"
    shutil.copytree(FX / "content", content)
    shutil.copy(FX / "pinouts-mini.json", content / "pinouts.json")
    (content / "chapter-1" / "wo-1.4.json").write_text(json.dumps(WO14, ensure_ascii=False), encoding="utf-8")
    ch = json.loads((content / "chapter-1" / "chapter.json").read_text(encoding="utf-8"))
    ch["workOrders"].append("wo-1.4.json")
    (content / "chapter-1" / "chapter.json").write_text(json.dumps(ch, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        assert build_main(["--content", str(content), "--out", str(tmp / "bank")]) == 0
    return tmp / "bank"


class Pinout(Base):
    @classmethod
    def setUpClass(cls):
        cls._old = helpers._BANK_DIR
        helpers._BANK_DIR = pin_bank()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(helpers._BANK_DIR.parent, ignore_errors=True)
        helpers._BANK_DIR = cls._old

    def _open(self, c, no):
        run = self.s_ok(c, "POST", "/api/work-orders/wo-1.4/run", {})["run"]
        return run, self.s_ok(c, "POST", f"/api/runs/{run['id']}/open", {"no": no})["attempt"]

    def test_assign_equivalents_partial_and_no_answer_leak(self):
        c = self.student()
        run, att = self._open(c, 1)
        p = att["payload"]
        self.assertEqual((att["task"]["engine"], p["mode"]), ("pinout", "assign"))
        asked = [q["no"] for q in p["connector"]["pins"] if "given" not in q]
        self.assertEqual(sorted(asked), [3, 8, 9, 10, 13, 14, 15, 16])
        self.assertIn("title", p["source"])
        self.assertNotIn("signal", json.dumps(p["connector"]))         # сигналов у спрошенных контактов в браузере нет
        ans = self.w.bank().item(att["task"]["key"], 0)["answer"]
        com = ans["accept"]["3"][0]
        self.assertEqual(ans["accept"]["15"], [com])                      # оба COM — одна подпись
        # частично: 3 и 15 — COM (верно), остальные — та же подпись COM (неверно)
        wrong = {str(n): com for n in asked}
        r = self.s_ok(c, "POST", f"/api/attempts/{att['id']}/answer", {"response": {"assign": wrong}, "actions": []})
        self.assertEqual(r["result"], "partial")
        self.assertEqual(r["feedback"]["pinout"], {"right": 2, "total": 8})   # 1-я ступень: без номеров контактов
        self.assertIn("Неверно 6 из 8", r["feedback"]["text"])
        r = self.s_ok(c, "POST", f"/api/attempts/{r['retry']['attemptId']}/answer", {"response": {"assign": wrong}, "actions": []})
        self.assertNotIn("wrong", r["feedback"]["pinout"])                     # номера неверных студенту не уходят
        self.assertEqual(r["feedback"]["pinout"]["row"], 1)                    # 2-я ступень: ряд первой ошибки (контакт 8 — нижний ряд)
        ok = {n: v[0] for n, v in ans["accept"].items()}
        r = self.s_ok(c, "POST", f"/api/attempts/{r['retry']['attemptId']}/answer", {"response": {"assign": ok}, "actions": []})
        self.assertEqual(r["result"], "correct")
        # контакт, который не спрашивали (дан подписанным), — 400
        _, att2 = self._open(self.student(login_="petrova", last="Петрова", first="Анна"), 1)
        st, js = c.post(f"/api/attempts/{att2['id']}/answer", {"response": {"assign": {"1": com}}})
        self.assertEqual(st, 404)   # чужая попытка

    def test_short_paperclip_results(self):
        c = self.student()
        run, att = self._open(c, 2)
        p = att["payload"]
        self.assertEqual(p["mode"], "short")
        self.assertNotIn("labels", p)
        self.assertNotIn("given", json.dumps(p))
        self.assertTrue(any(q.get("color") == "green" for q in p["connector"]["pins"]))   # цвета проводов видны
        r = self.s_ok(c, "POST", f"/api/attempts/{att['id']}/answer", {"response": {"pins": [10, 3]}, "actions": []})
        self.assertEqual((r["result"], r["errorCode"], r["feedback"]["pinout"]["result"]), ("wrong", "E-PINOUT-SHORT", "short"))
        self.assertIn("замыкани", r["feedback"]["text"].lower())
        r = self.s_ok(c, "POST", f"/api/attempts/{r['retry']['attemptId']}/answer", {"response": {"pins": [3, 15]}, "actions": []})
        self.assertEqual(r["feedback"]["pinout"]["result"], "nothing")
        st, js = c.post(f"/api/attempts/{r['retry']['attemptId']}/answer", {"response": {"pins": [16, 99]}, "actions": []})
        self.assertEqual((st, js["error"]["code"]), (400, "bad_request"))
        r = self.s_ok(c, "POST", f"/api/attempts/{r['retry']['attemptId']}/answer", {"response": {"pins": [16, 15]}, "actions": []})
        self.assertEqual((r["result"], r["feedback"]["pinout"]["result"]), ("correct", "start"))
        self.assertIn("БП запустился", r["feedback"]["text"])
        # кабинет: последний ответ словами
        t = self.teacher()
        det = t.ok("GET", f"/api/t/attempts/{att['id']}")
        self.assertEqual(det["attempt"]["task"]["engine"], "pinout")


class PinoutHint(unittest.TestCase):
    def test_level2_row_or_half_without_pin_numbers(self):
        from server.play import pinout_feedback
        d = {"right": 5, "total": 8, "wrong": [12, 3]}
        two = {"pinRows": {"12": 1, "3": 0}, "pinCols": {"12": 0, "3": 2}, "connRows": 2, "connCols": 12}
        t, v = pinout_feedback(d, 1, None, two)
        self.assertEqual((t, v), ("Неверно 3 из 8 контактов.", {"right": 5, "total": 8}))   # 1-я ступень: ни номеров, ни ряда
        t, v = pinout_feedback(d, 2, None, two)
        self.assertEqual(v["row"], 1)
        self.assertIn("в 2-м ряду", t)
        one = {"pinRows": {"12": 0, "3": 0}, "pinCols": {"12": 11, "3": 2}, "connRows": 1, "connCols": 15}
        t, v = pinout_feedback(d, 2, None, one)
        self.assertEqual((v["row"], v["span"]), (0, [7, 14]))                   # однорядный: правая половина
        self.assertIn("правой половине", t)
        self.assertNotIn("12", t)


class Lock(Base):
    def test_closed_at_80_locks_and_teacher_reopens(self):
        s = self.student()
        run = self.play_wo(s, "wo-1.3")                      # всё с первой попытки → 100 %
        self.assertEqual((run["status"], run["firstTryPct"]), ("closed", 100))
        card = next(w for w in self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]["sections"][2]["workOrders"] if w["id"] == "wo-1.3")
        self.assertTrue(card["lock"]["locked"])
        self.assertEqual(card["lock"]["scorePct"], 100)
        self.assertFalse(card["retake"]["available"])
        st, js = s.post("/api/work-orders/wo-1.3/retake", {})
        self.assertEqual((st, js["error"]["code"]), (403, "locked_by_score"))
        self.assertIn("Открыть снова может преподаватель", js["error"]["message"])
        self.assertEqual(self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]["status"], "closed")   # итог виден
        t = self.teacher()
        uid = self.w.q("SELECT id FROM user WHERE login = 'ivanov'")[0][0]
        tab = t.ok("GET", "/api/t/groups/all/table?chapter=ch1")
        cell = next(r for r in tab["rows"] if r["student"]["id"] == uid)["cells"]["wo-1.3"]
        self.assertEqual(cell["lock"], {"locked": True, "scorePct": 100, "reopens": 0})
        # чужой преподаватель не может
        st, _ = helpers.login("", "sidorova").post("/api/t/work-orders/wo-1.3/reopen", {"ids": [uid]})
        self.assertEqual(st, 403)
        v1 = self.w.q("SELECT variant FROM run WHERE user_id = ? AND work_order_id = 'wo-1.3'", uid)[0][0]
        r = t.ok("POST", "/api/t/work-orders/wo-1.3/reopen", {"ids": [uid], "reason": "пересдача по просьбе"})
        self.assertEqual((r["reopened"], r["skipped"]), (1, 0))
        self.assertEqual(t.ok("POST", "/api/t/work-orders/wo-1.3/reopen", {"ids": [uid]})["skipped"], 1)   # уже открыта
        log = t.ok("GET", "/api/t/groups/all/reopen-log?chapter=ch1")["rows"]
        self.assertEqual((log[0]["student"]["id"], log[0]["wo"]["id"], log[0]["scorePct"]), (uid, "wo-1.3", 100))
        self.assertTrue(log[0]["by"].startswith("Петров"))
        self.assertEqual(log[0]["reason"], "пересдача по просьбе")
        self.assertTrue(self.w.q("SELECT 1 FROM audit_log WHERE action = 'wo_reopen' AND target = ?", f"user:{uid}"))
        # старое прохождение — в архиве (не удалено), карточка студента: «Работа открыта снова» в истории
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM run WHERE user_id = ? AND work_order_id = 'wo-1.3' AND archived = 1", uid)[0][0], 1)
        hist = t.ok("GET", f"/api/t/students/{uid}?chapter=ch1")["account"]["history"]
        self.assertEqual(hist[0]["text"], "Работа открыта снова")
        card = next(w for w in self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]["sections"][2]["workOrders"] if w["id"] == "wo-1.3")
        self.assertEqual((card["status"], card["lock"]["locked"], card["lock"]["reopens"]), ("not_started", False, 1))
        run2 = self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        self.assertEqual(run2["status"], "in_progress")
        self.assertNotEqual(run2["variant"], v1)                               # другой вариант (сдвиг как у возврата)
        # новое прохождение снова ≥ 80 % → снова зачтена и заперта
        self.play_wo(s, "wo-1.3")
        st, js = s.post("/api/work-orders/wo-1.3/retake", {})
        self.assertEqual(js["error"]["code"], "locked_by_score")
        # массово для группы
        r = t.ok("POST", "/api/t/work-orders/wo-1.3/reopen", {"groupId": self.w.g1})
        self.assertEqual(r["reopened"], 1)

    def test_below_80_not_locked(self):
        s = self.student()
        run = self.play_wo(s, "wo-1.3", wrong_first=1)     # 1 из 2 с первой попытки = 50 %
        self.assertLess(run["firstTryPct"], 80)
        card = next(w for w in self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]["sections"][2]["workOrders"] if w["id"] == "wo-1.3")
        self.assertFalse(card["lock"]["locked"])
        self.assertTrue(card["retake"]["available"])
        self.assertEqual(self.s_ok(s, "POST", "/api/work-orders/wo-1.3/retake", {})["run"]["pass"], 2)


class AntiShare(Base):
    def test_own_order_of_options_per_student(self):
        opts = [{"id": f"o{i}", "text": f"вариант {i}"} for i in range(6)]
        a = locks.shuffle_payload("choice", {"options": opts, "multiple": False}, 1, "ch1/q", 0)["options"]
        b = locks.shuffle_payload("choice", {"options": opts, "multiple": False}, 2, "ch1/q", 0)["options"]
        self.assertEqual(sorted(o["id"] for o in a), sorted(o["id"] for o in b))
        self.assertNotEqual([o["id"] for o in a], [o["id"] for o in b])
        self.assertEqual(a, locks.shuffle_payload("choice", {"options": opts}, 1, "ch1/q", 0)["options"])   # стабильно
        cmp = locks.shuffle_payload("choice", {"options": opts, "photos": ["x"] * 6}, 2, "ch1/q", 0)["options"]
        self.assertEqual(cmp, opts)                                                                           # «сравни» не трогаем
        # одинаковый выбор — одинаковая подпись, порядок в selected не важен; разный ввод «1,5» и «1.5» — одна подпись
        self.assertEqual(locks.answer_sig("choice", {"selected": ["a", "b"]}, None), locks.answer_sig("choice", {"selected": ["b", "a"]}, None))
        self.assertEqual(locks.answer_sig("input", {"value": "1,5"}, None), locks.answer_sig("input", {"value": " 1.5 "}, None))

    def test_same_wrong_answers_flagged_in_group_only(self):
        a = self.student(login_="ivanov")
        b = self.student(login_="petrova", last="Петрова", first="Анна")
        c = self.student(group="53-55", login_="sidorov", last="Сидоров", first="Олег")
        for s in (a, b, c):
            run = self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
            att = self.s_ok(s, "POST", f"/api/runs/{run['id']}/next", {})["attempt"]
            r = self.s_ok(s, "POST", f"/api/attempts/{att['id']}/answer", {"response": self.w.wrong_response(att["id"]), "actions": []})
            self.assertEqual(r["result"], "wrong")
        ids = {row[0]: row[1] for row in self.w.q("SELECT login, id FROM user WHERE role = 'student'")}
        flagged = {row[0] for row in self.w.q("SELECT user_id FROM flag WHERE kind = 'same_errors'")}
        self.assertEqual(flagged, {ids["ivanov"], ids["petrova"]})          # другая группа (53-55) не в счёт
        t = self.teacher()
        rows = t.ok("GET", "/api/t/groups/all/coincidences?chapter=ch1")["rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual({x["id"] for x in rows[0]["students"]}, {ids["ivanov"], ids["petrova"]})
        self.assertEqual(rows[0]["group"], "52-55")
        pairs = t.ok("GET", "/api/t/groups/all/coincidences?chapter=ch1")["pairs"]
        self.assertEqual((pairs[0]["count"], pairs[0]["high"]), (1, False))
        self.assertTrue(rows[0]["answer"])                                   # что ответили — словами, без верного ответа
        self.assertNotIn("targets", json.dumps(rows))
        # в таблице кабинета у обоих есть флаги
        tab = t.ok("GET", "/api/t/groups/all/table?chapter=ch1")
        self.assertTrue(all(r["flags"] >= 1 for r in tab["rows"] if r["student"]["id"] in (ids["ivanov"], ids["petrova"])))

    def test_same_answer_on_other_day_is_separate_row(self):
        def wrong(s):
            run = self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
            att = self.s_ok(s, "POST", f"/api/runs/{run['id']}/next", {})["attempt"]
            self.s_ok(s, "POST", f"/api/attempts/{att['id']}/answer", {"response": self.w.wrong_response(att["id"]), "actions": []})
        wrong(self.student(login_="ivanov"))
        wrong(self.student(login_="petrova", last="Петрова", first="Анна"))
        with self.w.con:                                                     # «два дня назад»: в тестовой базе снимаем заморозку
            self.w.con.execute("DROP TRIGGER attempt_answered_frozen")
            self.w.con.execute("UPDATE attempt SET answered_at = '2026-01-10T09:00:00Z' WHERE answered_at IS NOT NULL")
        wrong(self.student(login_="orlov", last="Орлов", first="Пётр"))
        wrong(self.student(login_="kuzina", last="Кузина", first="Вера"))
        rows = self.teacher().ok("GET", "/api/t/groups/all/coincidences?chapter=ch1")["rows"]
        self.assertEqual(len(rows), 2)                                       # две «волны», не одна строка на четверых
        self.assertEqual(sorted(len(r["students"]) for r in rows), [2, 2])


if __name__ == "__main__":
    unittest.main()

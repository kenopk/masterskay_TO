"""§13: Назад/Вперёд с черновиками, аттестация как классический тест, время на выполнение (лимиты, старт, истечение).

Время подменяется через core.clock (без sleep)."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from server import core, db
from tests.server.test_api import Base


def at(*a):
    t = datetime(*a, tzinfo=timezone.utc)
    return lambda: t


class Nav(Base):
    def open(self, c, run_id, no):
        return self.s_ok(c, "POST", f"/api/runs/{run_id}/open", {"no": no})

    def test_open_draft_back_forward_and_retry(self):
        s = self.student()
        run = self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        self.assertEqual([x["status"] for x in run["slots"]], ["todo", "todo"])
        self.assertIsNone(run["timer"])  # лимита нет
        o2 = self.open(s, run["id"], 2)
        self.assertEqual((o2["attempt"]["task"]["no"], o2["attempt"]["task"]["of"]), (2, 2))
        self.assertIsNone(o2["draft"])
        a2 = o2["attempt"]["id"]
        wrong = self.w.wrong_response(a2)
        self.s_ok(s, "PUT", f"/api/attempts/{a2}/draft", {"response": wrong})
        # «Назад» на 1 и снова «Вперёд» на 2 — черновик на месте (пережил бы и перезагрузку: он на сервере)
        o1 = self.open(s, run["id"], 1)
        self.assertEqual(o1["attempt"]["task"]["no"], 1)
        self.assertEqual([x["status"] for x in o1["run"]["slots"]], ["todo", "draft"])
        again = self.open(s, run["id"], 2)
        self.assertEqual(again["attempt"]["id"], a2)
        self.assertEqual(again["draft"], wrong)
        # поменял ответ до проверки — это не попытка
        right = self.w.correct_response(a2)
        self.s_ok(s, "PUT", f"/api/attempts/{a2}/draft", {"response": right})
        self.assertEqual(self.open(s, run["id"], 2)["draft"], right)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt WHERE answered_at IS NOT NULL")[0][0], 0)
        # проверка неверного ответа на первом: ошибка → тот же номер, ответ остаётся черновиком новой попытки
        a1 = o1["attempt"]["id"]
        r = self.s_ok(s, "POST", f"/api/attempts/{a1}/answer", {"response": self.w.wrong_response(a1), "actions": []})
        self.assertEqual(r["result"], "wrong")
        self.assertFalse(r["late"])
        self.assertEqual(r["run"]["slots"][0]["status"], "retry")
        o1b = self.open(s, run["id"], 1)
        self.assertEqual(o1b["attempt"]["id"], r["retry"]["attemptId"])
        self.assertEqual(o1b["draft"], self.w.wrong_response(a1))
        self.assertEqual(o1b["prev"]["result"], "wrong")
        self.assertTrue(o1b["prev"]["feedback"]["text"])
        # первую попытку статистики уже не поменять: верно со 2-й
        r = self.s_ok(s, "POST", f"/api/attempts/{o1b['attempt']['id']}/answer",
                      {"response": self.w.correct_response(o1b["attempt"]["id"]), "actions": []})
        self.assertEqual(r["result"], "correct")
        solved = self.open(s, run["id"], 1)
        self.assertIn("solved", solved)
        self.assertEqual(solved["solved"]["attempts"], 2)
        # проверенный ответ нельзя переписать черновиком
        self.assertEqual(s.call("PUT", f"/api/attempts/{a1}/draft", {"response": self.w.correct_response(a1)})[0], 409)
        r = self.s_ok(s, "POST", f"/api/attempts/{a2}/answer", {"response": right, "actions": []})
        self.assertEqual(r["run"]["status"], "closed")
        self.assertEqual(r["run"]["firstTryPct"], 50)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM answer_draft")[0][0], 0)
        self.assertTrue(self.open(s, run["id"], 1)["done"])
        self.assert_no_answers()

    def test_requeue_keeps_number_and_rights(self):
        s = self.student()
        other = self.student("52-55", "petrova", "Петрова", "Ольга")
        run = self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        o = self.open(s, run["id"], 2)
        aid = o["attempt"]["id"]
        for _ in range(3):  # три ошибки → возврат другим вариантом под тем же номером 2
            r = self.s_ok(s, "POST", f"/api/attempts/{aid}/answer", {"response": self.w.wrong_response(aid), "actions": []})
            if r.get("retry"):
                aid = r["retry"]["attemptId"]
        self.assertTrue(r["requeued"])
        back = self.open(s, run["id"], 2)
        self.assertTrue(back["attempt"]["isReturn"])
        self.assertEqual(back["attempt"]["task"]["no"], 2)
        self.assertIsNone(back["draft"])
        self.assertTrue(back["prev"]["requeued"])
        # чужое прохождение и чужая попытка
        self.assertEqual(other.post(f"/api/runs/{run['id']}/open", {"no": 1})[0], 404)
        self.assertEqual(other.call("PUT", f"/api/attempts/{back['attempt']['id']}/draft", {"response": None})[0], 404)
        self.assertEqual(s.post(f"/api/runs/{run['id']}/open", {"no": 3})[0], 400)
        self.assertEqual(s.post(f"/api/runs/{run['id']}/open", {"no": "1"})[0], 400)
        self.assertEqual(s.call("PUT", f"/api/attempts/{back['attempt']['id']}/draft", {"response": {"marks": "x"}})[0], 400)


class ExamTest(Base):
    def join(self, s, t, minutes=90):
        code = t.ok("POST", "/api/t/attestation-codes", {"groupId": self.w.g1, "chapterId": "ch1", "minutes": minutes})
        return self.s_ok(s, "POST", "/api/attestation/join", {"code": code["code"]})["exam"]

    def test_classic_test_drafts_then_submit(self):
        s, t = self.student(), self.teacher()
        ex = self.join(s, t)
        n = ex["total"]
        self.assertEqual(len(ex["slots"]), n)
        ids = {}
        for no in range(1, n + 1):  # свободно по номерам; ответы — черновики
            o = self.s_ok(s, "POST", f"/api/runs/{ex['runId']}/open", {"no": no})
            ids[no] = o["attempt"]["id"]
            if o["attempt"]["task"]["engine"] == "diag":
                for p in ("rx", "tx"):
                    self.s_ok(s, "POST", f"/api/attempts/{ids[no]}/inspect", {"pointId": p})
            if no != n:  # последнее без ответа
                self.s_ok(s, "PUT", f"/api/attempts/{ids[no]}/draft", {"response": self.w.wrong_response(ids[no])})
        # передумал: на всех, кроме последнего, верный ответ; на первом — стёр и поставил снова
        for no in range(1, n):
            self.s_ok(s, "PUT", f"/api/attempts/{ids[no]}/draft", {"response": self.w.correct_response(ids[no])})
        self.s_ok(s, "PUT", f"/api/attempts/{ids[1]}/draft", {"response": None})
        st = self.s_ok(s, "GET", f"/api/attestation/{ex['id']}")
        self.assertEqual(st["exam"]["answered"], n - 2)
        self.assertEqual([x["status"] for x in st["exam"]["slots"]][:2], ["todo", "answered"])
        self.s_ok(s, "PUT", f"/api/attempts/{ids[1]}/draft", {"response": self.w.correct_response(ids[1])})
        self.assertIsNone(st["result"])
        # до сдачи ничего не проверено и не раскрыто
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt WHERE result IS NOT NULL")[0][0], 0)
        res = self.s_ok(s, "POST", f"/api/attestation/{ex['id']}/finish", {})["result"]
        self.assertEqual((res["correct"], res["total"]), (n - 1, n))
        self.assertEqual([w["no"] for w in res["wrong"]], [n])
        # после сдачи менять нельзя
        self.assertEqual(s.call("PUT", f"/api/attempts/{ids[2]}/draft", {"response": self.w.wrong_response(ids[2])})[0], 409)
        self.assertEqual(s.post(f"/api/attempts/{ids[2]}/answer", {"response": self.w.wrong_response(ids[2]), "actions": []})[0], 409)
        self.assertEqual(self.s_ok(s, "POST", f"/api/attestation/{ex['id']}/finish", {})["result"], res)
        self.assert_no_answers()


class Limits(Base):
    def put(self, t, group, items, chapter="ch1", status=200):
        st, js = t.call("PUT", "/api/t/time-limits", {"group": group, "chapter": chapter, "limits": items})
        self.assertEqual(st, status, js)
        return js

    def test_limits_rights_default_override_audit(self):
        t, t2 = self.teacher(), self.teacher("sidorova")
        s = self.student()
        got = t.ok("GET", f"/api/t/time-limits?group={self.w.g1}&chapter=ch1")["limits"]
        self.assertEqual([r["target"] for r in got["rows"]], ["wo-1.1", "wo-1.2", "wo-1.3", "ch1"])
        self.assertTrue(all(r["minutes"] is None and r["effective"] is None for r in got["rows"]))
        # права: чужая группа, студент
        self.put(t2, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": 5}], status=403)
        self.assertEqual(s.call("PUT", "/api/t/time-limits", {"group": self.w.g1, "chapter": "ch1",
                                                               "limits": [{"kind": "wo", "target": "wo-1.3", "minutes": 5}]})[0], 403)
        self.assertEqual(t2.get(f"/api/t/time-limits?group={self.w.g1}")[0], 403)
        # проверки ввода
        for bad in (0, 601, "15", 1.5, True):
            self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": bad}], status=400)
        self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-9.9", "minutes": 5}], status=400)
        self.put(t, self.w.g1, [{"kind": "exam", "target": "wo-1.3", "minutes": 5}], status=400)
        # по умолчанию для всех моих групп, группа переопределяет
        d = self.put(t, "all", [{"kind": "wo", "target": "wo-1.3", "minutes": 30}, {"kind": "exam", "target": "ch1", "minutes": 40}])
        self.assertEqual(d["changed"], 2)
        g = t.ok("GET", f"/api/t/time-limits?group={self.w.g1}&chapter=ch1")["limits"]
        r13 = next(r for r in g["rows"] if r["target"] == "wo-1.3")
        self.assertEqual((r13["minutes"], r13["defaultMinutes"], r13["effective"], r13["source"]), (None, 30, 30, "default"))
        g = self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": 15}])["limits"]
        r13 = next(r for r in g["rows"] if r["target"] == "wo-1.3")
        self.assertEqual((r13["minutes"], r13["effective"], r13["source"]), (15, 15, "group"))
        # значение t1 «по умолчанию» не действует на группу t2 (54-55)
        self.assertIsNone(next(r for r in t2.ok("GET", f"/api/t/time-limits?group={self.w.g3}")["limits"]["rows"]
                               if r["target"] == "wo-1.3")["effective"])
        self.assertEqual(self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": 15}])["changed"], 0)
        logs = self.w.q("SELECT actor_id, action, target, details_json FROM audit_log WHERE action = 'time_limits_set'")
        self.assertEqual(len(logs), 2)
        self.assertEqual(logs[1][2], f"group:{self.w.g1}")
        self.assertEqual(json.loads(logs[1][3])["changes"], [{"kind": "wo", "target": "wo-1.3", "from": None, "to": 15}])
        # снять: null
        g = self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": None}])["limits"]
        self.assertEqual(next(r for r in g["rows"] if r["target"] == "wo-1.3")["source"], "default")

    def test_wo_timer_start_over_late_and_teacher_view(self):
        t = self.teacher()
        core.clock = at(2026, 12, 23, 9, 0)
        s = self.student()
        self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": 15}])
        core.clock = at(2026, 12, 23, 10, 0)
        run = self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        tm = run["timer"]
        self.assertEqual((tm["limitMin"], tm["leftSec"], tm["over"], tm["startedAt"]), (15, 900, False, "2026-12-23T10:00:00Z"))
        self.assertEqual(tm["deadline"], "2026-12-23T10:15:00Z")
        # часы браузера не участвуют: остаток считает сервер
        core.clock = at(2026, 12, 23, 10, 14)
        o = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})
        self.assertEqual(o["run"]["timer"]["leftSec"], 60)
        a1 = o["attempt"]["id"]
        r = self.s_ok(s, "POST", f"/api/attempts/{a1}/answer", {"response": self.w.correct_response(a1), "actions": []})
        self.assertFalse(r["late"])
        # время вышло: наряд не блокируется, ответ помечается «после срока»
        core.clock = at(2026, 12, 23, 10, 22, 30)
        o = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 2})
        self.assertEqual((o["run"]["timer"]["leftSec"], o["run"]["timer"]["over"], o["run"]["timer"]["overMin"]), (0, True, 8))
        a2 = o["attempt"]["id"]
        r = self.s_ok(s, "POST", f"/api/attempts/{a2}/answer", {"response": self.w.correct_response(a2), "actions": []})
        self.assertTrue(r["late"])
        self.assertEqual(r["run"]["status"], "closed")
        self.assertEqual(self.w.q("SELECT time_up_at FROM run WHERE id = ?", run["id"])[0][0], "2026-12-23T10:15:00Z")
        # преподаватель добавил время после закрытия — замороженный лимит не меняется
        self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": 60}])
        core.clock = at(2026, 12, 23, 12, 0)
        row = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")["rows"][0]
        tm = row["cells"]["wo-1.3"]["time"]
        self.assertEqual((tm["startedAt"], tm["finishedAt"], tm["spentMin"], tm["limitMin"], tm["overMin"]),
                         ("2026-12-23T10:00:00Z", "2026-12-23T10:22:30Z", 22, 15, 8))
        card = t.ok("GET", f"/api/t/students/{row['student']['id']}?chapter=ch1")
        self.assertEqual(card["times"]["wo-1.3"]["overMin"], 8)
        self.assertEqual([a["late"] for a in card["attempts"]], [False, True])
        prof = self.s_ok(s, "GET", "/api/me/profile")["profile"]
        w13 = next(w for w in prof["chapters"][0]["workOrders"] if w["id"] == "wo-1.3")
        self.assertEqual((w13["time"]["overMin"], w13["time"]["spentMin"]), (8, 22))
        self.assertEqual(t.ok("GET", f"/api/t/students/{row['student']['id']}/profile")["profile"], prof)

    def test_limit_set_after_start_and_extended(self):
        t = self.teacher()
        core.clock = at(2026, 12, 23, 9, 0)
        s = self.student()
        run = self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        self.assertIsNone(run["timer"])
        self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": 10}])
        core.clock = at(2026, 12, 23, 9, 50)  # отсчёт — с первого открытия под лимитом, а не со старта наряда
        r = self.s_ok(s, "GET", f"/api/runs/{run['id']}")["run"]
        self.assertEqual((r["timer"]["startedAt"], r["timer"]["leftSec"]), ("2026-12-23T09:50:00Z", 600))
        self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "minutes": 20}])  # добавил время — действует сразу
        core.clock = at(2026, 12, 23, 10, 5)
        self.assertEqual(self.s_ok(s, "GET", f"/api/runs/{run['id']}")["run"]["timer"]["leftSec"], 300)

    def test_exam_auto_submit_at_deadline(self):
        t = self.teacher()
        core.clock = at(2026, 12, 23, 9, 0)
        s = self.student()
        self.put(t, "all", [{"kind": "exam", "target": "ch1", "minutes": 20}])
        code = t.ok("POST", "/api/t/attestation-codes", {"groupId": self.w.g1, "chapterId": "ch1", "minutes": 90})
        core.clock = at(2026, 12, 23, 9, 5)
        ex = self.s_ok(s, "POST", "/api/attestation/join", {"code": code["code"]})["exam"]
        self.assertEqual((ex["timer"]["limitMin"], ex["timer"]["leftSec"], ex["closesAt"]), (20, 1200, "2026-12-23T09:25:00Z"))
        o = self.s_ok(s, "POST", f"/api/runs/{ex['runId']}/open", {"no": 1})
        a = o["attempt"]["id"]
        self.s_ok(s, "PUT", f"/api/attempts/{a}/draft", {"response": self.w.correct_response(a)})
        core.clock = at(2026, 12, 23, 9, 40)  # срок прошёл; первым пришёл запрос кабинета — сдача без фоновых потоков
        row = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")["rows"][0]
        self.assertEqual(row["cells"]["attestation"]["status"], "failed")
        self.assertEqual(row["cells"]["attestation"]["time"]["finishedAt"], "2026-12-23T09:25:00Z")
        self.assertEqual(row["cells"]["attestation"]["time"]["overMin"], 0)
        ea = self.w.q("SELECT finished_at, auto_finished FROM exam_attempt WHERE id = ?", ex["id"])[0]
        self.assertEqual(tuple(ea), ("2026-12-23T09:25:00Z", 1))
        got = self.s_ok(s, "GET", f"/api/attestation/{ex['id']}")
        self.assertEqual((got["result"]["correct"], got["result"]["total"]), (1, ex["total"]))  # без ответа — неверно
        self.assertEqual(s.call("PUT", f"/api/attempts/{a}/draft", {"response": None})[0], 409)

    def test_exam_auto_submit_on_student_request(self):
        t = self.teacher()
        core.clock = at(2026, 12, 23, 9, 0)
        s = self.student()
        self.put(t, self.w.g1, [{"kind": "exam", "target": "ch1", "minutes": 20}])
        code = t.ok("POST", "/api/t/attestation-codes", {"groupId": self.w.g1, "chapterId": "ch1"})
        ex = self.s_ok(s, "POST", "/api/attestation/join", {"code": code["code"]})["exam"]
        core.clock = at(2026, 12, 23, 9, 20)
        nx = self.s_ok(s, "POST", f"/api/runs/{ex['runId']}/open", {"no": 2})
        self.assertTrue(nx["done"])
        res = self.s_ok(s, "POST", f"/api/attestation/{ex['id']}/finish", {})["result"]
        self.assertEqual(res["correct"], 0)
        self.assertFalse(res["passed"])


class MigrationV3(unittest.TestCase):
    def test_v2_to_v3_keeps_data(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "old.db"
            con = db.connect(p)
            con.executescript(db.SCHEMA_V1)
            con.execute("PRAGMA user_version = 1")
            con.commit()
            db.MIGRATIONS[1](con)
            con.execute("PRAGMA user_version = 2")
            con.commit()
            con.execute("INSERT INTO bank_version(id, label, loaded_at, sha256, is_current) VALUES (1, 'b', 'x', 'y', 1)")
            con.execute("INSERT INTO study_group(id, name) VALUES (1, '52-55')")
            con.execute("INSERT INTO user(id, login, role, group_id, last_name, first_name, pw_hash, created_at) "
                        "VALUES (1, 'ivanov', 'student', 1, 'Иванов', 'Иван', 'h', 'x')")
            con.execute("INSERT INTO run(id, user_id, bank_version_id, mode, chapter_id, work_order_id, variant, started_at) "
                        "VALUES (1, 1, 1, 'train', 'ch1', 'wo-1.3', 7, '2026-12-22T10:00:00Z')")
            con.commit()
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))
            r = con.execute("SELECT * FROM run WHERE id = 1").fetchone()
            self.assertEqual((r["variant"], r["timer_started_at"], r["limit_min"], r["time_up_at"]), (7, None, None, None))
            cols = {x[1] for x in con.execute("PRAGMA table_info(attempt)")}
            self.assertIn("after_deadline", cols)
            self.assertIn("auto_finished", {x[1] for x in con.execute("PRAGMA table_info(exam_attempt)")})
            with self.assertRaises(sqlite3.IntegrityError):  # группа ИЛИ преподаватель
                con.execute("INSERT INTO time_limit(group_id, teacher_id, kind, target, minutes, set_at) "
                            "VALUES (1, 1, 'wo', 'wo-1.3', 5, 'x')")
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("INSERT INTO time_limit(group_id, kind, target, minutes, set_at) VALUES (1, 'wo', 'wo-1.3', 0, 'x')")
            con.execute("INSERT INTO time_limit(group_id, kind, target, minutes, set_at) VALUES (1, 'wo', 'wo-1.3', 5, 'x')")
            with self.assertRaises(sqlite3.IntegrityError):  # одно значение на группу и наряд
                con.execute("INSERT INTO time_limit(group_id, kind, target, minutes, set_at) VALUES (1, 'wo', 'wo-1.3', 6, 'x')")
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))  # повторный запуск — ничего не делает
            con.close()


if __name__ == "__main__":
    unittest.main()

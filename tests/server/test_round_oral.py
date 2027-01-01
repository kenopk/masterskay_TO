"""§26 (31.12.2026): аттестация по расписанию без кода, устный ответ — третья оценка, итог 20/30/50, капча без
внешних сервисов (доказательство работы + вопрос по фото при подозрении), миграция v9."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from server import captcha, core, db, grading, settings
from tests.server.helpers import PW, Client
from tests.server.test_api import Base

ROOT = Path(__file__).resolve().parent.parent.parent
CASES = json.loads((ROOT / "tests" / "fixtures" / "grading-cases.json").read_text(encoding="utf-8"))


def at(*a):
    t = datetime(*a, tzinfo=timezone.utc)
    return lambda: t


class Grading(unittest.TestCase):
    def test_cases_shared_with_demo(self):
        for c in CASES["final"]:
            f = grading.final(c["lab"], c["exam"], c["oral"], CASES["grading"])
            e = c["expect"]
            o = f["oral"]
            got = {"status": f["status"], "totalPct": f["totalPct"], "grade": f["grade"], "enteredPoints": o["enteredPoints"],
                   "countedPoints": o["countedPoints"], "capPoints": o["capPoints"], "labPoints": o["labPoints"],
                   "examPoints": o["examPoints"], "countedPct": o["countedPct"], "capped": o["capped"],
                   "oralText": grading.oral_text(f), "totalText": grading.total_text(f), "hint": grading.cap_hint(f),
                   "capLine": grading.cap_line(f)}
            self.assertEqual(got, e, c["name"])
        for w in CASES["lab"]:
            self.assertEqual(grading.lab_pct(w["works"]), w["expect"], w["name"])
        g = grading.load()
        self.assertEqual({k: v for k, v in g.items()}, CASES["grading"])   # server/grading.json = фикстура
        for pct, pts in CASES["pctToPoints"]:
            self.assertEqual(grading.pct_to_points(g, pct), pts, pct)
        for pts, pct in CASES["oralPct"]:
            self.assertEqual(grading.oral_pct(g, pts), pct, pts)
        self.assertEqual(grading.scale_text(g), CASES["scaleText"])
        self.assertEqual(grading.how_total(g), CASES["howTotal"])

    def test_weights_in_one_file(self):
        g = grading.load()
        self.assertEqual(g["weights"], {"lab": 20, "exam": 30, "oral": 50})
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "g.json"
            p.write_text("{не json", encoding="utf-8")
            self.assertEqual(grading.load(str(p))["weights"], grading.DEFAULT["weights"])
            p.write_text(json.dumps({"weights": {"lab": 10, "exam": 10, "oral": 80}}), encoding="utf-8")
            f = grading.final(50, 50, {"enteredPoints": 3}, grading.load(str(p)))
            self.assertEqual(f["totalPct"], 58)   # 50·10 % + 50·10 % + 60·80 %
            # §26.4: перевод балла — тоже из файла; кривая таблица → по умолчанию
            p.write_text(json.dumps({"oral": {"max": 5, "toPct": [[5, 100], [3, 50], [0, 10]]}}), encoding="utf-8")
            g2 = grading.load(str(p))
            self.assertEqual([grading.oral_pct(g2, x) for x in (5, 4, 3, 2, 0)], [100, 50, 50, 10, 10])
            p.write_text(json.dumps({"oral": {"max": "пять", "toPct": [[5, "сто"]]}}), encoding="utf-8")
            self.assertEqual(grading.load(str(p))["oral"], grading.DEFAULT["oral"])


class ExamSchedule(Base):
    def test_open_close_by_datetime_msk_and_autofinish(self):
        core.clock = at(2027, 9, 9, 11, 0)            # 14:00 МСК
        t, s = self.teacher(), self.student()
        # «откроется 09.09.2027 15:00, закроется 16:00» (МСК) = 12:00–13:00 UTC
        r = t.ok("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1", "rows": [
            {"kind": "exam", "target": "ch1", "state": "date", "opensAt": "2027-09-09T12:00:00Z", "closesAt": "2027-09-09T13:00:00Z"}]})
        row = next(x for x in r["schedule"]["rows"] if x["kind"] == "exam")
        self.assertEqual(row["effective"], {"state": "locked", "opensAt": "2027-09-09T12:00:00Z", "closesAt": "2027-09-09T13:00:00Z"})
        st, js = s.post("/api/attestation/join", {"chapterId": "ch1"})
        self.assertEqual((st, js["error"]["code"]), (403, "closed"))
        self.assertIn("09.09.2027 в 15:00", js["error"]["message"])
        st, js = t.call("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1", "rows": [
            {"kind": "exam", "target": "ch1", "state": "date", "opensAt": "2027-09-09T12:00:00Z", "closesAt": "2027-09-09T12:00:00Z"}]})
        self.assertEqual((st, js["error"]["field"]), (400, "closesAt"))   # закрытие не позже открытия
        core.clock = at(2027, 9, 9, 12, 30)
        ch = self.s_ok(s, "GET", "/api/chapters")["chapters"][0]
        self.assertTrue(ch["attestation"]["available"])
        ex = self.s_ok(s, "POST", "/api/attestation/join", {"chapterId": "ch1"})["exam"]
        self.assertEqual(ex["closesAt"], "2027-09-09T13:00:00Z")
        # продлить до 16:30 — та же сессия (та же попытка), срок сдвигается
        t.ok("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1", "rows": [
            {"kind": "exam", "target": "ch1", "state": "date", "opensAt": "2027-09-09T12:00:00Z", "closesAt": "2027-09-09T13:30:00Z"}]})
        ex2 = self.s_ok(s, "POST", "/api/attestation/join", {"chapterId": "ch1"})["exam"]
        self.assertEqual((ex2["id"], ex2["closesAt"]), (ex["id"], "2027-09-09T13:30:00Z"))
        o = self.s_ok(s, "POST", f"/api/runs/{ex['runId']}/open", {"no": 1})
        self.s_ok(s, "PUT", f"/api/attempts/{o['attempt']['id']}/draft", {"response": self.w.correct_response(o["attempt"]["id"])})
        # окно закрылось — начатая аттестация сдаётся сама (при любом запросе), дата = время закрытия
        core.clock = at(2027, 9, 9, 13, 45)
        self.assertEqual(self.s_ok(s, "GET", "/api/chapters")["chapters"][0]["attestation"]["access"]["state"], "closed")
        ea = self.w.q("SELECT finished_at, auto_finished FROM exam_attempt WHERE id = ?", ex["id"])[0]
        self.assertEqual(tuple(ea), ("2027-09-09T13:30:00Z", 1))
        # «Открыть сейчас» снова — новая сессия: новая попытка
        t.ok("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1", "rows": [{"kind": "exam", "target": "ch1", "state": "open"}]})
        ex3 = self.s_ok(s, "POST", "/api/attestation/join", {"chapterId": "ch1"})["exam"]
        self.assertNotEqual(ex3["id"], ex["id"])
        # «Закрыть сейчас»
        t.ok("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1", "rows": [{"kind": "exam", "target": "ch1", "state": "closed"}]})
        self.assertEqual(s.post("/api/attestation/join", {"chapterId": "ch1"})[1]["error"]["code"], "closed")
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM exam")[0][0], 2)

    def test_no_code_endpoints_left(self):
        t = self.teacher()
        self.assertEqual(t.post("/api/t/attestation-codes", {"groupId": self.w.g1, "chapterId": "ch1"})[0], 404)


class Oral(Base):
    def test_oral_capped_annulled_and_removed(self):
        s = self.student()
        self.play_wo(s, "wo-1.3")
        t = self.teacher()
        uid = self.w.q("SELECT id FROM user WHERE login = 'ivanov'")[0][0]
        prof = t.ok("GET", f"/api/t/students/{uid}/profile")["profile"]["chapters"][0]
        self.assertEqual(prof["final"]["status"], "waiting_oral")
        row = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")["rows"][0]
        self.assertEqual(row["final"]["status"], "waiting_oral")
        # §26.4: балл 0..5 целый; прежнее поле pct (проценты) — 400
        for bad in ({"chapterId": "ch1", "points": 6}, {"chapterId": "ch1", "points": -1}, {"chapterId": "ch1", "points": "4"},
                    {"chapterId": "ch1", "points": 4.5}, {"chapterId": "ch1", "points": True}, {"chapterId": "ch1", "noAnswer": "да"},
                    {"chapterId": "ch1", "pct": 90}):
            st_, body_ = t.call("PUT", f"/api/t/students/{uid}/oral", bad)
            self.assertEqual(st_, 400, bad)
            self.assertEqual(body_["error"].get("field"), "noAnswer" if "noAnswer" in bad else "points", bad)
        self.assertEqual(s.call("PUT", f"/api/t/students/{uid}/oral", {"chapterId": "ch1", "points": 3})[0], 403)
        r = t.ok("PUT", f"/api/t/students/{uid}/oral", {"chapterId": "ch1", "points": 5})
        f = r["final"]
        g = grading.load()
        cap = min(grading.points_of(g, f["labPct"]), grading.points_of(g, f["examPct"]))
        self.assertLess(cap, 5)   # аттестации нет → 2
        self.assertEqual((f["oral"]["enteredPoints"], f["oral"]["countedPoints"], f["oral"]["capPoints"], f["oral"]["capped"]),
                         (5, cap, cap, True))
        self.assertEqual(f["oral"]["countedPct"], grading.oral_pct(g, cap))
        self.assertIn("введено 5, учтено", r["hint"])
        self.assertEqual(f["status"], "ready")
        row = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")["rows"][0]
        self.assertEqual((row["final"]["oral"]["enteredPoints"], row["final"]["oral"]["countedPoints"]), (5, cap))
        self.assertEqual(row["final"]["rules"]["oral"]["toPct"][0], [5, 100])
        db_row = self.w.q("SELECT entered_points, legacy_pct FROM oral_grade")[0]
        self.assertEqual(tuple(db_row), (5, None))
        # балл ниже предела — учтён как введён
        f = t.ok("PUT", f"/api/t/students/{uid}/oral", {"chapterId": "ch1", "points": 0})["final"]
        self.assertEqual((f["oral"]["countedPoints"], f["oral"]["countedPct"], f["oral"]["capped"]), (0, 0, False))
        # не ответил — аннулировано; данные не удаляются
        n_att = self.w.q("SELECT COUNT(*) FROM attempt")[0][0]
        f = t.ok("PUT", f"/api/t/students/{uid}/oral", {"chapterId": "ch1", "noAnswer": True, "comment": "не пришёл"})["final"]
        self.assertEqual((f["status"], f["totalPct"], f["grade"]), ("annulled", None, None))
        me = self.s_ok(s, "GET", "/api/me/profile")["profile"]["chapters"][0]
        self.assertEqual((me["total"]["status"], me["total"]["grade"], me["total"]["source"]), ("annulled", None, "annulled"))
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt")[0][0], n_att)
        self.assertEqual(me["workOrders"][2]["status"] if len(me["workOrders"]) > 2 else "closed", "closed")
        # снять отметку — снова «ждёт устного ответа»
        f = t.ok("PUT", f"/api/t/students/{uid}/oral", {"chapterId": "ch1", "points": None})["final"]
        self.assertEqual(f["status"], "waiting_oral")
        hist = [x["text"] for x in t.ok("GET", f"/api/t/students/{uid}?chapter=ch1")["account"]["history"]]
        self.assertTrue(any("не ответил" in x for x in hist), hist)
        self.assertTrue(any("отметка снята" in x for x in hist), hist)
        self.assertTrue(any(f"Устный ответ (глава 1): 5 из 5, учтено {cap}" in x for x in hist), hist)
        self.assertEqual(len(self.w.q("SELECT * FROM audit_log WHERE action = 'oral_set'")), 4)
        self.assertEqual(self.teacher("sidorova").call("PUT", f"/api/t/students/{uid}/oral", {"chapterId": "ch1", "points": 1})[0], 404)
        # CSV: столбцы «Устно» и «Итог»
        st, body = t.call("GET", f"/api/t/groups/{self.w.g1}/export.csv?chapter=ch1&kind=grades", raw=True)
        txt = body.decode("utf-8-sig")
        self.assertIn(";Устно;Итог;", txt)
        self.assertIn("ждёт устного ответа", txt)


class Captcha(Base):
    def test_pow_required_one_time_and_expiring(self):
        c = Client(auto_captcha=False)
        st, js = c.post("/api/auth/login", {"login": "petrov", "password": PW})
        self.assertEqual((st, js["error"]["code"]), (400, "captcha_failed"))
        self.assertIn("challenge", js["error"])                      # новый вызов сразу в ответе
        ch = c.post("/api/auth/challenge", {"purpose": "login"})[1]["challenge"]
        self.assertEqual((ch["bits"], ch["question"]), (4, None))   # без подозрения — только невидимая проверка
        # неверный nonce (в тестах bits = 4: «x» подходил к случайному токену с вероятностью 1/16 — тест «плавал»)
        wrong = next(f"x{i}" for i in range(1000) if not captcha.pow_ok(ch["id"], f"x{i}", ch["bits"]))
        self.assertNotEqual(c.post("/api/auth/login", {"login": "petrov", "password": PW, "proof": {"id": ch["id"], "nonce": wrong}})[0], 200)
        ch = c.post("/api/auth/challenge", {"purpose": "login"})[1]["challenge"]
        bad = next(str(i) for i in range(1000) if not captcha.pow_ok(ch["id"], str(i), ch["bits"]))
        self.assertEqual(c.post("/api/auth/login", {"login": "petrov", "password": PW, "proof": {"id": ch["id"], "nonce": bad}})[1]["error"]["code"], "captcha_failed")
        ch = c.post("/api/auth/challenge", {"purpose": "login"})[1]["challenge"]
        proof = {"id": ch["id"], "nonce": captcha.solve(ch["id"], ch["bits"])}
        self.assertEqual(c.post("/api/auth/login", {"login": "petrov", "password": PW, "proof": proof})[0], 200)
        self.assertEqual(Client(auto_captcha=False).post("/api/auth/login", {"login": "petrov", "password": PW, "proof": proof})[1]["error"]["code"],
                         "captcha_failed")                           # одноразовый
        ch = c.post("/api/auth/challenge", {"purpose": "register"})[1]["challenge"]
        proof = {"id": ch["id"], "nonce": captcha.solve(ch["id"], ch["bits"])}
        self.assertEqual(c.post("/api/auth/login", {"login": "petrov", "password": PW, "proof": proof})[1]["error"]["code"],
                         "captcha_failed")                           # вызов регистрации не годится для входа
        core.clock = at(2026, 12, 31, 9, 0)
        ch = c.post("/api/auth/challenge", {"purpose": "login"})[1]["challenge"]
        core.clock = at(2026, 12, 31, 9, 6)                          # > KSIK_POW_TTL_SEC (300)
        proof = {"id": ch["id"], "nonce": captcha.solve(ch["id"], ch["bits"])}
        self.assertEqual(c.post("/api/auth/login", {"login": "petrov", "password": PW, "proof": proof})[1]["error"]["code"],
                         "captcha_failed")
        self.assertFalse(any(ch["id"] in (r[0] or "") for r in self.w.q("SELECT id FROM challenge")))   # в БД только хеш

    def test_photo_question_when_suspicious_and_text_alternative(self):
        self.student(login_="ivanov")
        c = Client(auto_captcha=False)
        for _ in range(3):   # 3 неверных пароля подряд → подозрение на эту учётку
            ch = c.post("/api/auth/challenge", {"purpose": "login", "login": "ivanov"})[1]["challenge"]
            st, js = c.post("/api/auth/login", {"login": "ivanov", "password": "неверный-1A!",
                                                "proof": {"id": ch["id"], "nonce": captcha.solve(ch["id"], ch["bits"])}})
            self.assertEqual(st, 401, js)
        ch = c.post("/api/auth/challenge", {"purpose": "login", "login": "ivanov"})[1]["challenge"]
        q = ch["question"]
        self.assertIsNotNone(q)
        self.assertTrue(q["alt"]["ask"].startswith("Сколько будет"))
        if q["kind"] == "photo":
            self.assertTrue(q["ask"].startswith("Отметь на фото: "))
            self.assertEqual(set(q["photo"]), {"src", "width", "height"})   # без подписи и без зон
        self.assertNotIn("zones", json.dumps(ch))
        proof = {"id": ch["id"], "nonce": captcha.solve(ch["id"], ch["bits"])}
        # без ответа на вопрос — 400 captcha_wrong и новый вопрос (тот вызов сгорел)
        st, js = c.post("/api/auth/login", {"login": "ivanov", "password": PW, "proof": proof})
        self.assertEqual((st, js["error"]["code"]), (400, "captcha_wrong"))
        ch2 = js["error"]["challenge"]
        self.assertIsNotNone(ch2["question"])
        # вход без вопроса при подозрении — 403 captcha_required
        ch3 = c.post("/api/auth/challenge", {"purpose": "login"})[1]["challenge"]   # без логина подозрения нет
        self.assertIsNone(ch3["question"])
        st, js = c.post("/api/auth/login", {"login": "ivanov", "password": PW, "proof": {"id": ch3["id"], "nonce": captcha.solve(ch3["id"], ch3["bits"])}})
        self.assertEqual((st, js["error"]["code"]), (403, "captcha_required"))
        # текстовая альтернатива (диктор) — верный ответ пускает
        ans = json.loads(self.w.q("SELECT answer_json FROM challenge WHERE id = ?", captcha._token_hash(ch2["id"]))[0][0])
        st, js = c.post("/api/auth/login", {"login": "ivanov", "password": PW, "proof": {
            "id": ch2["id"], "nonce": captcha.solve(ch2["id"], ch2["bits"]), "answer": {"text": f" {ans['alt']} "}}})
        self.assertEqual(st, 200, js)
        kinds = {r[0] for r in self.w.q("SELECT action FROM audit_log")}
        self.assertTrue({"captcha_shown", "captcha_failed"} <= kinds)

    def test_photo_answer_checked_by_zone(self):
        self.assertIn((self.w.bank().captcha or {}).get("tier"), ("verified", "checked"))
        ans = {"zones": [[[0.2, 0.2], [0.4, 0.2], [0.4, 0.5], [0.2, 0.5]], [[0.7, 0.7], [0.9, 0.7], [0.9, 0.9]]], "alt": "12"}
        self.assertTrue(captcha.answer_ok(ans, {"x": 0.3, "y": 0.3}))
        self.assertTrue(captcha.answer_ok(ans, {"x": 0.85, "y": 0.75}))     # любая зона этого вида
        self.assertFalse(captcha.answer_ok(ans, {"x": 0.5, "y": 0.3}))
        self.assertFalse(captcha.answer_ok(ans, {"x": 2, "y": 0}))
        self.assertFalse(captcha.answer_ok(ans, {"x": True, "y": 0.3}))
        self.assertFalse(captcha.answer_ok(ans, {"text": "13"}))
        self.assertTrue(captcha.answer_ok(ans, {"text": "12"}))
        self.assertFalse(captcha.answer_ok(ans, None))

    def test_live_bank_captcha_pool_uses_checked_zones(self):
        """Живой content: пары «фото × деталь» есть; verified-зон пока нет — берутся checked (tier показывает это)."""
        from tools.build_bank import captcha_pool
        photos = json.loads((ROOT / "content" / "media" / "photos.json").read_text(encoding="utf-8"))["photos"]
        pool = captcha_pool(photos, set(photos))
        self.assertGreater(len(pool["items"]), 50)
        tiers = {z.get("status") for p in photos.values() for z in p.get("zones", [])}
        self.assertEqual(pool["tier"], "verified" if "verified" in tiers else "checked")
        for it in pool["items"][:50]:
            ph = photos[it["photo"]]
            self.assertTrue(any(z.get("status") in ("checked", "verified") for z in ph["zones"] if z["poly"] in it["zones"]))

    def test_register_needs_proof_and_pow_can_be_off(self):
        c = Client(auto_captcha=False)
        body = {"name": {"last": "Петров", "first": "Олег"}, "group": "52-55", "login": "olegp", "password": PW}
        self.assertEqual(c.post("/api/auth/register", body)[1]["error"]["code"], "captcha_failed")
        with mock.patch.dict("os.environ", {"KSIK_POW_BITS": "0"}):
            ch = c.post("/api/auth/challenge", {"purpose": "register"})[1]["challenge"]
            self.assertEqual(ch["bits"], 0)
            self.assertEqual(c.post("/api/auth/register", {**body, "proof": {"id": ch["id"], "nonce": "0"}})[0], 200)
        self.assertEqual(settings.pow_bits(), 4)


class Migration(unittest.TestCase):
    def test_v8_to_v9_keeps_exam_attempts_and_drops_code(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            con = db.connect(path)
            for i, m in enumerate(db.MIGRATIONS[:8]):
                if callable(m):
                    con.execute("BEGIN IMMEDIATE"); m(con); con.execute(f"PRAGMA user_version = {i + 1}"); con.commit()
                else:
                    con.executescript(m); con.execute(f"PRAGMA user_version = {i + 1}"); con.commit()
            con.execute("INSERT INTO study_group(id, name) VALUES (1, '52-55')")
            con.execute("INSERT INTO user(id, login, role, group_id, last_name, first_name, pw_hash, created_at) "
                        "VALUES (1, 'st', 'student', 1, 'А', 'Б', 'x', '2026-12-01T00:00:00Z')")
            con.execute("INSERT INTO user(id, login, role, last_name, first_name, pw_hash, created_at) "
                        "VALUES (2, 't', 'teacher', 'А', 'Б', 'x', '2026-12-01T00:00:00Z')")
            con.execute("INSERT INTO bank_version(id, label, loaded_at, sha256) VALUES (1, 'b', '2026-12-01T00:00:00Z', 'x')")
            con.execute("INSERT INTO exam(id, group_id, chapter_id, teacher_id, code_sha256, opens_at, closes_at) "
                        "VALUES (7, 1, 'ch1', 2, 'abc', '2026-12-01T09:00:00Z', '2026-12-01T10:30:00Z')")
            con.execute("INSERT INTO run(id, user_id, mode, chapter_id, bank_version_id, variant, status, started_at) "
                        "VALUES (3, 1, 'exam', 'ch1', 1, 1, 'closed', '2026-12-01T09:00:00Z')")
            con.execute("INSERT INTO exam_attempt(id, exam_id, user_id, run_id, started_at, finished_at, score_pct, passed) "
                        "VALUES (5, 7, 1, 3, '2026-12-01T09:01:00Z', '2026-12-01T09:40:00Z', 85, 1)")
            con.commit()
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))
            cols = [r[1] for r in con.execute("PRAGMA table_info(exam)")]
            self.assertNotIn("code_sha256", cols)
            self.assertEqual(tuple(con.execute("SELECT id, opens_at, closes_at FROM exam").fetchone()), (7, "2026-12-01T09:00:00Z", "2026-12-01T10:30:00Z"))
            self.assertEqual(con.execute("SELECT exam_id FROM exam_attempt WHERE id = 5").fetchone()[0], 7)
            self.assertEqual(con.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
            for t in ("oral_grade", "challenge"):
                self.assertTrue(con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (t,)).fetchone(), t)
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("INSERT INTO oral_grade(user_id, chapter_id, entered_points, no_answer, set_at) VALUES (1, 'ch1', 120, 0, 'x')")
            con.close()

    def test_migration_v10_oral_pct_to_points(self):
        """§26.4: прежние устные 0..100 % → балл по порогам server/grading.json; прежний % — в legacy_pct."""
        with tempfile.TemporaryDirectory() as d:
            con = db.connect(Path(d) / "v9.db")
            for i, m in enumerate(db.MIGRATIONS[:9]):
                if callable(m):
                    con.execute("BEGIN IMMEDIATE"); m(con); con.execute(f"PRAGMA user_version = {i + 1}"); con.commit()
                else:
                    con.executescript(m); con.execute(f"PRAGMA user_version = {i + 1}"); con.commit()
            con.execute("INSERT INTO study_group(id, name) VALUES (1, '52-55')")
            rows = [(1, 90, 0), (2, 78, 0), (3, 60, 0), (4, 30, 0), (5, 0, 0), (6, None, 1), (7, 85, 0), (8, 74, 0)]
            for uid, pct, na in rows:
                con.execute("INSERT INTO user(id, login, role, group_id, last_name, first_name, pw_hash, created_at) "
                            "VALUES (?, ?, 'student', 1, 'А', 'Б', 'x', '2026-12-01T00:00:00Z')", (uid, f"s{uid}"))
                con.execute("INSERT INTO oral_grade(user_id, chapter_id, entered_pct, no_answer, comment, set_at) "
                            "VALUES (?, 'ch1', ?, ?, 'к', '2026-12-31T10:00:00Z')", (uid, pct, na))
            con.commit()
            self.assertEqual(db.migrate(con), 10)
            got = {r["user_id"]: (r["entered_points"], r["legacy_pct"], r["no_answer"], r["comment"])
                   for r in con.execute("SELECT * FROM oral_grade")}
            self.assertEqual(got, {1: (5, 90, 0, "к"), 2: (4, 78, 0, "к"), 3: (3, 60, 0, "к"), 4: (2, 30, 0, "к"),
                                   5: (2, 0, 0, "к"), 6: (None, None, 1, "к"), 7: (5, 85, 0, "к"), 8: (3, 74, 0, "к")})
            cols = [r[1] for r in con.execute("PRAGMA table_info(oral_grade)")]
            self.assertNotIn("entered_pct", cols)
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("INSERT INTO oral_grade(user_id, chapter_id, entered_points, no_answer, set_at) VALUES (1, 'ch2', NULL, 0, 'x')")
            self.assertEqual(db.migrate(con), 10)   # повторно — ничего
            con.close()


if __name__ == "__main__":
    unittest.main()

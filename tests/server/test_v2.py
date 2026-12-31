"""CONTRACT.md §12 (правки заказчика 23.12.2026): миграция v1→v2 и глобальная уникальность логина, полный доступ
преподавателя к карточке (PATCH), пароль от преподавателя виден до смены студентом, профиль с оценками и ручной
оценкой, лекции."""
import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from server import grading, config, db, security
from server.manage import main as manage_main
from tests.server.helpers import PW, Client, login, register
from tests.server.test_api import Base
from tools.build_bank import parse_lecture


class Migration(unittest.TestCase):
    def make_v1(self, path: Path) -> sqlite3.Connection:
        con = db.connect(path)
        con.executescript(db.MIGRATIONS[0])
        con.execute("PRAGMA user_version = 1")
        con.commit()
        con.execute("INSERT INTO study_group(name) VALUES ('52-55'), ('53-55')")
        for login_, gid in (("ivanov", 1), ("Ivanov", 2), ("petrov", 1)):
            con.execute("INSERT INTO user(login, role, group_id, last_name, first_name, pw_hash, created_at) "
                        "VALUES (?, 'student', ?, 'И', 'И', 'x', '2026-12-01T00:00:00Z')", (login_, gid))
        con.commit()
        return con

    def test_conflict_blocks_migration_then_fix_logins(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "v1.db"
        con = self.make_v1(path)
        with self.assertRaises(db.MigrationConflict) as cm:
            db.migrate(con)
        self.assertIn("ivanov", str(cm.exception))
        self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 1)  # откат целиком
        self.assertNotIn("teacher_pw", [r[1] for r in con.execute("PRAGMA table_info(user)")])
        con.close()
        old = db.DB_PATH
        db.DB_PATH = path
        self.addCleanup(setattr, db, "DB_PATH", old)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(manage_main(["init-db"]), 1)
            self.assertEqual(manage_main(["fix-logins"]), 0)
            self.assertEqual(manage_main(["init-db"]), 0)
        con = db.connect(path)
        self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], len(db.MIGRATIONS))
        logins = sorted(r[0] for r in con.execute("SELECT login FROM user"))
        self.assertEqual(logins, ["Ivanov-5355", "ivanov", "petrov"])
        with self.assertRaises(sqlite3.IntegrityError):  # уникальность без учёта регистра держит индекс
            con.execute("INSERT INTO user(login, role, group_id, last_name, first_name, pw_hash, created_at) "
                        "VALUES ('PETROV', 'student', 2, 'П', 'П', 'x', 'now')")
        self.assertEqual(con.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'set_login'").fetchone()[0], 1)
        con.close()

    def test_set_login_resolves_conflict(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "v1.db"
        self.make_v1(path).close()
        old = db.DB_PATH
        db.DB_PATH = path
        self.addCleanup(setattr, db, "DB_PATH", old)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                manage_main(["set-login", "2", "petrov"])  # занят
            self.assertEqual(manage_main(["set-login", "2", "ivanov2"]), 0)
            self.assertEqual(manage_main(["init-db"]), 0)


class Card(Base):
    def setUp(self):
        super().setUp()
        self.t = self.teacher()
        c = self.t.ok("POST", f"/api/t/groups/{self.w.g1}/students",
                      {"students": [{"last": "Ёлкина", "first": "Анна", "login": "elkina"}]})["created"][0]
        self.sid, self.temp = c["id"], c["tempPassword"]   # первичный пароль — только в ответе создания, один раз

    def test_teacher_never_sees_password_only_hash(self):
        """§22 (заказчик 30.12): в БД только scrypt-хеши; пароль не виден никому — вместо показа ссылка сброса."""
        acc = self.t.ok("GET", f"/api/t/students/{self.sid}?chapter=ch1")["account"]
        pw = acc["password"]
        self.assertEqual(pw["source"], "teacher")
        self.assertNotIn("teacherPassword", pw)
        self.assertEqual(pw["setBy"], "Петров Пётр")
        self.assertIsNone(pw["resetLink"])
        self.assertNotIn(self.temp, json.dumps(acc, ensure_ascii=False))
        self.assertNotIn("teacher_pw", [r[1] for r in self.w.q("PRAGMA table_info(user)")])
        self.assertEqual(acc["history"][0]["text"], "Создан преподавателем")
        # свой пароль преподавателя: хеш, в ответе пароля нет
        r = self.t.ok("POST", f"/api/t/students/{self.sid}/password", {"password": "Ключ-2026!"})
        self.assertNotIn("password", {k for k in r if k != "account"})
        self.assertNotIn("Ключ-2026!", json.dumps(r, ensure_ascii=False))
        st, js = self.t.post(f"/api/t/students/{self.sid}/password", {"password": "short"})
        self.assertEqual((st, js["error"]["field"]), (400, "password"))
        st, js = self.t.post(f"/api/t/students/{self.sid}/password", {})   # сгенерированного больше нет
        self.assertEqual((st, js["error"]["field"]), (400, "password"))
        row = self.w.q("SELECT pw_hash FROM user WHERE id = ?", self.sid)[0]
        self.assertTrue(row["pw_hash"].startswith("scrypt$"))
        self.assertTrue(security.verify_password("Ключ-2026!", row["pw_hash"]))
        dump = "\n".join(str(tuple(r)) for t in ("user", "audit_log", "password_reset", "session")
                         for r in self.w.q(f"SELECT * FROM {t}"))
        self.assertNotIn("Ключ-2026!", dump)
        self.assertNotIn(self.temp, dump)
        # чужой преподаватель карточку и пароль не видит
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.get(f"/api/t/students/{self.sid}")[0], 404)
        self.assertEqual(t2.post(f"/api/t/students/{self.sid}/password", {"password": "чужой-пароль"})[0], 404)
        self.assertEqual(t2.post(f"/api/t/students/{self.sid}/reset-link")[0], 404)
        # студент входит паролем от преподавателя, ему предлагают сменить
        s = Client()
        js = s.post("/api/auth/login", {"login": "elkina", "password": "Ключ-2026!"})[1]
        self.assertTrue(js["user"]["passwordFromTeacher"])
        s.ok("POST", "/api/auth/change-password", {"oldPassword": "Ключ-2026!", "newPassword": "Мой-Секрет-1"})
        acc = self.t.ok("GET", f"/api/t/students/{self.sid}")["account"]
        self.assertEqual(acc["password"], {"source": "student", "setAt": None, "setBy": None, "resetLink": None})
        row = self.w.q("SELECT pw_hash FROM user WHERE id = ?", self.sid)[0]
        self.assertTrue(security.verify_password("Мой-Секрет-1", row["pw_hash"]))
        self.assertNotIn("Мой-Секрет-1", json.dumps(acc, ensure_ascii=False))
        self.assertIn("Сменил пароль сам", [h["text"] for h in acc["history"]])
        # самостоятельная регистрация — пароль студента
        register("53-55", "orlov", "Орлов", "Иван")
        oid = self.w.q("SELECT id FROM user WHERE login = 'orlov'")[0][0]
        self.assertEqual(self.t.ok("GET", f"/api/t/students/{oid}")["account"]["password"]["source"], "student")

    def test_patch_student_card(self):
        s = login("52-55", "elkina", self.temp)
        s.ok("GET", "/api/chapters/ch1")  # вариант главы закрепляется при первом открытии
        v_db = self.w.q("SELECT variant FROM variant_assignment WHERE user_id = ?", self.sid)[0][0]
        r = self.t.ok("PATCH", f"/api/t/students/{self.sid}",
                      {"name": {"last": "Ёлкина-Петрова", "first": "Анна", "middle": "Сергеевна"}, "group": "53-55",
                       "login": "elkina.as"})
        acc = r["account"]
        self.assertEqual(acc["name"], {"last": "Ёлкина-Петрова", "first": "Анна", "middle": "Сергеевна"})
        self.assertEqual((acc["group"]["name"], acc["login"]), ("53-55", "elkina.as"))
        self.assertEqual(sorted(r["changed"]), ["group", "last", "login", "middle"])
        # вариант не сменился вместе с логином
        self.assertEqual(self.w.q("SELECT variant FROM variant_assignment WHERE user_id = ? AND chapter_id = 'ch1'",
                                  self.sid)[0][0], v_db)
        # вход новым логином; история изменений; запись о переводе в группу
        me = s.get("/api/auth/me")[1]["user"]
        self.assertEqual((me["login"], me["group"]["name"]), ("elkina.as", "53-55"))
        self.assertEqual(len(self.w.q("SELECT * FROM enrollment WHERE user_id = ?", self.sid)), 2)
        a = json.loads(self.w.q("SELECT details_json FROM audit_log WHERE action = 'student_update'")[-1][0])
        self.assertEqual(a["login"], {"from": "elkina", "to": "elkina.as"})
        self.assertIn("Данные изменены преподавателем", [h["text"] for h in acc["history"]])
        # уникальность логина (в т. ч. логин сотрудника и регистр)
        register("53-55", "orlov", "Орлов", "Иван")
        for taken in ("orlov", "ORLOV", "petrov"):
            st, js = self.t.call("PATCH", f"/api/t/students/{self.sid}", {"login": taken})
            self.assertEqual((st, js["error"]["code"], js["error"]["field"]), (409, "conflict", "login"), taken)
        self.assertEqual(self.t.call("PATCH", f"/api/t/students/{self.sid}", {"login": "и"})[0], 400)
        # группа: формат, несуществующая, чужая
        self.assertEqual(self.t.call("PATCH", f"/api/t/students/{self.sid}", {"group": "5355"})[1]["error"]["field"], "group")
        self.assertEqual(self.t.call("PATCH", f"/api/t/students/{self.sid}", {"group": "99-99"})[0], 404)
        self.assertEqual(self.t.call("PATCH", f"/api/t/students/{self.sid}", {"group": "54-55"})[0], 403)
        self.assertEqual(self.t.call("PATCH", f"/api/t/students/{self.sid}", {"last": ""})[1]["error"]["field"], "name.last")
        # блокировка из карточки закрывает сессии; разблокировка
        r = self.t.ok("PATCH", f"/api/t/students/{self.sid}", {"blocked": True})
        self.assertTrue(r["account"]["blocked"])
        self.assertEqual(s.get("/api/auth/me")[0], 401)
        self.assertFalse(self.t.ok("PATCH", f"/api/t/students/{self.sid}", {"blocked": False})["account"]["blocked"])
        self.assertEqual(self.t.ok("PATCH", f"/api/t/students/{self.sid}", {})["changed"], [])
        # чужой преподаватель не правит, CSRF на PATCH
        self.assertEqual(self.teacher("sidorova").call("PATCH", f"/api/t/students/{self.sid}", {"last": "X"})[0], 404)
        self.assertEqual(self.t.call("PATCH", f"/api/t/students/{self.sid}", {"last": "X"}, headers={"X-KSIK": None})[0], 403)
        # студент не может пользоваться кабинетом
        self.assertEqual(s.call("PATCH", f"/api/t/students/{self.sid}", {"last": "X"})[0], 401)


class Profile(Base):
    def test_profile_grades_and_manual_grade(self):
        s = self.student()
        self.play_wo(s, "wo-1.3")                 # всё с первой попытки → 100 % → 5, зачёт
        self.play_wo(s, "wo-1.2", wrong_first=1)  # одно задание со второй попытки
        p = self.s_ok(s, "GET", "/api/me/profile")["profile"]
        self.assertEqual(p["student"]["group"]["name"], "52-55")
        self.assertEqual(p["rules"]["admitPct"], 80)
        self.assertEqual([r["grade"] for r in p["rules"]["thresholds"]], [5, 4, 3])
        ch = p["chapters"][0]
        wos = {w["id"]: w for w in ch["workOrders"]}
        w3 = wos["wo-1.3"]
        self.assertEqual((w3["status"], w3["passed"], w3["firstTryPct"], w3["grade"]), ("closed", True, 100, 5))
        self.assertTrue(w3["closedAt"])
        self.assertEqual(w3["lectureId"], "1.3")
        self.assertTrue(all(t["passed"] and t["firstTry"] and t["grade"] == 5 for t in w3["tasks"]))
        w2 = wos["wo-1.2"]
        n = len(w2["tasks"])
        pct = round(100 * (n - 1) / n)
        self.assertEqual((w2["passed"], w2["firstTryPct"], w2["grade"]), (True, pct, config.grade_for(pct)))
        self.assertEqual(sorted(t["firstTryPct"] for t in w2["tasks"])[0], 0)
        self.assertEqual(wos["wo-1.1"]["status"], "not_started")
        self.assertEqual((wos["wo-1.1"]["passed"], wos["wo-1.1"]["grade"]), (False, None))
        self.assertIsNone(ch["attestation"]["scorePct"])
        self.assertEqual((ch["total"]["passed"], ch["total"]["grade"], ch["total"]["manual"]), (False, None, None))
        # аттестация на 100 % → допуск, итог главы автоматический
        self.play_wo(s, "wo-1.1")
        t = self.teacher()
        self.open_exam(t, self.w.g1)
        ex = s.ok("POST", "/api/attestation/join", {"chapterId": "ch1"})["exam"]
        while True:
            nx = s.ok("POST", f"/api/runs/{ex['runId']}/next", {})
            if nx.get("done"):
                break
            a = nx["attempt"]["id"]
            if nx["attempt"]["task"]["engine"] == "diag":
                for pid in self.w.bank().item(nx["attempt"]["task"]["key"], self.w.q(
                        "SELECT instance_no FROM attempt WHERE id = ?", a)[0][0])["answer"]["mustInspect"]:
                    s.ok("POST", f"/api/attempts/{a}/inspect", {"pointId": pid})
            s.ok("POST", f"/api/attempts/{a}/answer", {"response": self.w.correct_response(a), "actions": []})
        s.ok("POST", f"/api/attestation/{ex['id']}/finish", {})
        ch = self.s_ok(s, "GET", "/api/me/profile")["profile"]["chapters"][0]
        att = ch["attestation"]
        self.assertEqual((att["scorePct"], att["grade"], att["admitted"], att["passPct"]), (100, 5, True, 80))
        self.assertTrue(att["finishedAt"])
        tot = ch["total"]
        self.assertTrue(tot["passed"])
        # §26: итог ждёт устного ответа (третья оценка), пока преподаватель её не поставит
        self.assertEqual((tot["autoGrade"], tot["status"], ch["final"]["status"]), (None, "waiting_oral", "waiting_oral"))
        sid = self.w.q("SELECT id FROM user WHERE login = 'ivanov'")[0][0]
        r = t.ok("PUT", f"/api/t/students/{sid}/oral", {"chapterId": "ch1", "points": 5})
        fin = r["final"]
        g = grading.load()
        lab = grading.lab_pct([{"status": w["status"], "firstTryPct": w["firstTryPct"]} for w in ch["workOrders"]])
        self.assertEqual(fin["labPct"], lab)
        pts = min(5, grading.points_of(g, lab), grading.points_of(g, 100))   # §26.4: балл не выше лаб и аттестации в баллах
        self.assertEqual((fin["oral"]["countedPoints"], fin["oral"]["countedPct"]), (pts, grading.oral_pct(g, pts)))
        self.assertEqual(fin["totalPct"], grading.r1((20 * lab + 30 * 100 + 50 * grading.oral_pct(g, pts)) / 100))
        tot = self.s_ok(s, "GET", "/api/me/profile")["profile"]["chapters"][0]["total"]
        self.assertEqual((tot["source"], tot["grade"], tot["autoGrade"]), ("auto", int(fin["grade"]), int(fin["grade"])))
        # ручная оценка после устной защиты — видна студенту с пометкой
        st, js = t.call("PATCH", f"/api/t/students/{sid}/grades", {"chapterId": "ch1", "grade": 6})
        self.assertEqual((st, js["error"]["field"]), (400, "grade"))
        r = t.ok("PATCH", f"/api/t/students/{sid}/grades", {"chapterId": "ch1", "grade": 3, "comment": "Устная защита"})
        tot = r["profile"]["chapters"][0]["total"]
        self.assertEqual((tot["grade"], tot["source"]), (3, "teacher"))
        self.assertEqual(tot["manual"]["label"], "выставлено преподавателем")
        self.assertEqual((tot["manual"]["by"], tot["manual"]["comment"]), ("Петров Пётр", "Устная защита"))
        mine = self.s_ok(s, "GET", "/api/me/profile")["profile"]
        self.assertEqual(mine["chapters"][0]["total"]["manual"]["grade"], 3)
        self.assertEqual(t.ok("GET", f"/api/t/students/{sid}/profile")["profile"], mine)  # тот же профиль у преподавателя
        self.assertEqual(self.teacher("sidorova").get(f"/api/t/students/{sid}/profile")[0], 404)
        self.assertEqual(s.get(f"/api/t/students/{sid}/profile")[0], 403)
        # снять ручную оценку — вернётся автоматическая
        tot = t.ok("PATCH", f"/api/t/students/{sid}/grades", {"chapterId": "ch1", "grade": None})["profile"]["chapters"][0]["total"]
        self.assertEqual((tot["source"], tot["manual"]), ("auto", None))
        self.assertEqual(len(self.w.q("SELECT * FROM audit_log WHERE action = 'grade_set'")), 2)
        # удаление студента стирает и ручную оценку
        t.ok("PATCH", f"/api/t/students/{sid}/grades", {"chapterId": "ch1", "grade": 4})
        t.ok("POST", "/api/t/students/delete", {"ids": [sid]})                 # правка 30.12: в корзину — оценка цела
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM grade_override")[0][0], 1)
        t.ok("POST", "/api/t/students/purge", {"ids": [sid], "confirm": "УДАЛИТЬ"})   # навсегда — стирает и её
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM grade_override")[0][0], 0)
        self.assert_no_answers()

    def test_rules_from_config(self):
        self.assertEqual([config.grade_for(x) for x in (100, 90, 89, 75, 74, 60, 59, 0, None)],
                         [5, 5, 4, 4, 3, 3, 2, 2, None])
        self.assertEqual(config.chapter_grade([5, 4], 4), 4)          # 4,33 → 4
        self.assertEqual(config.chapter_grade([5, 4, 5, 4], 4), 4)    # 4,4 → 4
        self.assertEqual(config.chapter_grade([5, 4], 5), 5)          # 4,67 → 5
        self.assertEqual(config.chapter_grade([5, 4, 5, 4], 5), 5)    # 4,6 → 5
        self.assertEqual(config.chapter_grade([5, 4, 5], 4), 5)       # 4,5 → 5
        self.assertIsNone(config.chapter_grade([5, None], 5))
        old = config.GRADE_THRESHOLDS
        config.GRADE_THRESHOLDS = [(95, 5), (80, 4), (50, 3)]
        self.addCleanup(setattr, config, "GRADE_THRESHOLDS", old)
        self.assertEqual(config.grade_for(90), 4)


class Lectures(Base):
    def test_list_and_get(self):
        s = self.student()
        self.assertEqual(Client().get("/api/lectures")[0], 401)
        chs = self.s_ok(s, "GET", "/api/lectures")["chapters"]
        self.assertEqual([(c["id"], c["state"]) for c in chs], [("ch1", "open"), ("ch2", "locked")])
        card = chs[0]["lectures"][0]
        self.assertEqual((card["id"], card["workOrderId"], card["questionCount"]), ("1.3", "wo-1.3", 2))
        self.assertEqual([x["id"] for x in card["sections"]], ["1.3-p1", "1.3-p2"])
        lec = self.s_ok(s, "GET", "/api/lectures/1.3")["lecture"]
        self.assertEqual((lec["title"], lec["status"], lec["chapterId"]), ("Интерфейсы материнской платы",
                                                                          "тестовая (мини-банк)", "ch1"))
        self.assertEqual(lec["intro"][0]["text"], ["Вводный абзац: ", {"b": "жирный"}, ", ", {"i": "курсив"}, " и ",
                                                   {"code": "код"}, "."])
        p1 = lec["sections"][0]["blocks"]
        self.assertEqual(p1[0], {"t": "p", "text": ["Сокет — разъём процессора. Вторая строка того же абзаца."]})
        self.assertEqual(p1[1]["t"], "h3")
        self.assertEqual((p1[1]["id"], p1[1]["no"]), ("1.3-p1-1", "1.1"))
        self.assertEqual(p1[2], {"t": "ul", "items": [["LGA — контакты на плате;"],
                                                      ["PGA — ножки на процессоре с продолжением строки."]]})
        p2 = lec["sections"][1]["blocks"]
        self.assertEqual([b["t"] for b in p2], ["table", "code", "note"])
        self.assertEqual(p2[0]["head"], [["Шина"], ["Скорость"]])
        self.assertEqual(p2[0]["rows"], [[["PCIe 4.0 x4"], ["~8 ГБ/с"]]])
        self.assertEqual(p2[1]["text"], "lspci -v")
        self.assertEqual(lec["questions"], [["Чем LGA отличается от PGA?"], ["Что такое ", {"b": "чипсет"}, "?"]])
        self.assertEqual(self.s_ok(s, "GET", "/api/lectures/2.1")["lecture"]["workOrderId"], None)
        self.assertEqual(s.get("/api/lectures/9.9")[0], 404)
        # наряд ↔ лекция; ссылки «Лекция 1.3, п. [?] «Сокеты…»» → lectureId + якорь по названию пункта
        d = self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]
        wo13 = next(w for sec in d["sections"] for w in sec["workOrders"] if w["id"] == "wo-1.3")
        self.assertEqual(wo13["lectureId"], "1.3")
        sec13 = next(x for x in d["sections"] if x["id"] == "1.3")
        self.assertEqual((sec13["lecture"]["lectureId"], sec13["lecture"]["anchor"]), ("1.3", None))
        sec11 = next(x for x in d["sections"] if x["id"] == "1.1")
        self.assertIsNone(sec11["lecture"]["lectureId"])  # лекции 1.1 в мини-банке нет
        refs = [t.get("lecture") for t in self.w.bank().tasks.values() if t.get("lecture")]
        sock = [r for r in refs if "Сокеты Intel и AMD" in r["label"]]
        self.assertTrue(sock)
        self.assertTrue(all((r["lectureId"], r["anchor"]) == ("1.3", "1.3-p1") for r in sock))
        # преподаватель тоже читает лекции
        self.assertEqual(self.teacher().ok("GET", "/api/lectures/1.3")["lecture"]["id"], "1.3")

    def test_parser_errors_and_warnings(self):
        lec, errs, warns = parse_lecture("Без заголовка", "1.1", "x.md")
        self.assertTrue(errs)
        text = "# Лекция 1.1. Т\n\n## 1. А\n![](a.png)\n[ссылка](http://x)\n<b>жирно</b>\n#### мелко\n  - вложенный\n```\nне закрыт"
        lec, errs, warns = parse_lecture(text, "1.1", "x.md")
        joined = " ".join(errs)
        for msg in ("картинки", "ссылки", "HTML", "уровни заголовков", "не закрыт"):
            self.assertIn(msg, joined)
        lec, errs, warns = parse_lecture("# Лекция 1.2. Т\n\nтекст a<b и 2*3*4", "1.1", "x.md")
        self.assertEqual(errs, [])
        self.assertTrue(any("Лекция 1.2" in w for w in warns))
        self.assertTrue(any("Контрольные вопросы" in w for w in warns))
        self.assertEqual(lec["intro"][0]["text"], ["текст a<b и 2*3*4"])


if __name__ == "__main__":
    unittest.main()

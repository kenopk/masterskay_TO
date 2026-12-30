"""Правка 30.12: корзина «Удалённые студенты» — мягкое удаление, восстановление вместе с прогрессом, «Удалить навсегда»
со словом, автоочистка (config.TRASH_AUTOPURGE, по умолчанию выключена), миграция БД v5 → v6."""
from __future__ import annotations

import json
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from server import config, core, db
from tests.server.helpers import Client, PW, login
from tests.server.test_api import Base


def at(*a):
    t = datetime(*a, tzinfo=timezone.utc)
    return lambda: t


class Trash(Base):
    def setup_students(self):
        a = self.student(login_="ivanov")
        b = self.student(login_="petrova", last="Петрова", first="Анна")
        self.play_wo(a, "wo-1.3", wrong_first=1)
        self.play_wo(b, "wo-1.3")
        ids = {lg: self.w.q("SELECT id FROM user WHERE login = ?", lg)[0][0] for lg in ("ivanov", "petrova")}
        return a, b, ids

    def test_soft_delete_hides_blocks_login_and_restore_keeps_progress(self):
        core.clock = at(2026, 12, 30, 8, 0)
        a, b, ids = self.setup_students()
        t = self.teacher()
        before = {k: self.w.q(f"SELECT COUNT(*) FROM {k} WHERE user_id = ?", ids["ivanov"])[0][0]
                  for k in ("attempt", "run", "progress", "photo_seen", "variant_assignment")}
        card_before = t.ok("GET", f"/api/t/students/{ids['ivanov']}")["workOrders"]
        core.clock = at(2026, 12, 30, 9, 0)
        r = t.ok("POST", "/api/t/students/delete", {"ids": [ids["ivanov"]]})
        self.assertEqual((r["deleted"], r["trash"], r["keepDays"]), (1, True, config.TRASH_KEEP_DAYS))
        # вход запрещён, старая сессия закрыта, в списках и статистике не виден
        self.assertEqual(a.get("/api/auth/me")[0], 401)
        st, js = Client().post("/api/auth/login", {"login": "ivanov", "password": PW})
        self.assertEqual((st, js["error"]["code"]), (403, "deleted"))
        tab = t.ok("GET", f"/api/t/groups/{self.w.g1}/table")
        self.assertEqual([row["student"]["login"] for row in tab["rows"]], ["petrova"])
        g = next(x for x in t.ok("GET", "/api/t/groups")["groups"] if x["id"] == self.w.g1)
        self.assertEqual((g["students"], g["deleted"]), (1, 1))
        self.assertEqual(t.get(f"/api/t/students/{ids['ivanov']}")[0], 404)
        fr = t.ok("GET", f"/api/t/groups/{self.w.g1}/frequent-errors?chapter=ch1")
        self.assertTrue(all(x["totalStudents"] <= 1 for x in fr["rows"]), fr["rows"])
        # данные целы
        for k, n in before.items():
            self.assertEqual(self.w.q(f"SELECT COUNT(*) FROM {k} WHERE user_id = ?", ids["ivanov"])[0][0], n, k)
        # корзина: ФИО, группа, дата, кто удалил, «хранится до»; чужому преподавателю не видна
        trash = t.ok("GET", f"/api/t/groups/{self.w.g1}/deleted-students")
        self.assertEqual(len(trash["rows"]), 1)
        row = trash["rows"][0]
        self.assertEqual((row["login"], row["name"]["last"], row["group"]["name"]), ("ivanov", "Иванов", "52-55"))
        self.assertEqual(row["deletedBy"], "Петров П.")
        self.assertTrue(row["deletedAt"].startswith("2026-12-30T09:00"))
        self.assertTrue(row["purgeAt"].startswith("2027-06-28"))   # + 180 дней
        self.assertEqual((trash["keepDays"], trash["autoPurge"]), (180, False))
        self.assertEqual(len(t.ok("GET", "/api/t/groups/all/deleted-students")["rows"]), 1)
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.get(f"/api/t/groups/{self.w.g1}/deleted-students")[0], 403)
        self.assertEqual(t2.post("/api/t/students/restore", {"ids": [ids["ivanov"]]})[0], 403)
        # восстановить — только из корзины; активного «восстановить» нельзя
        self.assertEqual(t.post("/api/t/students/restore", {"ids": [ids["petrova"]]})[0], 403)
        core.clock = at(2026, 12, 30, 10, 0)
        self.assertEqual(t.ok("POST", "/api/t/students/restore", {"ids": [ids["ivanov"]]})["restored"], 1)
        self.assertEqual(t.ok("GET", f"/api/t/students/{ids['ivanov']}")["workOrders"], card_before)   # прогресс тот же
        self.assertEqual(login("", "ivanov").ok("GET", "/api/auth/me")["user"]["login"], "ivanov")
        self.assertEqual(t.ok("GET", f"/api/t/groups/{self.w.g1}/deleted-students")["rows"], [])
        # история карточки и audit_log
        hist = [x["action"] for x in t.ok("GET", f"/api/t/students/{ids['ivanov']}/account")["account"]["history"]] \
            if t.get(f"/api/t/students/{ids['ivanov']}/account")[0] == 200 else \
            [x["action"] for x in t.ok("GET", f"/api/t/students/{ids['ivanov']}")["account"]["history"]]
        self.assertIn("student_deleted", hist)
        self.assertIn("student_restored", hist)
        acts = [r[0] for r in self.w.q("SELECT action FROM audit_log ORDER BY id")]
        self.assertIn("students_delete", acts)
        self.assertIn("students_restore", acts)

    def test_mass_restore_and_purge_with_word(self):
        _, _, ids = self.setup_students()
        t = self.teacher()
        both = [ids["ivanov"], ids["petrova"]]
        t.ok("POST", "/api/t/students/delete", {"ids": both})
        self.assertEqual(t.ok("GET", f"/api/t/groups/{self.w.g1}/table")["rows"], [])
        self.assertEqual(t.ok("POST", "/api/t/students/restore", {"ids": both})["restored"], 2)
        self.assertEqual(len(t.ok("GET", f"/api/t/groups/{self.w.g1}/table")["rows"]), 2)
        # «Удалить навсегда» — только из корзины и только со словом
        self.assertEqual(t.post("/api/t/students/purge", {"ids": [ids["ivanov"]], "confirm": "УДАЛИТЬ"})[0], 403)
        t.ok("POST", "/api/t/students/delete", {"ids": [ids["ivanov"]]})
        self.assertEqual(t.post("/api/t/students/purge", {"ids": [ids["ivanov"]], "confirm": "удали"})[0], 400)
        self.assertEqual(t.ok("POST", "/api/t/students/purge", {"ids": [ids["ivanov"]], "confirm": " удалить "})["purged"], 1)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM user WHERE id = ?", ids["ivanov"])[0][0], 0)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt WHERE user_id = ?", ids["ivanov"])[0][0], 0)
        self.assertGreater(self.w.q("SELECT COUNT(*) FROM attempt WHERE user_id = ?", ids["petrova"])[0][0], 0)
        log = {r[0]: json.loads(r[1]) for r in self.w.q("SELECT action, details_json FROM audit_log WHERE action LIKE 'students_%'")}
        self.assertEqual(log["students_purge"]["ids"], [ids["ivanov"]])
        self.assertNotIn("Иванов", json.dumps(log, ensure_ascii=False))
        # логин освободился — можно зарегистрироваться заново
        self.student(login_="ivanov")

    def test_register_with_deleted_login_hints_restore(self):
        _, _, ids = self.setup_students()
        t = self.teacher()
        t.ok("POST", "/api/t/students/delete", {"ids": [ids["ivanov"]]})
        st, js = Client().post("/api/auth/register", {"name": {"last": "Иванов", "first": "Иван"}, "group": "52-55",
                                                      "login": "ivanov", "password": PW, "password2": PW})
        self.assertEqual(st, 409)
        self.assertIn("восстановить", js["error"]["message"])

    def test_autopurge_off_by_default_and_when_on(self):
        core.clock = at(2026, 1, 10, 9, 0)
        _, _, ids = self.setup_students()
        t = self.teacher()
        t.ok("POST", "/api/t/students/delete", {"ids": [ids["ivanov"]]})
        core.clock = at(2026, 9, 1, 9, 0)     # прошло > 180 дней
        t = self.teacher()
        self.assertEqual(len(t.ok("GET", "/api/t/groups/all/deleted-students")["rows"]), 1)   # выключено — не трогаем
        old = config.TRASH_AUTOPURGE
        config.TRASH_AUTOPURGE = True
        self.addCleanup(setattr, config, "TRASH_AUTOPURGE", old)
        self.assertEqual(t.ok("GET", "/api/t/groups/all/deleted-students")["rows"], [])
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM user WHERE id = ?", ids["ivanov"])[0][0], 0)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM audit_log WHERE action = 'students_purge_auto'")[0][0], 1)


class MigrationV6(Base):
    def test_v5_db_migrates_and_keeps_users(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "old.db"
            con = db.connect(p)
            for i, m in enumerate(db.MIGRATIONS[:5]):   # до v5 включительно
                if callable(m):
                    m(con)
                else:
                    con.executescript(m)
                con.execute(f"PRAGMA user_version = {i + 1}")
                con.commit()
            con.execute("INSERT INTO study_group(name) VALUES ('52-55')")
            con.execute("INSERT INTO user(login, role, group_id, last_name, first_name, pw_hash, created_at) "
                        "VALUES ('old', 'student', 1, 'Старый', 'Студент', 'x', '2026-01-01T00:00:00Z')")
            con.commit()
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 5)
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))
            self.assertGreaterEqual(len(db.MIGRATIONS), 6)   # §22: v7 и дальше
            row = con.execute("SELECT login, deleted_at, deleted_by FROM user").fetchone()
            self.assertEqual((row["login"], row["deleted_at"], row["deleted_by"]), ("old", None, None))
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))   # повторно — ничего
            con.close()
        self.assertIsInstance(sqlite3.sqlite_version, str)

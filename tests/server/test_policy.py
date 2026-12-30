"""§24 (правка 31.12): ФИО только буквами, правило паролей — одно для регистрации, смены, ссылки сброса и пароля
от преподавателя. Общие случаи с клиентом — tests/fixtures/policy-cases.json (tests/web/policy.test.ts)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from server import policy, security
from tests.server.helpers import PW, Client, login
from tests.server.test_api import Base

CASES = json.loads((Path(__file__).resolve().parent.parent / "fixtures" / "policy-cases.json").read_text(encoding="utf-8"))
SQLI = ["' OR '1'='1", "x'); DROP TABLE user;--", "Иванов; DELETE FROM user", "%' UNION SELECT pw_hash FROM user --"]
XSS = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "Анна\"><svg onload=alert(1)>", "javascript:alert(1)"]


class Rules(unittest.TestCase):
    def test_shared_cases(self):
        for c in CASES["passwords"]:
            self.assertEqual(policy.password_problems(c["pw"], c["login"], c["names"]), c["problems"], c["pw"])
        for c in CASES["names"]:
            self.assertEqual(policy.normalize_name(c["in"]), c["norm"], c["in"])
            self.assertEqual(policy.name_problem(c["in"], "Фамилия"), c["message"], c["in"])

    def test_common_list_loaded(self):
        common = policy.common_passwords()
        self.assertGreater(len(common), 9000)
        for p in ("qwerty", "password", "12345678", "йцукен", "пароль", "gfhjkm"):
            self.assertIn(p, common)

    def test_temp_password_passes(self):
        for _ in range(100):
            self.assertEqual(policy.password_problems(security.temp_password(login="ivanov", names=("Иванов", "Иван"))), [])

    def test_messages_human(self):
        self.assertEqual(policy.password_message(["length", "upper"]), "Пароль — не короче 8 символов; не хватает: заглавной буквы.")
        self.assertIn("распространённый", policy.password_message(["common"]))


class Endpoints(Base):
    def test_register_name_rules_and_normalization(self):
        body = {"group": "52-55", "login": "ivanov", "password": PW, "password2": PW}
        for bad in ("4545", "Иванов2", "Анна_Мария", "-Анна", "Анна--Мария", *SQLI, *XSS):
            for key in ("last", "first", "middle"):
                name = {"last": "Иванов", "first": "Иван", "middle": None, key: bad}
                st, js = Client().post("/api/auth/register", {**body, "name": name})
                self.assertEqual((st, js["error"]["field"]), (400, f"name.{key}"), (key, bad))
                self.assertNotIn("_", js["error"]["message"].split(":")[0])       # текст для человека
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM user WHERE login = 'ivanov'")[0][0], 0)
        js = Client().ok("POST", "/api/auth/register", {**body, "name": {"last": "  римский -  Корсаков ", "first": "О’Нил", "middle": "Ёжиков"}})
        self.assertEqual(js["user"]["name"], {"last": "римский-Корсаков", "first": "О'Нил", "middle": "Ёжиков"})

    def test_register_password_rules(self):
        base = {"group": "52-55", "login": "petrov.p", "name": {"last": "Петров", "first": "Пётр"}}
        for pw, code in (("Abcdefg1", "special"), ("abcdef1!", "upper"), ("ABCDEF1!", "lower"), ("Abcdefg!", "digit"),
                         ("Ab1!", "length"), ("Qwerty123!", "common"), ("Йцукен-фыва1", "sequence"), ("Zz9!zzzz", "repeat"),
                         ("Petrov-2007!", "personal"), ("Petr.P-2007!", "personal")):
            st, js = Client().post("/api/auth/register", {**base, "password": pw, "password2": pw})
            self.assertEqual((st, js["error"]["field"]), (400, "password"), pw)
            self.assertIn(code, js["error"]["problems"], pw)
            self.assertNotIn(code, js["error"]["message"])                  # без внутренних кодов в тексте
        Client().ok("POST", "/api/auth/register", {**base, "password": "Гайка-Шпиль-7", "password2": "Гайка-Шпиль-7"})

    def test_same_rule_change_reset_teacher(self):
        t = self.teacher()
        c = t.ok("POST", f"/api/t/groups/{self.w.g1}/students", {"students": [{"last": "Ёлкина", "first": "Анна", "login": "elkina"}]})["created"][0]
        self.assertEqual(policy.password_problems(c["tempPassword"]), [])
        # преподаватель задаёт пароль
        st, js = t.post(f"/api/t/students/{c['id']}/password", {"password": "elkina-123"})
        self.assertEqual((st, js["error"]["field"]), (400, "password"))
        st, js = t.post(f"/api/t/students/{c['id']}/password", {"password": "Elkina-2026!"})
        self.assertIn("personal", js["error"]["problems"])
        t.ok("POST", f"/api/t/students/{c['id']}/password", {"password": "Гайка-Шпиль-7"})
        # студент меняет
        s = login("", "elkina", "Гайка-Шпиль-7")
        st, js = s.post("/api/auth/change-password", {"oldPassword": "Гайка-Шпиль-7", "newPassword": "Password1!"})
        self.assertEqual((st, js["error"]["field"]), (400, "newPassword"))
        self.assertIn("common", js["error"]["problems"])
        s.ok("POST", "/api/auth/change-password", {"oldPassword": "Гайка-Шпиль-7", "newPassword": "Винт-Шуруп-8"})
        # ссылка сброса
        tok = t.ok("POST", f"/api/t/students/{c['id']}/reset-link")["token"]
        st, js = Client().post("/api/auth/reset", {"token": tok, "newPassword": "Anna-Elkina-1"})
        self.assertIn("personal", js["error"]["problems"])
        Client().ok("POST", "/api/auth/reset", {"token": tok, "newPassword": "Болт-Гайка-9"})   # ссылка не сгорела от ошибки
        login("", "elkina", "Болт-Гайка-9")

    def test_teacher_patch_name_rules(self):
        t = self.teacher()
        sid = t.ok("POST", f"/api/t/groups/{self.w.g1}/students", {"students": [{"last": "Ёлкина", "first": "Анна"}]})["created"][0]["id"]
        for bad in ("Ёлкина1", *SQLI, *XSS):
            st, js = t.call("PATCH", f"/api/t/students/{sid}", {"name": {"last": bad}})
            self.assertEqual((st, js["error"]["field"]), (400, "name.last"), bad)
        t.ok("PATCH", f"/api/t/students/{sid}", {"name": {"last": "Ёлкина-Палкина", "middle": " "}})
        self.assertEqual(tuple(self.w.q("SELECT last_name, middle_name FROM user WHERE id = ?", sid)[0]), ("Ёлкина-Палкина", None))
        st, js = t.call("POST", f"/api/t/groups/{self.w.g1}/students", {"students": [{"last": "Ок", "first": "Анна1"}]})
        self.assertEqual((st, js["error"]["field"]), (400, "students.0.first"))


if __name__ == "__main__":
    unittest.main()

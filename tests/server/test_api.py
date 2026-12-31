"""API сервера: каждый эндпоинт CONTRACT.md §4 и §11.6, права ролей, блокировка, удаление, поиск ё/е,
формат группы, лестница ТАКТ, аттестация и акт, отсутствие ключей ответов в ответах студенту."""
import contextlib
import io
import json
import os
import re
import unittest
from datetime import timedelta
from pathlib import Path

from server import app as appmod
from server import core, db, static
from server.manage import main as manage_main
from tests.server.helpers import PW, Client, World, login, register

# ключи, которых НЕТ в ответах студенту (ключи ответов, имена зон find, факты diag)
FORBIDDEN_KEYS = {"targets", "accept", "byte", "facts", "mustInspect", "zoneNames",
                  "answer", "defaultError", "errors", "takt1", "tol", "number", "hex", "okText"}


def walk_keys(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, path
            yield from walk_keys(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_keys(v, path)


class Base(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.addCleanup(self.w.close)
        self.addCleanup(setattr, core, "clock", core._utcnow)
        self.seen: list = []  # все ответы студентам — для проверки утечек

    def teacher(self, login_="petrov"):
        return login("", login_)

    def student(self, group="52-55", login_="ivanov", last="Иванов", first="Иван", middle=None):
        return register(group, login_, last, first, middle)

    def open_exam(self, t, gid, minutes=None, chapter="ch1"):
        """§26: аттестацию открывает преподаватель расписанием («Открыть сейчас», «закрыть через N минут»)."""
        closes = core.iso(core.now_dt() + timedelta(minutes=minutes)) if minutes else None
        return t.ok("PUT", "/api/t/schedule", {"group": gid, "chapter": chapter,
                                                "rows": [{"kind": "exam", "target": chapter, "state": "open", "closesAt": closes}]})

    def s_ok(self, c, method, path, body=None):
        js = c.ok(method, path, body)
        self.seen.append(js)
        return js

    def play_wo(self, c, wo="wo-1.3", wrong_first=0):
        """Проходит наряд; wrong_first — сколько раз ошибиться на первом задании."""
        run = self.s_ok(c, "POST", f"/api/work-orders/{wo}/run", {})["run"]
        n_wrong = wrong_first
        while True:
            nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
            if nx.get("done"):
                return nx["run"]
            aid = nx["attempt"]["id"]
            if nx["attempt"]["task"]["engine"] == "diag":
                for p in self.w.bank().item(nx["attempt"]["task"]["key"], self.w.q(
                        "SELECT instance_no FROM attempt WHERE id = ?", aid)[0][0])["answer"]["mustInspect"]:
                    self.s_ok(c, "POST", f"/api/attempts/{aid}/inspect", {"pointId": p})
            resp = self.w.wrong_response(aid) if n_wrong > 0 else self.w.correct_response(aid)
            n_wrong -= 1
            r = self.s_ok(c, "POST", f"/api/attempts/{aid}/answer", {"response": resp, "actions": []})
            while r.get("retry") and n_wrong > 0:
                aid = r["retry"]["attemptId"]
                r = self.s_ok(c, "POST", f"/api/attempts/{aid}/answer",
                              {"response": self.w.wrong_response(aid), "actions": []})
                n_wrong -= 1
            if r.get("retry"):
                aid = r["retry"]["attemptId"]
                self.s_ok(c, "POST", f"/api/attempts/{aid}/answer", {"response": self.w.correct_response(aid), "actions": []})

    def assert_no_answers(self):
        target_names = set()
        b = self.w.bank()
        for (key, inst), item in b.items.items():
            for zid in item["answer"].get("targets", []):
                target_names.add(b.zone_name(item["photo"], zid))
        for js in self.seen:
            for k, path in walk_keys(js):
                self.assertNotIn(k, FORBIDDEN_KEYS, f"ключ ответа «{k}» в {path}: {json.dumps(js, ensure_ascii=False)[:300]}")
            text = json.dumps(js, ensure_ascii=False)
            # в payload задания нет ключей correct/pairs (там — верные ответы choice/match); в RunState «correct» — счётчик
            if "attempt" in js:
                for k, path in walk_keys(js["attempt"].get("payload", {})):
                    self.assertNotIn(k, {"correct", "pairs", "value", "cause", "action"}, path)
            # имя целевой зоны может прийти только в feedback.marks (куда кликнул сам студент), не в задании
            if "attempt" in js and "payload" in js["attempt"]:
                for n in target_names:
                    self.assertNotIn(n, json.dumps(js["attempt"], ensure_ascii=False))
            self.assertNotIn("answer_json", text)


# ---------------------------------------------------------------- вход и регистрация
class Auth(Base):
    def test_register_validation_and_login_without_group(self):
        c = Client()
        body = {"name": {"last": "Иванов", "first": "Иван"}, "group": "5255", "login": "ivanov",
                "password": PW, "password2": PW}
        st, js = c.post("/api/auth/register", body)
        self.assertEqual((st, js["error"]["code"], js["error"]["field"]), (400, "bad_request", "group"))
        for bad_group in ("52_55", "5-55", "52-555", "ab-cd", "", None):
            st, js = c.post("/api/auth/register", {**body, "group": bad_group})
            self.assertEqual(st, 400, bad_group)
        st, js = c.post("/api/auth/register", {**body, "group": "99-99"})
        self.assertEqual((st, js["error"]["code"]), (404, "not_found"))
        st, js = c.post("/api/auth/register", {**body, "group": "52-55", "password2": "другой-пароль"})
        self.assertEqual(js["error"]["field"], "password2")
        st, js = c.post("/api/auth/register", {**body, "group": "52-55", "password": "short", "password2": "short"})
        self.assertEqual(js["error"]["field"], "password")
        st, js = c.post("/api/auth/register", {**body, "group": "52-55", "login": "и"})
        self.assertEqual(js["error"]["field"], "login")
        st, js = c.post("/api/auth/register", {**body, "group": "52-55", "name": {"last": "", "first": "Иван"}})
        self.assertEqual(js["error"]["field"], "name.last")
        st, js = c.post("/api/auth/register", {**body, "group": "52-55"})
        self.assertEqual(st, 200)
        self.assertEqual(js["user"]["group"]["name"], "52-55")
        self.assertFalse(js["user"]["mustChangePassword"])
        self.assertEqual(c.get("/api/auth/me")[1]["user"]["login"], "ivanov")
        # §12: логин уникален для всех — в той же и в другой группе занят (без учёта регистра)
        st, js = Client().post("/api/auth/register", {**body, "group": "52-55", "login": "IVANOV"})
        self.assertEqual((st, js["error"]["code"], js["error"]["field"]), (409, "conflict", "login"))
        st, js = Client().post("/api/auth/register", {**body, "group": "53-55", "name": {"last": "Иванов", "first": "Пётр"}})
        self.assertEqual((st, js["error"]["code"]), (409, "conflict"))
        st, js = Client().post("/api/auth/register", {**body, "group": "53-55", "login": "petrov"})  # логин сотрудника
        self.assertEqual(st, 409)
        # вход = логин + пароль, без группы; поле group старых клиентов игнорируется
        a = Client()
        st, js = a.post("/api/auth/login", {"login": "Ivanov", "password": PW})
        self.assertEqual((st, js["user"]["name"]["first"], js["user"]["group"]["name"]), (200, "Иван", "52-55"))
        st, js = Client().post("/api/auth/login", {"group": "54-55", "login": "ivanov", "password": PW})
        self.assertEqual(st, 200)
        st, js = Client().post("/api/auth/login", {"login": "ivanov", "password": "чужой-пароль"})
        self.assertEqual((st, js["error"]["code"]), (401, "bad_credentials"))
        st, js = Client().post("/api/auth/login", {"login": "ivanov"})
        self.assertEqual(st, 400)

    def test_register_flat_fields(self):
        c = Client()
        st, js = c.post("/api/auth/register", {"group": "52-55", "last": "Орлова", "first": "Вера", "middle": None,
                                                "login": "orlova", "password": PW})
        self.assertEqual((st, js["user"]["name"]["last"]), (200, "Орлова"))

    def test_registration_can_be_closed(self):
        os.environ["KSIK_REGISTRATION"] = "0"
        self.addCleanup(os.environ.pop, "KSIK_REGISTRATION")
        st, js = Client().post("/api/auth/register", {"name": {"last": "А", "first": "Б"}, "group": "52-55",
                                                      "login": "abc", "password": PW, "password2": PW})
        self.assertEqual((st, js["error"]["code"]), (403, "forbidden"))

    def test_teacher_login_logout_me(self):
        c = Client()
        self.assertEqual(c.get("/api/auth/me")[0], 401)
        st, js = c.post("/api/auth/login", {"group": None, "login": "petrov", "password": PW})
        self.assertEqual(st, 200)
        self.assertEqual((js["user"]["role"], js["user"]["group"]), ("teacher", None))
        self.assertIn("ksik_sid", c.jar)
        self.assertIn("HttpOnly", c.header("Set-Cookie"))
        self.assertIn("SameSite=Strict", c.header("Set-Cookie"))  # §22
        self.assertEqual(c.post("/api/auth/logout")[0], 200)
        self.assertNotIn("ksik_sid", c.jar)
        self.assertEqual(c.get("/api/auth/me")[0], 401)

    def test_production_cookie_is_host_prefixed_and_secure(self):
        os.environ["KSIK_DEV"] = "0"
        self.addCleanup(os.environ.__setitem__, "KSIK_DEV", "1")
        c = Client()
        c.post("/api/auth/login", {"group": "", "login": "petrov", "password": PW})
        sc = c.header("Set-Cookie")
        self.assertTrue(sc.startswith("__Host-sid="), sc)
        self.assertIn("Secure", sc)
        self.assertIn("Path=/", sc)
        self.assertNotIn("Domain", sc)
        self.assertEqual(c.get("/api/auth/me")[0], 200)

    def test_lockout_after_5_failures(self):
        self.student()
        c = Client()
        for i in range(4):
            st, js = c.post("/api/auth/login", {"group": "52-55", "login": "ivanov", "password": "wrong-pass"})
            self.assertEqual((st, js["error"]["code"]), (401, "bad_credentials"))
        st, js = c.post("/api/auth/login", {"group": "52-55", "login": "ivanov", "password": "wrong-pass"})
        self.assertEqual((st, js["error"]["code"]), (423, "locked"))
        st, js = c.post("/api/auth/login", {"group": "52-55", "login": "ivanov", "password": PW})
        self.assertEqual(st, 423)
        self.assertGreater(js["error"]["retryAfterSec"], 0)
        later = core.now_dt() + timedelta(minutes=6)
        core.clock = lambda: later
        self.assertEqual(c.post("/api/auth/login", {"group": "52-55", "login": "ivanov", "password": PW})[0], 200)
        # одно сообщение на любой промах: нет такого логина — тот же код
        st, js = Client().post("/api/auth/login", {"group": "52-55", "login": "nobody", "password": "x"})
        self.assertEqual(js["error"]["code"], "bad_credentials")

    def test_change_password_and_must_change_gate(self):
        t = self.teacher()
        created = t.ok("POST", f"/api/t/groups/{self.w.g1}/students",
                       {"students": [{"last": "Петрова", "first": "Мария", "middle": "Ивановна"}]})["created"][0]
        self.assertEqual(created["login"], "petrova.mi")
        self.assertEqual(len(created["tempPassword"]), 10)   # §24: проходит правило паролей
        # §12: пароль от преподавателя — сменить предлагается, но не обязательно
        s = Client()
        st, js = s.post("/api/auth/login", {"login": created["login"], "password": created["tempPassword"]})
        self.assertFalse(js["user"]["mustChangePassword"])
        self.assertTrue(js["user"]["passwordFromTeacher"])
        self.assertEqual(s.get("/api/chapters")[0], 200)
        st, js = s.post("/api/auth/change-password", {"oldPassword": "bad", "newPassword": "Новый-Пароль-1"})
        self.assertEqual(st, 401)
        st, js = s.post("/api/auth/change-password", {"oldPassword": created["tempPassword"], "newPassword": "123"})
        self.assertEqual((st, js["error"]["field"]), (400, "newPassword"))
        s.ok("POST", "/api/auth/change-password", {"oldPassword": created["tempPassword"], "newPassword": "Новый-Пароль-1"})
        self.assertFalse(s.get("/api/auth/me")[1]["user"]["passwordFromTeacher"])
        login("52-55", created["login"], "Новый-Пароль-1")
        # шлюз mustChangePassword остаётся для учёток с флагом (сотрудник с первичным паролем)
        self.w.con.execute("UPDATE user SET must_change_pw = 1 WHERE login = 'petrova.mi'")
        self.w.con.commit()
        st, js = s.get("/api/chapters")
        self.assertEqual((st, js["error"]["code"]), (403, "must_change_password"))
        s.ok("POST", "/api/auth/change-password", {"oldPassword": "Новый-Пароль-1", "newPassword": "Новый-Пароль-2"})
        self.assertEqual(s.get("/api/chapters")[0], 200)

    def test_csrf_on_every_mutation(self):
        c = self.student()
        st, js = c.call("POST", "/api/work-orders/wo-1.3/run", {}, headers={"X-KSIK": None})
        self.assertEqual((st, js["error"]["code"]), (403, "csrf"))
        st, js = c.call("POST", "/api/work-orders/wo-1.3/run", {}, headers={"Origin": "https://evil.example"})
        self.assertEqual((st, js["error"]["code"]), (403, "csrf"))
        st, js = c.call("PUT", "/api/t/students/1/variant", {}, headers={"X-KSIK": None})
        self.assertEqual(st, 403)

    def test_session_expires_when_idle(self):
        c = self.student()
        later = core.now_dt() + timedelta(hours=2, minutes=1)
        core.clock = lambda: later
        self.assertEqual(c.get("/api/auth/me")[0], 401)


# ---------------------------------------------------------------- студент
class Student(Base):
    def test_chapters_and_detail(self):
        c = self.student()
        chs = self.s_ok(c, "GET", "/api/chapters")["chapters"]
        self.assertEqual(chs[0]["id"], "ch1")
        self.assertEqual([x["no"] for x in chs], sorted(x["no"] for x in chs))
        self.assertTrue(any(x["id"].startswith("plan-") and x["state"] in ("locked", "soon") for x in chs))
        d = self.s_ok(c, "GET", "/api/chapters/ch1")["chapter"]
        self.assertEqual(d["pk"], ["ПК 3.1"])
        wo = d["sections"][2]["workOrders"][0]
        self.assertEqual((wo["id"], wo["status"], wo["closedAt"]), ("wo-1.3", "not_started", None))
        self.assertEqual(c.get("/api/chapters/ch99")[0], 404)
        self.assert_no_answers()

    def test_takt_ladder_returns_and_closing(self):
        c = self.student()
        run = self.s_ok(c, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        again = self.s_ok(c, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        self.assertEqual(run["id"], again["id"])  # продолжить незакрытый
        nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
        att = nx["attempt"]
        self.assertEqual(self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})["attempt"]["id"], att["id"])
        self.assertEqual(att["payload"], {"mode": "single"})  # зон find нет
        self.assertEqual(att["hintLevel"], 0)
        first_variant = att["variant"]
        # ошибка 1: level 1, отметки с именем зоны, retry
        acts = [{"seq": 1, "kind": "zoom", "tMs": 500, "zoom": 2}, {"seq": 2, "kind": "click", "tMs": 4100, "x": 0.9,
                                                                    "y": 0.67, "zoom": 2}]
        r1 = self.s_ok(c, "POST", f"/api/attempts/{att['id']}/answer", {"response": self.w.wrong_response(att["id"]),
                                                                         "actions": acts})
        self.assertEqual((r1["result"], r1["feedback"]["level"], r1["requeued"]), ("wrong", 1, False))
        self.assertEqual(r1["feedback"]["marks"], [{"index": 1, "verdict": "miss", "zoneName": "разъёмы SATA"}])
        self.assertEqual(r1["retry"]["hintLevel"], 1)
        # повтор того же ответа — тот же результат (идемпотентно), другой ответ — конфликт
        rep = self.s_ok(c, "POST", f"/api/attempts/{att['id']}/answer", {"response": self.w.wrong_response(att["id"]),
                                                                          "actions": acts})
        self.assertTrue(rep["replayed"])
        self.assertEqual(rep["retry"], r1["retry"])
        st, js = c.post(f"/api/attempts/{att['id']}/answer", {"response": self.w.correct_response(att["id"]), "actions": []})
        self.assertEqual((st, js["error"]["code"]), (409, "conflict"))
        # клики сохранены: x, y, масштаб, время, зона попадания
        rows = self.w.q("SELECT * FROM action WHERE attempt_id = ? ORDER BY seq", att["id"])
        self.assertEqual([(r["kind"], r["t_ms"], r["zoom"]) for r in rows], [("zoom", 500, 2.0), ("click", 4100, 2.0)])
        self.assertEqual((rows[1]["x"], rows[1]["y"], rows[1]["zone_id"]), (0.9, 0.67, "sata"))
        # ошибка 2: level 2 + focus
        a2 = r1["retry"]["attemptId"]
        r2 = self.s_ok(c, "POST", f"/api/attempts/{a2}/answer", {"response": self.w.wrong_response(a2), "actions": []})
        self.assertEqual(r2["feedback"]["level"], 2)
        self.assertEqual(set(r2["feedback"]["focus"]), {"x", "y", "w", "h"})
        entry = self.w.bank().error_codes.get(r2["errorCode"])  # тексты ступеней — из словаря МЕТОДИСТА errors.json
        if entry and entry.get("takt", {}).get("2"):
            self.assertIn(entry["takt"]["2"], r2["feedback"]["text"])
        # ошибка 3: level 3 + лекция, возврат в конец очереди другим вариантом
        a3 = r2["retry"]["attemptId"]
        self.assertEqual(self.w.q("SELECT hint_level FROM attempt WHERE id = ?", a3)[0][0], 2)
        r3 = self.s_ok(c, "POST", f"/api/attempts/{a3}/answer", {"response": self.w.wrong_response(a3), "actions": []})
        self.assertEqual((r3["feedback"]["level"], r3["requeued"], r3["retry"]), (3, True, None))
        self.assertIn("label", r3["feedback"]["lecture"])
        self.assertEqual((r3["run"]["returns"], r3["run"]["total"]), (1, 3))
        # верный ответ не раскрыт ни на одной ступени
        for r in (r1, r2, r3):
            self.assertNotIn("PCIe x16 (верхний)", json.dumps(r["feedback"], ensure_ascii=False))
        # второе задание верно, потом возврат
        nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
        a = nx["attempt"]["id"]
        ok = self.s_ok(c, "POST", f"/api/attempts/{a}/answer", {"response": self.w.correct_response(a), "actions": []})
        self.assertEqual((ok["result"], ok["feedback"]["level"]), ("correct", 0))
        self.assertTrue(ok["feedback"]["text"].startswith("Верно"))
        nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
        self.assertTrue(nx["attempt"]["isReturn"])
        self.assertNotEqual(nx["attempt"]["variant"], first_variant)
        a = nx["attempt"]["id"]
        fin = self.s_ok(c, "POST", f"/api/attempts/{a}/answer", {"response": self.w.correct_response(a), "actions": []})
        self.assertEqual(fin["run"]["status"], "closed")
        self.assertEqual(fin["run"]["firstTryPct"], 50)
        done = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
        self.assertTrue(done["done"])
        wo = self.s_ok(c, "GET", "/api/chapters/ch1")["chapter"]["sections"][2]["workOrders"][0]
        self.assertEqual(wo["status"], "closed")
        self.assertRegex(wo["closedAt"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(self.s_ok(c, "GET", f"/api/runs/{run['id']}")["run"]["status"], "closed")
        st, js = c.post(f"/api/attempts/{a}/answer", {"response": self.w.wrong_response(a), "actions": []})
        self.assertEqual(st, 409)
        self.assert_no_answers()

    def test_all_work_orders_and_diag_inspect(self):
        from server import locks   # §17 закрытие на 80 % проверяет test_lock.py; здесь — механика «Пройти заново»
        self.addCleanup(setattr, locks, "LOCK_PCT", locks.LOCK_PCT)
        locks.LOCK_PCT = 101
        c = self.student()
        for wo in ("wo-1.1", "wo-1.2", "wo-1.3"):
            self.assertEqual(self.play_wo(c, wo)["status"], "closed", wo)
        chs = self.s_ok(c, "GET", "/api/chapters")["chapters"]
        self.assertEqual(chs[0]["progressPct"], 100)
        # diag: без осмотра — E-DIAG-NOINSPECT; осмотр открывает факт и пишется действием
        # (§14.2: закрытый наряд — новое прохождение только через «Пройти заново»)
        self.assertEqual(self.s_ok(c, "POST", "/api/work-orders/wo-1.2/run", {})["run"]["status"], "closed")
        run = self.s_ok(c, "POST", "/api/work-orders/wo-1.2/retake", {})["run"]
        self.assertEqual(run["pass"], 2)
        att = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})["attempt"]
        self.assertEqual(att["task"]["engine"], "diag")
        r = self.s_ok(c, "POST", f"/api/attempts/{att['id']}/answer",
                      {"response": self.w.correct_response(att["id"]), "actions": []})
        self.assertEqual(r["errorCode"], "E-DIAG-NOINSPECT")
        a2 = r["retry"]["attemptId"]
        f = self.s_ok(c, "POST", f"/api/attempts/{a2}/inspect", {"pointId": "rx"})["fact"]
        self.assertEqual((f["pointId"], f["norm"]), ("rx", False))
        self.assertTrue(f["text"])
        self.assertEqual(c.post(f"/api/attempts/{a2}/inspect", {"pointId": "nope"})[0], 400)
        self.s_ok(c, "POST", f"/api/attempts/{a2}/inspect", {"pointId": "tx"})
        self.s_ok(c, "POST", f"/api/attempts/{a2}/inspect", {"pointId": "tx"})  # повтор не дублирует
        self.assertEqual(len(self.w.q("SELECT * FROM action WHERE attempt_id = ? AND kind = 'inspect'", a2)), 2)
        r = self.s_ok(c, "POST", f"/api/attempts/{a2}/answer", {"response": self.w.correct_response(a2), "actions": []})
        self.assertEqual(r["result"], "correct")
        # осмотр в задании не-diag — 400
        nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
        self.assertEqual(c.post(f"/api/attempts/{nx['attempt']['id']}/inspect", {"pointId": "rx"})[0], 400)
        self.assert_no_answers()

    def test_endless_round_until_100(self):
        c = self.student()
        run = self.s_ok(c, "POST", "/api/chapters/ch1/endless", {})["run"]
        self.assertEqual(run["mode"], "endless")
        pool = len(self.w.bank().chapter("ch1")["endless"]["tasks"])
        self.assertEqual(run["total"], min(10, pool))
        nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
        a = nx["attempt"]["id"]
        r = self.s_ok(c, "POST", f"/api/attempts/{a}/answer", {"response": self.w.wrong_response(a), "actions": []})
        self.assertTrue(r["requeued"])
        self.assertIsNone(r["retry"])
        self.assertEqual(r["run"]["total"], run["total"] + 1)
        while True:
            nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
            if nx.get("done"):
                break
            a = nx["attempt"]["id"]
            self.s_ok(c, "POST", f"/api/attempts/{a}/answer", {"response": self.w.correct_response(a), "actions": []})
        self.assertEqual(nx["run"]["status"], "closed")
        self.assertEqual(nx["run"]["correct"], run["total"])
        nxt = self.s_ok(c, "POST", "/api/chapters/ch1/endless", {})["run"]
        self.assertNotEqual(nxt["id"], run["id"])  # новый раунд
        self.assert_no_answers()

    def test_validation_events_flags_and_foreign_access(self):
        c = self.student()
        other = self.student("52-55", "smirnov", "Смирнов", "Олег")
        run = self.s_ok(c, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        att = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})["attempt"]
        for bad_body in ({"response": {"marks": [{"x": 2, "y": 0.1}]}}, {"response": "x"},
                         {"response": {"marks": []}, "actions": [{"seq": 1, "kind": "hack", "tMs": 1}]},
                         {"response": {"marks": []}, "actions": [{"seq": 1, "kind": "click", "tMs": 1}] * 2}):
            self.assertEqual(c.post(f"/api/attempts/{att['id']}/answer", bad_body)[0], 400, bad_body)
        # чужое прохождение и попытка — 404
        self.assertEqual(other.get(f"/api/runs/{run['id']}")[0], 404)
        self.assertEqual(other.post(f"/api/runs/{run['id']}/next")[0], 404)
        self.assertEqual(other.post(f"/api/attempts/{att['id']}/answer", {"response": {"marks": []}})[0], 404)
        # события поведения → флаги (tab_visible не пишется)
        self.s_ok(c, "POST", f"/api/runs/{run['id']}/events", {"events": [
            {"kind": "tab_hidden", "at": "2026-12-22T10:00:00Z"}, {"kind": "tab_visible", "at": "2026-12-22T10:00:05Z"},
            {"kind": "copy", "at": "bad"}]})
        self.assertEqual(sorted(r["kind"] for r in self.w.q("SELECT kind FROM flag")), ["copy", "tab_hidden"])
        self.assertEqual(c.post(f"/api/runs/{run['id']}/events", {"events": [{"kind": "hack"}]})[0], 400)
        # слишком быстрый ответ на фото → флаг too_fast; 5 промахов кликами → spray
        clicks = [{"seq": i, "kind": "click", "tMs": 100 + i, "x": 0.01, "y": 0.01 + i / 100} for i in range(5)]
        self.s_ok(c, "POST", f"/api/attempts/{att['id']}/answer", {"response": self.w.wrong_response(att["id"]),
                                                                    "actions": clicks})
        kinds = {r["kind"] for r in self.w.q("SELECT kind FROM flag WHERE attempt_id = ?", att["id"])}
        self.assertIn("too_fast", kinds)
        self.assertIn("spray", kinds)


# ---------------------------------------------------------------- аттестация и акт
class Exam(Base):
    def test_full_exam_act_oral(self):
        s = self.student()
        stranger = self.student("54-55", "kuznetsov", "Кузнецов", "Ян")
        for wo in ("wo-1.1", "wo-1.2", "wo-1.3"):
            self.play_wo(s, wo)
        t = self.teacher()
        # §26: кода нет; без открытия преподавателем аттестация закрыта
        chs = self.s_ok(s, "GET", "/api/chapters")["chapters"]
        self.assertFalse(chs[0]["attestation"]["available"])
        self.assertEqual(chs[0]["attestation"]["access"], {"state": "locked", "opensAt": None, "closesAt": None})
        st, js = s.post("/api/attestation/join", {"chapterId": "ch1"})
        self.assertEqual((st, js["error"]["code"]), (403, "closed"))
        self.assertIn("откроет преподаватель", js["error"]["message"])
        self.assertEqual(t.call("PUT", "/api/t/schedule", {"group": self.w.g3, "chapter": "ch1", "rows": [
            {"kind": "exam", "target": "ch1", "state": "open"}]})[0], 403)  # чужая группа
        self.assertEqual(self.w.q("SELECT name FROM pragma_table_info('exam') WHERE name LIKE '%code%'"), [])
        self.open_exam(t, self.w.g1, minutes=45)
        self.assertEqual(stranger.post("/api/attestation/join", {"chapterId": "ch1"})[1]["error"]["code"], "closed")
        chs = self.s_ok(s, "GET", "/api/chapters")["chapters"]
        self.assertTrue(chs[0]["attestation"]["available"])
        self.assertEqual(chs[0]["attestation"]["access"]["state"], "open")
        ex = self.s_ok(s, "POST", "/api/attestation/join", {"chapterId": "ch1"})["exam"]
        self.assertEqual(ex["chapterId"], "ch1")
        self.assertEqual(self.s_ok(s, "POST", "/api/attestation/join", {"chapterId": "ch1"})["exam"]["id"], ex["id"])
        wrong_once = True
        while True:
            nx = self.s_ok(s, "POST", f"/api/runs/{ex['runId']}/next", {})
            if nx.get("done"):
                break
            a = nx["attempt"]["id"]
            if nx["attempt"]["task"]["engine"] == "diag":
                for p in ("rx", "tx"):
                    self.s_ok(s, "POST", f"/api/attempts/{a}/inspect", {"pointId": p})
            resp = self.w.correct_response(a)
            r = self.s_ok(s, "POST", f"/api/attempts/{a}/answer", {"response": resp, "actions": []})
            self.assertEqual(set(r), {"accepted", "run"})  # без отклика
            self.assertEqual((r["run"]["correct"], r["run"]["firstTryPct"]), (0, None))
        res = self.s_ok(s, "POST", f"/api/attestation/{ex['id']}/finish", {})["result"]
        self.assertEqual((res["scorePct"], res["passed"], res["passPct"]), (100, True, 80))
        self.assertEqual(res["wrong"], [])
        self.assertTrue(res["finishedAt"])
        again = self.s_ok(s, "POST", f"/api/attestation/{ex['id']}/finish", {})["result"]
        self.assertEqual(again, res)
        got = self.s_ok(s, "GET", f"/api/attestation/{ex['id']}")
        self.assertEqual(got["result"]["actId"], res["actId"])
        act = self.s_ok(s, "GET", f"/api/acts/{res['actId']}")["act"]
        self.assertRegex(act["code"], r"^[0-9A-HJKMNP-TV-Z]{5}-[0-9A-HJKMNP-TV-Z]{5}$")
        self.assertEqual((act["group"], act["scorePct"], act["student"]["last"]), ("52-55", 100, "Иванов"))
        self.assertEqual(len(act["oral"]["questions"]), 3)  # pick из oral.json
        self.assertTrue(all("{variant}" not in q and "{instance}" not in q for q in act["oral"]["questions"]))
        self.assertTrue(any(f"{act['variant']:03d}" in q for q in act["oral"]["questions"]))
        self.assertIsNone(act["oral"]["ok"])
        self.assertEqual(stranger.get(f"/api/acts/{res['actId']}")[0], 404)
        self.assertEqual(stranger.get(f"/api/attestation/{ex['id']}")[0], 404)
        # попытка в этой сессии использована; новая сессия — только когда преподаватель закроет и снова откроет
        self.assertEqual(s.post("/api/attestation/join", {"chapterId": "ch1"})[0], 409)
        self.assertFalse(self.s_ok(s, "GET", "/api/chapters")["chapters"][0]["attestation"]["available"])
        # проверка акта преподавателем, устная защита
        chk = t.ok("GET", f"/api/t/acts/check/{act['code'].lower()}")
        self.assertTrue(chk["valid"])
        self.assertEqual(chk["act"]["id"], act["id"])
        self.assertEqual(t.ok("GET", "/api/t/acts/check/AAAAA-AAAAA"), {"valid": False})
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.ok("GET", f"/api/t/acts/check/{act['code']}"), {"valid": True})  # без ПДн чужой группы
        uid = self.w.q("SELECT id FROM user WHERE login = 'ivanov'")[0][0]
        self.assertEqual(t2.call("PUT", f"/api/t/students/{uid}/oral", {"chapterId": "ch1", "points": 4})[0], 404)
        t.ok("PUT", f"/api/t/students/{uid}/oral", {"chapterId": "ch1", "points": 4, "comment": "Ответил уверенно"})
        oral = self.s_ok(s, "GET", f"/api/acts/{res['actId']}")["act"]["oral"]
        self.assertEqual((oral["ok"], oral["status"], oral["enteredPoints"]), (True, "graded", 4))
        self.assertEqual(t.ok("GET", f"/api/acts/{res['actId']}")["act"]["id"], act["id"])
        # подделка строки в БД → код не сходится
        self.w.con.execute("UPDATE exam_attempt SET score_pct = 99 WHERE id = ?", (ex["id"],))
        self.w.con.commit()
        self.assertEqual(t.ok("GET", f"/api/t/acts/check/{act['code']}"), {"valid": False})
        # «Пройдено» в таблице
        row = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")["rows"][0]
        self.assertEqual(row["completedAt"], res["finishedAt"])
        self.assertEqual(row["cells"]["attestation"]["status"], "passed")
        self.assertEqual(self.s_ok(s, "GET", "/api/chapters")["chapters"][0]["completedAt"], res["finishedAt"])
        self.assert_no_answers()

    def test_failed_exam_and_time_window(self):
        s = self.student()
        t = self.teacher()
        self.open_exam(t, self.w.g1, minutes=5)
        ex = s.ok("POST", "/api/attestation/join", {"chapterId": "ch1"})["exam"]
        nx = s.ok("POST", f"/api/runs/{ex['runId']}/next", {})
        a = nx["attempt"]["id"]
        s.ok("POST", f"/api/attempts/{a}/answer", {"response": self.w.wrong_response(a), "actions": []})
        later = core.now_dt() + timedelta(minutes=6)
        core.clock = lambda: later
        self.assertTrue(s.ok("POST", f"/api/runs/{ex['runId']}/next", {})["done"])
        res = s.ok("POST", f"/api/attestation/{ex['id']}/finish", {})["result"]
        self.assertFalse(res["passed"])
        self.assertIsNone(res["actId"])
        self.assertEqual(len(res["wrong"]), res["total"])
        self.assertTrue(all("no" in w and "lecture" in w for w in res["wrong"]))
        self.assertEqual(s.post("/api/attestation/join", {"chapterId": "ch1"})[1]["error"]["code"], "closed")


# ---------------------------------------------------------------- кабинет преподавателя
class Teacher(Base):
    def make_group(self):
        t = self.teacher()
        lst = [{"last": "Ёлкина", "first": "Анна"}, {"last": "Елисеев", "first": "Борис", "middle": "Ёжевич"},
               {"last": "Яковлев", "first": "Семён"}, {"last": "Жуков", "first": "Пётр", "login": "zhukov.p"}]
        created = t.ok("POST", f"/api/t/groups/{self.w.g1}/students", {"students": lst})["created"]
        self.assertEqual([c["login"] for c in created], ["elkina.a", "eliseev.be", "yakovlev.s", "zhukov.p"])
        ids = {c["login"]: c["id"] for c in created}
        for c in created:  # первичный пароль → свой
            cl = Client()
            cl.post("/api/auth/login", {"group": "52-55", "login": c["login"], "password": c["tempPassword"]})
            cl.ok("POST", "/api/auth/change-password", {"oldPassword": c["tempPassword"], "newPassword": PW})
        self.student("53-55", "orlov", "Орлов", "Иван")
        return t, ids

    def test_groups_and_create_group(self):
        t, ids = self.make_group()
        gs = t.ok("GET", "/api/t/groups")["groups"]
        self.assertEqual([(g["name"], g["students"]) for g in gs], [("52-55", 4), ("53-55", 1)])
        self.assertEqual(gs[0]["online"], 4)
        self.assertEqual(gs[0]["blocked"], 0)
        g = t.ok("POST", "/api/t/groups", {"name": "55-56"})["group"]
        self.assertEqual(g["name"], "55-56")
        self.assertEqual(t.post("/api/t/groups", {"name": "55-56"})[0], 409)
        self.assertEqual(t.post("/api/t/groups", {"name": "5556"})[0], 400)
        self.assertEqual(len(t.ok("GET", "/api/t/groups")["groups"]), 3)
        self.assertEqual(len(self.teacher("sidorova").ok("GET", "/api/t/groups")["groups"]), 1)
        self.assertEqual(len(login("", "admin").ok("GET", "/api/t/groups")["groups"]), 4)
        # повторный логин в группе получает суффикс
        c = t.ok("POST", f"/api/t/groups/{self.w.g1}/students", {"students": [{"last": "Ёлкина", "first": "Алла"}]})
        self.assertEqual(c["created"][0]["login"], "elkina.a2")
        self.assertEqual(t.post(f"/api/t/groups/{self.w.g1}/students",
                                {"students": [{"last": "X", "first": "Y", "login": "zhukov.p"}]})[0], 409)

    def test_roles_students_cannot_use_cabinet_and_teachers_see_only_own(self):
        t, ids = self.make_group()
        s = login("52-55", "elkina.a")
        for path in ("/api/t/groups", f"/api/t/groups/{self.w.g1}/table", f"/api/t/students/{ids['elkina.a']}"):
            self.assertEqual(s.get(path)[0], 403, path)
        self.assertEqual(s.post("/api/t/students/delete", {"ids": [ids["yakovlev.s"]]})[0], 403)
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.get(f"/api/t/groups/{self.w.g1}/table")[0], 403)
        self.assertEqual(t2.get(f"/api/t/students/{ids['elkina.a']}")[0], 404)
        self.assertEqual(t2.get(f"/api/t/groups/{self.w.g1}/export.csv")[0], 403)
        self.assertEqual(t2.post(f"/api/t/students/{ids['elkina.a']}/reset-password")[0], 404)
        self.assertEqual(t2.call("PUT", f"/api/t/students/{ids['elkina.a']}/variant", {"chapterId": "ch1", "variant": 5})[0], 404)
        self.assertEqual(t2.post(f"/api/t/groups/{self.w.g1}/students", {"students": [{"last": "А", "first": "Б"}]})[0], 403)
        self.assertEqual(t2.ok("GET", "/api/t/groups/all/table")["total"], 0)
        # админ видит всех
        self.assertEqual(login("", "admin").ok("GET", "/api/t/groups/all/table")["total"], 5)

    def test_table_search_sort_filter(self):
        t, ids = self.make_group()
        self.play_wo(login("52-55", "yakovlev.s"), "wo-1.3")
        tab = t.ok("GET", "/api/t/groups/all/table?chapter=ch1")
        self.assertEqual(tab["total"], 5)
        self.assertEqual([g["name"] for g in tab["groups"]], ["52-55", "53-55"])
        self.assertEqual([c["id"] for c in tab["columns"]], ["wo-1.1", "wo-1.2", "wo-1.3", "attestation"])
        names = [r["student"]["name"]["last"] for r in tab["rows"]]
        self.assertEqual(names, ["Елисеев", "Ёлкина", "Жуков", "Орлов", "Яковлев"])  # ё = е: «елис» < «елки»
        # поиск: без регистра, ё = е, часть фамилии/имени/отчества
        q = lambda s: [r["student"]["login"] for r in t.ok("GET", f"/api/t/groups/all/table?q={s}")["rows"]]
        from urllib.parse import quote
        self.assertEqual(q(quote("елк")), ["elkina.a"])
        self.assertEqual(q(quote("ЁЛК")), ["elkina.a"])
        self.assertEqual(sorted(q(quote("Ел"))), ["eliseev.be", "elkina.a"])
        self.assertEqual(q(quote("ежевич")), ["eliseev.be"])
        self.assertEqual(q(quote("семен")), ["yakovlev.s"])
        self.assertEqual(q("zhukov"), ["zhukov.p"])
        self.assertEqual(q(quote("нет такого")), [])
        # §11.2, правка 23.12: с цифры — префикс номера группы по цифрам
        by_group = lambda s: sorted({r["group"]["name"] for r in t.ok("GET", f"/api/t/groups/all/table?q={quote(s)}")["rows"]})
        self.assertEqual(by_group("5"), ["52-55", "53-55"])
        for s_ in ("52", "52-", "52-5", "52-55", "525", "5255", " 52"):
            self.assertEqual(by_group(s_), ["52-55"], s_)
        self.assertEqual(by_group("53-5"), ["53-55"])
        self.assertEqual(by_group("55"), [])
        self.assertEqual(by_group("52-56"), [])
        self.assertEqual(len(t.ok("GET", "/api/t/groups/all/table?q=%20%20")["rows"]), 5)  # пробелы — без фильтра
        # фильтр по группе
        g2 = t.ok("GET", f"/api/t/groups/{self.w.g2}/table")
        self.assertEqual([r["group"]["name"] for r in g2["rows"]], ["53-55"])
        # сортировки
        srt = lambda s, d="asc": [r["student"]["login"] for r in t.ok("GET", f"/api/t/groups/all/table?sort={s}&dir={d}")["rows"]]
        self.assertEqual(srt("group", "desc")[0], "orlov")
        self.assertEqual(srt("progress", "desc")[0], "yakovlev.s")
        self.assertEqual(srt("name", "desc")[0], "yakovlev.s")
        self.assertEqual(len(srt("date")), 5)
        self.assertEqual(len(srt("lastLogin", "desc")), 5)
        self.assertEqual(t.get("/api/t/groups/all/table?sort=hack")[0], 400)
        row = next(r for r in tab["rows"] if r["student"]["login"] == "yakovlev.s")
        cell = row["cells"]["wo-1.3"]
        self.assertEqual(cell["status"], "closed")
        self.assertTrue(cell["closedAt"])
        self.assertEqual(row["progressPct"], 33)
        self.assertTrue(row["lastLoginAt"])
        self.assertIsNone(row["completedAt"])
        self.assertEqual(set(row["student"]), {"id", "login", "name", "variant"})

    def test_student_detail_attempt_frequent_errors_csv(self):
        t, ids = self.make_group()
        s = login("52-55", "elkina.a")
        self.play_wo(s, "wo-1.3", wrong_first=2)
        self.play_wo(login("52-55", "zhukov.p"), "wo-1.3", wrong_first=1)
        d = t.ok("GET", f"/api/t/students/{ids['elkina.a']}?chapter=ch1")
        self.assertEqual(d["group"]["name"], "52-55")
        self.assertFalse(d["blocked"])
        self.assertEqual(len(d["attempts"]), 4)
        wo13 = next(w for w in d["workOrders"] if w["id"] == "wo-1.3")
        self.assertTrue(wo13["closedAt"])
        first = d["attempts"][0]
        self.assertEqual((first["result"], first["attemptNo"], first["hintLevel"]), ("wrong", 1, 0))
        self.assertEqual(d["attempts"][1]["hintLevel"], 1)
        det = t.ok("GET", f"/api/t/attempts/{first['id']}")["attempt"]
        self.assertIn("targets", det["answer"])  # ключ — только преподавателю
        self.assertTrue(any(z["target"] for z in det["zones"]))
        self.assertEqual(det["marks"][0]["zoneId"], "sata")
        self.assertEqual(det["neighbors"]["prevId"], None)
        self.assertEqual(det["neighbors"]["nextId"], d["attempts"][1]["id"])
        self.assertEqual(det["photo"]["credit"]["author"], "Jacek Halicki")
        fe = t.ok("GET", f"/api/t/groups/{self.w.g1}/frequent-errors?chapter=ch1")["rows"]
        self.assertEqual(fe[0]["taskKey"], "ch1/wo-1.3/t1")
        self.assertEqual(fe[0]["wrongStudents"], 2)
        self.assertIn("разъёмы SATA", fe[0]["top"][0]["label"])
        # CSV: BOM, «;», CRLF, даты по Москве, ids = выбранные
        st, raw = t.call("GET", f"/api/t/groups/{self.w.g1}/export.csv?chapter=ch1&kind=grades", raw=True)
        self.assertEqual(st, 200)
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn("text/csv", t.header("Content-Type"))
        self.assertIn("attachment", t.header("Content-Disposition"))
        text = raw.decode("utf-8-sig")
        lines = text.split("\r\n")
        self.assertTrue(lines[0].startswith("ФИО;Группа;Логин;Вариант;Работа 1.1: статус"))
        self.assertIn("Пройдено", lines[0])
        self.assertEqual(len([x for x in lines if x]), 5)
        elk = next(x for x in lines if x.startswith("Ёлкина"))
        self.assertRegex(elk, r";закрыта;\d\d\.\d\d\.\d{4} \d\d:\d\d;")
        st, raw = t.call("GET", f"/api/t/groups/all/export.csv?kind=attempts&ids={ids['zhukov.p']}", raw=True)
        rows = [x for x in raw.decode("utf-8-sig").split("\r\n") if x]
        self.assertEqual(len(rows), 1 + 3)
        self.assertTrue(all(r.startswith("Жуков") for r in rows[1:]))
        self.assertEqual(t.get(f"/api/t/groups/{self.w.g1}/export.csv?kind=xlsx")[0], 400)

    def test_csv_formula_injection_escaped(self):
        t = self.teacher()
        # §24: «=…» в ФИО больше не пройдёт проверку; экранирование CSV проверяем на старой записи в БД
        st, js = t.call("POST", f"/api/t/groups/{self.w.g1}/students", {"students": [{"last": "=HYPERLINK(1)", "first": "-Х"}]})
        self.assertEqual((st, js["error"]["field"]), (400, "students.0.last"))
        sid = t.ok("POST", f"/api/t/groups/{self.w.g1}/students", {"students": [{"last": "Формулов", "first": "Хаим"}]})["created"][0]["id"]
        self.w.con.execute("UPDATE user SET last_name = ?, first_name = ? WHERE id = ?", ("=HYPERLINK(1)", "-Х", sid))
        self.w.con.commit()
        st, raw = t.call("GET", f"/api/t/groups/{self.w.g1}/export.csv", raw=True)
        self.assertIn("'=HYPERLINK(1) -Х", raw.decode("utf-8-sig"))

    def test_reset_password_variant_reset_run(self):
        t, ids = self.make_group()
        s = login("52-55", "elkina.a")
        # §22: старый путь reset-password выдаёт одноразовую ссылку сброса (временного пароля больше нет)
        r = t.ok("POST", f"/api/t/students/{ids['elkina.a']}/reset-password")
        self.assertEqual(r["login"], "elkina.a")
        self.assertNotIn("tempPassword", r)
        self.assertEqual(s.get("/api/auth/me")[0], 200)  # до использования ссылки сессии живы
        s2 = Client()
        js = s2.ok("POST", "/api/auth/reset", {"token": r["token"], "newPassword": PW})
        self.assertEqual((js["user"]["mustChangePassword"], js["user"]["passwordFromTeacher"]), (False, False))
        self.assertEqual(s.get("/api/auth/me")[0], 401)  # по ссылке сменили пароль — прежние сессии закрыты
        s = s2
        t.ok("PUT", f"/api/t/students/{ids['elkina.a']}/variant", {"chapterId": "ch1", "variant": 42})
        self.assertEqual(t.call("PUT", f"/api/t/students/{ids['elkina.a']}/variant",
                                {"chapterId": "ch1", "variant": 101})[0], 400)
        run = self.play_wo(s, "wo-1.3")
        self.assertEqual(run["variant"], 42)
        t.ok("POST", f"/api/t/runs/{run['id']}/reset")
        wo = s.ok("GET", "/api/chapters/ch1")["chapter"]["sections"][2]["workOrders"][0]
        self.assertEqual((wo["status"], wo["closedAt"]), ("not_started", None))
        self.assertEqual(len(self.w.q("SELECT * FROM attempt WHERE run_id = ?", run["id"])), 2)  # история цела
        self.assertEqual(s.post(f"/api/runs/{run['id']}/next")[0], 409)

    def test_block_and_unblock(self):
        t, ids = self.make_group()
        s1, s2 = login("52-55", "elkina.a"), login("52-55", "yakovlev.s")
        self.play_wo(s1, "wo-1.3")
        r = t.ok("POST", "/api/t/students/block", {"ids": [ids["elkina.a"], ids["yakovlev.s"]], "blocked": True})
        self.assertEqual(r["updated"], 2)
        self.assertGreaterEqual(r["sessionsClosed"], 2)
        self.assertEqual(s1.get("/api/chapters")[0], 401)  # активные сессии закрыты сразу
        st, js = Client().post("/api/auth/login", {"group": "52-55", "login": "elkina.a", "password": PW})
        self.assertEqual((st, js["error"]["code"]), (403, "blocked"))
        self.assertEqual(js["error"]["message"], "Учётная запись заблокирована. Обратитесь к преподавателю.")
        st, js = Client().post("/api/auth/login", {"group": "52-55", "login": "elkina.a", "password": "wrong-pass"})
        self.assertEqual(js["error"]["code"], "bad_credentials")  # без верного пароля статус не раскрываем
        blocked = t.ok("GET", "/api/t/groups/all/table?filter=blocked")["rows"]
        self.assertEqual(sorted(r["student"]["login"] for r in blocked), ["elkina.a", "yakovlev.s"])
        self.assertTrue(all(r["blocked"] for r in blocked))
        self.assertEqual(t.ok("GET", "/api/t/groups/all/table?filter=active")["total"], 3)
        self.assertEqual(t.ok("GET", "/api/t/groups")["groups"][0]["blocked"], 2)
        self.assertEqual(t.post("/api/t/students/block", {"ids": [ids["elkina.a"]], "blocked": "yes"})[0], 400)
        t.ok("POST", "/api/t/students/block", {"ids": [ids["elkina.a"]], "blocked": False})
        s1 = login("52-55", "elkina.a")
        wo = s1.ok("GET", "/api/chapters/ch1")["chapter"]["sections"][2]["workOrders"][0]
        self.assertEqual(wo["status"], "closed")  # данные сохранены
        acts = [r["action"] for r in self.w.q("SELECT action FROM audit_log")]
        self.assertIn("students_block", acts)
        self.assertIn("students_unblock", acts)
        # чужой id в списке → ничего не меняется
        orlov = self.w.q("SELECT id FROM user WHERE login = 'orlov'")[0][0]
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.post("/api/t/students/block", {"ids": [orlov], "blocked": True})[0], 403)
        self.assertIsNone(self.w.q("SELECT blocked_at FROM user WHERE id = ?", orlov)[0][0])

    def test_delete_single_and_mass_with_cascade_and_audit(self):
        t, ids = self.make_group()
        for lg in ("elkina.a", "yakovlev.s", "zhukov.p"):
            c = login("52-55", lg)
            self.play_wo(c, "wo-1.3", wrong_first=1)
            run = c.ok("POST", "/api/work-orders/wo-1.2/run", {})["run"]
            c.ok("POST", f"/api/runs/{run['id']}/events", {"events": [{"kind": "copy", "at": core.now()}]})
        before = self.w.q("SELECT COUNT(*) FROM attempt")[0][0]
        self.assertGreater(before, 0)
        # чужой студент в списке — ничего не удалено
        orlov = self.w.q("SELECT id FROM user WHERE login = 'orlov'")[0][0]
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.post("/api/t/students/delete", {"ids": [ids["elkina.a"]]})[0], 403)
        self.assertEqual(t.post("/api/t/students/delete", {"ids": [ids["elkina.a"], 99999]})[0], 403)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt")[0][0], before)
        self.assertEqual(t.post("/api/t/students/delete", {"ids": []})[0], 400)
        # одиночное — правка 30.12: в корзину (данные целы), «Удалить навсегда» — отдельно, со словом
        self.assertEqual(t.ok("POST", "/api/t/students/delete", {"ids": [ids["elkina.a"]]})["deleted"], 1)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM user WHERE id = ? AND deleted_at IS NOT NULL", ids["elkina.a"])[0][0], 1)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt WHERE user_id = ?", ids["elkina.a"])[0][0], before // 3)
        # массовое
        r = t.ok("POST", "/api/t/students/delete", {"ids": [ids["yakovlev.s"], ids["zhukov.p"], orlov]})
        self.assertEqual(r["deleted"], 3)
        all4 = [ids["elkina.a"], ids["yakovlev.s"], ids["zhukov.p"], orlov]
        self.assertEqual(t.post("/api/t/students/purge", {"ids": all4})[0], 400)                     # без слова
        self.assertEqual(t.post("/api/t/students/purge", {"ids": all4, "confirm": "да"})[0], 400)
        self.assertEqual(t.ok("POST", "/api/t/students/purge", {"ids": all4, "confirm": "удалить"})["purged"], 4)
        for table in ("attempt", "run", "progress", "flag", "session", "variant_assignment", "enrollment"):
            self.assertEqual(self.w.q(f"SELECT COUNT(*) FROM {table} WHERE user_id IN (?, ?, ?, ?)", *all4)[0][0], 0, table)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM action")[0][0], 0)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM queue")[0][0], 0)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM purge_user")[0][0], 0)
        log = [json.loads(r["details_json"]) for r in self.w.q(
            "SELECT details_json FROM audit_log WHERE action = 'students_delete' ORDER BY id")]
        self.assertEqual([x["count"] for x in log], [1, 3])
        self.assertEqual([json.loads(r["details_json"])["count"] for r in self.w.q(
            "SELECT details_json FROM audit_log WHERE action = 'students_purge'")], [4])
        self.assertNotIn("Ёлкина", json.dumps(log, ensure_ascii=False))
        self.assertEqual(t.ok("GET", "/api/t/groups/all/table")["total"], 1)
        # журнал ответов по-прежнему неизменяем вне удаления профиля
        c = login("52-55", "eliseev.be")
        self.play_wo(c, "wo-1.3")
        with self.assertRaises(Exception):
            self.w.con.execute("DELETE FROM attempt")
        with self.assertRaises(Exception):
            self.w.con.execute("UPDATE attempt SET result = 'correct'")
        self.w.con.rollback()


# ---------------------------------------------------------------- прочее: health, статика, manage
class Misc(Base):
    def test_health_and_routes(self):
        st, js = Client().get("/api/health")
        self.assertEqual((st, js["ok"], js["bankVersion"]), (200, True, self.w.bank().label))
        self.assertEqual(Client().get("/api/nope")[0], 404)
        self.assertEqual(Client().get("/api/auth/login")[0], 405)
        paths = {(m, p) for m, p, _ in appmod.ROUTES}
        self.assertEqual(len(paths), len(appmod.ROUTES))
        self.assertTrue(all(h.__name__ != "not_implemented" for _, _, h in appmod.ROUTES))
        self.assertEqual(Client().get("/api/chapters")[0], 401)

    def test_mounted_under_script_name(self):  # Apache: WSGIScriptAlias /api …/wsgi.py
        from wsgiref.util import setup_testing_defaults
        env = {}
        setup_testing_defaults(env)
        env.update({"REQUEST_METHOD": "GET", "SCRIPT_NAME": "/api", "PATH_INFO": "/health"})
        out = {}
        body = b"".join(appmod.application(env, lambda st, h, e=None: out.setdefault("st", st)))
        self.assertTrue(out["st"].startswith("200"))
        self.assertTrue(json.loads(body)["ok"])

    def test_static_serving_and_traversal(self):
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        (Path(d.name) / "index.html").write_text("<!doctype html><title>ok</title>", encoding="utf-8")
        (Path(d.name) / "js").mkdir()
        (Path(d.name) / "js" / "a.js").write_text("export {}", encoding="utf-8")
        old = static.ROOT
        static.ROOT = Path(d.name).resolve()
        self.addCleanup(setattr, static, "ROOT", old)
        c = Client()
        st, raw = c.call("GET", "/", raw=True)
        self.assertEqual((st, raw), (200, b"<!doctype html><title>ok</title>"))
        self.assertIn("frame-ancestors", c.header("Content-Security-Policy"))
        st, raw = c.call("GET", "/js/a.js", raw=True)
        self.assertEqual((st, c.header("Content-Type")), (200, "text/javascript; charset=utf-8"))
        for p in ("/../server/app.py", "/js/../../etc/passwd", "/.git/config", "/nope.txt"):
            self.assertEqual(c.call("GET", p, raw=True)[0], 404, p)
        self.assertEqual(c.call("POST", "/index.html", {}, raw=True)[0], 405)

    def test_manage_commands(self):
        os.environ["KSIK_TEACHER_PASSWORD"] = "Секретный-Пароль-9"
        self.addCleanup(os.environ.pop, "KSIK_TEACHER_PASSWORD")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(manage_main(["create-teacher", "ivanova", "Иванова", "Ольга", "Павловна"]), 0)
            self.assertEqual(manage_main(["create-group", "56-57", "--teacher", "ivanova"]), 0)
            self.assertEqual(manage_main(["assign-group", "52-55", "ivanova"]), 0)
            with self.assertRaises(SystemExit):
                manage_main(["create-group", "5657"])
            import tempfile
            d = tempfile.TemporaryDirectory()
            self.addCleanup(d.cleanup)
            self.assertEqual(manage_main(["backup", d.name]), 0)
            self.assertEqual(len(list(Path(d.name).glob("*.db"))), 1)
            self.assertEqual(len(list(Path(d.name).glob("*.sha256"))), 1)
        c = login("", "ivanova", "Секретный-Пароль-9")
        self.assertEqual([g["name"] for g in c.ok("GET", "/api/t/groups")["groups"]], ["52-55", "56-57"])
        self.assertNotIn("Секретный-Пароль-9", out.getvalue())
        self.assertNotIn("Секретный-Пароль-9", Path(db.DB_PATH).read_bytes().decode("latin-1"))


if __name__ == "__main__":
    unittest.main()

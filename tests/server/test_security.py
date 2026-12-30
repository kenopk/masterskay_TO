"""§22 (раунд «безопасность», 30.12.2026): только хеши паролей, одноразовая ссылка сброса, лимиты 429, роль teacher на
каждом /api/t/…, журнал подозрительных входов, cookie, заголовки, размер тела, SQL-инъекции, XSS-полезные нагрузки
как данные, закрытый код кабинета, миграция v7 (открытые пароли стёрты из файла БД), проверка окружения, бэкап."""
import contextlib
import io
import json
import os
import re
import sqlite3
import stat
import tempfile
import unittest
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest import mock

from server import app as appmod
from server import core, db, guard, security, settings, static
from server.manage import backup
from tests.server.helpers import PW, Client, login, register
from tests.server.test_api import Base

ROOT = Path(__file__).resolve().parent.parent.parent
SQLI = ["' OR '1'='1", "admin'--", "x'); DROP TABLE user;--", "1 OR 1=1", "\" OR \"\"=\"", "%' UNION SELECT pw_hash FROM user --"]
XSS = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "javascript:alert(1)", "\"><svg onload=alert(1)>"]


def ip_client(ip: str, ua: str = "Mozilla/5.0 (Windows NT 10.0) Chrome/131.0") -> Client:
    c = Client()
    orig = c.call

    def call(method, path, body=None, headers=None, raw=False):
        h = {"X-Real-IP": ip, "User-Agent": ua}
        h.update(headers or {})
        return orig(method, path, body, headers=h, raw=raw)
    c.call = call
    return c


class Sec(Base):
    def setUp(self):
        super().setUp()
        os.environ["KSIK_TRUST_PROXY"] = "1"
        self.addCleanup(os.environ.pop, "KSIK_TRUST_PROXY", None)
        guard._last_housekeeping = 0.0
        self.t = self.teacher()
        c = self.t.ok("POST", f"/api/t/groups/{self.w.g1}/students",
                      {"students": [{"last": "Ёлкина", "first": "Анна", "login": "elkina"}]})["created"][0]
        self.sid, self.temp = c["id"], c["tempPassword"]

    # ---------- п. 2, 4: хеши и одноразовая ссылка сброса ----------
    def test_reset_link_one_time_hash_only_ttl_sessions(self):
        s_old = login("", "elkina", self.temp)
        r = self.t.ok("POST", f"/api/t/students/{self.sid}/reset-link")
        tok = r["token"]
        self.assertGreaterEqual(len(tok), 43)                       # 32 байта → 43 символа base64url
        self.assertEqual(r["ttlMin"], 30)
        self.assertIsNotNone(r["account"]["password"]["resetLink"])
        rows = self.w.q("SELECT * FROM password_reset")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["token_sha256"], security.token_hash(tok))   # в БД только хеш токена
        self.assertNotIn(tok, json.dumps([tuple(x) for x in self.w.q("SELECT * FROM audit_log")], ensure_ascii=False))
        # повторная выдача гасит прежнюю ссылку
        tok2 = self.t.ok("POST", f"/api/t/students/{self.sid}/reset-link")["token"]
        st, js = Client().post("/api/auth/reset/info", {"token": tok})
        self.assertEqual((st, js["error"]["code"]), (400, "reset_invalid"))
        info = Client().ok("POST", "/api/auth/reset/info", {"token": tok2})
        self.assertEqual(info["login"], "elkina")
        self.assertEqual(s_old.get("/api/auth/me")[0], 200)           # до использования — сессия жива
        c = Client()
        st, js = c.post("/api/auth/reset", {"token": tok2, "newPassword": "123"})
        self.assertEqual((st, js["error"]["field"]), (400, "newPassword"))
        js = c.ok("POST", "/api/auth/reset", {"token": tok2, "newPassword": "Новый-Пароль-9"})
        self.assertEqual(js["user"]["login"], "elkina")
        self.assertEqual(c.get("/api/auth/me")[0], 200)                 # сразу вошёл
        self.assertEqual(s_old.get("/api/auth/me")[0], 401)              # старые сессии закрыты
        st, js = Client().post("/api/auth/reset", {"token": tok2, "newPassword": "ещё-пароль-9"})
        self.assertEqual((st, js["error"]["code"]), (400, "reset_invalid"))   # одноразовая
        login("", "elkina", "Новый-Пароль-9")
        self.assertEqual(Client().post("/api/auth/login", {"login": "elkina", "password": self.temp})[0], 401)
        # срок: через 31 минуту ссылка не работает
        tok3 = self.t.ok("POST", f"/api/t/students/{self.sid}/reset-link")["token"]
        later = core.now_dt() + timedelta(minutes=31)
        core.clock = lambda: later
        st, js = Client().post("/api/auth/reset", {"token": tok3, "newPassword": "поздний-пароль"})
        self.assertEqual((st, js["error"]["code"]), (400, "reset_invalid"))
        # студент выдать ссылку не может, гость — тоже
        self.assertEqual(c.post(f"/api/t/students/{self.sid}/reset-link")[0], 403)
        self.assertEqual(Client().post(f"/api/t/students/{self.sid}/reset-link")[0], 401)

    def test_reset_link_rate_limit_429(self):
        for _ in range(5):
            self.t.ok("POST", f"/api/t/students/{self.sid}/reset-link")
        st, js = self.t.post(f"/api/t/students/{self.sid}/reset-link")
        self.assertEqual((st, js["error"]["code"]), (429, "rate_limited"))
        self.assertGreater(int(self.t.header("Retry-After")), 0)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM audit_log WHERE action = 'rate_limited'")[0][0], 1)

    def test_bad_reset_tokens_limited(self):
        c = ip_client("10.0.0.9")
        with mock.patch.dict(settings.LIMITS, {"reset_ip": (3, 600)}):
            for _ in range(3):
                self.assertEqual(c.post("/api/auth/reset", {"token": "x" * 43, "newPassword": "пароль-пароль"})[0], 400)
            self.assertEqual(c.post("/api/auth/reset", {"token": "x" * 43, "newPassword": "пароль-пароль"})[0], 429)

    def test_rehash_old_scrypt_params_on_login(self):
        weak = security.SCRYPT_N // 2
        with mock.patch.object(security, "SCRYPT_N", weak):
            h = security.hash_password("старый-пароль-1")
        self.w.con.execute("UPDATE user SET pw_hash = ? WHERE id = ?", (h, self.sid))
        self.w.con.commit()
        login("", "elkina", "старый-пароль-1")
        new = self.w.q("SELECT pw_hash FROM user WHERE id = ?", self.sid)[0][0]
        self.assertTrue(new.startswith(f"scrypt${security.SCRYPT_N}$"))
        self.assertTrue(security.verify_password("старый-пароль-1", new))
        self.assertFalse(security.verify_password("x", "scrypt$99999999$8$1$AAAA$AAAA"))   # чужие параметры — отказ

    # ---------- п. 11: лимиты ----------
    def test_login_limits_per_ip_and_user(self):
        a = ip_client("10.1.1.1")
        with mock.patch.dict(settings.LIMITS, {"login_fail_ip": (3, 600)}):
            for _ in range(3):
                self.assertEqual(a.post("/api/auth/login", {"login": "nobody", "password": "x"})[0], 401)
            st, js = a.post("/api/auth/login", {"login": "petrov", "password": PW})
            self.assertEqual((st, js["error"]["code"]), (429, "rate_limited"))
            self.assertIn("retryAfterSec", js["error"])
            # другой адрес не задет
            self.assertEqual(ip_client("10.1.1.2").post("/api/auth/login", {"login": "petrov", "password": PW})[0], 200)
        with mock.patch.dict(settings.LIMITS, {"login_fail_user": (2, 3600)}):
            b = ip_client("10.2.2.2")
            for _ in range(2):
                self.assertEqual(b.post("/api/auth/login", {"login": "elkina", "password": "неверный"})[0], 401)
            st, js = ip_client("10.3.3.3").post("/api/auth/login", {"login": "elkina", "password": self.temp})
            self.assertEqual(st, 429)   # учётку перебирают с разных адресов — лимит по учётке

    def test_register_and_exam_code_limits(self):
        with mock.patch.dict(settings.LIMITS, {"register_ip": (2, 3600)}):
            c = ip_client("10.4.4.4")
            body = {"name": {"last": "А", "first": "Б"}, "group": "52-55", "password": PW}
            self.assertEqual(c.post("/api/auth/register", {**body, "login": "aaa1"})[0], 200)
            self.assertEqual(ip_client("10.4.4.4").post("/api/auth/register", {**body, "login": "petrov"})[0], 409)
            self.assertEqual(ip_client("10.4.4.4").post("/api/auth/register", {**body, "login": "aaa3"})[0], 429)
        s = login("", "elkina", self.temp)
        with mock.patch.dict(settings.LIMITS, {"exam_code_user": (3, 600)}):
            for _ in range(3):
                self.assertEqual(s.post("/api/attestation/join", {"code": "ZZZZ-ZZZZ"})[0], 400)
            self.assertEqual(s.post("/api/attestation/join", {"code": "ZZZZ-ZZZZ"})[0], 429)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM audit_log WHERE action = 'exam_code_bad'")[0][0], 3)

    # ---------- п. 12: подозрительные входы ----------
    def test_suspicious_login_events_visible_to_teacher(self):
        c = ip_client("10.5.5.5", "Mozilla/5.0 (Android 14) Chrome/131.0")
        self.assertEqual(c.post("/api/auth/login", {"login": "elkina", "password": self.temp})[0], 200)  # первый вход
        for _ in range(3):
            c.post("/api/auth/login", {"login": "elkina", "password": "не-тот-пароль"})
        self.assertEqual(c.post("/api/auth/login", {"login": "elkina", "password": self.temp})[0], 200)
        ip_client("10.6.6.6", "Mozilla/5.0 (Macintosh; Mac OS X) Firefox/133.0").ok(
            "POST", "/api/auth/login", {"login": "elkina", "password": self.temp})           # новое место
        many = ip_client("10.7.7.7")
        for i in range(settings.MANY_LOGINS_DISTINCT):
            many.post("/api/auth/login", {"login": f"guess{i}", "password": "пароль-в-поле-логина"})
        log = self.t.ok("GET", "/api/t/security-log?group=all")
        kinds = [e["kind"] for e in log["events"]]
        for k in ("login_failed", "login_after_fails", "login_new_place", "ip_many_logins", "login_unknown"):
            self.assertIn(k, kinds, k)
        ev = next(e for e in log["events"] if e["kind"] == "login_new_place")
        self.assertEqual((ev["student"]["login"], ev["ip"], ev["device"]), ("elkina", "10.6.6.6", "Firefox · macOS"))
        dump = json.dumps([tuple(r) for r in self.w.q("SELECT * FROM audit_log")], ensure_ascii=False)
        for secret in ("не-тот-пароль", self.temp, "пароль-в-поле-логина", "guess0"):
            self.assertNotIn(secret, dump)                                                 # паролей и логинов-догадок нет
        # студент журнал не видит; чужой преподаватель не видит моих студентов
        self.assertEqual(login("", "elkina", self.temp).get("/api/t/security-log")[0], 403)
        other = self.teacher("sidorova").ok("GET", "/api/t/security-log")
        self.assertFalse([e for e in other["events"] if e["student"]])
        # блокировка после 5 промахов попадает в журнал
        for _ in range(5):
            ip_client("10.8.8.8").post("/api/auth/login", {"login": "elkina", "password": "мимо-мимо"})
        self.assertIn("login_locked", [e["kind"] for e in self.t.ok("GET", f"/api/t/security-log?group={self.w.g1}")["events"]])

    # ---------- п. 3: роль teacher на каждом /api/t/…, cookie без роли ----------
    def test_every_teacher_route_requires_staff(self):
        s = login("", "elkina", self.temp)
        anon = Client()
        n = 0
        for method, pattern, _h in appmod.ROUTES:
            if not pattern.startswith("/api/t/"):
                continue
            path = re.sub(r"\{(\w+)\}", lambda m: "all" if m.group(1) == "groupId" else "1", pattern)
            body = None if method == "GET" else {}
            st_s, _ = s.call(method, path, body)
            st_a, _ = anon.call(method, path, body)
            self.assertIn(st_s, (403, 404), (method, path, st_s))
            self.assertEqual(st_a, 401, (method, path, st_a))
            n += 1
        self.assertGreaterEqual(n, 30)

    def test_cookie_is_opaque_strict_secure(self):
        os.environ.pop("KSIK_DEV", None)
        self.addCleanup(os.environ.__setitem__, "KSIK_DEV", "1")
        c = Client()
        st, js = c.post("/api/auth/login", {"login": "petrov", "password": PW})
        self.assertEqual(st, 200)
        sc = c.header("Set-Cookie")
        name, val = sc.split(";", 1)[0].split("=", 1)
        self.assertEqual(name, "__Host-sid")
        for attr in ("HttpOnly", "SameSite=Strict", "Secure", "Path=/"):
            self.assertIn(attr, sc)
        low = sc.lower()
        for word in ("teacher", "admin", "role", "petrov", "staff"):
            self.assertNotIn(word, low)
        self.assertRegex(val, r"^[A-Za-z0-9_-]{43}$")
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM session WHERE token_sha256 = ?", security.token_hash(val))[0][0], 1)

    # ---------- п. 15: заголовки ----------
    def test_security_headers_api_and_static(self):
        c = Client()
        c.get("/api/health")
        for k, v in (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Cross-Origin-Resource-Policy", "same-origin"), ("Cross-Origin-Opener-Policy", "same-origin"),
                     ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store")):
            self.assertEqual(c.header(k), v, k)
        self.assertIn("frame-ancestors 'none'", c.header("Content-Security-Policy"))
        self.assertIn("camera=()", c.header("Permissions-Policy"))
        self.assertIsNone(c.header("Strict-Transport-Security"))             # по http HSTS нет
        c.get("/api/health", headers={"X-Forwarded-Proto": "https"})
        self.assertIn("max-age=31536000", c.header("Strict-Transport-Security"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
        with mock.patch.object(static, "ROOT", Path(tmp.name).resolve()):
            st, _ = c.call("GET", "/", raw=True)
            self.assertEqual(st, 200)
            csp = c.header("Content-Security-Policy")
            for d in ("default-src 'self'", "script-src 'self'", "frame-ancestors 'none'", "object-src 'none'",
                      "require-trusted-types-for 'script'"):
                self.assertIn(d, csp)
            self.assertNotIn("unsafe-inline", csp)
            self.assertEqual(c.header("X-Frame-Options"), "DENY")
            st, raw = c.call("GET", "/robots.txt", raw=True)
            self.assertEqual((st, raw), (200, b"User-agent: *\nDisallow: /\n"))

    # ---------- п. 3: код кабинета только преподавателю ----------
    def test_teacher_bundle_served_only_to_staff(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name) / "js" / "screens"
        d.mkdir(parents=True)
        (d / "teacher.js").write_text("export const cab = 1;", encoding="utf-8")
        (d / "teacher-help.js").write_text("export const h = 1;", encoding="utf-8")
        (d / "student.js").write_text("export const s = 1;", encoding="utf-8")
        with mock.patch.object(static, "ROOT", Path(tmp.name).resolve()):
            s = login("", "elkina", self.temp)
            for c, want in ((Client(), 404), (s, 404), (self.t, 200)):
                for f in ("teacher.js", "teacher-help.js"):
                    st, _ = c.call("GET", f"/js/screens/{f}", raw=True)
                    self.assertEqual(st, want, (f, want))
                self.assertEqual(c.call("GET", "/js/screens/student.js", raw=True)[0], 200)
            self.t.call("GET", "/js/screens/teacher.js", raw=True)
            self.assertEqual(self.t.header("Cache-Control"), "private, no-store")

    # ---------- п. 13: размер тела ----------
    def test_body_size_limit(self):
        c = Client()
        big = {"login": "x" * (core.MAX_BODY + 10), "password": "y"}
        st, js = c.post("/api/auth/login", big)
        self.assertEqual((st, js["error"]["code"]), (413, "too_large"))
        st, js = c.post("/api/auth/login", {"login": "petrov", "password": PW},
                        headers={"Transfer-Encoding": "chunked"})
        self.assertEqual(st, 411)

    # ---------- п. 10: SQL-инъекции ----------
    def test_sql_injection_payloads_are_data(self):
        c = Client()
        for p in SQLI:
            st, js = c.post("/api/auth/login", {"login": p, "password": p})
            self.assertIn(st, (400, 401), p)
        for p in SQLI:
            st, _ = self.t.call("GET", f"/api/t/groups/all/table?chapter=ch1&q={p}")
            self.assertEqual(st, 200, p)
        # §24: полезная нагрузка в ФИО отклоняется проверкой (только буквы, пробел, дефис, апостроф) — и у преподавателя,
        # и при регистрации; таблица цела, запись не изменилась
        before = self.w.q("SELECT last_name FROM user WHERE id = ?", self.sid)[0][0]
        for p in SQLI:
            st, js = self.t.call("PATCH", f"/api/t/students/{self.sid}", {"name": {"last": p, "first": "Анна"}})
            self.assertEqual((st, js["error"]["field"]), (400, "name.last"), p)
            st, js = Client().post("/api/auth/register", {"group": "52-55", "name": {"last": "Иванов", "first": p},
                                                         "login": "sqli.test", "password": "Гайка-Шпиль-7"})
            self.assertEqual((st, js["error"]["field"]), (400, "name.first"), p)
        self.assertEqual(self.w.q("SELECT last_name FROM user WHERE id = ?", self.sid)[0][0], before)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM user WHERE login = 'sqli.test'")[0][0], 0)
        # апостроф в ФИО допустим (О'Нил) и уходит в БД параметром — как данные
        self.t.ok("PATCH", f"/api/t/students/{self.sid}", {"name": {"last": "О’Нил", "first": "Анна"}})
        self.assertEqual(self.w.q("SELECT last_name FROM user WHERE id = ?", self.sid)[0][0], "О'Нил")
        # старая запись с полезной нагрузкой (до §24) читается как данные
        name = SQLI[2]
        self.w.con.execute("UPDATE user SET last_name = ? WHERE id = ?", (name, self.sid))
        self.w.con.commit()
        self.assertEqual(self.w.q("SELECT last_name FROM user WHERE id = ?", self.sid)[0][0], name)
        self.assertGreater(self.w.q("SELECT COUNT(*) FROM user")[0][0], 3)     # таблица цела
        st, js = self.t.call("GET", "/api/t/students/1%20OR%201=1")
        self.assertEqual(st, 404)

    def test_sql_built_only_from_placeholders(self):
        """Регрессия: в f-строках SQL подставляются только списки плейсхолдеров и имена из кода (не ввод)."""
        # всё, что подставляется в f-строки с SQL (проверено вручную 30.12): списки «?,?,?» (_in, ph, runs, atts),
        # имена столбцов/условия из кода (col, cols, cond, where, sql_s, t — имя таблицы из кортежа), номер миграции
        allowed = {"_in", "atts", "col", "cols", "cond", "i + 1", "ph", "runs", "sql_s", "t", "where"}
        kw = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|WHERE|FROM|JOIN|VALUES|ORDER BY|GROUP BY|PRAGMA|AND|IN)\b")
        bad = []
        for f in sorted((ROOT / "server").glob("*.py")):
            for m in re.finditer(r"""\bf(["'])(.*?)(?<!\\)\1""", f.read_text(encoding="utf-8")):
                if not kw.search(m.group(2)):
                    continue
                for expr in re.findall(r"\{([^{}]+)\}", m.group(2)):
                    head = re.split(r"[\(\[\.]", expr.strip())[0].strip()
                    if expr.strip() not in allowed and head not in allowed:
                        bad.append(f"{f.name}: {{{expr}}}")
        self.assertEqual(bad, [], "\n".join(bad))

    # ---------- п. 9: XSS — полезная нагрузка хранится как данные, CSV/Excel без формул ----------
    def test_xss_payloads_stored_as_text_and_exports_escaped(self):
        # §24: в ФИО такие строки не пройдут проверку (400) — сервер их не сохраняет …
        for i, p in enumerate(XSS + ["=HYPERLINK(\"http://x\")"]):
            st, js = self.t.call("POST", f"/api/t/groups/{self.w.g1}/students", {"students": [{"last": p, "first": "Ханна"}]})
            self.assertEqual((st, js["error"]["field"]), (400, "students.0.last"), p)
        # … а старые записи (до §24) хранятся и отдаются как текст, выгрузки без формул
        legacy = XSS + ["=HYPERLINK(\"http://x\")"]
        made = self.t.ok("POST", f"/api/t/groups/{self.w.g1}/students",
                         {"students": [{"last": "Старов", "first": "Хан"} for _ in legacy]})["created"]
        for c, p in zip(made, legacy):
            self.w.con.execute("UPDATE user SET last_name = ?, first_name = ? WHERE id = ?",
                               (p, "+Ф" if p.startswith("=") else "Х", c["id"]))
        self.w.con.commit()
        tab = self.t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")
        lasts = {r["student"]["name"]["last"] for r in tab["rows"]}
        for p in XSS:
            self.assertIn(p, lasts)                                          # без искажений: экранирует клиент
        self.assertEqual(self.t.header("Content-Type"), "application/json; charset=utf-8")
        st, raw = self.t.call("GET", f"/api/t/groups/{self.w.g1}/export.csv", raw=True)
        txt = raw.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", txt)
        self.assertNotIn(";=HYPERLINK", txt)
        st, raw = self.t.call("GET", f"/api/t/groups/{self.w.g1}/export.xlsx", raw=True)
        self.assertEqual(st, 200)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for n in z.namelist():
                if n.startswith("xl/worksheets/sheet"):
                    xml = z.read(n).decode("utf-8")
                    self.assertNotIn("HYPERLINK", " ".join(re.findall(r"<f>(.*?)</f>", xml)))   # ФИО — не формула
                    self.assertNotIn("<script>", xml)                                         # XML-экранирование

    # ---------- п. 1, 6: проверка окружения, права файла БД, бэкап ----------
    def test_production_env_check(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        st_root = Path(tmp.name) / "static"
        st_root.mkdir()
        with mock.patch.dict(os.environ, {"KSIK_DEV": "0"}, clear=False):
            os.environ.pop("KSIK_SECRET", None)
            with self.assertRaises(settings.InsecureConfig):
                settings.check_production(Path(tmp.name) / "db.sqlite", st_root)
            os.environ["KSIK_SECRET"] = "short"
            with self.assertRaises(settings.InsecureConfig):
                settings.check_production(Path(tmp.name) / "db.sqlite", st_root)
            os.environ["KSIK_SECRET"] = "s" * 48
            self.assertEqual(settings.check_production(Path(tmp.name) / "db.sqlite", st_root), [])
            with self.assertRaises(settings.InsecureConfig):                    # БД внутри статики
                settings.check_production(st_root / "ksik.db", st_root)
            # без ключа актов в окружении и в БД — ключ выводится из секрета, в БД не пишется
            from server import bank as bankmod
            con = db.connect(Path(tmp.name) / "k.db")
            db.migrate(con)
            self.assertEqual(bankmod.setting(con, "act_key", "KSIK_ACT_KEY_NOPE"), settings.derived("act_key"))
            self.assertIsNone(con.execute("SELECT 1 FROM setting WHERE key = 'act_key'").fetchone())
            con.close()
            os.environ.pop("KSIK_SECRET", None)

    def test_db_file_private_and_backup(self):
        if os.name != "posix":
            self.skipTest("права POSIX")
        mode = stat.S_IMODE(db.DB_PATH.stat().st_mode)
        self.assertEqual(mode & 0o077, 0, oct(mode))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with contextlib.redirect_stdout(io.StringIO()):
            out = backup(self.w.con, Path(tmp.name) / "bk", keep=2)
            backup(self.w.con, Path(tmp.name) / "bk", keep=2)
            backup(self.w.con, Path(tmp.name) / "bk", keep=2)
        self.assertEqual(stat.S_IMODE(out.parent.stat().st_mode), 0o700)
        files = sorted((Path(tmp.name) / "bk").glob("ksik-*.db"))
        self.assertEqual(len(files), 2)                                        # ротация
        self.assertEqual(stat.S_IMODE(files[-1].stat().st_mode), 0o600)
        con = sqlite3.connect(files[-1])
        self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        con.close()


class MigrationV7(unittest.TestCase):
    def test_plain_teacher_passwords_erased_from_file(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "v6.db"
        con = db.connect(path)
        for i, m in enumerate(db.MIGRATIONS[:6]):
            if callable(m):
                con.execute("BEGIN IMMEDIATE")
                m(con)
                con.execute(f"PRAGMA user_version = {i + 1}")
                con.commit()
            else:
                con.executescript(m)
                con.execute(f"PRAGMA user_version = {i + 1}")
                con.commit()
        con.execute("INSERT INTO study_group(name) VALUES ('52-55')")
        plain = "ОткрытыйПарольПреподавателя77"
        con.execute("INSERT INTO user(login, role, group_id, last_name, first_name, pw_hash, must_change_pw, created_at, "
                    "teacher_pw, teacher_pw_by, teacher_pw_at) VALUES ('st', 'student', 1, 'С', 'С', ?, 0, "
                    "'2026-12-01T00:00:00Z', ?, NULL, '2026-12-01T00:00:00Z')", (security.hash_password(plain), plain))
        con.commit()
        self.assertEqual(db.migrate(con), len(db.MIGRATIONS))
        cols = [r[1] for r in con.execute("PRAGMA table_info(user)")]
        self.assertNotIn("teacher_pw", cols)
        self.assertIn("teacher_pw_at", cols)
        h = con.execute("SELECT pw_hash FROM user WHERE login = 'st'").fetchone()[0]
        self.assertTrue(security.verify_password(plain, h))                    # вход тем же паролем работает
        con.close()
        blob = b"".join(p.read_bytes() for p in Path(tmp.name).iterdir() if p.is_file())
        self.assertNotIn(plain.encode("utf-8"), blob)                           # нигде в файлах БД (WAL тоже)


if __name__ == "__main__":
    unittest.main()

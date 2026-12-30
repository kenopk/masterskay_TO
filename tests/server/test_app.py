"""WSGI: соответствие PEP 3333 (wsgiref.validate), health, CSRF, маршруты, БД, пароли."""
import io
import json
import os
import sqlite3
import tempfile
import unittest
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

TMP = tempfile.TemporaryDirectory()
os.environ["KSIK_DB"] = os.path.join(TMP.name, "test.db")

from server import app as appmod, db, security  # noqa: E402  (KSIK_DB до импорта)


def setUpModule():  # другие модули тестов могли переключить БД — возвращаем свою
    from pathlib import Path
    db.DB_PATH = Path(TMP.name) / "test.db"
    appmod._migrated = False


def call(method, path, body=None, headers=None):
    env = {}
    setup_testing_defaults(env)
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    env.update({"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": "", "CONTENT_LENGTH": str(len(raw)),
                "CONTENT_TYPE": "application/json", "wsgi.input": io.BytesIO(raw)})
    for k, v in (headers or {}).items():
        env["HTTP_" + k.upper().replace("-", "_")] = v
    out = {}

    def start_response(status, hdrs, exc_info=None):
        out["status"] = int(status.split()[0])
        out["headers"] = dict(hdrs)
        return lambda s: None

    it = validator(appmod.application)(env, start_response)
    try:
        data = b"".join(it)
    finally:
        if hasattr(it, "close"):
            it.close()
    return out["status"], json.loads(data) if data else None


class App(unittest.TestCase):
    def test_health(self):
        st, body = call("GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertEqual(body["ok"], True)
        self.assertEqual(body["db"], "ok")

    def test_not_found_and_method(self):
        self.assertEqual(call("GET", "/api/nope")[0], 404)
        st, body = call("GET", "/api/auth/login")
        self.assertEqual(st, 405)

    def test_csrf(self):
        st, body = call("POST", "/api/auth/login", {"login": "a", "password": "b"})
        self.assertEqual((st, body["error"]["code"]), (403, "csrf"))
        st, body = call("POST", "/api/auth/login", {}, {"X-KSIK": "1", "Origin": "https://evil.example"})
        self.assertEqual((st, body["error"]["code"]), (403, "csrf"))

    def test_login_implemented(self):
        st, body = call("POST", "/api/auth/login", {}, {"X-KSIK": "1"})
        self.assertEqual((st, body["error"]["code"]), (400, "bad_request"))
        st, _ = call("GET", "/api/t/groups/7/table")
        self.assertEqual(st, 401)

    def test_every_contract_route_registered(self):
        paths = {(m, p) for m, p, _ in appmod.ROUTES}
        self.assertEqual(len(paths), len(appmod.ROUTES))
        self.assertIn(("POST", "/api/attempts/{attemptId}/answer"), paths)


class Db(unittest.TestCase):
    def test_schema_and_append_only(self):
        con = db.connect(":memory:")
        self.assertEqual(db.migrate(con), len(db.MIGRATIONS))
        con.execute("INSERT INTO audit_log(at, action) VALUES ('2026-12-22T00:00:00Z', 'test')")
        with self.assertRaises(sqlite3.DatabaseError):
            con.execute("UPDATE audit_log SET action = 'x'")


class Passwords(unittest.TestCase):
    def test_scrypt_roundtrip(self):
        h = security.hash_password("пароль-123")
        self.assertTrue(h.startswith("scrypt$"))
        self.assertTrue(security.verify_password("пароль-123", h))
        self.assertFalse(security.verify_password("пароль-124", h))
        self.assertFalse(security.verify_password("x", "garbage"))

    def test_token(self):
        tok, sha = security.new_session_token()
        self.assertEqual(security.token_hash(tok), sha)
        tp = security.temp_password()
        self.assertEqual(len(tp), 10)  # §24: 10 символов, все классы, без похожих букв
        self.assertFalse(set(tp) & set("0Oo1lIi"))
        from server.policy import password_problems
        for _ in range(50):
            self.assertEqual(password_problems(security.temp_password()), [])


if __name__ == "__main__":
    unittest.main()

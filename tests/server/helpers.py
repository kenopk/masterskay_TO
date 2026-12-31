"""Общие помощники тестов сервера: свежая БД во временной папке, банк из content/, HTTP-клиент с cookie.

Запросы идут через wsgiref.validate.validator — проверка PEP 3333 на каждом вызове.
"""
from __future__ import annotations

import atexit
import contextlib
import shutil
import io
import json
import os
import tempfile
from http.cookies import SimpleCookie
from pathlib import Path
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from server import app as appmod
from server import bank as bankmod
from server import checks, db, security
from server.manage import create_group, create_teacher, load_bank
from tools.build_bank import main as build_main

ROOT = Path(__file__).resolve().parent.parent.parent
security.SCRYPT_N = 2 ** 12  # быстрее в тестах; параметры хранятся в строке хеша, проверка честная
os.environ.setdefault("KSIK_POW_BITS", "4")  # §26: доказательство работы в тестах лёгкое (проверка та же)
AUTH_PATHS = {"/api/auth/login": "login", "/api/auth/register": "register"}
_BANK_DIR = None
PW = "Гайка-Шпиль-7"


def bank_dir() -> Path:
    """Замороженный мини-банк tests/fixtures/content (живой content/ проверяет test_bank.py); собирается один раз."""
    global _BANK_DIR
    if _BANK_DIR is None:
        tmp = tempfile.mkdtemp(prefix="ksik-bank-")
        atexit.register(shutil.rmtree, tmp, True)      # раунд C: не оставлять папки в /tmp (диск заполнялся)
        out = Path(tmp) / "bank"
        with contextlib.redirect_stdout(io.StringIO()):
            assert build_main(["--content", str(ROOT / "tests" / "fixtures" / "content"), "--out", str(out)]) == 0
        _BANK_DIR = out
    return _BANK_DIR


class World:
    """Свежая БД: банк, преподаватели t1 (52-55, 53-55), t2 (54-55), админ."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ksik-db-")
        db.DB_PATH = Path(self.tmp.name) / "test.db"
        appmod._migrated = False
        bankmod.clear_cache()
        os.environ["KSIK_DEV"] = "1"
        con = self.con = db.connect()
        db.migrate(con)
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            load_bank(con, bank_dir())
            self.t1 = create_teacher(con, "petrov", "Петров", "Пётр", None, False, PW)
            self.t2 = create_teacher(con, "sidorova", "Сидорова", "Анна", None, False, PW)
            self.admin = create_teacher(con, "admin", "Админов", "Админ", None, True, PW)
            self.g1 = create_group(con, "52-55", "petrov")
            self.g2 = create_group(con, "53-55", "petrov")
            self.g3 = create_group(con, "54-55", "sidorova")

    def close(self):
        self.con.close()
        self.tmp.cleanup()

    def bank(self):
        return bankmod.current(self.con)

    def q(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def correct_response(self, attempt_id: int) -> dict:
        a = self.con.execute("SELECT * FROM attempt WHERE id = ?", (attempt_id,)).fetchone()
        b = self.bank()
        t, item = b.task(a["task_key"]), b.item(a["task_key"], a["instance_no"])
        ans, payload = item["answer"], item["public"]["payload"]
        e = t["engine"]
        if e == "find":
            zones = {z["id"]: z for z in b.zone_list(item["photo"])}
            pts = []
            for zid in (ans["targets"][:1] if payload["mode"] == "single" else ans["targets"]):
                poly = zones[zid]["poly"]
                pts.append({"x": sum(p[0] for p in poly) / len(poly), "y": sum(p[1] for p in poly) / len(poly)})
            return {"marks": pts}
        if e == "label":
            return {"assign": {z: v[0] for z, v in ans["accept"].items()}}
        if e == "diag":
            return {"cause": ans["cause"], "action": ans["action"]}
        if e == "choice":
            return {"selected": list(ans["correct"])}
        if e == "match":
            return {"pairs": dict(ans["pairs"])}
        if e == "uart":
            return {"value": f"0x{ans['byte']:02X}"}
        if e == "input":
            if "number" in ans:
                return {"value": str(ans["number"]["value"]).replace(".", ",")}
            if "hex" in ans:
                return {"value": hex(ans["hex"])}
            return {"value": ans["text"][0]}
        raise AssertionError(e)

    def wrong_response(self, attempt_id: int) -> dict:
        a = self.con.execute("SELECT * FROM attempt WHERE id = ?", (attempt_id,)).fetchone()
        b = self.bank()
        t, item = b.task(a["task_key"]), b.item(a["task_key"], a["instance_no"])
        e = t["engine"]
        if e == "find":
            sata = next((z for z in b.zone_list(item["photo"]) if z["id"] == "sata"), None)
            if sata:
                poly = sata["poly"]
                return {"marks": [{"x": sum(p[0] for p in poly) / len(poly), "y": sum(p[1] for p in poly) / len(poly)}]}
            return {"marks": [{"x": 0.001, "y": 0.999}]}
        if e == "label":
            return {"assign": {}}
        if e == "diag":
            return {"cause": "nope", "action": "nope"}
        if e == "choice":
            return {"selected": []}
        if e == "match":
            return {"pairs": {}}
        return {"value": "zzz"}

    def check_ok(self, attempt_id: int) -> bool:
        a = self.con.execute("SELECT * FROM attempt WHERE id = ?", (attempt_id,)).fetchone()
        b = self.bank()
        t, item = b.task(a["task_key"]), b.item(a["task_key"], a["instance_no"])
        return checks.check(t["engine"], item["public"]["payload"], item["answer"], self.correct_response(attempt_id),
                            {"zones": b.zone_list(item["photo"]), "width": 1000, "height": 1000,
                             "inspected": item["answer"].get("mustInspect", [])})["result"] == "correct"


def captcha_answer(token: str) -> dict:
    """Ответ на вопрос капчи из БД теста (текстовая альтернатива) — только для помощника тестов."""
    import hashlib
    con = db.connect()
    try:
        r = con.execute("SELECT answer_json FROM challenge WHERE id = ?", (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    finally:
        con.close()
    return {"text": json.loads(r[0])["alt"]} if r and r[0] else {}


class Client:
    def __init__(self, host: str = "localhost", auto_captcha: bool = True):
        self.jar: dict[str, str] = {}
        self.host = host
        self.last_headers: list[tuple[str, str]] = []
        self.auto_captcha = auto_captcha   # §26: вход/регистрация сами берут вызов, решают его и отвечают на вопрос

    def proof(self, purpose: str, login_=None, challenge: dict | None = None) -> dict:
        from server import captcha
        ch = challenge or self.call("POST", "/api/auth/challenge", {"purpose": purpose, "login": login_}, auto=False)[1]["challenge"]
        out = {"id": ch["id"], "nonce": captcha.solve(ch["id"], ch["bits"])}
        if ch.get("question"):
            out["answer"] = captcha_answer(ch["id"])
        return out

    def call(self, method: str, path: str, body=None, headers=None, raw: bool = False, auto: bool = True):
        purpose = AUTH_PATHS.get(path)
        if auto and self.auto_captcha and purpose and method == "POST" and isinstance(body, dict) and "proof" not in body:
            lg = body.get("login") if isinstance(body.get("login"), str) and len(body["login"]) <= 100 else None
            st, js = self.call(method, path, {**body, "proof": self.proof(purpose, lg)}, headers, raw, auto=False)
            for _ in range(2):   # вопрос по фото «при подозрении» — ответить и повторить
                err = (js or {}).get("error") if isinstance(js, dict) else None
                if not err or err.get("code") not in ("captcha_required", "captcha_wrong", "captcha_failed") or not err.get("challenge"):
                    break
                st, js = self.call(method, path, {**body, "proof": self.proof(purpose, lg, err["challenge"])}, headers, raw, auto=False)
            return st, js
        env: dict = {}
        setup_testing_defaults(env)
        query = ""
        if "?" in path:
            path, query = path.split("?", 1)
        data = b"" if body is None else json.dumps(body).encode("utf-8")
        env.update({"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query,
                    "CONTENT_LENGTH": str(len(data)), "CONTENT_TYPE": "application/json",
                    "wsgi.input": io.BytesIO(data), "HTTP_HOST": self.host, "HTTP_USER_AGENT": "test-agent"})
        h = {"X-KSIK": "1", "Origin": f"http://{self.host}"} if method in ("POST", "PUT", "PATCH", "DELETE") else {}
        h.update(headers or {})
        for k, v in h.items():
            if v is None:
                continue
            env["HTTP_" + k.upper().replace("-", "_")] = v
        if self.jar:
            env["HTTP_COOKIE"] = "; ".join(f"{k}={v}" for k, v in self.jar.items())
        out: dict = {}

        def start_response(status, hdrs, exc_info=None):
            out["status"] = int(status.split()[0])
            out["headers"] = list(hdrs)
            return lambda s: None

        it = validator(appmod.application)(env, start_response)
        try:
            payload = b"".join(it)
        finally:
            if hasattr(it, "close"):
                it.close()
        self.last_headers = out["headers"]
        for k, v in out["headers"]:
            if k.lower() == "set-cookie":
                c = SimpleCookie()
                c.load(v)
                for name, m in c.items():
                    if m["max-age"] == "0" or not m.value:
                        self.jar.pop(name, None)
                    else:
                        self.jar[name] = m.value
        if raw:
            return out["status"], payload
        return out["status"], (json.loads(payload) if payload else None)

    def header(self, name: str) -> str | None:
        return next((v for k, v in self.last_headers if k.lower() == name.lower()), None)

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, {} if body is None else body, **kw)

    def ok(self, method, path, body=None):
        st, js = self.call(method, path, body if body is not None or method == "GET" else {})
        assert st == 200, (method, path, st, js)
        return js


def login(group, login_, password=PW) -> Client:
    c = Client()
    st, js = c.post("/api/auth/login", {"login": login_, "password": password})  # §12: группа при входе не нужна
    assert st == 200, js
    return c


def register(group, login_, last="Иванов", first="Иван", middle=None, password=PW) -> Client:
    c = Client()
    st, js = c.post("/api/auth/register", {"name": {"last": last, "first": first, "middle": middle}, "group": group,
                                            "login": login_, "password": password, "password2": password})
    assert st == 200, js
    return c

"""Общее для обработчиков: запрос, ошибки API, время, cookie, проверка ввода.

Только стандартная библиотека (PEP 3333 — WSGI; http.cookies — разбор Cookie;
MDN «Set-Cookie» — атрибуты __Host-, Secure, HttpOnly, SameSite).
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs

MAX_BODY = 256 * 1024  # 256 КБ хватает на ответ с сотнями действий
GROUP_RX = re.compile(r"^\d{2}-\d{2}$")
LOGIN_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,39}$")


def dev() -> bool:
    """Разработка по http://localhost: cookie без Secure и без префикса __Host- (браузер иначе её не примет)."""
    return os.environ.get("KSIK_DEV") == "1"


def cookie_name() -> str:
    return "ksik_sid" if dev() else "__Host-sid"


# ---------- время (подменяется в тестах: core.clock = lambda: …) ----------
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


clock = _utcnow


def now_dt() -> datetime:
    return clock().replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now() -> str:
    return iso(now_dt())


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def ms_between(a: str | None, b: str | None) -> int:
    da, db_ = parse_iso(a), parse_iso(b)
    return int((db_ - da).total_seconds() * 1000) if da and db_ else 0


# Москва без перехода на летнее время с 2014 г.; для CSV (людям), API отдаёт UTC.
LOCAL_TZ = timezone(timedelta(minutes=int(os.environ.get("KSIK_TZ_OFFSET_MIN", "180"))))


def local_str(s: str | None) -> str:
    d = parse_iso(s)
    return d.astimezone(LOCAL_TZ).strftime("%d.%m.%Y %H:%M") if d else ""


# ---------- ошибки ----------
class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


def bad(message: str, **extra) -> ApiError:
    return ApiError(400, "bad_request", message, **extra)


def not_found(message: str = "Не найдено") -> ApiError:
    return ApiError(404, "not_found", message)


def forbidden(message: str = "Нет доступа") -> ApiError:
    return ApiError(403, "forbidden", message)


class Raw:
    """Ответ не-JSON (CSV, статика): тело в байтах и заголовки."""
    def __init__(self, data: bytes, content_type: str, headers: list[tuple[str, str]] | None = None):
        self.data, self.content_type, self.headers = data, content_type, headers or []


# ---------- запрос ----------
class Request:
    def __init__(self, environ: dict, params: dict):
        self.environ = environ
        self.method = environ["REQUEST_METHOD"]
        self.path = environ.get("PATH_INFO", "")
        self.params = params
        self._json = None
        self.query = {k: v[-1] for k, v in parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True).items()}
        self.con = None        # sqlite3.Connection на время запроса (ставит app.application)
        self.user = None       # sqlite3.Row текущего пользователя или None
        self.session_hash = None
        self.set_cookies: list[str] = []
        self.commit_anyway = False  # записать изменения, даже если обработчик завершился ApiError (счётчик промахов входа)

    def header(self, name: str) -> str | None:
        return self.environ.get("HTTP_" + name.upper().replace("-", "_"))

    def cookie(self, name: str) -> str | None:
        raw = self.environ.get("HTTP_COOKIE")
        if not raw:
            return None
        c = SimpleCookie()
        try:
            c.load(raw)
        except CookieError:
            return None
        m = c.get(name)
        return m.value if m else None

    def json(self) -> dict:
        if self._json is None:
            try:
                n = int(self.environ.get("CONTENT_LENGTH") or 0)
            except ValueError:
                n = 0
            if n > MAX_BODY:
                raise ApiError(413, "bad_request", "Слишком большой запрос")
            raw = self.environ["wsgi.input"].read(n) if n > 0 else b""
            try:
                self._json = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise bad("Тело запроса — не JSON")
            if not isinstance(self._json, dict):
                raise bad("Ожидался JSON-объект")
        return self._json

    def int_param(self, name: str) -> int:
        v = self.params.get(name, "")
        if not v.isdigit() or len(v) > 12:
            raise not_found()
        return int(v)

    def user_agent(self) -> str:
        return (self.header("User-Agent") or "")[:200]


# ---------- проверка ввода ----------
def req_str(body: dict, key: str, *, min_len: int = 1, max_len: int = 200, field: str | None = None,
            label: str = "Поле") -> str:
    v = body.get(key)
    if not isinstance(v, str):
        raise bad(f"{label}: нужна строка", field=field or key)
    v = v.strip()
    if not (min_len <= len(v) <= max_len) or any(ord(ch) < 32 for ch in v):
        raise bad(f"{label}: от {min_len} до {max_len} символов", field=field or key)
    return v


def opt_str(body: dict, key: str, *, max_len: int = 200, field: str | None = None, label: str = "Поле") -> str | None:
    v = body.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    return req_str(body, key, max_len=max_len, field=field, label=label)


def check_group_name(v) -> str:
    if not isinstance(v, str) or not GROUP_RX.fullmatch(v.strip()):
        raise bad("Группа — две пары цифр через дефис, например 52-55", field="group")
    return v.strip()


def check_login(v, field: str = "login") -> str:
    if not isinstance(v, str) or not LOGIN_RX.fullmatch(v.strip()):
        raise bad("Логин: 3–40 символов, латиница, цифры, точка, дефис, подчёркивание", field=field)
    return v.strip()


def id_list(body: dict, key: str = "ids", max_n: int = 500) -> list[int]:
    ids = body.get(key)
    if not isinstance(ids, list) or not (1 <= len(ids) <= max_n) or not all(
            isinstance(i, int) and not isinstance(i, bool) and i > 0 for i in ids):
        raise bad(f"Нужен список id (1–{max_n})", field=key)
    return list(dict.fromkeys(ids))


def search_norm(s: str | None) -> str:
    """Поиск по ФИО: без регистра, ё = е, лишние пробелы схлопнуты (CONTRACT §11.2)."""
    return re.sub(r"\s+", " ", (s or "").casefold().replace("ё", "е")).strip()


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

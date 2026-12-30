"""Статика сборки «колледж» (dist/college) тем же процессом — для простого развёртывания.

В колледже статику лучше отдаёт nginx/Apache (README_SERVER.md), но и так работает.
Путь нормализуется и обязан остаться внутри корня (защита от ../); скрытые файлы не отдаются.
§22: код кабинета преподавателя (js/screens/teacher*.js) отдаётся только по сессии преподавателя/админа — студенту
и гостю 404; клиент грузит его лениво (import()) только для роли teacher. Заголовки безопасности на всех файлах.
"""
from __future__ import annotations

import mimetypes
import os
import re
from pathlib import Path

ROOT = Path(os.environ.get("KSIK_STATIC", Path(__file__).resolve().parent.parent / "dist" / "college")).resolve()
# Trusted Types: клиент не пользуется innerHTML/eval и т. п. — любая такая попытка будет заблокирована браузером
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "font-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; object-src 'none'; "
       "frame-ancestors 'none'; require-trusted-types-for 'script'; trusted-types 'none'")
PERMISSIONS = ("camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), bluetooth=(), hid=(), "
               "midi=(), interest-cohort=(), browsing-topics=()")
COMMON = [("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"), ("Permissions-Policy", PERMISSIONS),
          ("Cross-Origin-Opener-Policy", "same-origin"), ("Cross-Origin-Resource-Policy", "same-origin"),
          ("X-Robots-Tag", "noindex, nofollow")]
STAFF_ONLY = re.compile(r"^js/screens/teacher[A-Za-z0-9_-]*\.js$")
ROBOTS = b"User-agent: *\nDisallow: /\n"
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".txt": "text/plain; charset=utf-8"}


def resolve(path: str) -> Path | None:
    root = ROOT
    rel = path.lstrip("/") or "index.html"
    if any(part.startswith(".") for part in rel.split("/")) or "\\" in rel or "\x00" in rel:
        return None
    p = (root / rel).resolve()
    try:
        p.relative_to(root)
    except ValueError:
        return None
    if p.is_dir():
        p = p / "index.html"
    return p if p.is_file() else None


def _is_staff(environ: dict) -> bool:
    """Сессия преподавателя/админа по cookie (та же проверка, что у API)."""
    from . import auth, db  # поздний импорт: app → static
    from .core import Request
    req = Request(environ, {})
    try:
        req.con = db.connect()
    except Exception:
        return False
    try:
        auth.load_session(req)
        req.con.commit()
        return req.user is not None and req.user["role"] in ("teacher", "admin") and not req.user["must_change_pw"]
    finally:
        req.con.close()


def _sec_headers(environ: dict) -> list[tuple[str, str]]:
    from .app import hsts
    return [*COMMON, *hsts(environ)]


def serve(environ: dict, start_response):
    method = environ["REQUEST_METHOD"]
    path = environ.get("PATH_INFO", "") or "/"
    if method not in ("GET", "HEAD"):
        start_response("405 Method Not Allowed", [("Allow", "GET, HEAD"), ("Content-Type", "text/plain; charset=utf-8"),
                                                  ("Content-Length", "0")])
        return [b""]
    if path == "/robots.txt":   # учебная система с личными данными — не индексировать
        start_response("200 OK", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(ROBOTS))),
                                  *_sec_headers(environ)])
        return [b"" if method == "HEAD" else ROBOTS]
    p = resolve(path)
    staff_only = p is not None and STAFF_ONLY.match(p.relative_to(ROOT).as_posix()) is not None
    if staff_only and not _is_staff(environ):
        p = None   # студенту и гостю — как будто файла нет
    if p is None:
        body = "Не найдено".encode("utf-8")
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"),
                                         ("Content-Length", str(len(body))), *_sec_headers(environ)])
        return [b"" if method == "HEAD" else body]
    data = p.read_bytes()
    ctype = TYPES.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    cache = "private, no-store" if staff_only else ("no-cache" if p.suffix == ".html" else "public, max-age=3600")
    headers = [("Content-Type", ctype), ("Content-Length", str(len(data))), *_sec_headers(environ), ("Cache-Control", cache)]
    if p.suffix == ".html":
        headers += [("Content-Security-Policy", CSP), ("X-Frame-Options", "DENY")]
    start_response("200 OK", headers)
    return [b"" if method == "HEAD" else data]

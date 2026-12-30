"""Статика сборки «колледж» (dist/college) тем же процессом — для простого развёртывания.

В колледже статику лучше отдаёт nginx/Apache (README_SERVER.md), но и так работает.
Путь нормализуется и обязан остаться внутри корня (защита от ../); скрытые файлы не отдаются.
"""
from __future__ import annotations

import mimetypes
import os
from pathlib import Path

ROOT = Path(os.environ.get("KSIK_STATIC", Path(__file__).resolve().parent.parent / "dist" / "college")).resolve()
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "base-uri 'none'; form-action 'self'; object-src 'none'; frame-ancestors 'self'")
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


def serve(environ: dict, start_response):
    method = environ["REQUEST_METHOD"]
    path = environ.get("PATH_INFO", "") or "/"
    if method not in ("GET", "HEAD"):
        start_response("405 Method Not Allowed", [("Allow", "GET, HEAD"), ("Content-Type", "text/plain; charset=utf-8"),
                                                  ("Content-Length", "0")])
        return [b""]
    p = resolve(path)
    if p is None:
        body = "Не найдено".encode("utf-8")
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"),
                                         ("Content-Length", str(len(body))), ("X-Content-Type-Options", "nosniff")])
        return [b"" if method == "HEAD" else body]
    data = p.read_bytes()
    ctype = TYPES.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    headers = [("Content-Type", ctype), ("Content-Length", str(len(data))), ("X-Content-Type-Options", "nosniff"),
               ("Referrer-Policy", "same-origin"),
               ("Cache-Control", "no-cache" if p.suffix == ".html" else "public, max-age=3600")]
    if p.suffix == ".html":
        headers += [("Content-Security-Policy", CSP), ("X-Frame-Options", "SAMEORIGIN")]
    start_response("200 OK", headers)
    return [b"" if method == "HEAD" else data]

"""WSGI-приложение «Мастерская КСиК» (PEP 3333): маршруты CONTRACT.md §4, §11.6, §12, JSON, CSRF, сессии, статика.

Разработка: `python3 -m server.app --port 8080` (wsgiref, http://localhost:8080, включает KSIK_DEV=1) — не для
работы в колледже: docs.python.org/3/library/wsgiref.html — «not recommended for production».
В колледже: тот же объект `application` под gunicorn/uWSGI за nginx или под Apache mod_wsgi (README_SERVER.md).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import traceback
from http import HTTPStatus
from typing import Callable, Iterable

from . import auth, captcha, db, guard, journal, lectures, limits, play, profile, schedule, static, teacher
from .core import MAX_BODY, ApiError, Raw, Request

VERSION = "1.0.0"
_migrated = False
_mig_lock = threading.Lock()


def _db():
    global _migrated
    con = db.connect()
    if not _migrated:
        with _mig_lock:
            db.migrate(con)
            _migrated = True
    return con


# ---------- обработчики ----------
def health(req: Request):
    try:
        bank = db.current_bank(req.con)
        state = "ok"
    except Exception as e:  # health не должен падать — он для мониторинга
        bank, state = None, f"error: {type(e).__name__}"
    return 200, {"ok": state == "ok", "version": VERSION, "bankVersion": bank, "db": state}


# (метод, шаблон, обработчик). {name} — сегмент пути. Порядок = CONTRACT.md §4, затем §11.6.
ROUTES: list[tuple[str, str, Callable]] = [
    ("GET", "/api/health", health),
    # 4.1 вход
    ("POST", "/api/auth/challenge", captcha.challenge),      # §26 капча: одноразовый вызов (доказательство работы)
    ("POST", "/api/auth/login", auth.login),
    ("POST", "/api/auth/logout", auth.logout),
    ("GET", "/api/auth/me", auth.me),
    ("POST", "/api/auth/change-password", auth.change_password),
    ("POST", "/api/auth/register", auth.register),
    ("POST", "/api/auth/reset/info", auth.reset_info),       # §22 одноразовая ссылка сброса: проверить
    ("POST", "/api/auth/reset", auth.reset_password),        # §22 одноразовая ссылка сброса: новый пароль
    # 4.2 студент
    ("GET", "/api/chapters", play.chapters),
    ("GET", "/api/chapters/{chapterId}", play.chapter),
    ("POST", "/api/work-orders/{woId}/run", play.start_work_order),
    ("POST", "/api/work-orders/{woId}/retake", play.retake_work_order),   # §14.2 «Пройти работу заново»
    ("POST", "/api/chapters/{chapterId}/endless", play.start_endless),
    ("GET", "/api/runs/{runId}", play.get_run),
    ("POST", "/api/runs/{runId}/next", play.next_task),
    ("POST", "/api/runs/{runId}/open", play.open_task),             # §13.1 Назад/Вперёд
    ("PUT", "/api/attempts/{attemptId}/draft", play.save_draft),    # §13.1 черновик ответа
    ("POST", "/api/attempts/{attemptId}/answer", play.answer),
    ("POST", "/api/attempts/{attemptId}/inspect", play.inspect),
    ("POST", "/api/attempts/{attemptId}/locate", play.locate),
    ("POST", "/api/runs/{runId}/events", play.events),
    # 12 профиль и лекции
    ("GET", "/api/me/profile", profile.me_profile),
    ("GET", "/api/lectures", lectures.lecture_list),
    ("GET", "/api/lectures/{lectureId}", lectures.lecture_get),
    # 4.3 аттестация и акт
    ("POST", "/api/attestation/join", play.attestation_join),
    ("POST", "/api/attestation/{examAttemptId}/finish", play.attestation_finish),
    ("GET", "/api/attestation/{examAttemptId}", play.attestation_get),
    ("GET", "/api/acts/{actId}", play.act_get),
    # 4.4 преподаватель
    ("GET", "/api/t/groups", teacher.groups),
    ("GET", "/api/t/outline", teacher.outline),
    ("POST", "/api/t/groups", teacher.group_create),
    ("GET", "/api/t/groups/{groupId}/table", teacher.table),
    ("GET", "/api/t/students/{userId}", teacher.student),
    ("GET", "/api/t/attempts/{attemptId}", teacher.attempt),
    ("GET", "/api/t/groups/{groupId}/frequent-errors", teacher.frequent_errors),
    ("GET", "/api/t/groups/{groupId}/export.csv", teacher.export_csv),
    ("GET", "/api/t/groups/{groupId}/export.xlsx", journal.export_xlsx),   # раунд C: ведомость Excel
    ("POST", "/api/t/students/{userId}/reset-password", teacher.reset_password),
    ("GET", "/api/t/acts/check/{code}", teacher.act_check),
    ("PUT", "/api/t/students/{userId}/oral", teacher.set_oral),          # §26 устный ответ — третья оценка
    ("POST", "/api/t/runs/{runId}/reset", teacher.reset_run),
    ("POST", "/api/t/work-orders/{woId}/reopen", teacher.reopen_wo),              # §17 «Открыть снова»
    ("GET", "/api/t/groups/{groupId}/reopen-log", teacher.reopen_log),            # §17 журнал открытий
    ("GET", "/api/t/groups/{groupId}/coincidences", teacher.coincidences),        # §17 совпадения неверных ответов
    ("PUT", "/api/t/students/{userId}/variant", teacher.set_variant),
    ("POST", "/api/t/groups/{groupId}/students", teacher.add_students),
    # 11.6 удаление и блокировка
    ("POST", "/api/t/students/delete", teacher.delete_students),
    ("GET", "/api/t/groups/{groupId}/deleted-students", teacher.deleted_students),   # правка 30.12: корзина
    ("POST", "/api/t/students/restore", teacher.restore_students),
    ("POST", "/api/t/students/purge", teacher.purge_students),
    ("POST", "/api/t/students/block", teacher.block_students),
    # 12 карточка студента: правка, пароль, профиль с оценками, ручная оценка
    ("PATCH", "/api/t/students/{userId}", teacher.update_student),
    ("POST", "/api/t/students/{userId}/password", teacher.set_password),
    ("POST", "/api/t/students/{userId}/reset-link", teacher.reset_link),          # §22 одноразовая ссылка сброса
    ("GET", "/api/t/security-log", teacher.security_log),                          # §22 подозрительные входы
    ("GET", "/api/t/students/{userId}/profile", profile.t_profile),
    ("PATCH", "/api/t/students/{userId}/grades", profile.t_set_grade),
    # 13.2 время на выполнение
    ("GET", "/api/t/time-limits", limits.get_limits),
    ("PUT", "/api/t/time-limits", limits.put_limits),
    # 14.3 расписание: открыть / закрыть работы, «Пройти заново» — сколько раз
    ("GET", "/api/t/schedule", schedule.get_schedule),
    ("PUT", "/api/t/schedule", schedule.put_schedule),
]
# пути, доступные при mustChangePassword (CONTRACT §4)
ALLOW_MUST_CHANGE = {"/api/auth/me", "/api/auth/logout", "/api/auth/change-password", "/api/auth/login",
                     "/api/auth/register", "/api/health", "/api/auth/reset/info", "/api/auth/reset", "/api/auth/challenge"}


def _compile(pattern: str) -> re.Pattern:
    rx = re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[A-Za-z0-9._-]+)", re.escape(pattern))
    return re.compile("^" + rx + "$")


_COMPILED = [(m, _compile(p), h) for m, p, h in ROUTES]
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
# scrypt (~0,1 с) не держим под блокировкой записи: 30 входов в начале пары не должны выстраиваться в очередь.
# Гонки здесь безопасны: уникальность логина держит индекс БД, счётчик промахов — приблизительный.
SLOW_HASH = {"/api/auth/login", "/api/auth/register", "/api/auth/change-password", "/api/auth/reset"}


def check_csrf(req: Request) -> None:
    """CONTRACT §4: X-KSIK: 1 + Origin своего хоста на изменяющих запросах (MDN: CSRF, SameSite, Origin)."""
    if req.method not in UNSAFE:
        return
    if req.header("X-KSIK") != "1":
        raise ApiError(403, "csrf", "Нет заголовка X-KSIK")
    origin = req.header("Origin")
    host = req.header("Host") or req.environ.get("SERVER_NAME", "")
    if origin is not None and re.sub(r"^https?://", "", origin) != host:
        raise ApiError(403, "csrf", "Чужой Origin")


# §22: заголовки безопасности на каждый ответ API (MDN: CSP, CORP, COOP, Permissions-Policy, HSTS)
API_HEADERS = [("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
               ("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"),
               ("X-Frame-Options", "DENY"), ("Cross-Origin-Resource-Policy", "same-origin"),
               ("Cross-Origin-Opener-Policy", "same-origin"), ("X-Robots-Tag", "noindex, nofollow"),
               ("Permissions-Policy", static.PERMISSIONS)]


def hsts(environ: dict) -> list[tuple[str, str]]:
    """HSTS только по HTTPS (по HTTP браузер его игнорирует, а на localhost он вреден)."""
    r = Request(environ, {})
    return [("Strict-Transport-Security", "max-age=31536000; includeSubDomains")] if guard.is_https(r) else []


def _respond(start_response, status: int, body, extra_headers=(), environ: dict | None = None) -> Iterable[bytes]:
    if isinstance(body, Raw):
        data, ctype, more = body.data, body.content_type, body.headers
    else:
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        ctype, more = "application/json; charset=utf-8", []
    headers = [("Content-Type", ctype), ("Content-Length", str(len(data))), *API_HEADERS,
               *(hsts(environ) if environ else []), *more, *extra_headers]
    if status == 429 and isinstance(body, dict):
        ra = (body.get("error") or {}).get("retryAfterSec")
        if ra:
            headers.append(("Retry-After", str(int(ra))))
    start_response(f"{status} {HTTPStatus(status).phrase}", headers)
    return [data]


def _handle(req: Request, handler: Callable, path: str):
    check_csrf(req)
    if req.method in UNSAFE and path not in SLOW_HASH:
        req.con.execute("BEGIN IMMEDIATE")  # один писатель за раз: без гонок двойной отправки (sqlite.org/lang_transaction.html)
    auth.load_session(req)
    if req.user is not None and req.user["must_change_pw"] and path not in ALLOW_MUST_CHANGE:
        raise ApiError(403, "must_change_password", "Сначала смени первичный пароль")
    return handler(req)


def _error(e: ApiError) -> dict:
    return {"error": {"code": e.code, "message": e.message, **e.extra}}


def application(environ: dict, start_response) -> Iterable[bytes]:
    method = environ["REQUEST_METHOD"]
    # SCRIPT_NAME + PATH_INFO: работает и при монтировании в корень, и при `WSGIScriptAlias /api …` (PEP 3333)
    path = (environ.get("SCRIPT_NAME", "").rstrip("/") + environ.get("PATH_INFO", "")) or "/"
    if not path.startswith("/api/"):
        return static.serve(environ, start_response)
    # §22: размер тела — до разбора маршрута (JSON у нас ≤ 256 КБ; загрузки файлов в API нет)
    try:
        clen = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        clen = -1
    if clen < 0 or clen > MAX_BODY:
        return _respond(start_response, 413, {"error": {"code": "too_large", "message": "Слишком большой запрос"}},
                        environ=environ)
    if environ.get("HTTP_TRANSFER_ENCODING", "").lower() == "chunked":
        return _respond(start_response, 411, {"error": {"code": "bad_request", "message": "Нужен Content-Length"}},
                        environ=environ)
    allowed = []
    for m, rx, handler in _COMPILED:
        mt = rx.match(path)
        if not mt:
            continue
        if m != method:
            allowed.append(m)
            continue
        req = Request(environ, mt.groupdict())
        try:
            req.con = _db()
        except Exception as e:
            print(f"503 db {method} {path}" + (f": {e}" if isinstance(e, db.MigrationConflict) else ""), file=sys.stderr)
            return _respond(start_response, 503, {"error": {"code": "internal", "message": "База данных недоступна"}})
        try:
            status, body = _handle(req, handler, path)
            req.con.commit()
            return _respond(start_response, status, body, [("Set-Cookie", c) for c in req.set_cookies], environ)
        except ApiError as e:
            req.con.commit() if req.commit_anyway else req.con.rollback()
            return _respond(start_response, e.status, _error(e), environ=environ)
        except Exception:  # технический лог без ответов и паролей: только место ошибки
            req.con.rollback()
            print(f"500 {method} {path}\n{traceback.format_exc(limit=4) if os.environ.get('KSIK_DEV') == '1' else ''}",
                  file=sys.stderr)
            return _respond(start_response, 500, {"error": {"code": "internal", "message": "Ошибка сервера"}},
                            environ=environ)
        finally:
            req.con.close()
    if allowed:
        return _respond(start_response, 405, {"error": {"code": "bad_request", "message": "Метод не разрешён"}},
                        [("Allow", ", ".join(sorted(set(allowed))))])
    return _respond(start_response, 404, {"error": {"code": "not_found", "message": "Нет такого адреса"}})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Мастерская КСиК — сервер разработки (wsgiref, не для колледжа)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("KSIK_PORT", "8080")))
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args(argv)
    if os.environ.get("KSIK_DEV") != "1":
        os.environ["KSIK_DEV"] = "1"  # cookie без Secure и __Host-: иначе браузер не сохранит её по http://localhost
        print("KSIK_DEV=1: встроенный сервер — только для разработки", file=sys.stderr)
    from wsgiref.simple_server import make_server

    con = _db()
    try:
        bank = db.current_bank(con)
    finally:
        con.close()
    print(f"Мастерская КСиК (разработка): http://localhost:{a.port}/ · /api/health · банк: {bank or 'НЕ ЗАГРУЖЕН'}")
    print(f"статика: {static.ROOT}{'' if static.ROOT.exists() else '  (нет — сначала npm run build:college)'}")
    print(f"БД: {db.DB_PATH}")
    make_server(a.host, a.port, application).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())

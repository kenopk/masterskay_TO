"""Вход, регистрация, сессии, роли (CONTRACT.md §4.1, §11.1, §11.5, §12; architecture.md §5.5).

§12 (23.12.2026): вход = логин + пароль (логин уникален для всех); группа — только при регистрации.
§22 (30.12.2026, раунд «безопасность»): пароли — ТОЛЬКО scrypt-хеши, открытый пароль от преподавателя больше не
хранится и никому не показывается; забыл пароль — преподаватель выдаёт одноразовую ссылку сброса (reset_*).
Лимиты 429 (guard.py) на вход, регистрацию, смену пароля и ссылки сброса; подозрительные входы — в audit_log.

Сессия: secrets.token_urlsafe(32) в cookie (HttpOnly, SameSite=Strict, Path=/; в продакшене __Host- и Secure),
в cookie нет ни роли, ни логина — только случайный id; в БД — только SHA-256 токена. Срок 8 ч, бездействие 2 ч.
Блокировка, смена и сброс пароля закрывают все сессии пользователя.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import timedelta

from . import guard, policy, security, settings
from .core import (ApiError, Request, bad, check_group_name, check_login, cookie_name, dev, dumps, forbidden,
                   iso, not_found, now, now_dt, opt_str, parse_iso, req_str)

SESSION_HOURS = 8
IDLE_HOURS = 2
ONLINE_MIN = 5
MAX_FAILS = 5
MAX_SESSIONS = 10
LOCK_MIN = 5
BLOCKED_MSG = "Учётная запись заблокирована. Обратитесь к преподавателю."
DELETED_MSG = "Учётная запись удалена преподавателем. Если это ошибка, обратитесь к преподавателю — профиль можно восстановить."
_DUMMY_HASH = None


def audit(con, actor_id, action: str, target: str | None = None, details: dict | None = None) -> None:
    con.execute("INSERT INTO audit_log(at, actor_id, action, target, details_json) VALUES (?, ?, ?, ?, ?)",
                (now(), actor_id, action, target, dumps(details) if details is not None else None))


def me_json(con, u) -> dict:
    g = None
    if u["group_id"] is not None:
        gr = con.execute("SELECT id, name FROM study_group WHERE id = ?", (u["group_id"],)).fetchone()
        g = {"id": gr["id"], "name": gr["name"]}
    return {"id": u["id"], "login": u["login"], "role": u["role"],
            "name": {"last": u["last_name"], "first": u["first_name"], "middle": u["middle_name"]},
            "group": g, "mustChangePassword": bool(u["must_change_pw"]),
            # §12: вход с паролем, который задал преподаватель — клиент предлагает (не требует) сменить его.
            # §22: сам пароль не хранится, только отметка «задал преподаватель» (кто и когда)
            "passwordFromTeacher": u["teacher_pw_at"] is not None}


# ---------- сессии ----------
def _set_cookie(req: Request, token: str, max_age: int) -> None:
    # §22: SameSite=Strict — cookie не уходит ни с одного запроса с чужого сайта (API зовётся только со своей страницы)
    attrs = [f"{cookie_name()}={token}", "Path=/", "HttpOnly", "SameSite=Strict", f"Max-Age={max_age}"]
    if not dev():
        attrs.append("Secure")
    req.set_cookies.append("; ".join(attrs))


def start_session(req: Request, u) -> None:
    con = req.con
    tok, sha = security.new_session_token()
    t = now_dt()
    hint = guard.device_hint(req.user_agent())  # не храним сам User-Agent
    others = con.execute("SELECT COUNT(*) FROM session WHERE user_id = ? AND expires_at > ? AND last_seen > ? "
                         "AND device_hint IS NOT ?",
                         (u["id"], iso(t), iso(t - timedelta(hours=IDLE_HOURS)), hint)).fetchone()[0]
    con.execute("INSERT INTO session(token_sha256, user_id, created_at, last_seen, expires_at, device_hint) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (sha, u["id"], iso(t), iso(t), iso(t + timedelta(hours=SESSION_HOURS)), hint))
    # §22: не больше MAX_SESSIONS живых сессий на учётку — старые закрываются (таблица не растёт от повторных входов)
    con.execute("DELETE FROM session WHERE user_id = ? AND token_sha256 NOT IN (SELECT token_sha256 FROM session "
                "WHERE user_id = ? ORDER BY last_seen DESC, created_at DESC LIMIT ?)", (u["id"], u["id"], MAX_SESSIONS))
    if others and u["role"] == "student":  # М09: вход со второго устройства — только флаг, без санкций
        con.execute("INSERT INTO flag(user_id, kind, at, count, details_json) VALUES (?, 'two_devices', ?, ?, NULL)",
                    (u["id"], iso(t), others + 1))
    con.execute("UPDATE user SET last_login_at = ?, failed_logins = 0, locked_until = NULL WHERE id = ?",
                (iso(t), u["id"]))
    req.session_hash = sha
    _set_cookie(req, tok, SESSION_HOURS * 3600)


def load_session(req: Request) -> None:
    """Находит пользователя по cookie. Просроченные и заблокированные — как без сессии."""
    tok = req.cookie(cookie_name())
    if not tok or len(tok) > 100:
        return
    sha = security.token_hash(tok)
    con = req.con
    row = con.execute("SELECT s.*, u.blocked_at, u.deleted_at FROM session s JOIN user u ON u.id = s.user_id "
                      "WHERE s.token_sha256 = ?", (sha,)).fetchone()
    if not row:
        return
    t = now_dt()
    exp, seen = parse_iso(row["expires_at"]), parse_iso(row["last_seen"])
    if row["blocked_at"] or row["deleted_at"] or not exp or exp <= t or not seen or seen + timedelta(hours=IDLE_HOURS) <= t:
        con.execute("DELETE FROM session WHERE token_sha256 = ?", (sha,))
        return
    if (t - seen).total_seconds() >= 60:  # не чаще раза в минуту — меньше записей
        con.execute("UPDATE session SET last_seen = ? WHERE token_sha256 = ?", (iso(t), sha))
    req.user = con.execute("SELECT * FROM user WHERE id = ?", (row["user_id"],)).fetchone()
    req.session_hash = sha


def end_sessions(con, user_id: int, except_hash: str | None = None) -> int:
    cur = con.execute("DELETE FROM session WHERE user_id = ? AND token_sha256 IS NOT ?", (user_id, except_hash))
    return cur.rowcount


# ---------- проверки прав ----------
def require_user(req: Request, allow_must_change: bool = False):
    if req.user is None:
        raise ApiError(401, "unauthorized", "Нужно войти")
    if req.user["must_change_pw"] and not allow_must_change:
        raise ApiError(403, "must_change_password", "Сначала смени первичный пароль")
    return req.user


def require_staff(req: Request):
    u = require_user(req)
    if u["role"] not in ("teacher", "admin"):
        raise forbidden("Только для преподавателя")
    return u


def teacher_group_ids(con, u) -> list[int]:
    if u["role"] == "admin":
        return [r[0] for r in con.execute("SELECT id FROM study_group ORDER BY name")]
    return [r[0] for r in con.execute(
        "SELECT g.id FROM teacher_group tg JOIN study_group g ON g.id = tg.group_id WHERE tg.teacher_id = ? "
        "ORDER BY g.name", (u["id"],))]


def require_group(req: Request, gid: int) -> None:
    if gid not in teacher_group_ids(req.con, req.user):
        raise forbidden("Это не ваша группа")


def require_student_of_mine(req: Request, uid: int):
    """Студент из групп преподавателя. Чужой — 404 (не раскрываем, что такой есть)."""
    # удалённый (в корзине, правка 30.12) — как нет: карточка, пароль, вариант недоступны до «Восстановить»
    s = req.con.execute("SELECT * FROM user WHERE id = ? AND role = 'student' AND deleted_at IS NULL", (uid,)).fetchone()
    if not s or s["group_id"] not in teacher_group_ids(req.con, req.user):
        raise not_found("Нет такого студента в ваших группах")
    return s


# ---------- обработчики §4.1 ----------
def _dummy_hash() -> str:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = security.hash_password("x" * 12)
    return _DUMMY_HASH


def login(req: Request):
    body = req.json()
    con = req.con
    login_ = body.get("login")  # §12: поле group старых клиентов игнорируется — логин уникален для всех
    password = body.get("password")
    if not isinstance(login_, str) or not isinstance(password, str) or not login_.strip() or not password:
        raise bad("Введи логин и пароль")
    # §22: всё, что ниже пишет в БД (счётчики лимитов, промахи, журнал), сохраняется и при ошибке входа
    req.commit_anyway = True
    ip = guard.client_ip(req)
    guard.housekeeping(con)
    guard.hit(req, "login_ip", ip)
    guard.check(req, "login_fail_ip", ip)
    from . import captcha
    captcha.verify(req, body, "login", login_)   # §26: доказательство работы + вопрос по фото при подозрении
    if len(password) > security.MAX_PASSWORD or len(login_) > 100:
        raise ApiError(401, "bad_credentials", "Неверный логин или пароль")
    u = con.execute("SELECT * FROM user WHERE login = ?", (login_.strip(),)).fetchone()  # COLLATE NOCASE
    t = now_dt()
    if u is None:
        security.verify_password(password, _dummy_hash())  # одинаковое время на любой промах
        nfail = guard.add(con, "login_fail_ip", ip)
        guard.note_failed_login(req, login_)
        if nfail <= 10:   # журнал не раздувается перебором: первые 10 за окно, дальше — «много логинов» и 429
            guard.event(con, "login_unknown", None, req)   # сам введённый логин не пишем: туда бывает вводят пароль
        raise ApiError(401, "bad_credentials", "Неверный логин или пароль")
    guard.check(req, "login_fail_user", str(u["id"]))
    lu = parse_iso(u["locked_until"])
    if lu and lu > t:
        raise ApiError(423, "locked", "Слишком много попыток. Подожди несколько минут.",
                       retryAfterSec=int((lu - t).total_seconds()) + 1)
    if not security.verify_password(password, u["pw_hash"]):
        fails = u["failed_logins"] + 1
        locked = iso(t + timedelta(minutes=LOCK_MIN)) if fails >= MAX_FAILS else None
        con.execute("UPDATE user SET failed_logins = ?, locked_until = ?, fails_streak = fails_streak + 1 WHERE id = ?",
                    (0 if locked else fails, locked, u["id"]))
        guard.add(con, "login_fail_ip", ip)
        guard.add(con, "login_fail_user", str(u["id"]))
        guard.note_failed_login(req, login_)
        guard.event(con, "login_failed", u["id"], req, {"inARow": u["fails_streak"] + 1}, actor_id=None)
        if locked:
            guard.event(con, "login_locked", u["id"], req, {"minutes": LOCK_MIN})
            raise ApiError(423, "locked", "Слишком много попыток. Подожди несколько минут.", retryAfterSec=LOCK_MIN * 60)
        raise ApiError(401, "bad_credentials", "Неверный логин или пароль")
    if u["deleted_at"]:   # правка 30.12: в корзине — вход запрещён (данные целы, преподаватель может восстановить)
        guard.event(con, "login_deleted", u["id"], req)
        raise ApiError(403, "deleted", DELETED_MSG)
    if u["blocked_at"]:
        guard.event(con, "login_blocked", u["id"], req)
        raise ApiError(403, "blocked", BLOCKED_MSG)
    req.commit_anyway = False
    if u["fails_streak"] >= settings.FAILS_BEFORE_SUCCESS:
        guard.event(con, "login_after_fails", u["id"], req, {"fails": u["fails_streak"]})
    if guard.remember_place(con, u["id"], req):
        guard.event(con, "login_new_place", u["id"], req)
    if security.needs_rehash(u["pw_hash"]):   # старые параметры scrypt → пересчитать новыми (пароль сейчас известен)
        con.execute("UPDATE user SET pw_hash = ? WHERE id = ?", (security.hash_password(password), u["id"]))
    start_session(req, u)
    con.execute("UPDATE user SET fails_streak = 0 WHERE id = ?", (u["id"],))
    audit(con, u["id"], "login", f"user:{u['id']}", {"ip": ip})
    u = con.execute("SELECT * FROM user WHERE id = ?", (u["id"],)).fetchone()
    return 200, {"user": me_json(con, u)}


def logout(req: Request):
    if req.session_hash:
        req.con.execute("DELETE FROM session WHERE token_sha256 = ?", (req.session_hash,))
    _set_cookie(req, "", 0)
    return 200, {"ok": True}


def me(req: Request):
    u = require_user(req, allow_must_change=True)
    return 200, {"user": me_json(req.con, u)}


def check_new_password(pw, field: str = "newPassword", login: str | None = None, names: tuple | list = ()) -> str:
    """§24: одно правило для регистрации, смены, ссылки сброса и пароля от преподавателя (server/policy.py).
    400 bad_request + field + problems (коды правил) — клиент подсвечивает невыполненные пункты подсказки."""
    if not isinstance(pw, str):
        raise bad("Введи пароль", field=field, problems=["length"])
    problems = policy.password_problems(pw, login, names)
    if problems:
        raise bad(policy.password_message(problems), field=field, problems=problems)
    return pw


def user_names(u) -> tuple:
    return (u["last_name"], u["first_name"], u["middle_name"])


def change_password(req: Request):
    u = require_user(req, allow_must_change=True)
    body = req.json()
    old = body.get("oldPassword")
    new = check_new_password(body.get("newPassword"), login=u["login"], names=user_names(u))
    guard.check(req, "change_pw_user", str(u["id"]))
    if not isinstance(old, str) or not security.verify_password(old, u["pw_hash"]):
        guard.add(req.con, "change_pw_user", str(u["id"]))
        req.commit_anyway = True
        raise ApiError(401, "bad_credentials", "Старый пароль неверный")
    # §12/§22: пароль — только scrypt-хеш; отметка «задал преподаватель» снимается
    req.con.execute("UPDATE user SET pw_hash = ?, must_change_pw = 0, teacher_pw_by = NULL, "
                    "teacher_pw_at = NULL WHERE id = ?", (security.hash_password(new), u["id"]))
    req.con.execute("DELETE FROM password_reset WHERE user_id = ?", (u["id"],))
    end_sessions(req.con, u["id"], except_hash=req.session_hash)
    audit(req.con, u["id"], "change_password", f"user:{u['id']}")
    return 200, {"ok": True}


def name_part(body: dict, key: str, field: str, label: str, required: bool = True) -> str | None:
    """§24: часть ФИО — нормализация пробелов, дефисов, апострофов; только буквы (server/policy.py)."""
    v = body.get(key)
    if v is None and not required:
        return None
    if not isinstance(v, str):
        raise bad(f"{label}: нужна строка", field=field)
    msg = policy.name_problem(v, label, required)
    if msg:
        raise bad(msg, field=field)
    return policy.normalize_name(v) or None


def person_name(body: dict, prefix: str = "") -> tuple[str, str, str | None]:
    last = name_part(body, "last", prefix + "last", "Фамилия")
    first = name_part(body, "first", prefix + "first", "Имя")
    middle = name_part(body, "middle", prefix + "middle", "Отчество", required=False)
    return last, first, middle


def login_taken(con, login_: str, except_id: int | None = None) -> bool:
    return con.execute("SELECT 1 FROM user WHERE login = ? AND id IS NOT ?", (login_, except_id)).fetchone() is not None


def login_conflict(login_: str, con=None) -> ApiError:
    if con is not None and con.execute("SELECT 1 FROM user WHERE login = ? AND deleted_at IS NOT NULL", (login_,)).fetchone():
        # правка 30.12: логин держит удалённый (в корзине) профиль — его можно восстановить
        return ApiError(409, "conflict", f"Логин «{login_}» занят удалённым профилем. Если это твой профиль, "
                        "попроси преподавателя восстановить его (Кабинет → Ещё → Удалённые студенты).", field="login")
    return ApiError(409, "conflict", f"Логин «{login_}» уже занят — придумай другой", field="login")


def create_student(con, group_id: int, login_: str, last: str, first: str, middle: str | None,
                   password: str, teacher_id: int | None = None) -> int:
    """teacher_id — пароль задал преподаватель: отмечаем кто и когда (сам пароль — только хеш, §22)."""
    if login_taken(con, login_):
        raise login_conflict(login_, con)
    t = now()
    pw_hash = security.hash_password(password)
    try:
        cur = con.execute("INSERT INTO user(login, role, group_id, last_name, first_name, middle_name, pw_hash, "
                          "must_change_pw, created_at, teacher_pw_by, teacher_pw_at) "
                          "VALUES (?, 'student', ?, ?, ?, ?, ?, 0, ?, ?, ?)",
                          (login_, group_id, last, first, middle, pw_hash, t, teacher_id, t if teacher_id else None))
    except sqlite3.IntegrityError:  # одновременная регистрация того же логина
        raise login_conflict(login_)
    con.execute("INSERT INTO enrollment(user_id, group_id, from_date) VALUES (?, ?, ?)", (cur.lastrowid, group_id, t))
    return cur.lastrowid


def register(req: Request):
    if os.environ.get("KSIK_REGISTRATION", "1") == "0":
        raise forbidden("Регистрация закрыта. Логин выдаёт преподаватель.")
    body = req.json()
    req.commit_anyway = True   # §22: счётчик регистраций с адреса растёт и при ошибке (перебор занятых логинов)
    from . import captcha
    captcha.verify(req, body, "register")   # §26: доказательство работы + вопрос по фото при подозрении
    guard.hit(req, "register_ip", guard.client_ip(req), "Слишком много регистраций с этого адреса. Попробуй через час.")
    name = body.get("name")  # {name:{last,first,middle}} по контракту; плоские last/first/middle тоже принимаются
    if isinstance(name, dict):
        last, first, middle = person_name(name, "name.")
    else:
        last, first, middle = person_name(body, "name.")
    gname = check_group_name(body.get("group"))
    login_ = check_login(body.get("login"))
    pw = check_new_password(body.get("password"), "password", login=login_, names=(last, first, middle))
    if "password2" in body and body.get("password2") != pw:  # повтор пароля сверяется и на клиенте
        raise bad("Пароли не совпадают", field="password2")
    con = req.con
    g = con.execute("SELECT id FROM study_group WHERE name = ?", (gname,)).fetchone()
    if not g:
        raise not_found(f"Группы {gname} нет. Попроси преподавателя её создать")
    uid = create_student(con, g["id"], login_, last, first, middle, pw)
    audit(con, uid, "register", f"user:{uid}", {"group": gname})
    guard.remember_place(con, uid, req)
    u = con.execute("SELECT * FROM user WHERE id = ?", (uid,)).fetchone()
    start_session(req, u)
    return 200, {"user": me_json(con, u)}


# ---------- §22: одноразовая ссылка сброса пароля ----------
def _reset_row(req: Request, token) -> sqlite3.Row:
    """Действующая (не использованная, не просроченная) ссылка или 400 reset_invalid. Промахи с адреса — лимит."""
    con = req.con
    ip = guard.client_ip(req)
    guard.check(req, "reset_ip", ip)
    row = None
    if isinstance(token, str) and 20 <= len(token) <= 100:
        row = con.execute("SELECT r.*, u.login, u.first_name, u.last_name, u.middle_name, u.deleted_at, u.blocked_at FROM password_reset r "
                          "JOIN user u ON u.id = r.user_id WHERE r.token_sha256 = ? AND r.used_at IS NULL "
                          "AND r.expires_at > ?", (security.token_hash(token), now())).fetchone()
    if row is None or row["deleted_at"] or row["blocked_at"]:
        guard.add(con, "reset_ip", ip)
        guard.event(con, "reset_link_bad", row["user_id"] if row else None, req)
        req.commit_anyway = True
        raise ApiError(400, "reset_invalid", "Ссылка недействительна: она уже использована, устарела или набрана "
                       "с ошибкой. Попроси у преподавателя новую.")
    return row


def reset_info(req: Request):
    """POST /auth/reset/info {token} → {login, firstName, expiresAt} — для экрана «Новый пароль» (без входа)."""
    row = _reset_row(req, req.json().get("token"))
    return 200, {"login": row["login"], "firstName": row["first_name"], "expiresAt": row["expires_at"]}


def reset_password(req: Request):
    """POST /auth/reset {token, newPassword} — одноразово: ставит новый пароль (хеш), гасит ВСЕ ссылки и сессии
    пользователя и сразу входит."""
    body = req.json()
    if not isinstance(body.get("newPassword"), str):
        check_new_password(None)
    row = _reset_row(req, body.get("token"))
    new = check_new_password(body.get("newPassword"), login=row["login"],
                             names=(row["last_name"], row["first_name"], row["middle_name"]))
    con = req.con
    t = now()
    cur = con.execute("UPDATE password_reset SET used_at = ? WHERE token_sha256 = ? AND used_at IS NULL",
                      (t, row["token_sha256"]))
    if cur.rowcount != 1:   # гонка двух вкладок: второй раз — как недействительная
        raise ApiError(400, "reset_invalid", "Ссылка уже использована. Попроси у преподавателя новую.")
    con.execute("DELETE FROM password_reset WHERE user_id = ? AND token_sha256 != ?", (row["user_id"], row["token_sha256"]))
    con.execute("UPDATE user SET pw_hash = ?, must_change_pw = 0, failed_logins = 0, locked_until = NULL, "
                "fails_streak = 0, teacher_pw_by = NULL, teacher_pw_at = NULL WHERE id = ?",
                (security.hash_password(new), row["user_id"]))
    end_sessions(con, row["user_id"])
    guard.event(con, "reset_link_used", row["user_id"], req)
    u = con.execute("SELECT * FROM user WHERE id = ?", (row["user_id"],)).fetchone()
    guard.remember_place(con, u["id"], req)
    start_session(req, u)
    return 200, {"user": me_json(con, u)}

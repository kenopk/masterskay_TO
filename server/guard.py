"""Лимиты запросов (ответ 429), адрес клиента и журнал подозрительных входов (п. 11–12 раунда «безопасность»).

Счётчики — в таблице rate_counter (фиксированное окно): общие для всех процессов gunicorn, переживают перезапуск,
старые окна удаляет housekeeping(). В журнал (audit_log) пишется адрес и грубая подпись устройства — НИКОГДА пароль,
токен или введённый логин неизвестной учётки (туда иногда по ошибке вводят пароль).
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import time

from . import settings
from .core import ApiError, Request, now

_last_housekeeping = 0.0
HOUSEKEEPING_SEC = 600


# ---------- адрес и устройство ----------
def _valid_ip(s: str | None) -> str | None:
    if not s:
        return None
    s = s.strip()
    try:
        return str(ipaddress.ip_address(s))
    except ValueError:
        return None


def client_ip(req: Request) -> str:
    """REMOTE_ADDR; за своим nginx (KSIK_TRUST_PROXY=1) — X-Real-IP или последний адрес X-Forwarded-For
    (последний дописал наш прокси; первые клиент может подделать)."""
    if settings.trust_proxy():
        ip = _valid_ip(req.header("X-Real-IP"))
        if not ip:
            xff = req.header("X-Forwarded-For") or ""
            ip = _valid_ip(xff.split(",")[-1]) if xff else None
        if ip:
            return ip
    return _valid_ip(req.environ.get("REMOTE_ADDR")) or "?"


def is_https(req: Request) -> bool:
    if req.environ.get("wsgi.url_scheme") == "https" or req.environ.get("HTTPS") in ("on", "1"):
        return True
    return settings.trust_proxy() and (req.header("X-Forwarded-Proto") or "").lower() == "https"


_BROWSERS = [("Edg/", "Edge"), ("YaBrowser/", "Яндекс Браузер"), ("OPR/", "Opera"), ("Firefox/", "Firefox"),
             ("Chrome/", "Chrome"), ("Safari/", "Safari")]
_OSES = [("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iPadOS"), ("Windows", "Windows"), ("Mac OS X", "macOS"),
         ("CrOS", "ChromeOS"), ("Linux", "Linux")]


def device_label(ua: str) -> str:
    """Грубо: «Chrome · Windows» — для преподавателя; сам User-Agent не храним."""
    b = next((name for key, name in _BROWSERS if key in ua), "браузер?")
    o = next((name for key, name in _OSES if key in ua), "система?")
    return f"{b} · {o}"


def device_hint(ua: str) -> str:
    return hashlib.sha256(ua.encode("utf-8")).hexdigest()[:16]


def place_key(ip: str) -> str:
    """Адрес в таблице «где входил» — HMAC (сам адрес хранится только в журнале событий)."""
    key = (settings.secret() or "ksik-dev").encode("utf-8")
    return hmac.new(key, ip.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


# ---------- лимиты ----------
def _window(sec: int) -> int:
    return int(time.time()) // sec * sec


def count(con, name: str, ident: str) -> int:
    limit, sec = settings.LIMITS[name]
    row = con.execute("SELECT count FROM rate_counter WHERE key = ? AND window_start = ?",
                      (f"{name}:{ident}", _window(sec))).fetchone()
    return row[0] if row else 0


def add(con, name: str, ident: str, n: int = 1) -> int:
    limit, sec = settings.LIMITS[name]
    w = _window(sec)
    con.execute("INSERT INTO rate_counter(key, window_start, count) VALUES (?, ?, ?) "
                "ON CONFLICT(key, window_start) DO UPDATE SET count = count + excluded.count", (f"{name}:{ident}", w, n))
    return con.execute("SELECT count FROM rate_counter WHERE key = ? AND window_start = ?",
                       (f"{name}:{ident}", w)).fetchone()[0]


def retry_after(name: str) -> int:
    _, sec = settings.LIMITS[name]
    return max(1, _window(sec) + sec - int(time.time()))


def too_many(req: Request, name: str, ident: str, message: str = "Слишком много попыток. Подожди и попробуй снова.") -> ApiError:
    """429 + запись в журнал (один раз на окно)."""
    req.commit_anyway = True
    con = req.con
    key = f"rl_logged:{name}:{ident}"
    _, sec = settings.LIMITS[name]
    w = _window(sec)
    if not con.execute("SELECT 1 FROM rate_counter WHERE key = ? AND window_start = ?", (key, w)).fetchone():
        con.execute("INSERT INTO rate_counter(key, window_start, count) VALUES (?, ?, 1)", (key, w))
        event(con, "rate_limited", None, req, {"limit": name})
    return ApiError(429, "rate_limited", message, retryAfterSec=retry_after(name))


def check(req: Request, name: str, ident: str, message: str | None = None) -> None:
    """Счётчик уже на пределе → 429 (сам счётчик не растёт)."""
    limit, _ = settings.LIMITS[name]
    if count(req.con, name, ident) >= limit:
        raise too_many(req, name, ident, *(() if message is None else (message,)))


def hit(req: Request, name: str, ident: str, message: str | None = None) -> None:
    """+1 и 429, если предел превышен."""
    limit, _ = settings.LIMITS[name]
    if add(req.con, name, ident) > limit:
        raise too_many(req, name, ident, *(() if message is None else (message,)))


# ---------- журнал подозрительных событий ----------
# Виды (audit_log.action) и тексты для кабинета. Только эти попадают в «Подозрительные входы».
EVENTS = {
    "login_failed": "Неверный пароль",
    "login_locked": "5 неверных паролей подряд — вход закрыт на 5 минут",
    "login_after_fails": "Вход после нескольких неверных паролей",
    "login_new_place": "Вход с нового адреса или устройства",
    "login_blocked": "Попытка входа в заблокированную учётку",
    "login_deleted": "Попытка входа в удалённую учётку",
    "login_unknown": "Попытка входа с несуществующим логином",
    "ip_many_logins": "С одного адреса пробуют много разных логинов",
    "rate_limited": "Сработал лимит запросов (ответ 429)",
    "reset_link_issued": "Выдана одноразовая ссылка сброса пароля",
    "reset_link_used": "Пароль сброшен по одноразовой ссылке",
    "reset_link_bad": "Неверная или просроченная ссылка сброса",
    "exam_code_bad": "Неверный код аттестации (до 31.12.2026: кода больше нет)",
    "captcha_shown": "Перед входом показан вопрос по фото (подозрение на перебор)",
    "captcha_failed": "Неверный ответ на вопрос по фото или проверка браузера не пройдена",
}


def event(con, kind: str, user_id: int | None, req: Request | None, details: dict | None = None,
          actor_id: int | None = None) -> None:
    from .auth import audit  # без цикла импорта
    d = dict(details or {})
    if req is not None:
        d.setdefault("ip", client_ip(req))
        d.setdefault("device", device_label(req.user_agent()))
    audit(con, actor_id if actor_id is not None else user_id, kind, f"user:{user_id}" if user_id else None, d)


def remember_place(con, user_id: int, req: Request) -> bool:
    """Запоминает адрес+устройство входа; True — их раньше не было, а входы до этого были (новое место)."""
    pk, dh, t = place_key(client_ip(req)), device_hint(req.user_agent()), now()
    seen_any = con.execute("SELECT 1 FROM login_seen WHERE user_id = ? LIMIT 1", (user_id,)).fetchone() is not None
    row = con.execute("SELECT 1 FROM login_seen WHERE user_id = ? AND place = ? AND device = ?", (user_id, pk, dh)).fetchone()
    if row:
        con.execute("UPDATE login_seen SET last_at = ?, n = n + 1 WHERE user_id = ? AND place = ? AND device = ?",
                    (t, user_id, pk, dh))
        return False
    con.execute("INSERT INTO login_seen(user_id, place, device, first_at, last_at, n) VALUES (?, ?, ?, ?, ?, 1)",
                (user_id, pk, dh, t, t))
    # не больше 20 мест на учётку: старые вытесняются (без роста таблицы)
    con.execute("DELETE FROM login_seen WHERE user_id = ? AND rowid NOT IN (SELECT rowid FROM login_seen WHERE user_id = ? "
                "ORDER BY last_at DESC LIMIT 20)", (user_id, user_id))
    return seen_any


def note_failed_login(req: Request, login_: str) -> None:
    """Промах с этого адреса по логину login_: если разных логинов за окно ≥ MANY_LOGINS_DISTINCT — событие (раз в окно)."""
    con = req.con
    ip = client_ip(req)
    w = int(time.time()) // settings.MANY_LOGINS_WINDOW * settings.MANY_LOGINS_WINDOW
    lh = hashlib.sha256(login_.strip().casefold().encode("utf-8")).hexdigest()[:16]
    con.execute("INSERT OR IGNORE INTO rate_counter(key, window_start, count) VALUES (?, ?, 1)", (f"iplogin:{ip}:{lh}", w))
    n = con.execute("SELECT COUNT(*) FROM rate_counter WHERE window_start = ? AND key >= ? AND key < ?",
                    (w, f"iplogin:{ip}:", f"iplogin:{ip};")).fetchone()[0]
    if n >= settings.MANY_LOGINS_DISTINCT:
        key = f"many_logged:{ip}"
        if not con.execute("SELECT 1 FROM rate_counter WHERE key = ? AND window_start = ?", (key, w)).fetchone():
            con.execute("INSERT INTO rate_counter(key, window_start, count) VALUES (?, ?, 1)", (key, w))
            event(con, "ip_many_logins", None, req, {"distinct": n, "windowMin": settings.MANY_LOGINS_WINDOW // 60})


# ---------- уборка: просроченные сессии, ссылки сброса, старые окна лимитов ----------
def housekeeping(con, force: bool = False) -> None:
    global _last_housekeeping
    t = time.time()
    if not force and t - _last_housekeeping < HOUSEKEEPING_SEC:
        return
    _last_housekeeping = t
    nowiso = now()
    oldest = int(t) - max(sec for _, sec in settings.LIMITS.values()) - 3600
    con.execute("DELETE FROM rate_counter WHERE window_start < ?", (oldest,))
    con.execute("DELETE FROM session WHERE expires_at <= ?", (nowiso,))
    con.execute("DELETE FROM password_reset WHERE expires_at <= ? OR used_at IS NOT NULL", (nowiso,))
    con.execute("DELETE FROM challenge WHERE expires_at <= ? OR used_at IS NOT NULL", (nowiso,))   # §26 капча

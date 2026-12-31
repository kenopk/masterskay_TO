"""Капча без внешних сервисов (CONTRACT §26, по research/programmer/captcha-options.md, варианты 1 + 2).

1. Невидимое доказательство работы (proof-of-work) при входе и регистрации: POST /api/auth/challenge {purpose, login?}
   → {challenge: {id, bits, expiresAt, ttlSec, question}}; браузер (Web Crypto SHA-256) подбирает число nonce, чтобы
   SHA-256(f"{id}:{nonce}") начинался с `bits` нулевых бит, и отправляет `proof: {id, nonce}` вместе с логином. Вызов
   одноразовый (в БД — SHA-256 токена, срок KSIK_POW_TTL_SEC), сервер проверяет за микросекунды.
2. При подозрении (много неудачных входов с адреса, неверные пароли подряд в эту учётку, недавняя блокировка, много
   регистраций с адреса, «с одного адреса пробуют много логинов») к вызову добавляется вопрос: «Отметь на фото: …» по
   нашим фото с проверенной разметкой (bank.captcha: зоны verified, пока их нет — checked). Ответ — точка на фото
   (`proof.answer = {x, y}` в долях кадра) или текстовая альтернатива для экранного диктора (`{text}`: пример словами).

Честно: это замедляет скрипты-переборщики (тысячи входов/регистраций), но НЕ останавливает ИИ-агента в настоящем
браузере — он посчитает доказательство и найдёт деталь на фото так же, как человек. Главная защита от «нейросеть прошла
за студента» — устный ответ (третья оценка, §26) и аттестация на паре.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import timedelta

from . import bank as bankmod
from . import guard, settings
from .core import ApiError, Request, bad, iso, now, now_dt

PURPOSES = ("login", "register")
NUM_WORDS = ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять", "десять"]


def leading_zero_bits(digest: bytes) -> int:
    n = 0
    for byte in digest:
        if byte == 0:
            n += 8
            continue
        return n + (8 - byte.bit_length())
    return n


def pow_ok(token: str, nonce, bits: int) -> bool:
    if not isinstance(nonce, (str, int)) or isinstance(nonce, bool) or len(str(nonce)) > 32:
        return False
    return leading_zero_bits(hashlib.sha256(f"{token}:{nonce}".encode("utf-8")).digest()) >= bits


def solve(token: str, bits: int) -> str:
    """Для тестов и manage.py: подобрать nonce (на сервере в работе не используется)."""
    i = 0
    while not pow_ok(token, str(i), bits):
        i += 1
    return str(i)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------- подозрение ----------
def suspicion(req: Request, purpose: str, login_: str | None) -> str | None:
    """Причина показать вопрос по фото или None. Пороги — settings.SUSPECT_* (класс за NAT не задевают опечатки)."""
    con = req.con
    ip = guard.client_ip(req)
    if guard.count(con, "login_fail_ip", ip) >= settings.SUSPECT_IP_FAILS:
        return "ip_fails"
    if purpose == "register" and guard.count(con, "register_ip", ip) >= settings.SUSPECT_REGISTER_IP:
        return "register_many"
    since = iso(now_dt() - timedelta(minutes=10))
    if con.execute("SELECT 1 FROM audit_log WHERE action = 'ip_many_logins' AND at >= ? AND details_json LIKE ? LIMIT 1",
                   (since, f'%"ip":"{ip}"%')).fetchone():
        return "ip_many_logins"
    if purpose == "login" and isinstance(login_, str) and login_.strip() and len(login_) <= 100:
        u = con.execute("SELECT id, fails_streak FROM user WHERE login = ?", (login_.strip(),)).fetchone()
        if u:
            if u["fails_streak"] >= settings.SUSPECT_USER_STREAK:
                return "user_streak"
            lock_since = iso(now_dt() - timedelta(hours=settings.SUSPECT_LOCK_HOURS))
            if con.execute("SELECT 1 FROM audit_log WHERE action = 'login_locked' AND target = ? AND at >= ? LIMIT 1",
                           (f"user:{u['id']}", lock_since)).fetchone():
                return "user_locked"
    return None


# ---------- вопрос по фото ----------
def _question(con) -> tuple[dict, dict] | None:
    """(публичная часть, ответ) — случайная пара «фото × деталь» из bank.captcha; нет банка/пар — None."""
    try:
        b = bankmod.current(con)
    except ApiError:
        return None
    items = [x for x in (b.captcha or {}).get("items", []) if x.get("photo") in b.photos]
    rnd = secrets.SystemRandom()
    a, c = rnd.randint(2, 9), rnd.randint(1, 9)
    alt_ask = f"Сколько будет {NUM_WORDS[a]} плюс {NUM_WORDS[c]}? Напиши ответ цифрами."
    if not items:   # фото нет — только текстовый вопрос
        return ({"kind": "text", "ask": alt_ask, "photo": None, "alt": {"ask": alt_ask}},
                {"zones": [], "alt": str(a + c)})
    it = rnd.choice(items)
    ph = b.photos[it["photo"]]
    pub = {"kind": "photo", "ask": f"Отметь на фото: {it['ask']}",
           "photo": {"src": ph["src"], "width": ph["width"], "height": ph["height"]},   # подписи нет — она бы подсказала
           "alt": {"ask": alt_ask}, "tier": (b.captcha or {}).get("tier")}
    return pub, {"zones": it["zones"], "alt": str(a + c), "item": it["id"]}


def _inside(x: float, y: float, poly: list) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
            inside = not inside
    return inside


def answer_ok(ans: dict, given) -> bool:
    if not isinstance(given, dict):
        return False
    t = given.get("text")
    if isinstance(t, str):
        return t.strip().replace(" ", "") == ans.get("alt")
    x, y = given.get("x"), given.get("y")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in (x, y)):
        return False
    return any(_inside(float(x), float(y), poly) for poly in ans.get("zones", []))


# ---------- вызов ----------
def new_challenge(req: Request, purpose: str, force_question: bool = False, login_: str | None = None) -> dict:
    con = req.con
    token = secrets.token_urlsafe(24)
    bits = settings.pow_bits()
    ttl = settings.pow_ttl_sec()
    reason = "forced" if force_question else suspicion(req, purpose, login_)
    q = _question(con) if reason else None
    t = now_dt()
    con.execute("INSERT INTO challenge(id, purpose, bits, question_json, answer_json, created_at, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (_token_hash(token), purpose, bits, json.dumps(q[0], ensure_ascii=False) if q else None,
                 json.dumps(q[1], ensure_ascii=False) if q else None, iso(t), iso(t + timedelta(seconds=ttl))))
    if q:
        guard.event(con, "captcha_shown", None, req, {"reason": reason, "purpose": purpose})
    return {"id": token, "bits": bits, "expiresAt": iso(t + timedelta(seconds=ttl)), "ttlSec": ttl,
            "question": q[0] if q else None}


def challenge(req: Request):
    """POST /api/auth/challenge {purpose: "login"|"register", login?} → {challenge}"""
    body = req.json()
    purpose = body.get("purpose")
    if purpose not in PURPOSES:
        raise bad("purpose — login или register", field="purpose")
    req.commit_anyway = True
    guard.housekeeping(req.con)
    guard.hit(req, "challenge_ip", guard.client_ip(req))
    login_ = body.get("login") if isinstance(body.get("login"), str) else None
    return 200, {"challenge": new_challenge(req, purpose, login_=login_)}


def _fail(req: Request, code: str, message: str, status: int, purpose: str, login_: str | None, question: bool) -> ApiError:
    con = req.con
    ip = guard.client_ip(req)
    if code != "captcha_required":
        guard.add(con, "captcha_fail_ip", ip)
        guard.event(con, "captcha_failed", None, req, {"why": code, "purpose": purpose})
    req.commit_anyway = True
    return ApiError(status, code, message, challenge=new_challenge(req, purpose, force_question=question, login_=login_))


def verify(req: Request, body: dict, purpose: str, login_: str | None = None) -> None:
    """Проверка `proof` перед входом/регистрацией. Ошибки несут новый вызов (`challenge`) — клиент повторяет сам.
    400 captcha_failed — нет/просрочено/неверное доказательство; 403 captcha_required — нужен ответ на вопрос;
    400 captcha_wrong — ответ на вопрос неверный (новый вопрос в `challenge`)."""
    con = req.con
    guard.check(req, "captcha_fail_ip", guard.client_ip(req), "Слишком много неудачных проверок. Подожди 10 минут.")
    proof = body.get("proof")
    token = proof.get("id") if isinstance(proof, dict) else None
    row = None
    if isinstance(token, str) and 10 <= len(token) <= 100:
        row = con.execute("SELECT * FROM challenge WHERE id = ?", (_token_hash(token),)).fetchone()
    need = suspicion(req, purpose, login_)
    if (row is None or row["used_at"] is not None or row["purpose"] != purpose or row["expires_at"] <= now()
            or not pow_ok(token, proof.get("nonce"), row["bits"])):
        raise _fail(req, "captcha_failed", "Проверка браузера не прошла (страница долго была открыта?). Пробуем ещё раз.",
                    400, purpose, login_, bool(need))
    con.execute("UPDATE challenge SET used_at = ? WHERE id = ?", (now(), row["id"]))   # одноразовый
    if row["question_json"]:
        if not answer_ok(json.loads(row["answer_json"] or "{}"), proof.get("answer")):
            raise _fail(req, "captcha_wrong", "Ответ на вопрос не подошёл. Вот новый вопрос.", 400, purpose, login_, True)
        return
    if need:
        raise _fail(req, "captcha_required", "Перед входом ответь на вопрос — слишком много неудачных попыток.",
                    403, purpose, login_, True)

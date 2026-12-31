"""Настройки безопасности сервера и проверка окружения (раунд «безопасность», 30.12.2026).

Все секреты — только из переменных окружения (или файла var/ksik.env, который читает server/wsgi.py); в коде и в git
секретов нет. Значения по умолчанию — безопасные: в боевом режиме (без KSIK_DEV=1) сервер не стартует без KSIK_SECRET,
cookie — только Secure, БД не может лежать внутри папки статики.

| Переменная            | По умолчанию                     | Что это |
|-----------------------|----------------------------------|---------|
| KSIK_SECRET           | — (обязательна в бою, ≥ 32 симв.) | общий секрет: из него выводятся ключ актов и соль вариантов (если они не заданы и ещё не записаны в БД), HMAC адресов в «новый адрес входа» |
| KSIK_DB               | app/var/ksik.db                  | путь к SQLite (вне webroot) |
| KSIK_STATIC           | app/dist/college                 | папка собранного клиента |
| KSIK_ACT_KEY          | из KSIK_SECRET                   | ключ подписи актов (необязательно) |
| KSIK_SALT             | из KSIK_SECRET                   | соль вариантов (необязательно) |
| KSIK_REGISTRATION     | 1                                | 0 — самостоятельная регистрация закрыта |
| KSIK_TRUST_PROXY      | 0                                | 1 — доверять X-Real-IP / X-Forwarded-For / X-Forwarded-Proto от своего nginx |
| KSIK_RESET_TTL_MIN    | 30                               | срок одноразовой ссылки сброса пароля, минут (5–1440) |
| KSIK_DEV              | 0                                | 1 — разработка по http://localhost (cookie без Secure); НЕ в колледже |
| KSIK_TZ_OFFSET_MIN    | 180                              | часовой пояс для CSV/Excel (Москва) |
| KSIK_JOURNAL_MAP      | server/journal_map.json          | соответствие столбцов ведомости |
| KSIK_ENV_FILE         | app/var/ksik.env                 | файл КЛЮЧ=значение (права 600) |
| KSIK_TEACHER_PASSWORD | —                                | только для manage.py create-teacher/set-password (иначе спросит getpass) |
| KSIK_POW_BITS         | 15                               | §26 сложность проверки браузера при входе/регистрации (0–24; 0 — выкл.) |
| KSIK_POW_TTL_SEC      | 300                              | §26 сколько секунд живёт одноразовый вызов капчи |
| KSIK_GRADING          | server/grading.json              | §26 веса итога (лабы/аттестация/устно) и пороги оценки |
"""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path

MIN_SECRET = 32

# ---------- лимиты (п. 11): (сколько, окно в секундах). Счётчики — в БД (rate_counter), общие для всех процессов ----------
# Класс сидит за одним адресом NAT колледжа: лимиты по адресу щедрые, по логину — строгие.
LIMITS: dict[str, tuple[int, int]] = {
    "login_ip": (600, 600),            # любые попытки входа с одного адреса: 600 за 10 мин (2–3 группы на паре)
    "login_fail_ip": (100, 600),       # неудачные входы с одного адреса: 100 за 10 мин
    "login_fail_user": (20, 3600),     # неудачные входы в одну учётку: 20 за час (сверх блокировки 5 промахов → 5 мин)
    "register_ip": (80, 3600),         # регистрации с одного адреса: 80 за час (группа регистрируется на паре)
    "reset_ip": (30, 600),             # попытки воспользоваться ссылкой сброса с одного адреса: 30 за 10 мин
    "reset_issue_teacher": (60, 3600),  # выдача ссылок сброса одним преподавателем: 60 за час
    "reset_issue_user": (5, 3600),     # ссылок сброса на одного студента: 5 за час
    "challenge_ip": (2000, 600),       # §26: выдача капчи (вызовов) одному адресу: 2000 за 10 мин (класс за NAT)
    "captcha_fail_ip": (60, 600),      # §26: неверные ответы капчи/проверки браузера с одного адреса: 60 за 10 мин
    "change_pw_user": (10, 600),       # смена пароля (неверный старый пароль): 10 за 10 мин
    "events_user": (300, 600),         # §25: события поведения (флаги) от одного студента: 300 за 10 мин, сверх — 429
}
# «много логинов с одного адреса»: столько РАЗНЫХ логинов с промахом с одного адреса за окно → событие в журнал
MANY_LOGINS_DISTINCT = 5
MANY_LOGINS_WINDOW = 600
# «несколько промахов подряд, потом вход» — событие, если перед успешным входом было не меньше стольких промахов
FAILS_BEFORE_SUCCESS = 3

# ---------- §26 капча без внешних сервисов ----------
# Доказательство работы: браузер подбирает число, чтобы SHA-256(«токен:число») начинался с POW_BITS нулевых бит
# (в среднем 2^bits хешей: 15 бит ≈ 33 тыс. хешей ≈ 0,2–1,5 с на слабом ПК). Вызов одноразовый, живёт POW_TTL_SEC.
# Вопрос по фото — только «при подозрении» (пороги ниже): класс за одним адресом NAT не должен видеть его из-за опечаток.
SUSPECT_IP_FAILS = 20          # неудачных входов с адреса за окно login_fail_ip (10 мин)
SUSPECT_USER_STREAK = 3        # неверных паролей подряд в эту учётку
SUSPECT_REGISTER_IP = 40       # регистраций с адреса за час (половина лимита register_ip)
SUSPECT_LOCK_HOURS = 1         # учётку закрывали на 5 мин (5 промахов) за последний час


def pow_bits() -> int:
    """KSIK_POW_BITS (0–24; 0 — проверка браузера выключена), по умолчанию 15."""
    try:
        v = int(os.environ.get("KSIK_POW_BITS", "15"))
    except ValueError:
        v = 15
    return min(24, max(0, v))


def pow_ttl_sec() -> int:
    try:
        v = int(os.environ.get("KSIK_POW_TTL_SEC", "300"))
    except ValueError:
        v = 300
    return min(3600, max(30, v))


def dev() -> bool:
    return os.environ.get("KSIK_DEV") == "1"


def secret() -> str | None:
    s = os.environ.get("KSIK_SECRET")
    return s if s and len(s) >= MIN_SECRET else None


def derived(purpose: str) -> str | None:
    """Ключ для назначения purpose из KSIK_SECRET (HMAC-SHA256), не хранится нигде."""
    s = secret()
    if not s:
        return None
    return hmac.new(s.encode("utf-8"), f"ksik|{purpose}".encode("utf-8"), hashlib.sha256).hexdigest()


def reset_ttl_min() -> int:
    try:
        v = int(os.environ.get("KSIK_RESET_TTL_MIN", "30"))
    except ValueError:
        v = 30
    return min(1440, max(5, v))


def trust_proxy() -> bool:
    return os.environ.get("KSIK_TRUST_PROXY") == "1"


class InsecureConfig(RuntimeError):
    """Боевой запуск с небезопасной настройкой — сервер не стартует."""


def check_production(db_path: Path | None = None, static_root: Path | None = None) -> list[str]:
    """Проверка при старте (server/wsgi.py). Ошибки → InsecureConfig; возвращает предупреждения."""
    from . import db, static  # поздний импорт: модули читают окружение при импорте
    db_path = Path(db_path or db.DB_PATH).resolve()
    static_root = Path(static_root or static.ROOT).resolve()
    errors, warnings = [], []
    if not dev():
        raw = os.environ.get("KSIK_SECRET")
        if not raw:
            errors.append("не задан KSIK_SECRET (python3 -c \"import secrets; print(secrets.token_urlsafe(48))\")")
        elif len(raw) < MIN_SECRET:
            errors.append(f"KSIK_SECRET короче {MIN_SECRET} символов")
    else:
        warnings.append("KSIK_DEV=1: режим разработки (cookie без Secure) — не для колледжа")
    try:
        db_path.relative_to(static_root)
        errors.append(f"БД {db_path} лежит внутри папки статики {static_root} — её можно было бы скачать")
    except ValueError:
        pass
    if db_path.exists() and os.name == "posix" and db_path.stat().st_mode & 0o077:
        warnings.append(f"права БД {oct(db_path.stat().st_mode & 0o777)} — должно быть 600 (chmod 600 {db_path})")
    env_file = Path(os.environ.get("KSIK_ENV_FILE", Path(__file__).resolve().parent.parent / "var" / "ksik.env"))
    if env_file.is_file() and os.name == "posix" and env_file.stat().st_mode & 0o077:
        warnings.append(f"права {env_file} — должно быть 600")
    if errors:
        raise InsecureConfig("; ".join(errors))
    return warnings

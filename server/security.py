"""Пароли и сессии (architecture.md §5.5). Только стандартная библиотека.

hashlib.scrypt — RFC 7914 (docs.python.org/3/library/hashlib.html#hashlib.scrypt);
соль 16 байт из secrets; сравнение — hmac.compare_digest; токен сессии — secrets.token_urlsafe(32),
в БД хранится только SHA-256 токена.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

# Почему scrypt, а не argon2/bcrypt: argon2id и bcrypt в стандартной библиотеке Python нет (нужны сторонние пакеты
# argon2-cffi/bcrypt — в проекте только stdlib), а hashlib.scrypt есть с 3.6. scrypt — «memory-hard» KDF (RFC 7914),
# OWASP Password Storage Cheat Sheet допускает его при N ≥ 2^17, r = 8, p = 1. Берём n = 2^17, r = 8, p = 1:
# 128·r·n = 128 МиБ памяти на одну проверку (≈ 0,3–0,5 с на сервере) — перебор на видеокарте дорогой.
# maxmem явно (у OpenSSL по умолчанию 32 МиБ — иначе ошибка). Соль 16 байт из secrets на каждый пароль.
# Параметры записаны в самой строке хеша: старые хеши (n = 2^14) проверяются как раньше и при входе
# перехешируются новыми параметрами (needs_rehash).
SCRYPT_N, SCRYPT_R, SCRYPT_P, DKLEN = 2**17, 8, 1, 64
MAXMEM = 256 * 1024 * 1024
MAX_PASSWORD = 1024


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def hash_password(password: str) -> str:
    if not (1 <= len(password) <= MAX_PASSWORD):
        raise ValueError("длина пароля 1..1024")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=DKLEN,
                        maxmem=MAXMEM)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt" or len(password) > MAX_PASSWORD:
            return False
        if not (2 <= int(n) <= 2**20 and 1 <= int(r) <= 16 and 1 <= int(p) <= 4):   # чужие параметры — не DoS
            return False
        want = base64.b64decode(dk)
        got = hashlib.scrypt(password.encode("utf-8"), salt=base64.b64decode(salt),
                             n=int(n), r=int(r), p=int(p), dklen=len(want), maxmem=MAXMEM)
        return hmac.compare_digest(got, want)
    except (ValueError, TypeError, MemoryError):
        return False


def needs_rehash(stored: str) -> bool:
    """Хеш со старыми (слабее нынешних) параметрами — пересчитать при успешном входе."""
    try:
        algo, n, r, p, _salt, _dk = stored.split("$")
        return algo != "scrypt" or (int(n), int(r), int(p)) != (SCRYPT_N, SCRYPT_R, SCRYPT_P)
    except ValueError:
        return True


def new_session_token() -> tuple[str, str]:
    """(токен для cookie, его SHA-256 для БД)"""
    tok = secrets.token_urlsafe(32)
    return tok, token_hash(tok)


def new_reset_token() -> tuple[str, str]:
    """Одноразовая ссылка сброса пароля: 32 случайных байта (secrets.token_urlsafe(32) → 43 символа), в БД — SHA-256."""
    tok = secrets.token_urlsafe(32)
    return tok, token_hash(tok)


def token_hash(tok: str) -> str:
    return hashlib.sha256(tok.encode("ascii")).hexdigest()


TEMP_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # без похожих: 0/o, 1/l/i


def temp_password(length: int = 8) -> str:
    """Первичный пароль новых учёток, созданных преподавателем списком (показывается ОДИН раз в ответе, хранится только
    хеш): 8 символов без похожих букв. 31^8 ≈ 8,5·10^11 вариантов; вход защищён блокировкой и лимитами."""
    return "".join(secrets.choice(TEMP_ALPHABET) for _ in range(length))

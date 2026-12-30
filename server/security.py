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

# n=2**14, r=8, p=1 ≈ 16 МиБ памяти (лимит OpenSSL по умолчанию 32 МиБ). Подобрать на сервере колледжа ~0,1 с.
SCRYPT_N, SCRYPT_R, SCRYPT_P, DKLEN = 2**14, 8, 1, 64
MAX_PASSWORD = 1024


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def hash_password(password: str) -> str:
    if not (1 <= len(password) <= MAX_PASSWORD):
        raise ValueError("длина пароля 1..1024")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=DKLEN)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt" or len(password) > MAX_PASSWORD:
            return False
        want = base64.b64decode(dk)
        got = hashlib.scrypt(password.encode("utf-8"), salt=base64.b64decode(salt),
                             n=int(n), r=int(r), p=int(p), dklen=len(want))
        return hmac.compare_digest(got, want)
    except (ValueError, TypeError):
        return False


def new_session_token() -> tuple[str, str]:
    """(токен для cookie, его SHA-256 для БД)"""
    tok = secrets.token_urlsafe(32)
    return tok, token_hash(tok)


def token_hash(tok: str) -> str:
    return hashlib.sha256(tok.encode("ascii")).hexdigest()


TEMP_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # без похожих: 0/o, 1/l/i


def temp_password(length: int = 8) -> str:
    """Пароль от преподавателя (§12.2): 8 символов без похожих букв — легко продиктовать и переписать.
    31 символ ^ 8 ≈ 8,5·10^11 вариантов; вход защищён блокировкой после 5 промахов (auth.MAX_FAILS)."""
    return "".join(secrets.choice(TEMP_ALPHABET) for _ in range(length))

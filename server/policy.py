"""Правила ФИО и паролей (правка заказчика 31.12, CONTRACT.md §24). Только стандартная библиотека.

Зеркало в браузере — web/src/core/password-policy.ts и web/src/core/person-name.ts: одинаковые коды и тексты,
общие случаи — tests/fixtures/policy-cases.json (проверяются и тут, и в Node).

ФИО: только буквы (кириллица с ё, латиница), пробел, дефис, апостроф; буква в начале и в конце, разделители по одному.
Перед проверкой — нормализация: пробелы схлопываются и обрезаются, пробелы вокруг дефиса убираются, ’ ʼ ‘ ` → ',
‐ ‑ ‒ – — → -. В БД ФИО попадает только параметризованными запросами (sqlite3 «?»), клиент выводит его через
textContent — правило про буквы дополнительно отсекает полезные нагрузки SQL/HTML/JS ещё на входе.

Пароль: 8–1024 символа; строчная, заглавная буква, цифра, спецсимвол (не буква, не цифра, не пробел); без пробелов
по краям; не из списка распространённых (server/data/common-passwords.txt, ~10 000), не из простых
последовательностей (qwerty, 12345678, йцукен, abc…), без повторов одного символа (4+ подряд) или куска целиком,
без логина, фамилии, имени, отчества (и их латиницы).
"""
from __future__ import annotations

import re
import secrets
from functools import lru_cache
from pathlib import Path

MIN_PASSWORD = 8
MAX_PASSWORD = 1024
NAME_MAX = 60

# ---------------------------------------------------------------- ФИО
_LETTER = "A-Za-z\u0410-\u044F\u0401\u0451"
NAME_RX = re.compile(rf"[{_LETTER}]+(?:[ '\-][{_LETTER}]+)*")
NAME_BAD_CHAR = re.compile(rf"[^{_LETTER} '\-]")
NAME_HINT = "ФИО может содержать только буквы, пробел, дефис и апостроф"
_APOS = str.maketrans({"\u2019": "'", "\u02BC": "'", "\u2018": "'", "`": "'", "\u00B4": "'",
                       "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u00A0": " "})


def normalize_name(v: str) -> str:
    s = v.translate(_APOS)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r" ?- ?", "-", s)
    s = re.sub(r" ?' ?", "'", s)
    return s


def name_problem(v: str, label: str = "ФИО", required: bool = True) -> str | None:
    """None — подходит; иначе текст ошибки для человека (без внутренних кодов)."""
    s = normalize_name(v)
    if not s:
        return f"{label}: заполни поле" if required else None
    if len(s) > NAME_MAX:
        return f"{label}: не длиннее {NAME_MAX} символов"
    if NAME_BAD_CHAR.search(s):
        return f"{label}: только буквы, пробел, дефис и апостроф (без цифр и других знаков)"
    if not NAME_RX.fullmatch(s):
        return f"{label}: буква в начале и в конце, между частями — один пробел, дефис или апостроф"
    return None


# ---------------------------------------------------------------- пароль
COMMON_FILE = Path(__file__).resolve().parent / "data" / "common-passwords.txt"
SEQS = ("abcdefghijklmnopqrstuvwxyz", "абвгдежзийклмнопрстуфхцчшщъыьэюя", "01234567890",
        "qwertyuiop", "asdfghjkl", "zxcvbnm", "йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю")
_TR = dict(zip("абвгдезийклмнопрстуфыэ", "abvgdeziyklmnoprstufye"))
_TR.update({"ж": "zh", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ь": "", "ю": "yu", "я": "ya"})

TEXTS = {
    "length": "не короче 8 символов",
    "lower": "строчная буква",
    "upper": "заглавная буква",
    "digit": "цифра",
    "special": "спецсимвол, например ! ? # _ -",
    "edges": "без пробела в начале и в конце",
    "common": "распространённый пароль — его подбирают первым",
    "sequence": "простая последовательность (qwerty, 12345678, йцукен, abc)",
    "repeat": "повтор одного символа или куска",
    "personal": "содержит логин, фамилию или имя",
    "long": "не длиннее 1024 символов",
}


@lru_cache(maxsize=1)
def common_passwords() -> frozenset[str]:
    try:
        lines = COMMON_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:  # файла нет — работают остальные правила (сервер не падает)
        return frozenset()
    return frozenset(x.strip().lower().replace("ё", "е") for x in lines if x.strip() and not x.startswith("#"))


def _cased(c: str) -> bool:
    return c.lower() != c.upper()


def _alnum(s: str) -> str:
    return "".join(c for c in s if ("a" <= c <= "z") or ("0" <= c <= "9") or ("а" <= c <= "я"))


def _norm(pw: str) -> str:
    return pw.lower().replace("ё", "е")


def _run_len(s: str, i: int) -> int:
    """Длина самой длинной «прямой» серии с позиции i: один символ подряд или соседние символы одной из SEQS
    в одном направлении."""
    best = 1
    j = i
    while j + 1 < len(s) and s[j + 1] == s[i]:
        j += 1
    best = max(best, j - i + 1)
    for seq in SEQS:
        for d in (1, -1):
            p = seq.find(s[i])
            if p < 0:
                continue
            n = 1
            while i + n < len(s):
                q = p + d * n
                if not (0 <= q < len(seq)) or seq[q] != s[i + n]:
                    break
                n += 1
            best = max(best, n)
    return best


def is_sequence(alnum: str) -> bool:
    """Пароль (буквы и цифры) целиком собран из серий длиной ≥ 3: qwerty123, abc12345, йцукен111."""
    if len(alnum) < 3:
        return False
    i = 0
    while i < len(alnum):
        n = _run_len(alnum, i)
        if n < 3:
            return False
        i += n
    return True


def _repeats(norm: str) -> bool:
    if re.search(r"(.)\1{3,}", norm, re.S):
        return True
    n = len(norm)
    return any(n % k == 0 and norm[:k] * (n // k) == norm for k in range(1, n // 2 + 1))


def _translit(s: str) -> str:
    return "".join(_TR.get(c, c) for c in s)


def password_problems(pw: str, login: str | None = None, names: tuple | list = ()) -> list[str]:
    """Коды невыполненных правил (порядок как в подсказке): length, lower, upper, digit, special, edges, common,
    sequence, repeat, personal, long. Пустой список — пароль подходит."""
    if not isinstance(pw, str):
        return ["length"]
    out: list[str] = []
    if len(pw) < MIN_PASSWORD:
        out.append("length")
    if not any(_cased(c) and c == c.lower() for c in pw):
        out.append("lower")
    if not any(_cased(c) and c == c.upper() for c in pw):
        out.append("upper")
    if not any("0" <= c <= "9" for c in pw):
        out.append("digit")
    if not any(not _cased(c) and not ("0" <= c <= "9") and not c.isspace() for c in pw):
        out.append("special")
    if pw != pw.strip():
        out.append("edges")
    norm = _norm(pw)
    al = _alnum(norm)
    core = al.strip("0123456789")
    common = common_passwords()
    if norm in common or al in common or (len(core) >= 4 and core in common):
        out.append("common")
    if is_sequence(al) or (len(core) >= 4 and is_sequence(core)):
        out.append("sequence")
    if _repeats(norm):
        out.append("repeat")
    toks = set()
    for t in [login or "", *[x or "" for x in names]]:
        t = _alnum(_norm(t))
        for v in (t, _translit(t)):
            if len(v) >= 3:
                toks.add(v)
    if any(t in al for t in toks):
        out.append("personal")
    if len(pw) > MAX_PASSWORD:
        out.append("long")
    return out


CLASS_CODES = ("length", "lower", "upper", "digit", "special")
MISSING = {"lower": "строчной буквы", "upper": "заглавной буквы", "digit": "цифры", "special": "спецсимвола (например ! ? # _ -)"}


def password_message(problems: list[str]) -> str:
    """Человеческий текст ошибки по кодам (то же, что password-policy.ts passwordMessage)."""
    if not problems:
        return ""
    if "long" in problems:
        return "Пароль — не длиннее 1024 символов."
    miss = [MISSING[c] for c in problems if c in MISSING]
    if "length" in problems:
        return "Пароль — не короче 8 символов" + (f"; не хватает: {', '.join(miss)}" if miss else "") + "."
    if miss:
        return f"В пароле не хватает: {', '.join(miss)}."
    if "edges" in problems:
        return "Пароль не должен начинаться или заканчиваться пробелом."
    if "personal" in problems:
        return "Пароль не должен содержать логин, фамилию или имя — придумай другой."
    if "common" in problems:
        return "Это распространённый пароль — его подбирают первым. Придумай другой."
    if "sequence" in problems:
        return "Пароль из простых последовательностей (qwerty, 12345678, йцукен) — придумай сложнее."
    return "В пароле повторяется один символ или кусок — придумай сложнее."


# Первичный пароль учёток, созданных преподавателем списком: 10 символов, по одному из каждого класса, без похожих
# (0/O/o, 1/l/I/i), спецсимволы — легко продиктовать. Проходит password_problems (проверка в цикле).
TEMP_LOWER, TEMP_UPPER, TEMP_DIGIT, TEMP_SPECIAL = "abcdefghjkmnpqrstuvwxyz", "ABCDEFGHJKMNPQRSTUVWXYZ", "23456789", "!#%+-=?@_"
TEMP_ALL = TEMP_LOWER + TEMP_UPPER + TEMP_DIGIT + TEMP_SPECIAL


def temp_password(length: int = 10, login: str | None = None, names: tuple | list = ()) -> str:
    while True:
        chars = [secrets.choice(TEMP_LOWER), secrets.choice(TEMP_UPPER), secrets.choice(TEMP_DIGIT),
                 secrets.choice(TEMP_SPECIAL)] + [secrets.choice(TEMP_ALL) for _ in range(max(0, length - 4))]
        for i in range(len(chars) - 1, 0, -1):  # Фишер — Йетс на secrets
            j = secrets.randbelow(i + 1)
            chars[i], chars[j] = chars[j], chars[i]
        pw = "".join(chars)
        if not password_problems(pw, login, names):
            return pw

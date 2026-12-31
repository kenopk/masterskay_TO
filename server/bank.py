"""Банк заданий в памяти процесса (версия неизменяема → кэш по id версии) и варианты (CONTRACT.md §6).

answer_json и зоны с именами живут только здесь и в кабинете преподавателя; в ответ студенту не попадают.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading

from .core import ApiError, not_found, now

VARIANTS = 100
RETURN_STEP = 37
_cache: dict[int, "Bank"] = {}
_lock = threading.Lock()


def H(s: str) -> int:
    """CONTRACT §6.1: первые 4 байта SHA-256(UTF-8 s), big-endian. Зеркало tools/build_bank.py и web/src/core/variants.ts."""
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:4], "big")


def return_variant(v: int, k: int) -> int:
    return 1 + (v - 1 + RETURN_STEP * k) % VARIANTS


def pick_return(v: int, variant_map: list[int], shown: set[int]) -> int:
    """§6.5: первый v_k, у которого экземпляр не показан в этом прохождении (иначе v_1)."""
    for k in range(1, VARIANTS):
        vk = return_variant(v, k)
        if variant_map[vk - 1] not in shown:
            return vk
    return return_variant(v, 1)


_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(^|[\s(«\"'—–-])_([^_\n]+?)_(?=$|[\s.,:;!?)»\"'—–-])")


def plain_rich(text: str) -> str:
    """Текст задания без разметки **жирный** / _курсив_ (зеркало plainRich в web/src/core/text.ts)."""
    return _ITALIC.sub(lambda m: m.group(1) + m.group(2), _BOLD.sub(lambda m: m.group(1), text or ""))


class Bank:
    def __init__(self, con, bid: int):
        row = con.execute("SELECT label FROM bank_version WHERE id = ?", (bid,)).fetchone()
        self.id, self.label = bid, row["label"]
        self.chapters: list[dict] = json.loads(
            con.execute("SELECT chapters_json FROM structure WHERE bank_version_id = ?", (bid,)).fetchone()[0])
        self.tasks: dict[str, dict] = {}
        for r in con.execute("SELECT * FROM task WHERE bank_version_id = ?", (bid,)):
            self.tasks[r["key"]] = {"key": r["key"], "chapter": r["chapter_id"], "workOrder": r["work_order_id"],
                                    "type": r["type"], "engine": r["engine"], **json.loads(r["meta_json"])}
        # правка 30.12: обязательные вопросы (одинаковые у всех, зачёт работы — только когда все решены с первой попытки)
        self.mandatory: set[str] = {k for k, t in self.tasks.items() if t.get("mandatory")}
        self.items: dict[tuple[str, int], dict] = {}
        for r in con.execute("SELECT * FROM item WHERE bank_version_id = ?", (bid,)):
            self.items[(r["task_key"], r["instance_no"])] = {
                "photo": r["photo_id"], "public": json.loads(r["public_json"]), "answer": json.loads(r["answer_json"])}
        self.instances: dict[str, list[int]] = {}   # §14.1: все экземпляры задания (и те, что не попали в варианты 1..100)
        for (k, n) in sorted(self.items):
            self.instances.setdefault(k, []).append(n)
        self.vmap: dict[str, list[int]] = {}
        for r in con.execute("SELECT task_key, variant, instance_no FROM variant_map WHERE bank_version_id = ? "
                             "ORDER BY task_key, variant", (bid,)):
            self.vmap.setdefault(r["task_key"], []).append(r["instance_no"])
        self.photos: dict[str, dict] = {}
        self.zones: dict[str, list[dict]] = {}
        for r in con.execute("SELECT id, public_json, zones_json FROM photo WHERE bank_version_id = ?", (bid,)):
            self.photos[r["id"]] = json.loads(r["public_json"])
            self.zones[r["id"]] = json.loads(r["zones_json"])
        extra = {r["key"].split(":")[0]: json.loads(r["value"]) for r in con.execute(
            "SELECT key, value FROM setting WHERE key IN (?, ?, ?, ?, ?)",
            (f"plan:{bid}", f"errors:{bid}", f"oral:{bid}", f"lectures:{bid}", f"captcha:{bid}"))}
        self.plan: list[dict] = extra.get("plan", [])
        self.error_codes: dict[str, dict] = extra.get("errors", {})   # МЕТОДИСТ: код → {what, takt{1,2,3}, lecture}
        self.oral: dict[str, dict] = extra.get("oral", {})            # глава → {pick, questions}
        self.captcha: dict = extra.get("captcha", {})                 # §26: {tier, items: [{id, photo, ask, zones}]}
        lec = extra.get("lectures", {})                               # §12.4: лекции JSON-блоками
        self.lecture_chapters: list[dict] = lec.get("chapters", [])
        self.lectures: dict[str, dict] = lec.get("items", {})
        self.wo: dict[str, dict] = {}
        self.wo_chapter: dict[str, dict] = {}
        self.section_of_wo: dict[str, dict] = {}
        for ch in self.chapters:
            for w in ch["workOrders"]:
                self.wo[w["id"]] = w
                self.wo_chapter[w["id"]] = ch
            for sec in ch["sections"]:
                for wid in sec.get("workOrders", []):
                    self.section_of_wo[wid] = sec

    # ---------- структура ----------
    def chapter(self, cid: str) -> dict:
        for ch in self.chapters:
            if ch["id"] == cid:
                return ch
        raise not_found("Нет такой главы")

    def task(self, key: str) -> dict:
        return self.tasks[key]

    def item(self, key: str, instance: int) -> dict:
        return self.items[(key, instance)]

    def instance_for(self, key: str, variant: int) -> int:
        return self.vmap[key][variant - 1]

    def lecture_for(self, key: str) -> dict | None:
        t = self.tasks[key]
        if t.get("lecture"):
            return t["lecture"]
        sec = self.section_of_wo.get(t.get("workOrder") or "")
        return sec.get("lecture") if sec else None

    def photo_view(self, photo_id: str | None) -> dict | None:
        if not photo_id:
            return None
        p = self.photos[photo_id]
        return {k: p[k] for k in ("id", "src", "width", "height", "caption", "credit") if k in p}

    def photos_of(self, item: dict) -> list[str]:
        """Все фото экземпляра: серия/сравнение/порядок — список payload.photos или public.photos; иначе одно фото."""
        many = item["public"].get("photos")
        if many:
            return list(many)
        return [item["photo"]] if item["photo"] else []

    def photo_ctx(self, item: dict) -> dict:
        """ctx.photos для проверки: фото → зоны и размеры."""
        out = {}
        for pid in self.photos_of(item):
            ph = self.photos.get(pid) or {}
            out[pid] = {"zones": self.zones.get(pid, []), "width": ph.get("width", 1), "height": ph.get("height", 1)}
        return out

    def zone_list(self, photo_id: str | None) -> list[dict]:
        return self.zones.get(photo_id or "", [])

    def zone_name(self, photo_id: str | None, zone_id: str | None) -> str | None:
        if zone_id is None:
            return None
        for z in self.zone_list(photo_id):
            if z["id"] == zone_id:
                return z.get("name", zone_id)
        return "фон" if zone_id == "background" else zone_id

    def task_label(self, key: str) -> str:
        t = self.tasks[key]
        wo = self.wo.get(t.get("workOrder") or "")
        where = (f"Работа {wo['no']}" if str(wo["no"])[:1].isdigit() else str(wo["no"])) if wo else ("Бесконечный тест" if "/endless/" in key else "Аттестация")
        plain = plain_rich(t["title"])
        title = plain if len(plain) <= 60 else plain[:57] + "…"
        return f"{where} · №{t['no']} · {t['type']} · {title}"


def current(con) -> Bank:
    row = con.execute("SELECT id FROM bank_version WHERE is_current = 1").fetchone()
    if not row:
        raise ApiError(503, "bank_missing", "Банк заданий не загружен (python3 -m server.manage load-bank)")
    return by_id(con, row["id"])


def by_id(con, bid: int) -> Bank:
    with _lock:
        b = _cache.get(bid)
        if b is None:
            b = _cache[bid] = Bank(con, bid)
        return b


def clear_cache() -> None:
    with _lock:
        _cache.clear()


# ---------- настройки сервера: соль вариантов и ключ актов ----------
def setting(con, key: str, env: str) -> str:
    """Значение: окружение (env) → уже записанное в таблице setting (обратная совместимость: прежние акты и варианты
    не меняются) → §22 выведенное из KSIK_SECRET (HMAC, в БД не пишется: утечка файла БД не даёт подделать акт) →
    в разработке без секрета — случайное, один раз в таблицу setting."""
    v = os.environ.get(env)
    if v:
        return v
    row = con.execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()
    if row:
        return row["value"]
    from . import settings
    d = settings.derived(key)
    if d:
        return d
    v = secrets.token_hex(32)
    con.execute("INSERT OR IGNORE INTO setting(key, value) VALUES (?, ?)", (key, v))
    return con.execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()["value"]


def student_variant(con, user, chapter_id: str) -> int:
    """§6.2: назначенный преподавателем или 1 + H("variant|соль|login|глава") mod 100 (запоминается)."""
    row = con.execute("SELECT variant FROM variant_assignment WHERE user_id = ? AND chapter_id = ?",
                      (user["id"], chapter_id)).fetchone()
    if row:
        return row["variant"]
    salt = setting(con, "course_salt", "KSIK_SALT")
    v = 1 + H(f"variant|{salt}|{user['login']}|{chapter_id}") % VARIANTS
    con.execute("INSERT OR IGNORE INTO variant_assignment(user_id, chapter_id, variant, assigned_by, at) "
                "VALUES (?, ?, ?, NULL, ?)", (user["id"], chapter_id, v, now()))
    return v

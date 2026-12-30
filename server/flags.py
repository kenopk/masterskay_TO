"""Флаги поведения: место (прохождение · работа · номер задания), запись и подписи для кабинета (CONTRACT §25, 31.12.2026).

Место флага = прохождение (run) + задание (task_key) + номер задания, КАК ЕГО ВИДИТ СТУДЕНТ (номер в работе: возврат
другим вариантом — тот же номер, play.slot_keys). Номер вычисляется сервером из попытки (клиенту не верим) и
хранится в flag.task_no, чтобы подпись не «уехала», если позже изменится банк. Флаги без места (до v8 или вход
с двух устройств) показываются «место неизвестно» / «при входе».

«Возможный скриншот» (screenshot) — только косвенные признаки из браузера (PrintScreen, Win+Shift+S, Cmd+Shift+3/4/5,
уход фокуса сразу после Shift+Win/Cmd). Снимки телефоном и сторонними программами не видны: флаг — повод поговорить.
"""
from __future__ import annotations

import json

# виды в БД (CHECK в таблице flag, миграция v8 добавила screenshot)
DB_KINDS = ("tab_hidden", "copy", "paste", "too_fast", "spray", "same_errors", "two_devices", "screenshot")
# что может прислать браузер в POST /runs/{id}/events (tab_visible не пишется)
CLIENT_KINDS = ("tab_hidden", "tab_visible", "copy", "paste", "screenshot")
# признак «возможного скриншота» (details_json.via) — только из этого списка
SHOT_VIA = ("printscreen", "win_shift_s", "mac_shift_3", "mac_shift_4", "mac_shift_5", "meta_shift_blur")
FLAGS_PER_RUN_MAX = 3000        # больше флагов на одно прохождение не пишем (спам не забьёт базу)
SHOT_DEDUP_MS = 2000            # два сигнала скриншота ближе 2 с в одном прохождении — один флаг
# порядок видов в подписях и счётчиках (как FLAG_ORDER в web/src/ui/flags.ts)
VIEW_ORDER = ("copy", "tab_hidden", "screenshot", "paste", "too_fast", "too_fast_pin", "same_errors", "spray", "two_devices")


def slot_no(con, run_id: int | None, task_key: str | None, cache: dict | None = None) -> int | None:
    """Номер задания в прохождении, как у студента (1…), или None."""
    if not run_id or not task_key:
        return None
    keys = cache.get(run_id) if cache is not None else None
    if keys is None:
        rows = con.execute("SELECT task_key, is_return FROM queue WHERE run_id = ? ORDER BY pos", (run_id,)).fetchall()
        keys = list(dict.fromkeys(r["task_key"] for r in rows if not r["is_return"]))
        if cache is not None:
            cache[run_id] = keys
    return keys.index(task_key) + 1 if task_key in keys else None


def insert(con, user_id: int, run_id: int | None, attempt_id: int | None, kind: str, at: str, count: int = 1,
           details: dict | None = None, task_key: str | None = None, task_no: int | None = None) -> int:
    """Единственное место записи флага. Место берётся из попытки (если есть), иначе — переданное (проверенное)."""
    if attempt_id is not None and task_key is None:
        a = con.execute("SELECT run_id, task_key FROM attempt WHERE id = ?", (attempt_id,)).fetchone()
        if a:
            task_key = a["task_key"]
            run_id = run_id or a["run_id"]
    if task_key is not None and task_no is None:
        task_no = slot_no(con, run_id, task_key)
    cur = con.execute("INSERT INTO flag(user_id, run_id, attempt_id, kind, at, count, details_json, task_key, task_no) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (user_id, run_id, attempt_id, kind, at, int(count),
                       json.dumps(details, ensure_ascii=False) if details is not None else None, task_key, task_no))
    return cur.lastrowid


def view_kind(b, kind: str, task_key: str | None) -> str:
    """Вид для кабинета: too_fast на распиновке (движок pinout) — too_fast_pin (раунд C, свой цвет). В БД — too_fast."""
    if kind == "too_fast" and task_key and b is not None and task_key in b.tasks:
        try:
            if b.task(task_key).get("engine") == "pinout":
                return "too_fast_pin"
        except (KeyError, TypeError):
            pass
    return kind


def ch_number(b, chapter_id: str | None) -> str:
    if b is not None and chapter_id:
        for ch in b.chapters:
            if ch["id"] == chapter_id:
                return str(ch["no"])
    return "".join(c for c in (chapter_id or "") if c.isdigit()) or "?"


def wo_number(b, wo_id: str | None) -> str | None:
    w = b.wo.get(wo_id) if b is not None and wo_id else None
    return str(w["no"]) if w else None


def where_label(mode: str | None, wo_no: str | None, ch_no: str) -> str:
    """«1.1» / «Аттестация гл. 1» / «Тренировка гл. 1» — без номера задания."""
    if mode == "exam":
        return f"Аттестация гл. {ch_no}"
    if mode == "endless":
        return f"Тренировка гл. {ch_no}"
    return wo_no or "Работа ?"


def place_label(mode: str | None, wo_no: str | None, ch_no: str, no: int | None, pass_no: int = 1) -> str:
    """«1.1 · задание 15», «Аттестация гл. 1 · вопрос 7», «1.1 · место неизвестно»; «· прохождение 2» для повтора."""
    where = where_label(mode, wo_no, ch_no)
    what = (f"задание {no}" if mode not in ("exam", "endless") else f"вопрос {no}") if no else "место неизвестно"
    return f"{where} · {what}" + (f" · прохождение {pass_no}" if pass_no and pass_no > 1 else "")


class Banks:
    """Банк каждого прохождения (номер работы берём из той версии банка, на которой шло прохождение)."""

    def __init__(self, con):
        from . import bank as bankmod
        self.con, self.bankmod, self.cache = con, bankmod, {}
        self.current = bankmod.current(con)

    def get(self, bank_version_id: int | None):
        if bank_version_id is None:
            return self.current
        if bank_version_id not in self.cache:
            try:
                self.cache[bank_version_id] = self.bankmod.by_id(self.con, bank_version_id)
            except Exception:   # noqa: BLE001 — старая версия банка недоступна: подпись по текущему
                self.cache[bank_version_id] = self.current
        return self.cache[bank_version_id]


FLAG_SELECT = ("SELECT f.*, r.mode AS r_mode, r.work_order_id AS r_wo, r.chapter_id AS r_ch, r.pass_no AS r_pass, "
               "r.bank_version_id AS r_bank, a.task_key AS a_task FROM flag f LEFT JOIN run r ON r.id = f.run_id "
               "LEFT JOIN attempt a ON a.id = f.attempt_id")


def place_json(con, banks: Banks, f, slot_cache: dict | None = None) -> dict:
    """Место флага для кабинета: {known, label, mode, woId, wo, chapterId, no, runId, attemptId, pass}.
    attemptId — попытка для ссылки «открыть задание» (у флага без попытки — последняя попытка этого задания)."""
    if f["run_id"] is None:
        return {"known": False, "label": "при входе" if f["kind"] == "two_devices" else "место неизвестно",
                "mode": None, "woId": None, "wo": None, "chapterId": None, "no": None, "runId": None, "attemptId": None, "pass": 1}
    b = banks.get(f["r_bank"])
    task_key = f["task_key"] or f["a_task"]
    no = f["task_no"] if f["task_no"] is not None else slot_no(con, f["run_id"], task_key, slot_cache)
    att = f["attempt_id"]
    if att is None and task_key:
        r = con.execute("SELECT MAX(id) FROM attempt WHERE run_id = ? AND task_key = ?", (f["run_id"], task_key)).fetchone()
        att = r[0] if r else None
    wo_no = wo_number(b, f["r_wo"]) or wo_number(banks.current, f["r_wo"])
    ch_no = ch_number(b, f["r_ch"])
    pass_no = f["r_pass"] or 1
    return {"known": no is not None, "label": place_label(f["r_mode"], wo_no, ch_no, no, pass_no),
            "mode": f["r_mode"], "woId": f["r_wo"], "wo": wo_no, "chapterId": f["r_ch"], "no": no,
            "runId": f["run_id"], "attemptId": att, "pass": pass_no}


def flag_rows(con, user_id: int, limit: int = 500) -> list[dict]:
    """Флаги студента для карточки, новые сверху: вид, время, сколько, место, признак скриншота."""
    banks = Banks(con)
    cache: dict = {}
    out = []
    for f in con.execute(FLAG_SELECT + " WHERE f.user_id = ? ORDER BY f.at DESC, f.id DESC LIMIT ?", (user_id, int(limit))):
        task_key = f["task_key"] or f["a_task"]
        row = {"kind": view_kind(banks.get(f["r_bank"]), f["kind"], task_key), "at": f["at"], "count": f["count"],
               "attemptId": f["attempt_id"], "place": place_json(con, banks, f, cache)}
        if f["kind"] == "screenshot" and f["details_json"]:
            try:
                via = json.loads(f["details_json"]).get("via")
                if via in SHOT_VIA:
                    row["via"] = via
            except (ValueError, AttributeError):
                pass
        out.append(row)
    return out


def counts(con, user_id: int) -> dict:
    """Счётчик по видам на студента — всего и по работам: {all: {вид: n}, works: [{key, label, kinds, total}]}."""
    banks = Banks(con)
    allk: dict = {}
    works: dict = {}
    for f in con.execute("SELECT f.kind, COALESCE(f.task_key, a.task_key) AS tk, r.mode, r.work_order_id, r.chapter_id, "
                         "r.bank_version_id, SUM(f.count) AS n FROM flag f LEFT JOIN run r ON r.id = f.run_id "
                         "LEFT JOIN attempt a ON a.id = f.attempt_id WHERE f.user_id = ? "
                         "GROUP BY f.kind, tk, r.mode, r.work_order_id, r.chapter_id, r.bank_version_id", (user_id,)):
        b = banks.get(f["bank_version_id"])
        k = view_kind(b, f["kind"], f["tk"])
        allk[k] = allk.get(k, 0) + f["n"]
        if f["mode"] is None:   # без прохождения: вход с двух устройств — «при входе», прочее (до v8) — место неизвестно
            key, label, order = (("login", "При входе", (8, "")) if f["kind"] == "two_devices"
                                 else ("unknown", "Место неизвестно", (9, "")))
        elif f["mode"] in ("exam", "endless"):
            ch_no = ch_number(b, f["chapter_id"])
            key, label = f"{f['mode']}:{f['chapter_id']}", where_label(f["mode"], None, ch_no)
            order = (2 if f["mode"] == "exam" else 3, f["chapter_id"] or "")
        else:
            wo_no = wo_number(b, f["work_order_id"]) or wo_number(banks.current, f["work_order_id"])
            key, label = f"wo:{f['work_order_id']}", f"Работа {wo_no}" if wo_no else "Работа ?"
            order = (1, ".".join(p.zfill(4) for p in (wo_no or "").split(".")))
        w = works.setdefault(key, {"key": key, "label": label, "kinds": {}, "total": 0, "_o": order})
        w["kinds"][k] = w["kinds"].get(k, 0) + f["n"]
        w["total"] += f["n"]
    lst = sorted(works.values(), key=lambda w: w["_o"])
    for w in lst:
        w.pop("_o")
    return {"all": allk, "works": lst}


def journal_flags(con, user_ids: list[int]) -> dict:
    """Для примечаний ведомости: (user_id, woId) → [{kind, n, nos}] в порядке VIEW_ORDER (too_fast на распиновке —
    как too_fast: ведомость без цветов)."""
    out: dict = {}
    if not user_ids:
        return out
    ph = ",".join("?" * len(user_ids))
    acc: dict = {}
    for f in con.execute(f"SELECT f.user_id, r.work_order_id AS wo, f.kind, f.task_no, SUM(f.count) AS n FROM flag f "
                         f"JOIN run r ON r.id = f.run_id WHERE f.user_id IN ({ph}) AND r.work_order_id IS NOT NULL "
                         f"GROUP BY f.user_id, r.work_order_id, f.kind, f.task_no", user_ids):
        e = acc.setdefault((f["user_id"], f["wo"]), {}).setdefault(f["kind"], {"kind": f["kind"], "n": 0, "nos": set()})
        e["n"] += f["n"]
        if f["task_no"] is not None:
            e["nos"].add(int(f["task_no"]))
    for key, kinds in acc.items():
        out[key] = [{"kind": k, "n": kinds[k]["n"], "nos": sorted(kinds[k]["nos"])}
                    for k in VIEW_ORDER if k in kinds]
    return out


def clean_details(kind: str, data) -> dict | None:
    """details_json из браузера: только признак скриншота из списка (остальное не храним)."""
    if kind == "screenshot" and isinstance(data, dict) and data.get("via") in SHOT_VIA:
        return {"via": data["via"]}
    return None


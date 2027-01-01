#!/usr/bin/env python3
"""Сборка банка заданий: content/ → dist/bank/.

Выход (формат — CONTRACT.md §6, content/SCHEMA.md §5):
  dist/bank/bank.public.json   — то, что можно отдать браузеру (без ответов и без зон find)
  dist/bank/bank.answers.json  — ключи ответов + зоны фото (только сервер)
  dist/bank/bank.demo.json     — public + answers + demo:true (только для демо на Pages)
  dist/bank/media/*            — фото

Что делает: проверяет ссылки (фото, зоны, варианты ответов, ключ на каждый экземпляр),
разворачивает генераторы и pool (общие базы фото, tools/pool.py) в экземпляры, перемешивает варианты ответа и заменяет их id на
непрозрачные, строит таблицу «вариант 1..100 → экземпляр». Только стандартная библиотека.
Запуск: python3 -I tools/build_bank.py [--content content] [--out dist/bank]
Код возврата 1 — есть ошибки (печатаются), предупреждения сборку не останавливают.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import pool as poolmod  # noqa: E402  задания на общих базах фото (поле pool)
from tools import series as seriesmod  # noqa: E402  серия «найди узел» по нескольким фото (поле series)
from tools import pinouts as pinmod  # noqa: E402  распиновки разъёмов (content/pinouts.json, движок pinout)
from tools import engines12 as eng12  # noqa: E402  движки работы 1.2 (ПРОГРАММИСТ-2, CONTRACT.md §20)
from tools import dataline as linemod  # noqa: E402  «линия данных» и SPI — режимы uartbuild (ПРОГРАММИСТ-1, раунд B)
VARIANTS = 100
MIN_INSTANCES_GOAL = 25
ENGINES_BY_TYPE = {
    "T01": {"find"}, "T02": {"find"}, "T03": {"label"}, "T04": {"match", "choice"},
    "T05": {"match", "choice"}, "T06": {"uart"}, "T08": {"diag"}, "T11": {"input"},
    "T17": {"input"}, "Q": {"choice", "match", "input"},
    # раунд «Лабы и интерактив» (23.12 вечер): серия, что это, подпиши, сравни, неисправность, порядок, построй кадр
    "T20": {"series"}, "T21": {"choice"}, "T22": {"label"}, "T23": {"choice"}, "T24": {"find"}, "T25": {"order"},
    "T26": {"uartbuild"},
    # правка 29.12: распиновка (расставь контакты) и проверка БП скрепкой — движок pinout по content/pinouts.json
    "T27": {"pinout"}, "T28": {"pinout"},
    # раунд B 30.12 (ПРОГРАММИСТ-2): провода, ползунок, анализатор I²C, осциллограмма, согласование, выводы модуля, даташит
    **eng12.TYPES,
}


def H(s: str) -> int:
    """CONTRACT §6.1: первые 4 байта SHA-256 (UTF-8), big-endian."""
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:4], "big")


def opaque(prefix: str, *parts: str) -> str:
    return prefix + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:6]


# ---------- лекции: Markdown-подмножество → JSON-блоки (content/SCHEMA.md §9, CONTRACT.md §12.4) ----------
LECTURE_ID_RX = re.compile(r"^(\d+)\.(\d+)$")
LECTURE_REF_RX = re.compile(r"Лекци[яи]\s+(\d+\.\d+)(?:\s*,\s*п\.\s*(\d+))?")
_INLINE_RX = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|(?<![*\w])\*(?!\s)([^*]+?)(?<!\s)\*(?![*\w])")
_FORBIDDEN_MD = [(re.compile(r"!\[[^\]]*\]\("), "картинки не поддерживаются"),
                 (re.compile(r"\[[^\]]+\]\([^)]*\)"), "ссылки [..](..) не поддерживаются"),
                 (re.compile(r"</?[A-Za-z][A-Za-z0-9]*(\s[^<>]*)?/?>"), "HTML не поддерживается")]


def md_inline(text: str) -> list:
    """Строка → [str | {b} | {i} | {code}]; соседние строки склеены."""
    out: list = []

    def add(x):
        if isinstance(x, str) and out and isinstance(out[-1], str):
            out[-1] += x
        elif x != "":
            out.append(x)
    pos = 0
    for m in _INLINE_RX.finditer(text):
        add(text[pos:m.start()])
        if m.group(1) is not None:
            add({"code": m.group(1)})
        elif m.group(2) is not None:
            add({"b": m.group(2)})
        else:
            add({"i": m.group(3)})
        pos = m.end()
    add(text[pos:])
    return out


def _cells(line: str) -> list[str]:
    t = line.strip()
    if t.startswith("|"):
        t = t[1:]
    if t.endswith("|"):
        t = t[:-1]
    return [c.strip() for c in t.split("|")]


def parse_lecture(text: str, lec_id: str, where: str) -> tuple[dict, list[str], list[str]]:
    """Разбор лекции. Возвращает (лекция, ошибки, предупреждения)."""
    errors: list[str] = []
    warns: list[str] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines or not lines[0].startswith("# "):
        return {}, [f"{where}: первая строка — «# Лекция {lec_id}. Название»"], warns
    head = lines[0][2:].strip()
    m = re.match(r"^Лекция\s+(\d+\.\d+)\.?\s*(.*)$", head)
    title = head
    if m:
        title = m.group(2).strip() or head
        if m.group(1) != lec_id:
            warns.append(f"{where}: в заголовке «Лекция {m.group(1)}», а файл {lec_id}.md")
    status = None
    i = 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and re.match(r"^>\s*Статус\s*:", lines[i]):
        status = lines[i].split(":", 1)[1].strip() or None
        i += 1
    intro: list = []
    sections: list[dict] = []
    questions: list = []
    cur = intro           # куда складываем блоки
    in_questions = False
    para: list[str] = []
    lst: dict | None = None
    table: list[list[str]] | None = None
    code: list[str] | None = None

    def flush():
        nonlocal para, lst, table
        if para:
            cur.append({"t": "p", "text": md_inline(" ".join(x.strip() for x in para))})
            para = []
        if lst is not None:
            if in_questions:
                questions.extend(lst["items"])
            else:
                cur.append(lst)
            lst = None
        if table is not None:
            rows = table
            head_row, body = rows[0], rows[1:]
            if body and all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in body[0] if c) and body[0]:
                body = body[1:]
            else:
                warns.append(f"{where}: у таблицы нет строки |---| после шапки — первая строка считается шапкой")
            cur.append({"t": "table", "head": [md_inline(c) for c in head_row],
                        "rows": [[md_inline(c) for c in r] for r in body]})
            table = None

    for n, raw in enumerate(lines[i:], start=i + 1):
        line = raw.rstrip()
        if code is not None:
            if line.strip().startswith("```"):
                cur.append({"t": "code", "text": "\n".join(code)})
                code = None
            else:
                code.append(raw)
            continue
        if line.strip().startswith("```"):
            flush()
            code = []
            continue
        for rx, msg in _FORBIDDEN_MD:
            if rx.search(line):
                errors.append(f"{where}:{n}: {msg}")
        if not line.strip():
            flush()
            continue
        if line.startswith("# "):
            errors.append(f"{where}:{n}: заголовок «# » бывает только в первой строке")
            continue
        if line.startswith("####"):
            errors.append(f"{where}:{n}: уровни заголовков — только ## и ###")
            continue
        if line.startswith("## "):
            flush()
            h = line[3:].strip()
            if re.match(r"^Контрольные вопросы", h, re.I):
                in_questions = True
                cur = []  # абзацы раздела вопросов не показываем как раздел
                continue
            in_questions = False
            hm = re.match(r"^(\d+)\.?\s+(.+)$", h)
            no = hm.group(1) if hm else None
            sid = f"{lec_id}-p{no}" if no else f"{lec_id}-s{len(sections) + 1}"
            if any(x["id"] == sid for x in sections):
                errors.append(f"{where}:{n}: повтор пункта {no}")
            sections.append({"id": sid, "no": no, "title": hm.group(2).strip() if hm else h, "blocks": []})
            cur = sections[-1]["blocks"]
            continue
        if line.startswith("### "):
            flush()
            h = line[4:].strip()
            hm = re.match(r"^(\d+(?:\.\d+)+)\.?\s+(.+)$", h)
            no = hm.group(1) if hm else None
            cur.append({"t": "h3", "id": f"{lec_id}-p{no.replace('.', '-')}" if no else None, "no": no,
                        "text": md_inline(hm.group(2) if hm else h)})
            continue
        if line.lstrip().startswith("|"):
            if table is None:
                flush()
                table = []
            table.append(_cells(line))
            continue
        lm = re.match(r"^(\s*)([-*]|\d+[.)])\s+(.*)$", line)
        if lm:
            kind = "ol" if lm.group(2)[0].isdigit() else "ul"
            if lm.group(1):
                warns.append(f"{where}:{n}: вложенные списки не поддерживаются — пункт поднят на уровень выше")
            if para:
                flush()
            if lst is None or lst["t"] != kind:
                if lst is not None:
                    flush()
                lst = {"t": kind, "items": []}
            lst["items"].append(md_inline(lm.group(3).strip()))
            continue
        if lst is not None and raw[:1] in (" ", "\t"):  # продолжение пункта списка
            lst["items"][-1] = md_inline(_plain(lst["items"][-1]) + " " + line.strip())
            continue
        if line.startswith(">"):
            flush()
            cur.append({"t": "note", "text": md_inline(line.lstrip("> ").strip())})
            continue
        if table is not None or lst is not None:
            flush()
        para.append(line)
    if code is not None:
        errors.append(f"{where}: не закрыт блок ```")
    flush()
    if not sections:
        warns.append(f"{where}: нет разделов «## N. Название»")
    if not questions:
        warns.append(f"{where}: нет раздела «## Контрольные вопросы» со списком")
    return {"id": lec_id, "title": title, "status": status, "intro": intro, "sections": sections,
            "questions": questions}, errors, warns


def _plain(inl: list) -> str:
    """Обратно в разметку (для склейки продолжения пункта списка)."""
    out = []
    for x in inl:
        if isinstance(x, str):
            out.append(x)
        elif "b" in x:
            out.append(f"**{x['b']}**")
        elif "i" in x:
            out.append(f"*{x['i']}*")
        else:
            out.append(f"`{x['code']}`")
    return "".join(out)



# Правка заказчика 29.12: устаревшие фото (attrs.era = "retro" — IDE, CD, старые корпуса) не берём в пулы Лабы 1.
# Задание может само указать skipEra в pool/series (тогда оно главнее); реестр фото не меняется.
SKIP_ERA_BY_WO = {"ch1/wo-1.9/": ["retro"]}


def skip_era_default(key: str, task: dict) -> dict:
    era = next((v for pre, v in SKIP_ERA_BY_WO.items() if key.startswith(pre)), None)
    if not era:
        return task
    out = dict(task)
    for f in ("pool", "series"):
        if isinstance(task.get(f), dict) and "skipEra" not in task[f]:
            out[f] = {**task[f], "skipEra": list(era)}
    return out

class Build:
    def __init__(self, content: Path):
        self.content = content
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.tasks: dict[str, dict] = {}
        self.answers: dict[str, list] = {}
        self.used_photos: set[str] = set()
        self.few: list[str] = []  # задания, где экземпляров меньше цели
        self.error_codes: dict[str, dict] = {}  # chapter-N/errors.json (МЕТОДИСТ): код → {what, takt{1,2,3}, lecture}
        self.oral: dict[str, dict] = {}         # chapter-N/oral.json: глава → {pick, questions[{id, task, text}]}
        self.lectures: dict[str, dict] = {}     # chapter-N/lectures/N.M.md (МЕТОДИСТЫ): id → лекция JSON-блоками
        self.pool_info: dict[str, dict] = {}    # задание с pool → сколько ручных / сгенерированных / фото
        self.kinds: dict[str, dict] = {}        # media/zone-kinds.json: база → словарь зон
        self.pinouts: dict[str, dict] = {}      # pinouts.json (МЕТОДИСТ): разъём → сетка, контакты, сигналы, источник
        self.header_files: set[str] = set()     # правка 30.12: вырезки для шапок глав (content/media/…), копируются в dist/bank/media

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"ОШИБКА {where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"внимание {where}: {msg}")

    def load(self, rel: str | Path) -> dict:
        p = self.content / rel
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.err(str(rel), "файл не найден")
        except json.JSONDecodeError as e:
            self.err(str(rel), f"неверный JSON: {e}")
        return {}

    # ---------- компиляция одного задания ----------
    def compile_task(self, key: str, task: dict, ans_for_task, where: str) -> None:
        for f in ("id", "no", "type", "engine", "level", "pk", "title"):
            if f not in task:
                self.err(where, f"нет поля {f}")
                return
        engine, ttype = task["engine"], task["type"]
        task = skip_era_default(key, task)
        if engine not in ENGINES_BY_TYPE.get(ttype, set()):
            self.err(where, f"тип {ttype} не допускает движок {engine}")
        if "series" in task:
            errs: list[str] = []
            seriesmod.check_spec(key, task["series"], self.kinds, errs)
            gen = [] if errs else seriesmod.expand(key, task["series"], self.photos, errs)
            src_instances, src_answers = [i for i, _ in gen], [x for _, x in gen]
            for e in errs:
                self.err(where, e)
            if not src_instances:
                if not errs:
                    self.err(where, "series не дала ни одного экземпляра")
                return
        elif "generator" in task:
            src_instances, src_answers = self.expand_generator(task["generator"], where)
        else:
            src_instances = task.get("instances") or []
            if not src_instances and "pool" not in task:
                self.err(where, "нет instances, generator или pool")
                return
            if (engine == "pinout" or engine in eng12.KEY_OPTIONAL) and not isinstance(ans_for_task, dict):
                ans_for_task = {}   # ответ распиновки берётся из pinouts.json; ключ автора (okText, errors) — по желанию
            if src_instances and not isinstance(ans_for_task, dict):
                self.err(where, "нет ключей ответов (файл *.answers.json)")
                return
            src_answers = []
            seen = set()
            for inst in src_instances:
                iid = inst.get("id")
                if iid in seen:
                    self.err(where, f"повтор id экземпляра {iid}")
                seen.add(iid)
                if iid not in ans_for_task and (engine == "pinout" or engine in eng12.KEY_OPTIONAL):
                    src_answers.append({})
                elif iid not in ans_for_task:
                    self.err(where, f"нет ключа для экземпляра {iid}")
                    src_answers.append({})
                else:
                    src_answers.append(ans_for_task[iid])
            if "pool" in task:
                src_instances, src_answers = self.merge_pool(key, task, src_instances, src_answers, where)
                if not src_instances:
                    self.err(where, "pool не дал ни одного экземпляра, а ручных нет")
                    return
        pub_instances, priv_answers = [], []
        for inst, ans in zip(src_instances, src_answers):
            w = f"{where}#{inst.get('id')}"
            pub, priv = self.compile_instance(key, engine, inst, copy.deepcopy(ans), w)
            pub_instances.append(pub)
            priv_answers.append(priv)
        n = len(pub_instances)
        mandatory = bool(task.get("mandatory"))
        if mandatory:   # правка 30.12: обязательный вопрос — одинаковый у всех (один экземпляр), без фото и пулов
            if engine not in ("choice", "input"):
                self.err(where, f"mandatory: движок {engine} — обязательный вопрос только choice или input")
            if n != 1:
                self.err(where, f"mandatory: нужен ровно один экземпляр (у всех одинаковый), есть {n}")
            if any(k in task for k in ("pool", "series", "generator")):
                self.err(where, "mandatory: без pool / series / generator")
            if any(p.get("photo") or p.get("photos") for p in pub_instances):
                self.err(where, "mandatory: обязательный вопрос без фото (у всех одно и то же фото — подсказка соседу)")
        elif n < MIN_INSTANCES_GOAL:
            self.few.append(key)
        if task.get("draft"):
            self.warn(where, f"черновик: {task['draft']}")
        if task.get("verify"):
            self.warn(where, f"факт на проверку: {task.get('verifyNote', '')}")
        self.tasks[key] = {
            "key": key, "no": task["no"], "type": ttype, "engine": engine, "level": task["level"],
            "pk": task["pk"], "title": task["title"], "sub": task.get("sub"),
            "lecture": task.get("lecture"), "draft": bool(task.get("draft")), "verify": bool(task.get("verify")),
            "instances": pub_instances,
            "variantMap": [0] * VARIANTS if mandatory else [H(f"instance|{key}|{v}") % n for v in range(1, VARIANTS + 1)],
        }
        if isinstance(task.get("bucket"), str) and task["bucket"]:
            self.tasks[key]["bucket"] = task["bucket"]   # §29: корзина (проверка — в buckets_setting работы)
        if mandatory:
            self.tasks[key]["mandatory"] = True
            if isinstance(task.get("block"), str) and task["block"].strip():
                self.tasks[key]["block"] = task["block"].strip()[:60]
        self.answers[key] = priv_answers

    def merge_pool(self, key: str, task: dict, insts: list, answers: list, where: str):
        """Ручные экземпляры + развёрнутый pool (content/SCHEMA.md §11). Ручной важнее: сгенерированный
        с тем же смыслом (фото + ответ, pool.signature) отбрасывается. Затем отбор до limit и раскладка."""
        errs: list[str] = []
        poolmod.check_pool(key, task["pool"], task["engine"], self.kinds, errs)
        if errs:
            for e in errs:
                self.err(where, e)
            return insts, answers
        gen = poolmod.expand(key, task, self.photos, errs)
        for e in errs:
            self.err(where, e)
        explicit = list(zip(insts, answers))
        if "types" in task["pool"] or "skipTypes" in task["pool"]:     # раунд B: кристаллы по attrs.type (1.1 / 1.2)
            explicit = [(i, a) for i, a in explicit
                        if not (i.get("photo") and poolmod.type_skipped(self.photos.get(i["photo"], {}), task["pool"]))]
        have = {poolmod.signature(task["engine"], i, a) for i, a in explicit}
        ids = {i.get("id") for i in insts}
        fresh = []
        for i, a in gen:
            sig = poolmod.signature(task["engine"], i, a)
            if sig in have:
                continue
            have.add(sig)
            i = {k: v for k, v in i.items() if k != "_ask"}
            base, n = i["id"], 2
            while i["id"] in ids:
                i["id"] = f"{base}~{n}"
                n += 1
            ids.add(i["id"])
            fresh.append((i, a))
        limit = int(task["pool"].get("limit", poolmod.POOL_LIMIT))
        chosen = poolmod.select(key, explicit, fresh, limit)
        chosen, note = poolmod.arrange(key, chosen, VARIANTS)
        photos = {i.get("photo") for i, _ in chosen if i.get("photo")}
        self.pool_info[key] = {"explicit": len(explicit), "generated": len(fresh),
                               "used": len(chosen), "photos": len(photos), "arrange": note}
        if len(photos) < poolmod.POOL_PHOTO_GOAL:
            short_key = key.split("/", 1)[1] if "/" in key else key
            self.warn(where, f"{short_key}: {len(photos)} фото из {poolmod.POOL_PHOTO_GOAL}")
        return [i for i, _ in chosen], [copy.deepcopy(a) for _, a in chosen]

    def expand_generator(self, gen: dict, where: str):
        kind = gen.get("kind")
        if kind == "data-line":     # раунд B: «линия данных» / SPI (tools/dataline.py)
            return linemod.expand(gen, lambda m: self.err(where, m))
        if kind not in ("uart-byte", "uart-build"):
            self.err(where, f"неизвестный генератор {gen.get('kind')}")
            return [], []
        insts, answers = [], []
        ask, show = gen.get("ask", "hex"), gen.get("show", "hex")
        if ask not in ("hex", "bin") or show not in ("hex", "bin", "char"):
            self.err(where, f"{kind}: ask = hex | bin, show = hex | bin | char")
        # bytes — байты числами (адрес ведомого Modbus, код функции: не символы); иначе chars — символы ASCII
        items = [(int(b), None) for b in gen["bytes"]] if "bytes" in gen else [(ord(ch), ch) for ch in gen.get("chars", "A")]
        if "bytes" in gen and show == "char":
            self.err(where, f"{kind}: show = char только для chars")
        for b, ch in items:
            if not 0 <= b <= (0x7F if ch is not None else 0xFF):
                self.err(where, f"{kind}: байт {b!r} вне диапазона" if ch is None else f"{kind}: символ {ch!r} не ASCII")
                continue
            vars_ = {"hex": f"0x{b:02X}", "bin": f"{b:08b}", "char": ch if ch is not None else "", "dec": str(b)}
            extra = {}
            for f in ("title", "sub"):
                if gen.get(f):
                    try:
                        extra[f] = gen[f].format(**vars_)
                    except (KeyError, IndexError, ValueError):
                        self.err(where, f"{kind}: в {f} допустимы {{hex}} {{bin}} {{char}} {{dec}}")
            custom_ok = None
            if gen.get("okText"):
                try:
                    custom_ok = gen["okText"].format(**vars_)
                except (KeyError, IndexError, ValueError):
                    self.err(where, f"{kind}: в okText допустимы {{hex}} {{bin}} {{char}} {{dec}}")
            if kind == "uart-build":
                insts.append({"id": f"k{b:02x}", **extra, "payload": {"format": "8N1", "show": show, "value": vars_[show]}})
                answers.append({"byte": b, "okText": custom_ok or f"Верно. Старт 0, затем биты 0x{b:02X} младшим вперёд ({''.join(str((b >> i) & 1) for i in range(8))}), стоп 1."})
                continue
            bits = [(b >> i) & 1 for i in range(8)]  # младший бит первым, как на линии
            insts.append({"id": f"b{b:02x}", **extra, "payload": {"format": "8N1", "bits": bits, "ask": ask}})
            ok = (f"Верно. {b:08b} = 0x{b:02X}: по линии биты идут младшим вперёд, а записываем число старшим слева." if ask == "bin"
                  else f"Верно. 0x{b:02X} — символ «{ch}». Биты идут младшим вперёд." if ch is not None
                  else f"Верно. 0x{b:02X} = {b}. Биты идут младшим вперёд.")
            answers.append({"byte": b, "okText": custom_ok or ok})
        return insts, answers

    def compile_instance(self, key, engine, inst, ans, where):
        payload = copy.deepcopy(inst.get("payload", {}))
        pub = {"id": inst.get("id")}
        for f in ("title", "sub"):
            if f in inst:
                pub[f] = inst[f]
        photo = inst.get("photo")
        if photo is not None:
            if photo not in self.photos:
                self.err(where, f"нет фото {photo} в media/photos.json")
            else:
                self.used_photos.add(photo)
        pub["photo"] = photo
        many = inst.get("photos") or payload.get("photos")
        if many:
            if not isinstance(many, list) or not all(isinstance(x, str) for x in many):
                self.err(where, "photos — список id фото")
                many = []
            for x in many:
                if x not in self.photos:
                    self.err(where, f"нет фото {x} в media/photos.json")
                else:
                    self.used_photos.add(x)
            pub["photos"] = list(many)
            if pub["photo"] is None and many:
                pub["photo"] = many[0]
        zone_ids = {z["id"] for z in self.photos.get(photo, {}).get("zones", [])} if photo else set()
        iid = str(inst.get("id"))

        def remap(options, kind):
            """перемешать детерминированно, id → непрозрачные; вернуть (новый список, карта)"""
            ids = [o["id"] for o in options]
            if len(ids) != len(set(ids)):
                self.err(where, f"повтор id в {kind}")
            m = {o["id"]: opaque("o", key, iid, kind, o["id"]) for o in options}
            out = [{"id": m[o["id"]], "text": o["text"]} for o in options]
            out.sort(key=lambda o: H(f"shuffle|{key}|{iid}|{kind}|{o['id']}"))
            return out, m

        def need(ids, m, what):
            for i in ids:
                if i not in m:
                    self.err(where, f"в ключе {what}: нет id {i}")

        def remap_errors(m):
            if "errors" in ans:
                ans["errors"] = {m.get(k, k): v for k, v in ans["errors"].items()}

        if engine == "find":
            if payload.get("mode") not in ("single", "all"):
                self.err(where, "find: mode = single | all")
            need(ans.get("targets", []), zone_ids, "targets (зоны фото)")
            need(list(ans.get("errors", {})), zone_ids, "errors (зоны фото)")
            if "focus" not in ans:
                self.err(where, "find: нет focus (зона поиска для 2-й ступени ТАКТ)")
            if not ans.get("targets"):
                self.err(where, "find: пустой targets")
        elif engine == "label":
            zones = {z["id"]: z for z in self.photos.get(photo, {}).get("zones", [])}
            zm = {}
            pz = []
            for zid in payload.get("zones", []):
                if zid not in zones or "poly" not in zones[zid]:
                    self.err(where, f"label: зона {zid} не найдена на фото или без полигона")
                    continue
                zm[zid] = opaque("z", key, iid, "zone", zid)
                pz.append({"id": zm[zid], "poly": zones[zid]["poly"]})
            pz.sort(key=lambda z: H(f"shuffle|{key}|{iid}|zone|{z['id']}"))
            labels, lm = remap(payload.get("labels", []), "labels")
            acc = ans.get("accept", {})
            need(list(acc), zm, "accept (зоны)")
            for zid, labs in acc.items():
                need(labs, lm, "accept (подписи)")
            for zid in zm:
                if zid not in acc:
                    self.err(where, f"label: для зоны {zid} нет ключа")
            ans["accept"] = {zm.get(z, z): [lm.get(l, l) for l in labs] for z, labs in acc.items()}
            ans["zoneNames"] = {zm[z]: zones[z]["name"] for z in zm}
            remap_errors(lm)
            payload = {"zones": pz, "labels": labels, **({"pins": True} if payload.get("pins") else {})}
        elif engine == "diag":
            for z in ans.get("faultZones") or []:   # стенд: где на фото неисправность (только в ключе)
                if not z.get("id") or not isinstance(z.get("poly"), list) or len(z["poly"]) < 3:
                    self.err(where, "diag: faultZones — [{id, label, poly ≥ 3 точек}]")
            for f in (ans.get("facts") or {}).values():
                if not (f.get("text") or f.get("why")):
                    self.err(where, "diag: у факта нужен text или why")
            causes, cm = remap(payload.get("causes", []), "causes")
            actions, am = remap(payload.get("actions", []), "actions")
            pids = {p["id"] for p in payload.get("points", [])}
            need([ans.get("cause")], cm, "cause")
            need([ans.get("action")], am, "action")
            need(ans.get("mustInspect", []), pids, "mustInspect")
            for p in pids:
                if p not in ans.get("facts", {}):
                    self.err(where, f"diag: нет факта для точки {p}")
            ans["cause"], ans["action"] = cm.get(ans.get("cause"), ""), am.get(ans.get("action"), "")
            remap_errors({**cm, **am})
            payload["causes"], payload["actions"] = causes, actions
        elif engine == "choice":
            opts, m = remap(payload.get("options", []), "options")
            if payload.get("photos"):          # «сравни»: вариант i — фото i, порядок не перемешиваем
                order = [m[o["id"]] for o in payload.get("options", [])]
                opts.sort(key=lambda o: order.index(o["id"]))
                if len(opts) != len(payload["photos"]):
                    self.err(where, "сравни: вариантов столько же, сколько фото")
            need(ans.get("correct", []), m, "correct")
            ans["correct"] = [m.get(i, i) for i in ans.get("correct", [])]
            if not payload.get("multiple") and len(ans["correct"]) != 1:
                self.err(where, "choice: multiple=false, а верных не один")
            remap_errors(m)
            payload["options"] = opts
        elif engine == "match":
            left, lm = remap(payload.get("left", []), "left")
            right, rm = remap(payload.get("right", []), "right")
            pairs = ans.get("pairs", {})
            need(list(pairs), lm, "pairs (левые)")
            need(list(pairs.values()), rm, "pairs (правые)")
            ans["pairs"] = {lm.get(a, a): rm.get(b, b) for a, b in pairs.items()}
            payload["left"], payload["right"] = left, right
        elif engine == "input":
            kind = payload.get("kind")
            want = {"number": "number", "hex": "hex", "text": "text"}.get(kind)
            if want not in ans:
                self.err(where, f"input/{kind}: в ключе нет поля {want}")
            payload.setdefault("unit", None)
        elif engine == "uart":
            if "byte" not in ans:
                self.err(where, "uart: в ключе нет byte")
        elif engine == "uartbuild":
            if payload.get("mode") in linemod.MODES:
                e = linemod.check_key(payload, ans)
                if e:
                    self.err(where, e)
            elif "byte" not in ans:
                self.err(where, "uartbuild: в ключе нет byte")
        elif engine == "series":
            steps, ast = payload.get("steps") or [], ans.get("steps") or []
            phs = payload.get("photos") or []
            if not steps or len(steps) != len(ast):
                self.err(where, "series: шагов в payload и в ключе должно быть поровну")
            if len(set(phs)) != len(phs):
                self.err(where, "series: фото в серии повторяются")
            elif len({seriesmod.model_key(p, self.photos.get(p, {})) for p in phs}) != len(phs):
                self.err(where, "series: в серии две фото одной платы (attrs.family / attrs.model)")
            elif {st.get("photo") for st in steps} != set(range(len(phs))):
                self.err(where, "series: у каждого фото серии должен быть хотя бы один вопрос")
            for i, (st, a) in enumerate(zip(steps, ast)):
                if not isinstance(st.get("photo"), int) or not 0 <= st["photo"] < len(phs):
                    self.err(where, f"series: шаг {i + 1} — photo = номер фото серии")
                    continue
                zs = {z["id"] for z in self.photos.get(phs[st["photo"]], {}).get("zones", [])}
                need(a.get("targets", []), zs, f"шаг {i + 1} targets")
                if not a.get("targets"):
                    self.err(where, f"series: шаг {i + 1} — пустой targets")
        elif engine in eng12.ENGINES:   # раунд B 30.12: движки работы 1.2 (tools/engines12.py)
            errs12: list[str] = []
            payload, ans = eng12.compile_instance(key, iid, engine, inst, ans, where, errs12)
            for e in errs12:
                self.err(where, e)
        elif engine == "pinout":
            errs: list[str] = []
            payload, ans = pinmod.compile_instance(key, iid, inst, ans, self.pinouts, where, errs)
            for e in errs:
                self.err(where, e)
        elif engine == "order":
            items, om = remap(payload.get("items", []), "items")
            src = {o["id"]: o for o in payload.get("items", [])}
            phs = pub.get("photos") or []
            for o in items:
                orig = next(k for k, v in om.items() if v == o["id"])
                p_ = src[orig].get("photo")
                if p_ is not None:
                    if p_ not in phs:
                        self.err(where, f"order: фото {p_} шага {orig} нет в photos экземпляра")
                    else:
                        o["photo"] = phs.index(p_)
            need(ans.get("order", []), om, "order")
            if sorted(ans.get("order", [])) != sorted(om):
                self.err(where, "order: в ключе каждый шаг ровно один раз")
            ans["order"] = [om.get(i, i) for i in ans.get("order", [])]
            payload["items"] = items
        pub["payload"] = payload
        return pub, ans

    # ---------- весь банк ----------
    # ---------- лекции ----------
    def build_lectures(self, bank: dict, chapters: list[dict]) -> list[dict]:
        """content/chapter-N/lectures/N.M.md → self.lectures; возвращает список глав с карточками лекций."""
        by_no = {c["no"]: c for c in chapters}
        plan = {p["no"]: p for p in bank.get("plan", [])}
        out = []
        dirs = []
        for d in self.content.glob("chapter-*/lectures"):
            m = re.fullmatch(r"chapter-(\d+)", d.parent.name)
            if m and d.is_dir():
                dirs.append((int(m.group(1)), d))
        for no, d in sorted(dirs):
            ch = by_no.get(no)
            cid = ch["id"] if ch else f"ch{no}"
            wo_ids = {w["id"] for w in ch["workOrders"]} if ch else set()
            wo_nos = {w["id"]: w["no"] for w in ch["workOrders"]} if ch else {}
            files = []
            for f in d.glob("*.md"):
                m = LECTURE_ID_RX.fullmatch(f.stem)
                rel = f"{d.parent.name}/lectures/{f.name}"
                if not m:
                    self.err(rel, "имя файла лекции — N.M.md (например 1.3.md)")
                    continue
                if int(m.group(1)) != no:
                    self.err(rel, f"лекция {f.stem} лежит в главе {no}")
                    continue
                files.append((int(m.group(2)), f, rel))
            cards = []
            for _, f, rel in sorted(files):
                try:
                    text = f.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    self.err(rel, "файл не в UTF-8")
                    continue
                lec, errs, warns = parse_lecture(text, f.stem, rel)
                self.errors.extend(f"ОШИБКА {e}" for e in errs)
                self.warnings.extend(f"внимание {w}" for w in warns)
                if not lec:
                    continue
                wo = f"wo-{f.stem}" if f"wo-{f.stem}" in wo_ids else None
                wo_no = wo_nos.get(wo)
                lec = {"id": f.stem, "chapterId": cid, "no": f.stem, "workOrderId": wo, "workOrderNo": wo_no,
                       **{k: v for k, v in lec.items() if k != "id"}}
                self.lectures[f.stem] = lec
                cards.append({"id": f.stem, "no": f.stem, "title": lec["title"], "status": lec["status"],
                              "workOrderId": wo, "workOrderNo": wo_no, "sections": [{"id": x["id"], "no": x["no"], "title": x["title"]}
                                                              for x in lec["sections"]],
                              "questionCount": len(lec["questions"])})
            if cards:
                p = plan.get(no, {})
                entry = {"id": cid, "no": no, "title": ch["title"] if ch else p.get("title", f"Глава {no}"),
                         "state": "open" if ch else p.get("state", "soon"), "lectures": cards}
                facts = self.build_facts(d.parent, wo_ids)
                if facts:
                    entry["lectureFacts"] = facts
                out.append(entry)
        return out

    def build_facts(self, ch_dir: Path, wo_ids: set) -> list[dict]:
        """chapter-N/facts.json → факты для колонки «Из лекций» на экране «Главы» (правка 23.12, SCHEMA.md §9.1).
        Каждый факт ссылается на пункт уже собранной лекции; ответов к заданиям здесь нет (публичная часть банка)."""
        f = ch_dir / "facts.json"
        if not f.is_file():
            return []
        rel = f"{ch_dir.name}/facts.json"
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            self.err(rel, f"не читается: {e}")
            return []
        out, seen = [], set()
        for i, x in enumerate(data.get("facts", [])):
            where = f"{rel}#{x.get('id', i)}"
            fid, text, lid, sec = x.get("id"), (x.get("text") or "").strip(), x.get("lecture"), str(x.get("section", ""))
            if not fid or fid in seen:
                self.err(where, "нет id или повтор id")
                continue
            seen.add(fid)
            lec = self.lectures.get(lid)
            if not lec:
                self.err(where, f"нет лекции {lid}")
                continue
            s = next((y for y in lec["sections"] if y["no"] == sec), None)
            if not s:
                self.err(where, f"в лекции {lid} нет пункта {sec}")
                continue
            if not text or len(text) > 320:
                self.err(where, "текст факта пустой или длиннее 320 знаков")
                continue
            for rx, msg in _FORBIDDEN_MD:
                if rx.search(text):
                    self.err(where, msg)
            avoid = [w for w in x.get("avoid", []) if isinstance(w, str)]
            for w in avoid:
                if w not in wo_ids:
                    self.warn(where, f"avoid: нет работы {w} в главе")
            out.append({"id": fid, "text": text, "lectureId": lid, "anchor": s["id"],
                        "label": f"Лекция {lid}, п. {sec}", "section": s["title"],
                        "draft": bool(lec.get("status") and lec["status"].lower().startswith("черновик")),
                        "avoid": avoid})
        return out

    def lecture_ref(self, ref):
        """«Лекция 1.3, п. 4 «…»» → + lectureId/anchor (пункт — по номеру, иначе по названию в «»)."""
        if not isinstance(ref, dict) or not isinstance(ref.get("label"), str):
            return ref
        m = LECTURE_REF_RX.search(ref["label"])
        lec = self.lectures.get(m.group(1)) if m else None
        anchor = None
        if lec:
            if m.group(2):
                anchor = next((x["id"] for x in lec["sections"] if x["no"] == m.group(2)), None)
            if anchor is None:
                q = re.search(r"«(.+?)»", ref["label"][m.end():])
                if q:
                    norm = lambda t: re.sub(r"\s+", " ", t.casefold().replace("ё", "е")).strip()
                    anchor = next((x["id"] for x in lec["sections"] if norm(x["title"]) == norm(q.group(1))), None)
        return {**ref, "lectureId": lec["id"] if lec else None, "anchor": anchor}

    def link_lectures(self, chapters: list[dict]) -> None:
        for t in self.tasks.values():
            if t.get("lecture"):
                t["lecture"] = self.lecture_ref(t["lecture"])
        for e in self.error_codes.values():
            if e.get("lecture"):
                e["lecture"] = self.lecture_ref(e["lecture"])
        for ch in chapters:
            for sec in ch["sections"]:
                if sec.get("lecture"):
                    sec["lecture"] = self.lecture_ref(sec["lecture"])
                elif sec["id"] in self.lectures:
                    sec["lecture"] = self.lecture_ref({"label": f"Лекция {sec['id']}", "url": None})
            secs = {sec["id"]: sec for sec in ch["sections"]}
            for w in ch["workOrders"]:
                # лекция работы — лекция его участка (номер работы теперь позиционный и с номером лекции не совпадает)
                lid = ((secs.get(w["section"]) or {}).get("lecture") or {}).get("lectureId")
                w["lectureId"] = lid if lid in self.lectures else None

    # ---------- правка 31.12 (§27): 100 заданий за прохождение, номер работы = номер её лекции ----------
    PER_RUN_DEFAULT = 100

    def per_run_setting(self, bank: dict) -> int:
        """bank.json → tasksPerRun (одна настройка на весь банк; по умолчанию 100)."""
        v = bank.get("tasksPerRun", self.PER_RUN_DEFAULT)
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            self.err("bank.json", f"tasksPerRun = {v!r}: нужно целое ≥ 1")
            return self.PER_RUN_DEFAULT
        return v

    def per_run(self, wo: dict, total: int, where: str) -> int:
        """Сколько заданий выдаётся за прохождение: perRun работы (если задан) или tasksPerRun банка; не больше базы."""
        v = wo.get("perRun", self.per_run_default)
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            self.err(where, f"perRun = {v!r}: нужно целое ≥ 1")
            v = self.per_run_default
        mand = sum(1 for t in wo.get("tasks", []) if t.get("mandatory"))
        if mand > v:
            self.warn(where, f"обязательных {mand} > perRun {v}: в прохождение пойдут все обязательные")
        return min(v, total)

    BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

    def buckets_setting(self, wo: dict, per_run: int, total: int, where: str) -> dict | None:
        """§29 (решение заказчика 01.01.2027 для 1.1): корзины работы buckets = {id: сколько выдать}, сумма = perRun.
        У каждого задания такой работы — bucket из этих id (иначе оно никогда не выдаётся); в работе без buckets поле
        bucket — ошибка. В корзине заданий меньше числа — предупреждение (добор из других корзин того же типа)."""
        bks = wo.get("buckets")
        tasks = wo.get("tasks", [])
        if bks is None:
            for t in tasks:
                if "bucket" in t:
                    self.err(f"{where}/{t.get('id')}", "bucket у задания, а у работы нет buckets")
            return None
        if not isinstance(bks, dict) or not bks:
            self.err(where, "buckets: нужен объект {id корзины: число}")
            return None
        ok = True
        for b, v in bks.items():
            if not isinstance(b, str) or not self.BUCKET_RE.match(b):
                self.err(where, f"buckets: id {b!r} — латиница в нижнем регистре, цифры, дефис")
                ok = False
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                self.err(where, f"buckets.{b} = {v!r}: нужно целое ≥ 0")
                ok = False
        if not ok:
            return None
        if total > per_run and sum(bks.values()) != per_run:
            self.err(where, f"buckets: сумма {sum(bks.values())} ≠ perRun {per_run}")
        cnt = {b: 0 for b in bks}
        for t in tasks:
            b = t.get("bucket")
            if b not in bks:
                self.err(f"{where}/{t.get('id')}", f"bucket = {b!r}: нужен один из {', '.join(bks)}")
            else:
                cnt[b] += 1
        for b, v in bks.items():
            if cnt[b] < v:
                self.warn(where, f"корзина {b}: заданий {cnt[b]} < {v} — недостающее добирается из других корзин того же типа")
        return dict(bks)

    def number_by_lecture(self, chapters: list[dict], lecture_chapters: list[dict]) -> None:
        """Правка заказчика 31.12: «у лекций и работ должен быть один и тот же номер». Номер работы = номер лекции её
        участка (lectureId); работа без лекции сохраняет номер по позиции. id работ не меняются (на них прогресс).
        Лекция знает свою работу (workOrderId / workOrderNo) по той же связи, а не по совпадению имени файла."""
        by_lec: dict[str, tuple[str, str]] = {}
        for ch in chapters:
            used: dict[str, str] = {}
            for w in ch["workOrders"]:
                lid = w.get("lectureId")
                if lid and lid not in used:
                    w["no"] = lid
                elif lid:
                    self.warn(f"chapter {ch['id']}", f"лекция {lid} у двух работ ({used[lid]}, {w['id']}): "
                                                     f"{w['id']} оставлен номер {w['no']}")
                if w["no"] in used and used[w["no"]] != w["id"]:
                    self.err(f"chapter {ch['id']}", f"номер работы {w['no']} у {used[w['no']]} и {w['id']}")
                used[w["no"]] = w["id"]
                if lid and w["no"] == lid:
                    by_lec[lid] = (w["id"], w["no"])
        for lid, lec in self.lectures.items():
            wid, wno = by_lec.get(lid, (lec.get("workOrderId"), lec.get("workOrderNo")))
            if wid and not any(w["id"] == wid for ch in chapters for w in ch["workOrders"]):
                wid, wno = None, None
            lec["workOrderId"], lec["workOrderNo"] = wid, wno
        for entry in lecture_chapters:
            for card in entry.get("lectures", []):
                lec = self.lectures.get(card["id"]) or {}
                card["workOrderId"], card["workOrderNo"] = lec.get("workOrderId"), lec.get("workOrderNo")

    def check_photo_zones(self, pid: str, ph: dict) -> None:
        """Фото общей базы (поле base): у каждой зоны kind из словаря базы и статус draft|checked|verified."""
        base = ph.get("base")
        if base is None:
            return
        where = f"photos.json#{pid}"
        if base not in self.kinds:
            self.err(where, f"нет базы {base} в media/zone-kinds.json")
            return
        ids = set()
        for z in ph.get("zones", []):
            if z.get("id") in ids:
                self.err(where, f"повтор id зоны {z.get('id')}")
            ids.add(z.get("id"))
            if z.get("kind") not in self.kinds[base]["kinds"]:
                self.err(where, f"зона {z.get('id')}: kind {z.get('kind')!r} нет в словаре базы {base}")
            if not z.get("background") and z.get("status") not in poolmod.STATUS_RANK:
                self.err(where, f"зона {z.get('id')}: status = draft | checked | verified")

    # ---------- правка 30.12 (structure-round п. 4): предмет в крупной цифре шапки главы ----------
    HEADER_FIT = {"x": (-1.0, 2.0, 0.30), "y": (-1.0, 1.0, -0.10), "h": (0.2, 3.0, 1.20), "rotate": (-180.0, 180.0, 0.0)}

    def header_photo(self, where: str, hp) -> dict | None:
        """chapter.json headerPhoto → публичный {src, fit{x,y,h,rotate,band?}, credit{title,author,license,licenseUrl?,sourceUrl?}}.
        src — вырезка (PNG/WebP с прозрачностью) в content/media; credit — из photos.json (photo) и/или полей самого headerPhoto."""
        if hp is None:
            return None
        if not isinstance(hp, dict):
            self.err(where, "headerPhoto — объект")
            return None
        src = hp.get("src")
        ph = self.photos.get(hp["photo"]) if hp.get("photo") else None
        if hp.get("photo") and ph is None:
            self.err(where, f"headerPhoto.photo {hp['photo']!r} нет в media/photos.json")
        if not src and ph:
            src = ph.get("file")
        if isinstance(src, str) and src.startswith("content/media/"):   # путь как у аналитика — от корня app/
            src = src[len("content/media/"):]
        if not isinstance(src, str) or not re.fullmatch(r"[A-Za-z0-9_./-]+\.(png|webp|jpe?g)", src) or ".." in src or src.startswith("/"):
            self.err(where, "headerPhoto.src — путь к файлу в content/media (png/webp/jpg, латиница, без ..)")
            return None
        if not (self.content / "media" / src).is_file():
            self.err(where, f"headerPhoto: нет файла media/{src}")
            return None
        fit_in = dict(hp.get("fit") or {})
        if "scale" in fit_in and "h" not in fit_in:   # «scale» из первого предложения на доске = h
            fit_in["h"] = fit_in.pop("scale")
        fit = {}
        for k, (lo, hi, dflt) in self.HEADER_FIT.items():
            v = fit_in.get(k, dflt)
            if not isinstance(v, (int, float)) or not lo <= v <= hi:
                self.err(where, f"headerPhoto.fit.{k} = {v!r}: число от {lo} до {hi}")
                v = dflt
            fit[k] = v
        band = fit_in.get("band")
        if band is not None:
            if not (isinstance(band, list) and len(band) == 4 and all(isinstance(x, (int, float)) and 0 <= x <= 100 for x in band)):
                self.err(where, "headerPhoto.fit.band — [верх, право, низ, лево] в % (0–100): полоса цифры поверх фото")
            else:
                fit["band"] = band
        cr = dict((ph or {}).get("credit") or {})
        for k in ("title", "author", "license", "licenseUrl", "sourceUrl"):
            if hp.get(k):
                cr[k] = hp[k]
        if hp.get("caption"):
            cr["title"] = hp["caption"]
        if not cr.get("author") or not cr.get("license"):
            self.err(where, "headerPhoto: нужны автор и лицензия (из photos.json или полями author/license)")
        for k in ("licenseUrl", "sourceUrl"):
            if cr.get(k) and not str(cr[k]).startswith("https://"):
                self.err(where, f"headerPhoto.{k} — только https://")
        self.header_files.add(src)
        return {"src": f"media/{src}", "fit": fit,
                "credit": {k: cr[k] for k in ("title", "author", "license", "licenseUrl", "sourceUrl") if cr.get(k)}}

    # ---------- правка 30.12 (structure-round п. 1): работы главы слиты — карта переноса для миграции прогресса ----------
    def merge_map(self, ch_dir: str, cid: str, wo_ids: list[str]) -> dict | None:
        """chapter-N/moved.json (МЕТОДИСТ): {id?, workOrders{старая: новая}, tasks{"wo-a/id": "wo-b/id"}} → chapter.merge
        (сервер и демо один раз архивируют прежние прохождения затронутых работ, см. CONTRACT §23)."""
        rel = f"{ch_dir}/moved.json"
        if not (self.content / rel).is_file():
            return None
        m = self.load(rel)
        wos = m.get("workOrders") or {}
        if not isinstance(wos, dict) or not wos:
            self.err(rel, "workOrders — непустой объект {старая работа: новая}")
            return None
        for src, dst in wos.items():
            if dst not in wo_ids:
                self.err(rel, f"{src} → {dst}: работы {dst} нет в chapter.json")
            if src in wo_ids and src != dst:
                self.err(rel, f"{src} перенесена в {dst}, но всё ещё есть в chapter.json")
        tasks = {}
        for old, new in (m.get("tasks") or {}).items():
            o = old if old.startswith(f"{cid}/") else f"{cid}/{old}"
            n = new if new.startswith(f"{cid}/") else f"{cid}/{new}"
            if o.split("/")[1] not in wos and o.split("/")[1] not in wo_ids:
                self.err(rel, f"задание {old}: работы {o.split('/')[1]} нет ни в workOrders карты, ни в главе")
            if n not in self.tasks:
                self.err(rel, f"задание {old} → {new}: нет такого задания в банке")
            elif n.split("/")[1] != wos.get(o.split("/")[1], o.split("/")[1]) and o.split("/")[1] in wos:
                self.warn(rel, f"задание {old} → {new}: не в ту работу, что указана в workOrders")
            tasks[o] = n
        # «ничего не удаляя»: если файл старой работы ещё лежит, каждое его задание должно быть в карте
        for src in wos:
            f = self.content / ch_dir / f"{src}.json"
            if src in wo_ids or not f.is_file():
                continue
            try:
                old_ids = [t["id"] for t in json.loads(f.read_text(encoding="utf-8")).get("tasks", [])]
            except (ValueError, KeyError, TypeError):
                continue
            miss = [i for i in old_ids if f"{cid}/{src}/{i}" not in tasks]
            if miss:
                self.warn(rel, f"{src}: {len(miss)} заданий без строки в карте переноса (первые: {', '.join(miss[:5])})")
        # прежние номер и название работ (для строки истории в демо, где старого банка нет): из moved.json old{} или файла работы
        old_info = {}
        for src in wos:
            o = dict((m.get("old") or {}).get(src) or {})
            f = self.content / ch_dir / f"{src}.json"
            if "title" not in o and src not in wo_ids and f.is_file():
                try:
                    o["title"] = json.loads(f.read_text(encoding="utf-8")).get("title")
                except ValueError:
                    pass
            o = {k: str(v) for k, v in o.items() if k in ("no", "title") and v}
            if o:
                old_info[src] = o
        mid = str(m.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,64}", mid):
            mid = f"{cid}-merge-" + hashlib.sha256(json.dumps(wos, sort_keys=True).encode()).hexdigest()[:10]
        return {"id": mid, "workOrders": wos, "tasks": tasks, **({"old": old_info} if old_info else {})}

    def run(self) -> dict:
        bank = self.load("bank.json")
        self.per_run_default = self.per_run_setting(bank)
        self.photos = self.load("media/photos.json").get("photos", {})
        if (self.content / "media" / "zone-kinds.json").is_file():
            self.kinds = self.load("media/zone-kinds.json").get("bases", {})
        if (self.content / "pinouts.json").is_file():
            errs: list[str] = []
            self.pinouts = pinmod.check_file(self.load("pinouts.json"), errs)
            for e in errs:
                self.err("pinouts.json", e)
        for pid, ph in self.photos.items():
            if not (self.content / "media" / ph.get("file", "")).is_file():
                self.err(f"photos.json#{pid}", f"нет файла media/{ph.get('file')}")
            self.check_photo_zones(pid, ph)
        chapters = []
        for ch_dir in bank.get("chapters", []):
            ch = self.load(f"{ch_dir}/chapter.json")
            if not ch:
                continue
            cid = ch["id"]
            sections = {s["id"]: {"id": s["id"], "no": s["id"], "title": s["title"],
                                  "lecture": s.get("lecture"), "workOrders": []} for s in ch["sections"]}
            wo_cards = []
            for wo_file in ch.get("workOrders", []):
                wo = self.load(f"{ch_dir}/{wo_file}")
                if not wo:
                    continue
                ans_rel = f"{ch_dir}/{wo_file.replace('.json', '.answers.json')}"
                only_pin = all(t.get("engine") == "pinout" for t in wo.get("tasks", []))
                # работа только из распиновок может обойтись без *.answers.json (ответ — в pinouts.json)
                ans = {"for": wo["id"]} if only_pin and not (self.content / ans_rel).is_file() else self.load(ans_rel)
                if ans and ans.get("for") != wo["id"]:
                    self.err(wo_file, f"answers.for = {ans.get('for')}, ожидалось {wo['id']}")
                keys = []
                ids = set()
                for t in wo["tasks"]:
                    if t["id"] in ids:
                        self.err(wo_file, f"повтор id задания {t['id']}")
                    ids.add(t["id"])
                    key = f"{cid}/{wo['id']}/{t['id']}"
                    a = ans.get("answers", {}).get(t["id"])
                    self.compile_task(key, t, a, f"{ch_dir}/{wo_file}/{t['id']}")
                    keys.append(key)
                card = {"id": wo["id"], "no": wo["no"], "section": wo["section"], "title": wo["title"],
                        "client": wo["client"], "request": wo["request"],
                        "types": sorted({t["type"] for t in wo["tasks"]}), "tasks": keys,
                        "draft": any(bool(t.get("draft")) for t in wo["tasks"]),
                        # правка 31.12 (§27): сколько заданий выдаётся за одно прохождение (база не урезается)
                        "perRun": self.per_run(wo, len(keys), wo_file)}
                bks = self.buckets_setting(wo, card["perRun"], len(keys), wo_file)
                if bks:   # §29: выдача по корзинам вместо 70/30
                    card["buckets"] = bks
                    kd = wo.get("bucketKinds")
                    if kd is not None:
                        if not isinstance(kd, dict) or any(b not in bks or v not in ("text", "interactive") for b, v in kd.items()):
                            self.err(wo_file, "bucketKinds: {id корзины: \"text\" | \"interactive\"}")
                        else:
                            card["bucketKinds"] = dict(kd)
                    if isinstance(wo.get("bucketTitles"), dict):
                        card["bucketTitles"] = {b: str(t) for b, t in wo["bucketTitles"].items() if b in bks}
                mand = [k for k in keys if self.tasks.get(k, {}).get("mandatory")]
                if mand:   # правка 30.12: обязательные вопросы работы (зачёт — только когда все решены с первой попытки)
                    card["mandatory"] = mand
                if wo["section"] not in sections:
                    self.err(wo_file, f"нет участка {wo['section']} в chapter.json")
                else:
                    sections[wo["section"]]["workOrders"].append(wo["id"])
                wo_cards.append(card)
            # правка заказчика 24.12.2026: номер работы = позиция в главе («1.1», «1.2», …), а не «Лаба 1»/номер лекции.
            # id работ не меняются (прогресс студентов), поле no в content/*.json больше не показывается.
            # правка 31.12 (§27): после сборки лекций номер заменяется номером лекции работы (number_by_lecture).
            for i, card in enumerate(wo_cards):
                card["no"] = f"{ch['no']}.{i + 1}"
            pools = {}
            for kind in ("endless", "attestation"):
                fname = ch.get(kind)
                if not fname:
                    continue
                pool = self.load(f"{ch_dir}/{fname}")
                pans = self.load(f"{ch_dir}/{fname.replace('.json', '.answers.json')}")
                keys = []
                for it in pool.get("items", []):
                    if "ref" in it:
                        key = f"{cid}/{it['ref']}"
                        if key not in self.tasks:
                            self.err(fname, f"ссылка {it['ref']} не найдена (работы собираются раньше пулов)")
                            continue
                    else:
                        key = f"{cid}/{kind}/{it['id']}"
                        self.compile_task(key, it, pans.get("answers", {}).get(it["id"]), f"{ch_dir}/{fname}/{it['id']}")
                    if kind == "attestation" and self.tasks.get(key, {}).get("draft"):
                        self.warn(fname, f"в аттестации черновик {key} — в режиме колледжа заменить проверенным")
                    if kind == "attestation" and self.tasks.get(key, {}).get("verify"):
                        self.warn(fname, f"в аттестации факт на проверку {key} (verify) — проверить по даташиту")
                    keys.append(key)
                pools[kind] = {"tasks": keys}
                if kind == "endless":
                    pools[kind]["roundSize"] = pool.get("roundSize", 10)
                else:
                    pools[kind]["size"] = pool.get("size", 20)
                    pools[kind]["passPct"] = pool.get("passPct", 80)
                    if len(keys) < pools[kind]["size"]:
                        self.warn(fname, f"в пуле {len(keys)} заданий < size {pools[kind]['size']}: в аттестацию пойдут все")
            # словарь кодов ошибок (ступени ТАКТ) и вопросы устной защиты — только сервер (в bank.answers.json)
            if (self.content / ch_dir / "errors.json").is_file():
                for code, e in self.load(f"{ch_dir}/errors.json").get("codes", {}).items():
                    if code in self.error_codes:
                        self.warn(f"{ch_dir}/errors.json", f"код {code} уже описан в другой главе")
                    self.error_codes[code] = {k: e[k] for k in ("what", "takt", "lecture") if k in e}
            if (self.content / ch_dir / "oral.json").is_file():
                oral = self.load(f"{ch_dir}/oral.json")
                qs = [q for q in oral.get("questions", []) if isinstance(q, dict) and q.get("text")]
                for q in qs:
                    if q.get("task") and q["task"] not in self.tasks:
                        self.warn(f"{ch_dir}/oral.json", f"вопрос {q.get('id')}: нет задания {q['task']}")
                self.oral[cid] = {"pick": int(oral.get("pick", 3)),
                                  "questions": [{k: q[k] for k in ("id", "task", "text") if k in q} for q in qs]}
            extra = {}
            hp = self.header_photo(f"{ch_dir}/chapter.json", ch.get("headerPhoto"))
            if hp:
                extra["headerPhoto"] = hp
            mg = self.merge_map(ch_dir, cid, [w["id"] for w in wo_cards])
            if mg:
                extra["merge"] = mg
            chapters.append({"id": cid, "no": ch["no"], "title": ch["title"], "room": ch["room"],
                             "pk": ch["pk"], "sections": list(sections.values()),
                             # §12.6: черновая глава (плашка «Черновик на проверку») и просмотр без допуска
                             "draft": ch.get("draft") or None, "preview": bool(ch.get("preview")),
                             "workOrders": wo_cards, **pools, **extra})
        lecture_chapters = self.build_lectures(bank, chapters)
        self.link_lectures(chapters)
        self.number_by_lecture(chapters, lecture_chapters)
        public_photos = {pid: {"id": pid, "src": f"media/{ph['file']}", "width": ph["width"],
                               "height": ph["height"], "caption": ph["caption"], "credit": ph["credit"]}
                         for pid, ph in self.photos.items() if pid in self.used_photos}
        zones = {pid: [{k: z[k] for k in ("id", "name", "poly", "background") if k in z}
                       for z in self.photos[pid].get("zones", [])] for pid in sorted(self.used_photos)}   # порядок не зависит от PYTHONHASHSEED
        return {
            "public": {"bankVersion": bank.get("bankVersion", "?"),
                       "builtAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "variants": VARIANTS, "chapters": chapters, "plan": bank.get("plan", []), "tasks": self.tasks, "photos": public_photos,
                       "lectureChapters": lecture_chapters, "lectures": self.lectures},
            "answers": {"bankVersion": bank.get("bankVersion", "?"), "answers": self.answers, "zones": zones,
                        "errorCodes": self.error_codes, "oral": self.oral},
        }


# §26 капча «найди на фото»: что спрашиваем (kind зоны → как назвать студенту). Только понятные всем детали.
CAPTCHA_ASK = {
    "dimm": "слот оперативной памяти (DIMM)", "pcie16": "длинный слот PCIe x16", "cmos": "батарейку CMOS (круглую «таблетку»)",
    "atx24": "24-контактный разъём питания ATX", "socket": "процессорный сокет", "eps": "разъём питания процессора (4 или 8 контактов)",
    "sata_data": "разъём SATA", "btn_reset": "кнопку сброса RESET", "crystal": "кварцевый резонатор", "mcu": "микроконтроллер",
    "cpu_cooler": "кулер процессора", "psu": "блок питания", "usb_micro": "разъём micro-USB", "antenna": "антенну",
}
CAPTCHA_MAX = 400


def captcha_pool(photos: dict, used: set) -> dict:
    """Пары «фото × деталь» для вопроса капчи: только фото банка (уже в media/), зоны со статусом verified; пока
    проверенных (verified) нет — checked (так и пишется в tier). Верный ответ — любая зона этого вида на фото."""
    def entries(ok: set) -> list:
        out = []
        for pid in sorted(used):
            ph = photos.get(pid) or {}
            zs = ph.get("zones") or []
            for kind, ask in CAPTCHA_ASK.items():
                mine = [z for z in zs if z.get("kind") == kind and len(z.get("poly") or []) >= 3]
                if not mine or not any(z.get("status") in ok for z in mine):
                    continue
                boxes = [(max(x for x, _ in z["poly"]) - min(x for x, _ in z["poly"])) *
                         (max(y for _, y in z["poly"]) - min(y for _, y in z["poly"])) for z in mine]
                if max(boxes) < 0.004 or sum(boxes) > 0.5:   # слишком мелко, чтобы попасть, или пол-кадра
                    continue
                out.append({"id": f"{pid}:{kind}", "photo": pid, "ask": ask, "zones": [z["poly"] for z in mine]})
        return out
    ver = entries({"verified"})
    if ver:
        return {"tier": "verified", "items": ver[:CAPTCHA_MAX]}
    return {"tier": "checked", "items": entries({"checked", "verified"})[:CAPTCHA_MAX]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--content", default=str(ROOT / "content"))
    ap.add_argument("--out", default=str(ROOT / "dist" / "bank"))
    a = ap.parse_args(argv)
    b = Build(Path(a.content))
    res = b.run()
    for w in b.warnings:
        print(w)
    if b.few:
        print(f"внимание: мало экземпляров (< {MIN_INSTANCES_GOAL}, цель — 100 вариантов) у {len(b.few)} заданий из {len(b.tasks)}")
    if b.errors:
        print("\n".join(b.errors), file=sys.stderr)
        print(f"СБОРКА БАНКА ПРЕРВАНА: ошибок {len(b.errors)}", file=sys.stderr)
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    dump = lambda name, obj: (out / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    res["answers"]["captcha"] = captcha_pool(b.photos, b.used_photos)   # §26: вопрос по фото (только сервер и демо)
    dump("bank.public.json", res["public"])
    dump("bank.answers.json", res["answers"])
    demo = {**res["public"], "demo": True,
            "warning": "Демо-банк: ключи ответов лежат в браузере. Для аттестации не использовать.",
            "answers": res["answers"]["answers"], "zones": res["answers"]["zones"],
            "errorCodes": res["answers"]["errorCodes"], "oral": res["answers"]["oral"], "captcha": res["answers"]["captcha"]}
    # §26: веса итога и пороги оценки — один файл server/grading.json (сервер читает сам, демо — копия здесь)
    gfile = ROOT / "server" / "grading.json"
    if gfile.exists():
        try:
            demo["grading"] = {k: v for k, v in json.loads(gfile.read_text(encoding="utf-8")).items() if k != "about"}
        except ValueError:
            print("внимание: server/grading.json — не JSON, демо возьмёт веса по умолчанию")
    # раунд C: соответствие работ столбцам ведомости Excel (то же, что server/journal_map.json на сервере) — для демо
    jmap = ROOT / "server" / "journal_map.json"
    if jmap.exists():
        try:
            demo["journal"] = json.loads(jmap.read_text(encoding="utf-8"))
        except ValueError:
            print("внимание: server/journal_map.json — не JSON, демо возьмёт соответствие по умолчанию")
    dump("bank.demo.json", demo)
    (out / "media").mkdir(exist_ok=True)
    for pid in b.used_photos:
        f = b.photos[pid]["file"]
        shutil.copy2(Path(a.content) / "media" / f, out / "media" / f)
    for f in sorted(b.header_files):   # правка 30.12: вырезки шапок глав
        (out / "media" / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(a.content) / "media" / f, out / "media" / f)
    print(f"банк {res['public']['bankVersion']}: заданий {len(b.tasks)}, фото {len(b.used_photos)}, лекций {len(b.lectures)}, "
          f"предупреждений {len(b.warnings)} → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Отчёт о покрытии заданий фото: «задание → фото в пуле (verified/checked/draft) → цель 100».

Перезапускать после каждой партии фото (tools/add_photos.py) и после проверки разметки:
  python3 -I tools/photo_coverage.py [--content content] [--out ../research/finder/coverage.md]
Что считает (content/SCHEMA.md §11):
  • по каждому заданию с pool — сколько разных фото попадает в его pool при minStatus = verified / checked / draft
    (фото считается по лучшему статусу, при котором оно проходит отбор), сколько из них идёт в игру (≥ minStatus
    задания), плюс фото только у ручных экземпляров; до цели 100;
  • по базам — фото в базе, зон по статусам, цель базы из media/zone-kinds.json;
  • старые экземпляры (tests/fixtures/pool-legacy.json, снимок 23.12.2026): у каждого ли есть эквивалент
    среди ручных и развёрнутых из pool (то же фото и ответ);
  • §14.1 «без повторов фото»: хватит ли фото, чтобы студент прошёл работы P раз (1 + «Пройти заново», по умолчанию
    1 + config.RETAKES_DEFAULT = 4) и ни разу не увидел одно фото дважды. Показ фото = новый экземпляр задания:
    первый показ + возвраты после 3 ошибок (повтор после 1–2 ошибок — то же фото). На задание за P прохождений
    нужно P × (1 + R) фото, R — среднее число возвратов на задание (--returns, по умолчанию 0.3; --db — посчитать
    по настоящей БД сервера). Фото у студента общие на весь курс, поэтому считается и по базам: все задания
    базы + аттестация (её вопросы с фото — доля size из пула) против числа фото базы в игре.
  python3 -I tools/photo_coverage.py [--passes 4] [--returns 0.3] [--db var/ksik.db]
Только чтение content/ (и БД, если --db); пишет один markdown-файл.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import pool as poolmod  # noqa: E402

DEFAULT_OUT = ROOT.parent / "research" / "finder" / "coverage.md"
RETAKES_DEFAULT = 3        # = server/config.py RETAKES_DEFAULT (сколько раз можно «Пройти работу заново»)
RETURNS_DEFAULT = 0.3      # возвратов другим вариантом на задание (оценка: 3 ошибки подряд бывают редко)
LEGACY = ROOT / "tests" / "fixtures" / "pool-legacy.json"


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def pool_tasks(content: Path):
    """→ [(ключ «chapter-1/wo-1.3/t1», задание, ключи ответов задания)] для всех заданий с pool."""
    bank = load(content / "bank.json")
    out = []
    for ch_dir in bank.get("chapters", []):
        chp = content / ch_dir / "chapter.json"
        if not chp.is_file():
            continue
        ch = load(chp)
        files = list(ch.get("workOrders", [])) + [ch[k] for k in ("endless", "attestation") if ch.get(k)]
        for fn in files:
            p = content / ch_dir / fn
            if not p.is_file():
                continue
            doc = load(p)
            ap = p.with_name(fn.replace(".json", ".answers.json"))
            ans = load(ap).get("answers", {}) if ap.is_file() else {}
            for t in doc.get("tasks") or doc.get("items") or []:
                if "pool" in t:
                    out.append((f"{ch_dir}/{fn[:-5]}/{t['id']}", t, ans.get(t["id"], {})))
    return out


def task_photo_sets(content: Path, photos: dict) -> tuple[dict, dict]:
    """→ ({ключ «chapter-1/wo-1.3/t1»: фото в игре}, {«chapter-1/attestation»: (size, [ключи заданий пула])})."""
    bank = load(content / "bank.json")
    sets: dict[str, set] = {}
    exams: dict[str, tuple] = {}
    for ch_dir in bank.get("chapters", []):
        chp = content / ch_dir / "chapter.json"
        if not chp.is_file():
            continue
        ch = load(chp)
        files = list(ch.get("workOrders", [])) + [ch[k] for k in ("endless", "attestation") if ch.get(k)]
        for fn in files:
            pth = content / ch_dir / fn
            if not pth.is_file():
                continue
            doc = load(pth)
            items = doc.get("tasks") or doc.get("items") or []
            if fn == ch.get("attestation"):
                refs = [f"{ch_dir}/{it['ref']}" if "ref" in it else f"{ch_dir}/{fn[:-5]}/{it['id']}" for it in items]
                exams[f"{ch_dir}/{fn[:-5]}"] = (int(doc.get("size", 20)), refs)
            for t in items:
                if "id" not in t:
                    continue
                ph = {i["photo"] for i in t.get("instances") or [] if i.get("photo")}
                if "pool" in t:
                    st = poolmod.photo_status(t, photos)
                    mr = poolmod.rank(t["pool"].get("minStatus", "checked"))
                    ph |= {p for p, x in st.items() if poolmod.rank(x) >= mr}
                if ph:
                    sets[f"{ch_dir}/{fn[:-5]}/{t['id']}"] = ph
    return sets, exams


def returns_from_db(path: Path) -> float | None:
    """Среднее число возвратов другим вариантом на задание тренировки (по настоящей БД сервера), None — нет данных."""
    import sqlite3
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        r = con.execute("SELECT COUNT(*), SUM(is_return) FROM queue q JOIN run r ON r.id = q.run_id "
                        "WHERE r.mode = 'train'").fetchone()
    finally:
        con.close()
    n, ret = r[0] or 0, r[1] or 0
    first = n - ret
    return round(ret / first, 2) if first else None


def _pl(n: int) -> str:
    a, b = n % 100, n % 10
    return "прохождений" if 10 < a < 20 or b == 0 or b > 4 else ("прохождение" if b == 1 else "прохождения")


def retake_section(content: Path, photos: dict, passes: int, returns: float) -> tuple[list[str], dict]:
    """§14.1: хватит ли фото на P прохождений без повторов (по заданиям, работам и базам)."""
    sets, exams = task_photo_sets(content, photos)
    per_task = passes * (1 + returns)
    need_task = math.ceil(per_task)
    base_of = lambda ph: photos.get(ph, {}).get("base") or "—"  # noqa: E731
    lines = ["", f"## Без повторов фото: {passes} {_pl(passes)} "
             f"(1 + «Пройти заново» {passes - 1}), возвратов на задание R = {returns:g}", "",
             f"Показ фото = новый экземпляр задания (первый раз и возврат после 3 ошибок; повтор после 1–2 ошибок — то же фото). "
             f"Одному студенту на задание за {passes} {_pl(passes)} нужно {passes} × (1 + {returns:g}) ≈ **{need_task} фото**. "
             "Фото у студента общие на весь курс: если в двух заданиях одна база, они делят её фото. "
             "Не хватит — сервер выдаст наименее давно показанное фото и отметит «повтор фото» в карточке студента.", "",
             "### По работам", "",
             "| Работа | Заданий с фото | Показов за 1 прохождение | Нужно на все прохождения | Разных фото у работы | Хватит |",
             "|---|---|---|---|---|---|"]
    by_wo: dict[str, list] = {}
    for key in sets:
        parts = key.split("/")
        if parts[1].startswith("wo-"):
            by_wo.setdefault(f"{parts[0]}/{parts[1]}", []).append(key)
    summary = {"passes": passes, "returns": returns, "perTask": need_task, "workOrders": {}, "bases": {}, "tasksShort": []}
    for wo, keys in sorted(by_wo.items(), key=lambda kv: [int(x) if x.isdigit() else x for x in kv[0].replace("-", ".").split(".")[-2:]]):
        union = set().union(*(sets[k] for k in keys))
        one = len(keys) * (1 + returns)
        need = math.ceil(one * passes)
        ok = "✓" if len(union) >= need else f"не хватает {need - len(union)}"
        lines.append(f"| {wo.split('/')[1]} | {len(keys)} | {one:.1f} | {need} | {len(union)} | {ok} |")
        summary["workOrders"][wo] = {"tasks": len(keys), "need": need, "have": len(union)}
    short = sorted((k for k, v in sets.items() if len(v) < need_task), key=lambda k: len(sets[k]))
    summary["tasksShort"] = short
    lines += ["", f"### Задания, где фото меньше {need_task}", "",
              ", ".join(f"{k.split('/', 1)[1]} ({len(sets[k])})" for k in short) if short else "Нет — каждому заданию хватает."]
    # по базам: все задания базы × нужное на задание + аттестация
    need_base: dict[str, float] = {}
    have_base: dict[str, set] = {}
    for k, ph in sets.items():
        bases = {base_of(p) for p in ph}
        for bb in bases:
            have_base.setdefault(bb, set()).update(p for p in ph if base_of(p) == bb)
        if "/attestation/" in k or "/endless/" in k:
            continue
        share = 1 / len(bases)
        for bb in bases:
            need_base[bb] = need_base.get(bb, 0) + per_task * share
    exam_note = []
    for ex, (size, refs) in exams.items():
        photo_refs = [r for r in refs if r in sets]
        if not refs:
            continue
        q = size * len(photo_refs) / len(refs)
        exam_note.append(f"{ex}: в среднем {q:.1f} вопросов с фото из {size}")
        for r in photo_refs:
            bases = {base_of(p) for p in sets[r]}
            for bb in bases:
                need_base[bb] = need_base.get(bb, 0) + size / len(refs) / len(bases)
    lines += ["", "### По базам (на весь курс)", "",
              "| База | Нужно одному студенту | Фото базы в игре | Хватит |", "|---|---|---|---|"]
    for bb in sorted(set(need_base) | set(have_base)):
        need = math.ceil(need_base.get(bb, 0))
        have = len(have_base.get(bb, set()))
        lines.append(f"| {bb} | {need} | {have} | {'✓' if have >= need else f'не хватает {need - have}'} |")
        summary["bases"][bb] = {"need": need, "have": have}
    if exam_note:
        lines += ["", "Аттестация (одна попытка): " + "; ".join(exam_note) + "."]
    return lines, summary


def sig_key(row) -> str:
    return json.dumps(row, ensure_ascii=False, sort_keys=True)


def norm_sig(s) -> list:
    return [sorted(x) if isinstance(x, frozenset) else x for x in s]


def report(content: Path, passes: int = 1 + RETAKES_DEFAULT, returns: float = RETURNS_DEFAULT) -> tuple[str, dict]:
    photos = load(content / "media" / "photos.json")["photos"]
    kinds = load(content / "media" / "zone-kinds.json")["bases"]
    goal = poolmod.POOL_PHOTO_GOAL
    lines = [f"# Покрытие заданий фото (цель — {goal} разных фото на задание)",
             f"Сгенерировано tools/photo_coverage.py · {datetime.now().strftime('%d.%m.%Y %H:%M')} · "
             f"фото в реестре: {len(photos)}.", "",
             "«В игре» — фото, которые сейчас дают экземпляры (статус зон ≥ minStatus задания: draft не берём). "
             "verified/checked/draft — по лучшему статусу, при котором фото проходит отбор формулировок задания. "
             "«Только ручные» — фото ручных экземпляров, которых нет в pool (например, зоны черновые).", "",
             "| Задание | База | minStatus | verified | checked | draft | В игре | Только ручные | Всего фото | До цели | |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    summary = {}
    legacy_have: dict[str, set] = {}
    for key, task, ans in pool_tasks(content):
        st = poolmod.photo_status(task, photos)
        cnt = Counter(st.values())
        min_rank = poolmod.rank(task["pool"].get("minStatus", "checked"))
        in_game = {p for p, s in st.items() if poolmod.rank(s) >= min_rank}
        manual = {i.get("photo") for i in task.get("instances") or [] if i.get("photo")}
        only_manual = manual - in_game
        total = len(in_game | manual)
        bases = sorted({a.get("base") for a in poolmod.asks_of(task["pool"])})
        mark = "✓" if total >= goal else ""
        short = key.split("/", 1)[1]
        lines.append(f"| {short} | {', '.join(bases)} | {task['pool'].get('minStatus', 'checked')} | {cnt['verified']} | "
                     f"{cnt['checked']} | {cnt['draft']} | {len(in_game)} | {len(only_manual)} | {total} | "
                     f"{max(0, goal - total)} | {mark} |")
        summary[short] = {"verified": cnt["verified"], "checked": cnt["checked"], "draft": cnt["draft"],
                          "inGame": len(in_game), "onlyManual": len(only_manual), "total": total}
        sigs = {sig_key(norm_sig(poolmod.signature(task["engine"], i, ans.get(i["id"], {}))))
                for i in task.get("instances") or []}
        sigs |= {sig_key(norm_sig(poolmod.signature(task["engine"], i, a))) for i, a in poolmod.expand(key, task, photos, [])}
        legacy_have[key] = sigs
    lines += ["", "## Базы", "", "| База | Что | Фото | Зон draft | checked | verified | Цель базы | До цели |", "|---|---|---|---|---|---|---|---|"]
    for b, d in kinds.items():
        ph = [p for p in photos.values() if p.get("base") == b and max(p.get("width", 0), p.get("height", 0)) >= poolmod.POOL_MIN_SIDE]
        zs = Counter(z.get("status") for p in ph for z in p.get("zones", []) if not z.get("background"))
        lines.append(f"| {d['code']} ({b}) | {d['title']} | {len(ph)} | {zs['draft']} | {zs['checked']} | {zs['verified']} | "
                     f"{d['goal']} | {max(0, d['goal'] - len(ph))} |")
    if LEGACY.is_file():
        leg = load(LEGACY)["tasks"]
        lost = []
        n = 0
        for key, d in leg.items():
            have = legacy_have.get(key, set())
            for row in d["instances"]:
                n += 1
                if sig_key(row[1:]) not in have:
                    lost.append(f"{key.split('/', 1)[1]}#{row[0]}")
        lines += ["", "## Старые экземпляры (до pool, 23.12.2026)", "",
                  f"Всего {n}; есть эквивалент: {n - len(lost)}; пропали: {len(lost)}." +
                  (" Пропали (зона стала draft или фото убрано): " + ", ".join(lost[:60]) + (" …" if len(lost) > 60 else "") if lost else "")]
        summary["_legacyLost"] = lost
    rl, rs = retake_section(content, photos, passes, returns)
    lines += rl
    summary["_retake"] = rs
    lines += ["", "Добавить партию: `python3 -I tools/add_photos.py <папка> <партия.json>` (формат — research/finder/batch-format.md), "
              "затем `npm run build:bank` и этот отчёт."]
    return "\n".join(lines) + "\n", summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--content", default=str(ROOT / "content"))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--passes", type=int, default=1 + RETAKES_DEFAULT, help="прохождений работы (1 + «Пройти заново»)")
    ap.add_argument("--returns", type=float, default=None, help="возвратов на задание (по умолчанию 0.3 или из --db)")
    ap.add_argument("--db", default=None, help="БД сервера (только чтение) — посчитать возвраты по настоящим прохождениям")
    a = ap.parse_args(argv)
    returns = a.returns
    if returns is None and a.db:
        returns = returns_from_db(Path(a.db))
    text, _ = report(Path(a.content), max(1, a.passes), RETURNS_DEFAULT if returns is None else max(0.0, returns))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"→ {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

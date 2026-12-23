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
    среди ручных и развёрнутых из pool (то же фото и ответ).
Только чтение content/; пишет один markdown-файл.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import pool as poolmod  # noqa: E402

DEFAULT_OUT = ROOT.parent / "research" / "finder" / "coverage.md"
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


def sig_key(row) -> str:
    return json.dumps(row, ensure_ascii=False, sort_keys=True)


def norm_sig(s) -> list:
    return [sorted(x) if isinstance(x, frozenset) else x for x in s]


def report(content: Path) -> tuple[str, dict]:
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
    lines += ["", "Добавить партию: `python3 -I tools/add_photos.py <папка> <партия.json>` (формат — research/finder/batch-format.md), "
              "затем `npm run build:bank` и этот отчёт."]
    return "\n".join(lines) + "\n", summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--content", default=str(ROOT / "content"))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args(argv)
    text, _ = report(Path(a.content))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"→ {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

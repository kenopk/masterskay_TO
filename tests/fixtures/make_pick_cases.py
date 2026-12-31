#!/usr/bin/env python3
"""Общие случаи выбора заданий прохождения (CONTRACT §27): server/pick.py ↔ web/src/core/pick.ts.
Запуск: python3 -I tests/fixtures/make_pick_cases.py  → tests/fixtures/pick-cases.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from server import pick  # noqa: E402

ENG = ["find", "choice", "match", "order", "input", "pinout", "series", "uart", "wire", "scope"]


def work(n_tasks: int, n_mand: int, topics: int, salt: int) -> tuple[list[str], dict]:
    keys, meta = [], {}
    for i in range(n_tasks):
        k = f"ch1/wo-x{salt}/t{i + 1}"
        keys.append(k)
        mand = i >= n_tasks - n_mand
        eng = "choice" if mand else ENG[(i * 7 + salt) % len(ENG)]
        meta[k] = {"mandatory": mand, "engine": eng, "type": f"T{(i % 5) + 1}",
                   "lecture": {"label": f"Лекция 1.{salt}, п. {(i * 3) % topics + 1}"} if i % 9 else None}
    return keys, meta


def main() -> None:
    cases = []
    specs = [
        ("меньше perRun — все", 40, 5, 6, 1, 100, "", set(), set()),
        ("281 / 36 обязательных", 281, 36, 20, 2, 100, "pick|7|wo-1.9|1|0", set(), set()),
        ("340 / 25 обязательных", 340, 25, 25, 3, 100, "pick|7|wo-1.10|1|0", set(), set()),
        ("169 / 22, второе прохождение", 169, 22, 18, 4, 100, "pick|7|wo-1.11|2|0", "first40", set()),
        ("фото видены у части", 200, 10, 12, 5, 100, "pick|9|wo-5|1|0", set(), "every3"),
        ("perRun 30", 120, 4, 8, 6, 30, "pick|1|wo-6|1|1", "every5", "every7"),
    ]
    for title, nt, nm, tp, salt, n, seed, seen, stale in specs:
        keys, meta = work(nt, nm, tp, salt)
        if seen == "first40":
            seen = set(keys[:40])
        elif seen == "every5":
            seen = set(keys[::5])
        if stale == "every3":
            stale = set(keys[::3])
        elif stale == "every7":
            stale = set(keys[::7])
        out = pick.pick(keys, meta, n, seed, set(seen), set(stale))
        cases.append({"title": title, "keys": keys, "meta": meta, "n": n, "seed": seed, "seen": sorted(seen),
                      "stale": sorted(stale), "expect": out, "summary": pick.summary(out, meta)})
    (ROOT / "tests/fixtures/pick-cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for c in cases:
        print(c["title"], c["summary"])


if __name__ == "__main__":
    main()

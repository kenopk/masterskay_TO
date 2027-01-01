#!/usr/bin/env python3
"""Общие случаи выдачи по корзинам (CONTRACT §29): server/pick.py ↔ web/src/core/pick.ts.
Решение заказчика 01.01.2027 для 1.1: 30 устно, 30 кристаллы процессора и видеокарты, 20 кристаллы чипа МК,
20 фото МК (найти на снимке или в даташите) — итого 100.
Запуск: python3 -I tests/fixtures/make_bucket_cases.py  → tests/fixtures/bucket-cases.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from server import pick  # noqa: E402

B11 = {"oral": 30, "die-cpu-gpu": 30, "die-mcu": 20, "mcu-photo": 20}
ENG = {"oral": ["choice", "input"], "die-cpu-gpu": ["find", "series", "find", "choice"],
       "die-mcu": ["find", "series", "find"], "mcu-photo": ["find", "find", "pinpick", "input"]}


def work(sizes: dict[str, int], salt: int, mand: dict[str, int] | None = None,
         engines: dict[str, list[str]] | None = None) -> tuple[list[str], dict]:
    keys, meta = [], {}
    eng = engines or ENG
    i = 0
    for b, cnt in sizes.items():
        for j in range(cnt):
            i += 1
            k = f"ch1/wo-b{salt}/{b.replace('-', '')}{j + 1}"
            keys.append(k)
            m = j < (mand or {}).get(b, 0)
            meta[k] = {"mandatory": m, "engine": "choice" if m else eng[b][(j * 5 + salt) % len(eng[b])], "bucket": b,
                       "type": f"T{(i % 5) + 1}", "lecture": {"label": f"Лекция 1.1, п. {(i * 7) % 23 + 1}"} if i % 6 else None}
    # перемешать порядок базы (в работе корзины не подряд)
    keys.sort(key=lambda k: pick.H(f"base|{salt}|{k}"))
    return keys, meta


def main() -> None:
    specs = [
        ("1.1: 30/30/20/20, заданий хватает", dict(oral=45, **{"die-cpu-gpu": 45, "die-mcu": 35, "mcu-photo": 35}), 1, None,
         "pick|7|wo-1.9|1|0", "", "", [], None),
        ("второе прохождение: 60 видены, у части все фото видены", dict(oral=40, **{"die-cpu-gpu": 40, "die-mcu": 30, "mcu-photo": 30}), 2,
         None, "pick|7|wo-1.9|2|0", "first60", "every4", [], None),
        ("нехватка: кристаллов МК 12 из 20 — добор из интерактивных корзин", dict(oral=40, **{"die-cpu-gpu": 45, "die-mcu": 12, "mcu-photo": 30}),
         3, None, "pick|8|wo-1.9|1|0", "", "", [], None),
        ("нехватка устных 20 из 30, текстовых в других корзинах нет — добор любым", dict(oral=20, **{"die-cpu-gpu": 45, "die-mcu": 30, "mcu-photo": 30}),
         4, None, "pick|9|wo-1.9|1|0", "", "", [],
         {"oral": ["choice", "input"], "die-cpu-gpu": ["find"], "die-mcu": ["series"], "mcu-photo": ["find", "pinpick"]}),
        ("перевод: отвечены 40 устных и 5 кристаллов — лишнее снимается с других корзин", dict(oral=50, **{"die-cpu-gpu": 45, "die-mcu": 30, "mcu-photo": 30}),
         5, None, "pick|7|wo-1.9|1|0", "", "", "oral40+cpu5", None),
        ("обязательные внутри своей корзины", dict(oral=40, **{"die-cpu-gpu": 40, "die-mcu": 25, "mcu-photo": 25}), 6, {"oral": 3, "die-mcu": 1},
         "pick|3|wo-1.9|1|1", "", "", [], None),
        ("устные: больше «соедини» без фото, но тип задан text; нехватка — добор текстовыми", dict(oral=24, **{"die-cpu-gpu": 45, "die-mcu": 30, "mcu-photo": 30}),
         7, None, "pick|4|wo-1.9|1|0", "", "", [],
         {"oral": ["match", "order", "choice"], "die-cpu-gpu": ["find", "choice"], "die-mcu": ["find", "input"], "mcu-photo": ["find"]}),
    ]
    KINDS = {"устные: больше": {"oral": "text"}}
    cases = []
    for title, sizes, salt, mand, seed, seen, stale, keep, engines in specs:
        keys, meta = work(sizes, salt, mand, engines)
        seen = set(keys[:60]) if seen == "first60" else set()
        stale = set(keys[::4]) if stale == "every4" else set()
        if keep == "oral40+cpu5":
            keep = [k for k in keys if meta[k]["bucket"] == "oral"][:40] + [k for k in keys if meta[k]["bucket"] == "die-cpu-gpu"][:5]
            keep = [k for k in keys if k in set(keep)]
        info: dict = {}
        kinds = next((v for t, v in KINDS.items() if title.startswith(t)), None)
        out = pick.pick(keys, meta, 100, seed, set(seen), set(stale), keep=keep, buckets=B11, info=info, kinds=kinds)
        mixed = pick.mix(out, meta, seed, head=keep)
        old = pick.pick(keys, meta, 100, seed)   # как выдавалось до §29 (70/30)
        checks = [
            {"what": "выдано по корзинам", "run": mixed, "touched": keep, "expect": pick.off_buckets(mixed, keys, meta, 100, B11, set(keep))},
            {"what": "выдано по 70/30 (до §29), ничего не начато", "run": old, "touched": [],
             "expect": pick.off_buckets(old, keys, meta, 100, B11, set())},
            {"what": "выдано по 70/30, все начаты", "run": old, "touched": old,
             "expect": pick.off_buckets(old, keys, meta, 100, B11, set(old))},
        ]
        cases.append({"title": title, "keys": keys, "meta": meta, "n": 100, "seed": seed, "buckets": B11, "kinds": kinds,
                      "seen": sorted(seen), "stale": sorted(stale), "keep": keep, "expect": out, "mixed": mixed,
                      "info": info, "caps": pick.bucket_caps(keys, meta, 100, B11), "off": checks})
    (ROOT / "tests/fixtures/bucket-cases.json").write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for c in cases:
        print(c["title"], c["info"], [x["expect"] for x in c["off"]], "longest", pick.longest_run(c["mixed"], c["meta"]))


if __name__ == "__main__":
    main()

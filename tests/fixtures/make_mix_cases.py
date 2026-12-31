#!/usr/bin/env python3
"""Общие случаи порядка прохождения «вперемешку» и перевода начатого прохождения на 100 (CONTRACT §28):
server/pick.py (pick с keep, mix) ↔ web/src/core/pick.ts (pickTasks с keep, mixOrder).
Берёт работы из pick-cases.json. Запуск: python3 -I tests/fixtures/make_mix_cases.py → tests/fixtures/mix-cases.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from server import pick  # noqa: E402

FX = Path(__file__).resolve().parent


def main() -> None:
    base = json.loads((FX / "pick-cases.json").read_text(encoding="utf-8"))
    out = []
    for c in base:
        for seed in (c["seed"], c["seed"] + "|b"):
            keep: list[str] = []
            if c["title"].startswith("281"):
                # начатое прохождение «как до §27»: отвечены задания 3, 10, 40, 41 и обязательное (в порядке базы)
                keep = [c["keys"][i] for i in (2, 9, 39, 40, 270)]
            chosen = pick.pick(c["keys"], c["meta"], c["n"], seed, set(c["seen"]), set(c["stale"]), keep=keep or None)
            order = pick.mix(chosen, c["meta"], seed, head=keep or None) if len(c["keys"]) > c["n"] else chosen
            out.append({"title": f"{c['title']} · {seed}" + (" · keep" if keep else ""), "keys": c["keys"], "meta": c["meta"],
                        "n": c["n"], "seed": seed, "seen": c["seen"], "stale": c["stale"], "keep": keep, "expect": order})
    (FX / "mix-cases.json").write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"mix-cases.json: {len(out)} случаев")


if __name__ == "__main__":
    main()

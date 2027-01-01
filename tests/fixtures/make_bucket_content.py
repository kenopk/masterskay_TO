#!/usr/bin/env python3
"""Мини-content с корзинами (CONTRACT §29) для тестов сервера и демо: фикстура + wo-1.4 из test_mandatory
(q1–q4 обычные, m1–m2 обязательные), tasksPerRun = 4, корзины x = 2 (q1, q2, m1) и y = 2 (q3, q4, m2).
Запуск: python3 tests/fixtures/make_bucket_content.py <папка>  → <папка>/content (из корня app)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.server.test_mandatory import mand_content  # noqa: E402

BUCKETS = {"x": 2, "y": 2}
OF = {"q1": "x", "q2": "x", "m1": "x", "q3": "y", "q4": "y", "m2": "y"}


def bucket_content(tmp: Path, buckets: dict | None = None, of: dict | None = None) -> Path:
    content = mand_content(tmp)
    bj = json.loads((content / "bank.json").read_text(encoding="utf-8"))
    bj["tasksPerRun"] = 4
    (content / "bank.json").write_text(json.dumps(bj, ensure_ascii=False), encoding="utf-8")
    p = content / "chapter-1" / "wo-1.4.json"
    wo = json.loads(p.read_text(encoding="utf-8"))
    wo["buckets"] = buckets if buckets is not None else BUCKETS
    wo["bucketTitles"] = {"x": "Корзина X", "y": "Корзина Y"}
    of = of if of is not None else OF
    for t in wo["tasks"]:
        if of.get(t["id"]):
            t["bucket"] = of[t["id"]]
    p.write_text(json.dumps(wo, ensure_ascii=False), encoding="utf-8")
    return content


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    print(bucket_content(out))

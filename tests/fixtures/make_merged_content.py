#!/usr/bin/env python3
"""Мини-банк «после слияния работ» для тестов миграции (правка 30.12, CONTRACT §23.1).

Берёт замороженный tests/fixtures/content и делает то же, что МЕТОДИСТ сделал с главой 1:
работа wo-1.3 вливается в wo-1.2 (задания wo-1.3/t → wo-1.2/w3-t), ссылки аттестации/устной защиты — на новые ключи,
moved.json — карта переноса; по желанию — headerPhoto главы (вырезка media/headers/ch1-test.png).
Пишет во временную папку (вызывающий её удаляет). Запуск: python3 -I tests/fixtures/make_merged_content.py OUT [--header]
"""
from __future__ import annotations

import json
import shutil
import struct
import sys
import zlib
from pathlib import Path

SRC = Path(__file__).resolve().parent / "content"
MERGE_ID = "test-merge-1"


def tiny_png(path: Path, w: int = 4, h: int = 12) -> None:
    """Прозрачная PNG-заглушка без Pillow (сборке нужен только файл)."""
    raw = b"".join(b"\x00" + b"\x80\x80\x80\xff" * w for _ in range(h))
    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def make(out: Path, header: bool = False, moved: dict | None = None) -> Path:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SRC, out)
    ch = out / "chapter-1"
    load = lambda p: json.loads((ch / p).read_text(encoding="utf-8"))
    dump = lambda p, o: (ch / p).write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    w2, a2 = load("wo-1.2.json"), load("wo-1.2.answers.json")
    w3, a3 = load("wo-1.3.json"), load("wo-1.3.answers.json")
    tasks = {}
    for t in w3["tasks"]:
        nid = f"w3-{t['id']}"
        w2["tasks"].append({**t, "id": nid})
        a2["answers"][nid] = a3["answers"][t["id"]]
        tasks[f"wo-1.3/{t['id']}"] = f"wo-1.2/{nid}"
    dump("wo-1.2.json", w2)
    dump("wo-1.2.answers.json", a2)
    (ch / "wo-1.3.json").unlink()
    (ch / "wo-1.3.answers.json").unlink()
    c = load("chapter.json")
    c["workOrders"] = ["wo-1.1.json", "wo-1.2.json"]
    if header:
        tiny_png(out / "media" / "headers" / "ch1-test.png")
        c["headerPhoto"] = {"photo": None, "src": "content/media/headers/ch1-test.png", "caption": "Тестовая плата",
                            "author": "Тест Тестов", "license": "CC0 1.0",
                            "licenseUrl": "https://creativecommons.org/publicdomain/zero/1.0/",
                            "sourceUrl": "https://commons.wikimedia.org/wiki/File:Test.png",
                            "fit": {"x": 0.2, "y": -0.05, "h": 1.1, "rotate": -8, "band": [28, 0, 44, 50]}}
    dump("chapter.json", c)
    for f in ("attestation.json", "endless.json"):
        p = load(f)
        for it in p.get("items", []):
            if it.get("ref") in tasks:
                it["ref"] = tasks[it["ref"]]
        dump(f, p)
    oral = load("oral.json")
    for q in oral.get("questions", []):
        k = (q.get("task") or "").removeprefix("ch1/")
        if k in tasks:
            q["task"] = f"ch1/{tasks[k]}"
    dump("oral.json", oral)
    dump("moved.json", moved if moved is not None else {
        "id": MERGE_ID, "workOrders": {"wo-1.3": "wo-1.2"}, "tasks": tasks,
        "old": {"wo-1.3": {"no": "1.3", "title": w3["title"]}}})
    b = json.loads((out / "bank.json").read_text(encoding="utf-8"))
    b["bankVersion"] = "test-mini-merged"
    (out / "bank.json").write_text(json.dumps(b, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    make(Path(sys.argv[1]), header="--header" in sys.argv)

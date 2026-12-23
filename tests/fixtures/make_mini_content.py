#!/usr/bin/env python3
"""Замороженный мини-банк для тестов сервера: tests/fixtures/content/ (из content/ на дату снимка).

Зачем: банк в content/ растёт (МЕТОДИСТ, ИСКАТЕЛЬ), а тесты сервера проверяют логику на известных заданиях
(find single/all с зоной SATA, label, diag с осмотром, uart, choice/input/match, аттестация).
Сборку живого content/ проверяет tests/server/test_bank.py. Фото — заглушки (сборке нужен только файл).
Пересоздать: python3 -I tests/fixtures/make_mini_content.py [content] — потом прогнать тесты.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "content"
OUT = Path(__file__).resolve().parent / "content"
# наряд → [(id задания, [id экземпляров] или None = все)]
KEEP = {"wo-1.1": [("t1", 1)], "wo-1.2": [("t1", 1), ("t2", None)], "wo-1.3": [("t1", 1), ("t2", 1)]}
ENDLESS = ["q1", "q2", "q3", "q4", "q5", "q6", "q7"]
ATTEST = ["wo-1.3/t2", "wo-1.2/t2", "a1", "a2"]


def load(p):
    return json.loads((SRC / p).read_text(encoding="utf-8"))


def dump(p, obj):
    f = OUT / p
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def trim(task, ans, n):
    if "generator" in task:
        task = {**task, "generator": {**task["generator"], "chars": "AB0"}}
        return task, ans
    inst = task.get("instances", [])[:n] if n else task.get("instances", [])
    ids = {i["id"] for i in inst}
    # pool (общие базы фото) в мини-банк не берём: он заморожен на ручных экземплярах
    return {**{k: v for k, v in task.items() if k != "pool"}, "instances": inst}, {k: v for k, v in ans.items() if k in ids}


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    bank = load("bank.json")
    dump("bank.json", {**bank, "bankVersion": "test-mini", "chapters": ["chapter-1"]})
    ch = load("chapter-1/chapter.json")
    dump("chapter-1/chapter.json", {**ch, "workOrders": [f"{w}.json" for w in KEEP]})
    photos = set()
    for wo, keep in KEEP.items():
        d, a = load(f"chapter-1/{wo}.json"), load(f"chapter-1/{wo}.answers.json")
        tasks, answers = [], {}
        for tid, n in keep:
            t = next(x for x in d["tasks"] if x["id"] == tid)
            t, ans = trim(t, a["answers"][tid], n) if isinstance(a["answers"][tid], dict) else (t, a["answers"][tid])
            tasks.append(t)
            answers[tid] = ans
            photos |= {i.get("photo") for i in t.get("instances", []) if i.get("photo")}
        dump(f"chapter-1/{wo}.json", {**d, "tasks": tasks})
        dump(f"chapter-1/{wo}.answers.json", {**a, "answers": answers})
    for pool, keep in (("endless", ENDLESS), ("attestation", ATTEST)):
        d, a = load(f"chapter-1/{pool}.json"), load(f"chapter-1/{pool}.answers.json")
        items = [x for x in d["items"] if (x.get("id") or x.get("ref")) in keep]
        items = [trim(x, a["answers"].get(x.get("id"), {}), 1)[0] if "id" in x else x for x in items]
        dump(f"chapter-1/{pool}.json", {**d, "items": items})
        dump(f"chapter-1/{pool}.answers.json", {**a, "answers": {
            x["id"]: trim(x, a["answers"][x["id"]], 1)[1] for x in d["items"] if x.get("id") in keep}})
    kept = {f"ch1/{wo}/{t}" for wo, keep in KEEP.items() for t, _ in keep}
    if (SRC / "chapter-1" / "errors.json").is_file():
        dump("chapter-1/errors.json", load("chapter-1/errors.json"))
    if (SRC / "chapter-1" / "oral.json").is_file():
        o = load("chapter-1/oral.json")
        dump("chapter-1/oral.json", {**o, "questions": [q for q in o["questions"] if q.get("task") in kept]})
    ph = load("media/photos.json")
    dump("media/photos.json", {**ph, "photos": {k: v for k, v in ph["photos"].items() if k in photos}})
    for k in photos:
        (OUT / "media" / ph["photos"][k]["file"]).write_bytes(b"\xff\xd8\xff\xd9")  # JPEG SOI+EOI: заглушка
    print(f"мини-банк: {OUT} · фото {sorted(photos)}")


if __name__ == "__main__":
    main()

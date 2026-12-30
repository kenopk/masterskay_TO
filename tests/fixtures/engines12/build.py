"""Копия content/ + работа wo-1.12 с демо-заданиями движков 1.2 (tasks.json, answers.json) → банк во временной папке.

Только для тестов и скриншотов (в content/ ничего не пишется). Пример:
  python3 -I tests/fixtures/engines12/build.py --content content --out /tmp/ksik-e12   # банк в /tmp/ksik-e12/bank
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
WO_ID = "wo-1.12"


def make_content(src: Path, dst: Path, section: str = "1.2") -> Path:
    # фото (сотни МБ) не копируются — ссылка на папку, сборка банка только читает их
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("photos", "media"), dirs_exist_ok=True)
    for big in ("photos", "media"):
        if (src / big).exists() and not (dst / big).exists():
            (dst / big).symlink_to((src / big).resolve())
    tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    answers = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))["answers"]
    wo = {"id": WO_ID, "section": section, "no": "1.12", "title": "Интерфейсы МК: движки 1.2 (демо)",
          "client": "Лаборатория схемотехники", "request": "Проверить подключение датчиков, подтяжки, уровни и сигналы.", "tasks": tasks}
    ch1 = dst / "chapter-1"
    (ch1 / f"{WO_ID}.json").write_text(json.dumps(wo, ensure_ascii=False), encoding="utf-8")
    (ch1 / f"{WO_ID}.answers.json").write_text(json.dumps({"for": WO_ID, "answers": answers}, ensure_ascii=False), encoding="utf-8")
    ch = json.loads((ch1 / "chapter.json").read_text(encoding="utf-8"))
    if f"{WO_ID}.json" not in ch["workOrders"]:
        ch["workOrders"].insert(0, f"{WO_ID}.json")
    (ch1 / "chapter.json").write_text(json.dumps(ch, ensure_ascii=False), encoding="utf-8")
    return dst


def build(src: Path, tmp: Path) -> Path:
    from tools.build_bank import main as build_main
    content = make_content(src, tmp / "content")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = build_main(["--content", str(content), "--out", str(tmp / "bank")])
    if code != 0:
        raise SystemExit(out.getvalue()[-4000:])
    return tmp / "bank"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--content", default=str(ROOT / "content"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    print(build(Path(a.content), Path(a.out)))

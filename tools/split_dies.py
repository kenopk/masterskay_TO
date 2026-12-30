#!/usr/bin/env python3
"""Деление «Что на кристалле» (раунд B, 30.12.2026, ПРОГРАММИСТ-1; решение МЕТОДИСТА на доске [06:40 30.12]).

Задания работы wo-1.1 на общей базе кристаллов (pool / series с base "die") переезжают в две работы:
* копия `cpu-<id>` → wo-1.9 (работа 1.1 «Системный блок изнутри», тема СДО 1.1 — ПК и процессор): pool/series `types: ["cpu"]`;
* копия `chip-<id>` → wo-1.10 (работа 1.2 «Плата МК…», тема СДО 1.2): pool/series `skipTypes: ["cpu"]` (МК, память, логика,
  аналог, RF, ПЛИС и прочие);
из wo-1.1 оригинал уходит (перенос, не удаление). Ссылки `ch1/wo-1.1/<id>` в attestation / oral / endless заменяются на
`ch1/wo-1.10/chip-<id>`. Ручные экземпляры копируются целиком — сборка банка сама отбросит фото другого типа (attrs.type).

Идемпотентно: копии пересоздаются из оригинала, если он снова появился в wo-1.1 (генератор МЕТОДИСТА / add_lab_tasks).
Порядок запуска: … add_lab_tasks → round4 → round5 → round6 (МЕТОДИСТ) → split_dies → build_bank. Только stdlib.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CH1 = ROOT / "content" / "chapter-1"
SRC = "wo-1.1"
TARGETS = {"cpu": ("wo-1.9", {"types": ["cpu"]}), "chip": ("wo-1.10", {"skipTypes": ["cpu"]})}
REF_TARGET = "chip"          # куда ведут ссылки аттестации/устной защиты/бесконечного теста
REF_FILES = ("attestation.json", "oral.json", "endless.json")


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def save(p: Path, d) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def is_die(t: dict) -> bool:
    for f in ("pool", "series"):
        spec = t.get(f)
        if isinstance(spec, dict) and (spec.get("base") == "die" or any(a.get("base") == "die" for a in spec.get("asks") or [])):
            return True
    return False


def with_filter(t: dict, prefix: str, flt: dict) -> dict:
    c = copy.deepcopy(t)
    c["id"] = f"{prefix}-{t['id']}"
    for f in ("pool", "series"):
        if isinstance(c.get(f), dict):
            c[f].pop("types", None)
            c[f].pop("skipTypes", None)
            c[f].update(copy.deepcopy(flt))
    c.pop("no", None)
    return c


def remap(obj, mp: dict):
    if isinstance(obj, str):
        return mp.get(obj, obj)
    if isinstance(obj, list):
        return [remap(x, mp) for x in obj]
    if isinstance(obj, dict):
        return {k: remap(v, mp) for k, v in obj.items()}
    return obj


def main() -> int:
    src_p, src_a = CH1 / f"{SRC}.json", CH1 / f"{SRC}.answers.json"
    src, src_ans = load(src_p), load(src_a)
    moving = [t for t in src["tasks"] if is_die(t)]
    if not moving:
        print("split_dies: в wo-1.1 нет заданий на базе die — уже поделено")
        return 0
    report = []
    for prefix, (wo, flt) in TARGETS.items():
        p, pa = CH1 / f"{wo}.json", CH1 / f"{wo}.answers.json"
        pub, ans = load(p), load(pa)
        tasks = pub["tasks"]
        for t in moving:
            if prefix == "cpu" and (t.get("pool") or {}).get("compare"):
                # «сравни два кристалла»: среди 16 кристаллов процессоров нет пары «есть блок / нет блока» — только в 1.2
                continue
            c = with_filter(t, prefix, flt)
            old = next((x for x in tasks if x["id"] == c["id"]), None)
            if old:
                tasks[tasks.index(old)] = c
            else:   # перед блоком обязательных вопросов (он всегда в конце работы, §19.1)
                at = next((k for k, x in enumerate(tasks) if x.get("mandatory")), len(tasks))
                tasks.insert(at, c)
            if t["id"] in src_ans.get("answers", {}):
                ans.setdefault("answers", {})[c["id"]] = copy.deepcopy(src_ans["answers"][t["id"]])
            else:
                ans.get("answers", {}).pop(c["id"], None)
            report.append(f"{wo}/{c['id']}")
        for k, x in enumerate(tasks, 1):
            x["no"] = k
        save(p, pub)
        save(pa, ans)
    ids = {t["id"] for t in moving}
    src["tasks"] = [t for t in src["tasks"] if t["id"] not in ids]
    for n, t in enumerate(src["tasks"], 1):
        t["no"] = n
    for i in ids:
        src_ans.get("answers", {}).pop(i, None)
    save(src_p, src)
    save(src_a, src_ans)
    to_wo = TARGETS[REF_TARGET][0]
    mp = {f"ch1/{SRC}/{i}": f"ch1/{to_wo}/{REF_TARGET}-{i}" for i in ids}
    mp.update({f"{SRC}/{i}": f"{to_wo}/{REF_TARGET}-{i}" for i in ids})      # attestation/endless — без «ch1/»
    for f in REF_FILES:
        p = CH1 / f
        if p.exists():
            d = load(p)
            nd = remap(d, mp)
            if nd != d:
                save(p, nd)
                report.append(f"ссылки → {to_wo}: {f}")
        pa = p.with_name(p.stem + ".answers.json")
        if pa.exists():
            d = load(pa)
            nd = remap(d, mp)
            if nd != d:
                save(pa, nd)
    print("split_dies: перенесено из wo-1.1:", ", ".join(sorted(ids)))
    print("  " + "\n  ".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())

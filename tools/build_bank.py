#!/usr/bin/env python3
"""Сборка банка заданий: content/ → dist/bank/.

Выход (формат — CONTRACT.md §6, content/SCHEMA.md §5):
  dist/bank/bank.public.json   — то, что можно отдать браузеру (без ответов и без зон find)
  dist/bank/bank.answers.json  — ключи ответов + зоны фото (только сервер)
  dist/bank/bank.demo.json     — public + answers + demo:true (только для демо на Pages)
  dist/bank/media/*            — фото

Что делает: проверяет ссылки (фото, зоны, варианты ответов, ключ на каждый экземпляр),
разворачивает генераторы в экземпляры, перемешивает варианты ответа и заменяет их id на
непрозрачные, строит таблицу «вариант 1..100 → экземпляр». Только стандартная библиотека.
Запуск: python3 -I tools/build_bank.py [--content content] [--out dist/bank]
Код возврата 1 — есть ошибки (печатаются), предупреждения сборку не останавливают.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VARIANTS = 100
MIN_INSTANCES_GOAL = 25
ENGINES_BY_TYPE = {
    "T01": {"find"}, "T02": {"find"}, "T03": {"label"}, "T04": {"match", "choice"},
    "T05": {"match", "choice"}, "T06": {"uart"}, "T08": {"diag"}, "T11": {"input"},
    "T17": {"input"}, "Q": {"choice", "match", "input"},
}


def H(s: str) -> int:
    """CONTRACT §6.1: первые 4 байта SHA-256 (UTF-8), big-endian."""
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:4], "big")


def opaque(prefix: str, *parts: str) -> str:
    return prefix + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:6]


class Build:
    def __init__(self, content: Path):
        self.content = content
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.tasks: dict[str, dict] = {}
        self.answers: dict[str, list] = {}
        self.used_photos: set[str] = set()
        self.few: list[str] = []  # задания, где экземпляров меньше цели
        self.error_codes: dict[str, dict] = {}  # chapter-N/errors.json (МЕТОДИСТ): код → {what, takt{1,2,3}, lecture}
        self.oral: dict[str, dict] = {}         # chapter-N/oral.json: глава → {pick, questions[{id, task, text}]}

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"ОШИБКА {where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"внимание {where}: {msg}")

    def load(self, rel: str | Path) -> dict:
        p = self.content / rel
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.err(str(rel), "файл не найден")
        except json.JSONDecodeError as e:
            self.err(str(rel), f"неверный JSON: {e}")
        return {}

    # ---------- компиляция одного задания ----------
    def compile_task(self, key: str, task: dict, ans_for_task, where: str) -> None:
        for f in ("id", "no", "type", "engine", "level", "pk", "title"):
            if f not in task:
                self.err(where, f"нет поля {f}")
                return
        engine, ttype = task["engine"], task["type"]
        if engine not in ENGINES_BY_TYPE.get(ttype, set()):
            self.err(where, f"тип {ttype} не допускает движок {engine}")
        if "generator" in task:
            src_instances, src_answers = self.expand_generator(task["generator"], where)
        else:
            src_instances = task.get("instances") or []
            if not src_instances:
                self.err(where, "нет instances и generator")
                return
            if not isinstance(ans_for_task, dict):
                self.err(where, "нет ключей ответов (файл *.answers.json)")
                return
            src_answers = []
            seen = set()
            for inst in src_instances:
                iid = inst.get("id")
                if iid in seen:
                    self.err(where, f"повтор id экземпляра {iid}")
                seen.add(iid)
                if iid not in ans_for_task:
                    self.err(where, f"нет ключа для экземпляра {iid}")
                    src_answers.append({})
                else:
                    src_answers.append(ans_for_task[iid])
        pub_instances, priv_answers = [], []
        for inst, ans in zip(src_instances, src_answers):
            w = f"{where}#{inst.get('id')}"
            pub, priv = self.compile_instance(key, engine, inst, copy.deepcopy(ans), w)
            pub_instances.append(pub)
            priv_answers.append(priv)
        n = len(pub_instances)
        if n < MIN_INSTANCES_GOAL:
            self.few.append(key)
        if task.get("draft"):
            self.warn(where, f"черновик: {task['draft']}")
        if task.get("verify"):
            self.warn(where, f"факт на проверку: {task.get('verifyNote', '')}")
        self.tasks[key] = {
            "key": key, "no": task["no"], "type": ttype, "engine": engine, "level": task["level"],
            "pk": task["pk"], "title": task["title"], "sub": task.get("sub"),
            "lecture": task.get("lecture"), "draft": bool(task.get("draft")), "verify": bool(task.get("verify")),
            "instances": pub_instances,
            "variantMap": [H(f"instance|{key}|{v}") % n for v in range(1, VARIANTS + 1)],
        }
        self.answers[key] = priv_answers

    def expand_generator(self, gen: dict, where: str):
        if gen.get("kind") != "uart-byte":
            self.err(where, f"неизвестный генератор {gen.get('kind')}")
            return [], []
        insts, answers = [], []
        for ch in gen.get("chars", "A"):
            b = ord(ch)
            if b > 0x7F:
                self.err(where, f"uart-byte: символ {ch!r} не ASCII")
                continue
            bits = [(b >> i) & 1 for i in range(8)]  # младший бит первым, как на линии
            insts.append({"id": f"b{b:02x}", "payload": {"format": "8N1", "bits": bits, "ask": "hex"}})
            answers.append({"byte": b, "okText": f"Верно. 0x{b:02X} — символ «{ch}». Биты идут младшим вперёд."})
        return insts, answers

    def compile_instance(self, key, engine, inst, ans, where):
        payload = copy.deepcopy(inst.get("payload", {}))
        pub = {"id": inst.get("id")}
        for f in ("title", "sub"):
            if f in inst:
                pub[f] = inst[f]
        photo = inst.get("photo")
        if photo is not None:
            if photo not in self.photos:
                self.err(where, f"нет фото {photo} в media/photos.json")
            else:
                self.used_photos.add(photo)
        pub["photo"] = photo
        zone_ids = {z["id"] for z in self.photos.get(photo, {}).get("zones", [])} if photo else set()
        iid = str(inst.get("id"))

        def remap(options, kind):
            """перемешать детерминированно, id → непрозрачные; вернуть (новый список, карта)"""
            ids = [o["id"] for o in options]
            if len(ids) != len(set(ids)):
                self.err(where, f"повтор id в {kind}")
            m = {o["id"]: opaque("o", key, iid, kind, o["id"]) for o in options}
            out = [{"id": m[o["id"]], "text": o["text"]} for o in options]
            out.sort(key=lambda o: H(f"shuffle|{key}|{iid}|{kind}|{o['id']}"))
            return out, m

        def need(ids, m, what):
            for i in ids:
                if i not in m:
                    self.err(where, f"в ключе {what}: нет id {i}")

        def remap_errors(m):
            if "errors" in ans:
                ans["errors"] = {m.get(k, k): v for k, v in ans["errors"].items()}

        if engine == "find":
            if payload.get("mode") not in ("single", "all"):
                self.err(where, "find: mode = single | all")
            need(ans.get("targets", []), zone_ids, "targets (зоны фото)")
            need(list(ans.get("errors", {})), zone_ids, "errors (зоны фото)")
            if "focus" not in ans:
                self.err(where, "find: нет focus (зона поиска для 2-й ступени ТАКТ)")
            if not ans.get("targets"):
                self.err(where, "find: пустой targets")
        elif engine == "label":
            zones = {z["id"]: z for z in self.photos.get(photo, {}).get("zones", [])}
            zm = {}
            pz = []
            for zid in payload.get("zones", []):
                if zid not in zones or "poly" not in zones[zid]:
                    self.err(where, f"label: зона {zid} не найдена на фото или без полигона")
                    continue
                zm[zid] = opaque("z", key, iid, "zone", zid)
                pz.append({"id": zm[zid], "poly": zones[zid]["poly"]})
            pz.sort(key=lambda z: H(f"shuffle|{key}|{iid}|zone|{z['id']}"))
            labels, lm = remap(payload.get("labels", []), "labels")
            acc = ans.get("accept", {})
            need(list(acc), zm, "accept (зоны)")
            for zid, labs in acc.items():
                need(labs, lm, "accept (подписи)")
            for zid in zm:
                if zid not in acc:
                    self.err(where, f"label: для зоны {zid} нет ключа")
            ans["accept"] = {zm.get(z, z): [lm.get(l, l) for l in labs] for z, labs in acc.items()}
            ans["zoneNames"] = {zm[z]: zones[z]["name"] for z in zm}
            remap_errors(lm)
            payload = {"zones": pz, "labels": labels}
        elif engine == "diag":
            causes, cm = remap(payload.get("causes", []), "causes")
            actions, am = remap(payload.get("actions", []), "actions")
            pids = {p["id"] for p in payload.get("points", [])}
            need([ans.get("cause")], cm, "cause")
            need([ans.get("action")], am, "action")
            need(ans.get("mustInspect", []), pids, "mustInspect")
            for p in pids:
                if p not in ans.get("facts", {}):
                    self.err(where, f"diag: нет факта для точки {p}")
            ans["cause"], ans["action"] = cm.get(ans.get("cause"), ""), am.get(ans.get("action"), "")
            remap_errors({**cm, **am})
            payload["causes"], payload["actions"] = causes, actions
        elif engine == "choice":
            opts, m = remap(payload.get("options", []), "options")
            need(ans.get("correct", []), m, "correct")
            ans["correct"] = [m.get(i, i) for i in ans.get("correct", [])]
            if not payload.get("multiple") and len(ans["correct"]) != 1:
                self.err(where, "choice: multiple=false, а верных не один")
            remap_errors(m)
            payload["options"] = opts
        elif engine == "match":
            left, lm = remap(payload.get("left", []), "left")
            right, rm = remap(payload.get("right", []), "right")
            pairs = ans.get("pairs", {})
            need(list(pairs), lm, "pairs (левые)")
            need(list(pairs.values()), rm, "pairs (правые)")
            ans["pairs"] = {lm.get(a, a): rm.get(b, b) for a, b in pairs.items()}
            payload["left"], payload["right"] = left, right
        elif engine == "input":
            kind = payload.get("kind")
            want = {"number": "number", "hex": "hex", "text": "text"}.get(kind)
            if want not in ans:
                self.err(where, f"input/{kind}: в ключе нет поля {want}")
            payload.setdefault("unit", None)
        elif engine == "uart":
            if "byte" not in ans:
                self.err(where, "uart: в ключе нет byte")
        pub["payload"] = payload
        return pub, ans

    # ---------- весь банк ----------
    def run(self) -> dict:
        bank = self.load("bank.json")
        self.photos = self.load("media/photos.json").get("photos", {})
        for pid, ph in self.photos.items():
            if not (self.content / "media" / ph.get("file", "")).is_file():
                self.err(f"photos.json#{pid}", f"нет файла media/{ph.get('file')}")
        chapters = []
        for ch_dir in bank.get("chapters", []):
            ch = self.load(f"{ch_dir}/chapter.json")
            if not ch:
                continue
            cid = ch["id"]
            sections = {s["id"]: {"id": s["id"], "no": s["id"], "title": s["title"],
                                  "lecture": s.get("lecture"), "workOrders": []} for s in ch["sections"]}
            wo_cards = []
            for wo_file in ch.get("workOrders", []):
                wo = self.load(f"{ch_dir}/{wo_file}")
                if not wo:
                    continue
                ans = self.load(f"{ch_dir}/{wo_file.replace('.json', '.answers.json')}")
                if ans and ans.get("for") != wo["id"]:
                    self.err(wo_file, f"answers.for = {ans.get('for')}, ожидалось {wo['id']}")
                keys = []
                ids = set()
                for t in wo["tasks"]:
                    if t["id"] in ids:
                        self.err(wo_file, f"повтор id задания {t['id']}")
                    ids.add(t["id"])
                    key = f"{cid}/{wo['id']}/{t['id']}"
                    a = ans.get("answers", {}).get(t["id"])
                    self.compile_task(key, t, a, f"{ch_dir}/{wo_file}/{t['id']}")
                    keys.append(key)
                card = {"id": wo["id"], "no": wo["no"], "section": wo["section"], "title": wo["title"],
                        "client": wo["client"], "request": wo["request"],
                        "types": sorted({t["type"] for t in wo["tasks"]}), "tasks": keys}
                if wo["section"] not in sections:
                    self.err(wo_file, f"нет участка {wo['section']} в chapter.json")
                else:
                    sections[wo["section"]]["workOrders"].append(wo["id"])
                wo_cards.append(card)
            pools = {}
            for kind in ("endless", "attestation"):
                fname = ch.get(kind)
                if not fname:
                    continue
                pool = self.load(f"{ch_dir}/{fname}")
                pans = self.load(f"{ch_dir}/{fname.replace('.json', '.answers.json')}")
                keys = []
                for it in pool.get("items", []):
                    if "ref" in it:
                        key = f"{cid}/{it['ref']}"
                        if key not in self.tasks:
                            self.err(fname, f"ссылка {it['ref']} не найдена (наряды собираются раньше пулов)")
                            continue
                    else:
                        key = f"{cid}/{kind}/{it['id']}"
                        self.compile_task(key, it, pans.get("answers", {}).get(it["id"]), f"{ch_dir}/{fname}/{it['id']}")
                    if kind == "attestation" and self.tasks.get(key, {}).get("draft"):
                        self.warn(fname, f"в аттестации черновик {key} — в режиме колледжа заменить проверенным")
                    if kind == "attestation" and self.tasks.get(key, {}).get("verify"):
                        self.warn(fname, f"в аттестации факт на проверку {key} (verify) — проверить по даташиту")
                    keys.append(key)
                pools[kind] = {"tasks": keys}
                if kind == "endless":
                    pools[kind]["roundSize"] = pool.get("roundSize", 10)
                else:
                    pools[kind]["size"] = pool.get("size", 20)
                    pools[kind]["passPct"] = pool.get("passPct", 80)
                    if len(keys) < pools[kind]["size"]:
                        self.warn(fname, f"в пуле {len(keys)} заданий < size {pools[kind]['size']}: в аттестацию пойдут все")
            # словарь кодов ошибок (ступени ТАКТ) и вопросы устной защиты — только сервер (в bank.answers.json)
            if (self.content / ch_dir / "errors.json").is_file():
                for code, e in self.load(f"{ch_dir}/errors.json").get("codes", {}).items():
                    if code in self.error_codes:
                        self.warn(f"{ch_dir}/errors.json", f"код {code} уже описан в другой главе")
                    self.error_codes[code] = {k: e[k] for k in ("what", "takt", "lecture") if k in e}
            if (self.content / ch_dir / "oral.json").is_file():
                oral = self.load(f"{ch_dir}/oral.json")
                qs = [q for q in oral.get("questions", []) if isinstance(q, dict) and q.get("text")]
                for q in qs:
                    if q.get("task") and q["task"] not in self.tasks:
                        self.warn(f"{ch_dir}/oral.json", f"вопрос {q.get('id')}: нет задания {q['task']}")
                self.oral[cid] = {"pick": int(oral.get("pick", 3)),
                                  "questions": [{k: q[k] for k in ("id", "task", "text") if k in q} for q in qs]}
            chapters.append({"id": cid, "no": ch["no"], "title": ch["title"], "room": ch["room"],
                             "pk": ch["pk"], "sections": list(sections.values()),
                             "workOrders": wo_cards, **pools})
        public_photos = {pid: {"id": pid, "src": f"media/{ph['file']}", "width": ph["width"],
                               "height": ph["height"], "caption": ph["caption"], "credit": ph["credit"]}
                         for pid, ph in self.photos.items() if pid in self.used_photos}
        zones = {pid: self.photos[pid].get("zones", []) for pid in self.used_photos}
        return {
            "public": {"bankVersion": bank.get("bankVersion", "?"),
                       "builtAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "variants": VARIANTS, "chapters": chapters, "plan": bank.get("plan", []), "tasks": self.tasks, "photos": public_photos},
            "answers": {"bankVersion": bank.get("bankVersion", "?"), "answers": self.answers, "zones": zones,
                        "errorCodes": self.error_codes, "oral": self.oral},
        }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--content", default=str(ROOT / "content"))
    ap.add_argument("--out", default=str(ROOT / "dist" / "bank"))
    a = ap.parse_args(argv)
    b = Build(Path(a.content))
    res = b.run()
    for w in b.warnings:
        print(w)
    if b.few:
        print(f"внимание: мало экземпляров (< {MIN_INSTANCES_GOAL}, цель — 100 вариантов) у {len(b.few)} заданий из {len(b.tasks)}")
    if b.errors:
        print("\n".join(b.errors), file=sys.stderr)
        print(f"СБОРКА БАНКА ПРЕРВАНА: ошибок {len(b.errors)}", file=sys.stderr)
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    dump = lambda name, obj: (out / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    dump("bank.public.json", res["public"])
    dump("bank.answers.json", res["answers"])
    demo = {**res["public"], "demo": True,
            "warning": "Демо-банк: ключи ответов лежат в браузере. Для аттестации не использовать.",
            "answers": res["answers"]["answers"], "zones": res["answers"]["zones"],
            "errorCodes": res["answers"]["errorCodes"], "oral": res["answers"]["oral"]}
    dump("bank.demo.json", demo)
    (out / "media").mkdir(exist_ok=True)
    for pid in b.used_photos:
        f = b.photos[pid]["file"]
        shutil.copy2(Path(a.content) / "media" / f, out / "media" / f)
    print(f"банк {res['public']['bankVersion']}: заданий {len(b.tasks)}, фото {len(b.used_photos)}, "
          f"предупреждений {len(b.warnings)} → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

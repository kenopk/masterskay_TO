"""Поле pool: задания на общих базах фото (tools/pool.py, content/SCHEMA.md §10–11)."""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tools import pool as poolmod
from tools.build_bank import Build, main as build_main

ROOT = Path(__file__).resolve().parent.parent.parent
FX = ROOT / "tests" / "fixtures" / "content"


def rect(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def zone(zid, kind, r, status="checked", name=None):
    return {"id": zid, "name": name or kind, "poly": rect(*r), "kind": kind, "status": status}


BG = {"id": "background", "name": "текстолит", "background": True, "kind": "background"}
PHOTOS = {
    "mb-test-a": {"w": 1200, "h": 900, "zones": [zone("dimm1", "dimm", (0.6, 0.1, 0.03, 0.4)), zone("dimm2", "dimm", (0.65, 0.1, 0.03, 0.4)),
                                                 zone("atx24", "atx24", (0.85, 0.2, 0.05, 0.2)), zone("eps", "eps", (0.3, 0.02, 0.06, 0.05)),
                                                 zone("cpu_fan", "cpu_fan", (0.45, 0.02, 0.03, 0.02), status="draft"), BG]},
    "mb-test-b": {"w": 1300, "h": 1000, "zones": [zone("dimm1", "dimm", (0.6, 0.1, 0.03, 0.4)), zone("dimm2", "dimm", (0.65, 0.1, 0.03, 0.4), status="draft"),
                                                  zone("atx24", "atx24", (0.85, 0.2, 0.05, 0.2)), zone("pci_1", "pci", (0.1, 0.7, 0.4, 0.03)),
                                                  zone("slot1", "slot_unknown", (0.1, 0.8, 0.4, 0.03)), BG]},
    "mb-test-small": {"w": 800, "h": 600, "zones": [zone("atx24", "atx24", (0.85, 0.2, 0.05, 0.2)), BG]},
}
ATX_ASK = {"id": "atx", "needZones": ["atx24"], "title": "Найди разъём ATX.", "okText": "Верно. Это ATX 24-pin.",
           "errors": {"eps": "E-MB-ATX"}, "defaultError": "E-MB-ATX"}


def make_content(extra_tasks, photos=PHOTOS, explicit=None):
    """Мини-банк из фикстуры + фото общей базы mb + задания с pool в wo-1.3."""
    tmp = tempfile.mkdtemp(prefix="ksik-pool-")
    c = Path(tmp) / "content"
    shutil.copytree(FX, c)
    shutil.copy2(ROOT / "content" / "media" / "zone-kinds.json", c / "media" / "zone-kinds.json")
    reg = json.loads((c / "media" / "photos.json").read_text(encoding="utf-8"))
    stub = next((c / "media").glob("*.jpg"))
    for pid, d in photos.items():
        shutil.copy2(stub, c / "media" / f"{pid}.jpg")
        reg["photos"][pid] = {"file": f"{pid}.jpg", "width": d["w"], "height": d["h"], "caption": pid, "base": "mb",
                              "subject": f"Плата {pid}", "credit": {"title": "t", "author": "a", "license": "CC0", "licenseUrl": "u", "sourceUrl": "s"},
                              "zones": d["zones"]}
    (c / "media" / "photos.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
    wo = json.loads((c / "chapter-1" / "wo-1.3.json").read_text(encoding="utf-8"))
    ans = json.loads((c / "chapter-1" / "wo-1.3.answers.json").read_text(encoding="utf-8"))
    for n, t in enumerate(extra_tasks):
        wo["tasks"].append({"no": 50 + n, "level": "Б", "pk": ["ПК 3.1"], "title": "Найди на плате.", **t})
    for tid, a in (explicit or {}).items():
        ans["answers"][tid] = a
    (c / "chapter-1" / "wo-1.3.json").write_text(json.dumps(wo, ensure_ascii=False), encoding="utf-8")
    (c / "chapter-1" / "wo-1.3.answers.json").write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")
    return tmp, c


def build(c):
    out = c.parent / "bank"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = build_main(["--content", str(c), "--out", str(out)])
    pub = json.loads((out / "bank.public.json").read_text(encoding="utf-8")) if code == 0 else None
    ans = json.loads((out / "bank.answers.json").read_text(encoding="utf-8")) if code == 0 else None
    return code, buf.getvalue(), pub, ans


class Pool(unittest.TestCase):
    def tearDown(self):
        if getattr(self, "tmp", None):
            shutil.rmtree(self.tmp, ignore_errors=True)

    def test_find_pool_filters_by_status_and_zones(self):
        asks = [ATX_ASK,
                {"id": "dimm", "needZones": ["dimm"], "title": "Найди {name}.", "okText": "Верно.", "defaultError": "E-MB-DIMM"},
                {"id": "fan", "needZones": ["cpu_fan"], "title": "Найди CPU_FAN.", "okText": "Верно."},
                {"id": "pci", "needZones": ["pci"], "notZones": ["slot_unknown"], "title": "Найди PCI.", "okText": "Верно."}]
        self.tmp, c = make_content([{"id": "t50", "type": "T01", "engine": "find",
                                     "pool": {"base": "mb", "minStatus": "checked", "mode": "single", "asks": asks}}])
        code, log, pub, ans = build(c)
        self.assertEqual(code, 0, log)
        t = pub["tasks"]["ch1/wo-1.3/t50"]
        got = sorted((i["photo"], i["id"]) for i in t["instances"])
        # atx24 на обоих больших фото; dimm только на a (на b одна зона draft); fan — draft; pci — есть слот неясного типа;
        # маленькое фото (< 1000 px) в pool не идёт
        self.assertEqual(got, [("mb-test-a", "test-a-atx"), ("mb-test-a", "test-a-dimm"), ("mb-test-b", "test-b-atx")])
        self.assertIn("wo-1.3/t50: 2 фото из 100", log)
        for inst in t["instances"]:
            self.assertEqual(set(inst["payload"]), {"mode"})        # в публичной части нет зон и ответов
        i = next(n for n, x in enumerate(t["instances"]) if x["id"] == "test-a-dimm")
        self.assertEqual(t["instances"][i]["title"], "Найди dimm.")   # подстановка {name}
        a = ans["answers"]["ch1/wo-1.3/t50"][i]
        self.assertEqual(sorted(a["targets"]), ["dimm1", "dimm2"])
        self.assertEqual(a["errors"]["background"], "E-FIND-MISS")
        j = next(n for n, x in enumerate(t["instances"]) if x["id"] == "test-a-atx")
        self.assertEqual(ans["answers"]["ch1/wo-1.3/t50"][j]["errors"]["eps"], "E-MB-ATX")
        self.assertIn("focus", ans["answers"]["ch1/wo-1.3/t50"][j])
        self.assertNotIn('"targets"', json.dumps(pub, ensure_ascii=False))
        self.assertIn("mb-test-a", ans["zones"])
        self.assertEqual(set(ans["zones"]["mb-test-a"][0]), {"id", "name", "poly"})   # в ответы — без kind/status

    def test_count_choice_and_short_form(self):
        self.tmp, c = make_content([
            {"id": "t50", "type": "T11", "engine": "input",
             "pool": {"base": "mb", "needZones": ["dimm"], "minCount": 2, "title": "Сколько слотов DIMM?", "okText": "Верно. {count}."}},
            {"id": "t51", "type": "Q", "engine": "choice",
             "pool": {"base": "mb", "attr": "socket", "table": {"AM4": "Ryzen", "LGA775": "Core 2", "AM3": "Phenom"},
                      "title": "Сокет {socket}. Какие процессоры?", "okText": "Верно. {socket}: {right}.", "wrongError": "E-SOCK-GEN"}}])
        reg = json.loads((c / "media" / "photos.json").read_text(encoding="utf-8"))
        reg["photos"]["mb-test-b"]["attrs"] = {"socket": "AM4"}
        (c / "media" / "photos.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        code, log, pub, ans = build(c)
        self.assertEqual(code, 0, log)
        cnt = pub["tasks"]["ch1/wo-1.3/t50"]
        self.assertEqual([i["photo"] for i in cnt["instances"]], ["mb-test-a"])
        self.assertEqual(ans["answers"]["ch1/wo-1.3/t50"][0]["number"], {"value": 2, "tol": 0})
        self.assertEqual(ans["answers"]["ch1/wo-1.3/t50"][0]["okText"], "Верно. 2.")
        ch = pub["tasks"]["ch1/wo-1.3/t51"]
        self.assertEqual(len(ch["instances"]), 1)
        opts = ch["instances"][0]["payload"]["options"]
        self.assertEqual(len(opts), 3)
        right = [o["text"] for o in opts if o["id"] in ans["answers"]["ch1/wo-1.3/t51"][0]["correct"]]
        self.assertEqual(right, ["Ryzen"])

    def test_explicit_instance_wins_and_build_is_deterministic(self):
        explicit = {"id": "t50", "type": "T01", "engine": "find",
                    "instances": [{"id": "manual", "photo": "mb-test-a", "title": "Ручная формулировка.", "payload": {"mode": "single"}}],
                    "pool": {"base": "mb", "mode": "single", "asks": [ATX_ASK]}}
        key = {"t50": {"manual": {"targets": ["atx24"], "focus": {"x": 0, "y": 0, "w": 1, "h": 1}, "okText": "Верно."}}}
        self.tmp, c = make_content([explicit], explicit=key)
        code, log, pub, _ = build(c)
        self.assertEqual(code, 0, log)
        ids = sorted(i["id"] for i in pub["tasks"]["ch1/wo-1.3/t50"]["instances"])
        self.assertEqual(ids, ["manual", "test-b-atx"])      # сгенерированный test-a-atx — тот же смысл, отброшен
        code2, _, pub2, _ = build(c)
        self.assertEqual(pub2["tasks"], pub["tasks"])        # сборка детерминирована

    def test_bad_pool_and_bad_kind_are_errors(self):
        self.tmp, c = make_content([{"id": "t50", "type": "T01", "engine": "find",
                                     "pool": {"base": "mb", "needZones": ["no_such_kind"], "title": "x"}}])
        b = Build(c)
        b.run()
        self.assertTrue(any("no_such_kind" in e for e in b.errors), b.errors)
        reg = json.loads((c / "media" / "photos.json").read_text(encoding="utf-8"))
        reg["photos"]["mb-test-a"]["zones"][0]["kind"] = "dimmm"
        (c / "media" / "photos.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        b = Build(c)
        b.run()
        self.assertTrue(any("dimmm" in e for e in b.errors), b.errors)

    def test_arrange_spreads_photos_over_neighbour_variants(self):
        items = [({"id": f"{p}-{k}", "photo": p}, {}) for p in "abcdefghij" for k in range(3)]
        out, note = poolmod.arrange("ch1/x/t1", items)
        self.assertEqual(sorted(i[0]["id"] for i in out), sorted(i[0]["id"] for i in items))
        vm = [poolmod.H(f"instance|ch1/x/t1|{v}") % len(out) for v in range(1, 101)]
        same = sum(1 for v in range(99) if vm[v] != vm[v + 1] and out[vm[v]][0]["photo"] == out[vm[v + 1]][0]["photo"])
        self.assertEqual(same, 0, note)

    def test_skip_era_retro_photos_and_lab1_default(self):
        """Правка 29.12: устаревшие фото (attrs.era = retro) не берутся в пул, если задание (или умолчание Лабы 1) просит skipEra."""
        from tools import series as seriesmod
        from tools.build_bank import skip_era_default
        ph = {pid: {"base": "mb", "width": d["w"], "height": d["h"], "zones": d["zones"]} for pid, d in PHOTOS.items()}
        ph["mb-test-a"]["attrs"] = {"era": "retro", "eraReason": "AGP, IDE"}
        task = {"engine": "find", "pool": {"base": "mb", "minStatus": "checked", "mode": "single", "asks": [ATX_ASK]}}
        got = {i["photo"] for i, _ in poolmod.expand("ch1/wo-1.3/t9", task, ph, [])}
        self.assertIn("mb-test-a", got)                                   # без skipEra — берётся
        lab = skip_era_default("ch1/wo-1.9/l1x", task)                    # Лаба 1 (wo-1.9) — retro по умолчанию вне пула
        self.assertEqual(lab["pool"]["skipEra"], ["retro"])
        self.assertNotIn("mb-test-a", {i["photo"] for i, _ in poolmod.expand("ch1/wo-1.9/l1x", lab, ph, [])})
        self.assertNotIn("skipEra", skip_era_default("ch1/wo-1.3/t9", task)["pool"])
        spec = {"base": "mb", "skipEra": ["retro"], "minAsks": 1, "asks": [{"id": "a", "title": "ATX", "accept": ["atx24"]}, {"id": "b", "title": "DIMM", "accept": ["dimm"]}]}
        self.assertNotIn("mb-test-a", seriesmod.available(spec, ph))

    def test_series_distinct_boards_and_every_photo_asked(self):
        """Правка 30.12: в серии N разных фото и N разных плат (attrs.family → attrs.model → id), у каждого фото есть вопрос."""
        from tools import series as seriesmod
        ph = {}
        for k in range(8):
            ph[f"mb-s{k}"] = {"base": "mb", "width": 1200, "height": 900,
                              "zones": [zone("atx24", "atx24", (0.85, 0.2, 0.05, 0.2)), zone("dimm1", "dimm", (0.6, 0.1, 0.03, 0.4)),
                                        zone("eps", "eps", (0.3, 0.02, 0.06, 0.05)), BG]}
        for k in range(4):   # 4 снимка одной платы (family) + 2 одной модели
            ph[f"mb-s{k}"]["attrs"] = {"family": "uno"}
        ph["mb-s4"]["attrs"] = {"model": "Nano-V3"}
        ph["mb-s5"]["attrs"] = {"model": "nano-v3 "}
        self.assertEqual(seriesmod.model_key("mb-s4", ph["mb-s4"]), seriesmod.model_key("mb-s5", ph["mb-s5"]))
        asks = [{"id": "a", "title": "ATX", "accept": ["atx24"]}, {"id": "b", "title": "DIMM", "accept": ["dimm"]},
                {"id": "c", "title": "EPS", "accept": ["eps"]}]
        spec = {"base": "mb", "photos": 4, "steps": 9, "instances": 20, "minAsks": 2, "asks": asks}
        out = seriesmod.expand("ch1/wo-1.3/sx", spec, ph, errs := [])
        self.assertEqual(errs, [])
        self.assertTrue(out)
        for inst, ans in out:
            ps = inst["payload"]["photos"]
            self.assertEqual(len(set(ps)), 4)
            self.assertEqual(len({seriesmod.model_key(p, ph[p]) for p in ps}), 4, ps)
            self.assertEqual({st["photo"] for st in inst["payload"]["steps"]}, set(range(4)))
        # 5 разных плат не набрать (uno, nano, s6, s7) → ошибка сборки, а не серия из одинаковых
        seriesmod.expand("ch1/wo-1.3/sx", dict(spec, photos=5), ph, errs5 := [])
        self.assertTrue(any("разных плат" in e for e in errs5), errs5)

    def test_equivalent(self):
        a = ({"id": "x", "photo": "p", "title": "T", "payload": {"mode": "single"}},
             {"targets": ["z1"], "errors": {"z2": "E1"}, "okText": "ok", "defaultError": "D"})
        b = ({"id": "y", "photo": "p", "title": "T", "payload": {"mode": "single"}},
             {"targets": ["z1"], "errors": {"z2": "E1", "z3": "E2"}, "okText": "ok", "defaultError": "D"})
        self.assertTrue(poolmod.equivalent("find", a, b))      # ошибок у нового больше — не хуже
        self.assertFalse(poolmod.equivalent("find", b, a))     # потеряна ошибка z3
        c = (dict(b[0], title="Другое"), b[1])
        self.assertFalse(poolmod.equivalent("find", a, c))


class LivePools(unittest.TestCase):
    def test_live_pool_tasks_expand(self):
        """Все задания с pool в content/ разворачиваются без ошибок и дают экземпляры."""
        from tools.photo_coverage import pool_tasks
        photos = json.loads((ROOT / "content" / "media" / "photos.json").read_text(encoding="utf-8"))["photos"]
        kinds = json.loads((ROOT / "content" / "media" / "zone-kinds.json").read_text(encoding="utf-8"))["bases"]
        tasks = pool_tasks(ROOT / "content")
        self.assertGreaterEqual(len(tasks), 14)
        for key, t, _ in tasks:
            errs = []
            poolmod.check_pool(key, t["pool"], t["engine"], kinds, errs)
            self.assertEqual(errs, [], key)
            gen = poolmod.expand(key, t, photos, errs)
            self.assertEqual(errs, [], key)
            self.assertTrue(gen or t.get("instances"), key)

    def test_coverage_report(self):
        from tools.photo_coverage import report
        text, summary = report(ROOT / "content")
        self.assertIn("| wo-1.9/", text)   # правка 30.12: в главе 1 две работы (wo-1.9 = 1.1, wo-1.10 = 1.2)
        self.assertIn("| wo-1.10/", text)
        self.assertIn("## Базы", text)
        self.assertTrue(all(v["total"] >= 1 for k, v in summary.items() if not k.startswith("_")))


if __name__ == "__main__":
    unittest.main()

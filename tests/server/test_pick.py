"""Правка заказчика 31.12.2026 (CONTRACT §27): за прохождение выдаётся perRun заданий из базы (по умолчанию 100).

Мини-банк: фикстура + wo-1.4 из 4 обычных и 2 обязательных вопросов (как test_mandatory), bank.json → tasksPerRun = 4:
в прохождение идут оба обязательных и 2 обычных; повторное прохождение — сначала обычные, которых студент не видел."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from server import pick
from tests.server import helpers
from tests.server.test_api import Base
from tests.server.test_mandatory import Mandatory, mand_content
from tools.build_bank import main as build_main

FX = Path(__file__).resolve().parent.parent / "fixtures"


def pick_bank(per_run: int = 4) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="ksik-pick-"))
    content = mand_content(tmp)
    bj = json.loads((content / "bank.json").read_text(encoding="utf-8"))
    bj["tasksPerRun"] = per_run
    (content / "bank.json").write_text(json.dumps(bj, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        assert build_main(["--content", str(content), "--out", str(tmp / "bank")]) == 0
    return tmp / "bank"


def play_base_order_rules() -> bool:
    """play._base_order: только большое прохождение (≥ 20) в порядке базы, из работы больше прохождения."""
    from server import play

    class B:
        pass
    wo = {"tasks": [f"k{i}" for i in range(30)]}
    return (play._base_order(B(), wo, wo["tasks"][:25]) and not play._base_order(B(), wo, wo["tasks"][:10])
            and not play._base_order(B(), wo, list(reversed(wo["tasks"][:25]))) and not play._base_order(B(), {"tasks": wo["tasks"][:25]}, wo["tasks"][:25]))


class PickPure(unittest.TestCase):
    def test_golden_cases(self):
        for c in json.loads((FX / "pick-cases.json").read_text(encoding="utf-8")):
            out = pick.pick(c["keys"], c["meta"], c["n"], c["seed"], set(c["seen"]), set(c["stale"]))
            self.assertEqual(out, c["expect"], c["title"])

    def test_rules(self):
        for c in json.loads((FX / "pick-cases.json").read_text(encoding="utf-8")):
            out, meta, keys = c["expect"], c["meta"], c["keys"]
            self.assertEqual(len(out), min(c["n"], len(keys)), c["title"])
            self.assertEqual(out, [k for k in keys if k in set(out)], "порядок базы")
            mand = [k for k in keys if meta[k]["mandatory"]]
            self.assertTrue(set(mand) <= set(out), "все обязательные")
            if len(keys) > c["n"]:
                inter = sum(1 for k in out if pick.is_interactive(meta[k]["engine"]))
                room = c["n"] - len(mand)
                self.assertGreaterEqual(inter, min(room, -(-70 * c["n"] // 100)), c["title"])
                # сначала невиденные
                seen = set(c["seen"])
                if seen:
                    unseen_left = [k for k in keys if k not in seen and k not in out and not meta[k]["mandatory"]]
                    seen_in = [k for k in out if k in seen and not meta[k]["mandatory"]]
                    if seen_in:
                        # невиденные того же класса (интерактив/текст) не остались за бортом
                        cls = {pick.is_interactive(meta[k]["engine"]) for k in seen_in}
                        self.assertFalse([k for k in unseen_left if pick.is_interactive(meta[k]["engine"]) in cls], c["title"])

    def test_topics_spread(self):
        c = next(x for x in json.loads((FX / "pick-cases.json").read_text(encoding="utf-8")) if x["title"].startswith("340"))
        m = c["meta"]
        inter = [k for k in c["keys"] if not m[k]["mandatory"] and pick.is_interactive(m[k]["engine"])]
        topics_all = {pick.topic_of(m[k]) for k in inter}
        topics_out = {pick.topic_of(m[k]) for k in c["expect"] if k in set(inter)}
        self.assertLess(len(topics_all), 70)
        self.assertEqual(topics_out, topics_all, "каждый участок лекции с интерактивными заданиями попал в выборку")

    def test_different_seed_different_pick(self):
        c = next(x for x in json.loads((FX / "pick-cases.json").read_text(encoding="utf-8")) if x["title"].startswith("281"))
        a = pick.pick(c["keys"], c["meta"], 100, "pick|1|wo|1|0")
        b = pick.pick(c["keys"], c["meta"], 100, "pick|2|wo|1|0")
        self.assertNotEqual(a, b)
        self.assertEqual(a, pick.pick(c["keys"], c["meta"], 100, "pick|1|wo|1|0"), "детерминированно")


class PickMix(unittest.TestCase):
    """§28: «всё вперемешку… у кого-то 1 интерактив 1 вопрос, у кого-то 2 интерактива 1 вопрос» — порядок прохождения."""

    def cases(self):
        return json.loads((FX / "mix-cases.json").read_text(encoding="utf-8"))

    def test_golden(self):
        for c in self.cases():
            chosen = pick.pick(c["keys"], c["meta"], c["n"], c["seed"], set(c["seen"]), set(c["stale"]), keep=c["keep"] or None)
            out = pick.mix(chosen, c["meta"], c["seed"], head=c["keep"] or None) if len(c["keys"]) > c["n"] else chosen
            self.assertEqual(out, c["expect"], c["title"])

    def test_rules(self):
        for c in self.cases():
            out, m = c["expect"], c["meta"]
            if len(c["keys"]) <= c["n"]:
                self.assertEqual(out, c["keys"], "работа меньше perRun — все в порядке базы")
                continue
            self.assertEqual(len(out), c["n"]); self.assertEqual(len(set(out)), c["n"])
            self.assertEqual(out[:len(c["keep"])], c["keep"], "уже отвеченные — первыми, как были")
            self.assertTrue(set(k for k in c["keys"] if m[k]["mandatory"]) <= set(out), "все обязательные")
            inter = sum(1 for k in out if pick.is_interactive(m[k]["engine"]))
            mand_t = sum(1 for k in c["keys"] if m[k]["mandatory"] and not pick.is_interactive(m[k]["engine"]))
            self.assertEqual(inter, c["n"] - max(c["n"] * 30 // 100, mand_t), f"70/30: {c['title']}")
            self.assertLessEqual(pick.longest_run(out[len(c["keep"]):], m), 3, c["title"])
            nos = [i for i, k in enumerate(out) if m[k]["mandatory"]]
            self.assertNotEqual(nos, list(range(c["n"] - len(nos), c["n"])), "обязательные не блоком в конце")
            types = "".join("I" if pick.is_interactive(m[k]["engine"]) else "T" for k in out[len(c["keep"]):])
            self.assertNotIn("T" * 4, types); self.assertNotIn("I" * 4, types)

    def test_order_differs_by_student_and_is_stable(self):
        c = next(x for x in self.cases() if x["title"].startswith("340"))
        chosen = pick.pick(c["keys"], c["meta"], 100, "pick|1|wo|1|0")
        a = pick.mix(chosen, c["meta"], "pick|1|wo|1|0")
        self.assertEqual(a, pick.mix(chosen, c["meta"], "pick|1|wo|1|0"), "повторный вход — тот же порядок")
        pat = lambda o: "".join("I" if pick.is_interactive(c["meta"][k]["engine"]) else "T" for k in o)
        pats = {pat(pick.mix(chosen, c["meta"], f"pick|{u}|wo|1|0")) for u in range(1, 9)}
        self.assertGreater(len(pats), 4, "у разных студентов разные чередования")

    def test_lopsided_counts_still_alternate(self):
        keys = [f"k{i}" for i in range(40)]
        meta = {k: {"engine": "choice" if i < 5 else "find"} for i, k in enumerate(keys)}
        out = pick.mix(keys, meta, "s")
        self.assertEqual(sorted(out), sorted(keys))
        types = "".join("I" if pick.is_interactive(meta[k]["engine"]) else "T" for k in out)
        self.assertEqual(types.count("T"), 5)
        self.assertNotIn("TT", types, "текстовых мало — по одному между пачками интерактивных")
        self.assertLessEqual(pick.longest_run(out, meta), 6)


class TextTodo(unittest.TestCase):
    def test_text_todo(self):
        from server import play
        slots = [{"no": 1, "status": "todo", "text": True}, {"no": 2, "status": "todo"}, {"no": 3, "status": "draft", "text": True},
                 {"no": 4, "status": "retry", "text": True}, {"no": 5, "status": "solved", "text": True}]
        self.assertEqual(play.text_todo(slots), [1, 3])
        self.assertEqual(play.text_todo([{"no": 1, "status": "answered", "text": True}, {"no": 2, "status": "todo", "text": True}], exam=True), [2])
        self.assertEqual(play.text_todo_text([1, 3]), "Осталось ответить на 2 вопроса: № 1, 3")


class PickRun(Base):
    WO = "wo-1.4"
    play = Mandatory.play
    card = Mandatory.card

    @classmethod
    def setUpClass(cls):
        cls._old = helpers._BANK_DIR
        helpers._BANK_DIR = pick_bank(4)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(helpers._BANK_DIR.parent, ignore_errors=True)
        helpers._BANK_DIR = cls._old

    def keys_of(self, run_id: int) -> list[str]:
        return [r[0] for r in self.w.q("SELECT task_key FROM queue WHERE run_id = ? AND is_return = 0 ORDER BY pos", run_id)]

    def test_run_gets_per_run_tasks_and_retake_prefers_unseen(self):
        c = self.student()
        card = self.card(c)
        self.assertEqual((card["taskCount"], card["bankCount"], card["total"]), (4, 6, 4))
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertEqual(len(run["slots"]), 4)
        k1 = self.keys_of(run["id"])
        self.assertEqual([k.rsplit("/", 1)[1] for k in k1 if "/m" in k], ["m1", "m2"])
        self.assertEqual(len([s for s in run["slots"] if s.get("mandatory")]), 2, "оба обязательных — внутри прохождения")
        self.assertTrue(all(s.get("text") for s in run["slots"]), "§28: вопросы выбора — текстовые")
        regular1 = [k for k in k1 if "/q" in k]
        self.assertEqual(len(regular1), 2)
        # одна ошибка на обычном → 50 % с первой попытки от выданных (2 обычных), не зачтена → «Пройти заново»
        st = self.play(c, {regular1[0].rsplit("/", 1)[1]: 1})
        self.assertEqual((st["status"], st["firstTryPct"], st["correct"], st["total"] - st["returns"]), ("closed", 50, 4, 4))
        card = self.card(c)
        self.assertEqual((card["total"], card["correct"]), (4, 4))
        self.assertTrue(card["retake"]["available"])
        prof = self.s_ok(c, "GET", "/api/me/profile")
        prof = prof.get("profile", prof)
        wo = next(w for ch in prof["chapters"] for w in ch["workOrders"] if w["id"] == self.WO)
        self.assertEqual(([t["no"] for t in wo["tasks"]], wo["total"]), ([1, 2, 3, 4], 4))
        run2 = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/retake", {})["run"]
        k2 = self.keys_of(run2["id"])
        regular2 = [k for k in k2 if "/q" in k]
        self.assertEqual(len(k2), 4)
        self.assertFalse(set(regular1) & set(regular2), "повторное прохождение — сначала невиденные задания")
        # кабинет: ячейка работы — из выданных 4
        t = self.teacher()
        tab = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")
        self.assertEqual(tab["rows"][0]["cells"][self.WO]["total"], 4)

    def test_legacy_run_untouched_is_repicked_started_is_kept(self):
        c = self.student()
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        b = self.w.bank()
        allk = b.wo[self.WO]["tasks"]

        def make_legacy(rid: int) -> None:   # прохождение «как до §27»: вся база (6 заданий)
            have = self.keys_of(rid)
            pos = self.w.q("SELECT MAX(pos) FROM queue WHERE run_id = ?", rid)[0][0]
            for i, k in enumerate([k for k in allk if k not in have]):
                self.w.con.execute("INSERT INTO queue(run_id, pos, task_key, variant, is_return) VALUES (?, ?, ?, 1, 0)",
                                   (rid, pos + 1 + i, k))
            self.w.con.commit()

        make_legacy(run["id"])
        self.assertEqual(len(self.s_ok(c, "GET", f"/api/runs/{run['id']}")["run"]["slots"]), 6)
        run_b = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertNotEqual(run_b["id"], run["id"], "не начатое старое прохождение заменено")
        self.assertEqual(len(run_b["slots"]), 4)
        self.assertEqual(self.w.q("SELECT archived FROM run WHERE id = ?", run["id"])[0][0], 1, "старое — в архиве, не удалено")
        # начатое (есть ответ) — доводится как есть
        nx = self.s_ok(c, "POST", f"/api/runs/{run_b['id']}/next", {})
        aid = nx["attempt"]["id"]
        self.s_ok(c, "POST", f"/api/attempts/{aid}/answer", {"response": self.w.correct_response(aid), "actions": []})
        done_key = self.w.q("SELECT task_key FROM attempt WHERE id = ?", aid)[0][0]
        make_legacy(run_b["id"])
        run_c = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        # §28: начатое прохождение со старым числом — тоже на perRun: отвеченное остаётся первым, остальное добрано
        self.assertEqual((run_c["id"], len(run_c["slots"])), (run_b["id"], 4))
        self.assertEqual(self.keys_of(run_c["id"])[0], done_key)
        self.assertEqual(run_c["slots"][0]["status"], "solved")
        self.assertEqual(self.w.q("SELECT queue_pos FROM attempt WHERE id = ?", aid)[0][0], 0, "попытка — на новом номере")

    def legacy_run(self, c) -> int:
        """Прохождение «как до §27»: вся база (6 заданий) в порядке базы, обязательные в конце."""
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        allk = self.w.bank().wo[self.WO]["tasks"]
        self.w.con.execute("DELETE FROM queue WHERE run_id = ?", (run["id"],))
        self.w.con.executemany("INSERT INTO queue(run_id, pos, task_key, variant, is_return) VALUES (?, ?, ?, 1, 0)",
                               [(run["id"], i, k) for i, k in enumerate(allk)])
        self.w.con.commit()
        return run["id"]

    def test_started_legacy_run_fits_keeps_answers_drafts_flags(self):
        c = self.student()
        rid = self.legacy_run(c)
        allk = self.w.bank().wo[self.WO]["tasks"]
        # № 5 — ответ с ошибкой (попытка и черновик повтора), № 2 — только черновик, № 6 — верно; флаг на № 5
        a5 = self.s_ok(c, "POST", f"/api/runs/{rid}/open", {"no": 5})["attempt"]
        good = self.w.correct_response(a5["id"])["selected"]
        opts = [o["id"] for o in a5["payload"]["options"]]
        bad = [o for o in opts if o not in good][:1]
        self.s_ok(c, "POST", f"/api/attempts/{a5['id']}/answer", {"response": {"selected": bad}, "actions": []})
        a2 = self.s_ok(c, "POST", f"/api/runs/{rid}/open", {"no": 2})["attempt"]
        self.s_ok(c, "PUT", f"/api/attempts/{a2['id']}/draft", {"response": {"selected": bad}})
        a6 = self.s_ok(c, "POST", f"/api/runs/{rid}/open", {"no": 6})["attempt"]
        self.s_ok(c, "POST", f"/api/attempts/{a6['id']}/answer", {"response": self.w.correct_response(a6["id"]), "actions": []})
        from server import flags as flagsmod
        flagsmod.insert(self.w.con, self.w.q("SELECT user_id FROM run WHERE id = ?", rid)[0][0], rid, a5["id"], "copy", "2026-12-31T10:00:00Z")
        self.w.con.commit()
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertEqual(run["id"], rid, "то же прохождение")
        keys = self.keys_of(rid)
        self.assertEqual(len(keys), 4)
        self.assertEqual(keys[:3], [allk[1], allk[4], allk[5]], "начатые — первыми, в прежнем порядке номеров")
        self.assertEqual([x["status"] for x in run["slots"][:3]], ["draft", "retry", "solved"])
        self.assertEqual(self.w.q("SELECT task_no FROM flag WHERE attempt_id = ?", a5["id"])[0][0], 2, "флаг — на новом номере")
        o1 = self.s_ok(c, "POST", f"/api/runs/{rid}/open", {"no": 1})
        self.assertEqual(o1.get("draft"), {"selected": bad}, "черновик на месте")
        self.assertEqual(self.w.q("SELECT action FROM audit_log WHERE action = 'run_fit'")[0][0], "run_fit")
        # повторный вход — ничего не меняется
        again = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertEqual(self.keys_of(rid), keys)
        self.assertEqual(again["slots"], self.s_ok(c, "GET", f"/api/runs/{rid}")["run"]["slots"])

    def test_chapters_list_fits_legacy_runs_banner_shows_per_run(self):
        """Баннер «Продолжить» и карточки — «из 4» уже на списке глав, до входа в работу."""
        c = self.student()
        rid = self.legacy_run(c)
        a = self.s_ok(c, "POST", f"/api/runs/{rid}/open", {"no": 2})["attempt"]
        self.s_ok(c, "POST", f"/api/attempts/{a['id']}/answer", {"response": self.w.correct_response(a["id"]), "actions": []})
        self.s_ok(c, "GET", "/api/chapters")
        self.assertEqual(len(self.keys_of(rid)), 4)
        self.assertEqual(self.card(c)["total"], 4)
        # не начатое старое — в архив уже на списке глав
        c2 = self.student(login_="petrova", last="Петрова", first="Тест")
        rid2 = self.legacy_run(c2)
        self.s_ok(c2, "GET", "/api/chapters/ch1")
        self.assertEqual(self.w.q("SELECT archived FROM run WHERE id = ?", rid2)[0][0], 1)
        run = self.s_ok(c2, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertEqual(len(run["slots"]), 4)

    def test_more_answered_than_per_run_trims_to_first_answered(self):
        c = self.student()
        rid = self.legacy_run(c)
        allk = self.w.bank().wo[self.WO]["tasks"]
        order = [6, 1, 3, 2, 4]   # отвечены 5 заданий из 6 — в таком порядке по времени
        for no in order:
            a = self.s_ok(c, "POST", f"/api/runs/{rid}/open", {"no": no})["attempt"]
            self.s_ok(c, "POST", f"/api/attempts/{a['id']}/answer", {"response": self.w.correct_response(a["id"]), "actions": []})
        self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})
        keys = self.keys_of(rid)
        self.assertEqual(keys, [allk[i - 1] for i in sorted(order[:4])], "первые 4 по времени ответа, в прежнем порядке номеров")
        # лишнее отвеченное (№ 4 — пятое по времени) — попытки остаются в журнале прохождения, из номеров ушло
        self.assertIn(allk[3], [r[0] for r in self.w.q("SELECT task_key FROM attempt WHERE run_id = ?", rid)])
        info = json.loads(self.w.q("SELECT details_json FROM audit_log WHERE action = 'run_fit'")[0][0])
        self.assertEqual((info["was"], info["now"], info["kept"], info["trimmed"], info["trimmedKeys"]), (6, 4, 4, 1, [allk[3]]))
        run = self.s_ok(c, "GET", f"/api/runs/{rid}")["run"]
        self.assertEqual([x["status"] for x in run["slots"]], ["solved"] * 4)
        self.assertEqual(run["status"], "in_progress", "у сервера закрытие — по следующему запросу")
        nx = self.s_ok(c, "POST", f"/api/runs/{rid}/next", {})
        self.assertTrue(nx.get("done"), "все 4 решены — работа закрыта")

    def test_untouched_base_order_run_is_remixed(self):
        """Прохождение на 100 в порядке базы (выдано до §28), ничего не начато, — выдаётся заново вперемешку.
        В мини-банке 4 задания (< 20) — не трогается: перемешивается только большое прохождение."""
        c = self.student()
        run = self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        self.assertEqual(self.s_ok(c, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]["id"], run["id"])
        self.assertTrue(play_base_order_rules())


if __name__ == "__main__":
    unittest.main()

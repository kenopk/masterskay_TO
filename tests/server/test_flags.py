"""§25 (31.12.2026): место флага («1.1 · задание 15»), ссылка на попытку, счётчики по видам и работам, флаг «возможный
скриншот», валидация и лимиты событий, миграция v8 (старые флаги без места), место в примечаниях ведомости."""
from __future__ import annotations

import io
import re
import tempfile
import zipfile
from pathlib import Path

from server import config, db, flags
from tests.server.test_api import Base


class Flags(Base):
    def start(self, c, wo="wo-1.3"):
        run = self.s_ok(c, "POST", f"/api/work-orders/{wo}/run", {})["run"]
        return run, self.s_ok(c, "POST", f"/api/runs/{run['id']}/open", {"no": 2})

    def card(self, t, uid):
        return t.ok("GET", f"/api/t/students/{uid}?chapter=ch1")

    def uid(self, login_="ivanov"):
        return self.w.q("SELECT id FROM user WHERE login = ?", login_)[0][0]

    def test_place_link_counts_and_screenshot(self):
        c = self.student()
        run, b2 = self.start(c)
        aid = b2["attempt"]["id"]
        self.assertEqual(b2["attempt"]["task"]["no"], 2)
        ev = lambda *e: self.s_ok(c, "POST", f"/api/runs/{run['id']}/events", {"events": list(e)})  # noqa: E731
        ev({"kind": "copy", "at": "2026-12-31T10:00:00.123Z", "attemptId": aid},
           {"kind": "tab_hidden", "attemptId": aid}, {"kind": "tab_visible", "attemptId": aid},
           {"kind": "screenshot", "attemptId": aid, "data": {"via": "printscreen"}},
           {"kind": "screenshot", "attemptId": aid, "data": {"via": "win_shift_s"}})   # тот же миг — один флаг
        rows = self.w.q("SELECT kind, task_key, task_no, attempt_id, details_json FROM flag ORDER BY id")
        self.assertEqual([r["kind"] for r in rows], ["copy", "tab_hidden", "screenshot"])
        self.assertTrue(all(r["task_no"] == 2 and r["attempt_id"] == aid for r in rows))
        self.assertEqual(rows[2]["details_json"], '{"via": "printscreen"}')
        # номер без попытки (решённое задание) и попытка чужого прохождения — не принимается, место — текущее задание
        ev({"kind": "copy", "no": 1})
        other = self.student("52-55", "smirnov", "Смирнов", "Олег")
        orun, ob = self.start(other)
        self.s_ok(other, "POST", f"/api/runs/{orun['id']}/events", {"events": [{"kind": "paste", "attemptId": aid}]})
        r = self.w.q("SELECT task_no, attempt_id FROM flag WHERE kind = 'paste'")[0]
        self.assertEqual((r["task_no"], r["attempt_id"]), (2, ob["attempt"]["id"]))
        self.assertEqual(self.w.q("SELECT task_no FROM flag WHERE kind = 'copy' ORDER BY id")[1][0], 1)
        # кабинет: место, ссылка на попытку, счётчики
        t = self.teacher()
        d = self.card(t, self.uid())
        wo_no = self.w.bank().wo["wo-1.3"]["no"]
        shot = next(f for f in d["flags"] if f["kind"] == "screenshot")
        self.assertEqual(shot["place"]["label"], f"{wo_no} · задание 2")
        self.assertEqual((shot["place"]["attemptId"], shot["place"]["no"], shot["via"]), (aid, 2, "printscreen"))
        one = next(f for f in d["flags"] if f["kind"] == "copy" and f["place"]["no"] == 1)
        self.assertIsNone(one["place"]["attemptId"])   # задание 1 ещё не открывалось — ссылки нет, номер есть
        self.assertEqual(one["place"]["label"], f"{wo_no} · задание 1")
        self.assertEqual(d["flagCounts"]["all"], {"copy": 2, "tab_hidden": 1, "screenshot": 1})
        self.assertEqual([(w["label"], w["total"]) for w in d["flagCounts"]["works"]], [(f"Работа {wo_no}", 4)])
        # просмотр попытки по ссылке — и неотвеченной; место как у флага
        at_ = t.ok("GET", f"/api/t/attempts/{aid}")["attempt"]
        self.assertEqual((at_["place"], at_["answered"], at_["task"]["no"]), (f"{wo_no} · задание 2", False, 2))
        # студенту флаги не видны
        self.assertNotIn("flag", str(self.s_ok(c, "GET", f"/api/runs/{run['id']}", None)).lower())

    def test_validation_and_limits(self):
        c = self.student()
        run, b2 = self.start(c)
        url = f"/api/runs/{run['id']}/events"
        for bad_ev in ({"kind": "screenshot"}, {"kind": "screenshot", "data": {"via": "x' OR 1=1 --"}},
                       {"kind": "copy", "attemptId": "1"}, {"kind": "copy", "no": True}, {"kind": "copy", "no": -3},
                       {"kind": "drop table"}):
            self.assertEqual(c.post(url, {"events": [bad_ev]})[0], 400, bad_ev)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM flag")[0][0], 0)
        # данные копирования не храним (только вид и место); время вне прохождения → время сервера
        self.s_ok(c, "POST", url, {"events": [{"kind": "copy", "at": "1999-01-01T00:00:00Z", "data": {"text": "секрет"}}]})
        r = self.w.q("SELECT at, details_json FROM flag")[0]
        self.assertIsNone(r["details_json"])
        self.assertTrue(r["at"].startswith("20") and not r["at"].startswith("1999"))
        # потолок на прохождение — сверх молча не пишем
        old = flags.FLAGS_PER_RUN_MAX
        flags.FLAGS_PER_RUN_MAX = 5
        self.addCleanup(setattr, flags, "FLAGS_PER_RUN_MAX", old)
        js = self.s_ok(c, "POST", url, {"events": [{"kind": "tab_hidden"}] * 10})
        self.assertEqual(js["stored"], 4)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM flag WHERE run_id = ?", run["id"])[0][0], 5)
        # лимит частоты на студента: 300 событий за 10 мин, дальше 429
        flags.FLAGS_PER_RUN_MAX = old
        self.assertEqual(c.post(url, {"events": [{"kind": "copy"}] * 200})[0], 200)
        st, js = c.post(url, {"events": [{"kind": "copy"}] * 200})
        self.assertEqual(st, 429)
        self.assertEqual(js["error"]["code"] if "error" in js else js.get("code"), "rate_limited")

    def test_old_flags_without_place_and_two_devices(self):
        c = self.student()
        run, b2 = self.start(c)
        uid = self.uid()
        self.w.con.execute("INSERT INTO flag(user_id, run_id, kind, at) VALUES (?, ?, 'tab_hidden', '2026-12-20T10:00:00Z')",
                           (uid, run["id"]))
        self.w.con.execute("INSERT INTO flag(user_id, kind, at, count) VALUES (?, 'two_devices', '2026-12-20T10:00:00Z', 2)", (uid,))
        self.w.con.execute("INSERT INTO flag(user_id, kind, at) VALUES (?, 'copy', '2026-12-20T09:00:00Z')", (uid,))
        self.w.con.commit()
        d = self.card(self.teacher(), uid)
        labels = {f["kind"]: f["place"] for f in d["flags"]}
        wo_no = self.w.bank().wo["wo-1.3"]["no"]
        self.assertEqual(labels["tab_hidden"]["label"], f"{wo_no} · место неизвестно")
        self.assertFalse(labels["tab_hidden"]["known"])
        self.assertIsNone(labels["tab_hidden"]["attemptId"])
        self.assertEqual(labels["two_devices"]["label"], "при входе")
        self.assertEqual({w["key"]: w["label"] for w in d["flagCounts"]["works"]}["login"], "При входе")
        self.assertEqual({w["key"]: w["label"] for w in d["flagCounts"]["works"]}["unknown"], "Место неизвестно")

    def test_coincidences_show_place(self):
        a = self.student()
        b = self.student("52-55", "smirnov", "Смирнов", "Олег")
        for c in (a, b):
            run = self.s_ok(c, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
            nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
            self.w.con.execute("UPDATE attempt SET instance_no = 0 WHERE id = ?", (nx["attempt"]["id"],))
            self.w.con.commit()
            self.s_ok(c, "POST", f"/api/attempts/{nx['attempt']['id']}/answer",
                      {"response": self.w.wrong_response(nx["attempt"]["id"]), "actions": []})
        js = self.teacher().ok("GET", f"/api/t/groups/{self.w.g1}/coincidences?chapter=ch1")
        if not js["rows"]:
            self.skipTest("в мини-банке нет совпадающего неверного ответа")
        wo_no = self.w.bank().wo["wo-1.3"]["no"]
        self.assertEqual({s["place"] for s in js["rows"][0]["students"]}, {f"{wo_no} · задание 1"})

    def test_journal_comment_has_place(self):
        old = config.JOURNAL_MAP_FILE
        self.addCleanup(setattr, config, "JOURNAL_MAP_FILE", old)
        tmp = tempfile.TemporaryDirectory(prefix="ksik-jmap-")
        self.addCleanup(tmp.cleanup)
        mp = Path(tmp.name) / "map.json"
        mp.write_text('{"pr": ["wo-1.3"], "lab": [], "final": ["ch1"]}', encoding="utf-8")
        config.JOURNAL_MAP_FILE = str(mp)
        c = self.student()
        run, b2 = self.start(c)
        self.s_ok(c, "POST", f"/api/runs/{run['id']}/events",
                  {"events": [{"kind": "copy", "attemptId": b2["attempt"]["id"]}, {"kind": "screenshot",
                              "attemptId": b2["attempt"]["id"], "data": {"via": "mac_shift_4"}}]})
        st, body = self.teacher().call("GET", f"/api/t/groups/{self.w.g1}/export.xlsx", raw=True)
        self.assertEqual(st, 200)
        z = zipfile.ZipFile(io.BytesIO(body))
        cm = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("xl/comments"))
        wo_no = self.w.bank().wo["wo-1.3"]["no"]
        self.assertIn(f"Флаг «Копировал»: 1 — {wo_no}, задание 2", cm)
        self.assertIn(f"Флаг «Возможный скриншот»: 1 — {wo_no}, задание 2", cm)


class MigrationV8(Base):
    def test_v7_flags_get_place_and_screenshot_allowed(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "old.db"
            con = db.connect(p)
            for i, m in enumerate(db.MIGRATIONS[:7]):   # до v7 включительно
                if callable(m):
                    m(con)
                else:
                    con.executescript(m)
                con.execute(f"PRAGMA user_version = {i + 1}")
                con.commit()
            con.execute("INSERT INTO study_group(name) VALUES ('52-55')")
            con.execute("INSERT INTO user(login, role, group_id, last_name, first_name, pw_hash, created_at) "
                        "VALUES ('old', 'student', 1, 'Старый', 'Студент', 'x', '2026-01-01T00:00:00Z')")
            con.execute("INSERT INTO bank_version(id, label, loaded_at, sha256, is_current) VALUES (1, 'b', 'x', 'y', 1)")
            con.execute("INSERT INTO run(id, user_id, bank_version_id, mode, chapter_id, work_order_id, variant, started_at) "
                        "VALUES (1, 1, 1, 'train', 'ch1', 'wo-1.3', 1, '2026-12-20T10:00:00Z')")
            con.executemany("INSERT INTO queue(run_id, pos, task_key, variant, is_return) VALUES (1, ?, ?, 1, ?)",
                            [(0, "ch1/wo-1.3/t1", 0), (1, "ch1/wo-1.3/t2", 0), (2, "ch1/wo-1.3/t3", 0), (3, "ch1/wo-1.3/t2", 1)])
            con.execute("INSERT INTO attempt(id, run_id, user_id, queue_pos, task_key, instance_no, variant, attempt_no, is_return, "
                        "shown_at) VALUES (7, 1, 1, 3, 'ch1/wo-1.3/t2', 0, 1, 2, 1, '2026-12-20T10:01:00Z')")
            con.execute("INSERT INTO flag(user_id, run_id, attempt_id, kind, at) VALUES (1, 1, 7, 'copy', '2026-12-20T10:02:00Z')")
            con.execute("INSERT INTO flag(user_id, run_id, kind, at) VALUES (1, 1, 'tab_hidden', '2026-12-20T10:03:00Z')")
            con.commit()
            with self.assertRaises(Exception):   # до v8 вида screenshot нет
                con.execute("INSERT INTO flag(user_id, kind, at) VALUES (1, 'screenshot', 'x')")
            con.rollback()
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))
            rows = con.execute("SELECT id, kind, task_key, task_no FROM flag ORDER BY id").fetchall()
            # возврат задания 2 — номер 2, как у студента (не позиция в очереди)
            self.assertEqual([tuple(r) for r in rows], [(1, "copy", "ch1/wo-1.3/t2", 2), (2, "tab_hidden", None, None)])
            con.execute("INSERT INTO flag(user_id, kind, at, details_json) VALUES (1, 'screenshot', 'x', '{}')")
            with self.assertRaises(Exception):
                con.execute("INSERT INTO flag(user_id, kind, at) VALUES (1, 'nonsense', 'x')")
            self.assertTrue(re.search(r"flag_run", " ".join(r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'flag'"))))
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))   # повторно — ничего
            con.close()

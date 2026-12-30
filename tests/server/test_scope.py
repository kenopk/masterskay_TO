"""Единый кабинет преподавателя: область проверки (CONTRACT.md §11.7) — глава → наряд → задание, период дат.

/t/outline, /t/groups/{g}/table, /frequent-errors, /export.csv и /t/students/{u} с параметрами wo, task, from, to.
"""
import unittest
from datetime import datetime, timezone
from urllib.parse import quote

from server import core
from tests.server.helpers import PW, Client, login
from tests.server.test_api import Base

T1 = "ch1/wo-1.3/t1"


def at(*a):
    d = datetime(*a, tzinfo=timezone.utc)
    return lambda: d


class Scope(Base):
    def setUp(self):
        super().setUp()
        t = self.teacher()
        lst = [{"last": "Ёлкина", "first": "Анна", "login": "elkina.a"}, {"last": "Жуков", "first": "Пётр", "login": "zhukov.p"},
               {"last": "Яковлев", "first": "Семён", "login": "yakovlev.s"}]
        created = t.ok("POST", f"/api/t/groups/{self.w.g1}/students", {"students": lst})["created"]
        self.ids = {c["login"]: c["id"] for c in created}
        for c in created:
            cl = Client()
            cl.post("/api/auth/login", {"group": "52-55", "login": c["login"], "password": c["tempPassword"]})
            cl.ok("POST", "/api/auth/change-password", {"oldPassword": c["tempPassword"], "newPassword": PW})
        # Ёлкина — 20.12 (UTC 10:00 = 13:00 МСК), Жуков — 20.12 22:30 UTC = 21.12 01:30 МСК (граница суток по Москве)
        core.clock = at(2026, 12, 20, 10, 0)
        self.play_wo(login("52-55", "elkina.a"), "wo-1.3", wrong_first=2)
        core.clock = at(2026, 12, 20, 22, 30)
        self.play_wo(login("52-55", "zhukov.p"), "wo-1.3", wrong_first=1)
        core.clock = at(2026, 12, 22, 9, 0)
        self.t = self.teacher()

    def logins(self, path):
        return [r["student"]["login"] for r in self.t.ok("GET", path)["rows"]]

    def test_outline(self):
        o = self.t.ok("GET", "/api/t/outline")
        ch = o["chapters"][0]
        self.assertEqual((ch["id"], ch["available"]), ("ch1", True))
        self.assertEqual([w["id"] for w in ch["workOrders"]], ["wo-1.1", "wo-1.2", "wo-1.3"])
        wo13 = ch["workOrders"][2]
        self.assertEqual([t["key"] for t in wo13["tasks"]], [T1, "ch1/wo-1.3/t2"])
        self.assertEqual(set(wo13["tasks"][0]), {"key", "no", "title", "type", "engine"})
        self.assertIsInstance(o["soon"], list)
        self.assertEqual(login("52-55", "elkina.a").get("/api/t/outline")[0], 403)

    def test_table_levels(self):
        ch = self.t.ok("GET", "/api/t/groups/all/table?chapter=ch1")
        self.assertEqual((ch["level"], ch["scope"]["wo"]), ("chapter", None))
        wo = self.t.ok("GET", "/api/t/groups/all/table?chapter=ch1&wo=wo-1.3")
        self.assertEqual(wo["level"], "wo")
        self.assertEqual([(c["id"], c["kind"]) for c in wo["columns"]], [(T1, "task"), ("ch1/wo-1.3/t2", "task")])
        self.assertEqual(wo["total"], 3)
        r = {x["student"]["login"]: x for x in wo["rows"]}
        e = r["elkina.a"]["cells"][T1]
        self.assertEqual((e["status"], e["attempts"], e["firstTryPct"], e["correct"]), ("closed", 3, 0, 1))
        self.assertTrue(e["closedAt"] and e["lastAt"])
        self.assertEqual(r["zhukov.p"]["cells"][T1]["attempts"], 2)
        self.assertEqual(r["zhukov.p"]["cells"]["ch1/wo-1.3/t2"]["firstTryPct"], 100)
        self.assertEqual(r["yakovlev.s"]["cells"][T1]["status"], "not_started")
        self.assertEqual(r["elkina.a"]["cells"]["wo"]["status"], "closed")
        self.assertEqual((r["elkina.a"]["progressPct"], r["yakovlev.s"]["progressPct"]), (100, 0))
        # задание: по студентам — попыток, верно с первой, последний ответ, дата, ссылка на разбор
        tk = self.t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1&task={quote(T1)}")
        self.assertEqual((tk["level"], tk["scope"]["wo"]), ("task", "wo-1.3"))  # наряд выводится из задания
        r = {x["student"]["login"]: x for x in tk["rows"]}
        st = r["elkina.a"]["task"]
        self.assertEqual((st["attempts"], st["firstTry"], st["lastResult"], st["hintMax"]), (3, False, "correct", 2))
        self.assertTrue(st["lastAnswer"] and st["lastAt"] and st["solvedAt"])
        det = self.t.ok("GET", f"/api/t/attempts/{st['lastAttemptId']}")["attempt"]
        self.assertEqual(det["taskKey"], T1)
        self.assertEqual(r["yakovlev.s"]["task"]["attempts"], 0)
        self.assertIsNone(r["yakovlev.s"]["task"]["firstTry"])
        # последний ответ — словами (зоны, куда кликнул), без ключа ответа
        z = r["zhukov.p"]["task"]
        self.assertEqual((z["attempts"], z["firstTry"]), (2, False))

    def test_period_by_moscow_days(self):
        q = "/api/t/groups/all/table?chapter=ch1"
        self.assertEqual(self.logins(q + "&from=2026-12-20&to=2026-12-20"), ["elkina.a"])
        self.assertEqual(self.logins(q + "&from=2026-12-21"), ["zhukov.p"])  # 22:30 UTC = 01:30 МСК 21.12
        self.assertEqual(self.logins(q + "&to=2026-12-21"), ["elkina.a", "zhukov.p"])
        self.assertEqual(self.logins(q + "&from=2026-12-22"), [])
        self.assertEqual(self.logins(q + "&wo=wo-1.3&from=2026-12-21&to=2026-12-31"), ["zhukov.p"])
        self.assertEqual(self.logins(q + "&wo=wo-1.1"), ["elkina.a", "zhukov.p", "yakovlev.s"])  # без периода — все
        for bad in ("&wo=wo-9", "&task=ch1/wo-1.1/t1&wo=wo-1.3", "&task=nope", "&from=2026-13-01", "&from=20261201",
                    "&from=2026-12-22&to=2026-12-01"):
            self.assertEqual(self.t.get(q + bad)[0], 400, bad)

    def test_frequent_errors_and_student_by_scope(self):
        g = f"/api/t/groups/{self.w.g1}/frequent-errors?chapter=ch1"
        self.assertEqual([r["taskKey"] for r in self.t.ok("GET", g + f"&task={quote(T1)}")["rows"]], [T1])
        self.assertEqual(self.t.ok("GET", g + "&wo=wo-1.1")["rows"], [])
        fe = self.t.ok("GET", g + "&from=2026-12-21")["rows"]
        self.assertEqual(fe[0]["wrongStudents"], 1)  # только Жуков
        self.assertEqual(self.t.ok("GET", g + "&task=" + quote(T1))["scope"]["level"], "task")
        d = self.t.ok("GET", f"/api/t/students/{self.ids['elkina.a']}?chapter=ch1&task={quote(T1)}")
        self.assertEqual({a["taskKey"] for a in d["attempts"]}, {T1})
        self.assertEqual(len(d["attempts"]), 3)
        self.assertEqual(self.t.ok("GET", f"/api/t/students/{self.ids['elkina.a']}?chapter=ch1&from=2026-12-21")["attempts"], [])

    def test_csv_by_scope(self):
        base = f"/api/t/groups/{self.w.g1}/export.csv?chapter=ch1"
        st, raw = self.t.call("GET", base + "&wo=wo-1.3", raw=True)
        self.assertEqual(st, 200)
        lines = [x for x in raw.decode("utf-8-sig").split("\r\n") if x]
        self.assertTrue(lines[0].startswith("ФИО;Группа;Логин;Вариант;№1: попыток;№1: верно с 1-й;№1: решено;№2: попыток"))
        self.assertIn("Работа 1.3: статус", lines[0])
        self.assertIn("ksik-52-55-wo-1.3-grades.csv", self.t.header("Content-Disposition"))
        elk = next(x for x in lines if x.startswith("Ёлкина"))
        self.assertRegex(elk, r";3;нет;\d\d\.\d\d\.\d{4} \d\d:\d\d;")
        st, raw = self.t.call("GET", base + f"&task={quote(T1)}&from=2026-12-21", raw=True)
        lines = [x for x in raw.decode("utf-8-sig").split("\r\n") if x]
        self.assertIn("Последний ответ", lines[0])
        self.assertEqual(len(lines), 2)  # период: только Жуков
        self.assertTrue(lines[1].startswith("Жуков"))
        self.assertIn("wo-1.3-t1-2026-12-21_-grades.csv", self.t.header("Content-Disposition"))
        st, raw = self.t.call("GET", base + f"&kind=attempts&task={quote(T1)}", raw=True)
        rows = [x for x in raw.decode("utf-8-sig").split("\r\n") if x][1:]
        self.assertEqual(len(rows), 3 + 2)  # попытки только этого задания


if __name__ == "__main__":
    unittest.main()

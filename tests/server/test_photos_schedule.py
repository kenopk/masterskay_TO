"""§14: без повторов фото, «Пройти наряд заново», расписание открытия/закрытия работ, миграция v3→v4.

Время подменяется через core.clock (без sleep). Мини-банк заморожен на одном фото на задание, поэтому для проверки
выбора невиденного фото в банк в памяти добавляются копии снимка board-atx (те же зоны, другой id)."""
from __future__ import annotations

import copy
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from server import bank as bankmod
from server import core, db, photos
from tests.server.helpers import login
from tests.server.test_api import Base


def at(*a):
    t = datetime(*a, tzinfo=timezone.utc)
    return lambda: t


def add_photo_copies(b, key: str, n: int) -> list[str]:
    """n новых экземпляров задания key на копиях фото первого экземпляра (те же зоны и ответ)."""
    base = b.items[(key, 0)]
    pid = base["photo"]
    ids = []
    for i in range(1, n + 1):
        new = f"{pid}-copy{i}"
        if new not in b.photos:
            b.photos[new] = {**copy.deepcopy(b.photos[pid]), "id": new}
            b.zones[new] = copy.deepcopy(b.zones[pid])
        inst = max(b.instances[key]) + 1
        b.items[(key, inst)] = {**copy.deepcopy(base), "photo": new}
        b.instances[key].append(inst)
        ids.append(new)
    return ids


class Photos(Base):
    WO = "wo-1.3"
    T1, T2 = "ch1/wo-1.3/t1", "ch1/wo-1.3/t2"

    def shown_photos(self, user_login: str) -> list[tuple]:
        return [(r["task_key"], self.w.bank().item(r["task_key"], r["instance_no"])["photo"], r["photo_repeat"], r["pass_no"])
                for r in self.w.q("SELECT a.task_key, a.instance_no, a.photo_repeat, r.pass_no FROM attempt a "
                                  "JOIN run r ON r.id = a.run_id JOIN user u ON u.id = a.user_id WHERE u.login = ? "
                                  "ORDER BY a.id", user_login)]

    def test_choose_pure(self):
        import random
        b = self.w.bank()
        add_photo_copies(b, self.T1, 3)
        pool = {"board-atx", "board-atx-copy1", "board-atx-copy2", "board-atx-copy3"}
        # §14.1а: ничего не видел — случайный экземпляр с фото, не зависящий от варианта
        got = {b.item(self.T1, photos.choose(b, self.T1, 17, {}, rng=random.Random(k))[0])["photo"] for k in range(40)}
        self.assertEqual(got, pool)
        self.assertFalse(photos.choose(b, self.T1, 17, {})[2])
        # фото видел — только невиденные
        seen = {"board-atx": "2026-12-20T10:00:00Z"}
        for k in range(20):
            a = photos.choose(b, self.T1, 17, seen, rng=random.Random(k))
            self.assertFalse(a[2])
            self.assertNotEqual(b.item(self.T1, a[0])["photo"], "board-atx")
        # всё видел — наименее давно показанное, с отметкой «повтор»
        allseen = {"board-atx": "2026-12-21T10:00:00Z", "board-atx-copy1": "2026-12-20T09:00:00Z",
                   "board-atx-copy2": "2026-12-22T10:00:00Z", "board-atx-copy3": "2026-12-21T11:00:00Z"}
        inst, _v, rep = photos.choose(b, self.T1, 17, allseen)
        self.assertTrue(rep)
        self.assertEqual(b.item(self.T1, inst)["photo"], "board-atx-copy1")
        # задание без фото — как раньше (экземпляр варианта)
        self.assertEqual(photos.choose(b, "ch1/wo-1.2/t2", 5, allseen)[2], False)

    def test_unseen_across_tasks_retakes_then_least_recent_with_report(self):
        b = self.w.bank()
        add_photo_copies(b, self.T1, 2)
        add_photo_copies(b, self.T2, 2)    # на оба задания — 3 общих фото (board-atx, -copy1, -copy2)
        t = self.teacher()
        core.clock = at(2026, 12, 23, 9, 0)
        s = self.student()
        # первое прохождение: у t1 и t2 одно и то же фото варианта — t2 получает невиденное
        self.assertEqual(self.play_wo(s, self.WO, wrong_first=1)["status"], "closed")
        p1 = self.shown_photos("ivanov")
        firsts = [(k, ph) for k, ph, rep, ps in p1]
        t1_photo = firsts[0][1]
        self.assertEqual(firsts[0][0], self.T1)
        # ошибка на t1 → повтор того же экземпляра (то же фото — не новый показ), затем t2 — другое фото
        self.assertEqual({ph for k, ph, rep, ps in p1 if k == self.T1}, {t1_photo})
        t2_photo = next(ph for k, ph, rep, ps in p1 if k == self.T2)
        self.assertNotEqual(t2_photo, t1_photo)
        self.assertTrue(all(rep == 0 for *_x, rep, _p in p1))
        # «Пройти заново»: снова ни одного виденного фото, пока они есть
        core.clock = at(2026, 12, 23, 10, 0)
        r2 = self.s_ok(s, "POST", f"/api/work-orders/{self.WO}/retake", {})["run"]
        self.assertEqual((r2["pass"], r2["status"]), (2, "in_progress"))
        o = self.s_ok(s, "POST", f"/api/runs/{r2['id']}/open", {"no": 1})
        a1 = o["attempt"]
        self.assertNotIn(a1["photo"]["id"], {t1_photo, t2_photo})
        self.s_ok(s, "POST", f"/api/attempts/{a1['id']}/answer", {"response": self.w.correct_response(a1["id"]), "actions": []})
        # три фото пула видены — t2 получает наименее давно показанное (из первого прохождения, 09:00) и отметку «повтор фото»
        core.clock = at(2026, 12, 23, 10, 5)
        o = self.s_ok(s, "POST", f"/api/runs/{r2['id']}/open", {"no": 2})
        rep_photo = o["attempt"]["photo"]["id"]
        self.assertIn(rep_photo, {t1_photo, t2_photo})
        last = self.w.q("SELECT photo_repeat FROM attempt WHERE id = ?", o["attempt"]["id"])[0][0]
        self.assertEqual(last, 1)
        # отчёт преподавателю: карточка студента — счётчик, строки попыток — отметка и номер прохождения
        self.s_ok(s, "POST", f"/api/attempts/{o['attempt']['id']}/answer",
                  {"response": self.w.correct_response(o["attempt"]["id"]), "actions": []})
        uid = self.w.q("SELECT id FROM user WHERE login = 'ivanov'")[0][0]
        card = t.ok("GET", f"/api/t/students/{uid}?chapter=ch1")
        self.assertEqual((card["photos"]["seen"], card["photos"]["repeats"]), (3, 1))
        self.assertEqual(card["photos"]["repeatTasks"], [self.T2])
        self.assertEqual(card["photos"]["lastRepeatAt"], "2026-12-23T10:05:00Z")
        rows = card["attempts"]
        self.assertEqual([x["pass"] for x in rows][-2:], [2, 2])
        self.assertEqual([x["photoRepeat"] for x in rows], [False] * (len(rows) - 1) + [True])
        seen = self.w.q("SELECT photo_id, times FROM photo_seen WHERE user_id = ? ORDER BY photo_id", uid)
        self.assertEqual({x[0]: x[1] for x in seen}, {"board-atx": 1, "board-atx-copy1": 1, "board-atx-copy2": 1, rep_photo: 2})
        self.assert_no_answers()

    def test_reentry_gives_new_random_photo_until_pool_exhausted(self):
        """§14.1а: 10 входов подряд в наряд (открыл — вышел, не отвечая) → 10 разных первых фото; черновик сохраняет фото;
        невиденные кончились — повтор наименее давно показанного с отметкой."""
        b = self.w.bank()
        add_photo_copies(b, self.T1, 11)   # 12 фото на задание 1
        s = self.student()
        firsts = []
        for k in range(10):
            core.clock = at(2026, 12, 23, 9, k)
            run = self.s_ok(s, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
            o = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})
            firsts.append(o["attempt"]["photo"]["id"])
        self.assertEqual(len(set(firsts)), 10, firsts)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt WHERE photo_repeat = 1")[0][0], 0)
        # одно и то же прохождение (прогресс не теряется), одна попытка на номер
        self.assertEqual(self.w.q("SELECT COUNT(DISTINCT run_id), COUNT(*) FROM attempt WHERE task_key = ?", self.T1)[0][:], (1, 1))
        # черновик ответа — при новом входе фото то же
        aid = o["attempt"]["id"]
        self.s_ok(s, "PUT", f"/api/attempts/{aid}/draft", {"response": self.w.wrong_response(aid)})
        core.clock = at(2026, 12, 23, 9, 30)
        run = self.s_ok(s, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        o2 = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})
        self.assertEqual(o2["attempt"]["photo"]["id"], firsts[-1])
        self.s_ok(s, "PUT", f"/api/attempts/{aid}/draft", {"response": None})
        # ещё 2 входа — оставшиеся 2 невиденных, затем повтор самого давнего (первого)
        for k in range(2):
            core.clock = at(2026, 12, 23, 10, k)
            run = self.s_ok(s, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
            firsts.append(self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})["attempt"]["photo"]["id"])
        self.assertEqual(len(set(firsts)), 12)
        core.clock = at(2026, 12, 23, 11, 0)
        run = self.s_ok(s, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        rep = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})["attempt"]["photo"]["id"]
        self.assertEqual(rep, firsts[0])
        self.assertEqual(self.w.q("SELECT photo_repeat FROM attempt WHERE task_key = ?", self.T1)[0][0], 1)

    def test_return_after_error_and_exam_use_unseen(self):
        b = self.w.bank()
        add_photo_copies(b, self.T1, 3)
        add_photo_copies(b, self.T2, 3)
        s = self.student()
        run = self.s_ok(s, "POST", f"/api/work-orders/{self.WO}/run", {})["run"]
        o = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})
        aid = o["attempt"]["id"]
        shown = {o["attempt"]["photo"]["id"]}
        for _ in range(3):  # три ошибки → возврат другим вариантом под тем же номером
            r = self.s_ok(s, "POST", f"/api/attempts/{aid}/answer", {"response": self.w.wrong_response(aid), "actions": []})
            aid = (r.get("retry") or {}).get("attemptId")
        self.assertTrue(r["requeued"])
        back = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})
        self.assertTrue(back["attempt"]["isReturn"])
        self.assertNotIn(back["attempt"]["photo"]["id"], shown)
        # аттестация: вопрос wo-1.3/t2 тоже берёт невиденное фото
        shown |= {back["attempt"]["photo"]["id"]}
        t = self.teacher()
        code = t.ok("POST", "/api/t/attestation-codes", {"groupId": self.w.g1, "chapterId": "ch1"})["code"]
        ex = self.s_ok(s, "POST", "/api/attestation/join", {"code": code})["exam"]
        for no in range(1, ex["total"] + 1):
            o = self.s_ok(s, "POST", f"/api/runs/{ex['runId']}/open", {"no": no})
            if o["attempt"]["photo"]:
                self.assertNotIn(o["attempt"]["photo"]["id"], shown)
                shown.add(o["attempt"]["photo"]["id"])
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt WHERE photo_repeat = 1")[0][0], 0)


class Retake(Base):
    def setUp(self):
        super().setUp()
        from server import locks   # §17 закрытие на 80 % проверяет test_lock.py; здесь — лимит «Пройти заново»
        self.addCleanup(setattr, locks, "LOCK_PCT", locks.LOCK_PCT)
        locks.LOCK_PCT = 101

    def put(self, t, group, rows=(), **extra):
        return t.ok("PUT", "/api/t/schedule", {"group": group, "chapter": "ch1", "rows": list(rows), **extra})

    def test_retake_limit_journal_and_rights(self):
        core.clock = at(2026, 12, 23, 9, 0)
        s = self.student()
        # не закрыт — заново нельзя
        self.s_ok(s, "POST", "/api/work-orders/wo-1.1/run", {})
        st, js = s.post("/api/work-orders/wo-1.1/retake", {})
        self.assertEqual((st, js["error"]["code"]), (409, "conflict"))
        first = self.play_wo(s, "wo-1.1", wrong_first=1)
        self.assertEqual((first["status"], first["pass"], first["firstTryPct"]), ("closed", 1, 0))
        card = next(w for sec in self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]["sections"] for w in sec["workOrders"]
                    if w["id"] == "wo-1.1")
        self.assertEqual(card["retake"], {"used": 0, "limit": 3, "left": 3, "available": True})
        # «Начать» по закрытому наряду не начинает заново — отдаёт итог
        self.assertEqual(self.s_ok(s, "POST", "/api/work-orders/wo-1.1/run", {})["run"]["id"], first["id"])
        for k in (2, 3, 4):
            core.clock = at(2026, 12, 23, 9, 10 * k)
            r = self.s_ok(s, "POST", "/api/work-orders/wo-1.1/retake", {})["run"]
            self.assertEqual(r["pass"], k)
            self.assertEqual(self.s_ok(s, "POST", "/api/work-orders/wo-1.1/retake", {})["run"]["id"], r["id"])  # повтор — тот же
            self.assertEqual(self.s_ok(s, "POST", "/api/work-orders/wo-1.1/run", {})["run"]["id"], r["id"])
            self.assertEqual(self.play_wo(s, "wo-1.1")["firstTryPct"], 100)
        st, js = s.post("/api/work-orders/wo-1.1/retake", {})
        self.assertEqual((st, js["error"]["code"], js["error"]["retake"]["used"]), (409, "conflict", 3))
        # результат первой сдачи остаётся в журнале (0 % с первой попытки), перепрохождения — отдельно
        card = next(w for sec in self.s_ok(s, "GET", "/api/chapters/ch1")["chapter"]["sections"] for w in sec["workOrders"]
                    if w["id"] == "wo-1.1")
        self.assertEqual((card["firstTryPct"], card["closedAt"]), (0, "2026-12-23T09:00:00Z"))
        self.assertEqual([(p["no"], p["status"], p["firstTryPct"]) for p in card["passes"]],
                         [(1, "closed", 0), (2, "closed", 100), (3, "closed", 100), (4, "closed", 100)])
        self.assertEqual(card["retake"]["available"], False)
        t = self.teacher()
        row = t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")["rows"][0]
        self.assertEqual(row["cells"]["wo-1.1"]["firstTryPct"], 0)
        # преподаватель меняет лимит: группе — 5, значит ещё можно
        self.assertEqual(self.put(t, self.w.g1, retakes=5)["schedule"]["retakes"]["effective"], 5)
        self.assertEqual(self.s_ok(s, "POST", "/api/work-orders/wo-1.1/retake", {})["run"]["pass"], 5)
        self.assertEqual(t.call("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1", "rows": [], "retakes": 11})[0], 400)
        # чужая группа и студент — нельзя
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.call("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1", "rows": [], "retakes": 0})[0], 403)
        self.assertEqual(s.call("GET", "/api/t/schedule?group=all&chapter=ch1")[0], 403)
        # «для всех моих групп»: 0 — у другой группы перепройти нельзя
        self.put(t, "all", retakes=0)
        s2 = self.student("53-55", "petrova", "Петрова", "Ольга")
        self.play_wo(s2, "wo-1.1")
        self.assertEqual(s2.post("/api/work-orders/wo-1.1/retake", {})[0], 409)
        self.assertTrue(self.w.q("SELECT 1 FROM audit_log WHERE action = 'wo_retake'"))


class Schedule(Base):
    def put(self, t, group, rows=(), **extra):
        return t.ok("PUT", "/api/t/schedule", {"group": group, "chapter": "ch1", "rows": list(rows), **extra})

    def wo_card(self, c, wo):
        return next(w for sec in self.s_ok(c, "GET", "/api/chapters/ch1")["chapter"]["sections"] for w in sec["workOrders"]
                    if w["id"] == wo)

    def test_open_date_close_and_403(self):
        core.clock = at(2026, 12, 23, 9, 0)
        t = self.teacher()
        s = self.student()
        r = self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "state": "date", "opensAt": "2026-12-25T06:00:00.000Z",
                                     "closesAt": "2026-12-26T15:00:00Z"}])
        row = next(x for x in r["schedule"]["rows"] if x["target"] == "wo-1.3")
        self.assertEqual(row["rule"], {"state": "date", "opensAt": "2026-12-25T06:00:00Z", "closesAt": "2026-12-26T15:00:00Z"})
        self.assertEqual(row["effective"]["state"], "locked")
        self.assertEqual(r["schedule"]["timeZone"], "Europe/Moscow")
        acc = self.wo_card(s, "wo-1.3")["access"]
        self.assertEqual(acc, {"state": "locked", "opensAt": "2026-12-25T06:00:00Z", "closesAt": "2026-12-26T15:00:00Z"})
        st, js = s.post("/api/work-orders/wo-1.3/run", {})
        self.assertEqual((st, js["error"]["code"], js["error"]["opensAt"]), (403, "closed", "2026-12-25T06:00:00Z"))
        self.assertIn("25.12.2026 в 09:00", js["error"]["message"])   # по Москве, независимо от браузера
        # другие наряды открыты; другая группа не задета
        self.assertEqual(self.wo_card(s, "wo-1.1")["access"]["state"], "open")
        s2 = self.student("53-55", "petrova", "Петрова", "Ольга")
        self.assertEqual(self.wo_card(s2, "wo-1.3")["access"]["state"], "open")
        # время сервера дошло — открыт (сессии за двое суток истекли — входим снова)
        core.clock = at(2026, 12, 25, 6, 0)
        s, t = login("", "ivanov"), self.teacher()
        run = self.s_ok(s, "POST", "/api/work-orders/wo-1.3/run", {})["run"]
        o = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})
        a1 = o["attempt"]["id"]
        self.s_ok(s, "PUT", f"/api/attempts/{a1}/draft", {"response": self.w.wrong_response(a1)})
        # дата закрытия прошла — закрыт посреди наряда: задания не выдаются, ответ не принимается, прогресс цел
        core.clock = at(2026, 12, 26, 15, 0)
        s, t = login("", "ivanov"), self.teacher()
        self.assertEqual(self.wo_card(s, "wo-1.3")["access"]["state"], "closed")
        for method, path, body in (("POST", f"/api/runs/{run['id']}/open", {"no": 1}), ("POST", f"/api/runs/{run['id']}/next", {}),
                                   ("PUT", f"/api/attempts/{a1}/draft", {"response": None}),
                                   ("POST", f"/api/attempts/{a1}/answer", {"response": self.w.correct_response(a1), "actions": []})):
            st, js = s.call(method, path, body)
            self.assertEqual((st, js["error"]["code"]), (403, "closed"), path)
        self.assertEqual(self.w.q("SELECT COUNT(*) FROM attempt WHERE answered_at IS NOT NULL")[0][0], 0)
        # «Открыть сейчас» — продолжает с того же места, черновик на месте
        self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "state": "open"}])
        o = self.s_ok(s, "POST", f"/api/runs/{run['id']}/open", {"no": 1})
        self.assertEqual((o["attempt"]["id"], o["draft"]), (a1, self.w.wrong_response(a1)))
        # «Закрыть сейчас»
        core.clock = at(2026, 12, 26, 16, 0)
        r = self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "state": "closed"}])
        self.assertEqual(next(x for x in r["schedule"]["rows"] if x["target"] == "wo-1.3")["rule"],
                         {"state": "closed", "opensAt": None, "closesAt": "2026-12-26T16:00:00Z"})
        self.assertEqual(s.post(f"/api/runs/{run['id']}/next", {})[0], 403)
        # повторное «закрыть» — без изменений (дата закрытия не сдвигается)
        core.clock = at(2026, 12, 26, 17, 0)
        self.assertEqual(self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "state": "closed"}])["changed"], 0)
        # убрать правило (null) — открыт, как без расписания
        s = login("", "ivanov")
        self.put(t, self.w.g1, [{"kind": "wo", "target": "wo-1.3", "state": None}])
        self.assertEqual(self.wo_card(s, "wo-1.3")["access"]["state"], "open")
        acts = [json.loads(x[0]) for x in self.w.q("SELECT details_json FROM audit_log WHERE action = 'schedule_set'")]
        self.assertEqual(len(acts), 4)
        self.assertEqual(acts[0]["changes"][0]["to"]["state"], "date")
        self.assert_no_answers()

    def test_default_vs_group_rights_validation(self):
        core.clock = at(2026, 12, 23, 9, 0)
        t = self.teacher()
        s1 = self.student()
        s2 = self.student("53-55", "petrova", "Петрова", "Ольга")
        self.put(t, "all", [{"kind": "wo", "target": "wo-1.1", "state": "closed"}])
        self.put(t, self.w.g2, [{"kind": "wo", "target": "wo-1.1", "state": "open"}])   # групповое главнее
        self.assertEqual(self.wo_card(s1, "wo-1.1")["access"]["state"], "closed")
        self.assertEqual(self.wo_card(s2, "wo-1.1")["access"]["state"], "open")
        g = t.ok("GET", f"/api/t/schedule?group={self.w.g1}&chapter=ch1")["schedule"]
        row = next(x for x in g["rows"] if x["target"] == "wo-1.1")
        self.assertEqual((row["rule"], row["inherited"]["state"], row["source"]), (None, "closed", "default"))
        # студент другой группы преподавателя-2 не задет его правилом по умолчанию
        s3 = self.student("54-55", "sidorov", "Сидоров", "Пётр")
        self.assertEqual(self.wo_card(s3, "wo-1.1")["access"]["state"], "open")
        # права
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.call("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1",
                                                             "rows": [{"kind": "wo", "target": "wo-1.1", "state": "open"}]})[0], 403)
        self.assertEqual(t2.call("GET", f"/api/t/schedule?group={self.w.g1}&chapter=ch1")[0], 403)
        self.assertEqual(s1.call("PUT", "/api/t/schedule", {"group": "all", "chapter": "ch1", "rows": []})[0], 403)
        # проверки ввода
        bad = [{"kind": "wo", "target": "wo-1.3", "state": "date"},
               {"kind": "wo", "target": "wo-1.3", "state": "date", "opensAt": "25.12.2026 09:00"},
               {"kind": "wo", "target": "wo-1.3", "state": "date", "opensAt": "2026-12-25T06:00:00Z", "closesAt": "2026-12-25T05:00:00Z"},
               {"kind": "wo", "target": "wo-9.9", "state": "open"},
               {"kind": "wo", "target": "wo-1.3", "state": "later"}]
        for it in bad:
            self.assertEqual(t.call("PUT", "/api/t/schedule", {"group": self.w.g1, "chapter": "ch1", "rows": [it]})[0], 400, it)
        # «Открывать по одному наряду в 2 дня» — набор правил «откроется» (клиент считает даты)
        rows = [{"kind": "wo", "target": w, "state": "date", "opensAt": f"2026-12-{24 + 2 * i}T06:00:00Z"}
                for i, w in enumerate(("wo-1.1", "wo-1.2", "wo-1.3"))]
        r = self.put(t, self.w.g1, rows)
        self.assertEqual(r["changed"], 3)
        self.assertEqual([x["effective"]["opensAt"] for x in r["schedule"]["rows"] if x["kind"] == "wo"],
                         ["2026-12-24T06:00:00Z", "2026-12-26T06:00:00Z", "2026-12-28T06:00:00Z"])

    def test_exam_closed_join_and_autofinish(self):
        core.clock = at(2026, 12, 23, 9, 0)
        t = self.teacher()
        s = self.student()
        self.put(t, self.w.g1, [{"kind": "exam", "target": "ch1", "state": "closed"}])
        code = t.ok("POST", "/api/t/attestation-codes", {"groupId": self.w.g1, "chapterId": "ch1"})["code"]
        st, js = s.post("/api/attestation/join", {"code": code})
        self.assertEqual((st, js["error"]["code"]), (403, "closed"))
        ch = self.s_ok(s, "GET", "/api/chapters")["chapters"][0]
        self.assertEqual((ch["attestation"]["available"], ch["attestation"]["access"]["state"]), (False, "closed"))
        self.put(t, self.w.g1, [{"kind": "exam", "target": "ch1", "state": "open"}])
        ex = self.s_ok(s, "POST", "/api/attestation/join", {"code": code})["exam"]
        o = self.s_ok(s, "POST", f"/api/runs/{ex['runId']}/open", {"no": 1})
        self.s_ok(s, "PUT", f"/api/attempts/{o['attempt']['id']}/draft", {"response": self.w.correct_response(o["attempt"]["id"])})
        # закрыли во время сдачи — аттестация сдаётся сама с имеющимися ответами, дата = момент закрытия
        core.clock = at(2026, 12, 23, 9, 10)
        self.put(t, self.w.g1, [{"kind": "exam", "target": "ch1", "state": "closed"}])
        core.clock = at(2026, 12, 23, 9, 30)
        t.ok("GET", f"/api/t/groups/{self.w.g1}/table?chapter=ch1")     # любой запрос — кабинет тоже
        ea = self.w.q("SELECT finished_at, auto_finished FROM exam_attempt")[0]
        self.assertEqual((ea["finished_at"], ea["auto_finished"]), ("2026-12-23T09:10:00Z", 1))
        res = self.s_ok(s, "GET", f"/api/attestation/{ex['id']}")["result"]
        self.assertEqual(res["correct"], 1)
        self.assertEqual(s.call("PUT", f"/api/attempts/{o['attempt']['id']}/draft", {"response": None})[0], 409)


class MigrationV4(unittest.TestCase):
    def test_v3_to_v4_backfills_seen_photos(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "old.db"
            con = db.connect(p)
            con.executescript(db.SCHEMA_V1)
            con.execute("PRAGMA user_version = 1")
            con.commit()
            db.MIGRATIONS[1](con)
            db.MIGRATIONS[2](con)
            con.execute("PRAGMA user_version = 3")
            con.commit()
            con.execute("INSERT INTO bank_version(id, label, loaded_at, sha256, is_current) VALUES (1, 'b', 'x', 'y', 1)")
            con.execute("INSERT INTO task(bank_version_id, key, chapter_id, work_order_id, type, engine, meta_json) "
                        "VALUES (1, 'ch1/wo-1.3/t1', 'ch1', 'wo-1.3', 'T01', 'find', '{}')")
            for n, ph in ((0, "mb-a"), (1, "mb-b"), (2, None)):
                con.execute("INSERT INTO item VALUES (1, 'ch1/wo-1.3/t1', ?, ?, '{}', '{}')", (n, ph))
            con.execute("INSERT INTO study_group(id, name) VALUES (1, '52-55')")
            con.execute("INSERT INTO user(id, login, role, group_id, last_name, first_name, pw_hash, created_at) "
                        "VALUES (1, 'ivanov', 'student', 1, 'Иванов', 'Иван', 'h', 'x')")
            con.execute("INSERT INTO run(id, user_id, bank_version_id, mode, chapter_id, work_order_id, variant, started_at) "
                        "VALUES (1, 1, 1, 'train', 'ch1', 'wo-1.3', 7, '2026-12-22T10:00:00Z')")
            for aid, inst, tm in ((1, 0, "2026-12-22T10:01:00Z"), (2, 0, "2026-12-22T10:02:00Z"), (3, 1, "2026-12-22T10:03:00Z"),
                                  (4, 2, "2026-12-22T10:04:00Z")):
                con.execute("INSERT INTO attempt(id, run_id, user_id, queue_pos, task_key, instance_no, variant, attempt_no, "
                            "shown_at) VALUES (?, 1, 1, ?, 'ch1/wo-1.3/t1', ?, 7, 1, ?)", (aid, 0 if inst == 0 else aid, inst, tm))
            con.commit()
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))
            seen = [tuple(x) for x in con.execute("SELECT photo_id, first_at, last_at, times FROM photo_seen ORDER BY photo_id")]
            self.assertEqual(seen, [("mb-a", "2026-12-22T10:01:00Z", "2026-12-22T10:02:00Z", 1),
                                    ("mb-b", "2026-12-22T10:03:00Z", "2026-12-22T10:03:00Z", 1)])
            self.assertEqual(con.execute("SELECT pass_no FROM run WHERE id = 1").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT photo_repeat FROM attempt WHERE id = 1").fetchone()[0], 0)
            with self.assertRaises(sqlite3.IntegrityError):   # «откроется» без даты
                con.execute("INSERT INTO schedule(group_id, kind, target, state, set_at) VALUES (1, 'wo', 'wo-1.3', 'date', 'x')")
            with self.assertRaises(sqlite3.IntegrityError):   # группа ИЛИ преподаватель
                con.execute("INSERT INTO schedule(group_id, teacher_id, kind, target, state, set_at) VALUES (1, 1, 'wo', 'wo-1.3', 'open', 'x')")
            con.execute("INSERT INTO schedule(group_id, kind, target, state, set_at) VALUES (1, 'wo', 'wo-1.3', 'open', 'x')")
            with self.assertRaises(sqlite3.IntegrityError):   # одно правило на группу и работу
                con.execute("INSERT INTO schedule(group_id, kind, target, state, set_at) VALUES (1, 'wo', 'wo-1.3', 'closed', 'x')")
            self.assertEqual(db.migrate(con), len(db.MIGRATIONS))
            con.close()


if __name__ == "__main__":
    unittest.main()

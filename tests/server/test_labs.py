"""Раунд «Лабы и интерактив»: стенд (место неисправности, табличные факты), UART (двоичная вместо HEX), серия,
порядок, построй кадр, выбор экземпляра серии без повтора фото. Мини-банк tests/fixtures/content; новые поля
добавляются в банк в памяти (как в test_photos_schedule.py)."""
from __future__ import annotations

import copy
import unittest

from server import checks, photos, play
from server.core import ApiError
from tests.server.test_api import Base

FAULT = {"id": "data", "label": "провода RX/TX у разъёма платы", "poly": [[0.49, 0.27], [0.74, 0.27], [0.74, 0.385], [0.49, 0.385]]}


class Stand(Base):
    def _open_diag(self, c):
        b = self.w.bank()
        for (key, i), item in b.items.items():
            if key == "ch1/wo-1.2/t1":
                item["answer"]["faultZones"] = [copy.deepcopy(FAULT)]
                item["answer"]["facts"]["rx"] = {"text": "Чем: осциллограф на D0 · Должно быть: импульсы 0–5 В · Есть: импульсов нет · Почему: провод не от TX модуля",
                                                 "norm": False}
        run = self.s_ok(c, "POST", "/api/work-orders/wo-1.2/run", {})["run"]
        nx = self.s_ok(c, "POST", f"/api/runs/{run['id']}/next", {})
        self.assertEqual(nx["attempt"]["task"]["engine"], "diag")
        return run, nx["attempt"]

    def test_locate_hit_miss_and_required(self):
        c = self.student()
        run, att = self._open_diag(c)
        aid = att["id"]
        item = self.w.bank().item(att["task"]["key"], self.w.q("SELECT instance_no FROM attempt WHERE id = ?", aid)[0][0])
        for p in item["answer"]["mustInspect"]:
            fact = self.s_ok(c, "POST", f"/api/attempts/{aid}/inspect", {"pointId": p})["fact"]
            if p == "rx":   # текст «Чем · Должно быть · Есть · Почему» разобран в поля таблицы
                self.assertEqual((fact["tool"], fact["expect"], fact["actual"]), ("осциллограф на D0", "импульсы 0–5 В", "импульсов нет"))
                self.assertEqual(fact["why"], "провод не от TX модуля")
        # без найденного места — «не засчитано», код E-DIAG-NOLOCATE, ответ не раскрывается
        r = self.s_ok(c, "POST", f"/api/attempts/{aid}/answer", {"response": self.w.correct_response(aid), "actions": []})
        self.assertEqual((r["result"], r["errorCode"]), ("wrong", "E-DIAG-NOLOCATE"))
        self.assertNotIn("0.49", str(r))
        aid = r["retry"]["attemptId"]
        miss = self.s_ok(c, "POST", f"/api/attempts/{aid}/locate", {"x": 0.05, "y": 0.05})
        self.assertEqual(miss, {"hit": False, "text": "Здесь ошибки нет"})
        hit = self.s_ok(c, "POST", f"/api/attempts/{aid}/locate", {"x": 0.6, "y": 0.3})
        self.assertTrue(hit["hit"])
        self.assertEqual(hit["fact"]["label"], FAULT["label"])
        self.assertNotIn("poly", hit["fact"])
        # после перезагрузки найденное место приходит в bundle.inspected (located + центр зоны)
        b = self.s_ok(c, "POST", f"/api/runs/{run['id']}/open", {"no": 1})
        loc = [f for f in b["inspected"] if f.get("located")]
        self.assertEqual(len(loc), 1)
        self.assertAlmostEqual(loc[0]["at"]["x"], 0.615, places=3)
        r = self.s_ok(c, "POST", f"/api/attempts/{aid}/answer", {"response": self.w.correct_response(aid), "actions": []})
        self.assertEqual(r["result"], "correct")
        # клики по фото попадают в журнал действий (разбор у преподавателя)
        n = self.w.q("SELECT COUNT(*) FROM action WHERE attempt_id = ? AND kind = 'click'", aid)[0][0]
        self.assertEqual(n, 2)

    def test_locate_validation(self):
        c = self.student()
        _, att = self._open_diag(c)
        st, js = c.post(f"/api/attempts/{att['id']}/locate", {"x": 2, "y": 0.5})
        self.assertEqual(st, 400)


class UartHexBin(Base):
    def test_binary_instead_of_hex_explained(self):
        c = self.student()
        run = self.s_ok(c, "POST", "/api/work-orders/wo-1.2/run", {})["run"]
        b = self.s_ok(c, "POST", f"/api/runs/{run['id']}/open", {"no": 2})
        att = b["attempt"]
        self.assertEqual(att["task"]["engine"], "uart")
        bits = att["payload"]["bits"]
        binary = "".join(str(x) for x in reversed(bits))     # верная двоичная запись (старший слева)
        r = self.s_ok(c, "POST", f"/api/attempts/{att['id']}/answer", {"response": {"value": binary}, "actions": []})
        self.assertEqual(r["errorCode"], "E-HEX-BIN")
        v = int(binary, 2)
        self.assertIn(f"0x{v:02X}", r["feedback"]["text"])
        self.assertIn("шестнадцатеричная", r["feedback"]["text"])


class Pure(unittest.TestCase):
    def test_split_fact(self):
        f = play.split_fact("Чем: мультиметр, режим прозвонки · Должно быть: меньше 1 Ом · Есть: 0,2 Ом · Почему: земля общая")
        self.assertEqual(f, {"tool": "мультиметр, режим прозвонки", "expect": "меньше 1 Ом", "actual": "0,2 Ом", "why": "земля общая"})
        self.assertEqual(play.split_fact("Провод идёт на D0."), {})
        item = {"answer": {"facts": {"g": {"why": "норма", "tool": "прозвонка", "norm": True}}}}
        v = play.fact_view(item, {"id": "g", "label": "Земля"})
        self.assertEqual((v["text"], v["tool"], v["norm"]), ("норма", "прозвонка", True))

    def test_hex_bin_text(self):
        t = play.hex_bin_text("0010 1101")
        self.assertIn("0010 = 2", t)
        self.assertIn("1101 = D", t)
        self.assertIn("0x2D", t)

    def test_validate_new_engines(self):
        p = {"photos": ["a"], "steps": [{"photo": 0, "title": "x"}, {"photo": 0, "title": "y"}]}
        self.assertEqual(play.validate_response("series", p, {"marks": [{"x": 0.1, "y": 0.2}, None]}),
                         {"marks": [{"x": 0.1, "y": 0.2}, None]})
        with self.assertRaises(ApiError):
            play.validate_response("series", p, {"marks": [{"x": 0.1, "y": 0.2}]})
        with self.assertRaises(ApiError):
            play.validate_response("order", {"items": [{"id": "a"}, {"id": "b"}]}, {"order": ["a", "a"]})
        self.assertEqual(play.validate_response("order", {"items": [{"id": "a"}, {"id": "b"}]}, {"order": ["b", "a"]}), {"order": ["b", "a"]})
        with self.assertRaises(ApiError):
            play.validate_response("uartbuild", {}, {"bits": [0, 1, 2, 0, 0, 0, 0, 0, 0, 1]})
        with self.assertRaises(ApiError):
            play.validate_response("uartbuild", {}, {"bits": [True] * 10})


class SeriesBank(Base):
    """Серия на копиях фото мини-банка: проверка, отклик по шагам и выбор экземпляра без повтора фото."""

    def _fake_series(self):
        b = self.w.bank()
        pid = "board-atx"
        b.photos["board-atx-2"] = {**copy.deepcopy(b.photos[pid]), "id": "board-atx-2"}
        b.zones["board-atx-2"] = copy.deepcopy(b.zones[pid])
        zs = [z for z in b.zones[pid] if z.get("poly")]
        a, c = zs[0], zs[1]
        key = "ch1/wo-1.3/t1"
        payload = {"photos": [pid, "board-atx-2"], "steps": [{"photo": 0, "title": "Найди A"}, {"photo": 1, "title": "Найди C"}]}
        item = {"photo": pid, "public": {"id": "s1", "photo": pid, "photos": [pid, "board-atx-2"], "payload": payload},
                "answer": {"steps": [{"targets": [a["id"]]}, {"targets": [c["id"]], "errors": {a["id"]: "E-X"}}], "okText": "ok"}}
        return b, key, item, a, c

    def test_series_check_and_feedback(self):
        b, key, item, a, c = self._fake_series()
        cen = lambda z: {"x": sum(p[0] for p in z["poly"]) / len(z["poly"]), "y": sum(p[1] for p in z["poly"]) / len(z["poly"])}  # noqa: E731
        ctx = {"zones": [], "width": 1, "height": 1, "photos": b.photo_ctx(item)}
        r = checks.check("series", item["public"]["payload"], item["answer"], {"marks": [cen(a), cen(a)]}, ctx)
        self.assertEqual((r["result"], r["errorCode"]), ("partial", "E-X"))
        fb = play._feedback(b, {"key": key, "engine": "series"}, item, r, 1)
        self.assertEqual([m["verdict"] for m in fb["marks"]], ["hit", "miss"])
        self.assertEqual(fb["marks"][1]["zoneName"], a.get("name"))
        self.assertIn("2 из 2", fb["text"])
        r2 = checks.check("series", item["public"]["payload"], item["answer"], {"marks": [cen(a), cen(c)]}, ctx)
        self.assertEqual(r2["result"], "correct")

    def test_choose_series_counts_all_photos(self):
        b, key, item, *_ = self._fake_series()
        old = {i: b.items[(key, i)] for i in b.instances[key]}
        n0 = max(b.instances[key]) + 1
        b.items[(key, n0)] = item
        b.instances[key].append(n0)
        b.vmap[key] = [n0] * 100
        try:
            import random
            picks = {photos.choose(b, key, 5, {}, rng=random.Random(k))[0] for k in range(200)}
            self.assertIn(n0, picks)  # §14.1а: ничего не видено — любой экземпляр, случайно
            # видено ВТОРОЕ фото серии — экземпляр уже не свежий
            for k in range(50):
                pick = photos.choose(b, key, 5, {"board-atx-2": "2026-12-20T10:00:00Z"}, rng=random.Random(k))
                self.assertNotEqual(pick[0], n0)
            self.assertEqual(b.photos_of(item), ["board-atx", "board-atx-2"])
        finally:
            for i, it in old.items():
                b.items[(key, i)] = it


if __name__ == "__main__":
    unittest.main()

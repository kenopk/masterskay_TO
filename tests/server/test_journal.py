"""Раунд C: выгрузка в журнал Excel по образцу «Оценочной ведомости» — структура листа, формулы без посещаемости,
примечания с датой закрытия и попытками, лист на группу, соответствие из файла; совпадение с демо (golden)."""
from __future__ import annotations

import io
import json
import re
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from server import config, core, grading, journal
from tests.server.test_api import Base

ROOT = Path(__file__).resolve().parent.parent.parent
GOLDEN = ROOT / "tests" / "fixtures" / "journal-golden.json"


def at(*a):
    t = datetime(*a, tzinfo=timezone.utc)
    return lambda: t


class Journal(Base):
    def setUp(self):
        super().setUp()
        self._old_map = config.JOURNAL_MAP_FILE
        self.tmp = tempfile.TemporaryDirectory(prefix="ksik-jmap-")
        p = Path(self.tmp.name) / "map.json"
        p.write_text(json.dumps({"pr": ["wo-1.3", "wo-1.2", None], "lab": ["wo-1.1"], "final": ["ch1"],
                                 "prCols": 4, "labCols": 2}), encoding="utf-8")
        config.JOURNAL_MAP_FILE = str(p)

    def tearDown(self):
        config.JOURNAL_MAP_FILE = self._old_map
        self.tmp.cleanup()
        super().tearDown()

    def xlsx(self, t, g="all", ids=None):
        st, body = t.call("GET", f"/api/t/groups/{g}/export.xlsx" + (f"?ids={ids}" if ids else ""), raw=True)
        self.assertEqual(st, 200, body[:300])
        self.assertIn("spreadsheetml.sheet", t.header("Content-Type") or "")
        z = zipfile.ZipFile(io.BytesIO(body))
        self.assertIsNone(z.testzip())
        return {n: z.read(n).decode("utf-8") for n in z.namelist()}

    def test_sheet_structure_formulas_comments_no_attendance(self):
        core.clock = at(2026, 12, 30, 9, 0)
        a = self.student(login_="ivanov")
        self.student(login_="petrova", last="Петрова", first="Анна", group="53-55")
        self.play_wo(a, "wo-1.3", wrong_first=1)
        t = self.teacher()
        p = self.xlsx(t)
        wb = p["xl/workbook.xml"]
        self.assertEqual(re.findall(r'<sheet name="([^"]+)"', wb), ["52-55", "53-55", "Подробно", "Соответствие"])
        s1 = p["xl/worksheets/sheet1.xml"]
        # шапка как в образце, без посещаемости
        for txt in ("№", "ФИО", "Итого", "Предварительная оценка", "Финал", "итого ПР", "Практические работы", "ПР №1", "ПР №4",
                    "итого ЛР", "Лабораторные работы", "Лаб №1", "ВЕС ОЦЕНОК", "ИТОГО", "Лаб", "Практ"):
            self.assertIn(f">{txt}<", s1, txt)
        for all_parts in p.values():
            self.assertNotIn("Посещени", all_parts)
        # макет (§26): G Финал, H Устно, I итого ПР, J..M ПР (4), N итого ЛР, O..P Лаб (2), Q..U веса
        self.assertIn('<c r="H1" s="1" t="inlineStr"><is><t xml:space="preserve">Устно</t>', s1)
        self.assertIn('<c r="J2" s="1" t="inlineStr"><is><t xml:space="preserve">ПР №1</t>', s1)
        self.assertIn('<c r="Q2" s="1" t="inlineStr"><is><t xml:space="preserve">ИТОГО</t>', s1)
        self.assertIn('<c r="U2" s="1" t="inlineStr"><is><t xml:space="preserve">Устно</t>', s1)
        self.assertIn("<f>IF(H3=&quot;не ответил&quot;,&quot;аннулировано&quot;,IF(H3=&quot;&quot;,&quot;ждёт устного ответа&quot;,"
                      "IF($Q$3=0,0,(I3*$S$3+N3*$R$3+G3*$T$3+LOOKUP(MAX(0,MIN(H3,IF(N3&gt;=85,5,IF(N3&gt;=75,4,IF(N3&gt;=50,3,2))),"
                      "IF(N(G3)&gt;=85,5,IF(N(G3)&gt;=75,4,IF(N(G3)&gt;=50,3,2))))),{0,1,2,3,4,5},{0,20,40,60,80,100})*$U$3)/$Q$3)))</f>"
                      "<v>ждёт устного ответа</v>", s1)   # §26.4: устно — балл, предел в баллах, в итог — LOOKUP по таблице
        self.assertIn('<f>IF(ISNUMBER(C3),IF(C3&gt;=85,&quot;5&quot;,IF(C3&gt;=75,&quot;4&quot;,IF(C3&gt;=50,&quot;3&quot;,&quot;2&quot;))),&quot;&quot;)</f>', s1)
        self.assertIn("<f>IFERROR(AVERAGE(J3:M3),0)</f>", s1)
        self.assertIn("<f>IFERROR(AVERAGE(O3:P3),0)</f>", s1)
        self.assertIn('<c r="Q3" s="6"><f>R3+S3+T3+U3</f><v>100</v></c>', s1)   # веса из server/grading.json
        self.assertIn('<c r="R3" s="6"><v>20</v></c><c r="S3" s="6"><v>0</v></c><c r="T3" s="6"><v>30</v></c><c r="U3" s="6"><v>50</v></c>', s1)
        self.assertIn('<col min="5" max="5" width="8.5546875" hidden="1" customWidth="1"/>', s1)
        self.assertIn('<pane xSplit="3" ySplit="2" topLeftCell="D3" activePane="bottomRight" state="frozen"/>', s1)
        self.assertIn('<mergeCell ref="J1:M1"/>', s1)
        self.assertIn(">Иванов Иван<", s1)
        # wo-1.3 закрыта (одна ошибка с первой попытки) → ПР №1 = % с первой; ПР №2 (wo-1.2) не начата → 0, без примечания
        m = re.search(r'<c r="J3" s="3"><v>(\d+)</v></c>', s1)
        self.assertTrue(m and 0 < int(m.group(1)) < 100, s1[:200])
        self.assertIn('<c r="K3" s="3"><v>0</v></c>', s1)
        self.assertIn('<c r="L3" s="3"/>', s1)          # null в соответствии — пустой столбец
        # примечание к ячейке оценки: дата закрытия, попытки, последняя попытка
        cm = p["xl/comments1.xml"]
        self.assertIn('<comment ref="J3" authorId="0">', cm)
        self.assertIn("Закрыта: 30.12.2026 12:00", cm)
        self.assertIn("Попыток (ответов): ", cm)
        self.assertIn("Последняя попытка: 30.12.2026 12:00", cm)
        self.assertNotIn('ref="K3"', cm)
        self.assertIn('<legacyDrawing r:id="rId2"/>', s1)
        self.assertIn("vmlDrawing1.vml", p["xl/worksheets/_rels/sheet1.xml.rels"])
        self.assertIn('<x:Row>2</x:Row><x:Column>9</x:Column>', p["xl/drawings/vmlDrawing1.vml"])
        self.assertIn("comments1.xml", p["[Content_Types].xml"])
        # «Соответствие» и «Подробно»
        mp = p["xl/worksheets/sheet4.xml"]
        self.assertIn(">Работа 1.3<", mp)
        self.assertIn("(не используется)", mp)
        self.assertIn("Макросы образца", mp)
        self.assertIn(">ПР №1<", p["xl/worksheets/sheet3.xml"])

    def test_oral_column_capped_and_annulled(self):
        """§26, §26.4: «Устно» — учтённый балл (не выше лаб и аттестации в баллах), примечание введено/учтено; «не ответил» → «аннулировано»."""
        core.clock = at(2026, 12, 30, 9, 0)
        self.student(login_="ivanov")
        self.student(login_="sidorov", last="Сидоров", first="Олег")
        t = self.teacher()
        ids = {r["login"]: r["id"] for r in self.w.q("SELECT id, login FROM user WHERE role = 'student'")}
        r = t.ok("PUT", f"/api/t/students/{ids['ivanov']}/oral", {"chapterId": "ch1", "points": 5})
        self.assertEqual((r["final"]["oral"]["countedPoints"], r["final"]["oral"]["countedPct"], r["final"]["oral"]["capped"]), (2, 40, True))
        self.assertIn("не может быть выше", r["hint"])
        t.ok("PUT", f"/api/t/students/{ids['sidorov']}/oral", {"chapterId": "ch1", "noAnswer": True})
        p = self.xlsx(t, g=self.w.g1)
        s1 = p["xl/worksheets/sheet1.xml"]
        self.assertIn('<c r="H3" s="3"><v>2</v></c>', s1)                    # Иванов: учтено 2 (лабы 0 % и аттестации нет → 2)
        self.assertIn('t="inlineStr"><is><t xml:space="preserve">не ответил</t>', s1)
        self.assertIn("<v>аннулировано</v>", s1)
        cm = p["xl/comments1.xml"]
        self.assertIn("введено 5 из 5, учтено 2 (не выше меньшей из оценок: лабы 2 (0 %), аттестация 2 (—))", cm)
        self.assertIn("не ответил — результаты главы аннулированы", cm)
        self.assertIn(">Устно<", p["xl/worksheets/sheet2.xml"])            # «Подробно» (одна группа → лист 2)
        self.assertIn("аннулировано: не ответил", p["xl/worksheets/sheet2.xml"])

    def test_one_group_and_selected_ids(self):
        a = self.student(login_="ivanov")
        self.student(login_="sidorov", last="Сидоров", first="Олег")
        t = self.teacher()
        p = self.xlsx(t, g=self.w.g1)
        self.assertEqual(re.findall(r'<sheet name="([^"]+)"', p["xl/workbook.xml"]), ["52-55", "Подробно", "Соответствие"])
        uid = self.w.q("SELECT id FROM user WHERE login = 'ivanov'")[0][0]
        p = self.xlsx(t, g=self.w.g1, ids=str(uid))
        s1 = p["xl/worksheets/sheet1.xml"]
        self.assertIn("Иванов", s1)
        self.assertNotIn("Сидоров", s1)
        self.assertNotIn("xl/comments1.xml", p)      # никто ничего не делал — примечаний нет
        del a

    def test_foreign_group_forbidden_and_student_401(self):
        s = self.student(login_="ivanov")
        self.assertIn(s.get(f"/api/t/groups/{self.w.g1}/export.xlsx")[0], (401, 403))
        t2 = self.teacher("sidorova")
        self.assertEqual(t2.get(f"/api/t/groups/{self.w.g1}/export.xlsx")[0], 403)

    def test_bad_map_file_falls_back_to_defaults(self):
        Path(config.JOURNAL_MAP_FILE).write_text("{не json", encoding="utf-8")
        m = journal.load_map(config.JOURNAL_MAP_FILE)
        self.assertEqual((m["prCols"], m["labCols"], m["lab"]), (18, 5, ["wo-1.9", "wo-1.10", "wo-1.11"]))


class Golden(Base.__bases__[0]):
    """Тот же алгоритм в демо (web/src/core/xlsx.ts): части книги из модели-фикстуры совпадают побайтно."""

    def test_render_matches_golden(self):
        g = json.loads(GOLDEN.read_text(encoding="utf-8"))
        parts = journal.render_parts(g["model"])
        self.assertEqual(sorted(parts), sorted(g["parts"]))
        for k, v in g["parts"].items():
            self.assertEqual(parts[k], v, k)

    def test_real_map_file_is_valid(self):
        m = journal.load_map(str(ROOT / "server" / "journal_map.json"))
        self.assertEqual((m["prCols"], m["labCols"]), (18, 5))
        self.assertNotIn("weights", m)      # §26: веса — только server/grading.json
        self.assertEqual(grading.load(str(ROOT / "server" / "grading.json"))["weights"], {"lab": 20, "exam": 30, "oral": 50})
        # правка 31.12: Лаб №1…№3 = работы главы 1 по порядку (1.3 = wo-1.11) — как в content/chapter-1/chapter.json
        listed = [f.removesuffix(".json") for f in json.loads((ROOT / "content" / "chapter-1" / "chapter.json").read_text(encoding="utf-8"))["workOrders"]]
        self.assertEqual(m["lab"], ["wo-1.9", "wo-1.10", "wo-1.11"])
        self.assertEqual(m["lab"], listed[:m["labCols"]])
        self.assertNotIn("attendance", json.dumps(m))

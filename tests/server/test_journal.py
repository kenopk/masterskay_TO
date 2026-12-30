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

from server import config, core, journal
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
                                 "prCols": 4, "labCols": 2, "weights": {"lab": 30, "pr": 25, "final": 20}}), encoding="utf-8")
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
        # макет: I..L ПР (4), M итого ЛР, N..O Лаб (2), P..S веса
        self.assertIn('<c r="I2" s="1" t="inlineStr"><is><t xml:space="preserve">ПР №1</t>', s1)
        self.assertIn('<c r="P2" s="1" t="inlineStr"><is><t xml:space="preserve">ИТОГО</t>', s1)
        self.assertIn("<f>IF($P$3=0,0,(H3*$R$3+M3*$Q$3+G3*$S$3)/$P$3)</f>", s1)
        self.assertIn('<f>IF(C3&gt;=85,&quot;5&quot;,IF(C3&gt;=75,&quot;4&quot;,IF(C3&gt;=50,&quot;3&quot;,&quot;2&quot;)))</f>', s1)
        self.assertIn("<f>IFERROR(AVERAGE(I3:L3),0)</f>", s1)
        self.assertIn("<f>IFERROR(AVERAGE(N3:O3),0)</f>", s1)
        self.assertIn('<c r="P3" s="6"><f>Q3+R3+S3</f><v>75</v></c>', s1)
        self.assertIn('<c r="Q3" s="6"><v>30</v></c><c r="R3" s="6"><v>25</v></c><c r="S3" s="6"><v>20</v></c>', s1)
        self.assertIn('<col min="5" max="5" width="8.5546875" hidden="1" customWidth="1"/>', s1)
        self.assertIn('<pane xSplit="3" ySplit="2" topLeftCell="D3" activePane="bottomRight" state="frozen"/>', s1)
        self.assertIn('<mergeCell ref="I1:L1"/>', s1)
        self.assertIn(">Иванов Иван<", s1)
        # wo-1.3 закрыта (одна ошибка с первой попытки) → ПР №1 = % с первой; ПР №2 (wo-1.2) не начата → 0, без примечания
        m = re.search(r'<c r="I3" s="3"><v>(\d+)</v></c>', s1)
        self.assertTrue(m and 0 < int(m.group(1)) < 100, s1[:200])
        self.assertIn('<c r="J3" s="3"><v>0</v></c>', s1)
        self.assertIn('<c r="K3" s="3"/>', s1)          # null в соответствии — пустой столбец
        # примечание к ячейке оценки: дата закрытия, попытки, последняя попытка
        cm = p["xl/comments1.xml"]
        self.assertIn('<comment ref="I3" authorId="0">', cm)
        self.assertIn("Закрыта: 30.12.2026 12:00", cm)
        self.assertIn("Попыток (ответов): ", cm)
        self.assertIn("Последняя попытка: 30.12.2026 12:00", cm)
        self.assertNotIn('ref="J3"', cm)
        self.assertIn('<legacyDrawing r:id="rId2"/>', s1)
        self.assertIn("vmlDrawing1.vml", p["xl/worksheets/_rels/sheet1.xml.rels"])
        self.assertIn('<x:Row>2</x:Row><x:Column>8</x:Column>', p["xl/drawings/vmlDrawing1.vml"])
        self.assertIn("comments1.xml", p["[Content_Types].xml"])
        # «Соответствие» и «Подробно»
        mp = p["xl/worksheets/sheet4.xml"]
        self.assertIn(">Работа 1.3<", mp)
        self.assertIn("(не используется)", mp)
        self.assertIn("Макросы образца", mp)
        self.assertIn(">ПР №1<", p["xl/worksheets/sheet3.xml"])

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
        self.assertEqual((m["prCols"], m["labCols"], m["weights"]["lab"]), (18, 5, 30))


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
        self.assertEqual(m["weights"], {"lab": 30, "pr": 25, "final": 20})
        self.assertEqual(m["lab"], ["wo-1.9", "wo-1.10"])
        self.assertNotIn("attendance", json.dumps(m))

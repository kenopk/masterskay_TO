"""Выгрузка в журнал Excel (.xlsx) по образцу «Оценочной ведомости» заказчика (раунд C, 30.12.2026).

Две части:
* `render_parts(model)` — чистая функция «модель → XML-части книги» (тот же алгоритм — web/src/core/xlsx.ts для демо;
  совпадение побайтно проверяет tests/fixtures/journal-golden.json);
* `build_model(...)` — данные из БД (оценки, даты закрытия, попытки) по файлу соответствия config.JOURNAL_MAP_FILE.

Формат — Office Open XML SpreadsheetML (ECMA-376), собирается модулем zipfile (docs.python.org/3/library/zipfile.html).
Лист на каждую группу (как файл заказчика на группу) + «Подробно» + «Соответствие».
Столбцы листа группы: №, ФИО, Итого, Предварительная оценка, Билет (скрыт), ОЦЕНКА (скрыт), Финал, Устно, итого ПР,
ПР №1…, итого ЛР, Лаб №1…, ВЕС ОЦЕНОК (ИТОГО, Лаб, Практ, Финал, Устно). Посещаемости нет (правка заказчика). §26 (31.12):
Итого = (итого ПР·Практ + итого ЛР·Лаб + Финал·Финал + %(MIN(Устно, балл(итого ЛР), балл(Финал)))·Устно) / ИТОГО — веса
из server/grading.json (20 лабы / 30 аттестация / 50 устно, Практ 0); §26.4: «Устно» — балл 0–5, балл(…) — процент по
порогам оценки (85 → 5, 75 → 4, 50 → 3, иначе 2), %(…) — перевод балла в итог (oral.toPct: 5 → 100 %, 4 → 80 %, …);
устно «не ответил» → Итого «аннулировано», устного нет → «ждёт устного ответа».
Дата и время закрытия, попытки и последняя попытка — примечание (comment) к ячейке оценки.
"""
from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

AUTHOR = "Мастерская КСиК"
DEFAULT_MAP = {"version": 1, "prCols": 18, "labCols": 5, "lab": ["wo-1.9", "wo-1.10", "wo-1.11"], "pr": None,
               "final": ["ch1"], "blankNotStarted": False}
# §26: веса итога и пороги оценки — только в server/grading.json (load_map подставляет их в модель); Практ — 0
NO_ORAL, WAIT_ORAL, ANNULLED = "не ответил", "ждёт устного ответа", "аннулировано"


# ---------------------------------------------------------------- общие помощники (зеркало в xlsx.ts)
def col(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def esc(s) -> str:
    s = "".join(ch for ch in str(s) if ch in "\n\t" or ord(ch) >= 32)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def num(x) -> str:
    if isinstance(x, bool):
        x = int(x)
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return repr(x) if isinstance(x, float) else str(x)


def dt(iso: str | None, tz_min: int) -> str:
    if not iso:
        return ""
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    d = d.astimezone(timezone.utc) + timedelta(minutes=tz_min)
    return f"{d.day:02d}.{d.month:02d}.{d.year:04d} {d.hour:02d}:{d.minute:02d}"


def avg(vals: list) -> float:
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else 0


def layout(m: dict) -> dict:
    p, l = m["prCols"], m["labCols"]
    lrt = 10 + p
    w0 = lrt + l + 1
    return {"pr0": 10, "prN": 9 + p, "lrt": lrt, "lab0": lrt + 1, "labN": lrt + l, "w0": w0, "last": w0 + 4}


def pctx(x) -> str:
    """72 → «72», 72.5 → «72,5» (зеркало pctx в xlsx.ts)."""
    return num(x).replace(".", ",")


def grade_of(m: dict, c: float) -> str:
    for th, g in m["grade"]:
        if c >= th:
            return str(g)
    return str(m["gradeElse"])


def pts_of(m: dict, c: float) -> int:
    """§26.4: процент → балл по порогам оценки (как grading.points_of); оценка не числом → 0."""
    try:
        return int(grade_of(m, c))
    except ValueError:
        return 0


def oral_scale(m: dict) -> list[list]:
    """§26.4: перевод устного балла в % — по возрастанию балла, с 0 → 0 %, если в настройках нет строки для 0."""
    sc = sorted(([int(p), v] for p, v in m.get("oralToPct") or [[5, 100], [4, 80], [3, 60], [2, 40], [1, 20], [0, 0]]),
                key=lambda x: x[0])
    return sc if sc and sc[0][0] <= 0 else [[0, 0]] + sc


def oral_to_pct(m: dict, pts: float) -> float:
    """LOOKUP(балл, баллы, проценты) — наибольшая строка не выше балла (как формула листа и grading.oral_pct)."""
    v = 0
    for p, pct in oral_scale(m):
        if pts >= p:
            v = pct
    return v


def cell_comment(m: dict, slot: dict, info: dict) -> str | None:
    tz = m["tzMin"]
    if not info or (info.get("status") == "not_started" and not info.get("answers")):
        return None
    lines = [f"Работа {slot['no']} «{slot['title']}»"]
    st = info.get("status")
    if st == "closed":
        lines.append(f"Закрыта: {dt(info.get('closedAt'), tz)}")
    elif st == "in_progress":
        lines.append(f"Не закрыта: решено {info.get('solved', 0)} из {info.get('total', 0)}")
    else:
        lines.append("Не начата")
    lines.append(f"Попыток (ответов): {info.get('answers', 0)}; прохождений: {info.get('passes', 0)}")
    lines.append(f"Последняя попытка: {dt(info.get('lastAt'), tz) or '—'}")
    if info.get("firstTryPct") is not None:
        lines.append(f"С первой попытки: {info['firstTryPct']} %" + (" · зачтена (80 %)" if info.get("locked") else ""))
    lines += flag_lines(slot, info.get("flags"))
    return "\n".join(lines)


# §25: флаги поведения в примечании к оценке работы (имена — как FLAG_META в web/src/ui/flags.ts; зеркало в xlsx.ts)
FLAG_NAMES = {"copy": "Копировал", "tab_hidden": "Уходил со вкладки", "screenshot": "Возможный скриншот",
              "paste": "Вставлял", "too_fast": "Слишком быстро", "too_fast_pin": "Быстро на распиновке",
              "same_errors": "Одинаковые ошибки", "spray": "Отметки наугад", "two_devices": "Два устройства"}
FLAG_NOS_MAX = 8   # номеров заданий в строке примечания, дальше «…»


def flag_lines(slot: dict, flags: list) -> list[str]:
    """«Флаг «Копировал»: 3 — 1.1, задания 4, 15, 22» (номера — как у студента; без места — «место неизвестно»)."""
    out = []
    for f in flags or []:
        nos = f.get("nos") or []
        where = (f"{slot['no']}, задани{'е' if len(nos) == 1 else 'я'} " + ", ".join(str(n) for n in nos[:FLAG_NOS_MAX])
                 + (" …" if len(nos) > FLAG_NOS_MAX else "")) if nos else "место неизвестно"
        out.append(f"Флаг «{FLAG_NAMES.get(f.get('kind'), f.get('kind'))}»: {f.get('n', 0)} — {where}")
    return out


def pct_or_dash(x) -> str:
    return "—" if x is None else f"{pctx(x)} %"


def oral_comment(m: dict, info: dict) -> str | None:
    """§26: примечание к «Устно» — по главам: введено/учтено, «не ответил», когда и кто поставил."""
    parts = (info or {}).get("parts") or []
    if not any(p.get("status") in ("graded", "no_answer") for p in parts):
        return None
    out = []
    for p in parts:
        head = f"Устный ответ, глава {p['no']}: "
        when = (f" · {dt(p.get('at'), m['tzMin'])}" if p.get("at") else "") + (f" · {p['by']}" if p.get("by") else "")
        if p.get("status") == "no_answer":
            out.append(head + "не ответил — результаты главы аннулированы" + when)
        elif p.get("status") == "graded":
            mx = m.get("oralMax", 5)
            if p.get("capped"):
                out.append(head + f"введено {p['enteredPoints']} из {mx}, учтено {p['countedPoints']} (не выше меньшей из "
                           f"оценок: лабы {p['labPoints']} ({pct_or_dash(p['labPct'])}), аттестация {p['examPoints']} "
                           f"({pct_or_dash(p['examPct'])}))" + when)
            else:
                out.append(head + f"{p['countedPoints']} из {mx}" + when)
        else:
            out.append(head + WAIT_ORAL)
    return "\n".join(out)


def final_comment(m: dict, info: dict) -> str | None:
    parts = (info or {}).get("parts") or []
    if not any(p.get("scorePct") is not None for p in parts):
        return None
    out = []
    for p in parts:
        if p.get("scorePct") is None:
            out.append(f"Аттестация главы {p['no']}: не сдавал")
        else:
            out.append(f"Аттестация главы {p['no']}: {p['scorePct']} % · {'сдана' if p.get('passed') else 'не сдана'} · "
                       f"{dt(p.get('at'), m['tzMin'])}; попыток: {p.get('attempts', 0)}")
    return "\n".join(out)


# ---------------------------------------------------------------- XML
X_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
X_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
HDR = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

STYLES = (HDR + f'<styleSheet xmlns="{X_MAIN}">'
          '<fonts count="4"><font><sz val="11"/><color rgb="FF000000"/><name val="Calibri"/><family val="2"/><charset val="204"/></font>'
          '<font><b/><sz val="11"/><color rgb="FF000000"/><name val="Calibri"/><family val="2"/><charset val="204"/></font>'
          '<font><b/><sz val="11"/><color rgb="FF000000"/><name val="Times New Roman"/><family val="1"/><charset val="204"/></font>'
          '<font><b/><sz val="13"/><color rgb="FF000000"/><name val="Calibri"/><family val="2"/><charset val="204"/></font></fonts>'
          '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FFF2F2F5"/><bgColor indexed="64"/></patternFill></fill></fills>'
          '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
          '<border><left style="thin"><color auto="1"/></left><right style="thin"><color auto="1"/></right>'
          '<top style="thin"><color auto="1"/></top><bottom style="thin"><color auto="1"/></bottom><diagonal/></border></borders>'
          '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
          '<cellXfs count="11">'
          '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
          '<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
          '<xf numFmtId="2" fontId="2" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'
          '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'
          '<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center"/></xf>'
          '<xf numFmtId="49" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
          '<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center"/></xf>'
          '<xf numFmtId="2" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center"/></xf>'
          '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
          '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
          '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
          '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
          '<dxfs count="1"><dxf><font><color rgb="FF006100"/></font><fill><patternFill><bgColor rgb="FFE2EFDA"/></patternFill></fill></dxf></dxfs>'
          '</styleSheet>')

S_HEAD, S_TOTAL, S_VAL, S_NO, S_FIO, S_W, S_AVG, S_TEXT, S_TITLE, S_THEAD = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10


def c_str(ref: str, s, style: int) -> str:
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{esc(s)}</t></is></c>'


def c_num(ref: str, v, style: int) -> str:
    return f'<c r="{ref}" s="{style}"><v>{num(v)}</v></c>'


def c_f(ref: str, f: str, v, style: int, text: bool = False) -> str:
    if text:
        return f'<c r="{ref}" s="{style}" t="str"><f>{esc(f)}</f><v>{esc(v)}</v></c>'
    return f'<c r="{ref}" s="{style}"><f>{esc(f)}</f><v>{num(v)}</v></c>'


def c_empty(ref: str, style: int) -> str:
    return f'<c r="{ref}" s="{style}"/>'


def row(r: int, cells: list[str], ht: float | None = None) -> str:
    h = f' ht="{num(ht)}" customHeight="1"' if ht else ""
    return f'<row r="{r}"{h}>{"".join(cells)}</row>'


def pts_f(m: dict, x: str) -> str:
    """§26.4: формула «процент → балл» по порогам: IF(x>=85,5,IF(x>=75,4,IF(x>=50,3,2)))."""
    def n(gr) -> str:
        try:
            return str(int(gr))
        except ValueError:
            return "0"
    return "".join(f"IF({x}>={th},{n(gr)}," for th, gr in m["grade"]) + n(m["gradeElse"]) + ")" * len(m["grade"])


def group_sheet(m: dict, g: dict) -> tuple[str, list[tuple[str, int, int, str]]]:
    """Лист группы. Возвращает XML листа и примечания [(ref, row0, col0, text)]."""
    L = layout(m)
    P, LB, W0 = L["pr0"], L["lab0"], L["w0"]
    lrt, prN, labN, last = L["lrt"], L["prN"], L["labN"], L["last"]
    head1 = {1: "№", 2: "ФИО", 3: "Итого", 4: "Предварительная оценка", 5: "Билет", 6: "ОЦЕНКА", 7: "Финал",
             8: "Устно", 9: "итого ПР", P: "Практические работы", lrt: "итого ЛР", LB: "Лабораторные работы", W0: "ВЕС ОЦЕНОК"}
    head2 = {W0: "ИТОГО", W0 + 1: "Лаб", W0 + 2: "Практ", W0 + 3: "Финал", W0 + 4: "Устно"}
    for i in range(m["prCols"]):
        head2[P + i] = f"ПР №{i + 1}"
    for i in range(m["labCols"]):
        head2[LB + i] = f"Лаб №{i + 1}"
    rows = [row(1, [c_str(f"{col(c)}1", head1[c], S_HEAD) if c in head1 else c_empty(f"{col(c)}1", S_HEAD)
                    for c in range(1, last + 1)], 26.25),
            row(2, [c_str(f"{col(c)}2", head2[c], S_HEAD) if c in head2 else c_empty(f"{col(c)}2", S_HEAD)
                    for c in range(1, last + 1)], 19.5)]
    w = m["weights"]
    wsum = w["lab"] + w["pr"] + w["final"] + w["oral"]
    comments: list[tuple[str, int, int, str]] = []
    students = g["students"]
    n_rows = max(1, len(students))
    for i in range(n_rows):
        r = 3 + i
        st = students[i] if i < len(students) else None
        cells: list[str] = []
        pr_vals: list = []
        lab_vals: list = []
        pr_cells, lab_cells = [], []
        for k in range(m["prCols"]):
            ref = f"{col(P + k)}{r}"
            slot = m["pr"][k] if k < len(m["pr"]) else None
            info = (st or {}).get("pr", {}).get(str(k + 1)) if st else None
            if st and slot and info and info.get("score") is not None:
                pr_cells.append(c_num(ref, info["score"], S_VAL))
                pr_vals.append(info["score"])
                cm = cell_comment(m, slot, info)
                if cm:
                    comments.append((ref, r - 1, P + k - 1, cm))
            else:
                pr_cells.append(c_empty(ref, S_VAL))
        for k in range(m["labCols"]):
            ref = f"{col(LB + k)}{r}"
            slot = m["lab"][k] if k < len(m["lab"]) else None
            info = (st or {}).get("lab", {}).get(str(k + 1)) if st else None
            if st and slot and info and info.get("score") is not None:
                lab_cells.append(c_num(ref, info["score"], S_VAL))
                lab_vals.append(info["score"])
                cm = cell_comment(m, slot, info)
                if cm:
                    comments.append((ref, r - 1, LB + k - 1, cm))
            else:
                lab_cells.append(c_empty(ref, S_VAL))
        fin = (st or {}).get("final") or {}
        fin_v = fin.get("score") if st else None
        oral = (st or {}).get("oral") or {}
        h_v, lr_v = avg(pr_vals), avg(lab_vals)
        g_v = fin_v if fin_v is not None else 0
        if oral.get("text") == NO_ORAL:
            c_v = ANNULLED
        elif oral.get("score") is None:
            c_v = WAIT_ORAL
        else:
            o_pct = oral_to_pct(m, max(0, min(oral["score"], pts_of(m, lr_v), pts_of(m, g_v))))
            c_v = 0 if wsum == 0 else (h_v * w["pr"] + lr_v * w["lab"] + g_v * w["final"] + o_pct * w["oral"]) / wsum
        cells.append(c_f(f"A{r}", f"ROW(A{r - 2})", r - 2, S_NO))
        cells.append(c_str(f"B{r}", st["name"], S_FIO) if st else c_empty(f"B{r}", S_FIO))
        if st:
            sc = oral_scale(m)
            o_f = (f"LOOKUP(MAX(0,MIN(H{r},{pts_f(m, f'{col(lrt)}{r}')},{pts_f(m, f'N(G{r})')})),"
                   "{" + ",".join(str(p) for p, _ in sc) + "},{" + ",".join(num(v) for _, v in sc) + "})")
            cells.append(c_f(f"C{r}", f'IF(H{r}="{NO_ORAL}","{ANNULLED}",IF(H{r}="","{WAIT_ORAL}",IF(${col(W0)}$3=0,0,'
                                      f"(I{r}*${col(W0 + 2)}$3+{col(lrt)}{r}*${col(W0 + 1)}$3+G{r}*${col(W0 + 3)}$3"
                                      f"+{o_f}*${col(W0 + 4)}$3)/${col(W0)}$3)))", c_v, S_TOTAL,
                             text=isinstance(c_v, str)))
            gf = (f"IF(ISNUMBER(C{r})," + "".join(f'IF(C{r}>={th},"{gr}",' for th, gr in m["grade"]) + f'"{m["gradeElse"]}"'
                  + ")" * len(m["grade"]) + ',"")')
            cells.append(c_f(f"D{r}", gf, "" if isinstance(c_v, str) else grade_of(m, c_v), S_TOTAL, text=True))
        else:
            cells += [c_empty(f"C{r}", S_TOTAL), c_empty(f"D{r}", S_TOTAL)]
        cells += [c_empty(f"E{r}", S_VAL), c_empty(f"F{r}", S_VAL)]
        if st and fin_v is not None:
            cells.append(c_num(f"G{r}", fin_v, S_VAL))
            cm = final_comment(m, fin)
            if cm:
                comments.append((f"G{r}", r - 1, 6, cm))
        else:
            cells.append(c_empty(f"G{r}", S_VAL))
        if st and (oral.get("score") is not None or oral.get("text")):
            cells.append(c_num(f"H{r}", oral["score"], S_VAL) if oral.get("score") is not None
                         else c_str(f"H{r}", oral["text"], S_VAL))
            cm = oral_comment(m, oral)
            if cm:
                comments.append((f"H{r}", r - 1, 7, cm))
        else:
            cells.append(c_empty(f"H{r}", S_VAL))
        if st:
            cells.append(c_f(f"I{r}", f"IFERROR(AVERAGE({col(P)}{r}:{col(prN)}{r}),0)", h_v, S_AVG))
        else:
            cells.append(c_empty(f"I{r}", S_AVG))
        cells += pr_cells
        if st:
            cells.append(c_f(f"{col(lrt)}{r}", f"IFERROR(AVERAGE({col(LB)}{r}:{col(labN)}{r}),0)", lr_v, S_AVG))
        else:
            cells.append(c_empty(f"{col(lrt)}{r}", S_AVG))
        cells += lab_cells
        if r == 3:
            cells.append(c_f(f"{col(W0)}3", f"{col(W0 + 1)}3+{col(W0 + 2)}3+{col(W0 + 3)}3+{col(W0 + 4)}3", wsum, S_W))
            cells += [c_num(f"{col(W0 + 1)}3", w["lab"], S_W), c_num(f"{col(W0 + 2)}3", w["pr"], S_W),
                      c_num(f"{col(W0 + 3)}3", w["final"], S_W), c_num(f"{col(W0 + 4)}3", w["oral"], S_W)]
        rows.append(row(r, cells))
    last_r = 2 + n_rows
    widths = {1: 4.5546875, 2: 33.6640625, 3: 12.6640625, 4: 10.109375, 5: 8.5546875, 6: 10.6640625, 7: 8.5546875,
              8: 9.5546875, 9: 9.44140625, lrt: 8.44140625}
    cols_xml = []
    for c in range(1, last + 1):
        wd = widths.get(c, 7.88671875 if P <= c <= prN else 8.109375 if LB <= c <= labN else 8.5546875)
        hid = ' hidden="1"' if c in (5, 6) else ""
        cols_xml.append(f'<col min="{c}" max="{c}" width="{num(wd)}"{hid} customWidth="1"/>')
    merges = [f"{x}1:{x}2" for x in ("A", "B", "C", "D", "E", "F", "G", "H", "I")] + [
        f"{col(P)}1:{col(prN)}1", f"{col(lrt)}1:{col(lrt)}2", f"{col(LB)}1:{col(labN)}1", f"{col(W0)}1:{col(last)}1"]
    merges_xml = "".join('<mergeCell ref="' + x + '"/>' for x in merges)
    cf = f"G3:H{last_r} {col(P)}3:{col(prN)}{last_r} {col(LB)}3:{col(labN)}{last_r}"
    xml = (HDR + f'<worksheet xmlns="{X_MAIN}" xmlns:r="{X_REL}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
           f'<dimension ref="A1:{col(last)}{last_r}"/>'
           '<sheetViews><sheetView workbookViewId="0"><pane xSplit="3" ySplit="2" topLeftCell="D3" activePane="bottomRight" state="frozen"/>'
           '<selection pane="topRight"/><selection pane="bottomLeft"/><selection pane="bottomRight" activeCell="D3" sqref="D3"/></sheetView></sheetViews>'
           '<sheetFormatPr defaultRowHeight="14.4"/>'
           f'<cols>{"".join(cols_xml)}</cols><sheetData>{"".join(rows)}</sheetData>'
           f'<autoFilter ref="B2:{col(labN)}{last_r}"/>'
           f'<mergeCells count="{len(merges)}">{merges_xml}</mergeCells>'
           f'<conditionalFormatting sqref="{cf}"><cfRule type="cellIs" dxfId="0" priority="1" operator="greaterThanOrEqual"><formula>100</formula></cfRule></conditionalFormatting>'
           '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>'
           '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
           + ('<legacyDrawing r:id="rId2"/>' if comments else "") + '</worksheet>')
    return xml, comments


def comments_xml(comments: list) -> str:
    items = "".join(f'<comment ref="{ref}" authorId="0"><text><t xml:space="preserve">{esc(t)}</t></text></comment>'
                    for ref, _r, _c, t in comments)
    return (HDR + f'<comments xmlns="{X_MAIN}"><authors><author>{esc(AUTHOR)}</author></authors>'
            f'<commentList>{items}</commentList></comments>')


def vml_xml(k: int, comments: list) -> str:
    shapes = []
    for i, (_ref, r0, c0, t) in enumerate(comments):
        hgt = 14 * (t.count("\n") + 1) + 8
        shapes.append(
            f'<v:shape id="_x0000_s{1024 * k + i + 1}" type="#_x0000_t202" style="position:absolute;margin-left:59.25pt;'
            f'margin-top:1.5pt;width:230pt;height:{hgt}pt;z-index:{i + 1};visibility:hidden" fillcolor="#ffffe1" o:insetmode="auto">'
            '<v:fill color2="#ffffe1"/><v:shadow on="t" color="black" obscured="t"/><v:path o:connecttype="none"/>'
            '<v:textbox style="mso-direction-alt:auto"><div style="text-align:left"></div></v:textbox>'
            '<x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/>'
            f'<x:Anchor>{c0 + 1}, 15, {r0}, 2, {c0 + 5}, 15, {r0 + 6}, 16</x:Anchor><x:AutoFill>False</x:AutoFill>'
            f'<x:Row>{r0}</x:Row><x:Column>{c0}</x:Column></x:ClientData></v:shape>')
    return ('<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" '
            'xmlns:x="urn:schemas-microsoft-com:office:excel">'
            f'<o:shapelayout v:ext="edit"><o:idmap v:ext="edit" data="{k}"/></o:shapelayout>'
            '<v:shapetype id="_x0000_t202" coordsize="21600,21600" o:spt="202" path="m,l,21600r21600,l21600,xe">'
            '<v:stroke joinstyle="miter"/><v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>'
            + "".join(shapes) + '</xml>')


def table_sheet(title: str, head: list[str], body: list[list], widths: list[float], notes: list[str] | None = None) -> str:
    rows = [row(1, [c_str("A1", title, S_TITLE)], 21)]
    r = 2
    for line in notes or []:
        rows.append(row(r, [c_str(f"A{r}", line, 0)]))
        r += 1
    r += 1 if notes else 0
    hr = r
    rows.append(row(r, [c_str(f"{col(i + 1)}{r}", x, S_THEAD) for i, x in enumerate(head)], 30))
    for line in body:
        r += 1
        cells = []
        for i, v in enumerate(line):
            ref = f"{col(i + 1)}{r}"
            if v is None or v == "":
                cells.append(c_empty(ref, S_TEXT))
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append(c_num(ref, v, S_VAL))
            else:
                cells.append(c_str(ref, v, S_TEXT))
        rows.append(row(r, cells))
    cols_xml = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{num(w)}" customWidth="1"/>' for i, w in enumerate(widths))
    lastc = col(max(1, len(head)))
    return (HDR + f'<worksheet xmlns="{X_MAIN}" xmlns:r="{X_REL}"><dimension ref="A1:{lastc}{r}"/>'
            f'<sheetViews><sheetView workbookViewId="0"><pane ySplit="{hr}" topLeftCell="A{hr + 1}" activePane="bottomLeft" state="frozen"/>'
            '<selection pane="bottomLeft"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="14.4"/>'
            f'<cols>{cols_xml}</cols><sheetData>{"".join(rows)}</sheetData>'
            + (f'<autoFilter ref="A{hr}:{lastc}{r}"/>' if body else "")
            + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/></worksheet>')


STATUS_RU = {"closed": "закрыта", "in_progress": "в работе", "not_started": "не начата"}


def detail_body(m: dict) -> list[list]:
    out = []
    for g in m["groups"]:
        for st in g["students"]:
            for kind, slots, label in (("pr", m["pr"], "ПР"), ("lab", m["lab"], "Лаб")):
                for k, slot in enumerate(slots):
                    if not slot:
                        continue
                    info = st.get(kind, {}).get(str(k + 1)) or {}
                    out.append([st["name"], g["name"], f"{label} №{k + 1}", f"Работа {slot['no']}", slot["title"],
                                info.get("score"), STATUS_RU.get(info.get("status"), "не начата"),
                                dt(info.get("closedAt"), m["tzMin"]), info.get("answers", 0), info.get("passes", 0),
                                dt(info.get("lastAt"), m["tzMin"]),
                                info.get("firstTryPct"), "да" if info.get("locked") else ""])
            fin = st.get("final") or {}
            for p in fin.get("parts") or []:
                out.append([st["name"], g["name"], "Финал", f"Аттестация главы {p['no']}", p.get("title", ""),
                            p.get("scorePct"), ("сдана" if p.get("passed") else "не сдана") if p.get("scorePct") is not None else "не сдавал",
                            dt(p.get("at"), m["tzMin"]), p.get("attempts", 0), "", "", None, ""])
            for p in (st.get("oral") or {}).get("parts") or []:   # §26
                stt = p.get("status")
                out.append([st["name"], g["name"], "Устно", f"Устный ответ, глава {p['no']}", p.get("title", ""),
                            p.get("countedPoints") if stt == "graded" else None,
                            ("аннулировано: не ответил" if stt == "no_answer" else
                             (f"балл учтён (введено {p['enteredPoints']})" if p.get("capped") else "балл учтён") if stt == "graded"
                             else WAIT_ORAL), dt(p.get("at"), m["tzMin"]), "", "", "", None, ""])
    return out


def map_body(m: dict) -> list[list]:
    L = layout(m)
    out = []
    for kind, slots, n, c0, label in (("pr", m["pr"], m["prCols"], L["pr0"], "ПР"), ("lab", m["lab"], m["labCols"], L["lab0"], "Лаб")):
        for k in range(n):
            slot = slots[k] if k < len(slots) else None
            out.append([f"{label} №{k + 1}", col(c0 + k), f"Работа {slot['no']}" if slot else "—",
                        slot["title"] if slot else "(не используется)", slot["woId"] if slot else "",
                        slot.get("chapterTitle", "") if slot else ""])
    out.append(["Финал", "G", "Аттестация", ", ".join(f"глава {x}" for x in m.get("finalNos", [])) or "—", "", ""])
    out.append(["Устно", "H", "Устный ответ", ", ".join(f"глава {x}" for x in m.get("finalNos", [])) or "—", "", ""])
    return out


def map_notes(m: dict) -> list[str]:
    w = m["weights"]
    s = w["lab"] + w["pr"] + w["final"] + w["oral"]
    pct = (lambda x: f"{round(100 * x / s, 1):g}".replace(".", ",") if s else "0")
    th = ", ".join(f"≥ {t} — «{g}»" for t, g in m["grade"])
    return [
        f"Выгружено {dt(m['generatedAt'], m['tzMin'])} (МСК). Лист на каждую группу; посещаемость убрана.",
        f"Итого = (итого ПР × Практ + итого ЛР × Лаб + Финал × Финал + Устно × Устно) / ИТОГО. Веса: Лаб {w['lab']}, Практ {w['pr']}, "
        f"Финал (аттестация) {w['final']}, Устно {w['oral']} → доли: ЛР {pct(w['lab'])} %, ПР {pct(w['pr'])} %, Финал {pct(w['final'])} %, "
        f"Устно {pct(w['oral'])} %. Веса меняются в строке 3 справа («ВЕС ОЦЕНОК»); в игре — server/grading.json.",
        f"Устно — балл от 0 до {m.get('oralMax', 5)}. Учитывается не выше меньшей из оценок «итого ЛР» и «Финал», переведённых "
        f"в балл по порогам оценки (формула MIN). В Итого балл идёт процентом: "
        + ", ".join(f"{p} → {num(v)} %" for p, v in sorted(oral_scale(m), key=lambda x: -x[0])) + " (формула LOOKUP). "
        f"«{NO_ORAL}» — Итого «{ANNULLED}» (результаты не удалены); пусто — «{WAIT_ORAL}». "
        "Примечание к «Устно»: введено и учтено, когда и кто поставил.",
        f"Предварительная оценка: {th}, иначе «{m['gradeElse']}» (как в образце).",
        "Оценка за работу (0–100) — % заданий, решённых с первой попытки, когда работа закрыта; не закрыта или не начата — 0 (как «не сдано» в образце). "
        "Итого ПР / итого ЛР — среднее по столбцам, где стоит работа игры. Финал — % аттестации главы.",
        "Примечание к ячейке (красный уголок): дата и время закрытия, число попыток (ответов) и прохождений, время последней попытки. Те же данные — на листе «Подробно».",
        "Макросы образца (сортировка двойным щелчком по «Итого», подсветка активной строки) в .xlsx не переносятся: сортируйте фильтром в строке 2.",
    ]


def sheet_name(s: str, used: set) -> str:
    base = "".join("_" if ch in '[]:*?/\\' else ch for ch in s)[:28] or "Группа"
    name, i = base, 2
    while name.lower() in used:
        name, i = f"{base[:25]} ({i})", i + 1
    used.add(name.lower())
    return name


def render_parts(m: dict) -> dict[str, str]:
    """Модель → {путь в zip: текст}. Детерминированно (тот же результат — core/xlsx.ts)."""
    parts: dict[str, str] = {}
    used: set = {"подробно", "соответствие"}
    sheets = []          # (name, path, has_comments, k)
    groups = m["groups"] or [{"name": "Группа", "students": []}]
    k = 0
    for g in groups:
        k += 1
        xml, comments = group_sheet(m, g)
        parts[f"xl/worksheets/sheet{k}.xml"] = xml
        if comments:
            parts[f"xl/comments{k}.xml"] = comments_xml(comments)
            parts[f"xl/drawings/vmlDrawing{k}.vml"] = vml_xml(k, comments)
            parts[f"xl/worksheets/_rels/sheet{k}.xml.rels"] = (
                HDR + f'<Relationships xmlns="{P_REL}">'
                f'<Relationship Id="rId1" Type="{X_REL}/comments" Target="../comments{k}.xml"/>'
                f'<Relationship Id="rId2" Type="{X_REL}/vmlDrawing" Target="../drawings/vmlDrawing{k}.vml"/></Relationships>')
        sheets.append((sheet_name(g["name"], used), k, bool(comments)))
    k += 1
    parts[f"xl/worksheets/sheet{k}.xml"] = table_sheet(
        "Подробно: каждая работа каждого студента",
        ["ФИО", "Группа", "Столбец", "Работа игры", "Название", "Оценка", "Статус", "Закрыта (МСК)", "Ответов",
         "Прохождений", "Последняя попытка (МСК)", "С первой попытки, %", "Зачтена 80 %"], detail_body(m),
        [30, 9, 9, 12, 28, 8, 10, 16, 9, 11, 18, 11, 10])
    sheets.append(("Подробно", k, False))
    k += 1
    parts[f"xl/worksheets/sheet{k}.xml"] = table_sheet(
        "Соответствие столбцов ведомости и работ игры «Мастерская КСиК»",
        ["Столбец ведомости", "Буква", "Работа игры", "Название", "id работы", "Глава"], map_body(m),
        [18, 8, 13, 34, 10, 34], map_notes(m))
    sheets.append(("Соответствие", k, False))
    defined = "".join(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
                      f"'{esc(n)}'!$B$2:${col(layout(m)['labN'])}${2 + max(1, len(groups[i]['students']))}</definedName>"
                      for i, (n, _k, _c) in enumerate(sheets[:len(groups)]))
    parts["xl/workbook.xml"] = (
        HDR + f'<workbook xmlns="{X_MAIN}" xmlns:r="{X_REL}"><bookViews><workbookView activeTab="0"/></bookViews><sheets>'
        + "".join(f'<sheet name="{esc(n)}" sheetId="{kk}" r:id="rId{kk}"/>' for n, kk, _c in sheets)
        + f'</sheets><definedNames>{defined}</definedNames><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
    parts["xl/_rels/workbook.xml.rels"] = (
        HDR + f'<Relationships xmlns="{P_REL}">'
        + "".join(f'<Relationship Id="rId{kk}" Type="{X_REL}/worksheet" Target="worksheets/sheet{kk}.xml"/>' for _n, kk, _c in sheets)
        + f'<Relationship Id="rId{k + 1}" Type="{X_REL}/styles" Target="styles.xml"/></Relationships>')
    parts["xl/styles.xml"] = STYLES
    parts["_rels/.rels"] = (
        HDR + f'<Relationships xmlns="{P_REL}">'
        f'<Relationship Id="rId1" Type="{X_REL}/officeDocument" Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        f'<Relationship Id="rId3" Type="{X_REL}/extended-properties" Target="docProps/app.xml"/></Relationships>')
    parts["docProps/core.xml"] = (
        HDR + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>{esc(m["title"])}</dc:title><dc:creator>{esc(AUTHOR)}</dc:creator>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{esc(m["generatedAt"])}</dcterms:created></cp:coreProperties>')
    parts["docProps/app.xml"] = (
        HDR + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        f'<Application>{esc(AUTHOR)}</Application></Properties>')
    ov = ['<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>']
    for _n, kk, has_c in sheets:
        ov.append(f'<Override PartName="/xl/worksheets/sheet{kk}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        if has_c:
            ov.append(f'<Override PartName="/xl/comments{kk}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml"/>')
    parts["[Content_Types].xml"] = (
        HDR + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="vml" ContentType="application/vnd.openxmlformats-officedocument.vmlDrawing"/>'
        + "".join(ov) + '</Types>')
    return parts


PART_ORDER = ("[Content_Types].xml", "_rels/.rels", "docProps/core.xml", "docProps/app.xml", "xl/workbook.xml",
              "xl/_rels/workbook.xml.rels", "xl/styles.xml")


def to_xlsx(parts: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    names = [p for p in PART_ORDER if p in parts] + sorted(p for p in parts if p not in PART_ORDER)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            zi = zipfile.ZipInfo(n, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, parts[n].encode("utf-8"))
    return buf.getvalue()


# ---------------------------------------------------------------- соответствие и данные
def load_map(path: str | None = None) -> dict:
    """Файл соответствия; ошибки чтения/формата → значения по умолчанию (выгрузка не падает)."""
    m = json.loads(json.dumps(DEFAULT_MAP))
    if path:
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in DEFAULT_MAP:
                    if k in raw:
                        m[k] = raw[k]
        except (OSError, ValueError):
            pass
    m["prCols"] = max(1, min(60, int(m.get("prCols") or 18)))
    m["labCols"] = max(1, min(30, int(m.get("labCols") or 5)))
    return m


def with_grading(m: dict, g: dict) -> dict:
    """§26: веса и пороги ведомости — из server/grading.json (единственное место): Лаб, Финал = аттестация, Устно; Практ 0."""
    w = g["weights"]
    o = g.get("oral") or {}
    return {**m, "weights": {"lab": w["lab"], "pr": 0, "final": w["exam"], "oral": w["oral"]},
            "grade": g["grade"], "gradeElse": g["gradeElse"], "oralMax": o.get("max", 5),
            "oralToPct": o.get("toPct") or [[5, 100], [4, 80], [3, 60], [2, 40], [1, 20], [0, 0]]}


def resolve_map(mp: dict, chapters: list[dict]) -> dict:
    """Списки id работ → слоты {woId, no, title, chapter, chapterTitle} по банку; неизвестные id → None."""
    wo = {w["id"]: (w, ch) for ch in chapters for w in ch["workOrders"]}
    lab_ids = [x for x in (mp.get("lab") or []) if x is None or isinstance(x, str)]
    pr_ids = mp.get("pr")
    if pr_ids is None:      # по умолчанию: работы глав из final (обычно глава 1) по порядку, кроме Лаб
        chs = [ch for ch in chapters if ch["id"] in (mp.get("final") or ["ch1"])] or chapters[:1]
        pr_ids = [w["id"] for ch in chs for w in ch["workOrders"] if w["id"] not in lab_ids]

    def slot(x):
        if not isinstance(x, str) or x not in wo:
            return None
        w, ch = wo[x]
        return {"woId": x, "no": w["no"], "title": w["title"], "chapter": ch["id"],
                "chapterTitle": f"Глава {ch['no']}. {ch['title']}"}
    final = [ch for ch in chapters if ch["id"] in (mp.get("final") or [])]
    return {"pr": [slot(x) for x in pr_ids][:mp["prCols"]], "lab": [slot(x) for x in lab_ids][:mp["labCols"]],
            "final": [ch["id"] for ch in final], "finalNos": [ch["no"] for ch in final]}


def oral_model(final_ids: list[str], ch_by: dict, fins: dict) -> dict:
    """§26: «Устно» по главам из final: score — среднее учтённых, text «не ответил», если хоть в одной главе не ответил;
    пусто (score None, text None) — ждёт устного ответа хотя бы в одной главе. Зеркало oralModel в mock-server.ts."""
    parts = []
    for cid in final_ids:
        f = fins.get(cid)
        o = (f or {}).get("oral") or {}
        parts.append({"chapter": cid, "no": ch_by[cid]["no"], "title": f"Глава {ch_by[cid]['no']}. {ch_by[cid]['title']}",
                      "status": o.get("status") or "none", "enteredPoints": o.get("enteredPoints"),
                      "countedPoints": o.get("countedPoints"), "capped": bool(o.get("capped")),
                      "labPct": (f or {}).get("labPct"), "examPct": (f or {}).get("examPct"),
                      "labPoints": o.get("labPoints"), "examPoints": o.get("examPoints"),
                      "at": o.get("at"), "by": o.get("by")})
    if any(p["status"] == "no_answer" for p in parts):
        return {"score": None, "text": NO_ORAL, "parts": parts}
    if not parts or any(p["status"] != "graded" for p in parts):
        return {"score": None, "text": None, "parts": parts}
    vals = [p["countedPoints"] for p in parts]
    return {"score": sum(vals) / len(vals), "text": None, "parts": parts}


def _sort_key(name: str) -> str:
    return name.lower().replace("ё", "е")


def build_model(con, chapters: list[dict], mp: dict, students: list[dict], tz_min: int, now_iso: str) -> dict:
    """students: [{id, name, group, cells: {woId: cell}, att: {chapterId: cell}, fin: {chapterId: ChapterFinal}}] — cell как в таблице кабинета;
    + статистика попыток добавляется здесь из БД (attempt/run, exam_attempt)."""
    rm = resolve_map(mp, chapters)
    uids = [s["id"] for s in students]
    stats: dict = {}
    exams: dict = {}
    if uids:
        ph = ",".join("?" * len(uids))
        for a in con.execute(f"SELECT a.user_id, r.work_order_id, COUNT(*) AS n, MAX(a.answered_at) AS last, "
                             f"COUNT(DISTINCT r.id) AS passes FROM attempt a JOIN run r ON r.id = a.run_id "
                             f"WHERE a.user_id IN ({ph}) AND a.answered_at IS NOT NULL AND r.work_order_id IS NOT NULL "
                             f"GROUP BY a.user_id, r.work_order_id", uids):
            stats[(a["user_id"], a["work_order_id"])] = (a["n"], a["last"], a["passes"])
        for e in con.execute(f"SELECT ea.user_id, x.chapter_id, COUNT(*) AS n FROM exam_attempt ea JOIN exam x ON x.id = ea.exam_id "
                             f"WHERE ea.user_id IN ({ph}) AND ea.finished_at IS NOT NULL GROUP BY ea.user_id, x.chapter_id", uids):
            exams[(e["user_id"], e["chapter_id"])] = e["n"]
    from .flags import journal_flags
    jf = journal_flags(con, uids)   # §25: (студент, работа) → [{kind, n, nos}]
    blank = bool(mp.get("blankNotStarted"))
    ch_by = {ch["id"]: ch for ch in chapters}

    def info(s, slot):
        c = s["cells"].get(slot["woId"]) or {}
        n, last, passes = stats.get((s["id"], slot["woId"]), (0, None, 0))
        st = c.get("status") or "not_started"
        ftp = c.get("firstTryPct")
        score = (round(ftp) if ftp is not None else 0) if st == "closed" else (None if blank and st == "not_started" else 0)
        lock = c.get("lock") or {}
        return {"score": score, "status": st, "closedAt": c.get("closedAt") if st == "closed" else None, "answers": n,
                "passes": passes, "lastAt": last, "firstTryPct": round(ftp) if ftp is not None else None,
                "locked": bool(lock.get("locked")), "solved": c.get("correct", 0), "total": c.get("total", 0),
                **({"flags": jf[(s["id"], slot["woId"])]} if (s["id"], slot["woId"]) in jf else {})}

    groups: dict = {}
    for s in students:
        out = {"name": s["name"], "pr": {}, "lab": {}}
        for kind in ("pr", "lab"):
            for k, slot in enumerate(rm[kind]):
                if slot:
                    out[kind][str(k + 1)] = info(s, slot)
        parts = []
        for cid in rm["final"]:
            a = s["att"].get(cid) or {}
            sp = a.get("scorePct")
            parts.append({"chapter": cid, "no": ch_by[cid]["no"], "title": f"Глава {ch_by[cid]['no']}. {ch_by[cid]['title']}",
                          "scorePct": sp, "passed": a.get("status") == "passed", "at": a.get("closedAt") if sp is not None else None,
                          "attempts": exams.get((s["id"], cid), 0)})
        took = [p["scorePct"] for p in parts if p["scorePct"] is not None]
        fscore = round(sum(took) / len(took)) if took else (None if blank or not parts else 0)
        out["final"] = {"score": fscore, "parts": parts} if parts else {"score": None, "parts": []}
        out["oral"] = oral_model(rm["final"], ch_by, s.get("fin") or {})
        groups.setdefault(s["group"], []).append(out)
    return {"title": "Оценочная ведомость — Мастерская КСиК", "generatedAt": now_iso, "tzMin": tz_min,
            "prCols": mp["prCols"], "labCols": mp["labCols"], "weights": mp["weights"], "grade": mp["grade"],
            "gradeElse": mp["gradeElse"], "oralMax": mp.get("oralMax", 5), "oralToPct": mp.get("oralToPct"),
            "pr": rm["pr"], "lab": rm["lab"], "finalNos": rm["finalNos"],
            "groups": [{"name": g, "students": sorted(v, key=lambda x: _sort_key(x["name"]))}
                       for g, v in sorted(groups.items(), key=lambda kv: kv[0])]}


def export_xlsx(req):
    """GET /api/t/groups/{groupId}/export.xlsx?ids= — ведомость по всем главам из файла соответствия (раунд C)."""
    from urllib.parse import quote
    from . import bank as bankmod, config
    from .auth import audit, require_staff
    from .core import LOCAL_TZ, Raw, bad, iso, now_dt
    from .teacher import _fio, _group_ids, _table_data
    u = require_staff(req)
    con = req.con
    gids = _group_ids(req)
    ids = None
    if req.query.get("ids"):
        try:
            ids = [int(x) for x in req.query["ids"].split(",") if x.strip()][:500]
        except ValueError:
            raise bad("ids — числа через запятую")
    from . import grading
    b = bankmod.current(con)
    mp = with_grading(load_map(config.JOURNAL_MAP_FILE), grading.load())
    rm = resolve_map(mp, b.chapters)
    need = {s["chapter"] for s in rm["pr"] + rm["lab"] if s} | set(rm["final"])
    studs: dict = {}
    for ch in b.chapters:
        if ch["id"] not in need:
            continue
        data = _table_data(req, gids, ch, ids)
        for r in data["rows"]:
            s = r["_row"]
            e = studs.setdefault(s["id"], {"id": s["id"], "name": _fio(s), "group": r["group"]["name"], "cells": {}, "att": {},
                                           "fin": {}})
            e["cells"].update({k: v for k, v in r["cells"].items() if k != "attestation"})
            e["att"][ch["id"]] = r["cells"].get("attestation") or {}
            e["fin"][ch["id"]] = r.get("final")
    tz_min = int(LOCAL_TZ.utcoffset(None).total_seconds() // 60)
    model = build_model(con, b.chapters, mp, list(studs.values()), tz_min, iso(now_dt()))
    body = to_xlsx(render_parts(model))
    gname = "all" if req.params.get("groupId") == "all" else (model["groups"][0]["name"] if model["groups"] else "group")
    fname = f"vedomost-{gname}{'-vybrannye-' + str(len(ids)) if ids else ''}.xlsx"
    audit(con, u["id"], "export_xlsx", f"groups:{','.join(map(str, gids))}", {"rows": len(studs)})
    return 200, Raw(body, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    [("Content-Disposition", f"attachment; filename=\"{fname}\"; filename*=UTF-8''{quote(fname)}")])

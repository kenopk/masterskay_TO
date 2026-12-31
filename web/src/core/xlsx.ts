// Ведомость Excel (.xlsx) в демо — тот же алгоритм, что server/journal.py render_parts (раунд C, 30.12.2026).
// Совпадение частей книги побайтно проверяют tests/server/test_journal.py и tests/web/journal.test.ts по общему
// tests/fixtures/journal-golden.json. Формат — Office Open XML SpreadsheetML (ECMA-376); zip — без сжатия (метод 0, stored),
// CRC-32 по ISO 3309. Только стандартные возможности браузера/Node (TextEncoder, Uint8Array).
import { flagLines } from "./flags.ts";
import type { JournalFlag } from "./flags.ts";

export type JInfo = { score: number | null; status?: string; closedAt?: string | null; answers?: number; passes?: number; lastAt?: string | null;
  firstTryPct?: number | null; locked?: boolean; solved?: number; total?: number;
  /** §25: флаги по видам с номерами заданий (как у студента) */ flags?: JournalFlag[] };
export type JFinalPart = { chapter: string; no: number; title?: string; scorePct: number | null; passed?: boolean; at?: string | null; attempts?: number };
/** §26: устный ответ по главе (для «Устно» и примечания) */
export type JOralPart = { chapter: string; no: number; title?: string; status: "none" | "graded" | "no_answer"; enteredPoints: number | null;
  countedPoints: number | null; capped: boolean; labPct: number | null; examPct: number | null; labPoints?: number | null; examPoints?: number | null;
  at: string | null; by: string | null };
export type JOral = { score: number | null; text: string | null; parts: JOralPart[] };
export type JStudent = { name: string; pr: Record<string, JInfo>; lab: Record<string, JInfo>; final?: { score: number | null; parts: JFinalPart[] }; oral?: JOral };
export type JSlot = { woId: string; no: string; title: string; chapter: string; chapterTitle?: string } | null;
export type JournalModel = { title: string; generatedAt: string; tzMin: number; prCols: number; labCols: number;
  weights: { lab: number; pr: number; final: number; oral: number }; grade: [number, string][]; gradeElse: string;
  /** §26.4: устно — балл 0..oralMax; перевод балла в % итога */ oralMax?: number; oralToPct?: [number, number][] | null;
  pr: JSlot[]; lab: JSlot[]; finalNos: number[]; groups: { name: string; students: JStudent[] }[] };
export type JournalMap = { prCols?: number; labCols?: number; lab?: (string | null)[]; pr?: (string | null)[] | null; final?: string[]; blankNotStarted?: boolean };
/** §26: настройки итога (server/grading.json → bank.demo.json.grading) */
export type Grading = { weights: { lab: number; exam: number; oral: number }; grade: [number, string][]; gradeElse: string;
  oral?: { max: number; toPct: [number, number][] } };
const DEFAULT_TO_PCT: [number, number][] = [[5, 100], [4, 80], [3, 60], [2, 40], [1, 20], [0, 0]];

export const AUTHOR = "Мастерская КСиК";
export const DEFAULT_MAP: Required<Omit<JournalMap, "pr">> & { pr: (string | null)[] | null } = { prCols: 18, labCols: 5,
  lab: ["wo-1.9", "wo-1.10", "wo-1.11"], pr: null, final: ["ch1"], blankNotStarted: false };
export const NO_ORAL = "не ответил", WAIT_ORAL = "ждёт устного ответа", ANNULLED = "аннулировано";
/** §26: веса и пороги ведомости — из grading (Лаб, Финал = аттестация, Устно; Практ 0) — зеркало journal.with_grading. */
export function withGrading<T extends object>(m: T, g: Grading): T & { weights: JournalModel["weights"]; grade: [number, string][]; gradeElse: string;
  oralMax: number; oralToPct: [number, number][] } {
  return { ...m, weights: { lab: g.weights.lab, pr: 0, final: g.weights.exam, oral: g.weights.oral }, grade: g.grade, gradeElse: g.gradeElse,
    oralMax: g.oral?.max ?? 5, oralToPct: g.oral?.toPct?.length ? g.oral.toPct : DEFAULT_TO_PCT };
}

// ---------------------------------------------------------------- помощники (зеркало journal.py)
export function col(n: number): string {
  let s = "";
  while (n) { const r = (n - 1) % 26; n = Math.floor((n - 1) / 26); s = String.fromCharCode(65 + r) + s; }
  return s;
}
export function esc(v: unknown): string {
  const s = [...String(v)].filter((ch) => ch === "\n" || ch === "\t" || ch.codePointAt(0)! >= 32).join("");
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
const num = (x: number): string => String(x);
export function dt(iso: string | null | undefined, tzMin: number): string {
  if (!iso) return "";
  const z = /([zZ]|[+-]\d\d:?\d\d)$/.test(iso) ? iso : `${iso}Z`;
  const d = new Date(new Date(z).getTime() + tzMin * 60000);
  const p = (n: number, w = 2) => String(n).padStart(w, "0");
  return `${p(d.getUTCDate())}.${p(d.getUTCMonth() + 1)}.${p(d.getUTCFullYear(), 4)} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`;
}
const avg = (v: number[]) => (v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0);
export function layout(m: { prCols: number; labCols: number }) {
  const p = m.prCols, l = m.labCols, lrt = 10 + p, w0 = lrt + l + 1;
  return { pr0: 10, prN: 9 + p, lrt, lab0: lrt + 1, labN: lrt + l, w0, last: w0 + 4 };
}
/** 72 → «72», 72.5 → «72,5» (зеркало journal.pctx) */
export const pctx = (x: number | null | undefined): string => num(x as number).replace(".", ",");
function gradeOf(m: JournalModel, c: number): string {
  for (const [th, g] of m.grade) if (c >= th) return String(g);
  return String(m.gradeElse);
}
/** §26.4: процент → балл по порогам оценки (как journal.pts_of); оценка не числом → 0. */
function ptsOf(m: JournalModel, c: number): number {
  const v = Number(gradeOf(m, c));
  return Number.isInteger(v) ? v : 0;
}
/** §26.4: перевод устного балла в % — по возрастанию, с 0 → 0 %, если в настройках нет строки для 0 (journal.oral_scale). */
function oralScale(m: JournalModel): [number, number][] {
  const sc = (m.oralToPct ?? DEFAULT_TO_PCT).map(([p, v]) => [Math.trunc(p), v] as [number, number]).sort((a, b) => a[0] - b[0]);
  return sc.length && sc[0]![0] <= 0 ? sc : [[0, 0], ...sc];
}
function oralToPct(m: JournalModel, pts: number): number {
  let v = 0;
  for (const [p, pct] of oralScale(m)) if (pts >= p) v = pct;
  return v;
}
/** §26.4: формула «процент → балл»: IF(x>=85,5,IF(x>=75,4,IF(x>=50,3,2))) (journal.pts_f). */
function ptsF(m: JournalModel, x: string): string {
  const n = (gr: string | number) => { const v = Number(gr); return Number.isInteger(v) && String(gr).trim() !== "" ? String(v) : "0"; };
  return m.grade.map(([th, gr]) => `IF(${x}>=${th},${n(gr)},`).join("") + n(m.gradeElse) + ")".repeat(m.grade.length);
}
const pctOrDash = (x: number | null | undefined) => (x == null ? "—" : `${pctx(x)} %`);
function cellComment(m: JournalModel, slot: NonNullable<JSlot>, info: JInfo | undefined): string | null {
  const tz = m.tzMin;
  if (!info || (info.status === "not_started" && !info.answers)) return null;
  const lines = [`Работа ${slot.no} «${slot.title}»`];
  if (info.status === "closed") lines.push(`Закрыта: ${dt(info.closedAt, tz)}`);
  else if (info.status === "in_progress") lines.push(`Не закрыта: решено ${info.solved ?? 0} из ${info.total ?? 0}`);
  else lines.push("Не начата");
  lines.push(`Попыток (ответов): ${info.answers ?? 0}; прохождений: ${info.passes ?? 0}`);
  lines.push(`Последняя попытка: ${dt(info.lastAt, tz) || "—"}`);
  if (info.firstTryPct != null) lines.push(`С первой попытки: ${info.firstTryPct} %` + (info.locked ? " · зачтена (80 %)" : ""));
  lines.push(...flagLines(slot.no, info.flags));   // §25
  return lines.join("\n");
}
function oralComment(m: JournalModel, info: JOral | undefined): string | null {
  const parts = info?.parts ?? [];
  if (!parts.some((p) => p.status === "graded" || p.status === "no_answer")) return null;
  return parts.map((p) => {
    const head = `Устный ответ, глава ${p.no}: `;
    const when = (p.at ? ` · ${dt(p.at, m.tzMin)}` : "") + (p.by ? ` · ${p.by}` : "");
    if (p.status === "no_answer") return head + "не ответил — результаты главы аннулированы" + when;
    const mx = m.oralMax ?? 5;
    if (p.status === "graded") return head + (p.capped
      ? `введено ${p.enteredPoints} из ${mx}, учтено ${p.countedPoints} (не выше меньшей из оценок: лабы ${p.labPoints} (${pctOrDash(p.labPct)}), аттестация ${p.examPoints} (${pctOrDash(p.examPct)}))`
      : `${p.countedPoints} из ${mx}`) + when;
    return head + WAIT_ORAL;
  }).join("\n");
}
function finalComment(m: JournalModel, info: JStudent["final"]): string | null {
  const parts = info?.parts ?? [];
  if (!parts.some((p) => p.scorePct != null)) return null;
  return parts.map((p) => p.scorePct == null ? `Аттестация главы ${p.no}: не сдавал`
    : `Аттестация главы ${p.no}: ${p.scorePct} % · ${p.passed ? "сдана" : "не сдана"} · ${dt(p.at, m.tzMin)}; попыток: ${p.attempts ?? 0}`).join("\n");
}

// ---------------------------------------------------------------- XML
const X_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const X_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const P_REL = "http://schemas.openxmlformats.org/package/2006/relationships";
const HDR = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
const STYLES = HDR + `<styleSheet xmlns="${X_MAIN}">`
  + '<fonts count="4"><font><sz val="11"/><color rgb="FF000000"/><name val="Calibri"/><family val="2"/><charset val="204"/></font>'
  + '<font><b/><sz val="11"/><color rgb="FF000000"/><name val="Calibri"/><family val="2"/><charset val="204"/></font>'
  + '<font><b/><sz val="11"/><color rgb="FF000000"/><name val="Times New Roman"/><family val="1"/><charset val="204"/></font>'
  + '<font><b/><sz val="13"/><color rgb="FF000000"/><name val="Calibri"/><family val="2"/><charset val="204"/></font></fonts>'
  + '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
  + '<fill><patternFill patternType="solid"><fgColor rgb="FFF2F2F5"/><bgColor indexed="64"/></patternFill></fill></fills>'
  + '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
  + '<border><left style="thin"><color auto="1"/></left><right style="thin"><color auto="1"/></right>'
  + '<top style="thin"><color auto="1"/></top><bottom style="thin"><color auto="1"/></bottom><diagonal/></border></borders>'
  + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
  + '<cellXfs count="11">'
  + '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
  + '<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
  + '<xf numFmtId="2" fontId="2" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'
  + '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'
  + '<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center"/></xf>'
  + '<xf numFmtId="49" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
  + '<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center"/></xf>'
  + '<xf numFmtId="2" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center"/></xf>'
  + '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
  + '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
  + '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
  + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
  + '<dxfs count="1"><dxf><font><color rgb="FF006100"/></font><fill><patternFill><bgColor rgb="FFE2EFDA"/></patternFill></fill></dxf></dxfs>'
  + "</styleSheet>";
const S_HEAD = 1, S_TOTAL = 2, S_VAL = 3, S_NO = 4, S_FIO = 5, S_W = 6, S_AVG = 7, S_TEXT = 8, S_TITLE = 9, S_THEAD = 10;

const cStr = (ref: string, s: unknown, st: number) => `<c r="${ref}" s="${st}" t="inlineStr"><is><t xml:space="preserve">${esc(s)}</t></is></c>`;
const cNum = (ref: string, v: number, st: number) => `<c r="${ref}" s="${st}"><v>${num(v)}</v></c>`;
const cF = (ref: string, f: string, v: number | string, st: number, text = false) => text
  ? `<c r="${ref}" s="${st}" t="str"><f>${esc(f)}</f><v>${esc(v)}</v></c>` : `<c r="${ref}" s="${st}"><f>${esc(f)}</f><v>${num(v as number)}</v></c>`;
const cEmpty = (ref: string, st: number) => `<c r="${ref}" s="${st}"/>`;
const row = (r: number, cells: string[], ht?: number) => `<row r="${r}"${ht ? ` ht="${num(ht)}" customHeight="1"` : ""}>${cells.join("")}</row>`;
type Cm = [string, number, number, string];

function groupSheet(m: JournalModel, g: { name: string; students: JStudent[] }): [string, Cm[]] {
  const L = layout(m);
  const P = L.pr0, LB = L.lab0, W0 = L.w0, lrt = L.lrt, prN = L.prN, labN = L.labN, last = L.last;
  const head1 = new Map<number, string>([[1, "№"], [2, "ФИО"], [3, "Итого"], [4, "Предварительная оценка"], [5, "Билет"], [6, "ОЦЕНКА"], [7, "Финал"],
    [8, "Устно"], [9, "итого ПР"], [P, "Практические работы"], [lrt, "итого ЛР"], [LB, "Лабораторные работы"], [W0, "ВЕС ОЦЕНОК"]]);
  const head2 = new Map<number, string>([[W0, "ИТОГО"], [W0 + 1, "Лаб"], [W0 + 2, "Практ"], [W0 + 3, "Финал"], [W0 + 4, "Устно"]]);
  for (let i = 0; i < m.prCols; i++) head2.set(P + i, `ПР №${i + 1}`);
  for (let i = 0; i < m.labCols; i++) head2.set(LB + i, `Лаб №${i + 1}`);
  const cols = Array.from({ length: last }, (_, i) => i + 1);
  const rows = [row(1, cols.map((c) => head1.has(c) ? cStr(`${col(c)}1`, head1.get(c), S_HEAD) : cEmpty(`${col(c)}1`, S_HEAD)), 26.25),
    row(2, cols.map((c) => head2.has(c) ? cStr(`${col(c)}2`, head2.get(c), S_HEAD) : cEmpty(`${col(c)}2`, S_HEAD)), 19.5)];
  const w = m.weights, wsum = w.lab + w.pr + w.final + w.oral;
  const comments: Cm[] = [];
  const students = g.students, nRows = Math.max(1, students.length);
  for (let i = 0; i < nRows; i++) {
    const r = 3 + i, st = i < students.length ? students[i]! : null;
    const cells: string[] = [], prVals: number[] = [], labVals: number[] = [], prCells: string[] = [], labCells: string[] = [];
    for (const [kind, n, c0, vals, out] of [["pr", m.prCols, P, prVals, prCells], ["lab", m.labCols, LB, labVals, labCells]] as const) {
      const slots = kind === "pr" ? m.pr : m.lab;
      for (let k = 0; k < n; k++) {
        const ref = `${col(c0 + k)}${r}`;
        const slot = k < slots.length ? slots[k] : null;
        const info = st ? st[kind][String(k + 1)] : undefined;
        if (st && slot && info && info.score != null) {
          out.push(cNum(ref, info.score, S_VAL)); vals.push(info.score);
          const cm = cellComment(m, slot, info);
          if (cm) comments.push([ref, r - 1, c0 + k - 1, cm]);
        } else out.push(cEmpty(ref, S_VAL));
      }
    }
    const fin = st?.final;
    const finV = st ? fin?.score ?? null : null;
    const oral: Partial<JOral> = st?.oral ?? {};
    const hV = avg(prVals), lrV = avg(labVals), gV = finV ?? 0;
    const cV: number | string = oral.text === NO_ORAL ? ANNULLED : oral.score == null ? WAIT_ORAL
      : wsum === 0 ? 0 : (hV * w.pr + lrV * w.lab + gV * w.final + oralToPct(m, Math.max(0, Math.min(oral.score, ptsOf(m, lrV), ptsOf(m, gV)))) * w.oral) / wsum;
    cells.push(cF(`A${r}`, `ROW(A${r - 2})`, r - 2, S_NO));
    cells.push(st ? cStr(`B${r}`, st.name, S_FIO) : cEmpty(`B${r}`, S_FIO));
    if (st) {
      const sc = oralScale(m);
      const oF = `LOOKUP(MAX(0,MIN(H${r},${ptsF(m, `${col(lrt)}${r}`)},${ptsF(m, `N(G${r})`)})),{${sc.map(([p]) => p).join(",")}},{${sc.map(([, v]) => num(v)).join(",")}})`;
      cells.push(cF(`C${r}`, `IF(H${r}="${NO_ORAL}","${ANNULLED}",IF(H${r}="","${WAIT_ORAL}",IF($${col(W0)}$3=0,0,`
        + `(I${r}*$${col(W0 + 2)}$3+${col(lrt)}${r}*$${col(W0 + 1)}$3+G${r}*$${col(W0 + 3)}$3`
        + `+${oF}*$${col(W0 + 4)}$3)/$${col(W0)}$3)))`, cV, S_TOTAL, typeof cV === "string"));
      const gf = `IF(ISNUMBER(C${r}),` + m.grade.map(([th, gr]) => `IF(C${r}>=${th},"${gr}",`).join("") + `"${m.gradeElse}"` + ")".repeat(m.grade.length) + ',"")';
      cells.push(cF(`D${r}`, gf, typeof cV === "string" ? "" : gradeOf(m, cV), S_TOTAL, true));
    } else cells.push(cEmpty(`C${r}`, S_TOTAL), cEmpty(`D${r}`, S_TOTAL));
    cells.push(cEmpty(`E${r}`, S_VAL), cEmpty(`F${r}`, S_VAL));
    if (st && finV != null) {
      cells.push(cNum(`G${r}`, finV, S_VAL));
      const cm = finalComment(m, fin);
      if (cm) comments.push([`G${r}`, r - 1, 6, cm]);
    } else cells.push(cEmpty(`G${r}`, S_VAL));
    if (st && (oral.score != null || oral.text)) {
      cells.push(oral.score != null ? cNum(`H${r}`, oral.score, S_VAL) : cStr(`H${r}`, oral.text, S_VAL));
      const cm = oralComment(m, st.oral);
      if (cm) comments.push([`H${r}`, r - 1, 7, cm]);
    } else cells.push(cEmpty(`H${r}`, S_VAL));
    cells.push(st ? cF(`I${r}`, `IFERROR(AVERAGE(${col(P)}${r}:${col(prN)}${r}),0)`, hV, S_AVG) : cEmpty(`I${r}`, S_AVG));
    cells.push(...prCells);
    cells.push(st ? cF(`${col(lrt)}${r}`, `IFERROR(AVERAGE(${col(LB)}${r}:${col(labN)}${r}),0)`, lrV, S_AVG) : cEmpty(`${col(lrt)}${r}`, S_AVG));
    cells.push(...labCells);
    if (r === 3) cells.push(cF(`${col(W0)}3`, `${col(W0 + 1)}3+${col(W0 + 2)}3+${col(W0 + 3)}3+${col(W0 + 4)}3`, wsum, S_W),
      cNum(`${col(W0 + 1)}3`, w.lab, S_W), cNum(`${col(W0 + 2)}3`, w.pr, S_W), cNum(`${col(W0 + 3)}3`, w.final, S_W), cNum(`${col(W0 + 4)}3`, w.oral, S_W));
    rows.push(row(r, cells));
  }
  const lastR = 2 + nRows;
  const widths = new Map<number, number>([[1, 4.5546875], [2, 33.6640625], [3, 12.6640625], [4, 10.109375], [5, 8.5546875], [6, 10.6640625], [7, 8.5546875], [8, 9.5546875], [9, 9.44140625], [lrt, 8.44140625]]);
  const colsXml = cols.map((c) => {
    const wd = widths.get(c) ?? (P <= c && c <= prN ? 7.88671875 : LB <= c && c <= labN ? 8.109375 : 8.5546875);
    return `<col min="${c}" max="${c}" width="${num(wd)}"${c === 5 || c === 6 ? ' hidden="1"' : ""} customWidth="1"/>`;
  });
  const merges = ["A", "B", "C", "D", "E", "F", "G", "H", "I"].map((x) => `${x}1:${x}2`).concat(
    [`${col(P)}1:${col(prN)}1`, `${col(lrt)}1:${col(lrt)}2`, `${col(LB)}1:${col(labN)}1`, `${col(W0)}1:${col(last)}1`]);
  const mergesXml = merges.map((x) => `<mergeCell ref="${x}"/>`).join("");
  const cf = `G3:H${lastR} ${col(P)}3:${col(prN)}${lastR} ${col(LB)}3:${col(labN)}${lastR}`;
  const xml = HDR + `<worksheet xmlns="${X_MAIN}" xmlns:r="${X_REL}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>`
    + `<dimension ref="A1:${col(last)}${lastR}"/>`
    + '<sheetViews><sheetView workbookViewId="0"><pane xSplit="3" ySplit="2" topLeftCell="D3" activePane="bottomRight" state="frozen"/>'
    + '<selection pane="topRight"/><selection pane="bottomLeft"/><selection pane="bottomRight" activeCell="D3" sqref="D3"/></sheetView></sheetViews>'
    + '<sheetFormatPr defaultRowHeight="14.4"/>'
    + `<cols>${colsXml.join("")}</cols><sheetData>${rows.join("")}</sheetData>`
    + `<autoFilter ref="B2:${col(labN)}${lastR}"/>`
    + `<mergeCells count="${merges.length}">${mergesXml}</mergeCells>`
    + `<conditionalFormatting sqref="${cf}"><cfRule type="cellIs" dxfId="0" priority="1" operator="greaterThanOrEqual"><formula>100</formula></cfRule></conditionalFormatting>`
    + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>'
    + '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
    + (comments.length ? '<legacyDrawing r:id="rId2"/>' : "") + "</worksheet>";
  return [xml, comments];
}

function commentsXml(cm: Cm[]): string {
  const items = cm.map(([ref, , , t]) => `<comment ref="${ref}" authorId="0"><text><t xml:space="preserve">${esc(t)}</t></text></comment>`).join("");
  return HDR + `<comments xmlns="${X_MAIN}"><authors><author>${esc(AUTHOR)}</author></authors><commentList>${items}</commentList></comments>`;
}
function vmlXml(k: number, cm: Cm[]): string {
  const shapes = cm.map(([, r0, c0, t], i) => {
    const hgt = 14 * (t.split("\n").length) + 8;
    return `<v:shape id="_x0000_s${1024 * k + i + 1}" type="#_x0000_t202" style="position:absolute;margin-left:59.25pt;`
      + `margin-top:1.5pt;width:230pt;height:${hgt}pt;z-index:${i + 1};visibility:hidden" fillcolor="#ffffe1" o:insetmode="auto">`
      + '<v:fill color2="#ffffe1"/><v:shadow on="t" color="black" obscured="t"/><v:path o:connecttype="none"/>'
      + '<v:textbox style="mso-direction-alt:auto"><div style="text-align:left"></div></v:textbox>'
      + '<x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/>'
      + `<x:Anchor>${c0 + 1}, 15, ${r0}, 2, ${c0 + 5}, 15, ${r0 + 6}, 16</x:Anchor><x:AutoFill>False</x:AutoFill>`
      + `<x:Row>${r0}</x:Row><x:Column>${c0}</x:Column></x:ClientData></v:shape>`;
  }).join("");
  return '<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" '
    + 'xmlns:x="urn:schemas-microsoft-com:office:excel">'
    + `<o:shapelayout v:ext="edit"><o:idmap v:ext="edit" data="${k}"/></o:shapelayout>`
    + '<v:shapetype id="_x0000_t202" coordsize="21600,21600" o:spt="202" path="m,l,21600r21600,l21600,xe">'
    + '<v:stroke joinstyle="miter"/><v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>'
    + shapes + "</xml>";
}
type TVal = string | number | null | undefined;
function tableSheet(title: string, head: string[], body: TVal[][], widths: number[], notes: string[] = []): string {
  const rows = [row(1, [cStr("A1", title, S_TITLE)], 21)];
  let r = 2;
  for (const line of notes) { rows.push(row(r, [cStr(`A${r}`, line, 0)])); r++; }
  r += notes.length ? 1 : 0;
  const hr = r;
  rows.push(row(r, head.map((x, i) => cStr(`${col(i + 1)}${r}`, x, S_THEAD)), 30));
  for (const line of body) {
    r++;
    rows.push(row(r, line.map((v, i) => {
      const ref = `${col(i + 1)}${r}`;
      return v == null || v === "" ? cEmpty(ref, S_TEXT) : typeof v === "number" ? cNum(ref, v, S_VAL) : cStr(ref, v, S_TEXT);
    })));
  }
  const colsXml = widths.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${num(w)}" customWidth="1"/>`).join("");
  const lastc = col(Math.max(1, head.length));
  return HDR + `<worksheet xmlns="${X_MAIN}" xmlns:r="${X_REL}"><dimension ref="A1:${lastc}${r}"/>`
    + `<sheetViews><sheetView workbookViewId="0"><pane ySplit="${hr}" topLeftCell="A${hr + 1}" activePane="bottomLeft" state="frozen"/>`
    + '<selection pane="bottomLeft"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="14.4"/>'
    + `<cols>${colsXml}</cols><sheetData>${rows.join("")}</sheetData>`
    + (body.length ? `<autoFilter ref="A${hr}:${lastc}${r}"/>` : "")
    + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/></worksheet>';
}
const STATUS_RU: Record<string, string> = { closed: "закрыта", in_progress: "в работе", not_started: "не начата" };
function detailBody(m: JournalModel): TVal[][] {
  const out: TVal[][] = [];
  for (const g of m.groups) for (const st of g.students) {
    for (const [kind, slots, label] of [["pr", m.pr, "ПР"], ["lab", m.lab, "Лаб"]] as const) {
      slots.forEach((slot, k) => {
        if (!slot) return;
        const info: Partial<JInfo> = st[kind][String(k + 1)] ?? {};
        out.push([st.name, g.name, `${label} №${k + 1}`, `Работа ${slot.no}`, slot.title, info.score ?? null, STATUS_RU[info.status ?? ""] ?? "не начата",
          dt(info.closedAt, m.tzMin), info.answers ?? 0, info.passes ?? 0, dt(info.lastAt, m.tzMin), info.firstTryPct ?? null, info.locked ? "да" : ""]);
      });
    }
    for (const p of st.final?.parts ?? [])
      out.push([st.name, g.name, "Финал", `Аттестация главы ${p.no}`, p.title ?? "", p.scorePct ?? null,
        p.scorePct != null ? (p.passed ? "сдана" : "не сдана") : "не сдавал", dt(p.at, m.tzMin), p.attempts ?? 0, "", "", null, ""]);
    for (const p of st.oral?.parts ?? [])   // §26
      out.push([st.name, g.name, "Устно", `Устный ответ, глава ${p.no}`, p.title ?? "", p.status === "graded" ? p.countedPoints : null,
        p.status === "no_answer" ? "аннулировано: не ответил" : p.status === "graded" ? (p.capped ? `балл учтён (введено ${p.enteredPoints})` : "балл учтён") : WAIT_ORAL,
        dt(p.at, m.tzMin), "", "", "", null, ""]);
  }
  return out;
}
function mapBody(m: JournalModel): TVal[][] {
  const L = layout(m);
  const out: TVal[][] = [];
  for (const [slots, n, c0, label] of [[m.pr, m.prCols, L.pr0, "ПР"], [m.lab, m.labCols, L.lab0, "Лаб"]] as const)
    for (let k = 0; k < n; k++) {
      const slot = k < slots.length ? slots[k] : null;
      out.push([`${label} №${k + 1}`, col(c0 + k), slot ? `Работа ${slot.no}` : "—", slot ? slot.title : "(не используется)", slot ? slot.woId : "", slot ? slot.chapterTitle ?? "" : ""]);
    }
  out.push(["Финал", "G", "Аттестация", m.finalNos.map((x) => `глава ${x}`).join(", ") || "—", "", ""]);
  out.push(["Устно", "H", "Устный ответ", m.finalNos.map((x) => `глава ${x}`).join(", ") || "—", "", ""]);
  return out;
}
function mapNotes(m: JournalModel): string[] {
  const w = m.weights, s = w.lab + w.pr + w.final + w.oral;
  const pct = (x: number) => (s ? String(Math.round((1000 * x) / s) / 10).replace(".", ",") : "0");
  const th = m.grade.map(([t, g]) => `≥ ${t} — «${g}»`).join(", ");
  return [
    `Выгружено ${dt(m.generatedAt, m.tzMin)} (МСК). Лист на каждую группу; посещаемость убрана.`,
    `Итого = (итого ПР × Практ + итого ЛР × Лаб + Финал × Финал + Устно × Устно) / ИТОГО. Веса: Лаб ${w.lab}, Практ ${w.pr}, `
      + `Финал (аттестация) ${w.final}, Устно ${w.oral} → доли: ЛР ${pct(w.lab)} %, ПР ${pct(w.pr)} %, Финал ${pct(w.final)} %, `
      + `Устно ${pct(w.oral)} %. Веса меняются в строке 3 справа («ВЕС ОЦЕНОК»); в игре — server/grading.json.`,
    `Устно — балл от 0 до ${m.oralMax ?? 5}. Учитывается не выше меньшей из оценок «итого ЛР» и «Финал», переведённых `
      + `в балл по порогам оценки (формула MIN). В Итого балл идёт процентом: `
      + [...oralScale(m)].sort((a, b) => b[0] - a[0]).map(([p, v]) => `${p} → ${num(v)} %`).join(", ") + " (формула LOOKUP). "
      + `«${NO_ORAL}» — Итого «${ANNULLED}» (результаты не удалены); пусто — «${WAIT_ORAL}». `
      + "Примечание к «Устно»: введено и учтено, когда и кто поставил.",
    `Предварительная оценка: ${th}, иначе «${m.gradeElse}» (как в образце).`,
    "Оценка за работу (0–100) — % заданий, решённых с первой попытки, когда работа закрыта; не закрыта или не начата — 0 (как «не сдано» в образце). "
      + "Итого ПР / итого ЛР — среднее по столбцам, где стоит работа игры. Финал — % аттестации главы.",
    "Примечание к ячейке (красный уголок): дата и время закрытия, число попыток (ответов) и прохождений, время последней попытки. Те же данные — на листе «Подробно».",
    "Макросы образца (сортировка двойным щелчком по «Итого», подсветка активной строки) в .xlsx не переносятся: сортируйте фильтром в строке 2.",
  ];
}
function sheetName(s: string, used: Set<string>): string {
  const base = [...s].map((ch) => ('[]:*?/\\'.includes(ch) ? "_" : ch)).join("").slice(0, 28) || "Группа";
  let name = base, i = 2;
  while (used.has(name.toLowerCase())) { name = `${base.slice(0, 25)} (${i})`; i++; }
  used.add(name.toLowerCase());
  return name;
}

/** Модель → {путь в zip: текст}; тот же результат, что journal.render_parts. */
export function renderParts(m: JournalModel): Record<string, string> {
  const parts: Record<string, string> = {};
  const used = new Set(["подробно", "соответствие"]);
  const sheets: [string, number, boolean][] = [];
  const groups = m.groups.length ? m.groups : [{ name: "Группа", students: [] }];
  let k = 0;
  for (const g of groups) {
    k++;
    const [xml, cm] = groupSheet(m, g);
    parts[`xl/worksheets/sheet${k}.xml`] = xml;
    if (cm.length) {
      parts[`xl/comments${k}.xml`] = commentsXml(cm);
      parts[`xl/drawings/vmlDrawing${k}.vml`] = vmlXml(k, cm);
      parts[`xl/worksheets/_rels/sheet${k}.xml.rels`] = HDR + `<Relationships xmlns="${P_REL}">`
        + `<Relationship Id="rId1" Type="${X_REL}/comments" Target="../comments${k}.xml"/>`
        + `<Relationship Id="rId2" Type="${X_REL}/vmlDrawing" Target="../drawings/vmlDrawing${k}.vml"/></Relationships>`;
    }
    sheets.push([sheetName(g.name, used), k, cm.length > 0]);
  }
  k++;
  parts[`xl/worksheets/sheet${k}.xml`] = tableSheet("Подробно: каждая работа каждого студента",
    ["ФИО", "Группа", "Столбец", "Работа игры", "Название", "Оценка", "Статус", "Закрыта (МСК)", "Ответов", "Прохождений", "Последняя попытка (МСК)", "С первой попытки, %", "Зачтена 80 %"],
    detailBody(m), [30, 9, 9, 12, 28, 8, 10, 16, 9, 11, 18, 11, 10]);
  sheets.push(["Подробно", k, false]);
  k++;
  parts[`xl/worksheets/sheet${k}.xml`] = tableSheet("Соответствие столбцов ведомости и работ игры «Мастерская КСиК»",
    ["Столбец ведомости", "Буква", "Работа игры", "Название", "id работы", "Глава"], mapBody(m), [18, 8, 13, 34, 10, 34], mapNotes(m));
  sheets.push(["Соответствие", k, false]);
  const labN = col(layout(m).labN);
  const defined = sheets.slice(0, groups.length).map(([n], i) => `<definedName name="_xlnm._FilterDatabase" localSheetId="${i}" hidden="1">`
    + `'${esc(n)}'!$B$2:$${labN}$${2 + Math.max(1, groups[i]!.students.length)}</definedName>`).join("");
  parts["xl/workbook.xml"] = HDR + `<workbook xmlns="${X_MAIN}" xmlns:r="${X_REL}"><bookViews><workbookView activeTab="0"/></bookViews><sheets>`
    + sheets.map(([n, kk]) => `<sheet name="${esc(n)}" sheetId="${kk}" r:id="rId${kk}"/>`).join("")
    + `</sheets><definedNames>${defined}</definedNames><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>`;
  parts["xl/_rels/workbook.xml.rels"] = HDR + `<Relationships xmlns="${P_REL}">`
    + sheets.map(([, kk]) => `<Relationship Id="rId${kk}" Type="${X_REL}/worksheet" Target="worksheets/sheet${kk}.xml"/>`).join("")
    + `<Relationship Id="rId${k + 1}" Type="${X_REL}/styles" Target="styles.xml"/></Relationships>`;
  parts["xl/styles.xml"] = STYLES;
  parts["_rels/.rels"] = HDR + `<Relationships xmlns="${P_REL}">`
    + `<Relationship Id="rId1" Type="${X_REL}/officeDocument" Target="xl/workbook.xml"/>`
    + '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    + `<Relationship Id="rId3" Type="${X_REL}/extended-properties" Target="docProps/app.xml"/></Relationships>`;
  parts["docProps/core.xml"] = HDR + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
    + 'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
    + 'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    + `<dc:title>${esc(m.title)}</dc:title><dc:creator>${esc(AUTHOR)}</dc:creator>`
    + `<dcterms:created xsi:type="dcterms:W3CDTF">${esc(m.generatedAt)}</dcterms:created></cp:coreProperties>`;
  parts["docProps/app.xml"] = HDR + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
    + `<Application>${esc(AUTHOR)}</Application></Properties>`;
  const ov = ['<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
    '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'];
  for (const [, kk, hasC] of sheets) {
    ov.push(`<Override PartName="/xl/worksheets/sheet${kk}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`);
    if (hasC) ov.push(`<Override PartName="/xl/comments${kk}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml"/>`);
  }
  parts["[Content_Types].xml"] = HDR + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    + '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    + '<Default Extension="xml" ContentType="application/xml"/>'
    + '<Default Extension="vml" ContentType="application/vnd.openxmlformats-officedocument.vmlDrawing"/>'
    + ov.join("") + "</Types>";
  return parts;
}

// ---------------------------------------------------------------- соответствие (зеркало load_map/resolve_map)
type WoRef = { id: string; no: string; title: string };
type ChRef = { id: string; no: number; title: string; workOrders: WoRef[] };
export function loadMap(raw: JournalMap | null | undefined): typeof DEFAULT_MAP {
  const m = JSON.parse(JSON.stringify(DEFAULT_MAP)) as typeof DEFAULT_MAP;
  if (raw && typeof raw === "object") for (const k of Object.keys(DEFAULT_MAP) as (keyof JournalMap)[]) if (k in raw) (m as Record<string, unknown>)[k] = raw[k];
  m.prCols = Math.max(1, Math.min(60, Math.trunc(Number(m.prCols) || 18)));
  m.labCols = Math.max(1, Math.min(30, Math.trunc(Number(m.labCols) || 5)));
  return m;
}
export function resolveMap(mp: typeof DEFAULT_MAP, chapters: ChRef[]) {
  const wo = new Map<string, [WoRef, ChRef]>();
  for (const ch of chapters) for (const w of ch.workOrders) wo.set(w.id, [w, ch]);
  const labIds = (mp.lab ?? []).filter((x) => x === null || typeof x === "string");
  let prIds = mp.pr;
  if (prIds == null) {
    const fin = mp.final ?? ["ch1"];
    const chs = chapters.filter((ch) => fin.includes(ch.id));
    prIds = (chs.length ? chs : chapters.slice(0, 1)).flatMap((ch) => ch.workOrders.map((w) => w.id)).filter((id) => !labIds.includes(id));
  }
  const slot = (x: unknown): JSlot => {
    if (typeof x !== "string" || !wo.has(x)) return null;
    const [w, ch] = wo.get(x)!;
    return { woId: x, no: w.no, title: w.title, chapter: ch.id, chapterTitle: `Глава ${ch.no}. ${ch.title}` };
  };
  const final = chapters.filter((ch) => (mp.final ?? []).includes(ch.id));
  return { pr: prIds.map(slot).slice(0, mp.prCols), lab: labIds.map(slot).slice(0, mp.labCols), final: final.map((ch) => ch.id), finalNos: final.map((ch) => ch.no) };
}

// ---------------------------------------------------------------- zip (stored) → Blob/Uint8Array
const CRC = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
  return t;
})();
export function crc32(b: Uint8Array): number {
  let c = 0xFFFFFFFF;
  for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]!) & 0xFF]! ^ (c >>> 8);
  return (c ^ 0xFFFFFFFF) >>> 0;
}
const PART_ORDER = ["[Content_Types].xml", "_rels/.rels", "docProps/core.xml", "docProps/app.xml", "xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/styles.xml"];
export function toXlsx(parts: Record<string, string>): Uint8Array {
  const enc = new TextEncoder();
  const names = PART_ORDER.filter((p) => p in parts).concat(Object.keys(parts).filter((p) => !PART_ORDER.includes(p)).sort());
  const chunks: Uint8Array[] = [], central: Uint8Array[] = [];
  let off = 0;
  const DOS_TIME = 0, DOS_DATE = ((2026 - 1980) << 9) | (1 << 5) | 1;
  for (const n of names) {
    const name = enc.encode(n), data = enc.encode(parts[n]!), crc = crc32(data);
    const lh = new DataView(new ArrayBuffer(30));
    lh.setUint32(0, 0x04034b50, true); lh.setUint16(4, 20, true); lh.setUint16(6, 0x0800, true); lh.setUint16(8, 0, true);
    lh.setUint16(10, DOS_TIME, true); lh.setUint16(12, DOS_DATE, true); lh.setUint32(14, crc, true);
    lh.setUint32(18, data.length, true); lh.setUint32(22, data.length, true); lh.setUint16(26, name.length, true); lh.setUint16(28, 0, true);
    chunks.push(new Uint8Array(lh.buffer), name, data);
    const ch = new DataView(new ArrayBuffer(46));
    ch.setUint32(0, 0x02014b50, true); ch.setUint16(4, 20, true); ch.setUint16(6, 20, true); ch.setUint16(8, 0x0800, true); ch.setUint16(10, 0, true);
    ch.setUint16(12, DOS_TIME, true); ch.setUint16(14, DOS_DATE, true); ch.setUint32(16, crc, true); ch.setUint32(20, data.length, true);
    ch.setUint32(24, data.length, true); ch.setUint16(28, name.length, true); ch.setUint32(42, off, true);
    central.push(new Uint8Array(ch.buffer), name);
    off += 30 + name.length + data.length;
  }
  const cdSize = central.reduce((s, x) => s + x.length, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, names.length, true); end.setUint16(10, names.length, true);
  end.setUint32(12, cdSize, true); end.setUint32(16, off, true);
  const all = [...chunks, ...central, new Uint8Array(end.buffer)];
  const out = new Uint8Array(all.reduce((s, x) => s + x.length, 0));
  let p = 0;
  for (const x of all) { out.set(x, p); p += x.length; }
  return out;
}

// Итог главы (CONTRACT §26, правки заказчика 31.12.2026) — зеркало server/grading.py: 20 % лабы + 30 % аттестация +
// 50 % устно; устная оценка — балл 0..5 (целый), учитывается не выше меньшей из оценок за лабы и аттестацию, переведённых
// в балл по порогам; в итог балл идёт процентом по oral.toPct (5 → 100 %, 4 → 80 %, …); без устного — «ждёт устного
// ответа»; «не ответил» — «аннулировано». Совпадение с сервером — tests/fixtures/grading-cases.json (оба набора тестов).
import type { ChapterFinal } from "../api/types.ts";

export type Grading = { weights: { lab: number; exam: number; oral: number }; grade: [number, string][]; gradeElse: string;
  oral: { max: number; toPct: [number, number][] } };
export const DEFAULT_GRADING: Grading = { weights: { lab: 20, exam: 30, oral: 50 }, grade: [[85, "5"], [75, "4"], [50, "3"]], gradeElse: "2",
  oral: { max: 5, toPct: [[5, 100], [4, 80], [3, 60], [2, 40], [1, 20], [0, 0]] } };
export type OralIn = { enteredPoints?: number | null; noAnswer?: boolean; at?: string | null; by?: string | null; comment?: string | null } | null;

/** Округление до десятых «как в школе» (0,05 → 0,1) — так же, как r1 на сервере. */
export const r1 = (x: number): number => Math.floor(x * 10 + 0.5) / 10;
const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

export function loadGrading(raw: unknown): Grading {
  const g: Grading = JSON.parse(JSON.stringify(DEFAULT_GRADING));
  if (!raw || typeof raw !== "object") return g;
  const r = raw as Partial<Grading>;
  const w = r.weights as Record<string, unknown> | undefined;
  if (w && (["lab", "exam", "oral"] as const).every((k) => typeof w[k] === "number" && (w[k] as number) >= 0))
    g.weights = { lab: w.lab as number, exam: w.exam as number, oral: w.oral as number };
  if (Array.isArray(r.grade) && r.grade.every((x) => Array.isArray(x) && x.length === 2)) g.grade = r.grade;
  if (typeof r.gradeElse === "string" || typeof r.gradeElse === "number") g.gradeElse = String(r.gradeElse);
  const o = r.oral as { max?: unknown; toPct?: unknown } | undefined;
  if (o && typeof o === "object") {
    if (Number.isInteger(o.max) && (o.max as number) >= 1 && (o.max as number) <= 100) g.oral.max = o.max as number;
    const t = o.toPct;
    if (Array.isArray(t) && t.length && t.every((x) => Array.isArray(x) && x.length === 2 && isNum(x[0]) && isNum(x[1])))
      g.oral.toPct = (t as [number, number][]).map(([a, b]) => [Math.trunc(a), b] as [number, number]).sort((a, b) => b[0] - a[0]);
  }
  return g;
}

/** works: работы главы с заданиями (закрыта → % с первой попытки, иначе 0). null — работ нет. */
export function labPct(works: { status: string; firstTryPct: number | null }[]): number | null {
  if (!works.length) return null;
  const vals = works.map((w) => (w.status === "closed" ? (w.firstTryPct != null ? Math.round(w.firstTryPct) : 0) : 0));
  return r1(vals.reduce((a, b) => a + b, 0) / vals.length);
}
export function gradeOf(g: Grading, pct: number): string {
  for (const [th, gr] of g.grade) if (pct >= th) return String(gr);
  return String(g.gradeElse);
}
/** Процент лаб или аттестации → балл по тем же порогам оценки (85 → 5, 75 → 4, 50 → 3, иначе 2); нет — как 0 %. */
export function pointsOf(g: Grading, pct: number | null | undefined): number {
  const v = Number(gradeOf(g, pct ?? 0));
  return Number.isInteger(v) ? v : 0;
}
/** Устный балл → процент для итога по oral.toPct; ниже всех строк — 0. */
export function oralPct(g: Grading, points: number | null): number | null {
  if (points == null) return null;
  for (const [p, pct] of g.oral.toPct) if (points >= p) return pct;
  return 0;
}
/** Миграция прежней устной оценки 0..100 % → балл по тем же порогам (как pct_to_points сервера). */
export function pctToPoints(g: Grading, pct: number | null): number | null {
  return pct == null ? null : Math.max(0, Math.min(g.oral.max, pointsOf(g, pct)));
}

export function finalOf(lab: number | null, exam: number | null, oral: OralIn, g: Grading = DEFAULT_GRADING): ChapterFinal {
  const w = g.weights;
  const labV = lab ?? 0, examV = exam ?? 0;
  const labP = pointsOf(g, lab), examP = pointsOf(g, exam);
  const cap = Math.max(0, Math.min(labP, examP, g.oral.max));
  const o: ChapterFinal["oral"] = { status: "none", enteredPoints: null, countedPoints: null, capPoints: cap, labPoints: labP, examPoints: examP,
    max: g.oral.max, countedPct: null, capped: false, at: null, by: null, comment: null };
  if (oral) {
    o.at = oral.at ?? null; o.by = oral.by ?? null; o.comment = oral.comment ?? null;
    if (oral.noAnswer) o.status = "no_answer";
    else if (oral.enteredPoints != null) {
      const e = Math.trunc(oral.enteredPoints);
      const c = Math.min(e, cap);
      Object.assign(o, { status: "graded", enteredPoints: e, countedPoints: c, countedPct: oralPct(g, c), capped: e > cap });
    }
  }
  const out: ChapterFinal = { weights: { ...w }, labPct: lab, examPct: exam, oral: o, status: "waiting_oral", totalPct: null, grade: null,
    rules: { grade: g.grade.map((x) => [...x] as [number, string]), gradeElse: g.gradeElse, oral: { max: g.oral.max, toPct: g.oral.toPct.map((x) => [...x] as [number, number]) } } };
  if (o.status === "no_answer") out.status = "annulled";
  else if (o.status === "graded") {
    const s = w.lab + w.exam + w.oral;
    const total = s === 0 ? 0 : (labV * w.lab + examV * w.exam + o.countedPct! * w.oral) / s;
    Object.assign(out, { status: "ready", totalPct: r1(total), grade: gradeOf(g, r1(total)) });
  }
  return out;
}

export function pctText(x: number | null | undefined): string {
  return x == null ? "—" : `${String(x).replace(".", ",")} %`;
}
/** Балл: «4», «3,5» (среднее по главам в ведомости), «—». */
export function ptsText(x: number | null | undefined): string {
  return x == null ? "—" : String(Number.isInteger(x) ? x : r1(x)).replace(".", ",");
}
/** «лабы 4 (78 %), аттестация 5 (91 %)» — откуда предел. */
export function capParts(f: ChapterFinal): string {
  return `лабы ${f.oral.labPoints} (${pctText(f.labPct)}), аттестация ${f.oral.examPoints} (${pctText(f.examPct)})`;
}
/** «Не выше 4 — меньшая из оценок: лабы 4 (78 %), аттестация 5 (91 %).» */
export function capLine(f: ChapterFinal): string {
  return `Не выше ${f.oral.capPoints} — меньшая из оценок: ${capParts(f)}.`;
}
/** «5 → 100 %, 4 → 80 %, …» — перевод устного балла в итог. */
export function scaleText(g: Grading): string {
  return g.oral.toPct.map(([p, v]) => `${p} → ${pctText(v)}`).join(", ");
}
/** «85 % и выше → 5, 75 % → 4, 50 % → 3, ниже → 2» */
export function thresholdsText(g: Grading): string {
  return [...g.grade.map(([th, gr], i) => `${th} %${i === 0 ? " и выше" : ""} → ${gr}`), `ниже → ${g.gradeElse}`].join(", ");
}
/** Настройки итога из ChapterFinal (weights + rules) — для «Как считается итог» в кабинете и у студента. */
export function gradingOf(f: ChapterFinal | null | undefined): Grading {
  return f?.rules ? loadGrading({ weights: f.weights, ...f.rules }) : DEFAULT_GRADING;
}
/** Текст «Как считается итог» (тот же, что how_total сервера). */
export function howTotal(g: Grading): string[] {
  const w = g.weights;
  return [
    `Итог = ${w.lab} % лабы + ${w.exam} % аттестация + ${w.oral} % устно.`,
    `Устная оценка — балл от 0 до ${g.oral.max}, целый. В итог балл идёт так: ${scaleText(g)}.`,
    `Устный балл не может быть выше меньшей из оценок за лабы и аттестацию, но может быть ниже. Проценты лаб и аттестации переводятся в балл по порогам оценки: ${thresholdsText(g)}.`,
    "Оценка итога — по тем же порогам.",
  ];
}
export function capHint(f: ChapterFinal): string | null {
  const o = f.oral;
  if (o.status !== "graded" || !o.capped) return null;
  return `Устная оценка не может быть выше меньшей из оценок за лабы и аттестацию (${capParts(f)}): `
    + `введено ${o.enteredPoints}, учтено ${o.countedPoints}.`;
}
export function oralText(f: ChapterFinal): string {
  const o = f.oral;
  if (o.status === "no_answer") return "не ответил";
  if (o.status !== "graded") return "";
  return String(o.countedPoints) + (o.capped ? ` (введено ${o.enteredPoints})` : "");
}
export function totalText(f: ChapterFinal): string {
  if (f.status === "annulled") return "аннулировано";
  if (f.status !== "ready") return "ждёт устного ответа";
  return `${pctText(f.totalPct)} · ${f.grade}`;
}

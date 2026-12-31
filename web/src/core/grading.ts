// Итог главы (CONTRACT §26, правка заказчика 31.12.2026) — зеркало server/grading.py: 20 % лабы + 30 % аттестация +
// 50 % устно; устная оценка учитывается не выше меньшей из оценок за лабы и аттестацию; без устного — «ждёт устного
// ответа»; «не ответил» — «аннулировано». Совпадение с сервером — tests/fixtures/grading-cases.json (оба набора тестов).
import type { ChapterFinal } from "../api/types.ts";

export type Grading = { weights: { lab: number; exam: number; oral: number }; grade: [number, string][]; gradeElse: string };
export const DEFAULT_GRADING: Grading = { weights: { lab: 20, exam: 30, oral: 50 }, grade: [[85, "5"], [75, "4"], [50, "3"]], gradeElse: "2" };
export type OralIn = { enteredPct?: number | null; noAnswer?: boolean; at?: string | null; by?: string | null; comment?: string | null } | null;

/** Округление до десятых «как в школе» (0,05 → 0,1) — так же, как r1 на сервере. */
export const r1 = (x: number): number => Math.floor(x * 10 + 0.5) / 10;

export function loadGrading(raw: unknown): Grading {
  const g: Grading = JSON.parse(JSON.stringify(DEFAULT_GRADING));
  if (!raw || typeof raw !== "object") return g;
  const r = raw as Partial<Grading>;
  const w = r.weights as Record<string, unknown> | undefined;
  if (w && (["lab", "exam", "oral"] as const).every((k) => typeof w[k] === "number" && (w[k] as number) >= 0))
    g.weights = { lab: w.lab as number, exam: w.exam as number, oral: w.oral as number };
  if (Array.isArray(r.grade) && r.grade.every((x) => Array.isArray(x) && x.length === 2)) g.grade = r.grade;
  if (typeof r.gradeElse === "string" || typeof r.gradeElse === "number") g.gradeElse = String(r.gradeElse);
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

export function finalOf(lab: number | null, exam: number | null, oral: OralIn, g: Grading = DEFAULT_GRADING): ChapterFinal {
  const w = g.weights;
  const labV = lab ?? 0, examV = exam ?? 0;
  const cap = r1(Math.min(labV, examV));
  const o: ChapterFinal["oral"] = { status: "none", enteredPct: null, countedPct: null, capPct: cap, capped: false, at: null, by: null, comment: null };
  if (oral) {
    o.at = oral.at ?? null; o.by = oral.by ?? null; o.comment = oral.comment ?? null;
    if (oral.noAnswer) o.status = "no_answer";
    else if (oral.enteredPct != null) {
      const e = Math.trunc(oral.enteredPct);
      Object.assign(o, { status: "graded", enteredPct: e, countedPct: r1(Math.min(e, cap)), capped: e > cap });
    }
  }
  const out: ChapterFinal = { weights: { ...w }, labPct: lab, examPct: exam, oral: o, status: "waiting_oral", totalPct: null, grade: null };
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
export function capHint(f: ChapterFinal): string | null {
  const o = f.oral;
  if (o.status !== "graded" || !o.capped) return null;
  return `Устная оценка не может быть выше меньшей из оценок за лабы (${pctText(f.labPct)}) и аттестацию (${pctText(f.examPct)}): `
    + `введено ${pctText(o.enteredPct)}, учтено ${pctText(o.countedPct)}.`;
}
export function oralText(f: ChapterFinal): string {
  const o = f.oral;
  if (o.status === "no_answer") return "не ответил";
  if (o.status !== "graded") return "";
  return pctText(o.countedPct) + (o.capped ? ` (введено ${pctText(o.enteredPct)})` : "");
}
export function totalText(f: ChapterFinal): string {
  if (f.status === "annulled") return "аннулировано";
  if (f.status !== "ready") return "ждёт устного ответа";
  return `${pctText(f.totalPct)} · ${f.grade}`;
}

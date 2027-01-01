// Демо-банк (dist/bank/bank.demo.json): публичная часть + ключи ответов. Формат — tools/build_bank.py, content/SCHEMA.md.
// Типы описывают только то, что читает клиент; лишние поля банка игнорируются (банк наполняют методист и искатель).
import type { ChapterMerge, Credit, Engine, HeaderPhoto, Lecture, LectureChapter, LectureRef, TaskType } from "./types.ts";

export type BankInstance = { id: string; photo: string | null; payload: Record<string, any>; title?: string; sub?: string; photos?: string[] };
export type BankTask = {
  key: string; no: number; type: TaskType; engine: Engine; level: string; pk: string[];
  title: string; sub: string | null; lecture: LectureRef | null; draft?: boolean;
  /** правка 30.12: обязательный вопрос (один экземпляр, у всех одинаковый) и подпись блока */
  mandatory?: boolean; block?: string;
  /** §29 (01.01.2027): корзина задания — id из buckets его работы */
  bucket?: string;
  instances: BankInstance[]; variantMap: number[];
};
export type BankZone = { id: string; name: string; poly?: [number, number][]; background?: true };
export type BankPhoto = { id: string; src: string; width: number; height: number; caption: string; credit: Credit };
export type BankWorkOrder = { id: string; no: string; section: string; title: string; client: string; request: string; types: string[]; tasks: string[];
  /** §12.4: лекция работы (build_bank) */
  lectureId?: string | null;
  /** §12.6: в работе есть задания-черновики */
  draft?: boolean;
  /** правка 30.12: ключи обязательных вопросов работы */
  mandatory?: string[];
  /** §27 (31.12): сколько заданий выдаётся за одно прохождение (bank.json → tasksPerRun, по умолчанию 100; ≤ базы) */
  perRun?: number;
  /** §29 (01.01.2027): корзины работы — id → сколько выдать за прохождение (сумма = perRun); вместо 70/30 */
  buckets?: Record<string, number>;
  bucketTitles?: Record<string, string>;
  /** §29: тип корзины для добора при нехватке — "text" / "interactive" (иначе по большинству её заданий) */
  bucketKinds?: Record<string, string> };
export type BankChapter = {
  id: string; no: number; title: string; room: string; pk: string[];
  /** §12.6: глава-черновик (текст пометки) и просмотр без допуска */
  draft?: string | null; preview?: boolean;
  /** правка 30.12: предмет в цифре шапки и карта слияния работ (CONTRACT §23) */
  headerPhoto?: HeaderPhoto | null; merge?: ChapterMerge | null;
  sections: { id: string; no: string; title: string; lecture: LectureRef | null; workOrders: string[] }[];
  workOrders: BankWorkOrder[];
  endless?: { tasks: string[]; roundSize?: number };
  attestation?: { tasks: string[]; size?: number; passPct?: number; minutes?: number };
  oral?: (string | { text: string })[];
};
export type DemoBank = {
  bankVersion: string; demo: true; builtAt?: string; warning?: string;
  chapters: BankChapter[];
  plan: { no: number; title: string; room?: string; state: "locked" | "soon" }[];
  tasks: Record<string, BankTask>;
  photos: Record<string, BankPhoto>;
  answers: Record<string, Record<string, any>[]>;
  zones: Record<string, BankZone[]>;
  errorCodes?: Record<string, { what?: string; takt?: Record<string, string>; lecture?: LectureRef | null } | string>;
  oral?: Record<string, { pick?: number; questions: { id: string; task: string; text: string }[] }>;
  /** §12.4: лекции (content/chapter-N/lectures/*.md → JSON-блоки) */
  lectureChapters?: LectureChapter[];
  lectures?: Record<string, Lecture>;
  /** §26 капча: пары «фото × деталь» (зоны verified, пока их нет — checked) */
  captcha?: { tier: string; items: { id: string; photo: string; ask: string; zones: [number, number][][] }[] };
  /** §26: веса итога, пороги и перевод устного балла (копия server/grading.json) */
  grading?: { weights: { lab: number; exam: number; oral: number }; grade: [number, string][]; gradeElse: string; oral?: { max: number; toPct: [number, number][] } };
};

/** Человеческое описание кода ошибки, если методист положил словарь в банк. */
export function errorLabel(bank: DemoBank, code: string | null): string | null {
  if (!code) return null;
  const e = bank.errorCodes?.[code];
  if (!e) return null;
  return typeof e === "string" ? e : (e.what ?? null);
}

/** Работа и участок по ключу задания ch1/wo-1.3/t2. */
export function locateTask(bank: DemoBank, key: string): { chapter: BankChapter; wo: BankWorkOrder | null } | null {
  for (const ch of bank.chapters) {
    const wo = ch.workOrders.find((w) => w.tasks.includes(key)) ?? null;
    if (wo || key.startsWith(ch.id + "/")) return { chapter: ch, wo };
  }
  return null;
}

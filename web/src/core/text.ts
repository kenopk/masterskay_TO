// Поиск и сортировка по ФИО (CONTRACT.md §11.2): без учёта регистра, ё = е, частичное совпадение.

export function normName(s: string): string {
  return (s ?? "").toLocaleLowerCase("ru").replace(/ё/g, "е").replace(/\s+/g, " ").trim();
}

/** Совпадает ли запрос с фамилией или именем (или «фамилия имя»). Пустой запрос — да. */
export function matchName(q: string, name: { last: string; first: string; middle?: string | null }): boolean {
  const nq = normName(q);
  if (!nq) return true;
  const full = normName(`${name.last} ${name.first} ${name.middle ?? ""}`);
  const rev = normName(`${name.first} ${name.last}`);
  return full.includes(nq) || rev.includes(nq);
}

/** Только цифры ASCII: «52-55» → «5255». */
export function digitsOnly(s: string | null | undefined): string {
  return (s ?? "").replace(/[^0-9]/g, "");
}

/** Запрос по группе — первый непробельный символ цифра (CONTRACT.md §11.2). */
export function isGroupQuery(q: string | null | undefined): boolean {
  return /^[0-9]/.test((q ?? "").trimStart());
}

/**
 * Одно поле поиска в кабинете (CONTRACT.md §11.2), как на сервере (teacher._sort_filter):
 * начинается с цифры — префикс номера группы по цифрам («5», «52-», «52-5», «5255»);
 * иначе — часть фамилии/имени/отчества или логина (без регистра, ё = е). Пустой запрос — да.
 */
export function matchStudent(q: string, s: { name: { last: string; first: string; middle?: string | null }; login?: string; group?: string | null }): boolean {
  if (!normName(q)) return true;
  if (isGroupQuery(q)) return !!s.group && digitsOnly(s.group).startsWith(digitsOnly(q));
  return matchName(q, s.name) || (!!s.login && normName(s.login).includes(normName(q)));
}

export const ruCollator = new Intl.Collator("ru", { sensitivity: "base", numeric: true });

/** «Смирнов К.» */
export function shortName(n: { last: string; first: string }): string {
  return `${n.last} ${n.first ? n.first[0] + "." : ""}`.trim();
}

/** «Смирнов Кирилл Андреевич» */
export function fullName(n: { last: string; first: string; middle?: string | null }): string {
  return [n.last, n.first, n.middle ?? ""].filter(Boolean).join(" ");
}

const pad = (n: number) => String(n).padStart(2, "0");

/** Дата для людей в часовом поясе браузера: «24.12.2026» или «24.12.2026 19:42». */
export function fmtDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const s = `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
  return withTime ? `${s} ${pad(d.getHours())}:${pad(d.getMinutes())}` : s;
}

/** Короткая дата «24.12». */
export function fmtDay(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : `${pad(d.getDate())}.${pad(d.getMonth() + 1)}`;
}

/** Склонение: plural(5, "студент", "студента", "студентов"). */
export function plural(n: number, one: string, few: string, many: string): string {
  const a = Math.abs(n) % 100, b = a % 10;
  if (a > 10 && a < 20) return many;
  if (b > 1 && b < 5) return few;
  if (b === 1) return one;
  return many;
}

/** Превышение коротко: «7 мин», «3 ч», «9 дн». */
export function fmtOver(min: number): string {
  if (min < 60) return `${min} мин`;
  if (min < 48 * 60) return `${Math.floor(min / 60)} ч`;
  return `${Math.floor(min / 1440)} дн`;
}

/** «22 мин», «1 ч 05 мин» — сколько ушло. */
export function fmtSpent(min: number | null | undefined): string {
  if (min == null) return "—";
  if (min < 1) return "меньше минуты";
  if (min < 60) return `${min} мин`;
  const hh = Math.floor(min / 60), mm = min % 60;
  if (hh >= 48) return `${Math.round(hh / 24)} ${plural(Math.round(hh / 24), "день", "дня", "дней")}`;
  return mm ? `${hh} ч ${pad(mm)} мин` : `${hh} ч`;
}

const hm = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
/** §13.2: время выполнения словами: сколько ушло, начал → закончил, превышение. */
export function workTimeText(t: { startedAt: string | null; finishedAt: string | null; spentMin: number | null; limitMin: number | null; overMin: number } | null | undefined):
  { spent: string; range: string; over: string | null; limit: string | null; title: string } | null {
  if (!t || !t.startedAt) return null;
  const a = new Date(t.startedAt), b = t.finishedAt ? new Date(t.finishedAt) : null;
  const sameDay = b && a.toDateString() === b.toDateString();
  const range = b ? (sameDay ? `${fmtDay(t.startedAt)} ${hm(a)} → ${hm(b)}` : `${fmtDay(t.startedAt)} ${hm(a)} → ${fmtDay(t.finishedAt)} ${hm(b)}`) : `с ${fmtDay(t.startedAt)} ${hm(a)}`;
  const spent = b ? fmtSpent(t.spentMin) : `идёт ${fmtSpent(t.spentMin)}`;
  const over = t.overMin > 0 ? `превышено на ${fmtOver(t.overMin)}` : null;
  const limit = t.limitMin ? `лимит ${t.limitMin} мин` : null;
  const title = [`Начал ${fmtDate(t.startedAt, true)}`, b ? `закончил ${fmtDate(t.finishedAt, true)}` : "ещё не закончил",
    `ушло ${fmtSpent(t.spentMin)}`, limit, over].filter(Boolean).join(" · ");
  return { spent, range, over, limit, title };
}

/** Безопасная разметка в текстах заданий (без HTML): `**жирный**`, `_курсив_` (подчёркнутое слово).
 * `_` внутри слова (CPU_FAN, SYS_FAN) — не разметка: курсив только от границы слова до границы слова. */
export type RichSeg = { text: string; bold?: boolean; italic?: boolean };
const ITALIC = /(^|[\s(«"'—–-])_([^_\n]+?)_(?=$|[\s.,:;!?)»"'—–-])/g;
function italics(text: string, bold: boolean): RichSeg[] {
  const out: RichSeg[] = [];
  let last = 0;
  for (const m of text.matchAll(ITALIC)) {
    const start = m.index! + m[1]!.length;
    if (start > last) out.push({ text: text.slice(last, start), ...(bold ? { bold } : {}) });
    out.push({ text: m[2]!, italic: true, ...(bold ? { bold } : {}) });
    last = m.index! + m[0]!.length;
  }
  if (last < text.length) out.push({ text: text.slice(last), ...(bold ? { bold } : {}) });
  return out;
}
export function parseRich(text: string): RichSeg[] {
  const out: RichSeg[] = [];
  const src = text ?? "";
  let last = 0;
  for (const m of src.matchAll(/\*\*(.+?)\*\*/g)) {
    if (m.index! > last) out.push(...italics(src.slice(last, m.index), false));
    out.push(...italics(m[1]!, true));
    last = m.index! + m[0]!.length;
  }
  if (last < src.length) out.push(...italics(src.slice(last), false));
  return out.filter((s) => s.text);
}
/** Тот же текст без разметки (таблицы преподавателя, CSV, диктор). */
export function plainRich(text: string): string {
  return parseRich(text).map((s) => s.text).join("");
}

/** Подпись работы (правка 29.12: «наряд» → «работа»): номер «1.3» → «Работа 1.3», строка «Лаба 1» — как есть.
 *  lower — «работа 1.3»; "acc" — винительный: «Начать работу 1.3», «Сбросить работу 1.3?». */
export function woName(no: string | number | null | undefined, lower: boolean | "acc" = false): string {
  const s = String(no ?? "");
  if (lower === "acc") return /^\d/.test(s) ? `работу ${s}` : s;
  if (lower) return /^\d/.test(s) ? `работа ${s}` : s;
  return /^\d/.test(s) ? `Работа ${s}` : s;
}

/** Правка 30.12: подпись сигнала внутри гнезда распиновки без обрезки «…»: главное до скобок («COM (земля)» → «COM»),
 *  перенос по словам и «_» (до 3 строк), длинное — мельче. Полный текст — в подсказке и в списке подписей. */
export function pinLines(text: string): { lines: string[]; size: number } {
  const t = text.trim();
  let main = t.replace(/\s*\(.*\)\s*$/, "").replace(/:.*$/, "").trim() || t;
  if (/^не используется/i.test(main)) main = "не исп.";
  if (/^не подключ/i.test(main)) main = "NC";
  const words = main.split(/\s+/).flatMap((w) => (w.length > 11 && w.includes("_") ? w.replace(/_/g, "_\u0000").split("\u0000").filter(Boolean) : [w]));
  const lines: string[] = [];
  let cur = "";
  for (const w of words) {
    const glue = cur.endsWith("_") ? "" : " ";
    if (!cur) cur = w;
    else if ((cur + glue + w).length <= 10) cur += glue + w;
    else { lines.push(cur); cur = w; }
  }
  if (cur) lines.push(cur);
  const out = lines.length > 3 ? [...lines.slice(0, 2), lines.slice(2).join(" ")] : lines;
  const max = Math.max(...out.map((l) => l.length));
  return { lines: out, size: out.length > 2 || max > 11 ? 9 : max > 9 ? 10 : 11 };
}

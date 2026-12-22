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

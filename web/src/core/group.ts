// Номер группы «52-55» (CONTRACT.md §11.1): две ячейки по 2 цифры, дефис ставится сам.
// Чистые функции — используются полем ввода (ui/group-field.ts), MockApi и тестами.

export const GROUP_RE = /^\d{2}-\d{2}$/;

/** Цифры из произвольной строки, не больше 4: «52-55», «5255», « 52 55 » → «5255». */
export function groupDigits(s: string): string {
  return (s ?? "").replace(/\D/g, "").slice(0, 4);
}

/** Разложить вставку по двум ячейкам. */
export function splitGroup(s: string): [string, string] {
  const d = groupDigits(s);
  return [d.slice(0, 2), d.slice(2, 4)];
}

/** Собрать «52-55» из ячеек; null — если не хватает цифр. */
export function joinGroup(a: string, b: string): string | null {
  const g = `${groupDigits(a)}-${groupDigits(b)}`;
  return GROUP_RE.test(g) ? g : null;
}

export function isGroup(s: string): boolean {
  return GROUP_RE.test(s ?? "");
}

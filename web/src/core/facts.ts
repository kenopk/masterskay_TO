// Выбор фактов для колонки «Из лекций» на экране «Главы» (правка 23.12, content/SCHEMA.md §9.1).
// Детерминированно по дню: весь день один и тот же набор, назавтра другой. Факты-«подсказки» к нарядам,
// в которых студент сейчас (avoid), не показываем; факты черновых лекций — только если не хватило проверенных.
import type { LectureFact } from "../api/types.ts";

/** FNV-1a: устойчивый порядок без Math.random (одинаково в браузере и в тестах). */
function hash(s: string): number {
  let x = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) { x ^= s.charCodeAt(i); x = Math.imul(x, 0x01000193) >>> 0; }
  return x >>> 0;
}

/** День в виде «2026-12-23» по местному времени устройства. */
export function dayKey(d = new Date()): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function pickFacts(facts: readonly LectureFact[], busyWorkOrders: ReadonlySet<string>, day: string, n: number): LectureFact[] {
  const ok = facts.filter((f) => !f.avoid.some((w) => busyWorkOrders.has(w)));
  const order = (f: LectureFact) => hash(`${day}|${f.id}`);
  const sorted = [...ok].sort((a, z) => Number(a.draft) - Number(z.draft) || order(a) - order(z));
  return sorted.slice(0, Math.max(0, n));
}

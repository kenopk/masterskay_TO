// §25 (31.12.2026): подписи места флага и строки флагов в примечании ведомости — зеркало server/flags.py
// (place_label, where_label) и server/journal.py (FLAG_NAMES, flag_lines). Чистые функции: демо и тесты.
import type { FlagKind, Mode } from "../api/types.ts";

/** Порядок видов (как VIEW_ORDER сервера и FLAG_ORDER в ui/flags.ts). */
export const FLAG_VIEW_ORDER: FlagKind[] = ["copy", "tab_hidden", "screenshot", "paste", "too_fast", "too_fast_pin", "same_errors", "spray", "two_devices"];

/** Короткие имена видов (ведомость и счётчики). */
export const FLAG_NAMES: Record<FlagKind, string> = {
  copy: "Копировал", tab_hidden: "Уходил со вкладки", screenshot: "Возможный скриншот", paste: "Вставлял",
  too_fast: "Слишком быстро", too_fast_pin: "Быстро на распиновке", same_errors: "Одинаковые ошибки", spray: "Отметки наугад",
  two_devices: "Два устройства",
};

/** «1.1» / «Аттестация гл. 1» / «Тренировка гл. 1». */
export function whereLabel(mode: Mode | null, woNo: string | null, chNo: string): string {
  if (mode === "exam") return `Аттестация гл. ${chNo}`;
  if (mode === "endless") return `Тренировка гл. ${chNo}`;
  return woNo ?? "Работа ?";
}

/** «1.1 · задание 15», «Аттестация гл. 1 · вопрос 7», «1.1 · место неизвестно»; «· прохождение 2» у повтора. */
export function placeLabel(mode: Mode | null, woNo: string | null, chNo: string, no: number | null, pass = 1): string {
  const what = no ? (mode === "exam" || mode === "endless" ? `вопрос ${no}` : `задание ${no}`) : "место неизвестно";
  return `${whereLabel(mode, woNo, chNo)} · ${what}${pass > 1 ? ` · прохождение ${pass}` : ""}`;
}

export const FLAG_NOS_MAX = 8;
export type JournalFlag = { kind: string; n: number; nos: number[] };

/** Строки примечания к оценке работы: «Флаг «Копировал»: 3 — 1.1, задания 4, 15, 22». */
export function flagLines(slotNo: string, flags: JournalFlag[] | undefined): string[] {
  return (flags ?? []).map((f) => {
    const nos = f.nos ?? [];
    const where = nos.length ? `${slotNo}, задани${nos.length === 1 ? "е" : "я"} ${nos.slice(0, FLAG_NOS_MAX).join(", ")}${nos.length > FLAG_NOS_MAX ? " …" : ""}` : "место неизвестно";
    return `Флаг «${FLAG_NAMES[f.kind as FlagKind] ?? f.kind}»: ${f.n ?? 0} — ${where}`;
  });
}

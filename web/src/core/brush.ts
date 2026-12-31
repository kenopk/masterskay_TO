// «Кисть» для подписей (правка 31.12, работа 1.3 «пучками»): в движках pinout (assign) и label (pins).
// Нажал подпись, когда контакт/номер не выбран, — подпись становится кистью: каждый тап (Enter) по контакту ставит её.
// Повторное нажатие той же подписи или Esc — кисть снята; нажатие другой подписи — кисть меняется.
// Тап кистью по контакту, где уже стоит эта же подпись, — снимает её (исправить промах, не выходя из кисти).
// Ни проверка, ни формат ответа не меняются: кисть лишь заполняет тот же assign.
export type ChipAction = "brush_on" | "brush_off" | "put";

export class Brush {
  id: string | null = null;
  /** Нажата подпись `lid`. hasSel — выбран ли контакт (тогда подпись ставится на него, как раньше). */
  chip(lid: string, hasSel: boolean): ChipAction {
    if (this.id === lid) { this.id = null; return "brush_off"; }
    if (this.id !== null || !hasSel) { this.id = lid; return "brush_on"; }
    return "put";
  }
  /** Тап по контакту с подписью `current`: null — кисти нет (обычный выбор контакта); иначе новая подпись (null — снять). */
  tap(current: string | null | undefined): { label: string | null } | null {
    if (this.id === null) return null;
    return { label: current === this.id ? null : this.id };
  }
  /** Esc: true — кисть была и снята. */
  escape(): boolean { const was = this.id !== null; this.id = null; return was; }
}

/** Строка состояния и озвучка (одинаковые в обоих движках). */
export const brushText = {
  on: (text: string, what: string) => `Кисть: «${text}» — нажимай ${what}, подпись встанет на каждый. Esc или повторное нажатие подписи — снять кисть.`,
  off: "Кисть снята",
  status: (text: string) => `Кисть: «${text}»`,
};

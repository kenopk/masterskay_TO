// Поле «Группа» (CONTRACT.md §11.1): две ячейки по 2 цифры, дефис между ними ставится сам и не вводится.
// Только цифры, автопереход, Backspace из пустой второй ячейки — в первую, вставка «52-55»/«5255» раскладывается.
import { h } from "./dom.ts";
import { groupDigits, joinGroup, splitGroup } from "../core/group.ts";

export type GroupField = { el: HTMLElement; value: () => string | null; focus: () => void; set: (g: string) => void };

export function groupField(opts: { id?: string; initial?: string; onChange?: (v: string | null) => void; describedBy?: string } = {}): GroupField {
  const id = opts.id ?? "group";
  const mk = (i: 1 | 2) => h("input", {
    id: i === 1 ? id : `${id}-2`, class: "grp-cell", inputmode: "numeric", autocomplete: "off", maxlength: 2, pattern: "[0-9]{2}",
    "aria-label": i === 1 ? "Группа: первые 2 цифры (курс и поток)" : "Группа: последние 2 цифры", placeholder: i === 1 ? "52" : "55",
    "aria-describedby": opts.describedBy,
  }) as HTMLInputElement;
  const a = mk(1), b = mk(2);
  const emit = () => opts.onChange?.(joinGroup(a.value, b.value));
  const spread = (text: string, from: HTMLInputElement) => {
    const d = groupDigits(text);
    if (from === b && d.length <= 2) { b.value = d; emit(); return; }
    const [x, y] = splitGroup(d);
    a.value = x; b.value = y;
    (x.length < 2 ? a : b).focus();
    emit();
  };
  for (const inp of [a, b]) {
    inp.addEventListener("paste", (e: ClipboardEvent) => {
      e.preventDefault();
      spread(e.clipboardData?.getData("text") ?? "", inp);
    });
    inp.addEventListener("beforeinput", (e: InputEvent) => {
      // только цифры; дефис в первой ячейке = «перейти ко второй»
      if (e.inputType.startsWith("insert") && e.data != null) {
        if (inp === a && /^[-–—\s]$/.test(e.data)) { e.preventDefault(); b.focus(); return; }
        if (/\D/.test(e.data) && groupDigits(e.data).length === 0) e.preventDefault();
      }
    });
    inp.addEventListener("input", () => {
      const d = groupDigits(inp.value);
      if (inp === a && d.length > 2) { spread(d, a); return; }
      inp.value = d.slice(0, 2);
      if (inp === a && inp.value.length === 2) b.focus();
      emit();
    });
    inp.addEventListener("keydown", (e: KeyboardEvent) => {
      if (inp === b && e.key === "Backspace" && b.value === "") { e.preventDefault(); a.focus(); a.value = a.value.slice(0, 1); emit(); }
      if (inp === b && e.key === "ArrowLeft" && b.selectionStart === 0) { e.preventDefault(); a.focus(); }
      if (inp === a && e.key === "ArrowRight" && a.selectionStart === a.value.length) { e.preventDefault(); b.focus(); }
    });
  }
  if (opts.initial) { const [x, y] = splitGroup(opts.initial); a.value = x; b.value = y; }
  const el = h("div", { class: "grp", role: "group", "aria-labelledby": `${id}-label` }, a, h("span", { class: "grp-dash", "aria-hidden": "true" }, "–"), b);
  return { el, value: () => joinGroup(a.value, b.value), focus: () => (a.value.length < 2 ? a : b).focus(), set: (g) => spread(g, a) };
}

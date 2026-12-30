// Значок «?» с пояснением простыми словами (раунд C п. 4). Кнопка-раскрывашка: aria-expanded/aria-controls,
// Enter/Пробел открывают, Esc и клик мимо закрывают (фокус возвращается на «?»). Текст — узлы, без innerHTML; без инлайн-стилей.
import { h, icon } from "./dom.ts";
import type { Kid } from "./dom.ts";

let seq = 0;
let openPanel: { close: () => void } | null = null;

export function helpTip(title: string, body: Kid, opts: { cls?: string; wide?: boolean } = {}): HTMLElement {
  const id = `help-${++seq}`;
  const btn = h("button", { type: "button", class: "help-btn", "aria-expanded": "false", "aria-controls": id, "aria-label": `Что это: ${title}`, title: `Что это: ${title}` },
    icon("help")) as HTMLButtonElement;
  const panel = h("div", { id, class: `help-pop${opts.wide ? " wide" : ""}`, role: "region", "aria-label": title, hidden: true, tabindex: "-1" },
    h("p", { class: "help-title" }, title), h("div", { class: "help-body" }, body));
  const wrap = h("span", { class: `help${opts.cls ? ` ${opts.cls}` : ""}` }, btn, panel);
  const onDoc = (e: Event) => { if (!wrap.contains(e.target as Node)) close(false); };
  // Esc закрывает только пояснение, не окно-диалог под ним (preventDefault гасит cancel у <dialog>)
  const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); } };
  function close(focus: boolean) {
    if (panel.hidden) return;
    panel.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", onDoc, true);
    document.removeEventListener("keydown", onKey, true);
    if (openPanel === api) openPanel = null;
    if (focus) btn.focus();
  }
  const api = { close: () => close(false) };
  btn.addEventListener("click", (e) => {
    e.preventDefault(); e.stopPropagation();
    if (!panel.hidden) { close(true); return; }
    openPanel?.close();
    panel.hidden = false;
    panel.classList.remove("flip");          // не вылезать за правый край экрана: тогда раскрываем влево
    if (panel.getBoundingClientRect().right > window.innerWidth - 8) panel.classList.add("flip");
    btn.setAttribute("aria-expanded", "true");
    openPanel = api;
    document.addEventListener("pointerdown", onDoc, true);
    document.addEventListener("keydown", onKey, true);
  });
  return wrap;
}

/** Абзац / список для тела пояснения. */
export const hp = (...kids: Kid[]) => h("p", {}, ...kids);
export const hlist = (items: Kid[]) => h("ul", { class: "help-list" }, items.map((x) => h("li", {}, x)));

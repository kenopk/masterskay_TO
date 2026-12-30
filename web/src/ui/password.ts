// Поля пароля с «глазком» (правка заказчика 29.12, раунд C п. 7): по умолчанию пароль скрыт; кнопка
// «Показать пароль» / «Скрыть пароль» (aria-label + aria-pressed, значок глаза меняется). Без инлайн-стилей (CSP).
import { h, icon } from "./dom.ts";

const SHOW = "Показать пароль", HIDE = "Скрыть пароль";

/** Кнопка-глазок. `set(vis)` вызывается при каждом переключении; начальное состояние — скрыто. */
export function eyeButton(controls: string | null, set: (visible: boolean) => void): HTMLButtonElement {
  const b = h("button", { type: "button", class: "pw-eye", "aria-controls": controls, "aria-pressed": "false", "aria-label": SHOW, title: SHOW },
    icon("eye")) as HTMLButtonElement;
  b.addEventListener("click", () => {
    const vis = b.getAttribute("aria-pressed") !== "true";
    b.setAttribute("aria-pressed", String(vis));
    b.setAttribute("aria-label", vis ? HIDE : SHOW);
    b.title = vis ? HIDE : SHOW;
    b.replaceChildren(icon(vis ? "eyeoff" : "eye"));
    set(vis);
  });
  return b;
}

/** Поле ввода пароля с глазком. `required` по умолчанию (вход, регистрация, смена). */
export function passwordInput(id: string, ac: string, placeholder = "", opts: { required?: boolean; minlength?: number | null; cls?: string } = {}): { wrap: HTMLElement; input: HTMLInputElement; eye: HTMLButtonElement } {
  const input = h("input", { id, type: "password", autocomplete: ac, required: opts.required ?? true, placeholder: placeholder || null,
    minlength: opts.minlength !== undefined ? opts.minlength : ac === "new-password" ? 8 : null, spellcheck: "false", autocapitalize: "off", class: opts.cls ?? null }) as HTMLInputElement;
  const eye = eyeButton(id, (vis) => { input.type = vis ? "text" : "password"; });
  return { wrap: h("div", { class: "pw" }, input, eye), input, eye };
}

const MASK = "••••••••";

/** Показ готового пароля (карточка студента у преподавателя): по умолчанию точки, глазок показывает значение. */
export function passwordOutput(value: string, label: string): { wrap: HTMLElement; out: HTMLOutputElement; eye: HTMLButtonElement } {
  const id = `pwo-${Math.random().toString(36).slice(2, 8)}`;
  const out = h("output", { id, class: "mono pw-val is-masked", "aria-label": `${label}: скрыт` }, MASK) as HTMLOutputElement;
  const eye = eyeButton(id, (vis) => {
    out.textContent = vis ? value : MASK;
    out.classList.toggle("is-masked", !vis);
    out.setAttribute("aria-label", vis ? label : `${label}: скрыт`);
  });
  return { wrap: h("div", { class: "pw pw-out" }, out, eye), out, eye };
}

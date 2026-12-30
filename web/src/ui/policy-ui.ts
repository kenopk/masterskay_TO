// §24 (правка 31.12): подсказки в реальном времени — ФИО только буквами, требования к паролю списком с галочками.
// Правила — core/policy.ts (= server/policy.py); окончательная проверка — на сервере. Текст — только textContent.
import { h, icon } from "./dom.ts";
import { NAME_HINT, PW_RULES, ensureCommonPasswords, nameHasBadChar, passwordProblems } from "../core/policy.ts";

/** Подсказка под полями ФИО (одна на строку «Фамилия · Имя · Отчество»): появляется, как только в любое поле введена
 *  цифра или другой недопустимый знак; такие поля помечаются aria-invalid, подсказка связана с полями aria-describedby. */
export function nameHint(inputs: HTMLInputElement[]): { el: HTMLElement; check: () => boolean } {
  const id = `${inputs[0]?.id || "nm"}-chars`;
  const el = h("p", { class: "field-error name-hint", id, "aria-live": "polite" });
  const marked = new Set<HTMLInputElement>();
  for (const input of inputs) {
    const ids = new Set((input.getAttribute("aria-describedby") ?? "").split(/\s+/).filter(Boolean));
    ids.add(id);
    input.setAttribute("aria-describedby", [...ids].join(" "));
  }
  const check = () => {
    let any = false;
    for (const input of inputs) {
      const bad = nameHasBadChar(input.value);
      any ||= bad;
      if (bad) { input.setAttribute("aria-invalid", "true"); marked.add(input); }
      else if (marked.has(input)) { input.removeAttribute("aria-invalid"); marked.delete(input); }
    }
    el.textContent = any ? NAME_HINT : "";
    el.classList.toggle("on", any);
    return !any;
  };
  for (const input of inputs) input.addEventListener("input", check);
  return { el, check };
}

/** Список требований к паролю с галочками. ctx — логин и ФИО (для правила «без логина и ФИО»).
 *  Экранный диктор: поле ссылается на список (aria-describedby), у каждого пункта скрытое «выполнено / не выполнено»,
 *  итог «Выполнено N из 6» — в вежливой живой области с задержкой (не на каждую букву). */
export function passwordRules(input: HTMLInputElement, ctx: () => { login?: string | null; names?: (string | null | undefined)[] } = () => ({})):
  { el: HTMLElement; update: () => void; problems: () => ReturnType<typeof passwordProblems> } {
  const id = `${input.id || "pw"}-rules`;
  const items = PW_RULES.map((r) => {
    const mark = h("span", { class: "pr-mark", "aria-hidden": "true" });
    const state = h("span", { class: "sr-only" });
    const li = h("li", { class: "pr-item", "data-rule": r.id }, mark, state, h("span", { class: "pr-text" }, r.text));
    return { r, li, mark, state };
  });
  const live = h("p", { class: "sr-only", "aria-live": "polite" });
  const el = h("div", { class: "pw-rules" },
    h("p", { class: "pr-title", id: `${id}-t` }, "Пароль должен содержать:"),
    h("ul", { class: "pr-list", id, "aria-labelledby": `${id}-t` }, ...items.map((x) => x.li)), live);
  const ids = new Set((input.getAttribute("aria-describedby") ?? "").split(/\s+/).filter(Boolean));
  ids.add(id);
  input.setAttribute("aria-describedby", [...ids].join(" "));
  let timer: ReturnType<typeof setTimeout> | null = null;
  let lastSaid = "";
  const problems = () => { const c = ctx(); return passwordProblems(input.value, c.login, c.names ?? []); };
  const update = () => {
    const empty = !input.value;
    const p = problems();
    let done = 0;
    for (const x of items) {
      const ok = !empty && !x.r.codes.some((c) => p.includes(c));
      if (ok) done++;
      x.li.classList.toggle("ok", ok);
      x.li.classList.toggle("bad", !empty && !ok);
      x.mark.replaceChildren(icon(ok ? "check" : empty ? "dot" : "cross"));
      x.state.textContent = ok ? "выполнено: " : "не выполнено: ";
    }
    el.classList.toggle("all-ok", done === items.length);
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      const say = empty ? "" : done === items.length ? "Все требования к паролю выполнены" : `Выполнено ${done} из ${items.length} требований к паролю`;
      if (say !== lastSaid) { live.textContent = say; lastSaid = say; }
    }, 900);
  };
  input.addEventListener("input", update);
  update();
  void ensureCommonPasswords().then(update);   // список распространённых — подгружается один раз
  return { el, update, problems };
}

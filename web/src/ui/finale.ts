// Итог на весь экран в стиле «Плакат» (правка 23.12, 13:15): «Работа закрыта», «Раунд закрыт», «Зачёт» / «Не зачёт».
// Заполняет область от полосы под шапкой до подвала. Огромный номер обрезан правым и нижним краем (мотив «320»),
// штамп, итоги крупными цифрами, одна главная кнопка и вторичная.
// tone "ok" — голубое поле (чернила на #00B2EF ≈ 8,9:1); "bad" — лист (цвета темы), цифры контуром, штамп цветом ошибки.
import { h, icon } from "./dom.ts";

export type FinStat = { label: string; value: string; note?: string | null; warn?: boolean };
export type FinaleOpts = {
  tone: "ok" | "bad";
  digits: string;
  stamp: string;
  kicker: string;
  title: string;
  lead?: string | null;
  stats: FinStat[];
  primary: HTMLElement;
  secondary?: (HTMLElement | null)[];
  extra?: HTMLElement | null;
  /** вырезка детали между слоями цифр (как на «Главах»), только у «Зачёта» */
  img?: { src: string; cls: string } | null;
  credit?: HTMLElement | null;
};

export function finale(o: FinaleOpts): HTMLElement {
  const digits = h("div", { class: `fin-digits ${o.img ? "has-img" : ""}`.trim(), "aria-hidden": "true" },
    h("span", { class: "fd-back" }, o.digits),
    o.img ? h("img", { class: `fd-img ${o.img.cls}`, src: o.img.src, alt: "" }) : null,
    o.img ? h("span", { class: "fd-front" }, o.digits) : null);
  // ширина номера в em (цифра ≈ .6, точка ≈ .3, % ≈ .9, минус трекинг): цифры подгоняются под правую часть экрана,
  // чтобы не заходить под текст. Через CSSOM — CSP запрещает только inline-стили в разметке.
  digits.style.setProperty("--fin-w", digitsWidthEm(o.digits).toFixed(2));
  return h("section", { class: `finale fin-${o.tone}`, "aria-labelledby": "fin-h" },
    digits,
    h("div", { class: "fin-body" },
      h("p", { class: "fin-kicker" }, o.kicker),
      h("p", { class: "fin-stamp" }, icon(o.tone === "ok" ? "check" : "cross"), o.stamp),
      h("h1", { class: "fin-title", id: "fin-h", tabindex: "-1" }, o.title),
      o.lead ? h("p", { class: "fin-lead" }, o.lead) : null,
      o.stats.length ? h("dl", { class: "fin-stats" }, o.stats.map((s) =>
        h("div", { class: `fin-stat ${s.warn ? "warn" : ""}`.trim() },
          h("dt", {}, s.label),
          h("dd", {}, h("span", { class: "fs-v" }, s.value), s.note ? h("span", { class: "fs-n" }, s.warn ? icon("clock") : null, s.note) : null)))) : null,
      h("div", { class: "fin-act" }, o.primary, ...(o.secondary ?? []).filter((x): x is HTMLElement => !!x)),
      o.extra ?? null),
    o.credit ? h("div", { class: "fin-credit" }, o.credit) : null);
}

/** Примерная ширина строки цифр в em для начертания 900 с трекингом −0,065em. */
export function digitsWidthEm(t: string): number {
  let w = 0;
  for (const ch of t) w += ch === "." || ch === "," ? 0.3 : ch === "%" ? 0.9 : ch === " " ? 0.25 : ch === "1" ? 0.48 : 0.62;
  return Math.max(1.2, w - 0.065 * [...t].length + 0.1);
}

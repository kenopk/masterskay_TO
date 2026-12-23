// Декор стиля «Плакат» (выбран заказчиком 23.12: Swiss v0.2 + мотив постеров 320-летия СПб, сетка чертежа — фоном).
// Всё aria-hidden: только графика и повтор того, что уже есть на экране текстом.
import { h } from "./dom.ts";

/** Подпись-флажок, как «320 лет со дня основания Санкт-Петербурга» на постере: вертикальная планка + капс.
 *  Капс пишется в самих строках (без text-transform), чтобы «КСиК» не стало «КСИК». */
export function flag(lines: string[], cls = ""): HTMLElement {
  return h("div", { class: `deco flag ${cls}`.trim(), "aria-hidden": "true" }, ...lines.map((l) => h("span", {}, l)));
}

/** Гигантские цифры за край (мотив «320»): номер главы / наряда / лекции. */
export function bigDigits(text: string, cls = ""): HTMLElement {
  return h("span", { class: `deco big-digits ${cls}`.trim(), "aria-hidden": "true" }, text);
}

/** Плакатный номер в полосе рабочего экрана: голубая плашка, цифры обрезаны её краем. Номер дублирует текст рядом. */
export function numChip(text: string): HTMLElement {
  return h("span", { class: "deco num-chip", "aria-hidden": "true" }, h("span", {}, text));
}

/** Заголовок страницы в духе плаката: надзаголовок, крупный h1 и (необязательно) крупные цифры за правым краем. */
export function posterHead(opts: { title: string | Node; kicker?: string | Node | null; digits?: string | null; back?: HTMLElement | null; cls?: string; titleCls?: string; id?: string }): HTMLElement {
  return h("header", { class: `poster-head ${opts.digits ? "has-digits" : ""} ${opts.cls ?? ""}`.replace(/\s+/g, " ").trim() },
    opts.back ?? null,
    opts.kicker ? h("p", { class: "ph-kicker caps" }, opts.kicker) : null,
    h("h1", { class: `page-title ${opts.titleCls ?? ""}`.trim(), id: opts.id ?? null }, opts.title),
    opts.digits ? bigDigits(opts.digits, "ph-digits") : null);
}

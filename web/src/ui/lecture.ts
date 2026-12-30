// Лекция JSON-блоками (CONTRACT.md §12.4): только узлы и textContent, без innerHTML.
import type { Inline, LectureBlock } from "../api/types.ts";
import { h } from "./dom.ts";

export function inline(parts: Inline[]): (Node | string)[] {
  return parts.map((p) => (typeof p === "string" ? p : "b" in p ? h("strong", {}, p.b) : "i" in p ? h("em", {}, p.i) : h("code", {}, p.code)));
}

export function block(b: LectureBlock): HTMLElement {
  switch (b.t) {
    case "p": return h("p", {}, inline(b.text));
    case "note": return h("p", { class: "lec-note" }, inline(b.text));
    case "h3": return h("h3", { id: b.id ?? undefined }, b.no ? `${b.no} ` : "", inline(b.text));
    case "ul": return h("ul", {}, b.items.map((it) => h("li", {}, inline(it))));
    case "ol": return h("ol", {}, b.items.map((it) => h("li", {}, inline(it))));
    case "table": return h("div", { class: "lec-table", tabindex: "0", role: "region", "aria-label": "Таблица (прокрутка)" },
      h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, b.head.map((c) => h("th", { scope: "col" }, inline(c))))),
        h("tbody", {}, b.rows.map((r) => h("tr", {}, r.map((c) => h("td", {}, inline(c))))))));
    case "code": return h("pre", { class: "lec-code" }, h("code", {}, b.text));
  }
}

/** Адрес лекции в приложении (пункт — параметром p, чтобы не мешать маршруту в #). */
export function lectureHref(id: string, anchor?: string | null): string {
  return `#/lecture/${encodeURIComponent(id)}${anchor ? `?p=${encodeURIComponent(anchor)}` : ""}`;
}

// Движок «Собери согласование» (T33, CONTRACT.md §20): два устройства (3,3 В и 5 В) и линии между ними; на каждую линию
// студент ставит блок — перетаскиванием (мышь, палец) или «место → блок» нажатиями, или списком у каждой линии (клавиатура).
// Блоки многоразовые; значки рисуются кодом (делитель, MOSFET, трансивер, провод, буфер).
import type { AnswerResult, AttemptView, PayloadPlace, PlaceItem, Response } from "../api/types.ts";
import { announce, h, s } from "../ui/dom.ts";
import type { Engine, EngineHost } from "./engines.ts";
import { bindDrag, countHead, outcome } from "./engine12-common.ts";

/** Значок блока (SVG 64×36). */
export function blockIcon(kind: PlaceItem["kind"]): SVGElement {
  const k: SVGElement[] = [];
  const L = (x1: number, y1: number, x2: number, y2: number) => s("line", { x1, y1, x2, y2 });
  switch (kind) {
    case "wire": k.push(L(4, 18, 60, 18)); break;
    case "divider": k.push(L(4, 10, 14, 10), s("rect", { x: 14, y: 5, width: 18, height: 10 }), L(32, 10, 60, 10), L(40, 10, 40, 16),
      s("rect", { x: 35, y: 16, width: 10, height: 12 }), L(40, 28, 40, 33), L(34, 33, 46, 33)); break;
    case "mosfet": k.push(L(4, 26, 22, 26), L(42, 26, 60, 26), L(22, 26, 22, 20), L(42, 26, 42, 20), L(20, 20, 44, 20), L(20, 15, 44, 15), L(32, 15, 32, 4),
      s("text", { x: 32, y: 35, "text-anchor": "middle", "font-size": 8 }, "N-MOS")); break;
    case "transceiver": k.push(s("rect", { x: 16, y: 4, width: 32, height: 28 }), L(4, 12, 16, 12), L(4, 24, 16, 24), L(48, 12, 60, 12), L(48, 24, 60, 24),
      s("text", { x: 32, y: 22, "text-anchor": "middle", "font-size": 9 }, "IC")); break;
    case "buffer": k.push(s("path", { d: "M22 6L44 18L22 30Z" }), L(4, 18, 22, 18), L(44, 18, 60, 18)); break;
    default: k.push(s("rect", { x: 16, y: 6, width: 32, height: 24 }), L(4, 18, 16, 18), L(48, 18, 60, 18));
  }
  return s("svg", { class: "pl12-ico", viewBox: "0 0 64 36", "aria-hidden": "true" }, ...k);
}

export class PlaceEngine implements Engine {
  private host: EngineHost;
  private p: PayloadPlace;
  private place: Record<string, string> = {};
  private sel: string | null = null;
  private hint: string | null = null;
  private ok = false;
  private board = h("div", { class: "pl12-board", role: "group", "aria-label": "Линии между устройствами" });
  private chips = h("div", { class: "pin-chips pl12-chips", role: "group", "aria-label": "Блоки — перетащи на линию; можно ставить несколько раз" });
  private table = h("div", { class: "pin-table" });
  private status = h("p", { class: "pin-status", role: "status" });
  private out = h("div", { class: "pin-outcome", role: "status", "aria-live": "polite", hidden: true });
  private cleanups: (() => void)[] = [];

  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadPlace;
    this.sel = this.p.slots[0]?.id ?? null;
    host.work.append(h("div", { class: "pin-work" }, h("figure", { class: "pin-figure" },
      h("div", { class: "pin-box pl12-box" }, this.board),
      this.p.note ? h("figcaption", { class: "pin-cap small" }, this.p.note) : null)));
    host.controls.append(h("div", { class: "pin-side" }, this.status, this.chips,
      h("details", { class: "pin-list" }, h("summary", {}, "Списком (клавиатура)"), this.table), this.out));
    this.render();
  }
  private item(id: string | undefined): PlaceItem | undefined { return this.p.items.find((i) => i.id === id); }
  private dev(side: "left" | "right"): HTMLElement {
    const d = this.p[side];
    return h("div", { class: `pl12-dev pl12-${side}` }, h("p", { class: "pl12-dn" }, d.name ?? ""), d.volt ? h("p", { class: "pl12-dv mono" }, d.volt) : null);
  }
  private render(): void {
    const rows = this.p.slots.map((sl) => {
      const it = this.item(this.place[sl.id]);
      const arrow = sl.dir === "r" ? "→" : sl.dir === "l" ? "←" : "↔";
      const cls = ["pl12-slot", it ? "set" : "", this.sel === sl.id ? "sel" : "", this.ok ? "ok" : "", this.hint === sl.id ? "hint" : ""].join(" ");
      const slot = h("button", { type: "button", class: cls, "data-slot": sl.id, "aria-pressed": String(this.sel === sl.id),
        "aria-label": `${sl.line}: ${it ? it.text : "пусто"}`, onclick: () => { this.sel = sl.id; announce(`Линия ${sl.line}. Выбери блок.`); this.render(); } },
        it ? [blockIcon(it.kind), h("span", { class: "pl12-st" }, it.text)] : h("span", { class: "pl12-empty" }, "перетащи блок сюда"));
      return h("div", { class: "pl12-row" },
        h("p", { class: "pl12-line" }, h("span", { class: "mono pl12-arrow", "aria-hidden": "true" }, arrow), sl.line),
        h("div", { class: "pl12-track" }, h("span", { class: "pl12-wire", "aria-hidden": "true" }), slot, h("span", { class: "pl12-wire", "aria-hidden": "true" })));
    });
    this.board.replaceChildren(this.dev("left"), h("div", { class: "pl12-rows" }, ...rows), this.dev("right"));
    this.cleanups.forEach((f) => f());
    this.cleanups = [];
    this.chips.replaceChildren(...this.p.items.map((it) => {
      const used = Object.values(this.place).filter((x) => x === it.id).length;
      const b = h("button", { type: "button", class: `pin-chip pl12-chip${used ? " used" : ""}`, title: "Перетащи на линию или нажми, чтобы поставить на выбранную линию" },
        blockIcon(it.kind), h("span", {}, it.text), used ? h("span", { class: "mono cnt" }, used > 1 ? `×${used}` : "✓") : null);
      this.cleanups.push(bindDrag(b, it.text, {
        drop: (x, y) => { const id = this.slotAt(x, y); if (id) { this.sel = id; this.put(id, it.id); } else announce("Отпусти блок на линии"); },
        tap: () => { if (this.sel) this.put(this.sel, it.id); else announce("Сначала выбери линию"); },
        hover: (x, y) => this.hover(x, y),
      }));
      return b;
    }));
    this.table.replaceChildren(...this.p.slots.map((sl) => {
      const id = `pl-${this.host.attempt.id}-${sl.id}`;
      const sel = h("select", { id, class: "pin-select", onchange: () => this.put(sl.id, sel.value || null) },
        h("option", { value: "" }, "— выбери —"), ...this.p.items.map((it) => h("option", { value: it.id, selected: this.place[sl.id] === it.id }, it.text))) as HTMLSelectElement;
      return h("div", { class: `pin-row${this.hint === sl.id ? " hint" : ""}` }, h("label", { for: id }, sl.line), sel);
    }));
    const done = this.p.slots.filter((sl) => this.place[sl.id]).length;
    this.status.textContent = `Поставлено ${done} из ${this.p.slots.length}` + (this.sel ? ` · линия «${this.p.slots.find((x) => x.id === this.sel)?.line}»` : "");
  }
  private slotAt(x: number, y: number): string | null { return document.elementFromPoint(x, y)?.closest("[data-slot]")?.getAttribute("data-slot") ?? null; }
  private hover(x: number, y: number): void {
    const id = x < 0 ? null : this.slotAt(x, y);
    this.board.querySelectorAll(".pl12-slot.drop").forEach((n) => n.classList.remove("drop"));
    if (id) this.board.querySelector(`[data-slot="${id}"]`)?.classList.add("drop");
  }
  private put(slot: string, item: string | null): void {
    if (item) this.place[slot] = item; else delete this.place[slot];
    this.ok = false; this.hint = null; this.out.hidden = true;
    this.host.log("assign", { data: { slot, item } });
    announce(item ? `${this.p.slots.find((x) => x.id === slot)?.line}: ${this.item(item)?.text}` : "Блок снят");
    if (item) this.sel = this.p.slots.find((x) => !this.place[x.id])?.id ?? this.sel;
    this.render(); this.host.changed();
  }
  instruction(): string { return "Перетащи блок на каждую линию (или выбери линию, потом блок) и нажми «Проверить»."; }
  response(): Response | null { return Object.keys(this.place).length ? { place: { ...this.place } } : null; }
  draft(): Response | null { return this.response(); }
  restore(resp: Response): void {
    const pl = (resp as { place?: Record<string, string> }).place;
    if (pl && typeof pl === "object") this.place = Object.fromEntries(Object.entries(pl).filter(([k, v]) => this.p.slots.some((x) => x.id === k) && this.item(v)));
    this.render();
  }
  reset(): void { this.place = {}; this.ok = false; this.hint = null; this.out.hidden = true; this.sel = this.p.slots[0]?.id ?? null; this.render(); this.host.changed(); }
  feedback(res: AnswerResult): void {
    this.ok = res.result === "correct";
    this.hint = this.ok ? null : res.feedback.info?.slot ?? null;
    const line = this.p.slots.find((x) => x.id === this.hint)?.line;
    outcome(this.out, res, countHead(res, "блоков"), line ? `Ошибка на линии «${line}» — она обведена.` : null);
    this.render();
  }
  newAttempt(a: AttemptView): void { this.host.attempt = a; }
  destroy(): void { this.cleanups.forEach((f) => f()); }
}

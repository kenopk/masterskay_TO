// Движок «Выводы на схеме модуля» (T34, CONTRACT.md §20): корпус чипа/модуля с выводами по сторонам рисуется из данных;
// студент отмечает нужные выводы (strapping ESP, выводы I²C, входы АЦП…). Нажатие отмечает/снимает; выводы — кнопки (Tab, Enter).
import type { AnswerResult, AttemptView, PayloadPinpick, Response } from "../api/types.ts";
import { announce, h, s } from "../ui/dom.ts";
import type { Engine, EngineHost } from "./engines.ts";
import { outcome } from "./engine12-common.ts";

const PITCH = 40, LEAD = 34, PINW = 26, TXT = 110;

export class PinpickEngine implements Engine {
  private host: EngineHost;
  private p: PayloadPinpick;
  private svg: SVGSVGElement;
  private picked = new Set<string>();
  private ok = false;
  private status = h("p", { class: "pin-status", role: "status" });
  private list = h("div", { class: "pp12-list" });
  private out = h("div", { class: "pin-outcome", role: "status", "aria-live": "polite", hidden: true });
  private geo: { bw: number; bh: number; W: number; H: number; ox: number; oy: number };

  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadPinpick;
    const sd = this.p.chip.sides;
    const nv = Math.max(sd.l?.length ?? 0, sd.r?.length ?? 0), nh = Math.max(sd.t?.length ?? 0, sd.b?.length ?? 0);
    const bw = Math.max(220, (nh + 1) * PITCH), bh = Math.max(160, (nv + 1) * PITCH);
    const ox = LEAD + TXT, oy = (nh ? LEAD + TXT : 30);
    this.geo = { bw, bh, ox, oy, W: bw + 2 * (LEAD + TXT), H: bh + oy + (nh ? LEAD + TXT : 30) };
    this.svg = s("svg", { class: "pp12-svg", viewBox: `0 0 ${this.geo.W} ${this.geo.H}`, role: "group", "aria-label": `${this.p.chip.name}: выводы — нажми, чтобы отметить` }) as SVGSVGElement;
    const src = this.p.source;
    host.work.append(h("div", { class: "pin-work" }, h("figure", { class: "pin-figure" },
      h("p", { class: "pin-name" }, this.p.chip.name),
      h("div", { class: "pin-box" }, this.svg),
      this.p.chip.sub ? h("figcaption", { class: "pin-cap small" }, this.p.chip.sub) : null,
      src ? h("p", { class: "pin-src small muted" }, "Источник: ", src.url ? h("a", { href: src.url, target: "_blank", rel: "noopener" }, src.title) : h("span", {}, src.title), src.note ? ` — ${src.note}` : "") : null)));
    host.controls.append(h("div", { class: "pin-side" }, this.status, h("details", { class: "pin-list" }, h("summary", {}, "Списком (клавиатура)"), this.list), this.out));
    this.render();
  }
  private all(): { id: string; name: string }[] { return Object.values(this.p.chip.sides).flatMap((x) => x ?? []); }
  private toggle(id: string): void {
    if (this.picked.has(id)) this.picked.delete(id); else this.picked.add(id);
    this.ok = false; this.out.hidden = true;
    this.host.log("select", { data: { pin: id, on: this.picked.has(id) } });
    announce(`${id}: ${this.picked.has(id) ? "отмечен" : "снят"}`);
    this.render(); this.host.changed();
  }
  private render(): void {
    const { bw, bh, ox, oy } = this.geo;
    const g: SVGElement[] = [s("rect", { class: "pp12-body", x: ox, y: oy, width: bw, height: bh, rx: 10 }),
      s("text", { class: "pp12-name", x: ox + bw / 2, y: oy + bh / 2 + 6, "text-anchor": "middle" }, this.p.chip.name),
      s("circle", { class: "pp12-key", cx: ox + 16, cy: oy + 16, r: 5 })];
    const place = (side: "l" | "r" | "t" | "b", i: number, n: number) => {
      const along = (i + 1) * ((side === "l" || side === "r" ? bh : bw) / (n + 1));
      if (side === "l") return { x: ox - LEAD, y: oy + along - PINW / 2, w: LEAD, h: PINW, tx: ox - LEAD - 8, ty: oy + along + 5, anchor: "end", rot: 0, hit: [ox - LEAD - TXT - 12, oy + along - PINW / 2 - 6, LEAD + TXT + 12, PINW + 12] };
      if (side === "r") return { x: ox + bw, y: oy + along - PINW / 2, w: LEAD, h: PINW, tx: ox + bw + LEAD + 8, ty: oy + along + 5, anchor: "start", rot: 0, hit: [ox + bw, oy + along - PINW / 2 - 6, LEAD + TXT + 12, PINW + 12] };
      if (side === "t") return { x: ox + along - PINW / 2, y: oy - LEAD, w: PINW, h: LEAD, tx: ox + along + 5, ty: oy - LEAD - 8, anchor: "start", rot: -90, hit: [ox + along - PINW / 2 - 6, oy - LEAD - TXT - 12, PINW + 12, LEAD + TXT + 12] };
      return { x: ox + along - PINW / 2, y: oy + bh, w: PINW, h: LEAD, tx: ox + along + 5, ty: oy + bh + LEAD + 8, anchor: "end", rot: -90, hit: [ox + along - PINW / 2 - 6, oy + bh, PINW + 12, LEAD + TXT + 12] };
    };
    for (const side of ["l", "r", "t", "b"] as const) {
      const pins = this.p.chip.sides[side] ?? [];
      pins.forEach((pin, i) => {
        const q = place(side, i, pins.length);
        const on = this.picked.has(pin.id);
        const pg = s("g", { class: `pp12-pin${on ? " on" : ""}${on && this.ok ? " ok" : ""}`, tabindex: "0", role: "checkbox", "aria-checked": String(on), "aria-label": `Вывод ${pin.name}` },
          s("rect", { class: "pp12-hit", x: q.hit[0], y: q.hit[1], width: q.hit[2], height: q.hit[3] }),
          s("rect", { class: "pp12-lead", x: q.x, y: q.y, width: q.w, height: q.h, rx: 3 }),
          s("text", { class: "pp12-t", x: q.tx, y: q.ty, "text-anchor": q.anchor, ...(q.rot ? { transform: `rotate(${q.rot} ${q.tx} ${q.ty})` } : {}) }, pin.name));
        pg.addEventListener("click", () => this.toggle(pin.id));
        pg.addEventListener("keydown", (e) => { const k = (e as KeyboardEvent).key; if (k === "Enter" || k === " ") { e.preventDefault(); this.toggle(pin.id); } });
        g.push(pg);
      });
    }
    this.svg.replaceChildren(...g);
    this.status.textContent = this.picked.size ? `Отмечено: ${[...this.picked].join(", ")}` : "Отметь нужные выводы нажатием.";
    this.list.replaceChildren(...this.all().map((pin) => h("label", { class: "pp12-cb" },
      h("input", { type: "checkbox", checked: this.picked.has(pin.id), onchange: () => this.toggle(pin.id) }), pin.name)));
  }
  instruction(): string { return "Нажми на выводы, которые подходят под условие (ещё раз — снять), и нажми «Проверить»."; }
  response(): Response | null { return this.picked.size ? { pins: [...this.picked] } : null; }
  draft(): Response | null { return this.response(); }
  restore(resp: Response): void {
    const ps = (resp as { pins?: unknown }).pins;
    const ids = new Set(this.all().map((x) => x.id));
    if (Array.isArray(ps)) this.picked = new Set(ps.filter((x): x is string => typeof x === "string" && ids.has(x)));
    this.render();
  }
  reset(): void { this.picked.clear(); this.ok = false; this.out.hidden = true; this.render(); this.host.changed(); }
  feedback(res: AnswerResult): void {
    this.ok = res.result === "correct";
    const i = res.feedback.info ?? {};
    outcome(this.out, res, this.ok ? `Верно: все ${i.total ?? ""}` : `Найдено ${i.found ?? 0} из ${i.total ?? "?"}${i.extra ? `, лишних ${i.extra}` : ""}`);
    this.render();
  }
  newAttempt(a: AttemptView): void { this.host.attempt = a; }
  destroy(): void {}
}

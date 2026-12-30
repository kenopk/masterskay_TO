// Движок «Логический анализатор I²C» (T31, CONTRACT.md §20): диаграмма SCL/SDA рисуется из битов payload
// (START, 7 бит адреса старшим вперёд, R/W, ACK, байты по 8 бит + ACK/NACK, STOP). Студент читает кадр:
// вводит адрес (HEX), выбирает R/W и ACK/NACK — в панели или нажатием на поле под тактом на диаграмме.
import type { AnswerResult, AttemptView, PayloadLogic, Response } from "../api/types.ts";
import { announce, h, s } from "../ui/dom.ts";
import type { Engine, EngineHost } from "./engines.ts";
import { countHead, outcome } from "./engine12-common.ts";

const BW = 46, X0 = 70, Y_SCL = 52, Y_SDA = 180, AMP = 56;

export class LogicEngine implements Engine {
  private host: EngineHost;
  private p: PayloadLogic;
  private svg: SVGSVGElement;
  private addr: HTMLInputElement;
  private rw: "R" | "W" | null = null;
  private acks: ("A" | "N" | null)[];
  private data: HTMLInputElement[] = [];
  private rwBox = h("div", { class: "lg12-seg", role: "radiogroup", "aria-label": "Бит R/W" });
  private ackBox = h("div", { class: "lg12-acks" });
  private out = h("div", { class: "pin-outcome", role: "status", "aria-live": "polite", hidden: true });
  private fields = new Map<string, HTMLElement>();
  private hint: string | null = null;
  private W: number;

  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadLogic;
    this.acks = Array.from({ length: this.p.nbytes + 1 }, () => null);
    this.W = X0 + (this.p.bits.length + 2) * BW + 40;
    this.svg = s("svg", { class: "lg12-svg", viewBox: `0 0 ${this.W} ${this.p.labels ? 340 : 260}`, role: "img",
      "aria-label": `Диаграмма I²C: линии SCL и SDA, ${this.p.bits.length} тактов после START${this.p.rate ? `, ${this.p.rate}` : ""}` }) as SVGSVGElement;
    host.work.append(h("div", { class: "pin-work" }, h("figure", { class: "pin-figure" },
      h("p", { class: "pin-name" }, `Логический анализатор · I²C${this.p.rate ? ` · ${this.p.rate}` : ""}`),
      h("div", { class: "pin-box lg12-box" }, this.svg),
      h("figcaption", { class: "pin-cap small" }, "Бит читается, пока SCL = 1. START — SDA падает при SCL = 1, STOP — SDA растёт при SCL = 1."))));
    this.addr = h("input", { type: "text", class: "input mono", inputmode: "text", autocomplete: "off", spellcheck: "false", placeholder: "0x…", maxlength: 8,
      "aria-label": "Адрес устройства, 7 бит, HEX", oninput: () => this.changed("addr"), onkeydown: (e: KeyboardEvent) => { if (e.key === "Enter") host.submit(); } }) as HTMLInputElement;
    const side = h("div", { class: "pin-side lg12-side" });
    const add = (k: string, label: string, el: HTMLElement) => { const f = h("div", { class: "lg12-field" }, h("p", { class: "lg12-l" }, label), el); this.fields.set(k, f); side.append(f); };
    if (this.p.ask.includes("addr")) add("addr", "Адрес (7 бит, HEX)", this.addr);
    if (this.p.ask.includes("rw")) add("rw", "Бит R/W", this.rwBox);
    if (this.p.ask.includes("acks")) add("acks", "ACK / NACK после каждого байта", this.ackBox);
    if (this.p.ask.includes("data")) {
      const box = h("div", { class: "lg12-data" });
      for (let k = 0; k < this.p.nbytes; k++) {
        const inp = h("input", { type: "text", class: "input mono", autocomplete: "off", spellcheck: "false", placeholder: "0x…", maxlength: 8,
          "aria-label": `Байт данных ${k + 1}, HEX`, oninput: () => this.changed("data") }) as HTMLInputElement;
        this.data.push(inp);
        box.append(h("label", { class: "small" }, `Байт ${k + 1}`, inp));
      }
      add("data", "Байты данных (HEX)", box);
    }
    side.append(this.out);
    host.controls.append(side);
    this.render();
  }

  private changed(what: string): void {
    this.out.hidden = true; this.hint = null;
    this.host.log("input", { data: { field: what } });
    this.render(); this.host.changed();
  }
  private setRw(v: "R" | "W"): void { this.rw = this.rw === v ? null : v; announce(this.rw ? `R/W: ${this.rw === "R" ? "чтение (1)" : "запись (0)"}` : "R/W не выбран"); this.changed("rw"); }
  private cycleAck(i: number): void {
    const next = this.acks[i] === null ? "A" : this.acks[i] === "A" ? "N" : null;
    this.acks[i] = next;
    announce(`${this.ackName(i)}: ${next === "A" ? "ACK" : next === "N" ? "NACK" : "не выбрано"}`);
    this.changed("acks");
  }
  private ackName(i: number): string { return i === 0 ? "После адреса" : `После байта ${i}`; }

  private render(): void {
    const bits = this.p.bits, n = bits.length;
    const xb = (i: number) => X0 + (i + 1) * BW;                 // начало такта i (0 — первый после START)
    const hi = (y: number) => y - AMP / 2, lo = (y: number) => y + AMP / 2;
    // SCL: высокий в простое, START, затем на такт: низкий полутакт, высокий полутакт; STOP
    let scl = `M10 ${hi(Y_SCL)}H${xb(0) - BW * 0.25}V${lo(Y_SCL)}`;
    for (let i = 0; i < n; i++) scl += `H${xb(i) + BW * 0.25}V${hi(Y_SCL)}H${xb(i) + BW * 0.75}V${lo(Y_SCL)}`;
    scl += `H${xb(n) + BW * 0.25}V${hi(Y_SCL)}H${this.W - 10}`;
    // SDA: высокий; падает при SCL = 1 (START); меняется в середине низкого полутакта; растёт при SCL = 1 (STOP)
    const lvl = (b: number) => (b ? hi(Y_SDA) : lo(Y_SDA));
    let sda = `M10 ${hi(Y_SDA)}H${xb(0) - BW * 0.55}V${lo(Y_SDA)}`;
    let cur = 0;
    for (let i = 0; i < n; i++) {
      const b = bits[i]!;
      if (b !== cur) sda += `H${xb(i)}V${lvl(b)}`;
      cur = b;
    }
    if (cur !== 0) sda += `H${xb(n)}V${lo(Y_SDA)}`;
    sda += `H${xb(n) + BW * 0.6}V${hi(Y_SDA)}H${this.W - 10}`;
    const g: SVGElement[] = [
      s("text", { class: "lg12-lane", x: 8, y: Y_SCL - AMP / 2 - 8 }, "SCL"), s("text", { class: "lg12-lane", x: 8, y: Y_SDA - AMP / 2 - 8 }, "SDA"),
      s("path", { class: "lg12-wave scl", d: scl }), s("path", { class: "lg12-wave sda", d: sda }),
      s("text", { class: "lg12-mark", x: xb(0) - BW * 0.55, y: Y_SDA + AMP / 2 + 18, "text-anchor": "middle" }, "S"),
      s("text", { class: "lg12-mark", x: xb(n) + BW * 0.6, y: Y_SDA + AMP / 2 + 18, "text-anchor": "middle" }, "P"),
    ];
    for (let i = 0; i < n; i++) {   // номера тактов внутри байта (1…9) — точки отсчёта, не значения
      g.push(s("line", { class: "lg12-tick", x1: xb(i) + BW / 2, y1: Y_SCL + AMP / 2 + 4, x2: xb(i) + BW / 2, y2: Y_SDA - AMP / 2 - 4 }),
        s("text", { class: "lg12-num", x: xb(i) + BW / 2, y: Y_SCL + AMP / 2 + 20, "text-anchor": "middle" }, String((i % 9) + 1)));
    }
    if (this.p.labels) {
      const yb = Y_SDA + AMP / 2 + 34;
      const bracket = (i0: number, i1: number, text: string, cls = "") => {
        const x0 = xb(i0) + 3, x1 = xb(i1 + 1) - 3;
        g.push(s("path", { class: `lg12-br ${cls}`, d: `M${x0} ${yb}V${yb + 8}H${x1}V${yb}` }),
          s("text", { class: `lg12-brt ${cls}`, x: (x0 + x1) / 2, y: yb + 27, "text-anchor": "middle" }, text));
      };
      bracket(0, 6, "адрес (7 бит)", this.hint === "addr" ? "hint" : "");
      bracket(7, 7, "R/W", this.hint === "rw" ? "hint" : "");
      for (let k = 0; k <= this.p.nbytes; k++) {
        const ai = k === 0 ? 8 : 9 * k + 8;
        if (k > 0) bracket(9 * k, 9 * k + 7, `байт ${k}`, this.hint === "data" ? "hint" : "");
        // поле ACK/NACK под тактом — нажать, чтобы выбрать
        const v = this.acks[k];
        const bx = xb(ai) + 2, by = yb + 36;
        const bt = s("g", { class: `lg12-ackbtn${this.hint === "acks" ? " hint" : ""}`, tabindex: "0", role: "button", "aria-label": `${this.ackName(k)}: ${v === "A" ? "ACK" : v === "N" ? "NACK" : "не выбрано"}. Нажми, чтобы сменить.` },
          s("rect", { x: bx, y: by, width: BW - 4, height: 32, rx: 4 }),
          s("text", { x: bx + (BW - 4) / 2, y: by + 21, "text-anchor": "middle" }, v === "A" ? "ACK" : v === "N" ? "NACK" : "?"));
        bt.addEventListener("click", () => this.cycleAck(k));
        bt.addEventListener("keydown", (e) => { const key = (e as KeyboardEvent).key; if (key === "Enter" || key === " ") { e.preventDefault(); this.cycleAck(k); } });
        if (this.p.ask.includes("acks")) g.push(bt);
      }
    }
    this.svg.replaceChildren(...g);
    // панель
    this.rwBox.replaceChildren(...(["W", "R"] as const).map((v) => h("button", { type: "button", role: "radio", class: `btn btn-secondary lg12-opt${this.rw === v ? " on" : ""}`,
      "aria-checked": String(this.rw === v), onclick: () => this.setRw(v) }, v === "W" ? "W — запись (0)" : "R — чтение (1)")));
    this.ackBox.replaceChildren(...this.acks.map((v, i) => h("label", { class: "lg12-ack small" }, this.ackName(i),
      h("select", { class: "pin-select", onchange: (e: Event) => { const x = (e.target as HTMLSelectElement).value; this.acks[i] = x === "A" || x === "N" ? x : null; this.changed("acks"); } },
        h("option", { value: "" }, "—"), h("option", { value: "A", selected: v === "A" }, "ACK (SDA = 0)"), h("option", { value: "N", selected: v === "N" }, "NACK (SDA = 1)")))));
    for (const [k, f] of this.fields) f.classList.toggle("hint", this.hint === k);
  }

  // ---------- Engine ----------
  instruction(): string { return "Прочитай кадр по диаграмме: заполни поля справа (ACK/NACK можно нажимать прямо под тактами)."; }
  private collect(): { addr?: string; rw?: "R" | "W"; acks?: ("A" | "N")[]; data?: string[] } {
    const r: { addr?: string; rw?: "R" | "W"; acks?: ("A" | "N")[]; data?: string[] } = {};
    if (this.p.ask.includes("addr") && this.addr.value.trim()) r.addr = this.addr.value.trim();
    if (this.p.ask.includes("rw") && this.rw) r.rw = this.rw;
    if (this.p.ask.includes("acks") && this.acks.every((x) => x !== null)) r.acks = this.acks as ("A" | "N")[];
    if (this.p.ask.includes("data") && this.data.every((d) => d.value.trim())) r.data = this.data.map((d) => d.value.trim());
    return r;
  }
  response(): Response | null {
    const r = this.collect();
    return this.p.ask.every((f) => f in r) ? r : null;
  }
  draft(): Response | null { const r = this.collect(); return Object.keys(r).length ? r : null; }
  restore(resp: Response): void {
    const r = resp as { addr?: string; rw?: "R" | "W"; acks?: ("A" | "N")[]; data?: string[] };
    if (typeof r.addr === "string") this.addr.value = r.addr;
    if (r.rw === "R" || r.rw === "W") this.rw = r.rw;
    if (Array.isArray(r.acks) && r.acks.length === this.acks.length) this.acks = [...r.acks];
    if (Array.isArray(r.data)) r.data.forEach((v, i) => { if (this.data[i]) this.data[i]!.value = v; });
    this.render();
  }
  reset(): void {
    this.addr.value = ""; this.rw = null; this.acks = this.acks.map(() => null); this.data.forEach((d) => (d.value = ""));
    this.hint = null; this.out.hidden = true; this.render(); this.host.changed();
  }
  feedback(res: AnswerResult): void {
    this.hint = res.result === "correct" ? null : res.feedback.info?.field ?? null;
    const names: Record<string, string> = { addr: "адрес", rw: "бит R/W", acks: "ACK/NACK", data: "байты данных" };
    outcome(this.out, res, countHead(res, "полей"), this.hint ? `Проверь: ${names[this.hint]}.` : null);
    this.render();
  }
  newAttempt(a: AttemptView): void { this.host.attempt = a; }
  destroy(): void {}
}

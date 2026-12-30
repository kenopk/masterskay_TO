// Движок «Подбери номинал» (T30, CONTRACT.md §20): ползунок по ряду значений и живой график, построенный по формулам
// (core/models12.ts): подтяжка I²C — фронт нарастания и уровень «0»; кварц — CL = C/2 + Cs; АЦП — код и насыщение.
// Что засчитывается, знает только сервер (в демо — MockApi): клиент показывает величины, но не «верно/неверно».
import type { AnswerResult, AttemptView, PayloadSlider, Response } from "../api/types.ts";
import { btn, h, s } from "../ui/dom.ts";
import { adcCode, crystalModel, i2cModel, ohm, ru } from "../core/models12.ts";
import type { Engine, EngineHost } from "./engines.ts";
import { outcome } from "./engine12-common.ts";

const GW = 640, GH = 300, ML = 56, MR = 16, MT = 18, MB = 40;

export class SliderEngine implements Engine {
  private host: EngineHost;
  private p: PayloadSlider;
  private idx: number;
  private touched = false;
  private svg: SVGSVGElement;
  private range: HTMLInputElement;
  private big = h("p", { class: "sl12-big", "aria-hidden": "true" });
  private reads = h("dl", { class: "sl12-reads" });
  private out = h("div", { class: "pin-outcome", role: "status", "aria-live": "polite", hidden: true });

  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadSlider;
    const v = this.p.values;
    this.idx = Math.max(0, v.findIndex((x) => Math.abs(x - this.p.start) < 1e-9));
    this.svg = s("svg", { class: "sl12-svg", viewBox: `0 0 ${GW} ${GH}`, role: "img", "aria-label": this.caption() }) as SVGSVGElement;
    this.range = h("input", { type: "range", class: "sl12-range", min: 0, max: v.length - 1, step: 1, value: this.idx, "aria-label": `${this.p.label}, ${this.p.unit}` }) as HTMLInputElement;
    this.range.addEventListener("input", () => this.set(Number(this.range.value)));
    host.work.append(h("div", { class: "pin-work" }, h("figure", { class: "pin-figure sl12-fig" },
      h("p", { class: "pin-name" }, this.caption()),
      h("div", { class: "pin-box" }, this.svg))));
    const minus = btn("−", { kind: "secondary", attrs: { "aria-label": "Меньше" }, onclick: () => this.set(this.idx - 1) });
    const plus = btn("+", { kind: "secondary", attrs: { "aria-label": "Больше" }, onclick: () => this.set(this.idx + 1) });
    host.controls.append(h("div", { class: "pin-side sl12-side" },
      h("label", { class: "sl12-label" }, `${this.p.label}:`, this.big),
      h("div", { class: "sl12-row" }, minus, this.range, plus),
      h("p", { class: "small muted sl12-ends" }, h("span", {}, this.fmt(v[0]!)), h("span", {}, this.fmt(v[v.length - 1]!))),
      this.reads, this.out));
    this.draw();
  }

  private caption(): string {
    const pr = this.p.params;
    if (this.p.model === "i2c-pullup") return `Подтяжка I²C · ${this.p.modeName ?? ""} · Cb = ${ru(pr.cbPf)} пФ · VDD = ${ru(pr.vdd)} В`;
    if (this.p.model === "crystal") return `Кварц: CL = ${ru(pr.clPf)} пФ · Cs = ${ru(pr.csPf)} пФ`;
    return `АЦП ${pr.bits} бит · Vref = ${ru(pr.vref)} В`;
  }
  private fmt(v: number): string {
    if (this.p.model === "i2c-pullup") return ohm(v);
    if (this.p.model === "crystal") return `${ru(v)} пФ`;
    return `${ru(v, 2)} В`;
  }
  private set(i: number): void {
    const n = Math.max(0, Math.min(this.p.values.length - 1, i));
    if (n === this.idx && this.touched) return;
    this.idx = n; this.touched = true;
    this.range.value = String(n);
    this.out.hidden = true;
    this.host.log("input", { data: { value: this.p.values[n] } });
    this.draw();
    this.host.changed();
  }

  // ---------- графики ----------
  private axes(xLabel: string, yLabel: string, xTicks: [number, string][], yTicks: [number, string][]): SVGElement[] {
    const g: SVGElement[] = [s("rect", { class: "sl12-plot", x: ML, y: MT, width: GW - ML - MR, height: GH - MT - MB })];
    for (const [x, t] of xTicks) g.push(s("line", { class: "sl12-grid", x1: x, y1: MT, x2: x, y2: GH - MB }), s("text", { class: "sl12-tick", x, y: GH - MB + 16, "text-anchor": "middle" }, t));
    for (const [y, t] of yTicks) g.push(s("line", { class: "sl12-grid", x1: ML, y1: y, x2: GW - MR, y2: y }), s("text", { class: "sl12-tick", x: ML - 6, y: y + 4, "text-anchor": "end" }, t));
    g.push(s("text", { class: "sl12-ax", x: (ML + GW - MR) / 2, y: GH - 6, "text-anchor": "middle" }, xLabel),
      s("text", { class: "sl12-ax", x: 12, y: MT + 4, "text-anchor": "start" }, yLabel));
    return g;
  }
  private draw(): void {
    const v = this.p.values[this.idx]!;
    const pr = this.p.params;
    const X0 = ML, X1 = GW - MR, Y0 = GH - MB, Y1 = MT;
    let g: SVGElement[] = [];
    const rows: [string, string][] = [];
    if (this.p.model === "i2c-pullup") {
      const m = i2cModel(v, pr);
      const vdd = Number(pr.vdd), rc = (v * Number(pr.cbPf)) / 1000;        // нс
      const span = 3 * m.trMax;                                          // окно: втрое больше допустимого фронта режима
      const tx = (t: number) => X0 + ((t + span * 0.15) / (span * 1.15)) * (X1 - X0);
      const vy = (u: number) => Y0 - (u / (vdd * 1.1)) * (Y0 - Y1);
      const pts: string[] = [];
      for (let k = 0; k <= 160; k++) {
        const t = -span * 0.15 + (k / 160) * span * 1.15;
        const u = t < 0 ? m.vol : m.vol + (vdd - m.vol) * (1 - Math.exp(-t / rc));
        pts.push(`${tx(t).toFixed(1)},${vy(u).toFixed(1)}`);
      }
      const xt: [number, string][] = [0, 0.5, 1, 1.5, 2, 2.5, 3].map((f) => [tx(f * m.trMax), `${ru((f * m.trMax) / 1000, 2)}`]);
      const yt: [number, string][] = [0, 0.25, 0.5, 0.75, 1].map((f) => [vy(f * vdd), ru(f * vdd, 2)]);
      g = this.axes("t, мкс (линия отпущена в t = 0)", "SDA, В", xt, yt);
      g.push(s("line", { class: "sl12-thr", x1: X0, y1: vy(0.3 * vdd), x2: X1, y2: vy(0.3 * vdd) }),
        s("line", { class: "sl12-thr", x1: X0, y1: vy(0.7 * vdd), x2: X1, y2: vy(0.7 * vdd) }),
        s("text", { class: "sl12-thr-t", x: X1 - 4, y: vy(0.7 * vdd) - 5, "text-anchor": "end" }, "0,7·VDD"),
        s("text", { class: "sl12-thr-t", x: X1 - 4, y: vy(0.3 * vdd) - 5, "text-anchor": "end" }, "0,3·VDD"),
        s("polyline", { class: "sl12-curve", points: pts.join(" ") }));
      const t1 = -rc * Math.log(1 - (0.3 * vdd - m.vol) / (vdd - m.vol)), t2 = -rc * Math.log(1 - (0.7 * vdd - m.vol) / (vdd - m.vol));
      if (Number.isFinite(t1) && Number.isFinite(t2) && t2 < span) {
        g.push(s("line", { class: "sl12-tr", x1: tx(t1), y1: vy(0.5 * vdd), x2: tx(t2), y2: vy(0.5 * vdd) }),
          s("text", { class: "sl12-tr-t", x: (tx(t1) + tx(t2)) / 2, y: vy(0.5 * vdd) - 6, "text-anchor": "middle" }, "tr"));
      }
      rows.push(["Rp", ohm(v)], ["tr = 0,8473·Rp·Cb", `${ru(m.tr, 0)} нс`], ["VOL (уровень «0»)", `${ru(m.vol, 3)} В`], ["Ток через выход в «0»", `${ru(m.i, 2)} мА`]);
    } else if (this.p.model === "crystal") {
      const m = crystalModel(v, pr);
      const max = Math.max(60, Number(pr.clPf) * 2, m.cl * 1.1);
      const sx = (c: number) => X0 + (c / max) * (X1 - X0);
      const ty = (Y0 + Y1) / 2 + 40;
      const xt: [number, string][] = [0, 0.25, 0.5, 0.75, 1].map((f) => [sx(f * max), ru(f * max, 0)]);
      g = [s("line", { class: "sl12-axisline", x1: X0, y1: ty, x2: X1, y2: ty })];
      for (const [x, t] of xt) g.push(s("line", { class: "sl12-grid", x1: x, y1: ty - 8, x2: x, y2: ty + 8 }), s("text", { class: "sl12-tick", x, y: ty + 24, "text-anchor": "middle" }, t));
      g.push(s("text", { class: "sl12-ax", x: (X0 + X1) / 2, y: GH - 6, "text-anchor": "middle" }, "ёмкость нагрузки CL, пФ"),
        s("line", { class: "sl12-target", x1: sx(Number(pr.clPf)), y1: ty - 46, x2: sx(Number(pr.clPf)), y2: ty + 8 }),
        s("text", { class: "sl12-target-t", x: sx(Number(pr.clPf)), y: ty - 52, "text-anchor": "middle" }, `нужно ${ru(Number(pr.clPf))} пФ`),
        s("circle", { class: "sl12-dot", cx: sx(m.cl), cy: ty, r: 9 }),
        s("text", { class: "sl12-dot-t", x: sx(m.cl), y: ty + 44, "text-anchor": "middle" }, `CL = ${ru(m.cl)} пФ`));
      // схема: кварц и два конденсатора на землю
      const cx = (X0 + X1) / 2, top = 28;
      g.push(s("g", { class: "sl12-sch" },
        s("line", { x1: cx - 120, y1: top + 20, x2: cx - 30, y2: top + 20 }), s("line", { x1: cx + 30, y1: top + 20, x2: cx + 120, y2: top + 20 }),
        s("rect", { x: cx - 18, y: top + 6, width: 36, height: 28 }), s("line", { x1: cx - 26, y1: top + 4, x2: cx - 26, y2: top + 36 }), s("line", { x1: cx + 26, y1: top + 4, x2: cx + 26, y2: top + 36 }),
        s("line", { x1: cx - 120, y1: top + 20, x2: cx - 120, y2: top + 44 }), s("line", { x1: cx + 120, y1: top + 20, x2: cx + 120, y2: top + 44 }),
        s("line", { x1: cx - 134, y1: top + 44, x2: cx - 106, y2: top + 44 }), s("line", { x1: cx - 134, y1: top + 52, x2: cx - 106, y2: top + 52 }),
        s("line", { x1: cx + 106, y1: top + 44, x2: cx + 134, y2: top + 44 }), s("line", { x1: cx + 106, y1: top + 52, x2: cx + 134, y2: top + 52 }),
        s("text", { x: cx - 150, y: top + 52, "text-anchor": "end" }, `C1 = ${ru(v)} пФ`), s("text", { x: cx + 150, y: top + 52, "text-anchor": "start" }, `C2 = ${ru(v)} пФ`),
        s("text", { x: cx, y: top - 2, "text-anchor": "middle" }, "XTAL")));
      rows.push(["C1 = C2", `${ru(v)} пФ`], ["C1·C2 / (C1 + C2) = C/2", `${ru(v / 2)} пФ`], ["+ Cs", `${ru(Number(pr.csPf))} пФ`], ["CL", `${ru(m.cl)} пФ`]);
    } else {
      const n = Number(pr.bits), top = 2 ** n - 1, vmax = this.p.values[this.p.values.length - 1]!;
      const ux = (u: number) => X0 + (u / vmax) * (X1 - X0), cy = (c: number) => Y0 - (c / top) * (Y0 - Y1) * 0.92;
      const pts: string[] = [];
      const N = 240;
      for (let k = 0; k <= N; k++) { const u = (k / N) * vmax; pts.push(`${ux(u).toFixed(1)},${cy(adcCode(u, pr)).toFixed(1)}`); }
      const xt: [number, string][] = [0, 0.25, 0.5, 0.75, 1].map((f) => [ux(f * vmax), ru(f * vmax, 2)]);
      const yt: [number, string][] = [0, 0.5, 1].map((f) => [cy(f * top), String(Math.round(f * top))]);
      const code = adcCode(v, pr);
      g = this.axes("Uвх, В", "код N", xt, yt);
      g.push(s("line", { class: "sl12-thr", x1: ux(Number(pr.vref)), y1: Y1, x2: ux(Number(pr.vref)), y2: Y0 }),
        s("text", { class: "sl12-thr-t", x: ux(Number(pr.vref)) + 4, y: Y1 + 14 }, "Vref"),
        s("polyline", { class: "sl12-curve", points: pts.join(" ") }),
        s("line", { class: "sl12-cursor", x1: ux(v), y1: Y0, x2: ux(v), y2: cy(code) }),
        s("circle", { class: "sl12-dot", cx: ux(v), cy: cy(code), r: 7 }));
      if (pr.goal?.kind === "code") g.push(s("line", { class: "sl12-target", x1: X0, y1: cy(Number(pr.goal.code)), x2: X1, y2: cy(Number(pr.goal.code)) }),
        s("text", { class: "sl12-target-t", x: X0 + 6, y: cy(Number(pr.goal.code)) - 6 }, `нужен код ${pr.goal.code}`));
      rows.push(["Uвх", `${ru(v, 2)} В`], ["Код N (десятичный)", String(code)], ["HEX", `0x${code.toString(16).toUpperCase()}`],
        ["Двоичный", code.toString(2).padStart(n, "0")], ["1 LSB = Vref / 2^n", `${ru((Number(pr.vref) / 2 ** n) * 1000, 3)} мВ`]);
    }
    this.svg.replaceChildren(...g);
    this.big.textContent = this.fmt(v);
    this.range.setAttribute("aria-valuetext", this.fmt(v));
    this.reads.replaceChildren(...rows.flatMap(([k, val]) => [h("dt", {}, k), h("dd", { class: "mono" }, val)]));
  }

  // ---------- Engine ----------
  instruction(): string { return "Двигай ползунок (или −/+, стрелки клавиатуры), смотри на график и нажми «Проверить»."; }
  response(): Response | null { return this.touched ? { value: this.p.values[this.idx]! } : null; }
  draft(): Response | null { return this.response(); }
  restore(resp: Response): void {
    const v = (resp as { value?: number }).value;
    const i = typeof v === "number" ? this.p.values.findIndex((x) => Math.abs(x - v) <= 1e-9 * Math.max(1, Math.abs(x))) : -1;
    if (i >= 0) { this.idx = i; this.touched = true; this.range.value = String(i); this.draw(); }
  }
  reset(): void { this.idx = Math.max(0, this.p.values.findIndex((x) => Math.abs(x - this.p.start) < 1e-9)); this.touched = false; this.range.value = String(this.idx); this.out.hidden = true; this.draw(); this.host.changed(); }
  feedback(res: AnswerResult): void {
    outcome(this.out, res, res.result === "correct" ? `Верно: ${this.fmt(this.p.values[this.idx]!)}` : `Не подходит: ${this.fmt(this.p.values[this.idx]!)}`);
  }
  newAttempt(a: AttemptView): void { this.host.attempt = a; }
  destroy(): void {}
}

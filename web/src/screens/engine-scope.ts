// Движок «Неисправность по осциллограмме» (T32, CONTRACT.md §20): экран осциллографа рисуется из данных каналов
// (биты + вид фронта: резкий, пологий, RC, звон; шум; постоянный уровень; свои точки). Студент выбирает причину и прибор.
// scopeFigure() годится и для вопроса choice/input с полем payload.scope.
import type { AnswerResult, AttemptView, Option, PayloadScope, Response, ScopeTrace } from "../api/types.ts";
import { announce, h, s } from "../ui/dom.ts";
import type { Engine, EngineHost } from "./engines.ts";
import { noise, outcome } from "./engine12-common.ts";

const SW = 700, SH = 420, DIVX = 10, DIVY = 8;
const COLORS = ["#f5d90a", "#22d3ee", "#f472b6", "#4ade80"];

/** Точки канала: время 0..1, напряжение в вольтах. */
export function tracePoints(t: ScopeTrace, idx: number): [number, number][] {
  const vmax = t.vmax ?? 3.3;
  const rnd = noise(`${t.name}|${idx}`);
  const nz = (t.noise ?? 0) * vmax;
  if (t.points?.length) return t.points.map(([x, v]) => [x, v + nz * rnd()]);
  if (t.level !== undefined && !t.bits?.length) {
    const out: [number, number][] = [];
    for (let k = 0; k <= 200; k++) out.push([k / 200, t.level + nz * rnd()]);
    return out;
  }
  const bits = t.bits ?? [];
  const idle = t.idle ?? 1;
  const seq = [idle, ...bits, idle];
  const n = seq.length, per = 1 / n, K = 40;            // точек на бит
  const out: [number, number][] = [];
  let v = seq[0]! * vmax;
  for (let i = 0; i < n; i++) {
    const target = seq[i]! * vmax, from = v;
    for (let k = 0; k < K; k++) {
      const f = k / K, x = (i + f) * per;
      let y: number;
      if (target === from) y = target;
      else if (t.edge === "slow") y = from + (target - from) * Math.min(1, f / 0.35);
      else if (t.edge === "rc") y = target > from ? from + (target - from) * (1 - Math.exp(-f / 0.3)) : from + (target - from) * Math.min(1, f / 0.04);
      else if (t.edge === "ringing") {
        const rise = Math.min(1, f / 0.03);
        y = from + (target - from) * rise + (f > 0.03 ? (target - from) * 0.35 * Math.exp(-(f - 0.03) / 0.12) * Math.cos(((f - 0.03) * 2 * Math.PI) / 0.09) : 0);
      } else y = from + (target - from) * Math.min(1, f / 0.015);
      out.push([x, y + nz * rnd()]);
      if (k === K - 1) v = target !== from && t.edge === "rc" && target > from ? y : target;
    }
  }
  out.push([1, v]);
  return out;
}

export function scopeFigure(p: Pick<PayloadScope, "traces" | "tdiv" | "vdiv">, title = "Осциллограф"): HTMLElement {
  const g: SVGElement[] = [s("rect", { class: "sc12-screen", x: 0, y: 0, width: SW, height: SH, rx: 8 })];
  for (let i = 1; i < DIVX; i++) g.push(s("line", { class: i === DIVX / 2 ? "sc12-grid mid" : "sc12-grid", x1: (i * SW) / DIVX, y1: 0, x2: (i * SW) / DIVX, y2: SH }));
  for (let j = 1; j < DIVY; j++) g.push(s("line", { class: j === DIVY / 2 ? "sc12-grid mid" : "sc12-grid", x1: 0, y1: (j * SH) / DIVY, x2: SW, y2: (j * SH) / DIVY }));
  const n = p.traces.length;
  p.traces.forEach((t, i) => {
    const vmax = t.vmax ?? 3.3;
    const laneH = SH / n, base = laneH * (i + 1) - laneH * 0.15, amp = laneH * 0.6;
    const pts = tracePoints(t, i).map(([x, v]) => `${(x * SW).toFixed(1)},${(base - (v / vmax) * amp).toFixed(1)}`).join(" ");
    const col = t.color ?? COLORS[i % COLORS.length]!;
    g.push(s("polyline", { class: "sc12-trace", points: pts, stroke: col }),
      s("text", { class: "sc12-ch", x: 10, y: laneH * i + 20, fill: col }, `${i + 1}: ${t.name}`),
      s("line", { class: "sc12-gnd", x1: 0, y1: base, x2: 14, y2: base, stroke: col }));
  });
  g.push(s("text", { class: "sc12-scale", x: SW - 10, y: SH - 10, "text-anchor": "end" }, [p.vdiv, p.tdiv].filter(Boolean).join(" · ")));
  const svg = s("svg", { class: "sc12-svg", viewBox: `0 0 ${SW} ${SH}`, role: "img",
    "aria-label": `${title}: ${p.traces.map((t) => t.name).join(", ")}${p.vdiv ? `, ${p.vdiv}` : ""}${p.tdiv ? `, ${p.tdiv}` : ""}` }, ...g);
  return h("figure", { class: "pin-figure sc12-fig" }, h("p", { class: "pin-name" }, title), h("div", { class: "sc12-box" }, svg));
}

export class ScopeEngine implements Engine {
  private host: EngineHost;
  private p: PayloadScope;
  private cause: string | null = null;
  private tool: string | null = null;
  private groups = h("div", { class: "pin-side sc12-side" });
  private out = h("div", { class: "pin-outcome", role: "status", "aria-live": "polite", hidden: true });

  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadScope;
    host.work.append(h("div", { class: "pin-work" }, h("div", { class: "sc12-wrap" }, scopeFigure(this.p),
      this.p.note ? h("p", { class: "pin-cap small" }, this.p.note) : null)));
    host.controls.append(this.groups);
    this.render();
  }
  private group(title: string, opts: Option[], cur: string | null, pick: (id: string) => void): HTMLElement {
    return h("fieldset", { class: "sc12-group" }, h("legend", {}, title),
      ...opts.map((o) => h("button", { type: "button", role: "radio", "aria-checked": String(cur === o.id), class: `opt sc12-opt${cur === o.id ? " on" : ""}`, onclick: () => pick(o.id) }, o.text)));
  }
  private render(): void {
    const kids: HTMLElement[] = [this.group("Причина", this.p.causes, this.cause, (id) => { this.cause = id; this.picked("cause", id); })];
    if (this.p.tools?.length) kids.push(this.group("Чем это видно", this.p.tools, this.tool, (id) => { this.tool = id; this.picked("tool", id); }));
    this.groups.replaceChildren(...kids, this.out);
  }
  private picked(k: string, id: string): void {
    this.out.hidden = true;
    this.host.log("select", { data: { [k]: id } });
    announce("Выбрано");
    this.render(); this.host.changed();
  }
  instruction(): string { return this.p.tools?.length ? "Посмотри на экран прибора, выбери причину и прибор, нажми «Проверить»." : "Посмотри на экран прибора, выбери причину и нажми «Проверить»."; }
  response(): Response | null {
    if (!this.cause || (this.p.tools?.length && !this.tool)) return null;
    return { cause: this.cause, ...(this.tool ? { tool: this.tool } : {}) };
  }
  draft(): Response | null { return this.cause || this.tool ? { ...(this.cause ? { cause: this.cause } : {}), ...(this.tool ? { tool: this.tool } : {}) } : null; }
  restore(resp: Response): void {
    const r = resp as { cause?: string; tool?: string };
    if (r.cause && this.p.causes.some((o) => o.id === r.cause)) this.cause = r.cause;
    if (r.tool && this.p.tools?.some((o) => o.id === r.tool)) this.tool = r.tool;
    this.render();
  }
  reset(): void { this.cause = null; this.tool = null; this.out.hidden = true; this.render(); this.host.changed(); }
  feedback(res: AnswerResult): void {
    const i = res.feedback.info ?? {};
    outcome(this.out, res, res.result === "correct" ? "Верно" : i.total === 2 ? `Верно ${i.right ?? 0} из 2` : "Неверно");
  }
  newAttempt(a: AttemptView): void { this.host.attempt = a; }
  destroy(): void {}
}

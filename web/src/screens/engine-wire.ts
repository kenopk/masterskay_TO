// Движок «Проведи провода» (T29, CONTRACT.md §20): МК, датчики, разъёмы и резисторы рисуются из данных (SVG),
// студент сам проводит каждый провод: нажать вывод → второй вывод (или протянуть мышью / пальцем от вывода к выводу).
// С клавиатуры: выводы — кнопки (Tab, Enter), или список «Соединить A с B». Провод удаляется нажатием на него или крестиком в списке.
// Проверка — граф соединений на сервере (в демо — MockApi), верная схема в браузер не приходит.
import type { AnswerResult, AttemptView, PayloadWire, Response, WireDevice } from "../api/types.ts";
import { announce, btn, h, icon, s } from "../ui/dom.ts";
import type { Engine, EngineHost } from "./engines.ts";
import { countHead, outcome } from "./engine12-common.ts";

const COLW = [240, 160, 240];
const GAPX = 150;
const HEAD = 48, ROW = 34, PADB = 10, GAPY = 26;
const RES_H = 64;
const WIRE_COLORS = ["#2a6fdb", "#2e9e44", "#e07b00", "#7b3fb5", "#0f8b8d", "#9c4a1a", "#c2185b"];

type PinPos = { x: number; y: number; dir: number; dev: WireDevice; name: string };
type Wire = [string, string];

export class WireEngine implements Engine {
  private host: EngineHost;
  private p: PayloadWire;
  private svg: SVGSVGElement;
  private pos = new Map<string, PinPos>();
  private boxes: { dev: WireDevice; x: number; y: number; w: number; h: number }[] = [];
  private W = 0; private H = 0;
  /** телефон: все устройства в один столбец, выводы справа, провода — дугами справа */
  private compact = typeof matchMedia === "function" && matchMedia("(max-width: 700px)").matches;
  private wires: Wire[] = [];
  private sel: string | null = null;          // выбранный вывод (начало провода)
  private selWire: number | null = null;      // выбранный провод
  private drag: { from: string; x: number; y: number; sx: number; sy: number } | null = null;
  private verdict: "correct" | "wrong" | null = null;
  private side = h("div", { class: "pin-side w12-side" });
  private status = h("p", { class: "pin-status", role: "status" });
  private list = h("ul", { class: "w12-list", "aria-label": "Проведённые провода" });
  private out = h("div", { class: "pin-outcome", role: "status", "aria-live": "polite", hidden: true });
  private selA: HTMLSelectElement;
  private selB: HTMLSelectElement;
  private delBtn: HTMLButtonElement;

  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadWire;
    this.layout();
    this.svg = s("svg", { class: "w12-svg", viewBox: `-30 -20 ${this.W + 60} ${this.H + 40}`, role: "group",
      "aria-label": "Схема: устройства и их выводы. Нажми на вывод, потом на второй вывод — появится провод." }) as SVGSVGElement;
    this.svg.addEventListener("pointermove", (e) => this.onMove(e));
    this.svg.addEventListener("pointerup", (e) => this.onUp(e));
    this.svg.addEventListener("pointercancel", () => { this.drag = null; this.render(); });
    this.svg.addEventListener("keydown", (e) => {
      if ((e.key === "Delete" || e.key === "Backspace") && this.selWire !== null) { e.preventDefault(); this.remove(this.selWire); }
      if (e.key === "Escape") { this.sel = null; this.selWire = null; this.render(); }
    });
    host.work.append(h("div", { class: "pin-work" }, h("figure", { class: "pin-figure" },
      h("div", { class: "pin-box w12-box" }, this.svg),
      this.p.note ? h("figcaption", { class: "pin-cap small" }, this.p.note) : null)));
    const opts = () => [h("option", { value: "" }, "— вывод —"), ...[...this.pos.entries()].map(([id, q]) => h("option", { value: id }, `${q.dev.name}: ${q.name}`))];
    this.selA = h("select", { class: "pin-select", "aria-label": "Первый вывод" }, ...opts()) as HTMLSelectElement;
    this.selB = h("select", { class: "pin-select", "aria-label": "Второй вывод" }, ...opts()) as HTMLSelectElement;
    this.delBtn = btn("Удалить выбранный провод", { kind: "link", onclick: () => { if (this.selWire !== null) this.remove(this.selWire); } }) as HTMLButtonElement;
    this.side.append(this.status, this.list, this.delBtn,
      h("details", { class: "pin-list" }, h("summary", {}, "Списком (клавиатура)"),
        h("div", { class: "w12-form" }, h("label", { class: "small" }, "Соединить", this.selA), h("label", { class: "small" }, "с", this.selB),
          btn("Соединить", { kind: "secondary", onclick: () => { if (this.selA.value && this.selB.value) this.add(this.selA.value, this.selB.value); } }))),
      this.out);
    host.controls.append(this.side);
    this.render();
  }

  // ---------- раскладка: колонка 0 — слева (выводы справа), 1 — середина (резисторы), 2 — справа (выводы слева) ----------
  private layout(): void {
    if (this.compact) return this.layoutCompact();
    const cols: WireDevice[][] = [[], [], []];
    for (const d of this.p.devices) cols[d.col ?? (d.kind === "res" ? 1 : d.kind === "mcu" || d.kind === "conn" ? 0 : 2)]!.push(d);
    const heights = cols.map((c) => c.reduce((a, d) => a + this.devH(d) + GAPY, -GAPY));
    this.H = Math.max(200, ...heights);
    const xs = [0, COLW[0]! + GAPX, COLW[0]! + GAPX + COLW[1]! + GAPX];
    this.W = xs[2]! + COLW[2]!;
    cols.forEach((c, ci) => {
      let y = ci === 1 ? 0 : (this.H - Math.max(0, heights[ci]!)) / 2;   // резисторы — сверху: меньше перекрывают провода
      for (const d of c) {
        const hgt = this.devH(d), w = COLW[ci]!, x = xs[ci]!;
        this.boxes.push({ dev: d, x, y, w, h: hgt });
        if (d.kind === "res") {
          d.pins.forEach((q, i) => this.pos.set(`${d.id}.${q.id}`, { x: i === 0 ? x : x + w, y: y + hgt / 2 + 6, dir: i === 0 ? -1 : 1, dev: d, name: q.name }));
        } else if (ci === 1) {
          const half = Math.ceil(d.pins.length / 2);
          d.pins.forEach((q, i) => {
            const left = i < half, k = left ? i : i - half;
            this.pos.set(`${d.id}.${q.id}`, { x: left ? x : x + w, y: y + HEAD + k * ROW + ROW / 2, dir: left ? -1 : 1, dev: d, name: q.name });
          });
        } else {
          d.pins.forEach((q, i) => this.pos.set(`${d.id}.${q.id}`, { x: ci === 0 ? x + w : x, y: y + HEAD + i * ROW + ROW / 2, dir: ci === 0 ? 1 : -1, dev: d, name: q.name }));
        }
        y += hgt + GAPY;
      }
    });
  }
  private layoutCompact(): void {
    const order = (d: WireDevice) => (d.kind === "mcu" || d.kind === "conn" ? 0 : d.kind === "res" ? 1 : 2);
    const devs = [...this.p.devices].sort((a, b) => order(a) - order(b));
    const w = 230;
    let y = 0;
    for (const d of devs) {
      const hgt = HEAD + d.pins.length * ROW + PADB;
      this.boxes.push({ dev: d, x: 0, y, w, h: hgt });
      d.pins.forEach((q, i) => this.pos.set(`${d.id}.${q.id}`, { x: w, y: y + HEAD + i * ROW + ROW / 2, dir: 1, dev: d, name: d.kind === "res" ? `вывод ${q.name}` : q.name }));
      y += hgt + 14;
    }
    this.H = y - 14;
    this.W = w + 170;
  }
  private devH(d: WireDevice): number {
    if (d.kind === "res") return RES_H;
    const rows = (d.col ?? 0) === 1 ? Math.ceil(d.pins.length / 2) : d.pins.length;
    return HEAD + rows * ROW + PADB;
  }

  // ---------- рисование ----------
  private color(w: Wire, i: number): string {
    const n = `${this.pos.get(w[0])?.name ?? ""} ${this.pos.get(w[1])?.name ?? ""}`.toUpperCase();
    if (/\bGND\b/.test(n)) return "#1d1d1f";
    if (/VCC|3V3|VDD|VBUS|\b5V\b/.test(n)) return "#d0312d";
    return WIRE_COLORS[i % WIRE_COLORS.length]!;
  }
  private path(a: PinPos, bx: number, by: number, bdir: number): string {
    const dx = this.compact ? 30 + Math.min(150, Math.abs(by - a.y) * 0.22) : Math.max(50, Math.abs(bx - a.x) / 2);
    return `M${a.x} ${a.y}C${a.x + a.dir * dx} ${a.y} ${bx + bdir * dx} ${by} ${bx} ${by}`;
  }
  private render(): void {
    const g: SVGElement[] = [];
    for (const b of this.boxes) {
      const d = b.dev;
      if (d.kind === "res" && !this.compact) {
        const cy = b.y + b.h / 2 + 6;
        g.push(s("g", { class: "w12-res" },
          s("line", { class: "w12-lead", x1: b.x, y1: cy, x2: b.x + b.w * 0.28, y2: cy }),
          s("line", { class: "w12-lead", x1: b.x + b.w * 0.72, y1: cy, x2: b.x + b.w, y2: cy }),
          s("rect", { class: "w12-resbody", x: b.x + b.w * 0.28, y: cy - 11, width: b.w * 0.44, height: 22 }),
          s("text", { class: "w12-resname", x: b.x + b.w / 2, y: cy - 18, "text-anchor": "middle" }, `${d.name} · ${d.value ?? ""}`)));
      } else {
        g.push(s("g", { class: `w12-dev w12-${d.kind}` },
          s("rect", { class: "w12-body", x: b.x, y: b.y, width: b.w, height: b.h, rx: 6 }),
          s("text", { class: "w12-name", x: b.x + b.w / 2, y: b.y + 22, "text-anchor": "middle" }, d.kind === "res" ? `${d.name} · ${d.value ?? ""}` : d.name),
          d.sub ? s("text", { class: "w12-sub", x: b.x + b.w / 2, y: b.y + 39, "text-anchor": "middle" }, d.sub) : null));
      }
    }
    // провода — под выводами, чтобы выводы оставались кликабельными
    this.wires.forEach((w, i) => {
      const a = this.pos.get(w[0]), b = this.pos.get(w[1]);
      if (!a || !b) return;
      const d = this.path(a, b.x, b.y, b.dir);
      const cls = this.verdict === "correct" ? "w12-wire ok" : `w12-wire${this.selWire === i ? " sel" : ""}`;
      const wg = s("g", { class: "w12-wg", "data-wire": String(i) },
        s("path", { class: "w12-hit", d }),
        s("path", { class: cls, d, stroke: this.verdict === "correct" ? null : this.color(w, i) }));
      wg.addEventListener("click", (e) => { e.stopPropagation(); this.selWire = this.selWire === i ? null : i; this.sel = null; this.render(); announce(`Выбран провод ${this.wireName(w)}. Delete — удалить.`); });
      g.push(wg);
    });
    if (this.drag) {
      const a = this.pos.get(this.drag.from)!;
      g.push(s("path", { class: "w12-rubber", d: this.path(a, this.drag.x, this.drag.y, -a.dir) }));
    }
    const deg = new Map<string, number>();
    for (const [a, b] of this.wires) { deg.set(a, (deg.get(a) ?? 0) + 1); deg.set(b, (deg.get(b) ?? 0) + 1); }
    for (const [id, q] of this.pos) {
      const inside = q.dev.kind !== "res" || this.compact;
      const label = inside ? s("text", { class: "w12-pin-t", x: q.x - q.dir * 12, y: q.y + 5, "text-anchor": q.dir > 0 ? "end" : "start" }, q.name) : null;
      const n = deg.get(id) ?? 0;
      const pg = s("g", { class: `w12-pin${this.sel === id ? " sel" : ""}${n ? " on" : ""}`, "data-pin": id, tabindex: "0", role: "button",
        "aria-pressed": String(this.sel === id), "aria-label": `${q.dev.name}, вывод ${q.name}${n ? `, проводов: ${n}` : ""}${this.sel === id ? ", выбран" : ""}` },
        inside ? s("rect", { class: "w12-hitc", x: q.dir > 0 ? q.x - 130 : q.x - 17, y: q.y - ROW / 2 + 1, width: 147, height: ROW - 2 }) : null,   // подпись тоже нажимается
        s("circle", { class: "w12-hitc", cx: q.x, cy: q.y, r: 17 }),
        s("circle", { class: "w12-dot", cx: q.x, cy: q.y, r: 8 }), label);
      pg.addEventListener("pointerdown", (e) => this.onDown(e as PointerEvent, id));
      pg.addEventListener("keydown", (e) => { const k = (e as KeyboardEvent).key; if (k === "Enter" || k === " ") { e.preventDefault(); this.tap(id); } });
      g.push(pg);
    }
    this.svg.replaceChildren(...g);
    this.renderSide();
  }
  private wireName(w: Wire): string {
    const n = (id: string) => { const q = this.pos.get(id); return q ? `${q.dev.name}:${q.name}` : id; };
    return `${n(w[0])} — ${n(w[1])}`;
  }
  private renderSide(): void {
    this.status.textContent = this.sel ? `Вывод ${this.pos.get(this.sel)?.dev.name}:${this.pos.get(this.sel)?.name} — выбери второй вывод.`
      : `Проводов: ${this.wires.length}. Нажми на вывод, потом на второй.`;
    this.list.replaceChildren(...this.wires.map((w, i) => h("li", { class: `w12-li${this.selWire === i ? " sel" : ""}` },
      h("span", { class: "w12-sw", "data-c": String(i) }), h("span", {}, this.wireName(w)),
      h("button", { type: "button", class: "mk-del", "aria-label": `Удалить провод ${this.wireName(w)}`, title: "Удалить", onclick: () => this.remove(i) }, icon("cross")))));
    this.list.querySelectorAll<HTMLElement>(".w12-sw").forEach((el) => {
      const i = Number(el.dataset.c);
      el.style.setProperty("background", this.color(this.wires[i]!, i));
    });
    this.delBtn.hidden = this.selWire === null;
  }

  // ---------- ввод ----------
  private pinAt(x: number, y: number): string | null {
    const el = document.elementFromPoint(x, y)?.closest("[data-pin]");
    return el?.getAttribute("data-pin") ?? null;
  }
  private svgPoint(e: PointerEvent): { x: number; y: number } {
    const m = this.svg.getScreenCTM();
    if (!m) return { x: 0, y: 0 };
    const pt = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
    return { x: pt.x, y: pt.y };
  }
  private onDown(e: PointerEvent, id: string): void {
    if (e.button !== 0 && e.pointerType === "mouse") return;
    e.preventDefault();
    const p = this.svgPoint(e);
    this.drag = { from: id, x: p.x, y: p.y, sx: e.clientX, sy: e.clientY };
    this.svg.setPointerCapture(e.pointerId);
  }
  private onMove(e: PointerEvent): void {
    if (!this.drag) return;
    const p = this.svgPoint(e);
    this.drag.x = p.x; this.drag.y = p.y;
    this.render();
  }
  private onUp(e: PointerEvent): void {
    if (!this.drag) return;
    const d = this.drag;
    this.drag = null;
    const moved = Math.hypot(e.clientX - d.sx, e.clientY - d.sy) > 8;
    const to = this.pinAt(e.clientX, e.clientY);
    if (moved && to && to !== d.from) { this.sel = null; this.add(d.from, to); return; }
    if (!moved) { this.tap(d.from); return; }
    this.render();
  }
  private tap(id: string): void {
    this.selWire = null;
    if (this.sel === null) { this.sel = id; announce(`Выбран вывод ${this.pos.get(id)?.name}. Выбери второй вывод.`); this.render(); return; }
    if (this.sel === id) { this.sel = null; announce("Выбор снят"); this.render(); return; }
    const a = this.sel;
    this.sel = null;
    this.add(a, id);
  }
  private add(a: string, b: string): void {
    if (a === b) return;
    const key = [a, b].sort().join("|");
    this.verdict = null; this.out.hidden = true;
    if (this.wires.some((w) => [...w].sort().join("|") === key)) { announce("Такой провод уже есть"); this.render(); return; }
    if (this.wires.length >= 80) { announce("Слишком много проводов"); return; }
    this.wires.push([a, b]);
    this.host.log("assign", { data: { wire: [a, b] } });
    announce(`Провод: ${this.wireName([a, b])}`);
    this.render(); this.host.changed();
  }
  private remove(i: number): void {
    const w = this.wires.splice(i, 1)[0];
    if (!w) return;
    this.selWire = null; this.verdict = null; this.out.hidden = true;
    this.host.log("unmark", { data: { wire: w } });
    announce(`Провод удалён: ${this.wireName(w)}`);
    this.render(); this.host.changed();
  }

  // ---------- Engine ----------
  instruction(): string { return "Нажми на вывод, потом на второй — появится провод. Нажми на провод, чтобы выбрать и удалить."; }
  response(): Response | null { return this.wires.length ? { wires: this.wires.map((w) => [w[0], w[1]] as [string, string]) } : null; }
  draft(): Response | null { return this.response(); }
  restore(resp: Response): void {
    const w = (resp as { wires?: unknown }).wires;
    if (Array.isArray(w)) this.wires = w.filter((x): x is Wire => Array.isArray(x) && x.length === 2 && this.pos.has(x[0]) && this.pos.has(x[1]));
    this.render();
  }
  reset(): void { this.wires = []; this.sel = null; this.selWire = null; this.verdict = null; this.out.hidden = true; this.render(); this.host.changed(); }
  feedback(res: AnswerResult): void {
    this.verdict = res.result === "correct" ? "correct" : "wrong";
    const net = res.feedback.info?.net;
    outcome(this.out, res, countHead(res, "цепей"), res.result === "correct" ? null : net ? `Ошибка в цепи «${net}».` : null);
    this.render();
  }
  newAttempt(a: AttemptView): void { this.host.attempt = a; }
  destroy(): void { /* ничего не висит вне host.work */ }
}

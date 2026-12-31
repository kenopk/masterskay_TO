// Движок «Проведи провода» (T29, CONTRACT.md §20): МК, датчики, разъёмы и резисторы рисуются из данных (SVG),
// студент сам проводит каждый провод: нажать вывод → второй вывод (или протянуть мышью / пальцем от вывода к выводу).
// С клавиатуры: выводы — кнопки (Tab, Enter), или список «Соединить A с B». Провод удаляется нажатием на него или крестиком в списке.
// Правка 31.12 (вечер, §28.5): выбранная линия — Delete / Backspace (где бы ни был фокус, кроме полей ввода) или кнопка
// «Удалить линию»; выбранная линия подсвечена на схеме, её выводы и подписи — тоже, строка в списке — выделена (aria-selected).
// Проверка — граф соединений на сервере (в демо — MockApi), верная схема в браузер не приходит.
import type { AnswerResult, AttemptView, PayloadWire, Response, WireDevice } from "../api/types.ts";
import { announce, btn, h, icon, s } from "../ui/dom.ts";
import type { Engine, EngineHost } from "./engines.ts";
import { countHead, outcome } from "./engine12-common.ts";
import { charsIn, wrapLabel } from "../core/labelfit.ts";

const COLW = [240, 160, 240];
const GAPX = 150;
const HEAD = 48, ROW = 34, PADB = 10, GAPY = 26;
/** правка 31.12: подписи не шире колонки — моноширинный 13 px (≈ 0,6 кегля), отступ от вывода 12, от края рамки 8;
 *  длинная — в две строки (перенос по словам), что не влезло — «…», полная подпись в title и aria-label */
const PIN_FONT = 13, PIN_GAP = 12, PIN_PAD = 8, LINE2 = 14;
const SUB_FONT = 12, NAME_FONT = 16;
/** средняя колонка: просвет между левой и правой подписью одного ряда */
const MID_GAP = 24;
const RES_H = 64;
const WIRE_COLORS = ["#2a6fdb", "#2e9e44", "#e07b00", "#7b3fb5", "#0f8b8d", "#9c4a1a", "#c2185b"];

type PinPos = { x: number; y: number; dir: number; dev: WireDevice; name: string; avail: number };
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
    document.addEventListener("keydown", this.onKey);
    host.work.append(h("div", { class: "pin-work" }, h("figure", { class: "pin-figure" },
      h("div", { class: "pin-box w12-box" }, this.svg),
      this.p.note ? h("figcaption", { class: "pin-cap small" }, this.p.note) : null)));
    const opts = () => [h("option", { value: "" }, "— вывод —"), ...[...this.pos.entries()].map(([id, q]) => h("option", { value: id }, `${q.dev.name}: ${q.name}`))];
    this.selA = h("select", { class: "pin-select", "aria-label": "Первый вывод" }, ...opts()) as HTMLSelectElement;
    this.selB = h("select", { class: "pin-select", "aria-label": "Второй вывод" }, ...opts()) as HTMLSelectElement;
    this.delBtn = btn("Удалить линию", { kind: "secondary", icon: "cross", cls: "w12-delsel", title: "Удалить выбранную линию (Delete)",
      onclick: () => { if (this.selWire !== null) this.remove(this.selWire); } }) as HTMLButtonElement;
    this.side.append(this.status, this.delBtn, this.list,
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
    const colw = [COLW[0]!, this.midWidth(cols[1]!), COLW[2]!];
    const heights = cols.map((c, ci) => c.reduce((a, d) => a + this.devH(d, colw[ci]!) + GAPY, -GAPY));
    this.H = Math.max(200, ...heights);
    const xs = [0, colw[0]! + GAPX, colw[0]! + GAPX + colw[1]! + GAPX];
    this.W = xs[2]! + colw[2]!;
    cols.forEach((c, ci) => {
      let y = ci === 1 ? 0 : (this.H - Math.max(0, heights[ci]!)) / 2;   // резисторы — сверху: меньше перекрывают провода
      for (const d of c) {
        const w = colw[ci]!, hgt = this.devH(d, w), x = xs[ci]!;
        this.boxes.push({ dev: d, x, y, w, h: hgt });
        if (d.kind === "res") {
          d.pins.forEach((q, i) => this.pos.set(`${d.id}.${q.id}`, { x: i === 0 ? x : x + w, y: y + hgt / 2 + 6, dir: i === 0 ? -1 : 1, dev: d, name: q.name, avail: 0 }));
        } else if (ci === 1) {
          const half = Math.ceil(d.pins.length / 2);
          d.pins.forEach((q, i) => {
            const left = i < half, k = left ? i : i - half;
            this.pos.set(`${d.id}.${q.id}`, { x: left ? x : x + w, y: y + this.head(d, w) + k * ROW + ROW / 2, dir: left ? -1 : 1, dev: d, name: q.name, avail: w / 2 - PIN_GAP - MID_GAP / 2 });
          });
        } else {
          d.pins.forEach((q, i) => this.pos.set(`${d.id}.${q.id}`, { x: ci === 0 ? x + w : x, y: y + this.head(d, w) + i * ROW + ROW / 2, dir: ci === 0 ? 1 : -1, dev: d, name: q.name, avail: w - PIN_GAP - PIN_PAD }));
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
      const top = this.head(d, w), hgt = top + d.pins.length * ROW + PADB;
      this.boxes.push({ dev: d, x: 0, y, w, h: hgt });
      d.pins.forEach((q, i) => this.pos.set(`${d.id}.${q.id}`, { x: w, y: y + top + i * ROW + ROW / 2, dir: 1, dev: d, name: d.kind === "res" ? `вывод ${q.name}` : q.name, avail: w - PIN_GAP - PIN_PAD }));
      y += hgt + 14;
    }
    this.H = y - 14;
    this.W = w + 170;
  }
  /** правка 31.12: средняя колонка (выводы с двух сторон, подписи делят ширину пополам) расширяется: все подписи в одну строку,
   *  если колонка выходит не шире 360, иначе — пока каждая не уляжется в две строки без «…» (не уже 160) —
   *  «гнездо SATA-питания (15-pin)» больше не налезает на соседнюю подпись */
  private midWidth(mid: WireDevice[]): number {
    const names = mid.filter((d) => d.kind !== "res").flatMap((d) => d.pins.map((q) => q.name.replace(/\s+/g, " ").trim()));
    const base = COLW[1]!, max = 360;
    if (!names.length) return base;
    const width = (n: number) => Math.ceil(2 * ((n + 0.5) * PIN_FONT * 0.6 + PIN_GAP + MID_GAP / 2));
    const one = Math.max(...names.map((t) => t.length));
    if (width(one) <= max) return Math.max(base, width(one));
    let n = charsIn(base / 2 - PIN_GAP - MID_GAP / 2, PIN_FONT);
    while (width(n + 1) <= max && names.some((t) => wrapLabel(t, n).cut)) n++;
    return Math.max(base, width(n));
  }
  private devH(d: WireDevice, w: number): number {
    if (d.kind === "res") return RES_H;
    const rows = (d.col ?? 0) === 1 ? Math.ceil(d.pins.length / 2) : d.pins.length;
    return this.head(d, w) + rows * ROW + PADB;
  }
  /** строки подзаголовка устройства (до двух) — по ширине рамки */
  private subLines(d: WireDevice, w: number): string[] { return d.sub ? wrapLabel(d.sub, charsIn(w - 12, SUB_FONT, 0.58)).lines : []; }
  /** шапка рамки: имя + подзаголовок; двухстрочный подзаголовок опускает выводы на строку */
  private head(d: WireDevice, w: number): number { return HEAD + Math.max(0, this.subLines(d, w).length - 1) * LINE2; }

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
        const full = d.kind === "res" ? `${d.name} · ${d.value ?? ""}` : d.name;
        const name = wrapLabel(full, charsIn(b.w - 16, NAME_FONT, 0.62), 1);
        const sub = d.sub ? wrapLabel(d.sub, charsIn(b.w - 12, SUB_FONT, 0.58)) : null;
        g.push(s("g", { class: `w12-dev w12-${d.kind}` },
          s("rect", { class: "w12-body", x: b.x, y: b.y, width: b.w, height: b.h, rx: 6 }),
          s("text", { class: "w12-name", x: b.x + b.w / 2, y: b.y + 22, "text-anchor": "middle" }, name.cut ? s("title", {}, full) : null, name.lines[0]),
          sub ? s("text", { class: "w12-sub", x: b.x + b.w / 2, y: b.y + 39, "text-anchor": "middle" }, sub.cut ? s("title", {}, d.sub) : null,
            ...sub.lines.map((l, i) => s("tspan", { x: b.x + b.w / 2, dy: i ? LINE2 : 0 }, l))) : null));
      }
    }
    // провода — под выводами, чтобы выводы оставались кликабельными
    let selG: SVGElement | null = null;
    this.wires.forEach((w, i) => {
      const a = this.pos.get(w[0]), b = this.pos.get(w[1]);
      if (!a || !b) return;
      const d = this.path(a, b.x, b.y, b.dir);
      const cls = this.verdict === "correct" ? "w12-wire ok" : `w12-wire${this.selWire === i ? " sel" : this.selWire !== null ? " dim" : ""}`;
      const wg = s("g", { class: `w12-wg${this.selWire === i ? " sel" : ""}`, "data-wire": String(i) },
        s("path", { class: "w12-hit", d }),
        s("path", { class: cls, d, stroke: this.verdict === "correct" ? null : this.color(w, i) }));
      wg.addEventListener("click", (e) => { e.stopPropagation(); this.pickWire(this.selWire === i ? null : i); });
      if (this.selWire === i) selG = wg;
      g.push(wg);
    });
    const top = selG ? g.indexOf(selG) : -1;
    if (top >= 0) g.push(...g.splice(top, 1));   // выбранная линия — поверх остальных проводов
    if (this.drag) {
      const a = this.pos.get(this.drag.from)!;
      g.push(s("path", { class: "w12-rubber", d: this.path(a, this.drag.x, this.drag.y, -a.dir) }));
    }
    const deg = new Map<string, number>();
    for (const [a, b] of this.wires) { deg.set(a, (deg.get(a) ?? 0) + 1); deg.set(b, (deg.get(b) ?? 0) + 1); }
    const ends = new Set(this.selWire !== null && this.wires[this.selWire] ? this.wires[this.selWire] : []);
    for (const [id, q] of this.pos) {
      const inside = q.dev.kind !== "res" || this.compact;
      const label = inside ? this.pinLabel(q) : null;
      const n = deg.get(id) ?? 0;
      const pg = s("g", { class: `w12-pin${this.sel === id ? " sel" : ""}${n ? " on" : ""}${ends.has(id) ? " wsel" : ""}`, "data-pin": id, tabindex: "0", role: "button",
        "aria-pressed": String(this.sel === id), "aria-label": `${q.dev.name}, вывод ${q.name}${n ? `, проводов: ${n}` : ""}${this.sel === id ? ", выбран" : ""}${ends.has(id) ? ", конец выбранной линии" : ""}` },
        ends.has(id) && inside ? s("rect", { class: "w12-wsel-bg", x: q.dir > 0 ? q.x - q.avail - PIN_GAP : q.x + 10, y: q.y - ROW / 2 + 3, width: q.avail + 2, height: ROW - 6, rx: 4 }) : null,
        inside ? s("rect", { class: "w12-hitc", x: q.dir > 0 ? q.x - q.avail - PIN_GAP : q.x - 17, y: q.y - ROW / 2 + 1, width: q.avail + PIN_GAP + 17, height: ROW - 2 }) : null,   // подпись тоже нажимается
        s("title", {}, `${q.dev.name}: ${q.name}`),
        s("circle", { class: "w12-hitc", cx: q.x, cy: q.y, r: 17 }),
        s("circle", { class: "w12-dot", cx: q.x, cy: q.y, r: 8 }), label);
      pg.addEventListener("pointerdown", (e) => this.onDown(e as PointerEvent, id));
      pg.addEventListener("keydown", (e) => { const k = (e as KeyboardEvent).key; if (k === "Enter" || k === " ") { e.preventDefault(); this.tap(id); } });
      g.push(pg);
    }
    this.svg.replaceChildren(...g);
    this.renderSide();
  }
  /** подпись вывода в колонке: одна строка или две (перенос по словам), «…» — если и в две не влезла */
  private pinLabel(q: PinPos): SVGElement {
    const fit = wrapLabel(q.name, charsIn(q.avail, PIN_FONT));
    const x = q.x - q.dir * PIN_GAP;
    const two = fit.lines.length > 1;
    return s("text", { class: `w12-pin-t${two ? " two" : ""}`, x, y: two ? q.y - 2 : q.y + 5, "text-anchor": q.dir > 0 ? "end" : "start", "data-full": fit.cut ? q.name : null },
      ...fit.lines.map((l, i) => s("tspan", { x, dy: i ? LINE2 : 0 }, l)));
  }
  private wireName(w: Wire): string {
    const n = (id: string) => { const q = this.pos.get(id); return q ? `${q.dev.name}:${q.name}` : id; };
    return `${n(w[0])} — ${n(w[1])}`;
  }
  private renderSide(): void {
    const sw = this.selWire !== null ? this.wires[this.selWire] : undefined;
    this.status.textContent = this.sel ? `Вывод ${this.pos.get(this.sel)?.dev.name}:${this.pos.get(this.sel)?.name} — выбери второй вывод.`
      : sw ? `Выбрана линия: ${this.wireName(sw)}. Delete — удалить, Esc — снять выбор.`
      : `Проводов: ${this.wires.length}. Нажми на вывод, потом на второй.`;
    this.list.setAttribute("role", "listbox");
    this.list.replaceChildren(...this.wires.map((w, i) => h("li", { class: `w12-li${this.selWire === i ? " sel" : ""}`, role: "option",
      "aria-selected": String(this.selWire === i), "data-wire": String(i) },
      h("span", { class: "w12-sw", "data-c": String(i) }),
      h("button", { type: "button", class: "w12-pick", "aria-pressed": String(this.selWire === i),
        title: this.selWire === i ? "Снять выбор" : "Выбрать линию (потом Delete — удалить)", onclick: () => this.pickWire(this.selWire === i ? null : i) }, this.wireName(w)),
      h("button", { type: "button", class: "mk-del", "aria-label": `Удалить провод ${this.wireName(w)}`, title: "Удалить", onclick: () => this.remove(i) }, icon("cross")))));
    this.list.querySelector<HTMLElement>(".w12-li.sel")?.scrollIntoView?.({ block: "nearest" });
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
  /** выбрать линию (null — снять выбор): подсветка на схеме, у выводов и в списке; объявление для диктора */
  private pickWire(i: number | null): void {
    this.selWire = i; this.sel = null;
    this.render();
    const w = i !== null ? this.wires[i] : undefined;
    announce(w ? `Выбрана линия ${this.wireName(w)}. Delete — удалить.` : "Выбор линии снят");
  }
  /** Delete / Backspace — удалить выбранную линию, Esc — снять выбор (не в полях ввода и не при открытом окне) */
  private onKey = (e: KeyboardEvent): void => {
    if (!this.svg.isConnected) return;
    const t = e.target instanceof Element ? e.target : null;
    if (t?.closest("input, textarea, select, [contenteditable=''], [contenteditable='true']") || document.querySelector("dialog[open]")) return;
    if ((e.key === "Delete" || e.key === "Backspace") && this.selWire !== null && !e.altKey && !e.ctrlKey && !e.metaKey) {
      e.preventDefault(); this.remove(this.selWire);
    } else if (e.key === "Escape" && (this.sel !== null || this.selWire !== null)) {
      this.sel = null; this.selWire = null; this.render();
    }
  };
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
  instruction(): string { return "Нажми на вывод, потом на второй — появится провод. Нажми на провод (или на строку в списке), чтобы выбрать; Delete — удалить."; }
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
  destroy(): void { document.removeEventListener("keydown", this.onKey); }
}

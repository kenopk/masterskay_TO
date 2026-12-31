// Движок «распиновка» (CONTRACT.md §16): разъём рисуется из данных content/pinouts.json (SVG, вид со стороны контактов,
// защёлка, скосы, места без контакта) — это не фото и не генерация.
//  assign — «Расставь контакты»: подпись перетаскивается на контакт (мышь, перо, палец — Pointer Events),
//           или контакт → подпись кликами, или выбор из списка у каждого контакта (клавиатура, экранный диктор);
//           «кисть» (правка 31.12, «пучки»): подпись нажата без выбранного контакта → каждый тап/Enter по контакту ставит её,
//           Esc или повторное нажатие подписи — снять (core/brush.ts);
//  short  — «Проверка БП скрепкой»: студент выбирает два контакта, игра пишет, что случилось (по данным сервера).
// Проверка — только на сервере (в демо — в MockApi), верная распиновка в браузер не приходит.
import type { AnswerResult, AttemptView, PayloadPinout, PinoutFeedback, PinoutPin, Response } from "../api/types.ts";
import { announce, btn, css, h, icon, s } from "../ui/dom.ts";
import { pinLines } from "../core/text.ts";
import { Brush, brushText } from "../core/brush.ts";
import type { Engine, EngineHost } from "./engines.ts";

const CELL = 76;          // клетка сетки в единицах SVG
const PAD = 26;           // поля корпуса
const LATCH = 22;         // выступ защёлки
// цвета проводов (рекомендации ATX и др.) — атрибут fill SVG, не встроенный стиль (CSP)
const WIRE: Record<string, string> = {
  black: "#1d1d1f", red: "#d0312d", orange: "#f28c28", yellow: "#f2c200", green: "#2e9e44", blue: "#2a6fdb",
  purple: "#7b3fb5", violet: "#7b3fb5", gray: "#8a8d93", grey: "#8a8d93", white: "#f4f4f4", brown: "#7a4a24",
};

export class PinoutEngine implements Engine {
  private host: EngineHost;
  private p: PayloadPinout;
  private svg: SVGSVGElement;
  private assign: Record<string, string> = {};
  private picked: number[] = [];
  private sel: number | null = null;
  private fb: PinoutFeedback | null = null;
  private verdict: "correct" | "wrong" | null = null;
  private side = h("div", { class: "pin-side" });
  private status = h("p", { class: "pin-status", role: "status" });
  private outcome = h("div", { class: "pin-outcome", role: "status", "aria-live": "polite", hidden: true });
  private chips = h("div", { class: "pin-chips", role: "group", "aria-label": "Подписи сигналов — перетащи на контакт; есть лишние" });
  private table = h("div", { class: "pin-table" });
  private ghost: HTMLElement | null = null;
  private brush = new Brush();

  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadPinout;
    const c = this.p.connector;
    const W = c.cols * CELL + PAD * 2, Hh = c.rows * CELL + PAD * 2;
    this.svg = s("svg", { class: "pin-svg", viewBox: `${-LATCH} ${-LATCH} ${W + LATCH * 2} ${Hh + LATCH * 2}`, role: "group",
      "aria-label": `${c.name}. ${c.view}` }) as SVGSVGElement;
    css(this.svg, { minWidth: `${Math.max(420, c.cols * 60)}px` });   // однорядные SATA/USB — крупнее, с прокруткой
    const src = this.p.source;
    const figure = h("figure", { class: "pin-figure" },
      h("p", { class: "pin-name" }, c.name),
      h("div", { class: "pin-box" }, this.svg),
      h("figcaption", { class: "pin-cap small" }, h("span", { class: "pin-view" }, c.view), c.note ? h("span", { class: "muted" }, ` · ${c.note}`) : null),
      h("p", { class: "pin-src small muted" }, "Источник распиновки: ",
        src.url ? h("a", { href: src.url, target: "_blank", rel: "noopener" }, src.title) : h("span", {}, src.title),
        src.note ? ` — ${src.note}` : ""));
    const work = h("div", { class: "pin-work" }, figure);
    host.work.append(work);
    if (this.p.mode === "assign") {
      this.side.append(this.status, this.chips, h("details", { class: "pin-list", open: true },
        h("summary", {}, "Списком (клавиатура)"), this.table), this.outcome,
        btn("Снять подпись с контакта", { kind: "link", onclick: () => this.clearSel() }));
    } else {
      this.side.append(this.status, this.outcome,
        btn("Убрать выбор", { kind: "link", onclick: () => { this.picked = []; this.fb = null; this.verdict = null; this.render(); this.host.changed(); } }));
    }
    host.controls.append(this.side);
    // правка 31.12: сначала контакт не выбран — нажатая подпись станет кистью; Esc снимает кисть, потом выбор контакта
    this.sel = null;
    if (this.p.mode === "assign") for (const el of [work, this.side]) el.addEventListener("keydown", (e) => this.onEsc(e as KeyboardEvent));
    this.render();
  }

  private asked(): PinoutPin[] { return this.p.connector.pins.filter((q) => q.given === undefined); }
  /** номер контакта или его подпись из данных (S1–S4 у 12V-2x6, P1–P15 у SATA) */
  private pinName(q: PinoutPin | number | undefined): string {
    const p = typeof q === "number" ? this.p.connector.pins.find((x) => x.no === q) : q;
    return p ? p.label ?? String(p.no) : String(q ?? "");
  }
  private label(id: string | undefined): string { return this.p.labels?.find((l) => l.id === id)?.text ?? ""; }

  // ---------- рисование разъёма ----------
  private body(): SVGElement {
    const c = this.p.connector;
    const W = c.cols * CELL + PAD * 2, Hh = c.rows * CELL + PAD * 2, k = 26;
    const ch = new Set(c.chamfer);
    const d = [`M${ch.has("tl") ? k : 0} 0`, `H${W - (ch.has("tr") ? k : 0)}`, ch.has("tr") ? `L${W} ${k}` : "", `V${Hh - (ch.has("br") ? k : 0)}`,
      ch.has("br") ? `L${W - k} ${Hh}` : "", `H${ch.has("bl") ? k : 0}`, ch.has("bl") ? `L0 ${Hh - k}` : "", `V${ch.has("tl") ? k : 0}`, "Z"].join(" ");
    const g = s("g", { class: "pin-body" }, s("path", { class: "pin-shell", d }));
    if (c.latch) {   // защёлка — выступ по середине стороны
      const lw = Math.min(W, Hh) * 0.5;
      const r = c.latch === "top" ? { x: W / 2 - lw / 2, y: -LATCH, w: lw, h: LATCH } : c.latch === "bottom" ? { x: W / 2 - lw / 2, y: Hh, w: lw, h: LATCH }
        : c.latch === "left" ? { x: -LATCH, y: Hh / 2 - lw / 2, w: LATCH, h: lw } : { x: W, y: Hh / 2 - lw / 2, w: LATCH, h: lw };
      g.append(s("rect", { class: "pin-latch", x: r.x, y: r.y, width: r.w, height: r.h }),
        s("text", { class: "pin-latch-t", x: r.x + r.w / 2, y: r.y + r.h / 2 + 5, "text-anchor": "middle", "font-size": 12 }, c.latch === "left" || c.latch === "right" ? "" : "защёлка"));
    }
    for (const [r, col] of c.blocked) {
      const x = PAD + col * CELL + 8, y = PAD + r * CELL + 8;
      g.append(s("rect", { class: "pin-blocked", x, y, width: CELL - 16, height: CELL - 16 }), s("title", {}, "место без контакта (ключ)"));
    }
    return g;
  }
  private pinShape(q: PinoutPin, cls: string): SVGElement {
    const x = PAD + q.col * CELL + 6, y = PAD + q.row * CELL + 6, w = CELL - 12;
    if (q.shape === "round") return s("circle", { class: cls, cx: x + w / 2, cy: y + w / 2, r: w / 2 });
    // rounded — «D-образный» контакт (как в ATX): скруглён со стороны защёлки или снизу
    if (q.shape === "rounded") {
      const rr = w * 0.38, top = this.p.connector.latch !== "bottom";
      const d = top ? `M${x} ${y + w}V${y + rr}Q${x} ${y} ${x + rr} ${y}H${x + w - rr}Q${x + w} ${y} ${x + w} ${y + rr}V${y + w}Z`
        : `M${x} ${y}H${x + w}V${y + w - rr}Q${x + w} ${y + w} ${x + w - rr} ${y + w}H${x + rr}Q${x} ${y + w} ${x} ${y + w - rr}Z`;
      return s("path", { class: cls, d });
    }
    return s("rect", { class: cls, x, y, width: w, height: w });
  }
  private inHint(q: PinoutPin): boolean {
    const f = this.fb;
    if (f?.row !== q.row) return false;
    return !f.span || (q.col >= f.span[0] && q.col <= f.span[1]);
  }
  private render(): void {
    // правка 31.12: перерисовка пересоздаёт контакты и подписи — фокус клавиатуры возвращаем на тот же контакт/подпись
    // (иначе после Enter кистью фокус уходил в начало страницы, и Esc не доходил до движка)
    const act = typeof document !== "undefined" ? (document.activeElement as Element | null | undefined) : null;
    const fPin = act?.getAttribute?.("data-pin") ?? null, fChip = act?.classList?.contains("pin-chip") ? act.getAttribute("data-id") : null;
    this.renderInner();
    const back = fPin != null ? this.svg.querySelector(`[data-pin="${fPin}"]`) : fChip != null ? this.chips.querySelector(`[data-id="${fChip}"]`) : null;
    (back as HTMLElement | SVGElement | null)?.focus?.({ preventScroll: true });
  }
  private renderInner(): void {
    const c = this.p.connector;
    const g: SVGElement[] = [this.body()];
    const hintRow = this.verdict === "wrong" ? this.fb?.row : undefined;   // 2-я ступень ТАКТ: ряд первой ошибки
    for (const q of c.pins) {
      const x = PAD + q.col * CELL, y = PAD + q.row * CELL;
      const asked = q.given === undefined;
      const val = this.assign[String(q.no)];
      let st = "idle";
      if (this.p.mode === "short") {
        if (this.picked.includes(q.no)) st = this.verdict === "correct" ? "ok" : this.fb?.result === "short" ? "bad" : "picked";
      } else if (!asked) st = "given";
      else if (this.verdict === "correct") st = "ok";
      else if (this.sel === q.no) st = "sel";
      else if (val) st = "set";
      const text = this.p.mode === "assign" ? (asked ? (val ? this.label(val) : "?") : q.given ?? "") : "";
      const name = this.pinName(q);
      const aria = this.p.mode === "short" ? `Контакт ${name}${q.color ? `, провод ${q.color}` : ""}${this.picked.includes(q.no) ? ", выбран" : ""}`
        : `Контакт ${name}: ${asked ? (val ? this.label(val) : "не подписан") : `${q.given} (дан)`}`;
      const interactive = this.p.mode === "short" || asked;
      const kids: SVGElement[] = [];
      if (q.color) kids.push(s("rect", { class: "pin-wire", x: x + 10, y: y + CELL - 16, width: CELL - 20, height: 9, fill: WIRE[q.color] ?? q.color }));
      kids.push(this.pinShape(q, `pin-c pin-${st}`));
      kids.push(s("text", { class: "pin-no", x: x + 12, y: y + 22, "font-size": 13 }, name));
      if (text) {   // правка 30.12: без обрезки «…» — главное до скобок, перенос до 3 строк (SATA, USB 3, HD Audio)
        const { lines, size } = text === "?" ? { lines: ["?"], size: 11 } : pinLines(text);
        const lh = size + 1, y0 = y + CELL / 2 + 9 - ((lines.length - 1) * lh) / 2;
        kids.push(s("text", { class: `pin-t ${asked ? "" : "pin-t-given"}`, x: x + CELL / 2, y: y0, "text-anchor": "middle", "font-size": size },
          ...lines.map((ln, i) => s("tspan", { x: x + CELL / 2, dy: i ? lh : 0 }, ln))));
        if (lines.join(" ") !== text) kids.push(s("title", {}, text));
      }
      const pg = s("g", { class: `pin ${interactive ? "pin-act" : ""}`, "data-pin": String(q.no), ...(interactive ? { tabindex: "0", role: "button", "aria-label": aria, "aria-pressed": String(this.picked.includes(q.no) || this.sel === q.no) } : { "aria-label": aria }) }, ...kids);
      if (interactive) {
        pg.addEventListener("click", () => this.tapPin(q.no));
        pg.addEventListener("keydown", (e) => { if ((e as KeyboardEvent).key === "Enter" || (e as KeyboardEvent).key === " ") { e.preventDefault(); this.tapPin(q.no); } });
      }
      g.push(pg);
    }
    if (hintRow != null) {
      // ряд с первой ошибкой; у однорядного разъёма — его половина (span: столбцы c0..c1)
      const y = PAD + hintRow * CELL + 2, [c0, c1] = this.fb?.span ?? [0, c.cols - 1];
      g.push(s("rect", { class: "pin-rowhint", x: PAD + c0 * CELL - 6, y, width: (c1 - c0 + 1) * CELL + 12, height: CELL - 4 }),
        s("text", { class: "pin-rowhint-t", x: PAD + c0 * CELL, y: y - 4, "font-size": 12 }, "здесь есть ошибка"));
    }
    if (this.p.mode === "short" && this.picked.length === 2) g.push(this.clip());
    this.svg.replaceChildren(...g);
    this.svg.classList.toggle("pin-brushing", this.brush.id !== null);
    this.renderSide();
  }
  /** «Скрепка» между двумя выбранными контактами. */
  private clip(): SVGElement {
    const c = this.p.connector;
    const ctr = (no: number) => { const q = c.pins.find((x) => x.no === no)!; return [PAD + q.col * CELL + CELL / 2, PAD + q.row * CELL + CELL / 2] as const; };
    const [a, b] = [ctr(this.picked[0]!), ctr(this.picked[1]!)];
    const lift = Math.min(CELL * 1.1, Math.max(CELL * 0.6, Math.hypot(b[0] - a[0], b[1] - a[1]) * 0.18));
    const mx = (a[0] + b[0]) / 2, my = Math.min(a[1], b[1]) - lift;
    const cls = this.verdict === "correct" ? "clip-ok" : this.fb?.result === "short" ? "clip-bad" : "";
    return s("g", { class: `pin-clip ${cls}`, "aria-hidden": "true" },
      s("path", { class: "clip-halo", d: `M${a[0]} ${a[1]}Q${mx} ${my} ${b[0]} ${b[1]}` }),
      s("path", { class: "clip-wire", d: `M${a[0]} ${a[1]}Q${mx} ${my} ${b[0]} ${b[1]}` }));
  }
  private renderSide(): void {
    if (this.p.mode === "short") {
      this.status.textContent = this.picked.length === 0 ? "Нажми на два контакта, которые замкнёшь скрепкой."
        : this.picked.length === 1 ? `Контакт ${this.pinName(this.picked[0])} — выбери второй.` : `Замкнуть контакты ${this.pinName(this.picked[0])} и ${this.pinName(this.picked[1])}. Нажми «Проверить».`;
    } else {
      const n = this.asked().length, done = this.asked().filter((q) => this.assign[String(q.no)]).length;
      this.status.textContent = `Подписано ${done} из ${n}` + (this.brush.id !== null ? ` · ${brushText.status(this.label(this.brush.id))} — нажимай контакты`
        : this.sel != null ? ` · выбран контакт ${this.pinName(this.sel)}` : " · нажми контакт или подпись (подпись без контакта — кисть)");
      const used = (id: string) => Object.values(this.assign).filter((x) => x === id).length;
      this.chips.replaceChildren(...(this.p.labels ?? []).map((l) => {
        const on = this.brush.id === l.id;
        const b = h("button", { type: "button", class: `pin-chip ${used(l.id) ? "used" : ""} ${on ? "brush" : ""}`, "data-id": l.id, "aria-pressed": String(on),
          title: on ? "Кисть: нажимай контакты. Нажми ещё раз или Esc — снять кисть" : "Перетащи на контакт; нажми — подписать выбранный контакт, а без выбранного — взять кистью" },
          h("span", {}, l.text), used(l.id) ? h("span", { class: "mono cnt" }, used(l.id) > 1 ? `×${used(l.id)}` : "✓") : null);
        this.bindDrag(b, l.id);
        return b;
      }));
      this.table.replaceChildren(...this.asked().map((q) => {
        const id = `pin-${this.host.attempt.id}-${q.no}`;
        const sel = h("select", { id, class: "pin-select", onchange: () => { this.put(q.no, sel.value || null); } },
          h("option", { value: "" }, "— выбери —"), ...(this.p.labels ?? []).map((l) => h("option", { value: l.id, selected: this.assign[String(q.no)] === l.id }, l.text))) as HTMLSelectElement;
        return h("div", { class: `pin-row ${this.verdict === "wrong" && this.inHint(q) ? "hint" : ""}` }, h("label", { for: id, class: "mono" }, `Контакт ${this.pinName(q)}`), sel);
      }));
    }
  }

  // ---------- ввод ----------
  private tapPin(no: number): void {
    if (this.p.mode === "short") {
      const i = this.picked.indexOf(no);
      if (i >= 0) this.picked.splice(i, 1);
      else { this.picked.push(no); if (this.picked.length > 2) this.picked.shift(); }
      this.fb = null; this.verdict = null; this.outcome.hidden = true;
      this.host.log("select", { data: { pin: no, picked: [...this.picked] } });
      announce(this.picked.length === 2 ? `Выбраны контакты ${this.picked[0]} и ${this.picked[1]}` : `Контакт ${no}${i >= 0 ? " снят" : " выбран"}`);
      this.render(); this.host.changed();
      return;
    }
    const b = this.brush.tap(this.assign[String(no)]);
    if (b) { this.put(no, b.label); return; }   // кисть: тап ставит подпись (по той же подписи — снимает)
    if (this.sel === no) {   // повторный тап по выбранному — выбор снят (дальше подпись станет кистью)
      this.sel = null;
      announce(`Контакт ${this.pinName(no)}: выбор снят`);
      this.render();
      return;
    }
    this.sel = no;
    this.host.log("select", { data: { pin: no } });
    announce(`Контакт ${no}${this.assign[String(no)] ? `: ${this.label(this.assign[String(no)])}` : ", не подписан"}. Выбери подпись.`);
    this.render();
  }
  /** Нажата подпись (тап, клик, Enter): подписать выбранный контакт или взять/снять кисть. */
  private chipPress(id: string): void {
    const a = this.brush.chip(id, this.sel != null);
    if (a === "put") { this.put(this.sel!, id); return; }
    if (a === "brush_on") { this.sel = null; announce(brushText.on(this.label(id), "контакты")); }
    else announce(brushText.off);
    this.host.log("select", { data: { brush: this.brush.id } });
    this.render();
  }
  private onEsc(e: KeyboardEvent): void {
    if (e.key !== "Escape") return;
    if (this.brush.escape()) announce(brushText.off);
    else if (this.sel != null) { this.sel = null; announce("Контакт не выбран"); }
    else return;
    e.preventDefault(); e.stopPropagation();
    this.host.log("select", { data: { brush: null } });
    this.render();
  }
  private put(no: number, id: string | null): void {
    if (id) this.assign[String(no)] = id; else delete this.assign[String(no)];
    this.fb = null; this.verdict = null; this.outcome.hidden = true;
    this.host.log("assign", { data: { pin: no, label: id } });
    announce(id ? `Контакт ${no} — ${this.label(id)}` : `С контакта ${no} подпись снята`);
    if (id && this.sel === no) this.sel = this.asked().find((q) => !this.assign[String(q.no)])?.no ?? this.sel;
    this.render(); this.host.changed();
  }
  private clearSel(): void { if (this.sel != null && this.assign[String(this.sel)]) this.put(this.sel, null); }
  /** Перетаскивание подписи на контакт: Pointer Events (мышь, перо, палец); короткое нажатие — подписать выбранный контакт. */
  private bindDrag(b: HTMLElement, id: string): void {
    let start: { x: number; y: number } | null = null, dragging = false;
    b.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 && e.pointerType === "mouse") return;
      start = { x: e.clientX, y: e.clientY }; dragging = false;
      b.setPointerCapture(e.pointerId);
    });
    b.addEventListener("pointermove", (e) => {
      if (!start) return;
      if (!dragging && Math.hypot(e.clientX - start.x, e.clientY - start.y) > 6) {
        dragging = true;
        this.ghost = h("div", { class: "pin-ghost", "aria-hidden": "true" }, this.label(id));
        document.body.append(this.ghost);
      }
      if (dragging && this.ghost) {
        css(this.ghost, { transform: `translate(${e.clientX + 10}px, ${e.clientY + 10}px)` });
        this.hover(e.clientX, e.clientY);
      }
    });
    const end = (e: PointerEvent) => {
      if (!start) return;
      const was = dragging; start = null; dragging = false;
      this.ghost?.remove(); this.ghost = null; this.hover(-1, -1);
      if (e.type === "pointercancel") return;
      if (was) {
        const no = this.pinAt(e.clientX, e.clientY);
        if (no != null) { this.sel = no; this.put(no, id); } else announce("Отпусти подпись на контакт разъёма");
      } else this.chipPress(id);
    };
    b.addEventListener("pointerup", end);
    b.addEventListener("pointercancel", end);
    // клавиатура (Enter/Пробел) и экранный диктор нажимают кнопку «кликом» без указателя (detail = 0) — тот же chipPress;
    // клик мышью/пальцем уже обработан в pointerup (detail ≥ 1)
    b.addEventListener("click", (e) => { e.preventDefault(); if ((e as MouseEvent).detail === 0) this.chipPress(id); });
  }
  private pinAt(x: number, y: number): number | null {
    const el = document.elementFromPoint(x, y)?.closest("[data-pin]");
    const no = el ? Number(el.getAttribute("data-pin")) : NaN;
    return Number.isFinite(no) && this.asked().some((q) => q.no === no) ? no : null;
  }
  private hover(x: number, y: number): void {
    const no = x < 0 ? null : this.pinAt(x, y);
    this.svg.querySelectorAll(".pin.drop").forEach((n) => n.classList.remove("drop"));
    if (no != null) this.svg.querySelector(`[data-pin="${no}"]`)?.classList.add("drop");
  }

  // ---------- Engine ----------
  instruction(): string {
    return this.p.mode === "short" ? "Выбери два контакта, которые замкнёшь скрепкой, и нажми «Проверить»."
      : "Перетащи подпись на контакт (или выбери контакт, потом подпись). Нажми подпись без выбранного контакта — это кисть: ставь её на все контакты этой линии. Есть лишние подписи.";
  }
  response(): Response | null {
    if (this.p.mode === "short") return this.picked.length === 2 ? { pins: [...this.picked] } : null;
    return Object.keys(this.assign).length ? { assign: { ...this.assign } } : null;
  }
  draft(): Response | null {
    if (this.p.mode === "short") return this.picked.length ? { pins: [...this.picked] } : null;
    return this.response();
  }
  restore(resp: Response): void {
    const r = resp as { pins?: number[]; assign?: Record<string, string> };
    const nos = new Set(this.p.connector.pins.map((q) => q.no));
    if (Array.isArray(r.pins)) this.picked = r.pins.filter((x) => nos.has(x)).slice(0, 2);
    if (r.assign && typeof r.assign === "object") {
      const ids = new Set((this.p.labels ?? []).map((l) => l.id));
      this.assign = Object.fromEntries(Object.entries(r.assign).filter(([k, v]) => ids.has(v) && this.asked().some((q) => String(q.no) === k)));
    }
    this.render();
  }
  reset(): void { this.assign = {}; this.picked = []; this.fb = null; this.verdict = null; this.outcome.hidden = true; this.sel = null; this.brush.escape(); this.render(); this.host.changed(); }
  feedback(res: AnswerResult): void {
    this.fb = res.feedback.pinout ?? null;
    this.verdict = res.result === "correct" ? "correct" : "wrong";
    const f = this.fb;
    if (this.p.mode === "short" && f?.result) {
      const head = f.result === "start" ? "БП запустился" : f.result === "short" ? "Короткое замыкание!" : "Ничего не произошло";
      this.outcome.className = `pin-outcome out-${f.result}`;
      this.outcome.replaceChildren(h("p", { class: "out-h" }, icon(f.result === "start" ? "check" : f.result === "short" ? "flag" : "cross"), h("strong", {}, head)),
        ...(f.text ? [h("p", { class: "small" }, f.text)] : []));
      this.outcome.hidden = false;
    } else if (f && f.total != null) {
      this.outcome.className = `pin-outcome ${res.result === "correct" ? "out-start" : "out-nothing"}`;
      this.outcome.replaceChildren(h("p", { class: "out-h" }, icon(res.result === "correct" ? "check" : "cross"),
        h("strong", {}, res.result === "correct" ? `Верно ${f.right} из ${f.total}` : `Неверно ${(f.total ?? 0) - (f.right ?? 0)} из ${f.total}`)),
        ...(res.result !== "correct" && f.row != null ? [h("p", { class: "small" }, f.span
          ? `Ошибка есть в ${f.span[0] === 0 ? "левой" : "правой"} половине разъёма — она обведена.`
          : `Ошибка есть в ${f.row + 1}-м ряду сверху — он обведён.`)] : []));
      this.outcome.hidden = false;
    }
    this.render();
    // итог под кнопкой «Проверить» не должен прятаться за липким низом панели
    if (!this.outcome.hidden) requestAnimationFrame(() => this.outcome.scrollIntoView({ block: "nearest" }));
  }
  newAttempt(a: AttemptView): void { this.host.attempt = a; }
  destroy(): void { this.ghost?.remove(); }
}

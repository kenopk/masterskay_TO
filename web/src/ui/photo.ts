// Фото-сцена заданий «найди / отметь все / разметь / осмотри»: реальное фото + SVG-слой поверх.
// Pointer Events (мышь, перо, палец одним API — https://developer.mozilla.org/en-US/docs/Web/API/Pointer_events):
// клик/тап — отметка, перетаскивание — панорама при зуме, два пальца — масштаб, колесо — масштаб у курсора.
// Зум 100–400 % (100 % = «вписать»), «На весь экран» (Fullscreen API) с запасным вариантом (фиксированный слой).
// Инструменты — компактная группа значков поверх фото справа внизу (spec п. 5); координатной сетки нет (spec п. 0.7).
// Клавиатура: стрелки — прицел, Enter/пробел — отметить, +/− — масштаб, 0 — вписать.
// Обводки — «сэндвич»: чёрный ореол 0.85 + цвет 3 px + белая жилка 1 px (design/color/palette.md). Фото без фильтров.
import type { PhotoView } from "../api/types.ts";
import { pointInPoly } from "../core/check.ts";
import { btn, h, icon, s, css, announce } from "./dom.ts";
import { creditLine } from "./poster.ts";

/** verdict info — нейтральная отметка (стенд: «Здесь ошибки нет»); tag — свой ярлык вместо «N · верно»; noNum — без номера */
export type Mark = { x: number; y: number; verdict?: "hit" | "miss" | "info"; zoneName?: string; tag?: string; noNum?: boolean };
/** pin — «подпиши»: булавка с меткой (буква A, B, C… — core/labelfit.ts pinMarker, не номер контакта) в центре зоны вместо обводки */
export type Poly = { id: string; poly: [number, number][]; state: "idle" | "selected" | "assigned" | "target" | "wrong" | "correct"; label?: string; dashed?: boolean; pin?: string };
export type Pt = { id: string; x: number; y: number; label: string; state: "idle" | "done" | "bad" };
export type StageOpts = {
  photo: PhotoView; caption?: string; title?: string;
  onTap?: (x: number, y: number, how: "pointer" | "keyboard") => void;
  onZoom?: (z: number) => void;
  maxZoom?: number; keyboardHelp?: string; showCredit?: boolean;
};

/** Центр зоны: середина рамки (как ярлык подписи). */
export function centroid(poly: [number, number][]): [number, number] {
  const xs = poly.map((q) => q[0]), ys = poly.map((q) => q[1]);
  return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
}

/** Место на фото словами (для экранного диктора), без координатных клеток. */
export function placeOf(x: number, y: number): string {
  const hz = x < 0.34 ? "слева" : x > 0.66 ? "справа" : "по центру";
  const vt = y < 0.34 ? "сверху" : y > 0.66 ? "снизу" : "посередине";
  return `${vt}, ${hz}`;
}

export class PhotoStage {
  readonly el: HTMLElement;
  readonly viewport: HTMLElement;
  private layer: HTMLElement;
  private img: HTMLImageElement;
  private svg: SVGSVGElement;
  private zoomOut: HTMLElement;
  private fsBtn: HTMLButtonElement;
  private o: StageOpts;
  private W: number;
  private H: number;
  // раскладка
  private vw = 0; private vh = 0; private bw = 0; private bh = 0;
  z = 1; private tx = 0; private ty = 0;
  // содержимое слоя
  marks: Mark[] = [];
  polys: Poly[] = [];
  points: Pt[] = [];
  focus: { x: number; y: number; w: number; h: number } | null = null;
  private cursor = { x: 0.5, y: 0.5, show: false };
  private raf = 0;
  private ro: ResizeObserver | null = null;

  constructor(o: StageOpts) {
    this.o = o;
    this.W = o.photo.width; this.H = o.photo.height;
    this.img = h("img", { src: o.photo.src, alt: "", draggable: "false", class: "stage-img", width: this.W, height: this.H }) as HTMLImageElement;
    this.svg = s("svg", { class: "stage-svg", viewBox: `0 0 ${this.W} ${this.H}`, "aria-hidden": "true", preserveAspectRatio: "none" }) as SVGSVGElement;
    this.layer = h("div", { class: "stage-layer" }, this.img, this.svg);
    const help = o.keyboardHelp ?? "Стрелки — прицел, Enter или пробел — отметить, плюс и минус — масштаб, 0 — вписать.";
    this.viewport = h("div", { class: "stage-vp", tabindex: "0", role: "application",
      "aria-label": `${o.title ?? "Фото"}: ${o.photo.caption}. ${help}`, "aria-roledescription": "фото с отметками" }, this.layer);
    this.zoomOut = h("output", { class: "sr-only", "aria-live": "polite" }, "масштаб 100 %");
    const tool = (label: string, ic: string, on: () => void) => h("button", { type: "button", class: "ph-tool", "aria-label": label, title: label, onclick: on }, icon(ic as never));
    this.fsBtn = tool("На весь экран", "full", () => void this.toggleFullscreen()) as HTMLButtonElement;
    const tools = h("div", { class: "ph-tools", role: "group", "aria-label": "Масштаб фото" },
      tool("Уменьшить", "minus", () => this.zoomBy(1 / 1.5)), tool("Увеличить", "plus", () => this.zoomBy(1.5)),
      tool("Вписать", "fit", () => this.fit()), this.fsBtn, this.zoomOut);
    const body = h("div", { class: "stage-body" }, this.viewport, tools);
    this.el = h("div", { class: "stage" }, body, o.showCredit === false ? null : creditLine(o.photo.credit, o.photo.caption));
    void btn;
    this.bind();
  }

  mount(): void {
    this.ro = new ResizeObserver(() => this.layout());
    this.ro.observe(this.viewport);
    if (!this.img.complete) this.img.addEventListener("load", () => this.layout(), { once: true });
    this.layout();
  }
  destroy(): void { this.ro?.disconnect(); cancelAnimationFrame(this.raf); }

  // ---------- геометрия ----------
  private layout(): void {
    const r = this.viewport.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const prevZ = this.z;
    const cx = this.vw ? (this.vw / 2 - this.tx) / (this.bw * this.z) : 0.5;
    const cy = this.vh ? (this.vh / 2 - this.ty) / (this.bh * this.z) : 0.5;
    this.vw = r.width; this.vh = r.height;
    const fit = Math.min(this.vw / this.W, this.vh / this.H);
    this.bw = this.W * fit; this.bh = this.H * fit;
    css(this.layer, { width: `${this.bw}px`, height: `${this.bh}px` });
    this.z = prevZ;
    this.tx = this.vw / 2 - cx * this.bw * this.z;
    this.ty = this.vh / 2 - cy * this.bh * this.z;
    this.apply();
  }
  private clamp(): void {
    const w = this.bw * this.z, hh = this.bh * this.z;
    this.tx = w <= this.vw ? (this.vw - w) / 2 : Math.min(0, Math.max(this.vw - w, this.tx));
    this.ty = hh <= this.vh ? (this.vh - hh) / 2 : Math.min(0, Math.max(this.vh - hh, this.ty));
  }
  private apply(): void {
    this.clamp();
    css(this.layer, { transform: `translate(${this.tx}px, ${this.ty}px) scale(${this.z})` });
    this.zoomOut.textContent = `масштаб ${Math.round(this.z * 100)} %`;
    this.viewport.classList.toggle("zoomed", this.z > 1.01);
    this.draw();
  }
  zoomAt(z2: number, px = this.vw / 2, py = this.vh / 2): void {
    const max = this.o.maxZoom ?? 4;
    z2 = Math.min(max, Math.max(1, z2));
    this.tx = px - ((px - this.tx) * z2) / this.z;
    this.ty = py - ((py - this.ty) * z2) / this.z;
    this.z = z2;
    this.apply();
    this.o.onZoom?.(this.z);
  }
  zoomBy(f: number): void { this.zoomAt(this.z * f); }
  fit(): void { this.z = 1; this.apply(); this.o.onZoom?.(1); }
  /** Показать область (доли кадра) крупно — для «зоны поиска». */
  zoomTo(r: { x: number; y: number; w: number; h: number }): void {
    const z = Math.min(this.o.maxZoom ?? 4, Math.max(1, Math.min(this.vw / (r.w * this.bw), this.vh / (r.h * this.bh)) * 0.9));
    this.z = z;
    this.tx = this.vw / 2 - (r.x + r.w / 2) * this.bw * z;
    this.ty = this.vh / 2 - (r.y + r.h / 2) * this.bh * z;
    this.apply();
  }
  /** Доли кадра под точкой экрана (перетаскивание подписи на фото). */
  fracAt(clientX: number, clientY: number): { x: number; y: number } { return this.toFrac(clientX, clientY); }
  private toFrac(clientX: number, clientY: number): { x: number; y: number } {
    const r = this.viewport.getBoundingClientRect();
    return { x: (clientX - r.left - this.tx) / (this.bw * this.z), y: (clientY - r.top - this.ty) / (this.bh * this.z) };
  }

  // ---------- ввод ----------
  private bind(): void {
    const vp = this.viewport;
    const ptrs = new Map<number, { x: number; y: number; sx: number; sy: number }>();
    let moved = false, pinch: { d: number; z: number } | null = null;
    vp.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 && e.pointerType === "mouse") return;
      vp.setPointerCapture(e.pointerId);
      ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY });
      if (ptrs.size === 1) moved = false;
      if (ptrs.size === 2) {
        const [a, b] = [...ptrs.values()];
        pinch = { d: Math.hypot(a!.x - b!.x, a!.y - b!.y), z: this.z };
        moved = true;
      }
      this.cursor.show = false;
    });
    vp.addEventListener("pointermove", (e) => {
      const p = ptrs.get(e.pointerId);
      if (!p) return;
      const dx = e.clientX - p.x, dy = e.clientY - p.y;
      p.x = e.clientX; p.y = e.clientY;
      if (ptrs.size === 2 && pinch) {
        const [a, b] = [...ptrs.values()];
        const d = Math.hypot(a!.x - b!.x, a!.y - b!.y);
        const r = vp.getBoundingClientRect();
        this.zoomAt(pinch.z * (d / pinch.d), (a!.x + b!.x) / 2 - r.left, (a!.y + b!.y) / 2 - r.top);
        return;
      }
      if (Math.hypot(e.clientX - p.sx, e.clientY - p.sy) > 6) moved = true;
      if (moved && this.z > 1.01) { this.tx += dx; this.ty += dy; this.schedule(); vp.classList.add("panning"); }
    });
    const up = (e: PointerEvent) => {
      const p = ptrs.get(e.pointerId);
      ptrs.delete(e.pointerId);
      vp.classList.remove("panning");
      if (ptrs.size < 2) pinch = null;
      if (!p || moved || ptrs.size) return;
      if (e.type === "pointercancel") return;
      const f = this.toFrac(e.clientX, e.clientY);
      if (f.x < 0 || f.y < 0 || f.x > 1 || f.y > 1) return;
      this.o.onTap?.(f.x, f.y, "pointer");
    };
    vp.addEventListener("pointerup", up);
    vp.addEventListener("pointercancel", up);
    vp.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = vp.getBoundingClientRect();
      this.zoomAt(this.z * Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
    }, { passive: false });
    vp.addEventListener("keydown", (e) => {
      const step = e.shiftKey ? 1 / 12 : 1 / 48;
      const mv = (dx: number, dy: number) => {
        this.cursor.show = true;
        this.cursor.x = Math.min(0.999, Math.max(0, this.cursor.x + dx));
        this.cursor.y = Math.min(0.999, Math.max(0, this.cursor.y + dy));
        this.keepVisible();
        this.draw();
        announce(`Прицел ${placeOf(this.cursor.x, this.cursor.y)}`);
      };
      switch (e.key) {
        case "ArrowLeft": mv(-step, 0); break;
        case "ArrowRight": mv(step, 0); break;
        case "ArrowUp": mv(0, -step); break;
        case "ArrowDown": mv(0, step); break;
        case "Enter": case " ":
          if (!this.cursor.show) { this.cursor.show = true; this.draw(); announce(`Прицел ${placeOf(this.cursor.x, this.cursor.y)}. Стрелки двигают, Enter отмечает.`); break; }
          this.o.onTap?.(this.cursor.x, this.cursor.y, "keyboard"); break;
        case "+": case "=": this.zoomBy(1.5); break;
        case "-": case "_": this.zoomBy(1 / 1.5); break;
        case "0": this.fit(); break;
        case "Escape": if (this.el.classList.contains("pseudo-fs")) this.toggleFullscreen(); return;
        default: return;
      }
      e.preventDefault();
    });
    vp.addEventListener("blur", () => { this.cursor.show = false; this.draw(); });
    document.addEventListener("fullscreenchange", () => {
      const on = document.fullscreenElement === this.el;
      this.el.classList.toggle("is-fs", on);
      this.setFsLabel(on || this.el.classList.contains("pseudo-fs"));
      requestAnimationFrame(() => this.layout());
    });
  }
  private keepVisible(): void {
    if (this.z <= 1.01) return;
    const x = this.tx + this.cursor.x * this.bw * this.z, y = this.ty + this.cursor.y * this.bh * this.z;
    if (x < 30) this.tx += 30 - x; if (x > this.vw - 30) this.tx -= x - (this.vw - 30);
    if (y < 30) this.ty += 30 - y; if (y > this.vh - 30) this.ty -= y - (this.vh - 30);
    this.apply();
  }
  private schedule(): void {
    if (this.raf) return;
    this.raf = requestAnimationFrame(() => { this.raf = 0; this.apply(); });
  }
  private setFsLabel(on: boolean) {
    const t = on ? "Свернуть" : "На весь экран";
    this.fsBtn.setAttribute("aria-label", t); this.fsBtn.title = t;
    this.fsBtn.querySelector("svg")?.replaceWith(icon(on ? "exitfull" : "full"));
  }
  async toggleFullscreen(): Promise<void> {
    if (document.fullscreenElement === this.el) { await document.exitFullscreen().catch(() => undefined); return; }
    if (this.el.classList.contains("pseudo-fs")) {
      this.el.classList.remove("pseudo-fs"); document.documentElement.classList.remove("has-pseudo-fs");
      this.setFsLabel(false); requestAnimationFrame(() => this.layout()); return;
    }
    try {
      if (!this.el.requestFullscreen || !document.fullscreenEnabled) throw new Error("нет Fullscreen API");
      await this.el.requestFullscreen();
    } catch {
      // запасной вариант (iPhone, iframe без allowfullscreen): слой на всё окно, Esc/«Свернуть» — выход
      this.el.classList.add("pseudo-fs"); document.documentElement.classList.add("has-pseudo-fs");
      this.setFsLabel(true); this.viewport.focus(); requestAnimationFrame(() => this.layout());
    }
  }

  // ---------- рисование ----------
  /** «Сэндвич»: три обводки одной формы. k — пикселей снимка на 1 px экрана. */
  private sandwich(make: (cls: string, w: number) => SVGElement, colorCls: string, k: number, dashed = false): SVGElement[] {
    const halo = make("ov-halo", 7 * k), col = make(`ov-col ${colorCls}`, 3 * k), inner = make("ov-inner", 1 * k);
    if (dashed) { col.setAttribute("stroke-dasharray", `${8 * k} ${4 * k}`); inner.setAttribute("stroke-dasharray", `${8 * k} ${4 * k}`); halo.setAttribute("stroke-dasharray", `${8 * k} ${4 * k}`); }
    return [halo, col, inner];
  }
  draw(): void {
    const k = this.bw ? this.W / (this.bw * this.z) : 1;
    const g: SVGElement[] = [];
    const W = this.W, H = this.H;
    const pts = (p: [number, number][]) => p.map(([x, y]) => `${(x * W).toFixed(1)},${(y * H).toFixed(1)}`).join(" ");
    // затемнение вне зоны поиска (80 %), рамка зоны
    if (this.focus) {
      const f = this.focus;
      const fx = f.x * W, fy = f.y * H, fw = f.w * W, fh = f.h * H;
      g.push(s("path", { class: "ov-dim", "fill-rule": "evenodd", d: `M0 0H${W}V${H}H0Z M${fx} ${fy}h${fw}v${fh}h${-fw}Z` }));
      g.push(...this.sandwich((cls, w) => s("rect", { class: cls, x: fx, y: fy, width: fw, height: fh, fill: "none", "stroke-width": w }), "c-hint", k, true));
      g.push(this.tag(fx, fy - 4 * k, "зона поиска", k, "c-hint", "above"));
    }
    for (const p of this.polys) {
      const cls = { idle: "c-zone", selected: "c-selected", assigned: "c-zone", target: "c-correct", wrong: "c-wrong", correct: "c-correct" }[p.state];
      if (p.pin != null) {   // «подпиши»: булавка с буквой-меткой, подпись справа
        const c = centroid(p.poly);
        const cx = c[0] * W, cy = c[1] * H, r = 13 * k;
        g.push(s("circle", { class: `ov-pin ${cls}`, cx, cy, r }));
        g.push(...this.sandwich((cc, w) => s("circle", { class: cc, cx, cy, r, fill: "none", "stroke-width": w }), cls, k));
        g.push(s("text", { class: "ov-num ov-letter", x: cx, y: cy + 5 * k, "font-size": (p.pin.length > 1 ? 11 : 14) * k, "text-anchor": "middle" }, p.pin));
        if (p.label) g.push(this.tag(cx + r + 6 * k, cy, p.label, k, cls, "right"));
        continue;
      }
      if (p.state === "selected" || p.state === "target") g.push(s("polygon", { class: `ov-fill ${cls}`, points: pts(p.poly) }));
      g.push(...this.sandwich((c, w) => s("polygon", { class: c, points: pts(p.poly), fill: "none", "stroke-width": w }), cls, k, p.dashed || p.state === "target"));
      if (p.label) {
        const xs = p.poly.map((q) => q[0]), ys = p.poly.map((q) => q[1]);
        const cx = ((Math.min(...xs) + Math.max(...xs)) / 2) * W, cy = ((Math.min(...ys) + Math.max(...ys)) / 2) * H;
        g.push(this.tag(cx, cy, p.label, k, cls, "center"));
      }
    }
    for (const p of this.points) {
      const cx = p.x * W, cy = p.y * H, r = 9 * k;
      const cls = p.state === "bad" ? "c-wrong" : p.state === "done" ? "c-correct" : "c-zone";
      g.push(...this.sandwich((c, w) => s("circle", { class: c, cx, cy, r, fill: "none", "stroke-width": w }), cls, k));
      if (p.state !== "idle") g.push(this.tag(cx + 14 * k, cy, p.label, k, cls, "right"));
    }
    this.marks.forEach((m, i) => {
      const cx = m.x * W, cy = m.y * H, r = 13 * k;
      const cls = m.verdict === "hit" ? "c-correct" : m.verdict === "miss" ? "c-wrong" : m.verdict === "info" ? "c-zone" : "c-selected";
      g.push(s("circle", { class: `ov-mark ${cls}`, cx, cy, r }));
      g.push(...this.sandwich((c, w) => s("circle", { class: c, cx, cy, r, fill: "none", "stroke-width": w }), cls, k));
      if (m.tag) {
        if (!m.noNum) g.push(s("text", { class: "ov-num", x: cx, y: cy + 5 * k, "font-size": 14 * k, "text-anchor": "middle" }, String(i + 1)));
        g.push(this.tag(cx + r + 6 * k, cy, m.tag, k, cls, "right"));
      } else if (m.verdict === "miss") {
        const d = 7 * k;
        g.push(s("path", { class: "ov-x", d: `M${cx - d} ${cy - d}L${cx + d} ${cy + d}M${cx + d} ${cy - d}L${cx - d} ${cy + d}`, "stroke-width": 2.5 * k }));
        g.push(this.tag(cx + r + 6 * k, cy, `${i + 1} · ${m.zoneName ?? "не то"}`, k, cls, "right"));
      } else {
        g.push(s("text", { class: "ov-num", x: cx, y: cy + 5 * k, "font-size": 14 * k, "text-anchor": "middle" }, String(i + 1)));
        if (m.verdict === "hit") g.push(this.tag(cx + r + 6 * k, cy, `${i + 1} · верно`, k, cls, "right"));
      }
    });
    if (this.cursor.show) {
      const cx = this.cursor.x * W, cy = this.cursor.y * H, d = 16 * k;
      const mk = (cls: string, w: number) => s("path", { class: cls, d: `M${cx - d} ${cy}H${cx - 4 * k}M${cx + 4 * k} ${cy}H${cx + d}M${cx} ${cy - d}V${cy - 4 * k}M${cx} ${cy + 4 * k}V${cy + d}`, "stroke-width": w, fill: "none" });
      g.push(...this.sandwich(mk, "c-hint", k));
    }
    this.svg.replaceChildren(...g);
  }
  /** Ярлык на фото: чёрная плашка, белый моно-текст, цветная полоска слева. */
  private tag(x: number, y: number, text: string, k: number, cls: string, pos: "right" | "center" | "above"): SVGElement {
    const fs = 12 * k, padX = 6 * k, hgt = 20 * k;
    const w = text.length * fs * 0.62 + padX * 2 + 4 * k;
    let x0 = x, y0 = y - hgt / 2;
    if (pos === "center") x0 = x - w / 2;
    if (pos === "above") y0 = y - hgt;
    x0 = Math.max(0, Math.min(this.W - w, x0));
    y0 = Math.max(0, Math.min(this.H - hgt, y0));
    return s("g", { class: "ov-tag" },
      s("rect", { class: "ov-tag-bg", x: x0, y: y0, width: w, height: hgt }),
      s("rect", { class: `ov-tag-bar ${cls}`, x: x0, y: y0, width: 4 * k, height: hgt }),
      s("text", { class: "ov-tag-text", x: x0 + 4 * k + padX, y: y0 + hgt / 2 + fs * 0.36, "font-size": fs }, text));
  }

  /** Сколько долей кадра в n экранных пикселях (по ширине и высоте). */
  fracPerPx(n = 1): { x: number; y: number } {
    return { x: n / (this.bw * this.z || 1), y: n / (this.bh * this.z || 1) };
  }

  /** Полигон под точкой (для «разметь кристалл»). */
  polyAt(x: number, y: number): Poly | undefined {
    return [...this.polys].reverse().find((p) => pointInPoly(x, y, p.poly));
  }
}

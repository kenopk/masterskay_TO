// Механики раунда «Лабы и интерактив» (design/lead/labs-spec.md): серия, что это, сравни, порядок, построй кадр UART.
// Как и остальные движки: только поле задания и управление; проверку делает Api (сервер колледжа или демо).
import type { AnswerResult, AttemptView, PayloadChoice, PayloadOrder, PayloadSeries, PayloadUartBuild, PhotoView, Response } from "../api/types.ts";
import { announce, btn, h, icon, rich, s } from "../ui/dom.ts";
import { PhotoStage, placeOf } from "../ui/photo.ts";
import type { Mark } from "../ui/photo.ts";
import type { Engine, EngineHost } from "./engines.ts";

const LETTERS = "АБВГДЕ";

// ===================== серия «найди узел» по 4–5 фото (Лаба 1, Лаба 2) =====================
export class SeriesEngine implements Engine {
  private p: PayloadSeries;
  private photos: PhotoView[];
  private stage: PhotoStage | null = null;
  private stageFor = -1;
  private marks: (Mark | null)[];
  private verdicts: ({ verdict: "hit" | "miss"; zoneName?: string } | null)[];
  private i = 0;
  private host: EngineHost;
  private head = h("div", { class: "ser-head" });
  private q = h("p", { class: "ser-q", "aria-live": "polite" });
  private photoRow = h("p", { class: "ser-photos mono" });
  private nav = h("div", { class: "ser-nav" });
  private stageBox = h("div", { class: "ser-stage" });
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadSeries;
    this.photos = host.attempt.photos ?? (host.attempt.photo ? [host.attempt.photo] : []);
    this.marks = this.p.steps.map(() => null);
    this.verdicts = this.p.steps.map(() => null);
    host.work.append(this.stageBox);
    host.controls.append(this.head, this.q, this.photoRow, this.nav);
    this.render();
  }
  private get n() { return this.p.steps.length; }
  private go(i: number) {
    this.i = Math.max(0, Math.min(this.n - 1, i));
    this.host.log("select", { data: { step: this.i + 1 } });
    this.render();
    this.host.changed();
    announce(`Вопрос ${this.i + 1} из ${this.n}, фото ${this.p.steps[this.i]!.photo + 1}: ${this.p.steps[this.i]!.title.replace(/\*|_/g, "")}`);
  }
  private tap(x: number, y: number) {
    const m: Mark = { x: +x.toFixed(4), y: +y.toFixed(4) };
    this.marks[this.i] = m;
    this.verdicts[this.i] = null;
    this.host.log("click", { x: m.x, y: m.y, zoom: this.stage ? +this.stage.z.toFixed(2) : 1, data: { step: this.i + 1 } });
    announce(`Отметка на вопрос ${this.i + 1} поставлена ${placeOf(x, y)}`);
    this.render();
    this.host.changed();
  }
  private mountStage() {
    const pi = this.p.steps[this.i]!.photo;
    if (this.stage && this.stageFor === pi) return;
    this.stage?.destroy();
    const ph = this.photos[pi];
    if (!ph) { this.stageBox.replaceChildren(h("p", { class: "muted" }, "Фото не найдено")); return; }
    this.stage = new PhotoStage({ photo: ph, title: `Фото ${pi + 1}`, onTap: (x, y) => this.tap(x, y), onZoom: (z) => this.host.log("zoom", { zoom: +z.toFixed(2) }) });
    this.stageFor = pi;
    this.stageBox.replaceChildren(this.stage.el);
    const st = this.stage;
    requestAnimationFrame(() => st.mount());
  }
  private render() {
    this.mountStage();
    const st = this.p.steps[this.i]!;
    const answered = this.marks.filter(Boolean).length;
    this.head.replaceChildren(
      h("p", { class: "caps" }, `Серия · вопрос ${this.i + 1} из ${this.n}`),
      h("div", { class: "segs ser-segs", role: "group", "aria-label": `Вопросы серии: отвечено ${answered} из ${this.n}` },
        this.p.steps.map((_, k) => {
          const v = this.verdicts[k]?.verdict;
          const cls = v === "hit" ? "seg-hit" : v === "miss" ? "seg-miss" : k === this.i ? "seg-current" : this.marks[k] ? "seg-done" : "seg-todo";
          return h("button", { type: "button", class: `seg ser-seg ${cls}`, "aria-label": `Вопрос ${k + 1}${this.marks[k] ? ", отвечен" : ""}${v === "hit" ? ", верно" : v === "miss" ? ", неверно" : ""}`,
            "aria-current": k === this.i ? "step" : null, onclick: () => this.go(k) });
        })));
    this.q.replaceChildren(...rich(st.title));
    this.photoRow.replaceChildren("Фото ", ...this.photos.map((_, k) => h("span", { class: `ser-ph ${k === st.photo ? "on" : ""}`, "aria-current": k === st.photo ? "true" : null }, String(k + 1))),
      h("span", { class: "sr-only" }, ` — сейчас фото ${st.photo + 1} из ${this.photos.length}`));
    const v = this.verdicts[this.i];
    this.nav.replaceChildren(
      btn("Назад", { kind: "secondary", icon: "back", disabled: this.i === 0, onclick: () => this.go(this.i - 1) }),
      h("span", { class: `ser-state mono small ${v?.verdict ?? ""}` }, v ? (v.verdict === "hit" ? "верно" : `не то${v.zoneName ? `: ${v.zoneName}` : ""}`) : this.marks[this.i] ? "отмечено" : "кликни по фото"),
      btn("Дальше", { kind: "secondary", iconEnd: "arrow", disabled: this.i === this.n - 1, onclick: () => this.go(this.i + 1) }));
    if (this.stage) {
      const m = this.marks[this.i];
      this.stage.marks = m ? [{ ...m, verdict: v?.verdict, zoneName: v?.zoneName }] : [];
      this.stage.draw();
    }
  }
  instruction(): string { return "Кликни по узлу на фото. Вопросы листаются кнопками «Назад» и «Дальше»."; }
  /** Главная кнопка: «Дальше» до последнего вопроса, на последнем — «Проверить» (все отвечены). */
  primary(): { label: string; enabled: boolean; run: () => void } | null {
    if (this.i < this.n - 1) return { label: "Дальше", enabled: true, run: () => this.go(this.i + 1) };
    return null;
  }
  response(): Response | null {
    return this.marks.every(Boolean) ? { marks: this.marks.map((m) => ({ x: m!.x, y: m!.y })) } : null;
  }
  draft(): Response | null {
    return this.marks.some(Boolean) ? { marks: this.marks.map((m) => (m ? { x: m.x, y: m.y } : null)) } : null;
  }
  restore(resp: Response) {
    const m = (resp as { marks?: ({ x: number; y: number } | null)[] }).marks;
    if (!Array.isArray(m)) return;
    this.marks = this.p.steps.map((_, k) => (m[k] && typeof m[k] === "object" ? { x: m[k]!.x, y: m[k]!.y } : null));
    const first = this.marks.findIndex((x) => !x);
    this.i = first >= 0 ? first : this.n - 1;
    this.render();
  }
  reset() { this.marks = this.p.steps.map(() => null); this.verdicts = this.p.steps.map(() => null); this.i = 0; this.render(); this.host.changed(); }
  feedback(res: AnswerResult) {
    for (const fm of res.feedback.marks ?? []) this.verdicts[fm.index - 1] = { verdict: fm.verdict, zoneName: fm.zoneName };
    const bad = this.verdicts.findIndex((v) => v?.verdict === "miss");
    if (bad >= 0) this.i = bad;
    this.render();
  }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stage?.destroy(); }
}

// ===================== «что это» (подсвеченный узел) и «сравни две платы» =====================
export class PhotoChoiceEngine implements Engine {
  private p: PayloadChoice;
  private sel: string | null = null;
  private host: EngineHost;
  private stages: PhotoStage[] = [];
  private opts: HTMLElement[] = [];
  private verdict: "correct" | "wrong" | null = null;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadChoice;
    const a = host.attempt;
    if (this.p.photos?.length) {
      // сравни: вариант i — фото i; клик по фото = выбор
      const photos = a.photos ?? [];
      const cards = this.p.options.map((o, i) => {
        const ph = photos[i];
        const st = ph ? new PhotoStage({ photo: ph, title: `Фото ${LETTERS[i]}`, onTap: () => this.pick(o.id), showCredit: true }) : null;
        if (st) this.stages.push(st);
        const b = h("button", { type: "button", class: "cmp-pick", "aria-pressed": "false", onclick: () => this.pick(o.id), "data-id": o.id },
          h("span", { class: "cmp-letter mono" }, LETTERS[i] ?? "•"), h("span", {}, o.text), h("span", { class: "opt-verdict mono" }));
        this.opts.push(b);
        return h("div", { class: "cmp-card", "data-id": o.id }, st ? st.el : h("p", { class: "muted" }, "Фото не найдено"), b);
      });
      host.work.append(h("div", { class: "cmp-grid" }, cards));
      requestAnimationFrame(() => this.stages.forEach((st) => st.mount()));
    } else {
      // что это: фото с подсвеченной зоной слева, варианты справа
      if (a.photo) {
        const st = new PhotoStage({ photo: a.photo, title: a.task.title, onZoom: (z) => host.log("zoom", { zoom: +z.toFixed(2) }),
          keyboardHelp: "Плюс и минус — масштаб. Вариант ответа выбирается в списке справа." });
        st.polys = this.p.highlight ? [{ id: "hl", poly: this.p.highlight, state: "selected" }] : [];
        this.stages.push(st);
        host.work.append(st.el);
        requestAnimationFrame(() => { st.mount(); if (this.p.highlight) st.draw(); });
      }
      const L = "ABCDEFGHIJ";
      host.controls.append(h("div", { class: "options wi-options", role: "radiogroup", "aria-label": "Выбери название узла" },
        this.p.options.map((o, i) => {
          const b = h("button", { type: "button", class: "opt", role: "radio", "aria-checked": "false", "data-id": o.id, onclick: () => this.pick(o.id) },
            h("span", { class: "opt-key mono", "aria-hidden": "true" }, L[i] ?? "•"), h("span", { class: "opt-text" }, o.text), h("span", { class: "opt-verdict mono" }));
          this.opts.push(b);
          return b;
        })));
    }
  }
  private pick(id: string) {
    this.sel = id; this.verdict = null;
    this.host.log("select", { data: { option: id } });
    this.render();
    this.host.changed();
    const i = this.p.options.findIndex((o) => o.id === id);
    announce(this.p.photos ? `Выбрано фото ${LETTERS[i]}` : `Выбрано: ${this.p.options[i]?.text}`);
  }
  private render() {
    for (const b of this.opts) {
      const on = b.dataset.id === this.sel;
      b.classList.toggle("on", on);
      b.setAttribute(this.p.photos ? "aria-pressed" : "aria-checked", String(on));
      b.classList.toggle("ok", on && this.verdict === "correct");
      b.classList.toggle("bad", on && this.verdict === "wrong");
      const v = b.querySelector(".opt-verdict")!;
      v.replaceChildren(...(on && this.verdict ? [this.verdict === "correct" ? "ВЕРНО " : "НЕВЕРНО ", icon(this.verdict === "correct" ? "check" : "cross")] : []));
      b.closest(".cmp-card")?.classList.toggle("on", on);
    }
  }
  instruction(): string { return this.p.photos ? "Нажми на нужное фото или на кнопку под ним." : "Выбери название подсвеченного узла."; }
  response(): Response | null { return this.sel ? { selected: [this.sel] } : null; }
  restore(resp: Response) { const s0 = (resp as { selected?: string[] }).selected?.[0]; if (s0 && this.p.options.some((o) => o.id === s0)) { this.sel = s0; this.render(); } }
  reset() { this.sel = null; this.verdict = null; this.render(); this.host.changed(); }
  feedback(res: AnswerResult) { this.verdict = res.result === "correct" ? "correct" : "wrong"; this.render(); }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stages.forEach((st) => st.destroy()); }
}

// ===================== порядок сборки =====================
export class OrderEngine implements Engine {
  private p: PayloadOrder;
  private order: string[];
  private touched = false;
  private list = h("ol", { class: "ord-list", role: "list", "aria-label": "Шаги — сверху первый" });
  private host: EngineHost;
  private verdict: "correct" | "wrong" | null = null;
  private dragId: string | null = null;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadOrder;
    this.order = this.p.items.map((i) => i.id);
    host.work.append(h("div", { class: "q-body" }, this.list));
    this.render();
  }
  private move(id: string, d: number) {
    const i = this.order.indexOf(id), j = i + d;
    if (j < 0 || j >= this.order.length) return;
    [this.order[i], this.order[j]] = [this.order[j]!, this.order[i]!];
    this.touched = true; this.verdict = null;
    this.host.log("assign", { data: { order: [...this.order] } });
    this.render();
    this.host.changed();
    const t = this.p.items.find((x) => x.id === id)!.text;
    announce(`«${t}» — теперь шаг ${j + 1}`);
    (this.list.querySelector(`[data-id="${id}"] .${d < 0 ? "ord-up" : "ord-down"}`) as HTMLButtonElement | null)?.focus();
  }
  private render() {
    const photos = this.host.attempt.photos ?? [];
    this.list.classList.toggle("ok", this.verdict === "correct");
    this.list.replaceChildren(...this.order.map((id, n) => {
      const it = this.p.items.find((x) => x.id === id)!;
      const ph = it.photo != null ? photos[it.photo] : undefined;
      const li = h("li", { class: "ord-item", draggable: "true", "data-id": id,
        ondragstart: (e: DragEvent) => { this.dragId = id; e.dataTransfer?.setData("text/plain", id); li.classList.add("dragging"); },
        ondragend: () => { this.dragId = null; li.classList.remove("dragging"); },
        ondragover: (e: DragEvent) => { if (this.dragId && this.dragId !== id) e.preventDefault(); },
        ondrop: (e: DragEvent) => {
          e.preventDefault();
          const from = this.dragId; if (!from || from === id) return;
          const to = this.order.indexOf(id);
          this.order = this.order.filter((x) => x !== from); this.order.splice(to, 0, from);
          this.touched = true; this.verdict = null; this.host.log("assign", { data: { order: [...this.order] } }); this.render(); this.host.changed();
        } },
        h("span", { class: "ord-no mono" }, String(n + 1)),
        ph ? h("img", { class: "ord-img", src: ph.src, alt: ph.caption, width: 96, height: Math.round((96 * ph.height) / ph.width), loading: "lazy" }) : null,
        h("span", { class: "ord-text" }, it.text),
        h("span", { class: "ord-btns" },
          h("button", { type: "button", class: "ord-up", "aria-label": `Поднять: ${it.text}`, title: "Выше", disabled: n === 0, onclick: () => this.move(id, -1) }, icon("back", "up")),
          h("button", { type: "button", class: "ord-down", "aria-label": `Опустить: ${it.text}`, title: "Ниже", disabled: n === this.order.length - 1, onclick: () => this.move(id, 1) }, icon("arrow", "down"))));
      return li;
    }));
  }
  instruction(): string { return "Сверху — первый шаг. Перетащи карточку или нажимай стрелки."; }
  response(): Response | null { return this.touched ? { order: [...this.order] } : null; }
  restore(resp: Response) {
    const o = (resp as { order?: string[] }).order;
    if (Array.isArray(o) && o.length === this.order.length && o.every((x) => this.order.includes(x))) { this.order = [...o]; this.touched = true; this.render(); }
  }
  reset() { this.order = this.p.items.map((i) => i.id); this.touched = false; this.verdict = null; this.render(); this.host.changed(); }
  feedback(res: AnswerResult) { this.verdict = res.result === "correct" ? "correct" : "wrong"; this.render(); }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() {}
}

// ===================== UART: диаграмма кадра (чтение) и построение кадра кликами =====================
type Cell = { v: 0 | 1; lab: string; cls: "idle" | "start" | "data" | "stop" };
/** Кадр UART 8N1 как на осциллографе: простой → старт → 8 бит данных как на линии → стоп → простой. */
export function uartSvg(cells: Cell[], opts: { label: string; showBits?: boolean; clickable?: boolean } = { label: "" }): SVGSVGElement {
  const cw = 56, hi = 24, lo = 96, W = cells.length * cw;
  let d = `M0 ${cells[0]!.v ? hi : lo}`;
  cells.forEach((b, i) => { const y = b.v ? hi : lo; d += ` V${y} H${(i + 1) * cw}`; });
  return s("svg", { class: `uart ${opts.clickable ? "uart-edit" : ""}`, viewBox: `0 0 ${W} 150`, role: "img", "aria-label": opts.label },
    ...cells.map((b, i) => s("rect", { class: `u-cell u-${b.cls} ${opts.clickable && b.cls !== "idle" ? "u-click" : ""}`, x: i * cw, y: 10, width: cw, height: 100, "data-i": i })),
    ...cells.map((_, i) => s("line", { class: "u-grid", x1: i * cw, x2: i * cw, y1: 10, y2: 110 })),
    s("path", { class: "u-wave", d, fill: "none" }),
    ...cells.map((b, i) => s("text", { class: "u-lab", x: i * cw + cw / 2, y: 132, "text-anchor": "middle" }, b.lab)),
    ...cells.map((b, i) => (opts.showBits && b.cls !== "idle" ? s("text", { class: "u-bit", x: i * cw + cw / 2, y: 70, "text-anchor": "middle" }, String(b.v)) : s("g", {}))),
    s("text", { class: "u-lab", x: 4, y: 20 }, "1"), s("text", { class: "u-lab", x: 4, y: 104 }, "0")) as SVGSVGElement;
}
export function readCells(bits: (0 | 1)[]): Cell[] {
  return [{ v: 1, lab: "", cls: "idle" }, { v: 0, lab: "старт", cls: "start" }, ...bits.map((b, i) => ({ v: b, lab: String(i + 1), cls: "data" as const })),
    { v: 1, lab: "стоп", cls: "stop" }, { v: 1, lab: "", cls: "idle" }];
}

export class UartBuildEngine implements Engine {
  private p: PayloadUartBuild;
  /** [старт, d0..d7, стоп] — изначально линия в покое (все 1) */
  private bits: (0 | 1)[] = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1];
  private touched = false;
  private box = h("div", { class: "uart-svgbox" });
  private toggles = h("div", { class: "ub-toggles", role: "group", "aria-label": "Клетки кадра: нажатие переключает 0 и 1" });
  private host: EngineHost;
  private verdict: "correct" | "wrong" | null = null;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadUartBuild;
    const given = h("p", { class: "ub-given" }, "Байт: ", h("strong", { class: "mono" }, this.p.value),
      this.p.show === "hex" ? h("span", { class: "muted" }, " — HEX, шестнадцатеричная запись") : this.p.show === "bin" ? h("span", { class: "muted" }, " — двоичная запись, старший бит слева") : h("span", { class: "muted" }, " — символ ASCII"));
    host.work.append(h("div", { class: "q-body" }, h("div", { class: "answer-box ub" }, given,
      h("figure", { class: "uart-box" }, this.box, h("figcaption", { class: "mono small muted" }, `Формат ${this.p.format} · клетка = 1 бит · клик по клетке меняет 0 ↔ 1`)), this.toggles)));
    this.box.addEventListener("click", (e) => {
      const r = (e.target as Element).closest("[data-i]");
      if (!r) return;
      const i = Number(r.getAttribute("data-i")) - 1;   // клетка 0 — простой слева
      if (i >= 0 && i < 10) this.flip(i);
    });
    this.render();
  }
  private name(i: number) { return i === 0 ? "старт" : i === 9 ? "стоп" : `бит ${i}`; }
  private flip(i: number) {
    this.bits[i] = this.bits[i] ? 0 : 1;
    this.touched = true; this.verdict = null;
    this.host.log("assign", { data: { cell: i, value: this.bits[i] } });
    announce(`${this.name(i)}: ${this.bits[i]}`);
    this.render();
    this.host.changed();
  }
  private render() {
    const cells: Cell[] = [{ v: 1, lab: "", cls: "idle" }, { v: this.bits[0]!, lab: "старт", cls: "start" },
      ...this.bits.slice(1, 9).map((b, i) => ({ v: b, lab: String(i + 1), cls: "data" as const })), { v: this.bits[9]!, lab: "стоп", cls: "stop" }, { v: 1, lab: "", cls: "idle" }];
    this.box.replaceChildren(uartSvg(cells, { label: `Кадр: старт ${this.bits[0]}, биты ${this.bits.slice(1, 9).join(" ")}, стоп ${this.bits[9]}`, showBits: true, clickable: true }));
    this.box.classList.toggle("ok", this.verdict === "correct");
    this.toggles.replaceChildren(...this.bits.map((b, i) => h("button", { type: "button", class: `ub-cell mono ${i === 0 ? "start" : i === 9 ? "stop" : ""}`, "aria-pressed": String(b === 1),
      "aria-label": `${this.name(i)}: ${b}`, onclick: () => { this.flip(i); (this.toggles.children[i] as HTMLElement)?.focus(); } },
      h("span", { class: "ub-lab" }, i === 0 ? "старт" : i === 9 ? "стоп" : String(i)), h("span", { class: "ub-v" }, String(b)))));
  }
  instruction(): string { return "Кликни по клеткам диаграммы: старт, 8 бит данных, стоп. Линия рисуется сама."; }
  response(): Response | null { return this.touched ? { bits: [...this.bits] } : null; }
  restore(resp: Response) {
    const b = (resp as { bits?: number[] }).bits;
    if (Array.isArray(b) && b.length === 10 && b.every((x) => x === 0 || x === 1)) { this.bits = b as (0 | 1)[]; this.touched = true; this.render(); }
  }
  reset() { this.bits = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1]; this.touched = false; this.verdict = null; this.render(); this.host.changed(); }
  feedback(res: AnswerResult) { this.verdict = res.result === "correct" ? "correct" : "wrong"; this.render(); }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() {}
}

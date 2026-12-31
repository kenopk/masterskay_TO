// Движки заданий (CONTRACT.md §4.5): find (T01/T02), label (T03), diag (T08), choice, match, input, uart (T06).
// Движок отвечает только за поле задания и элементы управления; проверку делает Api (сервер или демо).
import type { AnswerResult, AttemptView, Fact, PayloadChoice, PayloadDiag, PayloadFind, PayloadInput, PayloadLabel, PayloadMatch, PayloadUart, Response, ActionKind, UartWave } from "../api/types.ts";
import { announce, btn, css, h, icon, s } from "../ui/dom.ts";
import { PhotoStage, centroid, placeOf } from "../ui/photo.ts";
import { Brush, brushText } from "../core/brush.ts";
import { pinMarker } from "../core/labelfit.ts";
import type { Mark } from "../ui/photo.ts";
import { OrderEngine, PhotoChoiceEngine, SeriesEngine, UartBuildEngine, readCells, uartSvg } from "./engines-lab.ts";
import { DataLineEngine } from "./engine-dataline.ts";
import { PinoutEngine } from "./engine-pinout.ts";
// раунд B 30.12 (ПРОГРАММИСТ-2, §20): движки работы 1.2
import { WireEngine } from "./engine-wire.ts";
import { SliderEngine } from "./engine-slider.ts";
import { LogicEngine } from "./engine-logic.ts";
import { ScopeEngine } from "./engine-scope.ts";
import { PlaceEngine } from "./engine-place.ts";
import { PinpickEngine } from "./engine-pinpick.ts";

export type Layout = "photo" | "diag" | "q";
export type EngineHost = {
  attempt: AttemptView;
  work: HTMLElement;      // поле задания (фото / вопрос)
  controls: HTMLElement;  // элементы управления (правая панель или под вопросом)
  changed(): void;        // ответ изменился → обновить кнопку «Проверить»
  log(kind: ActionKind, data?: { x?: number; y?: number; zoom?: number; data?: object }): void;
  inspect(pointId: string): Promise<Fact>;
  /** стенд: клик по фото → место неисправности или «Здесь ошибки нет» */
  locate(x: number, y: number): Promise<{ hit: boolean; text: string; fact?: Fact }>;
  submit(): void;         // Enter в поле ввода
  exam: boolean;
};
export interface Engine {
  response(): Response | null;
  /** одна строка инструкции серым под вопросом (spec п. 5.2) */
  instruction?(): string | null;
  /** главная кнопка вместо «Проверить», пока шаг не последний (диагностика: «Дальше») */
  primary?(): { label: string; enabled: boolean; run: () => void } | null;
  reset(): void;
  /** §13.1: черновик (может быть неполным — diag без действия, match не все пары); null — ответа нет */
  draft?(): Response | null;
  /** §13.1: восстановить сохранённый черновик (после Назад/Вперёд, перезагрузки) */
  restore(resp: Response): void;
  feedback(res: AnswerResult): void;
  newAttempt(a: AttemptView): void;
  destroy(): void;
}

export function layoutFor(a: AttemptView): Layout {
  const e = a.task.engine;
  if (e === "find" || e === "label" || e === "series") return a.photo || a.photos?.length ? "photo" : "q";
  if (e === "diag") return "diag";
  if (e === "choice") {
    const p = a.payload as PayloadChoice;
    if ((p.highlight && a.photo) || (p.photos?.length && a.photos?.length)) return "photo";
  }
  // правка 29.12: фото — иллюстрация к выбору/вводу/соответствию — крупно, как в сериях (−/+/вписать/на весь экран)
  if (a.photo && (e === "choice" || e === "input" || e === "match" || e === "uart")) return "photo";
  if (e === "pinout") return "photo";
  if (e === "wire" || e === "slider" || e === "logic" || e === "scope" || e === "place" || e === "pinpick") return "photo";   // §20: схема крупно, ответы справа
  return "q";
}

export const TYPE_NAMES: Record<string, string> = {
  T01: "Найди на фото", T02: "Отметь все", T03: "Разметь кристалл", T04: "Собери схему", T05: "Подключи модуль",
  T06: "Кадр UART", T08: "Заявка клиента", T11: "Сосчитай точно", T17: "Расчёт", Q: "Вопрос",
  T20: "Серия", T21: "Что это", T22: "Подпиши", T23: "Сравни", T24: "Найди неисправность", T25: "Порядок сборки", T26: "Построй кадр",
  T27: "Распиновка", T28: "Проверка БП скрепкой",
  T29: "Проведи провода", T30: "Подбери номинал", T31: "Логический анализатор", T32: "Осциллограмма", T33: "Согласование уровней",
  T34: "Выводы модуля", T35: "Найди в даташите",
};

export function createEngine(host: EngineHost): Engine {
  switch (host.attempt.task.engine) {
    case "find": return new FindEngine(host);
    case "label": return new LabelEngine(host);
    case "diag": return new DiagEngine(host);
    case "choice": {
      const p = host.attempt.payload as PayloadChoice;
      return layoutFor(host.attempt) === "photo" && (p.highlight || p.photos) ? new PhotoChoiceEngine(host) : new ChoiceEngine(host);
    }
    case "series": return new SeriesEngine(host);
    case "order": return new OrderEngine(host);
    case "uartbuild": {   // раунд B: режимы «линия данных» / SPI — engine-dataline.ts
      const m = (host.attempt.payload as { mode?: string }).mode;
      return m === "line" || m === "spi" ? new DataLineEngine(host) : new UartBuildEngine(host);
    }
    case "pinout": return new PinoutEngine(host);
    case "wire": return new WireEngine(host);
    case "slider": return new SliderEngine(host);
    case "logic": return new LogicEngine(host);
    case "scope": return new ScopeEngine(host);
    case "place": return new PlaceEngine(host);
    case "pinpick": return new PinpickEngine(host);
    case "match": return new MatchEngine(host);
    case "input": return new InputEngine(host);
    case "uart": return new UartEngine(host);
  }
  throw new Error(`неизвестный движок ${host.attempt.task.engine}`);
}

// ===================== find: «найди на фото» / «отметь все» =====================
class FindEngine implements Engine {
  private stage: PhotoStage;
  private list = h("ul", { class: "marks-list", role: "list", "aria-label": "Мои отметки" });
  private single: boolean;
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    const a = host.attempt;
    this.single = (a.payload as PayloadFind).mode === "single";
    this.stage = new PhotoStage({ photo: a.photo!, title: a.task.title, onTap: (x, y) => this.tap(x, y), onZoom: (z) => host.log("zoom", { zoom: +z.toFixed(2) }) });
    host.work.append(this.stage.el);
    host.controls.append(this.list);
    requestAnimationFrame(() => this.stage.mount());
    this.render();
  }
  private tap(x: number, y: number) {
    const f = this.stage.fracPerPx(16);
    const near = this.stage.marks.findIndex((m) => Math.abs(m.x - x) < f.x && Math.abs(m.y - y) < f.y);
    if (near >= 0) {
      const m = this.stage.marks.splice(near, 1)[0]!;
      this.host.log("unmark", { x: m.x, y: m.y, zoom: this.stage.z });
      announce(`Отметка ${near + 1} снята`);
    } else {
      const m: Mark = { x: +x.toFixed(4), y: +y.toFixed(4) };
      if (this.single) this.stage.marks = [m]; else this.stage.marks.push(m);
      this.host.log("click", { x: m.x, y: m.y, zoom: +this.stage.z.toFixed(2) });
      announce(`Отметка ${this.stage.marks.length} поставлена ${placeOf(x, y)}`);
    }
    this.render();
    this.host.changed();
  }
  private render() {
    this.stage.draw();
    this.list.replaceChildren(...this.stage.marks.map((m, i) => h("li", { class: `mk ${m.verdict ?? ""}` },
      m.verdict === "hit" ? icon("check") : m.verdict === "miss" ? icon("cross") : h("span", { class: "mk-dot", "aria-hidden": "true" }),
      h("span", {}, `Отметка ${i + 1}${m.verdict === "miss" ? ` — не то${m.zoneName ? `: ${m.zoneName}` : ""}` : m.verdict === "hit" ? " — верно" : ""}`),
      h("button", { type: "button", class: "mk-del", "aria-label": `Убрать отметку ${i + 1}`, title: "Убрать", onclick: () => { this.stage.marks.splice(i, 1); this.host.log("unmark", { x: m.x, y: m.y }); this.render(); this.host.changed(); } }, icon("cross")))));
  }
  instruction(): string { return this.single ? "Кликни по фото, потом нажми «Проверить»." : "Отметь все кликами по фото, потом нажми «Проверить»."; }
  response(): Response | null { return this.stage.marks.length ? { marks: this.stage.marks.map(({ x, y }) => ({ x, y })) } : null; }
  reset() { this.stage.marks = []; this.stage.focus = null; this.render(); this.host.changed(); }
  restore(resp: Response) {
    const m = (resp as { marks?: Mark[] }).marks;
    if (Array.isArray(m)) { this.stage.marks = m.map(({ x, y }) => ({ x, y })); this.render(); }
  }
  feedback(res: AnswerResult) {
    for (const fm of res.feedback.marks ?? []) {
      const m = this.stage.marks[fm.index - 1];
      if (m) { m.verdict = fm.verdict; m.zoneName = fm.zoneName; }
    }
    if (res.feedback.focus) this.stage.focus = res.feedback.focus;
    this.render();
  }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stage.destroy(); }
}

// ===================== label: «разметь кристалл» =====================
const short = (t: string, n = 18) => (t.length > n ? t.slice(0, n - 1) + "…" : t);
class LabelEngine implements Engine {
  private stage: PhotoStage | null = null;
  private p: PayloadLabel;
  private assign: Record<string, string> = {};
  private sel: string | null = null;
  private count = h("p", { class: "lbl-count", role: "status" });
  private fill = h("span", { class: "bar-fill" });
  private selLine = h("p", { class: "lbl-sel muted small" });
  private labelsBox = h("div", { class: "lbl-names", role: "group", "aria-label": "Названия — в списке есть лишние" });
  private verdict: "correct" | "wrong" | null = null;
  private host: EngineHost;
  /** правка 31.12: «кисть» (core/brush.ts) — только у «подпиши» с булавками (pins) */
  private brush = new Brush();
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadLabel;
    if (host.attempt.photo) {
      this.stage = new PhotoStage({ photo: host.attempt.photo, title: host.attempt.task.title,
        keyboardHelp: "Стрелки влево и вправо — выбрать зону, плюс и минус — масштаб. Название выбирается в списке справа.",
        onTap: (x, y) => { const z = this.p.pins ? this.pinAt(x, y, 28) : this.stage!.polyAt(x, y)?.id; if (z) this.tapZone(z); }, onZoom: (z) => host.log("zoom", { zoom: +z.toFixed(2) }) });
      host.work.append(this.stage.el);
      if (this.p.pins) {
        // «подпиши»: подпись перетаскивается мышью на букву-метку (HTML Drag and Drop); на телефоне — тап по метке, потом по подписи
        const vp = this.stage.viewport;
        vp.addEventListener("dragover", (e) => { if (e.dataTransfer?.types.includes("text/plain")) { e.preventDefault(); vp.classList.add("drop-on"); } });
        vp.addEventListener("dragleave", () => vp.classList.remove("drop-on"));
        vp.addEventListener("drop", (e) => {
          e.preventDefault(); vp.classList.remove("drop-on");
          const lid = e.dataTransfer?.getData("text/plain");
          const f = this.stage!.fracAt(e.clientX, e.clientY);
          const z = this.pinAt(f.x, f.y, 48);
          if (lid && z && this.p.labels.some((l) => l.id === lid)) { this.sel = z; this.put(lid); }
          else announce("Отпусти подпись на букву-метку на фото");
        });
      }
      // клавиатура: стрелки влево/вправо — соседняя зона (кодов зон студент не видит); с кистью — Enter/Пробел ставит её на зону
      this.stage.viewport.addEventListener("keydown", (e) => {
        if (this.p.pins && this.brush.id !== null && this.sel && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault(); e.stopImmediatePropagation(); this.paint(this.sel); return;
        }
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault(); e.stopImmediatePropagation();
        const n = this.p.zones.length;
        const i = this.p.zones.findIndex((z) => z.id === this.sel);
        this.select(this.p.zones[i < 0 ? (e.key === "ArrowRight" ? 0 : n - 1) : (i + (e.key === "ArrowRight" ? 1 : n - 1)) % n]!.id);
      }, { capture: true });
      requestAnimationFrame(() => this.stage!.mount());
    }
    const side = h("div", { class: "lbl-side" }, h("div", { class: "lbl-head" }, this.count, h("span", { class: "bar", "aria-hidden": "true" }, this.fill)), this.selLine, this.labelsBox,
      btn("Снять подпись с зоны", { kind: "link", onclick: () => { if (this.sel && this.assign[this.sel]) { delete this.assign[this.sel]; this.host.log("assign", { data: { zone: this.sel, label: null } }); this.render(); this.host.changed(); } } }));
    host.controls.append(side);
    // правка 31.12: у «подпиши» с булавками сначала метка не выбрана — нажатая подпись станет кистью; Esc снимает кисть, потом выбор
    this.sel = this.p.pins ? null : this.p.zones[0]?.id ?? null;
    if (this.p.pins) for (const el of [side, this.stage?.el].filter(Boolean) as HTMLElement[]) el.addEventListener("keydown", (e) => this.onEsc(e as KeyboardEvent));
    this.render();
  }
  private no(id: string) { return this.p.zones.findIndex((z) => z.id === id) + 1; }
  /** правка 31.12: у «подпиши» метка булавки — буква (A, B, C…), а не номер: порядок зон перемешан, «7» читалось как контакт 7 */
  private mk(id: string) { return pinMarker(this.no(id) - 1); }
  /** Ближайшая булавка (центр зоны) не дальше r экранных пикселей. */
  private pinAt(x: number, y: number, r: number): string | null {
    const f = this.stage!.fracPerPx(r);
    let best: string | null = null, bd = Infinity;
    for (const z of this.p.zones) {
      const [cx, cy] = centroid(z.poly);
      const d = Math.hypot((cx - x) / f.x, (cy - y) / f.y);
      if (d <= 1 && d < bd) { bd = d; best = z.id; }
    }
    return best;
  }
  private text(lid: string) { return this.p.labels.find((l) => l.id === lid)?.text ?? ""; }
  private select(id: string) {
    this.sel = id; this.host.log("select", { data: { zone: id } });
    announce(`${this.p.pins ? `Метка ${this.mk(id)} (${this.no(id)} из ${this.p.zones.length})` : `Зона ${this.no(id)} из ${this.p.zones.length}`}${this.assign[id] ? `: ${this.text(this.assign[id]!)}` : ", не подписана"}`);
    this.render();
  }
  /** тап по метке/зоне на фото: с кистью — поставить (по той же подписи — снять); по выбранной метке — снять выбор */
  private tapZone(id: string) {
    if (this.p.pins && this.brush.id !== null) { this.sel = id; this.paint(id); return; }
    if (this.p.pins && this.sel === id) { this.sel = null; announce(`Метка ${this.mk(id)}: выбор снят`); this.render(); return; }
    this.select(id);
  }
  private paint(id: string) {
    const b = this.brush.tap(this.assign[id]);
    if (!b) return;
    if (b.label) this.assign[id] = b.label; else delete this.assign[id];
    this.verdict = null;
    this.host.log("assign", { data: { zone: id, label: b.label } });
    announce(b.label ? `Метка ${this.mk(id)} — ${this.text(b.label)}` : `С метки ${this.mk(id)} подпись снята`);
    this.render();
    this.host.changed();
  }
  /** нажата подпись: подписать выбранную метку (как раньше) или взять/снять кисть (у «подпиши» с булавками) */
  private chipPress(lid: string) {
    if (!this.p.pins) { this.put(lid); return; }
    const a = this.brush.chip(lid, this.sel !== null);
    if (a === "put") { this.put(lid); return; }
    if (a === "brush_on") { this.sel = null; announce(brushText.on(this.text(lid), "буквы-метки на фото")); }
    else announce(brushText.off);
    this.host.log("select", { data: { brush: this.brush.id } });
    this.render();
  }
  private onEsc(e: KeyboardEvent) {
    if (e.key !== "Escape") return;
    if (this.brush.escape()) announce(brushText.off);
    else if (this.sel !== null) { this.sel = null; announce("Метка не выбрана"); }
    else return;
    e.preventDefault(); e.stopPropagation();
    this.host.log("select", { data: { brush: null } });
    this.render();
  }
  private put(lid: string) {
    if (!this.sel) return;
    this.assign[this.sel] = lid;
    this.verdict = null;
    this.host.log("assign", { data: { zone: this.sel, label: lid } });
    announce(`${this.p.pins ? `Метка ${this.mk(this.sel)}` : `Зона ${this.no(this.sel)}`} — ${this.text(lid)}`);
    const next = this.p.zones.find((z) => !this.assign[z.id]);
    if (next) this.sel = next.id;
    this.render();
    this.host.changed();
  }
  private render() {
    const done = this.p.zones.filter((z) => this.assign[z.id]).length, n = this.p.zones.length;
    this.count.textContent = `Подписано ${done} из ${n}`;
    css(this.fill, { width: `${n ? (100 * done) / n : 0}%` });
    this.selLine.textContent = this.brush.id !== null ? `${brushText.status(this.text(this.brush.id))} — нажимай буквы-метки на фото (Esc — снять кисть)`
      : this.sel ? `${this.p.pins ? `Выбрана метка ${this.mk(this.sel)}` : `Выбрана зона ${this.no(this.sel)}`}${this.assign[this.sel] ? `: ${this.text(this.assign[this.sel]!)}` : " — выбери название"}`
      : this.p.pins ? "Нажми букву-метку на фото или название (название без выбранной метки — кисть). Буквы — не номера контактов." : "Кликни зону на фото";
    const used = (lid: string) => Object.values(this.assign).filter((x) => x === lid).length;
    this.stage?.el.classList.toggle("lbl-brushing", this.brush.id !== null);
    const act = typeof document !== "undefined" ? (document.activeElement as Element | null | undefined) : null;
    const fName = act?.classList?.contains("lbl-name") ? act.getAttribute("data-id") : null;   // правка 31.12: фокус после перерисовки
    this.labelsBox.replaceChildren(...this.p.labels.map((l) => h("button", { type: "button", "data-id": l.id,
      class: `lbl-name ${used(l.id) ? "used" : ""} ${this.sel && this.assign[this.sel] === l.id ? "on" : ""} ${this.brush.id === l.id ? "brush" : ""}`,
      onclick: () => this.chipPress(l.id), disabled: !this.sel && !this.p.pins, "aria-pressed": this.p.pins ? String(this.brush.id === l.id) : null,
      draggable: this.p.pins ? "true" : null, ondragstart: this.p.pins ? (e: DragEvent) => { e.dataTransfer?.setData("text/plain", l.id); if (e.dataTransfer) e.dataTransfer.effectAllowed = "move"; } : null },
      h("span", {}, l.text), used(l.id) ? h("span", { class: "mono cnt" }, used(l.id) > 1 ? `×${used(l.id)}` : "✓") : null)));
    if (fName != null) (this.labelsBox.querySelector(`[data-id="${fName}"]`) as HTMLElement | null)?.focus({ preventScroll: true });
    if (this.stage) {
      this.stage.polys = this.p.zones.map((z, i) => ({ id: z.id, poly: z.poly, state: this.sel === z.id ? "selected" as const : this.verdict === "correct" ? "correct" as const : "idle" as const,
        label: this.assign[z.id] ? short(this.text(this.assign[z.id]!), this.p.pins ? 26 : 18) : this.p.pins ? undefined : "?", pin: this.p.pins ? pinMarker(i) : undefined }));
      this.stage.draw();
    }
  }
  instruction(): string { return this.p.pins ? "Перетащи название на букву-метку на фото (или нажми метку, потом название). Нажми название без выбранной метки — это кисть: ставь его на все нужные метки. Буквы A, B, C… — только метки, не номера контактов. Есть лишние." : "Кликни зону на фото и выбери название. В списке есть лишние."; }
  response(): Response | null { return Object.keys(this.assign).length ? { assign: { ...this.assign } } : null; }
  reset() { this.assign = {}; this.verdict = null; this.brush.escape(); this.sel = this.p.pins ? null : this.p.zones[0]?.id ?? null; this.render(); this.host.changed(); }
  restore(resp: Response) {
    const a = (resp as { assign?: Record<string, string> }).assign;
    if (a && typeof a === "object") { this.assign = { ...a }; this.sel = this.p.zones.find((z) => !this.assign[z.id])?.id ?? this.sel; this.render(); }
  }
  feedback(res: AnswerResult) { this.verdict = res.result === "correct" ? "correct" : "wrong"; this.render(); }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stage?.destroy(); }
}

// ===================== diag: стенд «Нет связи» — «Осмотри» → «Причина» → «Действие» (labs-spec п. 1) =====================
// На фото нет кругов-подсказок: кликабельно всё фото, клик спрашивает сервер «здесь неисправность?».
// Попал — «Неисправность здесь» (место запоминается), мимо — «Здесь ошибки нет» (где она — не раскрывается).
class DiagEngine implements Engine {
  private p: PayloadDiag;
  private facts = new Map<string, Fact>();
  private stage: PhotoStage | null = null;
  private cause: string | null = null;
  private action: string | null = null;
  private step = 0;
  private found: { x: number; y: number; label: string } | null = null;
  private miss: { x: number; y: number } | null = null;
  private busy = false;
  private stepBox = h("div", { class: "diag-step" });
  private stepHead = h("div", { class: "diag-steps" });
  private locLine = h("p", { class: "diag-loc small", role: "status" });
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadDiag;
    const req = h("div", { class: "client-card" },
      h("p", { class: "client-req" }, this.p.client.request),
      this.p.client.specs ? h("details", { class: "specs" }, h("summary", {}, "Паспорт модуля"), h("p", { class: "mono small" }, this.p.client.specs)) : null);
    if (host.attempt.photo) {
      this.stage = new PhotoStage({ photo: host.attempt.photo, title: "Стенд", maxZoom: 4,
        keyboardHelp: "Стрелки — прицел, Enter — проверить это место на неисправность, плюс и минус — масштаб. Проверки цепей — списком справа.",
        onTap: (x, y) => void this.locate(x, y), onZoom: (z) => host.log("zoom", { zoom: +z.toFixed(2) }) });
      host.work.append(this.stage.el);
      requestAnimationFrame(() => this.stage!.mount());
      host.controls.append(req);
    } else {
      host.work.append(h("div", { class: "diag-nophoto" }, h("p", { class: "caps" }, "Заявка клиента"), h("p", { class: "lead" }, this.p.client.request),
        this.p.client.specs ? h("details", { class: "specs" }, h("summary", {}, "Паспорт модуля"), h("p", { class: "mono small" }, this.p.client.specs)) : null));
    }
    host.controls.append(this.stepHead, this.stepBox);
    this.render();
  }
  private async locate(x: number, y: number) {
    if (this.busy) return;
    this.busy = true;
    this.host.log("click", { x: +x.toFixed(4), y: +y.toFixed(4), zoom: this.stage ? +this.stage.z.toFixed(2) : 1, data: { locate: true } });
    try {
      const r = await this.host.locate(+x.toFixed(4), +y.toFixed(4));
      if (r.hit) { this.found = { x, y, label: r.fact?.label ?? "место неисправности" }; this.miss = null; this.host.changed(); }
      else this.miss = { x, y };
      announce(r.hit ? `Неисправность здесь: ${r.fact?.label ?? ""}` : "Здесь ошибки нет");
      this.render();
    } catch { announce("Проверка места не удалась, повтори"); }
    finally { this.busy = false; }
  }
  private async look(id: string) {
    if (this.facts.has(id)) { this.render(); return; }
    try {
      const f = await this.host.inspect(id);
      this.facts.set(id, f);
      this.host.log("inspect", { data: { point: id } });
      announce(`${f.label}: ${f.norm ? "норма" : "не норма"}. ${f.why ?? f.text}`);
      this.render();
      this.host.changed();
    } catch { announce("Осмотр не удался, повтори"); }
  }
  private radios(name: "cause" | "action", opts: { id: string; text: string }[]) {
    const cur = name === "cause" ? this.cause : this.action;
    return h("fieldset", { class: "radios" }, h("legend", { class: "sr-only" }, name === "cause" ? "Причина" : "Действие"),
      opts.map((o) => h("label", { class: "radio" },
        h("input", { type: "radio", name: `${name}-${this.host.attempt.id}`, value: o.id, checked: cur === o.id, onchange: () => {
          if (name === "cause") this.cause = o.id; else this.action = o.id;
          this.host.log("select", { data: { [name]: o.id } }); this.host.changed();
        } }), h("span", {}, o.text))));
  }
  /** Факт: новый табличный вид «Чем · Должно быть · Есть · Вывод» или старый текст. */
  private factBody(f: Fact): HTMLElement {
    if (f.expect || f.actual || f.why) {
      const row = (k: string, v: string | undefined, cls = "") => v ? h("div", { class: `fr ${cls}` }, h("dt", {}, k), h("dd", {}, v)) : null;
      return h("dl", { class: "insp-tbl" },
        row("Чем", f.tool), row("Должно быть", f.expect), row("Есть", f.actual),
        h("div", { class: `fr fr-verdict ${f.norm ? "ok" : "bad"}` }, h("dt", {}, "Вывод"), h("dd", {}, icon(f.norm ? "check" : "cross"), h("strong", {}, f.norm ? "норма" : "не норма"), f.why ? ` — ${f.why}` : "")),
        f.extra ? h("p", { class: "mono small scope" }, f.extra) : null);
    }
    return h("p", { class: "insp-fact" }, h("strong", {}, f.norm ? "норма" : "не норма"), ` — ${f.text}`, f.extra ? h("span", { class: "mono small scope" }, f.extra) : null);
  }
  private render() {
    const titles = ["Осмотри", "Причина", "Действие"];
    this.stepHead.replaceChildren(h("p", { class: "caps" }, `Шаг ${this.step + 1} из 3 · ${titles[this.step]}`),
      h("div", { class: "segs", "aria-hidden": "true" }, [0, 1, 2].map((i) => h("span", { class: `seg ${i < this.step ? "seg-done" : i === this.step ? "seg-current" : "seg-todo"}` }))));
    this.locLine.className = `diag-loc small ${this.found ? "found" : ""}`;
    this.locLine.replaceChildren(...(this.found ? [icon("check"), h("span", {}, "Место неисправности найдено: ", h("strong", {}, this.found.label))]
      : [icon("target"), h("span", {}, this.stage ? "Покажи на фото место неисправности: кликни туда, где ошибка в проводке. Ошибка в программе на фото не видна." : "Проверь цепи по списку.")]));
    if (this.step === 0) {
      this.stepBox.replaceChildren(this.locLine, h("p", { class: "caps insp-cap" }, "Проверки цепей"),
        h("ul", { class: "inspect", role: "list" }, this.p.points.map((pt) => {
          const f = this.facts.get(pt.id);
          return h("li", { class: `insp ${f ? (f.norm ? "ok" : "bad") : ""}` },
            h("button", { type: "button", class: "insp-btn", "aria-expanded": String(!!f), onclick: () => void this.look(pt.id) },
              f ? icon(f.norm ? "check" : "cross") : icon("search"), h("span", { class: "insp-what" }, pt.label),
              f?.tool ? h("span", { class: "insp-tool mono" }, f.tool.split(/[,:(]/)[0]!.trim()) : null),
            f ? this.factBody(f) : null);
        })));
    } else {
      this.stepBox.replaceChildren(this.step === 1 ? this.radios("cause", this.p.causes) : this.radios("action", this.p.actions),
        btn("Назад", { kind: "link", icon: "back", onclick: () => { this.step--; this.render(); this.host.changed(); } }));
    }
    if (this.stage) {
      const ms: Mark[] = [];
      if (this.found) ms.push({ x: this.found.x, y: this.found.y, verdict: "hit", tag: "Неисправность здесь", noNum: true });
      if (this.miss) ms.push({ x: this.miss.x, y: this.miss.y, verdict: "info", tag: "Здесь ошибки нет", noNum: true });
      this.stage.marks = ms;
      this.stage.points = [];
      this.stage.draw();
    }
  }
  /** Главная кнопка панели: «Дальше» на шагах 1–2, «Проверить» на шаге 3 (TaskView). */
  primary(): { label: string; enabled: boolean; run: () => void } | null {
    if (this.step === 0) return { label: "Дальше", enabled: this.facts.size > 0 || !!this.found, run: () => { this.step = 1; this.render(); this.host.changed(); } };
    if (this.step === 1) return { label: "Дальше", enabled: !!this.cause, run: () => { this.step = 2; this.render(); this.host.changed(); } };
    return null;
  }
  instruction(): string | null { return null; }
  response(): Response | null { return this.step === 2 && this.cause && this.action ? { cause: this.cause, action: this.action } : null; }
  draft(): Response | null { return this.cause || this.action ? { cause: this.cause ?? "", action: this.action ?? "" } : null; }
  /** осмотренные раньше точки и найденное место (сервер помнит их в попытке) */
  restoreFacts(facts: Fact[]) {
    for (const f of facts) {
      if (f.located) this.found = { x: f.at?.x ?? 0.5, y: f.at?.y ?? 0.5, label: f.label };
      else this.facts.set(f.pointId, f);
    }
    this.render();
  }
  restore(resp: Response) {
    const r = resp as { cause?: string; action?: string };
    this.cause = r.cause || null; this.action = r.action || null;
    this.step = this.action ? 2 : this.cause ? 1 : this.step;
    this.render();
  }
  reset() { this.cause = this.action = null; this.step = 0; this.render(); this.host.changed(); }
  feedback(_res: AnswerResult) { /* причина/действие не раскрываются; факты остаются */ }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stage?.destroy(); }
}

// ===================== вопросы: choice / match / input / uart =====================
/** Крупное фото-иллюстрация вопроса (правка 29.12): сцена PhotoStage в поле задания — масштаб −/+, «вписать»,
 *  «на весь экран», перетаскивание; ответ (варианты, поле ввода) — в правой панели. Без фото — null. */
export function questionStage(host: EngineHost): PhotoStage | null {
  const a = host.attempt;
  if (!a.photo) return null;
  const st = new PhotoStage({ photo: a.photo, title: a.task.title, onZoom: (z) => host.log("zoom", { zoom: +z.toFixed(2) }),
    keyboardHelp: "Плюс и минус — масштаб, 0 — вписать. Ответ — в панели справа." });
  host.work.append(st.el);
  requestAnimationFrame(() => st.mount());
  return st;
}
/** Куда класть тело вопроса: при крупном фото — в панель справа, иначе — в поле задания. */
function questionBox(host: EngineHost, stage: PhotoStage | null): HTMLElement { return stage ? host.controls : host.work; }

/** Диаграмма кадра UART в вопросе выбора/ввода (payload.wave): те же клетки, что у движка uart. */
function waveFigure(w: UartWave | undefined): HTMLElement | null {
  if (!w || !Array.isArray(w.bits) || w.bits.length !== 8) return null;
  return h("figure", { class: "uart-box" },
    uartSvg(readCells(w.bits), { label: `Линия UART: старт-бит, затем биты ${w.bits.join(" ")}, стоп-бит`, showBits: true }),
    h("figcaption", { class: "mono small muted" }, `Формат ${w.format} · снимок линии осциллографом · клетка = 1 бит`));
}

class ChoiceEngine implements Engine {
  private p: PayloadChoice;
  private sel = new Set<string>();
  private labels: HTMLLabelElement[] = [];
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadChoice;
    const L = "ABCDEFGHIJ";
    const group = h("div", { class: `options ${this.p.options.length > 4 ? "many" : ""}`, role: this.p.multiple ? "group" : "radiogroup", "aria-label": this.p.multiple ? "Выбери все верные" : "Выбери один ответ" },
      this.p.options.map((o, i) => {
        const inp = h("input", { type: this.p.multiple ? "checkbox" : "radio", name: `ch-${host.attempt.id}`, value: o.id, class: "opt-input",
          onchange: (e: Event) => {
            const c = (e.target as HTMLInputElement).checked;
            if (!this.p.multiple) this.sel.clear();
            if (c) this.sel.add(o.id); else this.sel.delete(o.id);
            this.labels.forEach((l) => l.classList.toggle("on", this.sel.has(l.dataset.id!)));
            host.log("select", { data: { option: o.id, on: c } });
            host.changed();
          } });
        const lab = h("label", { class: "opt", "data-id": o.id }, inp, h("span", { class: "opt-key mono", "aria-hidden": "true" }, L[i] ?? "•"), h("span", { class: "opt-text" }, o.text), h("span", { class: "opt-verdict mono" }));
        this.labels.push(lab);
        return lab;
      }));
    this.stage = questionStage(host);
    questionBox(host, this.stage).append(h("div", { class: `q-body ${this.stage ? "q-side" : ""}` }, waveFigure(this.p.wave), group));
  }
  private stage: PhotoStage | null = null;
  instruction(): string { return this.p.multiple ? "Верных ответов может быть несколько." : "Выбери один ответ."; }
  response(): Response | null { return this.sel.size ? { selected: [...this.sel] } : null; }
  reset() { this.sel.clear(); this.labels.forEach((l) => { l.classList.remove("on", "ok", "bad"); (l.querySelector("input") as HTMLInputElement).checked = false; l.querySelector(".opt-verdict")!.replaceChildren(); }); this.host.changed(); }
  restore(resp: Response) {
    const sel = (resp as { selected?: string[] }).selected;
    if (!Array.isArray(sel)) return;
    this.sel = new Set(this.p.multiple ? sel : sel.slice(0, 1));
    for (const l of this.labels) { const on = this.sel.has(l.dataset.id!); l.classList.toggle("on", on); (l.querySelector("input") as HTMLInputElement).checked = on; }
  }
  feedback(res: AnswerResult) {
    for (const l of this.labels) {
      l.classList.remove("ok", "bad");
      const v = l.querySelector(".opt-verdict")!;
      v.replaceChildren();
      if (!this.sel.has(l.dataset.id!)) continue;
      if (res.result === "correct") { l.classList.add("ok"); v.append("ВЕРНО ", icon("check")); }
      else if (!this.p.multiple) { l.classList.add("bad"); v.append("НЕВЕРНО ", icon("cross")); }
    }
  }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stage?.destroy(); }
}

class MatchEngine implements Engine {
  private p: PayloadMatch;
  private pairs: Record<string, string> = {};
  private selects: HTMLSelectElement[] = [];
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadMatch;
    const rows = this.p.left.map((l, i) => {
      const sel = h("select", { id: `m-${host.attempt.id}-${i}`, onchange: () => {
        if (sel.value) this.pairs[l.id] = sel.value; else delete this.pairs[l.id];
        host.log("assign", { data: { left: l.id, right: sel.value || null } });
        host.changed();
      } }, h("option", { value: "" }, "— выбери —"), this.p.right.map((r) => h("option", { value: r.id }, r.text))) as HTMLSelectElement;
      this.selects.push(sel);
      return h("div", { class: "match-row" }, h("label", { for: sel.id, class: "match-left" }, l.text), icon("arrow"), sel);
    });
    this.stage = questionStage(host);
    questionBox(host, this.stage).append(h("div", { class: `q-body ${this.stage ? "q-side" : ""}` }, h("div", { class: "match" }, rows)));
  }
  private stage: PhotoStage | null = null;
  response(): Response | null { return Object.keys(this.pairs).length === this.p.left.length ? { pairs: { ...this.pairs } } : null; }
  draft(): Response | null { return Object.keys(this.pairs).length ? { pairs: { ...this.pairs } } : null; }
  restore(resp: Response) {
    const p = (resp as { pairs?: Record<string, string> }).pairs;
    if (!p || typeof p !== "object") return;
    this.pairs = {};
    this.p.left.forEach((l, i) => { const v = p[l.id]; const sel = this.selects[i]!; sel.value = v && this.p.right.some((r) => r.id === v) ? v : ""; if (sel.value) this.pairs[l.id] = sel.value; });
  }
  reset() { this.pairs = {}; this.selects.forEach((s) => (s.value = "")); this.host.changed(); }
  feedback(res: AnswerResult) { this.selects.forEach((s) => s.classList.toggle("ok", res.result === "correct")); }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stage?.destroy(); }
}

class InputEngine implements Engine {
  protected inp: HTMLInputElement;
  protected host: EngineHost;
  constructor(host: EngineHost, extra?: HTMLElement) {
    this.host = host;
    const p = host.attempt.payload as PayloadInput | PayloadUart;
    const kind = "kind" in p ? p.kind : (p as PayloadUart).ask === "bin" ? "bin" : "hex";
    const unit = "unit" in p ? p.unit : null;
    this.inp = h("input", { id: `in-${host.attempt.id}`, class: "answer-input mono", autocomplete: "off", spellcheck: "false",
      inputmode: kind === "number" ? "decimal" : kind === "bin" ? "numeric" : "text",
      placeholder: kind === "hex" ? "например 0x41" : kind === "bin" ? "8 цифр, например 01000001" : kind === "number" ? "число" : "ответ",
      oninput: () => host.changed(), onchange: () => host.log("input", { data: { value: this.inp.value } }),
      onkeydown: (e: KeyboardEvent) => { if (e.key === "Enter") { e.preventDefault(); host.submit(); } } }) as HTMLInputElement;
    this.stage = questionStage(host);
    questionBox(host, this.stage).append(h("div", { class: `q-body ${this.stage ? "q-side" : ""}` },
      h("div", { class: "answer-box" }, extra ?? waveFigure((p as PayloadInput).wave),
        h("label", { for: this.inp.id, class: "field-label" }, kind === "hex" ? h("span", {}, "Ответ в ", h("strong", {}, h("em", {}, "HEX")), " — шестнадцатеричная система")
          : kind === "bin" ? h("span", {}, "Ответ в ", h("strong", {}, "двоичном"), " виде — 8 цифр 0/1, старший бит слева") : kind === "number" ? "Ответ (число)" : "Ответ"),
        h("div", { class: "answer-row" }, this.inp, unit ? h("span", { class: "unit" }, unit) : null))));
    requestAnimationFrame(() => this.inp.focus({ preventScroll: true }));
  }
  protected stage: PhotoStage | null = null;
  response(): Response | null { return this.inp.value.trim() ? { value: this.inp.value.trim() } : null; }
  reset() { this.inp.value = ""; this.inp.classList.remove("ok", "bad"); this.host.changed(); }
  restore(resp: Response) { const v = (resp as { value?: string }).value; if (typeof v === "string") this.inp.value = v; }
  feedback(res: AnswerResult) { this.inp.classList.toggle("ok", res.result === "correct"); this.inp.classList.toggle("bad", res.result !== "correct"); }
  newAttempt(a: AttemptView) { this.host.attempt = a; this.inp.select(); }
  destroy() { this.stage?.destroy(); }
}

class UartEngine extends InputEngine {
  constructor(host: EngineHost) {
    const p = host.attempt.payload as PayloadUart;
    super(host, h("figure", { class: "uart-box" },
      uartSvg(readCells(p.bits), { label: `Линия UART: старт-бит, затем биты ${p.bits.join(" ")}, стоп-бит`, showBits: true }),
      h("figcaption", { class: "mono small muted" }, `Формат ${p.format} · снимок линии осциллографом · клетка = 1 бит`)));
  }
}


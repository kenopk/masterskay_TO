// Движки заданий (CONTRACT.md §4.5): find (T01/T02), label (T03), diag (T08), choice, match, input, uart (T06).
// Движок отвечает только за поле задания и элементы управления; проверку делает Api (сервер или демо).
import type { AnswerResult, AttemptView, Fact, PayloadChoice, PayloadDiag, PayloadFind, PayloadInput, PayloadLabel, PayloadMatch, PayloadUart, Response, ActionKind } from "../api/types.ts";
import { announce, btn, css, h, icon, s } from "../ui/dom.ts";
import { PhotoStage, placeOf } from "../ui/photo.ts";
import type { Mark } from "../ui/photo.ts";
import { creditLine } from "../ui/poster.ts";

export type Layout = "photo" | "diag" | "q";
export type EngineHost = {
  attempt: AttemptView;
  work: HTMLElement;      // поле задания (фото / вопрос)
  controls: HTMLElement;  // элементы управления (правая панель или под вопросом)
  changed(): void;        // ответ изменился → обновить кнопку «Проверить»
  log(kind: ActionKind, data?: { x?: number; y?: number; zoom?: number; data?: object }): void;
  inspect(pointId: string): Promise<Fact>;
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
  if (a.task.engine === "find" || a.task.engine === "label") return a.photo ? "photo" : "q";
  if (a.task.engine === "diag") return "diag";
  return "q";
}

export const TYPE_NAMES: Record<string, string> = {
  T01: "Найди на фото", T02: "Отметь все", T03: "Разметь кристалл", T04: "Собери схему", T05: "Подключи модуль",
  T06: "Кадр UART", T08: "Заявка клиента", T11: "Сосчитай точно", T17: "Расчёт", Q: "Вопрос",
};

export function createEngine(host: EngineHost): Engine {
  switch (host.attempt.task.engine) {
    case "find": return new FindEngine(host);
    case "label": return new LabelEngine(host);
    case "diag": return new DiagEngine(host);
    case "choice": return new ChoiceEngine(host);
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
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadLabel;
    if (host.attempt.photo) {
      this.stage = new PhotoStage({ photo: host.attempt.photo, title: host.attempt.task.title,
        keyboardHelp: "Стрелки влево и вправо — выбрать зону, плюс и минус — масштаб. Название выбирается в списке справа.",
        onTap: (x, y) => { const z = this.stage!.polyAt(x, y); if (z) this.select(z.id); }, onZoom: (z) => host.log("zoom", { zoom: +z.toFixed(2) }) });
      host.work.append(this.stage.el);
      // клавиатура: стрелки влево/вправо — соседняя зона (кодов зон студент не видит)
      this.stage.viewport.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault(); e.stopImmediatePropagation();
        const i = Math.max(0, this.p.zones.findIndex((z) => z.id === this.sel));
        const n = this.p.zones.length;
        this.select(this.p.zones[(i + (e.key === "ArrowRight" ? 1 : n - 1)) % n]!.id);
      }, { capture: true });
      requestAnimationFrame(() => this.stage!.mount());
    }
    host.controls.append(h("div", { class: "lbl-head" }, this.count, h("span", { class: "bar", "aria-hidden": "true" }, this.fill)), this.selLine, this.labelsBox,
      btn("Снять подпись с зоны", { kind: "link", onclick: () => { if (this.sel && this.assign[this.sel]) { delete this.assign[this.sel]; this.host.log("assign", { data: { zone: this.sel, label: null } }); this.render(); this.host.changed(); } } }));
    this.sel = this.p.zones[0]?.id ?? null;
    this.render();
  }
  private no(id: string) { return this.p.zones.findIndex((z) => z.id === id) + 1; }
  private text(lid: string) { return this.p.labels.find((l) => l.id === lid)?.text ?? ""; }
  private select(id: string) {
    this.sel = id; this.host.log("select", { data: { zone: id } });
    announce(`Зона ${this.no(id)} из ${this.p.zones.length}${this.assign[id] ? `: ${this.text(this.assign[id]!)}` : ", не подписана"}`);
    this.render();
  }
  private put(lid: string) {
    if (!this.sel) return;
    this.assign[this.sel] = lid;
    this.verdict = null;
    this.host.log("assign", { data: { zone: this.sel, label: lid } });
    announce(`Зона ${this.no(this.sel)} — ${this.text(lid)}`);
    const next = this.p.zones.find((z) => !this.assign[z.id]);
    if (next) this.sel = next.id;
    this.render();
    this.host.changed();
  }
  private render() {
    const done = this.p.zones.filter((z) => this.assign[z.id]).length, n = this.p.zones.length;
    this.count.textContent = `Подписано ${done} из ${n}`;
    css(this.fill, { width: `${n ? (100 * done) / n : 0}%` });
    this.selLine.textContent = this.sel ? `Выбрана зона ${this.no(this.sel)}${this.assign[this.sel] ? `: ${this.text(this.assign[this.sel]!)}` : " — выбери название"}` : "Кликни зону на фото";
    const used = (lid: string) => Object.values(this.assign).filter((x) => x === lid).length;
    this.labelsBox.replaceChildren(...this.p.labels.map((l) => h("button", { type: "button", class: `lbl-name ${used(l.id) ? "used" : ""} ${this.sel && this.assign[this.sel] === l.id ? "on" : ""}`, onclick: () => this.put(l.id), disabled: !this.sel },
      h("span", {}, l.text), used(l.id) ? h("span", { class: "mono cnt" }, used(l.id) > 1 ? `×${used(l.id)}` : "✓") : null)));
    if (this.stage) {
      this.stage.polys = this.p.zones.map((z) => ({ id: z.id, poly: z.poly, state: this.sel === z.id ? "selected" as const : this.verdict === "correct" ? "correct" as const : "idle" as const,
        label: this.assign[z.id] ? short(this.text(this.assign[z.id]!)) : "?" }));
      this.stage.draw();
    }
  }
  instruction(): string { return "Кликни зону на фото и выбери название. В списке есть лишние."; }
  response(): Response | null { return Object.keys(this.assign).length ? { assign: { ...this.assign } } : null; }
  reset() { this.assign = {}; this.verdict = null; this.sel = this.p.zones[0]?.id ?? null; this.render(); this.host.changed(); }
  restore(resp: Response) {
    const a = (resp as { assign?: Record<string, string> }).assign;
    if (a && typeof a === "object") { this.assign = { ...a }; this.sel = this.p.zones.find((z) => !this.assign[z.id])?.id ?? this.sel; this.render(); }
  }
  feedback(res: AnswerResult) { this.verdict = res.result === "correct" ? "correct" : "wrong"; this.render(); }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stage?.destroy(); }
}

// ===================== diag: шаги «Осмотри» → «Причина» → «Действие» (spec п. 7) =====================
class DiagEngine implements Engine {
  private p: PayloadDiag;
  private facts = new Map<string, Fact>();
  private stage: PhotoStage | null = null;
  private cause: string | null = null;
  private action: string | null = null;
  private step = 0;
  private stepBox = h("div", { class: "diag-step" });
  private stepHead = h("div", { class: "diag-steps" });
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadDiag;
    const req = h("div", { class: "client-card" },
      h("p", { class: "client-req" }, this.p.client.request),
      this.p.client.specs ? h("details", { class: "specs" }, h("summary", {}, "Паспорт модуля"), h("p", { class: "mono small" }, this.p.client.specs)) : null);
    if (host.attempt.photo) {
      this.stage = new PhotoStage({ photo: host.attempt.photo, title: "Стенд", maxZoom: 3, keyboardHelp: "Места осмотра — кнопками справа.",
        onTap: (x, y) => {
          const f = this.stage!.fracPerPx(22);
          const pt = this.stage!.points.find((q) => Math.abs(q.x - x) < f.x && Math.abs(q.y - y) < f.y);
          if (pt) { this.step = 0; void this.look(pt.id); }
        } });
      host.work.append(this.stage.el);
      requestAnimationFrame(() => this.stage!.mount());
      host.controls.append(req);
    } else {
      // без фото заявка — слева крупно (в панели не дублируем)
      host.work.append(h("div", { class: "diag-nophoto" }, h("p", { class: "caps" }, "Заявка клиента"), h("p", { class: "lead" }, this.p.client.request),
        this.p.client.specs ? h("details", { class: "specs" }, h("summary", {}, "Паспорт модуля"), h("p", { class: "mono small" }, this.p.client.specs)) : null));
    }
    host.controls.append(this.stepHead, this.stepBox);
    this.render();
  }
  private async look(id: string) {
    if (this.facts.has(id)) { this.render(); return; }
    try {
      const f = await this.host.inspect(id);
      this.facts.set(id, f);
      this.host.log("inspect", { data: { point: id } });
      announce(`${f.label}: ${f.text}`);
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
  private render() {
    const titles = ["Осмотри", "Причина", "Действие"];
    this.stepHead.replaceChildren(h("p", { class: "caps" }, `Шаг ${this.step + 1} из 3 · ${titles[this.step]}`),
      h("div", { class: "segs", "aria-hidden": "true" }, [0, 1, 2].map((i) => h("span", { class: `seg ${i < this.step ? "seg-done" : i === this.step ? "seg-current" : "seg-todo"}` }))));
    if (this.step === 0) {
      this.stepBox.replaceChildren(h("ul", { class: "inspect", role: "list" }, this.p.points.map((pt) => {
        const f = this.facts.get(pt.id);
        return h("li", { class: `insp ${f ? (f.norm ? "ok" : "bad") : ""}` },
          h("button", { type: "button", class: "insp-btn", "aria-expanded": String(!!f), onclick: () => void this.look(pt.id) }, f ? icon(f.norm ? "check" : "cross") : icon("search"), pt.label),
          f ? h("p", { class: "insp-fact" }, h("strong", {}, f.norm ? "норма" : "не норма"), ` — ${f.text}`, f.extra ? h("span", { class: "mono small scope" }, f.extra) : null) : null);
      })));
    } else {
      this.stepBox.replaceChildren(this.step === 1 ? this.radios("cause", this.p.causes) : this.radios("action", this.p.actions),
        btn("Назад", { kind: "link", icon: "back", onclick: () => { this.step--; this.render(); this.host.changed(); } }));
    }
    if (this.stage) {
      this.stage.points = this.p.points.filter((q) => q.at).map((q) => {
        const f = this.facts.get(q.id);
        return { id: q.id, x: q.at!.x, y: q.at!.y, label: f ? `${q.label} · ${f.norm ? "норма" : "не норма"}` : q.label, state: f ? (f.norm ? "done" as const : "bad" as const) : "idle" as const };
      });
      this.stage.draw();
    }
  }
  /** Главная кнопка панели: «Дальше» на шагах 1–2, «Проверить» на шаге 3 (TaskView). */
  primary(): { label: string; enabled: boolean; run: () => void } | null {
    if (this.step === 0) return { label: "Дальше", enabled: this.facts.size > 0, run: () => { this.step = 1; this.render(); this.host.changed(); } };
    if (this.step === 1) return { label: "Дальше", enabled: !!this.cause, run: () => { this.step = 2; this.render(); this.host.changed(); } };
    return null;
  }
  instruction(): string | null { return null; }
  response(): Response | null { return this.step === 2 && this.cause && this.action ? { cause: this.cause, action: this.action } : null; }
  draft(): Response | null { return this.cause || this.action ? { cause: this.cause ?? "", action: this.action ?? "" } : null; }
  /** осмотренные раньше точки (сервер помнит осмотр попытки) */
  restoreFacts(facts: Fact[]) { for (const f of facts) this.facts.set(f.pointId, f); this.render(); }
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
function qPhoto(a: AttemptView): HTMLElement | null {
  if (!a.photo) return null;
  return h("figure", { class: "q-photo" }, h("img", { src: a.photo.src, alt: a.photo.caption, width: a.photo.width, height: a.photo.height }),
    h("figcaption", {}, creditLine(a.photo.credit, a.photo.caption)));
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
    const ph = qPhoto(host.attempt);
    host.work.append(h("div", { class: `q-body ${ph ? "with-photo" : ""}` }, ph, group));
  }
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
  destroy() {}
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
    host.work.append(h("div", { class: "q-body" }, h("div", { class: "match" }, rows)));
  }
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
  destroy() {}
}

class InputEngine implements Engine {
  protected inp: HTMLInputElement;
  protected host: EngineHost;
  constructor(host: EngineHost, extra?: HTMLElement) {
    this.host = host;
    const p = host.attempt.payload as PayloadInput | PayloadUart;
    const kind = "kind" in p ? p.kind : "hex";
    const unit = "unit" in p ? p.unit : null;
    this.inp = h("input", { id: `in-${host.attempt.id}`, class: "answer-input mono", autocomplete: "off", spellcheck: "false",
      inputmode: kind === "number" ? "decimal" : "text", placeholder: kind === "hex" ? "например 0x41" : kind === "number" ? "число" : "ответ",
      oninput: () => host.changed(), onchange: () => host.log("input", { data: { value: this.inp.value } }),
      onkeydown: (e: KeyboardEvent) => { if (e.key === "Enter") { e.preventDefault(); host.submit(); } } }) as HTMLInputElement;
    const ph = qPhoto(host.attempt);
    host.work.append(h("div", { class: `q-body ${ph ? "with-photo" : ""}` }, ph,
      h("div", { class: "answer-box" }, extra ?? null,
        h("label", { for: this.inp.id, class: "field-label" }, kind === "hex" ? "Ответ (HEX)" : kind === "number" ? "Ответ (число)" : "Ответ"),
        h("div", { class: "answer-row" }, this.inp, unit ? h("span", { class: "unit" }, unit) : null))));
    requestAnimationFrame(() => this.inp.focus({ preventScroll: true }));
  }
  response(): Response | null { return this.inp.value.trim() ? { value: this.inp.value.trim() } : null; }
  reset() { this.inp.value = ""; this.inp.classList.remove("ok", "bad"); this.host.changed(); }
  restore(resp: Response) { const v = (resp as { value?: string }).value; if (typeof v === "string") this.inp.value = v; }
  feedback(res: AnswerResult) { this.inp.classList.toggle("ok", res.result === "correct"); this.inp.classList.toggle("bad", res.result !== "correct"); }
  newAttempt(a: AttemptView) { this.host.attempt = a; this.inp.select(); }
  destroy() {}
}

/** Кадр UART 8N1: простой → старт (0) → 8 бит данных как на линии → стоп (1). Графика симулятора, не фото. */
function uartWave(bits: (0 | 1)[]): SVGElement {
  const seq: { v: 0 | 1; lab: string; cls: string }[] = [{ v: 1, lab: "", cls: "idle" }, { v: 0, lab: "старт", cls: "start" },
    ...bits.map((b, i) => ({ v: b, lab: String(i + 1), cls: "data" })), { v: 1, lab: "стоп", cls: "stop" }, { v: 1, lab: "", cls: "idle" }];
  const cw = 56, hi = 24, lo = 96, W = seq.length * cw;
  let d = `M0 ${seq[0]!.v ? hi : lo}`;
  seq.forEach((b, i) => { const y = b.v ? hi : lo; d += ` V${y} H${(i + 1) * cw}`; });
  return s("svg", { class: "uart", viewBox: `0 0 ${W} 150`, role: "img", "aria-label": `Линия UART: старт-бит, затем биты ${bits.join(" ")}, стоп-бит` },
    ...seq.map((b, i) => s("rect", { class: `u-cell u-${b.cls}`, x: i * cw, y: 10, width: cw, height: 100 })),
    ...seq.map((_, i) => s("line", { class: "u-grid", x1: i * cw, x2: i * cw, y1: 10, y2: 110 })),
    s("path", { class: "u-wave", d, fill: "none" }),
    ...seq.map((b, i) => s("text", { class: "u-lab", x: i * cw + cw / 2, y: 132, "text-anchor": "middle" }, b.lab)),
    ...seq.map((b, i) => (b.cls === "data" ? s("text", { class: "u-bit", x: i * cw + cw / 2, y: 70, "text-anchor": "middle" }, String(b.v)) : s("g", {}))),
    s("text", { class: "u-lab", x: 4, y: 20 }, "1"), s("text", { class: "u-lab", x: 4, y: 104 }, "0"));
}

class UartEngine extends InputEngine {
  constructor(host: EngineHost) {
    const p = host.attempt.payload as PayloadUart;
    super(host, h("figure", { class: "uart-box" }, uartWave(p.bits), h("figcaption", { class: "mono small muted" }, `Формат ${p.format} · снимок линии осциллографом · клетка = 1 бит`)));
  }
}


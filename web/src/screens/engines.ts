// Движки заданий (CONTRACT.md §4.5): find (T01/T02), label (T03), diag (T08), choice, match, input, uart (T06).
// Движок отвечает только за поле задания и элементы управления; проверку делает Api (сервер или демо).
import type { AnswerResult, AttemptView, Fact, PayloadChoice, PayloadDiag, PayloadFind, PayloadInput, PayloadLabel, PayloadMatch, PayloadUart, Response, ActionKind } from "../api/types.ts";
import { announce, btn, h, icon, s } from "../ui/dom.ts";
import { PhotoStage, cellOf } from "../ui/photo.ts";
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
  reset(): void;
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
  private list = h("ol", { class: "marks-list", role: "list" });
  private count = h("strong", {}, "0");
  private single: boolean;
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    const a = host.attempt;
    this.single = (a.payload as PayloadFind).mode === "single";
    this.stage = new PhotoStage({ photo: a.photo!, title: a.task.title, onTap: (x, y) => this.tap(x, y), onZoom: (z) => host.log("zoom", { zoom: +z.toFixed(2) }) });
    host.work.append(this.stage.el);
    host.controls.append(h("div", { class: "marks-head" }, h("span", { class: "caps" }, "Мои отметки: ", this.count),
      h("span", { class: "mono muted" }, this.single ? "новый клик переносит отметку" : "повторный клик снимает отметку")), this.list);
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
      announce(`Отметка ${this.stage.marks.length} в ${cellOf(x, y)}`);
    }
    this.render();
    this.host.changed();
  }
  private render() {
    this.stage.draw();
    this.count.textContent = String(this.stage.marks.length);
    this.list.replaceChildren(...this.stage.marks.map((m, i) => h("li", { class: `mk ${m.verdict ?? ""}` },
      m.verdict === "hit" ? icon("check") : m.verdict === "miss" ? icon("cross") : h("span", { class: "mk-dot", "aria-hidden": "true" }),
      h("span", { class: "mono" }, `${i + 1} · ${cellOf(m.x, m.y)}${m.verdict === "miss" ? ` · не то: ${m.zoneName ?? ""}` : m.verdict === "hit" ? ` · засчитано${m.zoneName ? `: ${m.zoneName}` : ""}` : ""}`),
      h("button", { type: "button", class: "mk-del", "aria-label": `Снять отметку ${i + 1}`, onclick: () => { this.stage.marks.splice(i, 1); this.host.log("unmark", { x: m.x, y: m.y }); this.render(); this.host.changed(); } }, icon("cross")))));
    if (!this.stage.marks.length) this.list.append(h("li", { class: "muted" }, "Пока нет. Кликни по фото (или Tab → стрелки → Enter)."));
  }
  response(): Response | null { return this.stage.marks.length ? { marks: this.stage.marks.map(({ x, y }) => ({ x, y })) } : null; }
  reset() { this.stage.marks = []; this.stage.focus = null; this.render(); this.host.changed(); }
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
class LabelEngine implements Engine {
  private stage: PhotoStage | null = null;
  private p: PayloadLabel;
  private assign: Record<string, string> = {};
  private sel: string | null = null;
  private status = h("div", { class: "lbl-status", role: "status" });
  private zonesBox = h("div", { class: "chips", role: "group", "aria-label": "Зоны на снимке" });
  private labelsBox = h("div", { class: "chips", role: "group", "aria-label": "Названия" });
  private verdict: "correct" | "wrong" | null = null;
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadLabel;
    if (host.attempt.photo) {
      this.stage = new PhotoStage({ photo: host.attempt.photo, title: host.attempt.task.title, keyboardHelp: "Зоны выбираются кнопками справа или кликом по снимку.",
        onTap: (x, y) => { const z = this.stage!.polyAt(x, y); if (z) this.select(z.id); }, onZoom: (z) => host.log("zoom", { zoom: +z.toFixed(2) }) });
      host.work.append(this.stage.el);
      requestAnimationFrame(() => this.stage!.mount());
    }
    host.controls.append(this.status,
      h("p", { class: "caps sect" }, "Зоны · выбери зону"), this.zonesBox,
      h("p", { class: "caps sect" }, "Список названий · в нём есть лишние"), this.labelsBox,
      btn("Снять подпись с зоны", { kind: "ghost", icon: "cross", cls: "sm", onclick: () => { if (this.sel) { delete this.assign[this.sel]; this.host.log("assign", { data: { zone: this.sel, label: null } }); this.render(); this.host.changed(); } } }));
    this.sel = this.p.zones[0]?.id ?? null;
    this.render();
  }
  private code(id: string): string {
    const z = this.p.zones.find((q) => q.id === id)!;
    const xs = z.poly.map((q) => q[0]), ys = z.poly.map((q) => q[1]);
    return cellOf((Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2);
  }
  private text(lid: string) { return this.p.labels.find((l) => l.id === lid)?.text ?? ""; }
  private select(id: string) { this.sel = id; this.host.log("select", { data: { zone: id } }); announce(`Выбрана зона ${this.code(id)}${this.assign[id] ? `: ${this.text(this.assign[id]!)}` : ""}`); this.render(); }
  private put(lid: string) {
    if (!this.sel) return;
    this.assign[this.sel] = lid;
    this.verdict = null;
    this.host.log("assign", { data: { zone: this.sel, label: lid } });
    announce(`${this.code(this.sel)} — ${this.text(lid)}`);
    const next = this.p.zones.find((z) => !this.assign[z.id]);
    if (next) this.sel = next.id;
    this.render();
    this.host.changed();
  }
  private render() {
    const done = this.p.zones.filter((z) => this.assign[z.id]).length;
    this.status.className = `lbl-status ${done === this.p.zones.length ? "full" : ""}`;
    this.status.replaceChildren(done === this.p.zones.length ? icon("check") : icon("edit"),
      h("strong", {}, `Подписано зон: ${done} из ${this.p.zones.length}`), h("span", { class: "mono" }, this.sel ? `выбрана: ${this.code(this.sel)}` : ""));
    this.zonesBox.replaceChildren(...this.p.zones.map((z) => h("button", { type: "button", class: `chip ${this.sel === z.id ? "on" : ""} ${this.assign[z.id] ? "has" : ""}`, "aria-pressed": String(this.sel === z.id), onclick: () => this.select(z.id) },
      h("span", { class: "mono" }, this.code(z.id)), this.assign[z.id] ? h("span", { class: "chip-sub" }, this.text(this.assign[z.id]!)) : null)));
    const used = (lid: string) => Object.values(this.assign).filter((x) => x === lid).length;
    this.labelsBox.replaceChildren(...this.p.labels.map((l) => h("button", { type: "button", class: `chip lab ${used(l.id) ? "used" : ""} ${this.sel && this.assign[this.sel] === l.id ? "on" : ""}`, onclick: () => this.put(l.id), disabled: !this.sel },
      l.text, used(l.id) ? h("span", { class: "mono cnt" }, ` ×${used(l.id)}`) : null)));
    if (this.stage) {
      this.stage.polys = this.p.zones.map((z) => ({ id: z.id, poly: z.poly, state: this.sel === z.id ? "selected" as const : this.verdict === "correct" ? "correct" as const : "idle" as const,
        label: this.assign[z.id] ? this.text(this.assign[z.id]!) : this.code(z.id) }));
      this.stage.draw();
    }
  }
  response(): Response | null { return Object.keys(this.assign).length ? { assign: { ...this.assign } } : null; }
  reset() { this.assign = {}; this.verdict = null; this.sel = this.p.zones[0]?.id ?? null; this.render(); this.host.changed(); }
  feedback(res: AnswerResult) { this.verdict = res.result === "correct" ? "correct" : "wrong"; this.render(); }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() { this.stage?.destroy(); }
}

// ===================== diag: осмотр → измерение → вывод =====================
class DiagEngine implements Engine {
  private p: PayloadDiag;
  private facts = new Map<string, Fact>();
  private factsList = h("ul", { class: "facts", role: "list" });
  private factsHead = h("p", { class: "caps sect" });
  private inspectBox = h("div", { class: "chips", role: "group", "aria-label": "Что осмотреть" });
  private steps = h("ol", { class: "steps", role: "list" });
  private note = h("p", { class: "muted small" });
  private stage: PhotoStage | null = null;
  private cause: string | null = null;
  private action: string | null = null;
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as PayloadDiag;
    const left = h("div", { class: "diag-left" },
      h("article", { class: "client-card" },
        h("p", { class: "mono caps-line" }, `ЗАЯВКА · ${host.attempt.task.type}`),
        h("h3", {}, this.p.client.name), h("p", {}, this.p.client.request),
        this.p.client.specs ? h("p", { class: "mono small" }, this.p.client.specs) : null),
      h("div", { class: "facts-head" }, this.factsHead, h("span", { class: "mono muted small" }, "растут после каждой проверки")), this.factsList);
    const mid = h("div", { class: "diag-mid" }, this.steps);
    if (host.attempt.photo) {
      this.stage = new PhotoStage({ photo: host.attempt.photo, title: "Стенд", maxZoom: 3, keyboardHelp: "Места осмотра — кнопками под фото.",
        onTap: (x, y) => {
          const f = this.stage!.fracPerPx(22);
          const pt = this.stage!.points.find((q) => Math.abs(q.x - x) < f.x && Math.abs(q.y - y) < f.y);
          if (pt) void this.look(pt.id);
        } });
      mid.append(this.stage.el);
      requestAnimationFrame(() => this.stage!.mount());
    }
    mid.append(h("p", { class: "caps sect" }, "Что осмотреть · можно всё"), this.inspectBox, this.note);
    host.work.append(left, mid);
    const radios = (name: string, title: string, opts: { id: string; text: string }[], set: (v: string) => void) => h("fieldset", { class: "radios" },
      h("legend", {}, title),
      opts.map((o) => h("label", { class: "radio" },
        h("input", { type: "radio", name: `${name}-${host.attempt.id}`, value: o.id, onchange: () => { set(o.id); host.log("select", { data: { [name]: o.id } }); this.renderSteps(); host.changed(); } }),
        h("span", {}, o.text))));
    host.controls.append(
      radios("cause", "Причина", this.p.causes, (v) => (this.cause = v)),
      radios("action", "Действие", this.p.actions, (v) => (this.action = v)),
      h("p", { class: "muted small" }, "Засчитываются верная причина и верное действие вместе."));
    this.render();
  }
  private async look(id: string) {
    if (this.facts.has(id)) { (this.factsList.querySelector(`[data-pt="${id}"]`) as HTMLElement | null)?.focus(); return; }
    try {
      const f = await this.host.inspect(id);
      this.facts.set(id, f);
      this.host.log("inspect", { data: { point: id } });
      announce(`${f.label}: ${f.text}`);
      this.render();
    } catch { announce("Осмотр не удался, повтори"); }
  }
  private render() {
    this.factsHead.textContent = `Известные факты · ${this.facts.size}`;
    this.factsList.replaceChildren(...[...this.facts.values()].map((f) => h("li", { class: `fact ${f.norm ? "ok" : "bad"}`, tabindex: "-1", "data-pt": f.pointId },
      f.norm ? icon("check") : icon("cross"),
      h("div", {}, h("strong", {}, f.label), h("p", {}, f.text), f.extra ? h("p", { class: "mono small scope" }, f.extra) : null),
      h("span", { class: "mono tag" }, f.norm ? "НОРМА" : "НЕ НОРМА"))));
    if (!this.facts.size) this.factsList.append(h("li", { class: "muted" }, "Фактов пока нет: осмотри места на стенде."));
    this.inspectBox.replaceChildren(...this.p.points.map((pt) => {
      const f = this.facts.get(pt.id);
      return h("button", { type: "button", class: `chip ${f ? (f.norm ? "has ok" : "has bad") : ""}`, onclick: () => void this.look(pt.id), "aria-label": `Осмотреть: ${pt.label}${f ? " (осмотрено)" : ""}` },
        f ? icon(f.norm ? "check" : "cross") : icon("search"), pt.label);
    }));
    this.note.textContent = `Осмотрено ${this.facts.size} из ${this.p.points.length}. Лишняя проверка отнимает время смены.`;
    if (this.stage) {
      this.stage.points = this.p.points.filter((q) => q.at).map((q) => {
        const f = this.facts.get(q.id);
        return { id: q.id, x: q.at!.x, y: q.at!.y, label: f ? `${q.label} · ${f.norm ? "норма" : "не норма"}` : q.label, state: f ? (f.norm ? "done" as const : "bad" as const) : "idle" as const };
      });
      this.stage.draw();
    }
    this.renderSteps();
  }
  private renderSteps() {
    const s1 = this.facts.size > 0, s2 = [...this.facts.values()].some((f) => f.extra) || this.facts.size >= 2, s3 = !!(this.cause && this.action);
    const st = (n: number, t: string, done: boolean, cur: boolean) => h("li", { class: `step ${done ? "done" : ""} ${cur ? "cur" : ""}` }, h("span", { class: "mono" }, `ШАГ ${n}`), h("strong", {}, t), done ? icon("check") : null);
    this.steps.replaceChildren(st(1, "Осмотр", s1, !s1), st(2, "Измерение", s2, s1 && !s2), st(3, "Вывод", s3, s1 && s2 && !s3));
  }
  response(): Response | null { return this.cause && this.action ? { cause: this.cause, action: this.action } : null; }
  reset() {
    this.cause = this.action = null;
    this.host.controls.querySelectorAll("input[type=radio]").forEach((i) => ((i as HTMLInputElement).checked = false));
    this.renderSteps(); this.host.changed();
  }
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
    if (this.p.multiple) host.controls.append(h("p", { class: "muted small" }, "Верных ответов может быть несколько."));
  }
  response(): Response | null { return this.sel.size ? { selected: [...this.sel] } : null; }
  reset() { this.sel.clear(); this.labels.forEach((l) => { l.classList.remove("on", "ok", "bad"); (l.querySelector("input") as HTMLInputElement).checked = false; l.querySelector(".opt-verdict")!.replaceChildren(); }); this.host.changed(); }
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


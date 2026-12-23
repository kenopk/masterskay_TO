// TaskView — одно задание: поле движка + панель (условие, ТАКТ, кнопки) + проверка через Api.
// Общая часть для наряда (train), бесконечного теста (endless) и аттестации (exam: без ТАКТ, справочника и отклика).
import type { Action, ActionKind, AnswerResult, Api, AttemptView, ExamAccepted, LectureRef } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { announce, badge, btn, h, icon, modal, nn, toast } from "../ui/dom.ts";
import { createEngine, layoutFor } from "./engines.ts";
import type { Engine } from "./engines.ts";
import { lectureHref } from "../ui/lecture.ts";

export type TaskViewOpts = {
  api: Api; attempt: AttemptView; container: HTMLElement;
  /** пункт лекции к заданию (участок наряда) — «Справочник» */
  lecture: LectureRef | null;
  onAnswered?: (res: AnswerResult | ExamAccepted) => void;
  onNext: () => void;
  nextAttempt: () => Promise<AttemptView | null>;
};

// мягкая пауза (макет 19): 6 ответов подряд быстрее 3 с — пауза 10 с, без санкций (флаг видит преподаватель)
const recent: number[] = [];

export class TaskView {
  private o: TaskViewOpts;
  private a: AttemptView;
  private eng: Engine;
  private t0 = performance.now();
  private actions: Action[] = [];
  private checkBtn: HTMLButtonElement;
  private takt: HTMLElement;
  private state: "answer" | "busy" | "next" = "answer";
  private exam: boolean;
  private keyHandler: (e: KeyboardEvent) => void;

  private verdictEl = h("p", { class: "task-ok", role: "status", hidden: true }, icon("check"), "Верно");
  private instr = h("p", { class: "task-instr muted" });

  constructor(o: TaskViewOpts) {
    this.o = o;
    this.a = o.attempt;
    this.exam = o.attempt.mode === "exam";
    const layout = layoutFor(this.a);
    const t = this.a.task;
    // spec п. 5: без «ЗАДАНИЕ 1 · Т01», уровня, ПК и варианта — только вопрос и строка инструкции
    const head = h("div", { class: "task-head" },
      t.draft ? badge("draft", "Черновик на проверку") : null,
      this.a.isReturn && !this.exam ? h("p", { class: "task-ret" }, icon("returns"), "Другой вариант задания") : null,
      this.verdictEl,
      h("h2", { class: "task-title", id: `tt-${this.a.id}`, tabindex: "-1" }, t.title),
      t.sub ? h("p", { class: "task-sub" }, t.sub) : null, this.instr);
    const work = h("div", { class: `task-work lay-${layout}` });
    const controls = h("div", { class: "task-controls" });
    this.takt = h("div", { class: "takt idle", role: "status", "aria-live": "polite" });
    this.checkBtn = btn(this.exam ? "Ответить" : "Проверить", { kind: "primary", iconEnd: "arrow", cls: "wide check", disabled: true, onclick: () => void this.primary() });
    const links = h("p", { class: "task-links" },
      !this.exam ? btn("Справочник", { kind: "link", onclick: () => void this.reference() }) : null,
      !this.exam ? h("span", { "aria-hidden": "true" }, "·") : null,
      btn(layout === "photo" && t.engine === "find" ? "Сбросить отметки" : "Сбросить", { kind: "link", onclick: () => { this.eng.reset(); this.log("unmark", { data: { reset: true } }); announce("Ответ сброшен"); } }));
    const foot = h("div", { class: "task-foot" }, links, this.checkBtn);
    const side = h("aside", { class: "task-side", "aria-labelledby": `tt-${this.a.id}` }, head, controls, this.exam ? null : this.takt, foot);
    o.container.replaceChildren();
    o.container.className = `task lay-${layout}`;
    if (layout === "q") o.container.append(h("div", { class: "task-q" }, head, work, controls, h("div", { class: "task-q-foot" }, this.exam ? h("span") : this.takt, foot)));
    else o.container.append(work, side);
    this.eng = createEngine({
      attempt: this.a, work, controls, exam: this.exam,
      changed: () => this.refresh(),
      log: (kind, data) => this.log(kind, data),
      inspect: async (pid) => (await o.api.inspect(this.a.id, pid)).fact,
      submit: () => void this.primary(),
    });
    const ins = t.sub ? null : this.eng.instruction?.() ?? null;
    this.instr.textContent = ins ?? "";
    this.instr.hidden = !ins;
    this.renderTakt(null);
    this.setPrimary();
    this.keyHandler = (e: KeyboardEvent) => {
      if (e.key === "Enter" && this.state === "next" && !(e.target instanceof HTMLInputElement) && !(e.target instanceof HTMLTextAreaElement)) { e.preventDefault(); this.o.onNext(); }
    };
    document.addEventListener("keydown", this.keyHandler);
  }

  destroy(): void { this.eng.destroy(); document.removeEventListener("keydown", this.keyHandler); }

  private log(kind: ActionKind, data: { x?: number; y?: number; zoom?: number; data?: object } = {}) {
    this.actions.push({ seq: this.actions.length + 1, kind, tMs: Math.round(performance.now() - this.t0), ...data });
  }
  private refresh() {
    if (this.state === "next") { this.state = "answer"; this.verdictEl.hidden = true; }
    if (this.state === "answer") this.setPrimary();
  }
  private setPrimary() {
    const lbl = this.checkBtn.querySelector(".btn-label")!;
    if (this.state === "next") { lbl.textContent = "Дальше"; this.checkBtn.disabled = false; this.checkBtn.title = "Клавиша Enter"; return; }
    const step = this.eng?.primary?.() ?? null;
    if (step) { lbl.textContent = step.label; this.checkBtn.disabled = !step.enabled; this.checkBtn.title = ""; return; }
    lbl.textContent = this.exam ? "Ответить" : "Проверить"; this.checkBtn.title = ""; this.checkBtn.disabled = !this.eng?.response();
  }

  private async primary() {
    if (this.state === "next") { this.o.onNext(); return; }
    if (this.state !== "answer") return;
    const step = this.eng.primary?.() ?? null;
    if (step) { if (step.enabled) step.run(); return; }
    const resp = this.eng.response();
    if (!resp) return;
    this.state = "busy";
    this.checkBtn.disabled = true;
    const dur = performance.now() - this.t0;
    try {
      const res = await this.o.api.answer(this.a.id, resp, this.actions);
      this.o.onAnswered?.(res);
      if ("accepted" in res) { this.o.onNext(); return; }
      recent.push(dur); if (recent.length > 6) recent.shift();
      this.eng.feedback(res);
      this.renderTakt(res);
      if (res.retry) {
        const na = await this.o.nextAttempt();
        if (na) { this.a = na; this.eng.newAttempt(na); this.actions = []; this.t0 = performance.now(); }
        this.state = "answer";
        this.setPrimary();
      } else {
        this.state = "next";
        this.verdictEl.hidden = this.exam || res.result !== "correct";
        this.setPrimary();
        this.checkBtn.focus();
      }
      if (recent.length >= 6 && recent.every((d) => d < 3000)) { recent.length = 0; await softPause(); }
    } catch (e) {
      this.state = "answer";
      this.setPrimary();
      toast(e instanceof ApiError ? e.message : "Ответ не отправлен. Проверь связь и нажми ещё раз.", "error");
    }
  }

  private renderTakt(res: AnswerResult | null) {
    if (this.exam) return;
    if (!res) {
      // до первой проверки ТАКТ молчит; после неверной попытки подсказка остаётся видна
      this.takt.hidden = !this.a.hintLevel;
      this.takt.className = "takt idle";
      this.takt.replaceChildren(h("div", { class: "takt-h" }, icon("takt"), h("strong", {}, "ТАКТ")),
        h("p", { class: "mono" }, "Попробуй ещё раз: подсказка выше остаётся в силе."));
      return;
    }
    const ok = res.result === "correct";
    this.takt.hidden = false;
    this.takt.className = `takt ${ok ? "ok" : "hint"}`;
    this.takt.replaceChildren(...nn(
      h("div", { class: "takt-h" }, icon("takt"), h("strong", {}, "ТАКТ"), h("span", { class: "mono" }, ok ? "верно" : res.requeued ? "вернётся другим вариантом" : `подсказка ${res.feedback.level} из 3`)),
      h("p", { class: "mono" }, res.feedback.text),
      res.feedback.lecture ? lectureLink(res.feedback.lecture) : null));
    announce(`${ok ? "Верно. " : ""}${res.feedback.text}`);
  }

  private async reference() {
    const l = this.o.lecture;
    this.log("select", { data: { reference: true } });
    if (l?.lectureId) { window.open(lectureHref(l.lectureId, l.anchor), "_blank", "noopener"); return; }
    await modal({ title: "Справочник", body: h("div", {},
      l ? h("p", {}, "Пункт лекции к этому заданию: ", l.url ? h("a", { href: l.url, target: "_blank", rel: "noopener" }, l.label) : h("strong", {}, l.label)) : h("p", {}, "Для этого задания пункт лекции ещё не указан."),
      h("p", { class: "muted small" }, "Справочник открывать можно: это не штраф.")),
      actions: [{ label: "Закрыть", value: "cancel", kind: "primary" }] });
  }
}

/** Ссылка на лекцию (ТАКТ, итог аттестации): открывает читалку на нужном пункте в новой вкладке, чтобы не потерять задание. */
export function lectureLink(l: LectureRef, newTab = true): HTMLElement {
  if (l.lectureId) return h("a", { class: "lecture mono", href: lectureHref(l.lectureId, l.anchor), target: newTab ? "_blank" : null, rel: newTab ? "noopener" : null }, icon("book"), l.label.replace(/,?\s*п\.\s*\[\?\]/, ""));
  return l.url ? h("a", { class: "lecture mono", href: l.url, target: "_blank", rel: "noopener" }, icon("book"), l.label)
    : h("p", { class: "lecture mono" }, icon("book"), l.label.replace(/,?\s*п\.\s*\[\?\]/, ""));
}
/** Мягкая пауза 10 с (макет 19): без снятия баллов и блокировки. */
export async function softPause(): Promise<void> {
  let left = 10;
  const num = h("span", { class: "pause-num" }, String(left));
  const p = modal({
    title: "Давай чуть медленнее", cls: "soft-pause",
    body: h("div", {},
      h("div", { class: "pause-ring", role: "timer", "aria-label": "Пауза 10 секунд" }, num, h("span", { class: "mono small" }, "секунд")),
      h("p", {}, "Последние 6 ответов — быстрее 3 секунд. Так задание не успеть прочитать. Перечитай условие и посмотри на фото ещё раз."),
      h("p", { class: "note" }, icon("flag"), "Преподаватель увидит отметку «быстрые ответы» и поговорит на паре. Баллы не снимаются, наряд не блокируется."),
      h("p", { class: "muted small" }, "Esc и «Перечитать» закрывают паузу сразу; «Продолжить» откроется через 10 с.")),
    actions: [{ label: "Перечитать задание", value: "reread", icon: "eye" }, { label: "Продолжить · 10 с", value: "go", kind: "primary", icon: "clock", disabled: true }],
    onOpen: (d) => {
      const go = d.querySelector('[data-value="go"]') as HTMLButtonElement;
      const tick = setInterval(() => {
        left--;
        num.textContent = String(Math.max(0, left));
        go.querySelector(".btn-label")!.textContent = left > 0 ? `Продолжить · ${left} с` : "Продолжить";
        if (left <= 0) { clearInterval(tick); go.disabled = false; }
      }, 1000);
      d.addEventListener("close", () => clearInterval(tick));
    },
  });
  await p;
}

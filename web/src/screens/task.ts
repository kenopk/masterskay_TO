// TaskView — одно задание: поле движка + панель (условие, ТАКТ, кнопки) + проверка через Api.
// Общая часть для работы (train), бесконечного теста (endless) и аттестации (exam: без ТАКТ, справочника и отклика).
// §13.1: выбранный ответ сохраняется черновиком на сервере (Назад/Вперёд, перезагрузка, другое устройство);
// в аттестации черновик и есть ответ до «Сдать аттестацию».
import type { Action, ActionKind, AnswerResult, Api, AttemptView, LectureRef, Response, RunState, TaskBundle } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { announce, badge, btn, h, icon, modal, nn, rich, toast } from "../ui/dom.ts";
import { ResultToast } from "../ui/result-toast.ts";
import { createEngine, layoutFor } from "./engines.ts";
import type { Engine } from "./engines.ts";
import { lectureHref } from "../ui/lecture.ts";

export type TaskViewOpts = {
  api: Api; bundle: TaskBundle; container: HTMLElement;
  /** пункт лекции к заданию (участок работы) — «Справочник» */
  lecture: LectureRef | null;
  onAnswered?: (res: AnswerResult) => void;
  /** работа: «Дальше» после проверки; аттестация: «Дальше» к следующему номеру */
  onNext: () => void;
  /** черновик сохранён — обновить полоску номеров */
  onRun?: (run: RunState) => void;
  /** аттестация: это последний номер — главная кнопка «Сдать аттестацию» */
  examLast?: boolean;
  onSubmit?: () => void;
};

// мягкая пауза (макет 19): 6 ответов подряд быстрее 3 с — пауза 10 с, без санкций (флаг видит преподаватель)
const recent: number[] = [];
const SAVE_MS = 400;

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
  private saveTimer: ReturnType<typeof setTimeout> | null = null;
  private saved: string;
  private saving: Promise<void> = Promise.resolve();
  private savedNote = h("span", { class: "draft-note muted small", "aria-live": "polite" });

  private verdictEl = h("p", { class: "task-ok", role: "status", hidden: true }, icon("check"), "Верно");
  private instr = h("p", { class: "task-instr muted" });
  private resToast: ResultToast | null = null;

  constructor(o: TaskViewOpts) {
    this.o = o;
    this.a = o.bundle.attempt;
    this.exam = this.a.mode === "exam";
    const layout = layoutFor(this.a);
    const t = this.a.task;
    // spec п. 5: без «ЗАДАНИЕ 1 · Т01», уровня, ПК и варианта — только вопрос и строка инструкции
    const head = h("div", { class: "task-head" },
      t.draft ? badge("draft", "Черновик на проверку") : null,
      // правка 30.12: обязательный вопрос — одинаковый у всех; ошибка с первой попытки → работа не зачтена
      t.mandatory && !this.exam ? h("p", { class: "task-mand" }, badge("mandatory", "Обязательный вопрос"),
        /обязательн/i.test(t.sub ?? "") ? null : h("span", { class: "muted small" }, "Ответь с первой попытки — без этого работа не будет зачтена.")) : null,
      this.a.isReturn && !this.exam ? h("p", { class: "task-ret" }, icon("returns"), "Другой вариант задания") : null,
      this.verdictEl,
      h("h2", { class: "task-title", id: `tt-${this.a.id}`, tabindex: "-1" }, rich(t.title)),
      t.sub ? h("p", { class: "task-sub" }, rich(t.sub)) : null, this.instr);
    const work = h("div", { class: `task-work lay-${layout}` });
    // labs-spec п. 0: итог проверки — поверх фото вверху справа (во всех заданиях с фото)
    this.resToast = layout === "q" ? null : new ResultToast(work);
    const controls = h("div", { class: "task-controls" });
    this.takt = h("div", { class: "takt idle", role: "status", "aria-live": "polite" });
    this.checkBtn = btn(this.examLabel(), { kind: "primary", iconEnd: this.exam && o.examLast ? "check" : "arrow", cls: "wide check", disabled: !this.exam, onclick: () => void this.primary() });
    const links = h("p", { class: "task-links" },
      !this.exam ? btn("Справочник", { kind: "link", onclick: () => void this.reference() }) : null,
      !this.exam ? h("span", { "aria-hidden": "true" }, "·") : null,
      btn(layout === "photo" && t.engine === "find" ? "Сбросить отметки" : "Сбросить", { kind: "link", onclick: () => { this.eng.reset(); this.log("unmark", { data: { reset: true } }); announce("Ответ сброшен"); } }),
      this.savedNote);
    // правка 23.12 (13:15): кнопка сверху — вровень с верхом ТАКТ, «Справочник · Сбросить» под ней
    const foot = h("div", { class: "task-foot" }, this.checkBtn, links);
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
      locate: (x, y) => o.api.locate(this.a.id, x, y),
      submit: () => void this.primary(),
    });
    // §13.1: восстановить осмотр (diag) и черновик
    const b = o.bundle;
    if (b.inspected?.length && "restoreFacts" in this.eng) (this.eng as Engine & { restoreFacts(f: TaskBundle["inspected"]): void }).restoreFacts(b.inspected);
    if (b.draft) this.eng.restore(b.draft);
    this.saved = JSON.stringify(b.draft ?? null);
    const ins = t.sub ? null : this.eng.instruction?.() ?? null;
    this.instr.textContent = ins ?? "";
    this.instr.hidden = !ins;
    this.renderTakt(null, b.prev);
    this.setPrimary();
    this.keyHandler = (e: KeyboardEvent) => {
      if (e.key === "Enter" && this.state === "next" && !(e.target instanceof HTMLInputElement) && !(e.target instanceof HTMLTextAreaElement)) { e.preventDefault(); this.o.onNext(); }
    };
    document.addEventListener("keydown", this.keyHandler);
  }

  get attemptId(): number { return this.a.id; }
  destroy(): void { void this.flush(); this.eng.destroy(); this.resToast?.destroy(); document.removeEventListener("keydown", this.keyHandler); }

  private examLabel(): string { return this.o.examLast ? "Сдать аттестацию" : "Дальше"; }
  private log(kind: ActionKind, data: { x?: number; y?: number; zoom?: number; data?: object } = {}) {
    this.actions.push({ seq: this.actions.length + 1, kind, tMs: Math.round(performance.now() - this.t0), ...data });
  }
  private refresh() {
    if (this.state === "next") { this.state = "answer"; this.verdictEl.hidden = true; }
    if (this.state === "answer") { this.setPrimary(); this.scheduleSave(); }
  }
  private draftNow(): Response | null { return this.eng.draft ? this.eng.draft() : this.eng.response(); }
  private scheduleSave() {
    if (this.saveTimer) clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => void this.flush(), SAVE_MS);
  }
  /** Сохранить черновик сейчас (перед переходом к другому заданию, сдачей, уходом со страницы). */
  flush(): Promise<void> {
    if (this.saveTimer) { clearTimeout(this.saveTimer); this.saveTimer = null; }
    if (this.state !== "answer") return this.saving;
    const d = this.draftNow();
    const key = JSON.stringify(d);
    if (key === this.saved) return this.saving;
    this.saved = key;
    const id = this.a.id;
    this.saving = this.saving.then(async () => {
      try {
        const r = await this.o.api.saveDraft(id, d);
        this.savedNote.textContent = d ? (this.exam ? "Ответ сохранён" : "Черновик сохранён") : "";
        this.o.onRun?.(r.run);
      } catch (e) {
        this.saved = "";  // повторим при следующем изменении
        if (e instanceof ApiError && e.code === "conflict") toast(e.message, "error");
      }
    });
    return this.saving;
  }
  private setPrimary() {
    const lbl = this.checkBtn.querySelector(".btn-label")!;
    if (this.state === "next") { lbl.textContent = "Дальше"; this.checkBtn.disabled = false; this.checkBtn.title = "Клавиша Enter"; return; }
    const step = this.eng?.primary?.() ?? null;
    if (step) { lbl.textContent = step.label; this.checkBtn.disabled = !step.enabled; this.checkBtn.title = ""; return; }
    this.checkBtn.title = "";
    if (this.exam) { lbl.textContent = this.examLabel(); this.checkBtn.disabled = false; return; }
    lbl.textContent = "Проверить"; this.checkBtn.disabled = !this.eng?.response();
  }

  private async primary() {
    if (this.state === "next") { this.o.onNext(); return; }
    if (this.state !== "answer") return;
    const step = this.eng.primary?.() ?? null;
    if (step) { if (step.enabled) step.run(); return; }
    if (this.exam) {
      await this.flush();
      if (this.o.examLast) this.o.onSubmit?.(); else this.o.onNext();
      return;
    }
    const resp = this.eng.response();
    if (!resp) return;
    if (this.saveTimer) { clearTimeout(this.saveTimer); this.saveTimer = null; }
    this.state = "busy";
    this.checkBtn.disabled = true;
    const dur = performance.now() - this.t0;
    try {
      await this.saving;
      const res = await this.o.api.answer(this.a.id, resp, this.actions);
      if ("accepted" in res) { this.o.onNext(); return; }
      this.o.onAnswered?.(res);
      recent.push(dur); if (recent.length > 6) recent.shift();
      this.eng.feedback(res);
      this.renderTakt(res);
      this.resToast?.show(res);
      if (res.retry) {
        // ошибка: тот же экземпляр, новая попытка; прежний ответ сервер оставил черновиком
        const nb = await this.o.api.openTask(this.a.runId, this.a.task.no);
        if ("attempt" in nb) { this.a = nb.attempt; this.eng.newAttempt(nb.attempt); this.actions = []; this.t0 = performance.now(); this.saved = JSON.stringify(nb.draft ?? null); }
        this.state = "answer";
        this.setPrimary();
      } else {
        this.state = "next";
        this.verdictEl.hidden = res.result !== "correct";
        this.setPrimary();
        this.checkBtn.focus();
      }
      this.savedNote.textContent = "";
      if (recent.length >= 6 && recent.every((d) => d < 3000)) { recent.length = 0; await softPause(); }
    } catch (e) {
      this.state = "answer";
      this.setPrimary();
      toast(e instanceof ApiError ? e.message : "Ответ не отправлен. Проверь связь и нажми ещё раз.", "error");
    }
  }

  private renderTakt(res: AnswerResult | null, prev?: TaskBundle["prev"]) {
    if (this.exam) return;
    if (!res) {
      // до первой проверки ТАКТ молчит; после неверной попытки подсказка остаётся видна (и после Назад/Вперёд)
      const fb = prev && prev.result !== "correct" ? prev.feedback : null;
      this.takt.hidden = !this.a.hintLevel && !fb;
      this.takt.className = `takt ${fb ? "hint" : "idle"}`;
      this.takt.replaceChildren(...nn(h("div", { class: "takt-h" }, icon("takt"), h("strong", {}, "ТАКТ"),
        fb ? h("span", { class: "mono" }, prev!.requeued ? "другой вариант" : `подсказка ${fb.level} из 3`) : null),
        h("p", { class: "mono" }, fb ? fb.text : "Попробуй ещё раз: подсказка выше остаётся в силе."),
        fb?.lecture ? lectureLink(fb.lecture) : null));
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
      h("p", { class: "note" }, icon("flag"), "Преподаватель увидит отметку «быстрые ответы» и поговорит на паре. Баллы не снимаются, работа не блокируется."),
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

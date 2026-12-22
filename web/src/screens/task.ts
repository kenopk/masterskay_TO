// TaskView — одно задание: поле движка + панель (условие, ТАКТ, кнопки) + проверка через Api.
// Общая часть для наряда (train), бесконечного теста (endless) и аттестации (exam: без ТАКТ, справочника и отклика).
import type { Action, ActionKind, AnswerResult, Api, AttemptView, ExamAccepted, LectureRef } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { announce, btn, h, icon, modal, nn, pad3, toast } from "../ui/dom.ts";
import { TYPE_NAMES, createEngine, layoutFor } from "./engines.ts";
import type { Engine } from "./engines.ts";
import { rememberPhoto } from "./atlas-store.ts";

export type TaskViewOpts = {
  api: Api; attempt: AttemptView; container: HTMLElement;
  lecture: LectureRef | null;
  context?: string;                         // «Наряд 1.3 «Плата: что куда»» — для атласа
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
  private ladder: HTMLElement;
  private state: "answer" | "busy" | "next" = "answer";
  private exam: boolean;
  private keyHandler: (e: KeyboardEvent) => void;

  constructor(o: TaskViewOpts) {
    this.o = o;
    this.a = o.attempt;
    this.exam = o.attempt.mode === "exam";
    if (this.a.photo) rememberPhoto(this.a.photo, o.context ?? "");
    const layout = layoutFor(this.a);
    const t = this.a.task;
    const head = h("div", { class: "task-head" },
      h("p", { class: "mono caps-line" }, `ЗАДАНИЕ ${t.no} · ${t.type} «${TYPE_NAMES[t.type] ?? t.type}»`, this.a.isReturn ? " · ВОЗВРАТ" : ""),
      h("div", { class: "tags" }, h("span", { class: "tagbox mono", title: "Уровень" }, `[${t.level}]`), t.pk.map((p) => h("span", { class: "tagbox mono" }, p)),
        h("span", { class: "tagbox mono" }, `ВАРИАНТ ${pad3(this.a.variant)}`)),
      h("h2", { class: "task-title", id: `tt-${this.a.id}` }, t.title),
      t.sub ? h("p", { class: "task-sub" }, t.sub) : null);
    const work = h("div", { class: `task-work lay-${layout}` });
    const controls = h("div", { class: "task-controls" });
    this.takt = h("div", { class: "takt idle", role: "status", "aria-live": "polite" });
    this.ladder = h("div", { class: "ladder", "aria-hidden": "true" });
    this.checkBtn = btn(this.exam ? "Ответить" : layout === "diag" ? "Проверить вывод" : "Проверить", { kind: layout === "photo" ? "accent" : "primary", iconEnd: "arrow", cls: "wide check", disabled: true, onclick: () => void this.primary() });
    const secondary = h("div", { class: "task-btns" },
      !this.exam ? btn("Справочник", { icon: "book", onclick: () => void this.reference() }) : null,
      btn("Сбросить", { icon: "reset", onclick: () => { this.eng.reset(); this.log("unmark", { data: { reset: true } }); announce("Ответ сброшен"); } }));
    const side = h("aside", { class: "task-side", "aria-labelledby": `tt-${this.a.id}` }, head, controls,
      this.exam ? null : this.ladder, this.exam ? h("p", { class: "muted small exam-note" }, "Аттестация: ТАКТ, справочник и отклик «верно / неверно» выключены. Ответ можно изменить до «Ответить».") : this.takt,
      secondary, this.checkBtn);
    o.container.replaceChildren();
    o.container.className = `task lay-${layout}`;
    if (layout === "q") o.container.append(h("div", { class: "task-q" }, head, work, controls, h("div", { class: "task-q-foot" }, this.exam ? h("p", { class: "muted small" }, "Аттестация: отклик после «Сдать».") : this.takt, h("div", { class: "task-q-btns" }, secondary, this.checkBtn))));
    else o.container.append(work, side);
    this.eng = createEngine({
      attempt: this.a, work, controls, exam: this.exam,
      changed: () => this.refresh(),
      log: (kind, data) => this.log(kind, data),
      inspect: async (pid) => (await o.api.inspect(this.a.id, pid)).fact,
      submit: () => void this.primary(),
    });
    this.renderTakt(null);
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
    if (this.state === "next") { this.state = "answer"; this.setPrimary(); }
    if (this.state === "answer") this.checkBtn.disabled = !this.eng.response();
  }
  private setPrimary() {
    const lbl = this.checkBtn.querySelector(".btn-label")!;
    if (this.state === "next") { lbl.textContent = "Дальше"; this.checkBtn.disabled = false; this.checkBtn.title = "Клавиша Enter"; }
    else { lbl.textContent = this.exam ? "Ответить" : this.a.task.engine === "diag" ? "Проверить вывод" : "Проверить"; this.checkBtn.title = ""; this.checkBtn.disabled = !this.eng.response(); }
  }

  private async primary() {
    if (this.state === "next") { this.o.onNext(); return; }
    if (this.state !== "answer") return;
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
    const lvl = res?.feedback.level ?? this.a.hintLevel ?? 0;
    const labels = ["1 · что отмечено", "2 · зона поиска", "3 · пункт лекции"];
    this.ladder.replaceChildren(...labels.map((l, i) => h("span", { class: `lad ${lvl > i && res?.result !== "correct" ? "on" : ""}` }, h("i", {}), h("span", { class: "mono" }, l))));
    if (!res) {
      this.takt.className = "takt idle";
      this.takt.replaceChildren(h("div", { class: "takt-h" }, icon("takt"), h("strong", {}, "ТАКТ"), h("span", { class: "mono" }, "ждёт")),
        h("p", { class: "mono" }, this.a.hintLevel ? "Попробуй ещё раз: подсказка выше остаётся в силе." : "Отметь ответ и нажми «Проверить». Ошибка не страшна: подскажу в три шага."));
      return;
    }
    const ok = res.result === "correct";
    this.takt.className = `takt ${ok ? "ok" : "hint"}`;
    this.takt.replaceChildren(...nn(
      h("div", { class: "takt-h" }, icon("takt"), h("strong", {}, "ТАКТ"), h("span", { class: "mono" }, ok ? "верно" : res.requeued ? "вернётся другим вариантом" : `подсказка ${res.feedback.level} из 3`)),
      h("p", { class: "mono" }, res.feedback.text),
      res.feedback.lecture ? lectureLink(res.feedback.lecture) : null));
    announce(`${ok ? "Верно. " : ""}${res.feedback.text}`);
  }

  private async reference() {
    const l = this.o.lecture;
    await modal({ title: "Справочник", body: h("div", {},
      l ? h("p", {}, "Пункт лекции к этому заданию: ", l.url ? h("a", { href: l.url, target: "_blank", rel: "noopener" }, l.label) : h("strong", {}, l.label)) : h("p", {}, "Для этого задания пункт лекции ещё не указан."),
      h("p", { class: "muted small" }, "Лекции курса — в СДО колледжа. Справочник открывать можно: это не штраф, преподаватель видит только факт открытия.")),
      actions: [{ label: "Закрыть", value: "cancel", kind: "primary" }] });
    this.log("select", { data: { reference: true } });
  }
}

export function lectureLink(l: LectureRef): HTMLElement {
  return l.url ? h("a", { class: "lecture mono", href: l.url, target: "_blank", rel: "noopener" }, icon("book"), l.label)
    : h("p", { class: "lecture mono" }, icon("book"), l.label);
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

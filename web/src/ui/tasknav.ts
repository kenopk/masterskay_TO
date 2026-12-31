// §13: навигация по заданиям (← Назад · Задание N из M · Вперёд → + сегменты-кнопки) и таймер полосы задания.
// Таймер считает остаток от leftSec сервера и performance.now() (часы браузера не участвуют).
import type { Slot, SlotStatus, Timer } from "../api/types.ts";
import { h, icon } from "./dom.ts";

const SLOT_WORDS: Record<SlotStatus, string> = {
  todo: "без ответа", draft: "ответ выбран, не проверен", retry: "ошибка — ответь ещё раз", solved: "решено верно", answered: "есть ответ",
};

export type NavOpts = { label: string; onGo: (no: number) => void;
  /** §28: показывать «Осталось ответить на N вопросов» (работа — да; аттестация — нет, у неё своё «Сдать») */
  textRule?: boolean };

/** «← Назад · Задание N из M · Вперёд →» и полоска из кнопок-сегментов. */
export class TaskNav {
  readonly el: HTMLElement;
  private prev: HTMLButtonElement;
  private next: HTMLButtonElement;
  private no = h("strong", { class: "task-no", "aria-live": "polite" });
  private segs = h("div", { class: "nav-segs", role: "group" });
  /** правка 30.12: строка про обязательные вопросы под полоской (нет обязательных — скрыта) */
  private mand = h("p", { class: "nav-mand", hidden: true });
  private cur = 1;
  private slots: Slot[] = [];
  private o: NavOpts;
  constructor(o: NavOpts) {
    this.o = o;
    this.prev = h("button", { type: "button", class: "nav-step", "aria-label": "Предыдущее задание", title: "Назад (←)", onclick: () => this.go(this.cur - 1) }, icon("back"), h("span", { class: "nav-step-l" }, "Назад")) as HTMLButtonElement;
    this.next = h("button", { type: "button", class: "nav-step", "aria-label": "Следующее задание", title: "Вперёд (→)", onclick: () => this.go(this.cur + 1) }, h("span", { class: "nav-step-l" }, "Вперёд"), icon("arrow")) as HTMLButtonElement;
    this.segs.setAttribute("aria-label", o.label);
    this.el = h("div", { class: "run-prog nav" }, h("div", { class: "nav-row" }, this.prev, this.no, this.next), h("div", { class: "seg-box" }, this.segs), this.mand);
  }
  get current(): number { return this.cur; }
  get count(): number { return this.slots.length; }
  private go(no: number) { if (no >= 1 && no <= this.slots.length && no !== this.cur) this.o.onGo(no); }
  set(slots: Slot[], cur: number | null, title?: string) {
    this.slots = slots;
    if (cur != null) this.cur = cur;
    const n = slots.length;
    this.no.textContent = title ?? `Задание ${this.cur} из ${n}`;
    this.prev.disabled = cur == null || this.cur <= 1;
    this.next.disabled = cur == null || this.cur >= n;
    this.segs.classList.toggle("many", n > 12);
    // правка 31.12 (§27): больше 60 заданий — полоса в одну строку с прокруткой внутри себя (раньше — рядами, верх рос)
    this.segs.classList.toggle("lots", n > 60);
    this.segs.replaceChildren(...slots.map((s) => {
      const here = cur != null && s.no === this.cur;
      const m = (s.text ? " · вопрос" : "") + (s.mandatory ? ` · обязательный${s.firstOk === false ? ", была ошибка — работа не будет зачтена" : s.firstOk ? ", с первой попытки" : ""}` : "");
      return h("button", { type: "button", class: `nseg nseg-${s.status}${here ? " nseg-cur" : ""}${s.mandatory ? " nseg-mand" : ""}${s.firstOk === false ? " nseg-mfail" : ""}`,
        "aria-current": here ? "step" : null,
        "aria-label": `Задание ${s.no}: ${SLOT_WORDS[s.status]}${m}`, title: `${s.no} · ${SLOT_WORDS[s.status]}${m}`, onclick: () => this.go(s.no) },
        s.status === "retry" ? icon("returns") : null);
    }));
    if (n > 60) this.centerCurrent();
    const ms = slots.filter((x) => x.mandatory);
    const left = this.o.textRule === false ? [] : textLeft(slots);
    this.mand.hidden = !ms.length && !left.length;
    let bad: number[] = [];
    const leftPart = left.length ? `№ ${noRange(left)} — без ответа работу не закончить (можно и неверно).` : "";
    let mandPart = "";
    if (ms.length) {
      const ok = ms.filter((x) => x.firstOk === true).length;
      bad = ms.filter((x) => x.firstOk === false).map((x) => x.no);
      mandPart = `Обязательные — № ${noRange(ms.map((x) => x.no))}: без них работа не зачтена. С первой попытки ${ok} из ${ms.length}`
        + (bad.length ? `, с ошибкой № ${bad.join(", ")}.` : ".");
    }
    if (!this.mand.hidden) {
      // §27: строка в одну линию (обрезается «…»), полный текст — при наведении и для диктора
      this.mand.title = [left.length ? `${leftText(left.length)}: ${leftPart}` : "", mandPart].filter(Boolean).join(" ");
      // §28: «Осталось ответить на N вопросов →» — кнопка к первому неотвеченному текстовому вопросу (не текущему)
      const first = left.find((x) => x !== this.cur) ?? left[0];
      const jump = first != null ? h("button", { type: "button", class: "nav-left", title: `Перейти к вопросу № ${first}`,
        "aria-label": `${leftText(left.length)}. Перейти к вопросу № ${first}`, onclick: () => this.go(first) }, `${leftText(left.length)} →`) : null;
      this.mand.replaceChildren(h("span", { class: "nav-mand-k" }, "!"), ...(jump ? [jump] : []), h("span", {}, [leftPart, mandPart].filter(Boolean).join(" ")));
      this.mand.classList.toggle("bad", bad.length > 0);
      this.mand.classList.toggle("has-left", left.length > 0);
    }
  }
  /** Текущий сегмент — в середину прокручиваемой полосы (только сама полоса, страница не двигается). */
  private centerCurrent() {
    const run = () => {
      const c = this.segs.querySelector<HTMLElement>(".nseg-cur");
      if (!c || !this.segs.clientWidth) return;
      const left = c.offsetLeft - (this.segs.clientWidth - c.offsetWidth) / 2;   // полоса — offsetParent (position: relative)
      this.segs.scrollTo({ left: Math.max(0, left), behavior: "auto" });
    };
    run();
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(run);
  }
  /** Клавиатура ←/→, когда фокус не в поле ввода, не в группе переключателей и не на фото (там стрелки свои). */
  static keyTarget(e: KeyboardEvent): boolean {
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.defaultPrevented) return false;
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return false;
    if (document.querySelector("dialog[open]")) return false;
    const t = e.target instanceof Element ? e.target : null;
    return !t?.closest("input, textarea, select, [contenteditable=''], [contenteditable='true'], [role=application], [role=radiogroup], [role=slider], .code-cells");
  }
}

/** §28: номера текстовых вопросов без ответа (работа — нет проверенного ответа, аттестация — нет ответа вовсе). */
export function textLeft(slots: Slot[]): number[] {
  return slots.filter((x) => x.text && (x.status === "todo" || x.status === "draft")).map((x) => x.no);
}
/** «Осталось ответить на 1 вопрос / 3 вопроса / 12 вопросов» */
export function leftText(n: number): string {
  const w = n % 10 === 1 && n % 100 !== 11 ? "вопрос" : [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? "вопроса" : "вопросов";
  return `Осталось ответить на ${n} ${w}`;
}

/** 25, 26, 27, 30 → «25–27, 30» */
export function noRange(nos: number[]): string {
  const out: string[] = [];
  for (let i = 0; i < nos.length; i++) {
    let j = i;
    while (j + 1 < nos.length && nos[j + 1] === nos[j]! + 1) j++;
    out.push(j > i + 1 ? `${nos[i]}–${nos[j]}` : j === i + 1 ? `${nos[i]}, ${nos[j]}` : String(nos[i]));
    i = j;
  }
  return out.join(", ");
}

const two = (n: number) => String(n).padStart(2, "0");
export function fmtLeft(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const hh = Math.floor(s / 3600), mm = Math.floor((s % 3600) / 60), ss = s % 60;
  return hh ? `${hh}:${two(mm)}:${two(ss)}` : `${two(mm)}:${two(ss)}`;
}
const minutesWord = (n: number) => (n % 10 === 1 && n % 100 !== 11 ? "минута" : [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? "минуты" : "минут");
const leftWord = (n: number) => (n % 10 === 1 && n % 100 !== 11 ? "Осталась" : "Осталось");

/** Таймер в полосе задания: мм:сс; за минуту до конца — предупреждение цветом (без мигания);
 *  для экранного диктора — раз в минуту и в начале последней минуты (aria-live polite). */
export class TimerView {
  readonly el: HTMLElement;
  private val = h("span", { class: "tmr-val mono" });
  private sub = h("span", { class: "tmr-sub" });
  private live = h("span", { class: "sr-only", "aria-live": "polite" });
  private left: number | null = null;
  private t0 = 0;
  private iv: ReturnType<typeof setInterval> | null = null;
  private lastMin = -1;
  private fired = false;
  private timer: Timer | null = null;
  private onExpire: (() => void) | null;
  private exam: boolean;
  constructor(opts: { exam?: boolean; onExpire?: () => void } = {}) {
    this.exam = !!opts.exam;
    this.onExpire = opts.onExpire ?? null;
    this.el = h("div", { class: "tmr", hidden: true, role: "timer", "aria-label": "Время на выполнение" }, icon("clock"), h("span", { class: "tmr-body" }, this.val, this.sub), this.live);
  }
  set(t: Timer | null | undefined) {
    this.timer = t ?? null;
    if (!t) { this.el.hidden = true; this.stop(); return; }
    this.el.hidden = false;
    // остаток со знаком — по двум отметкам времени сервера (срок и «сейчас» сервера); часы браузера не участвуют
    this.left = t.leftSec == null ? null : (Date.parse(t.deadline) - Date.parse(t.serverNow)) / 1000;
    this.t0 = performance.now();
    if (this.left != null && !this.iv) this.iv = setInterval(() => this.tick(), 1000);
    if (this.left == null) this.stop();
    this.tick();
  }
  private stop() { if (this.iv) { clearInterval(this.iv); this.iv = null; } }
  destroy() { this.stop(); }
  private tick() {
    const t = this.timer;
    if (!t) return;
    const left = this.left == null ? null : this.left - (performance.now() - this.t0) / 1000;
    const over = left != null ? left <= 0 : t.over;
    this.el.classList.toggle("tmr-low", !over && left != null && left <= 60);
    this.el.classList.toggle("tmr-over", over);
    if (!over && left != null) {
      this.val.textContent = fmtLeft(Math.ceil(left));
      this.sub.textContent = t.limitMin ? `из ${t.limitMin} мин` : "до конца";
      const m = Math.ceil(left / 60);
      if (m !== this.lastMin) {
        if (this.lastMin !== -1 || m <= 1) this.live.textContent = `${leftWord(m)} ${m} ${minutesWord(m)}`;
        this.lastMin = m;
      }
      return;
    }
    const overMin = left != null ? Math.max(1, Math.ceil(-left / 60)) : t.overMin;  // как over_min сервера: вверх
    this.val.textContent = "Время вышло";
    this.sub.textContent = this.exam ? "ответы сданы" : overMin ? `+${overMin} мин` : "";
    if (left != null && !this.fired) {
      this.fired = true;
      this.live.textContent = this.exam ? "Время вышло. Аттестация сдаётся." : "Время вышло. Работу можно закончить, преподаватель увидит превышение.";
      this.onExpire?.();
    }
  }
}

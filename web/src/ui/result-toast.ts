// Уведомление итога проверки поверх фото (design/lead/labs-spec.md п. 0): вверху справа, тёмный фон, ~10 с,
// пауза таймера при наведении/фокусе, кнопка «Закрыть», aria-live polite. Сама карточка не мешает кликам по фото
// (pointer-events: none, кроме кнопки). Анимация — только CSS; при prefers-reduced-motion её нет (app.css).
import type { AnswerResult } from "../api/types.ts";
import { h, icon } from "./dom.ts";

export const RESULT_TOAST_MS = 10_000;

export class ResultToast {
  readonly el: HTMLElement;
  private head = h("p", { class: "rt-head mono" });
  private text = h("p", { class: "rt-text" });
  private timer: ReturnType<typeof setTimeout> | null = null;
  private left = RESULT_TOAST_MS;
  private started = 0;
  constructor(host: HTMLElement) {
    const close = h("button", { type: "button", class: "rt-close", "aria-label": "Закрыть уведомление", title: "Закрыть", onclick: () => this.hide() }, icon("cross"));
    this.el = h("div", { class: "rt", role: "status", "aria-live": "polite", "aria-atomic": "true", hidden: true }, h("div", { class: "rt-body" }, this.head, this.text), close);
    this.el.addEventListener("mouseenter", () => this.pause());
    this.el.addEventListener("mouseleave", () => this.resume());
    this.el.addEventListener("focusin", () => this.pause());
    this.el.addEventListener("focusout", () => this.resume());
    host.classList.add("has-rt");
    host.append(this.el);
  }
  show(res: AnswerResult): void {
    const ok = res.result === "correct";
    const kind = ok ? "ok" : res.requeued ? "ret" : "hint";
    this.el.className = `rt rt-${kind}`;
    this.head.replaceChildren(icon(ok ? "check" : res.requeued ? "returns" : "takt"),
      ok ? "Верно" : res.requeued ? "Вернётся другим вариантом" : res.result === "partial" ? `Частично · подсказка ${res.feedback.level} из 3` : `Неверно · подсказка ${res.feedback.level} из 3`);
    this.text.textContent = res.feedback.text;
    this.el.hidden = false;
    // перезапуск анимации появления
    this.el.classList.remove("rt-in"); void this.el.offsetWidth; this.el.classList.add("rt-in");
    this.left = RESULT_TOAST_MS;
    this.resume();
  }
  private pause(): void {
    if (!this.timer) return;
    clearTimeout(this.timer); this.timer = null;
    this.left -= performance.now() - this.started;
  }
  private resume(): void {
    if (this.el.hidden || this.timer) return;
    this.started = performance.now();
    this.timer = setTimeout(() => this.hide(), Math.max(1500, this.left));
  }
  hide(): void {
    if (this.timer) { clearTimeout(this.timer); this.timer = null; }
    this.el.hidden = true;
  }
  destroy(): void { this.hide(); this.el.remove(); }
}

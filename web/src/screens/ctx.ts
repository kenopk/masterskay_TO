// Общий контекст экрана. Экраны работают только через интерфейс Api (CONTRACT.md §3).
import type { Api, Me } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { btn, h } from "../ui/dom.ts";

export type Params = Record<string, string>;
export type Ctx = {
  api: Api; me: Me | null; params: Params; query: URLSearchParams; root: HTMLElement;
  /** перерисовать текущий экран (после действия без смены адреса) */
  rerender: () => void;
  /** сменить заголовок вкладки */
  title: (t: string) => void;
  /** выполнить при уходе с экрана (снять обработчики, таймеры) */
  onLeave: (fn: () => void) => void;
};
export type ScreenDef = {
  title: string; auth: "none" | "student" | "teacher" | "any";
  scene?: "day" | "night"; active?: string; bare?: boolean;
  render: (c: Ctx) => Promise<void> | void;
};

export function errorBox(e: unknown): HTMLElement {
  if (e instanceof ApiError && e.code === "task_gone") return taskGoneBox(e);
  const msg = e instanceof ApiError ? e.message : "Непредвиденная ошибка. Обнови страницу.";
  return h("div", { class: "alert error", role: "alert" }, h("strong", {}, "Не получилось. "), msg);
}

/** §24: задание обновилось (прогресс прежнего банка) — без внутренних id, одна кнопка «Начать заново». */
export function taskGoneBox(e: ApiError): HTMLElement {
  const to = typeof e.extra.restart === "string" && e.extra.restart.startsWith("#/") ? e.extra.restart : "#/chapters";
  const again = btn("Начать заново", { kind: "primary", iconEnd: "arrow", onclick: () => {
    if (location.hash === to) dispatchEvent(new HashChangeEvent("hashchange")); else location.hash = to;
  } });
  return h("div", { class: "alert info task-gone", role: "status" }, h("p", {}, e.message), again);
}

/** Верхний регистр без «КСИК»: «КСиК» сохраняется как есть (замечание заказчика). */
export function caps(t: string): string {
  return t.toUpperCase().replace(/КСИК/g, "КСиК");
}

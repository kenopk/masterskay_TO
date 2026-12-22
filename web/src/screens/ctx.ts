// Общий контекст экрана. Экраны работают только через интерфейс Api (CONTRACT.md §3).
import type { Api, Me } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { h } from "../ui/dom.ts";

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
  const msg = e instanceof ApiError ? e.message : "Непредвиденная ошибка. Обнови страницу.";
  return h("div", { class: "alert error", role: "alert" }, h("strong", {}, "Не получилось. "), msg);
}

/** Крошки: «← План · U1 · Глава 1». */
export function crumbs(items: [string, string | null][]): HTMLElement {
  return h("nav", { class: "crumbs mono", "aria-label": "Где я" }, items.map(([t, href], i) => [
    i ? h("span", { "aria-hidden": "true" }, " · ") : h("span", { "aria-hidden": "true" }, "← "),
    href ? h("a", { href }, t) : h("span", { "aria-current": "page" }, t),
  ]));
}

/** Верхний регистр без «КСИК»: «КСиК» сохраняется как есть (замечание заказчика). */
export function caps(t: string): string {
  return t.toUpperCase().replace(/КСИК/g, "КСиК");
}

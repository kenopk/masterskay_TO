// Оболочка: баннер демо, шапка (студент / преподаватель / вход), подвал, настройки доступности.
import type { Api, Me } from "../api/types.ts";
import { btn, h, icon, modal } from "./dom.ts";
import { shortName } from "../core/text.ts";

// ---------- настройки (localStorage, не секреты) ----------
export type Prefs = { bigText: boolean; motion: "on" | "off"; theme: "light" | "dark" | "auto" };
const PREFS_KEY = "ksik-ui";
export function prefs(): Prefs {
  let p: Partial<Prefs> = {};
  try { p = JSON.parse(localStorage.getItem(PREFS_KEY) ?? "{}"); } catch { /* по умолчанию */ }
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  return { bigText: !!p.bigText, motion: p.motion ?? (reduce ? "off" : "on"), theme: p.theme ?? "light" };
}
export function setPrefs(patch: Partial<Prefs>): void {
  const p = { ...prefs(), ...patch };
  localStorage.setItem(PREFS_KEY, JSON.stringify(p));
  applyPrefs();
}
export function applyPrefs(): void {
  const p = prefs();
  const r = document.documentElement;
  r.classList.toggle("big-text", p.bigText);
  r.dataset.motion = p.motion;
  if (p.theme === "auto") delete r.dataset.theme; else r.dataset.theme = p.theme;
}

export function prefControls(onChange?: () => void): HTMLElement {
  const p = prefs();
  const mk = (label: string, ic: string, pressed: boolean, on: () => void) =>
    h("button", { type: "button", class: "pref", "aria-pressed": String(pressed), onclick: () => { on(); onChange?.(); } }, icon(ic as never), h("span", {}, label));
  return h("div", { class: "prefs", role: "group", "aria-label": "Настройки отображения" },
    mk(p.bigText ? "Крупный текст: вкл" : "Крупный текст", "text", p.bigText, () => setPrefs({ bigText: !prefs().bigText })),
    mk(`Анимация: ${p.motion === "on" ? "вкл" : "выкл"}`, "pulse", p.motion === "on", () => setPrefs({ motion: prefs().motion === "on" ? "off" : "on" })),
    mk(`Тема: ${p.theme === "dark" ? "тёмная" : "светлая"}`, "eye", p.theme === "dark", () => setPrefs({ theme: prefs().theme === "dark" ? "light" : "dark" })));
}

export function logo(white = false): HTMLElement {
  return h("img", { class: "logo", src: `public/img/logo-${white ? "white" : "color"}.svg`, alt: "Петровский колледж", width: 88, height: 28 });
}
/** Логотип для шапки: цветной на светлом, белый на тёмном (брендбук: на цвете/тёмном — только белый). */
function headerLogo(): HTMLElement[] {
  return [h("img", { class: "logo on-light", src: "public/img/logo-color.svg", alt: "Петровский колледж", width: 88, height: 28 }),
    h("img", { class: "logo on-dark", src: "public/img/logo-white.svg", alt: "Петровский колледж", width: 88, height: 28 })];
}

export type ShellOpts = { api: Api; me: Me | null; active?: string; scene?: "day" | "night"; bare?: boolean; rank?: number | null; onReroute: () => void };

export function shell(o: ShellOpts): HTMLElement {
  document.body.replaceChildren();
  document.body.className = o.scene === "night" ? "scene-night" : "";
  document.body.append(h("a", { class: "skip", href: "#main", onclick: (e: Event) => { e.preventDefault(); document.getElementById("main")?.focus(); } }, "К содержимому"));
  if (o.api.mode === "demo") document.body.append(demoBanner(o.api, o.onReroute));
  if (!o.bare) document.body.append(header(o));
  const main = h("main", { id: "main", tabindex: "-1" });
  document.body.append(main);
  if (!o.bare) document.body.append(footer());
  if (o.me?.role === "student" && !o.bare) document.body.append(tabbar(o.active ?? ""));
  return main;
}

function demoBanner(api: Api, reroute: () => void): HTMLElement {
  return h("div", { class: "demo-banner", role: "note" },
    h("span", {}, h("strong", {}, "Демо: прогресс хранится в этом браузере."), " Ответы можно подсмотреть — это не аттестация."),
    api.resetDemo ? btn("Сбросить демо", { kind: "link", icon: "reset", onclick: async () => {
      const v = await modal({ title: "Сбросить демо?", body: h("p", {}, "Прогресс, зарегистрированные учётки и изменения в кабинете этого браузера будут стёрты. Демо-группы появятся заново."),
        actions: [{ label: "Отмена", value: "cancel" }, { label: "Сбросить", value: "ok", kind: "danger", icon: "reset" }] });
      if (v === "ok") { await api.resetDemo!(); location.hash = "#/login"; reroute(); }
    } }) : null);
}

const STUDENT_NAV: [string, string, string][] = [["map", "План", "#/map"], ["atlas", "Атлас", "#/atlas"], ["profile", "Профиль", "#/profile"]];
/** §11.7: один кабинет на весь сайт — один пункт; разделы (таблица, ошибки, аттестация, выгрузка) — вкладки внутри него. */
const TEACHER_NAV: [string, string, string][] = [["cab", "Кабинет", "#/t"]];

function header(o: ShellOpts): HTMLElement {
  const teacher = o.me && o.me.role !== "student";
  const items = !o.me ? [] : teacher ? TEACHER_NAV : STUDENT_NAV;
  const nav = h("nav", { class: "nav", "aria-label": "Основное", id: "nav-main" },
    items.map(([id, label, href]) => h("a", { href, class: id === o.active ? "on" : "", "aria-current": id === o.active ? "page" : false }, label)));
  const menuBtn = h("button", { type: "button", class: "menu-btn", "aria-expanded": "false", "aria-controls": "nav-panel" }, icon("menu"), h("span", {}, "Меню"));
  const user = o.me ? h("div", { class: "who" },
    h("strong", {}, teacher ? (o.me.role === "admin" ? "Администратор" : "Преподаватель") : shortName(o.me.name)),
    h("span", { class: "mono" }, teacher ? `${shortName(o.me.name)} · ОИТ` : `${o.me.group?.name ?? "—"}${o.rank ? ` · Разряд ${o.rank}` : ""}`)) : null;
  const tools = h("div", { class: "tools" },
    h("button", { type: "button", class: "tool", "aria-pressed": String(prefs().bigText), onclick: () => { setPrefs({ bigText: !prefs().bigText }); o.onReroute(); } }, icon("text"), h("span", {}, "AA+"), h("span", { class: "sr-only" }, " крупный текст")),
    !teacher ? h("button", { type: "button", class: "tool hide-s", "aria-pressed": String(prefs().motion === "on"), onclick: () => { setPrefs({ motion: prefs().motion === "on" ? "off" : "on" }); o.onReroute(); } }, icon("pulse"), h("span", {}, prefs().motion === "on" ? "Анимация" : "Анимация: выкл")) : null,
    o.me ? h("button", { type: "button", class: "tool", onclick: async () => { await o.api.logout(); location.hash = "#/login"; o.onReroute(); } }, icon("logout"), h("span", {}, "Выйти")) : null);
  const panel = h("div", { class: "nav-panel", id: "nav-panel" }, nav, user, tools);
  menuBtn.addEventListener("click", () => {
    const open = menuBtn.getAttribute("aria-expanded") !== "true";
    menuBtn.setAttribute("aria-expanded", String(open));
    panel.classList.toggle("open", open);
  });
  return h("header", { class: `top ${teacher ? "t" : ""}`.trim() },
    h("a", { class: "brand", href: teacher ? "#/t" : o.me ? "#/map" : "#/login", "aria-label": "Мастерская КСиК — на главную" },
      ...headerLogo(),
      h("span", { class: "brand-dept hide-s" }, h("strong", {}, "Отделение информационных технологий"), h("span", { class: "mono" }, "09.02.01 · КСиК · ПМ.03"))),
    h("div", { class: "brand-game" }, h("strong", { class: "caps-safe" }, "МАСТЕРСКАЯ КСиК"), h("span", { class: "mono" }, teacher ? "кабинет преподавателя" : "сервисный центр ОИТ")),
    menuBtn, panel);
}

function footer(): HTMLElement {
  return h("footer", { class: "foot" },
    h("span", {}, "© СПб ГБПОУ «Петровский колледж» · ОИТ · Мастерская КСиК"),
    h("span", { class: "foot-links" }, h("a", { href: "#/credits" }, "Источники фото"), " · ", h("a", { href: "#/accessibility" }, "Доступность")));
}

function tabbar(active: string): HTMLElement {
  const it = (id: string, label: string, href: string, ic: string) =>
    h("a", { href, class: id === active ? "on" : "", "aria-current": id === active ? "page" : false }, icon(ic as never), h("span", {}, label));
  return h("nav", { class: "tabbar", "aria-label": "Разделы (телефон)" }, it("map", "План", "#/map", "map"), it("atlas", "Атлас", "#/atlas", "grid"), it("profile", "Профиль", "#/profile", "user"));
}

/** Разряд — игровая аналогия (не квалификация): по числу закрытых нарядов. */
export function rankOf(closedWo: number): { rank: number; toNext: number | null } {
  const steps = [0, 1, 2, 4, 6, 8, 11];
  let rank = 1;
  for (let i = 0; i < steps.length; i++) if (closedWo >= steps[i]!) rank = i + 1;
  const next = steps[rank];
  return { rank, toNext: next === undefined ? null : next - closedWo };
}

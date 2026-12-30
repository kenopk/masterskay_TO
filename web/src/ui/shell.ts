// Оболочка (design/lead/simplify-spec.md п. 0.3–0.5): демо-плашка в одну строку, шапка (логотип · «Мастерская КСиК» ·
// Главы / Кабинет · ФИО-ссылка в профиль · Выйти), подвал в одну строку. Настройки (крупный текст, анимация, тема) — в профиле.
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

/** Тумблер (role="switch"): подпись + «вкл/выкл» словом, не только цветом. */
export function toggleSwitch(label: string, on: boolean, change: (on: boolean) => void): HTMLElement {
  const state = h("span", { class: "sw-state" }, on ? "вкл" : "выкл");
  const b = h("button", { type: "button", class: "sw", role: "switch", "aria-checked": String(on) },
    h("span", { class: "sw-track", "aria-hidden": "true" }, h("span", { class: "sw-knob" })), h("span", { class: "sw-label" }, label), state);
  b.addEventListener("click", () => {
    const next = b.getAttribute("aria-checked") !== "true";
    b.setAttribute("aria-checked", String(next));
    state.textContent = next ? "вкл" : "выкл";
    change(next);
  });
  return b;
}

/** «Настройки»: крупный текст, анимация, тёмная тема (значения — в localStorage, как раньше). */
export function prefControls(): HTMLElement {
  const p = prefs();
  return h("div", { class: "prefs", role: "group", "aria-label": "Настройки отображения" },
    toggleSwitch("Крупный текст", p.bigText, (v) => setPrefs({ bigText: v })),
    toggleSwitch("Анимация", p.motion === "on", (v) => setPrefs({ motion: v ? "on" : "off" })),
    toggleSwitch("Тёмная тема", p.theme === "dark", (v) => setPrefs({ theme: v ? "dark" : "light" })));
}

export function logo(white = false): HTMLElement {
  return h("img", { class: "logo", src: `public/img/logo-${white ? "white" : "color"}.svg`, alt: "Мастерская КСиК", width: 88, height: 28 });
}
/** Знак для шапки: щит «М» (цветной на светлом, белый на тёмной теме); надпись «МАСТЕРСКАЯ КСиК» рядом — текстом (.brand-game),
 *  иначе в 28 px надпись логотипа мелкая и повторяла бы её. Полный логотип (щит + надпись) — на входе и в акте. */
function headerLogo(): HTMLElement[] {
  return [h("img", { class: "logo on-light", src: "public/img/mark-color.svg", alt: "", width: 23, height: 28 }),
    h("img", { class: "logo on-dark", src: "public/img/mark-white.svg", alt: "", width: 23, height: 28 })];
}

export type ShellOpts = { api: Api; me: Me | null; active?: string; bare?: boolean; onReroute: () => void };

export function shell(o: ShellOpts): HTMLElement {
  document.body.replaceChildren();
  document.body.className = "";
  document.body.append(h("a", { class: "skip", href: "#main", onclick: (e: Event) => { e.preventDefault(); document.getElementById("main")?.focus(); } }, "К содержимому"));
  if (o.api.mode === "demo") document.body.append(demoBanner(o.api, o.onReroute));
  if (!o.bare) document.body.append(header(o));
  const main = h("main", { id: "main", tabindex: "-1" });
  document.body.append(main);
  if (!o.bare) document.body.append(footer());
  return main;
}

function demoBanner(api: Api, reroute: () => void): HTMLElement {
  return h("div", { class: "demo-banner", role: "note" },
    h("span", {}, h("strong", {}, "Демо:"), " прогресс хранится в этом браузере."),
    api.resetDemo ? btn("Сбросить демо", { kind: "link", icon: "reset", onclick: async () => {
      const v = await modal({ title: "Сбросить демо?", body: h("p", {}, "Прогресс, зарегистрированные учётки и изменения в кабинете этого браузера будут стёрты. Демо-группы появятся заново."),
        actions: [{ label: "Отмена", value: "cancel" }, { label: "Сбросить", value: "ok", kind: "danger", icon: "reset" }] });
      if (v === "ok") { await api.resetDemo!(); location.hash = "#/login"; reroute(); }
    } }) : null);
}

export const isStaff = (me: Me | null | undefined) => !!me && me.role !== "student";
export const homeOf = (me: Me | null | undefined) => (!me ? "#/login" : isStaff(me) ? "#/t" : "#/chapters");

function header(o: ShellOpts): HTMLElement {
  const items: [string, string, string][] = !o.me ? [] : isStaff(o.me) ? [["cab", "Кабинет", "#/t"], ["chapters", "Главы", "#/chapters"]] : [["chapters", "Главы", "#/chapters"]];
  const navLinks = () => items.map(([id, label, href]) => h("a", { href, class: id === o.active ? "on" : "", "aria-current": id === o.active ? "page" : false }, label));
  const logout = async () => { await o.api.logout(); location.hash = "#/login"; o.onReroute(); };
  const who = o.me ? h("a", { class: `who ${o.active === "profile" ? "on" : ""}`, href: "#/profile", "aria-label": `Мой профиль: ${shortName(o.me.name)}`, "aria-current": o.active === "profile" ? "page" : false },
    icon("user"), h("span", { class: "who-name" }, shortName(o.me.name))) : null;
  const exit = o.me ? h("button", { type: "button", class: "tool exit hide-s", onclick: () => void logout() }, icon("logout"), h("span", {}, "Выйти")) : null;
  // телефон: меню-гамбургер (Главы / Кабинет / Выйти)
  const menuBtn = o.me ? h("button", { type: "button", class: "menu-btn", "aria-expanded": "false", "aria-controls": "nav-panel", "aria-label": "Меню" }, icon("menu")) : null;
  const panel = o.me ? h("div", { class: "nav-panel", id: "nav-panel" },
    h("nav", { class: "nav-m", "aria-label": "Основное (телефон)" }, navLinks(),
      h("button", { type: "button", class: "nav-exit", onclick: () => void logout() }, icon("logout"), "Выйти"))) : null;
  menuBtn?.addEventListener("click", () => {
    const open = menuBtn.getAttribute("aria-expanded") !== "true";
    menuBtn.setAttribute("aria-expanded", String(open));
    panel!.classList.toggle("open", open);
  });
  return h("header", { class: "top" },
    h("a", { class: "brand", href: homeOf(o.me), "aria-label": "Мастерская КСиК — на главную" },
      ...headerLogo(), h("span", { class: "brand-game" }, "МАСТЕРСКАЯ КСиК")),
    h("nav", { class: "nav hide-s", "aria-label": "Основное" }, navLinks()),
    h("div", { class: "head-right" }, who, exit, menuBtn),
    panel);
}

function footer(): HTMLElement {
  return h("footer", { class: "foot" },
    h("span", {}, "© Мастерская КСиК"),
    h("span", { class: "foot-links" }, h("a", { href: "#/credits" }, "Источники фото"), " · ", h("a", { href: "#/accessibility" }, "Доступность")));
}

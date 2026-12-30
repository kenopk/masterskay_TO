import { parseRich } from "../core/text.ts";
// DOM-помощники. Текст — только через textContent/узлы (без innerHTML с данными).
// Стили — только классы и CSSOM (el.style.setProperty): CSP style-src 'self' запрещает атрибут style.

type Attr = string | number | boolean | null | undefined | ((e: any) => void);
export type Attrs = Record<string, Attr>;
export type Kid = Node | string | number | null | undefined | false | Kid[];

function addKids(el: Element, kids: Kid[]) {
  for (const k of kids) {
    if (k == null || k === false) continue;
    if (Array.isArray(k)) addKids(el, k);
    else el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
}
function setAttrs(el: Element, attrs: Attrs) {
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (typeof v === "function") el.addEventListener(k.replace(/^on/, ""), v as EventListener);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, String(v));
  }
}

export function h<K extends keyof HTMLElementTagNameMap>(tag: K, attrs?: Attrs, ...kids: Kid[]): HTMLElementTagNameMap[K];
export function h(tag: string, attrs?: Attrs, ...kids: Kid[]): HTMLElement;
export function h(tag: string, attrs: Attrs = {}, ...kids: Kid[]): HTMLElement {
  const el = document.createElement(tag);
  setAttrs(el, attrs);
  addKids(el, kids);
  return el;
}

/** Текст задания с безопасной разметкой **жирный** / _курсив_ → узлы strong/em (core/text.ts parseRich). */
export function rich(text: string | null | undefined): Node[] {
  return parseRich(text ?? "").map((seg) => {
    let n: Node = document.createTextNode(seg.text);
    if (seg.italic) { const e = document.createElement("em"); e.append(n); n = e; }
    if (seg.bold) { const b = document.createElement("strong"); b.append(n); n = b; }
    return n;
  });
}

const SVGNS = "http://www.w3.org/2000/svg";
export function s(tag: string, attrs: Attrs = {}, ...kids: Kid[]): SVGElement {
  const el = document.createElementNS(SVGNS, tag);
  setAttrs(el, attrs);
  addKids(el, kids);
  return el;
}

/** Стиль через CSSOM (разрешено CSP). */
export function css(el: HTMLElement | SVGElement, props: Record<string, string | number>): void {
  for (const [k, v] of Object.entries(props)) el.style.setProperty(k, String(v));
}

// ---------- значки (SVG, stroke=currentColor; символов ✓ ✗ ↺ нет в шрифтах — README макетов, п. 8) ----------
const ICONS: Record<string, string> = {
  arrow: "M4 12h15M13 6l6 6-6 6",
  back: "M20 12H5M11 6l-6 6 6 6",
  chev: "M9 5l7 7-7 7",
  check: "M4 12.5l5 5L20 6.5",
  cross: "M6 6l12 12M18 6L6 18",
  dot: "M12 9.5a2.5 2.5 0 110 5 2.5 2.5 0 010-5z",   // §24: пункт подсказки пароля, пока поле пусто
  lock: "M7 11V8a5 5 0 0110 0v3M5 11h14v10H5z",
  shield: "M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6zM9 12l2 2 4-4",
  clock: "M12 3a9 9 0 110 18 9 9 0 010-18zM12 7v5l3 2",
  flag: "M5 21V4M5 4h11l-2 4 2 4H5",
  search: "M10.5 4a6.5 6.5 0 110 13 6.5 6.5 0 010-13zM15.5 15.5L21 21",
  eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 9a3 3 0 110 6 3 3 0 010-6z",
  eyeoff: "M3 3l18 18M10.6 5.1A10.6 10.6 0 0112 5c6.5 0 10 7 10 7a17 17 0 01-3 3.9M6.6 6.6C3.8 8.3 2 12 2 12s3.5 7 10 7a9.7 9.7 0 004.9-1.3M9.9 9.9a3 3 0 004.2 4.2",
  help: "M12 3a9 9 0 110 18 9 9 0 010-18zM9.5 9.3a2.6 2.6 0 115 .9c0 1.7-2.5 2.2-2.5 3.8M12 16.6v.4",
  logout: "M14 4H5v16h9M10 12h11M17 8l4 4-4 4",
  book: "M3 5h7a2 2 0 012 2v13a2 2 0 00-2-2H3zM21 5h-7a2 2 0 00-2 2v13a2 2 0 012-2h7z",
  reset: "M4 4v6h6M4.6 15a8 8 0 102-8.6L4 10",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  fit: "M4 4h16v16H4zM8 8h8v8H8z",
  full: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  exitfull: "M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5",
  print: "M7 9V3h10v6M6 18H3v-8h18v8h-3M7 14h10v7H7z",
  download: "M12 3v12M7 10l5 5 5-5M4 21h16",
  map: "M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15M15 6v15",
  grid: "M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3zM13 13h8v8h-8z",
  user: "M12 3a4 4 0 110 8 4 4 0 010-8zM4 21a8 8 0 0116 0",
  menu: "M4 6h16M4 12h16M4 18h16",
  returns: "M20 12a8 8 0 11-2.3-5.7M20 4v5h-5",
  pause: "M8 5v14M16 5v14",
  play: "M7 4l13 8-13 8z",
  text: "M3 20l5-14h2l5 14M5 15h8M16 20l3-8 3 8M17 18h4",
  pulse: "M2 12h4l3-7 4 14 3-7h6",
  key: "M15 3a6 6 0 11-4.9 9.4L3 19.5V22h3v-2h2v-2h2l1.6-1.6A6 6 0 0115 3z",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14",
  block: "M12 3a9 9 0 110 18 9 9 0 010-18zM5.6 5.6l12.8 12.8",
  unlock: "M7 11V8a5 5 0 019.6-2M5 11h14v10H5z",
  target: "M12 2v5M12 17v5M2 12h5M17 12h5M12 8a4 4 0 110 8 4 4 0 010-8z",
  edit: "M4 20h4L20 8l-4-4L4 16zM14 6l4 4",
  sun: "M12 7a5 5 0 110 10 5 5 0 010-10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
};
/** Значок ТАКТ — меандр (импульсы). */
const TAKT = "M2 18V6h5v12h5V6h5v12h5V6";

export function icon(name: keyof typeof ICONS | "takt", cls = ""): SVGElement {
  const d = name === "takt" ? TAKT : ICONS[name] ?? "";
  return s("svg", { class: `ic ${cls}`.trim(), viewBox: "0 0 24 24", "aria-hidden": "true", focusable: "false" },
    s("path", { d, fill: "none", stroke: "currentColor", "stroke-width": name === "takt" ? 2.4 : 2, "stroke-linecap": "square", "stroke-linejoin": "miter" }));
}

/** Кнопка с подписью (WCAG: у каждой кнопки есть текст). */
export function btn(label: string, opts: { kind?: "primary" | "secondary" | "accent" | "danger" | "ghost" | "link"; icon?: string; iconEnd?: string; onclick?: (e: MouseEvent) => void; type?: "button" | "submit"; disabled?: boolean; cls?: string; title?: string; attrs?: Attrs } = {}): HTMLButtonElement {
  const b = h("button", { type: opts.type ?? "button", class: `btn ${opts.kind ?? "secondary"} ${opts.cls ?? ""}`.trim(), disabled: opts.disabled, title: opts.title, onclick: opts.onclick, ...(opts.attrs ?? {}) },
    opts.icon ? icon(opts.icon as never) : null, h("span", { class: "btn-label" }, label), opts.iconEnd ? icon(opts.iconEnd as never, "end") : null);
  return b;
}

export function link(label: string, href: string, opts: { kind?: string; icon?: string; iconEnd?: string; cls?: string } = {}): HTMLAnchorElement {
  return h("a", { href, class: `btn ${opts.kind ?? "secondary"} ${opts.cls ?? ""}`.trim() },
    opts.icon ? icon(opts.icon as never) : null, h("span", { class: "btn-label" }, label), opts.iconEnd ? icon(opts.iconEnd as never, "end") : null);
}

/** Бейдж состояния: цвет + форма + текст (не только цветом). */
export function badge(kind: "closed" | "in_progress" | "not_started" | "locked" | "soon" | "admitted" | "failed" | "returns" | "draft" | "blocked" | "mandatory", text?: string): HTMLElement {
  const def: Record<string, [string, string]> = {
    closed: ["check", "Работа закрыта"], in_progress: ["pulse", "В работе"], not_started: ["", "Не начата"], locked: ["lock", "Закрыто"],
    soon: ["clock", "Скоро"], admitted: ["check", "Допуск получен"], failed: ["cross", "Нет допуска"], returns: ["returns", "Возврат"],
    draft: ["edit", "Черновик"], blocked: ["block", "Заблокирован"], mandatory: ["", "Обязательный вопрос"],
  };
  const [ic, t] = def[kind]!;
  return h("span", { class: `badge b-${kind}` }, ic ? icon(ic as never) : h("span", { class: "dot", "aria-hidden": "true" }), text ?? t);
}

// ---------- объявления для экранных дикторов ----------
let live: HTMLElement | null = null;
export function announce(msg: string): void {
  if (!live || !live.isConnected) {
    live = h("div", { class: "sr-only", "aria-live": "polite", role: "status" });
    document.body.append(live);
  }
  live.textContent = "";
  setTimeout(() => { if (live) live.textContent = msg; }, 30);
}

export function toast(msg: string, kind: "ok" | "error" = "ok"): void {
  const t = h("div", { class: `toast ${kind}`, role: kind === "error" ? "alert" : "status" }, msg);
  document.body.append(t);
  setTimeout(() => t.remove(), 4200);
}

/** Модальное окно на <dialog> (фокус-ловушка и Esc — нативные). Возвращает значение кнопки или null. */
export function modal(opts: { title: string; body: Kid; actions: { label: string; value: string; kind?: "primary" | "secondary" | "danger" | "accent"; icon?: string; disabled?: boolean }[]; cls?: string; onOpen?: (d: HTMLDialogElement) => void }): Promise<string | null> {
  return new Promise((resolve) => {
    const id = `dlg-${Math.random().toString(36).slice(2, 8)}`;
    const d = h("dialog", { class: `modal ${opts.cls ?? ""}`.trim(), "aria-labelledby": id }) as HTMLDialogElement;
    const foot = h("div", { class: "modal-actions" }, opts.actions.map((a) => btn(a.label, { kind: a.kind ?? "secondary", icon: a.icon, disabled: a.disabled, attrs: { "data-value": a.value },
      onclick: () => { d.close(a.value); } })));
    d.append(h("h2", { id, class: "modal-title" }, opts.title), h("div", { class: "modal-body" }, opts.body), foot);
    d.addEventListener("close", () => { const v = d.returnValue; d.remove(); resolve(v && v !== "cancel" ? v : null); });
    document.body.append(d);
    d.showModal();
    opts.onOpen?.(d);
  });
}

export function field(label: string, input: HTMLElement, hint?: string | HTMLElement): HTMLElement {
  // обёртка (поле пароля с глазком и т. п.) — подпись и подсказка относятся к полю ввода внутри неё
  const ctl = (input.matches("input,select,textarea,output") ? input : input.querySelector<HTMLElement>("input,select,textarea")) ?? input;
  const id = ctl.id || `f-${Math.random().toString(36).slice(2, 8)}`;
  ctl.id = id;
  const hintEl = hint ? h("p", { class: "field-hint", id: `${id}-hint` }, hint) : null;
  if (hintEl) ctl.setAttribute("aria-describedby", `${id}-hint`);
  return h("div", { class: "field" }, h("label", { for: id, class: "field-label" }, label), input, hintEl);
}

/** Сегменты прогресса (работа/глава). states: done | current | ret | todo */
export function segments(states: ("done" | "current" | "ret" | "todo")[], label: string): HTMLElement {
  return h("div", { class: "segs", role: "img", "aria-label": label }, states.map((st) => h("span", { class: `seg seg-${st}` }, st === "ret" ? icon("returns") : null)));
}

export const pad3 = (n: number) => String(n).padStart(3, "0");
export const pct = (n: number | null | undefined) => (n == null ? "—" : `${n} %`);

/** Для append/replaceChildren: убрать пустые элементы. */
export function nn(...k: (Node | string | null | undefined | false)[]): (Node | string)[] {
  return k.filter((x): x is Node | string => x != null && x !== false);
}

/** Меню «⋯» строки таблицы: <details> с пунктами; список позиционируется fixed (не обрезается прокруткой таблицы). */
export function rowMenu(label: string, items: ({ label: string; icon?: string; danger?: boolean; href?: string; onclick?: () => void } | null)[]): HTMLElement {
  const list = items.filter((x): x is NonNullable<typeof x> => !!x);
  const menu = h("div", { class: "menu", role: "menu" });
  const d = h("details", { class: "row-menu" },
    h("summary", { class: "menu-dots", "aria-label": label, title: label }, h("span", { "aria-hidden": "true" }, "⋯")), menu) as HTMLDetailsElement;
  const close = () => { d.open = false; };
  menu.append(...list.map((it) => it.href
    ? h("a", { class: `menu-item ${it.danger ? "danger-t" : ""}`, role: "menuitem", href: it.href }, it.icon ? icon(it.icon as never) : null, it.label)
    : h("button", { type: "button", class: `menu-item ${it.danger ? "danger-t" : ""}`, role: "menuitem", onclick: () => { close(); it.onclick?.(); } }, it.icon ? icon(it.icon as never) : null, it.label)));
  const place = () => {
    const r = d.querySelector("summary")!.getBoundingClientRect();
    const w = Math.max(220, menu.offsetWidth);
    css(menu, { position: "fixed", top: `${Math.min(r.bottom + 4, innerHeight - menu.offsetHeight - 8)}px`, left: `${Math.max(8, Math.min(r.right - w, innerWidth - w - 8))}px` });
  };
  const outside = (e: Event) => { if (!d.contains(e.target as Node)) close(); };
  const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { close(); (d.querySelector("summary") as HTMLElement).focus(); } };
  d.addEventListener("toggle", () => {
    if (d.open) {
      document.querySelectorAll<HTMLDetailsElement>("details.row-menu[open]").forEach((x) => { if (x !== d) x.open = false; });
      place();
      requestAnimationFrame(place);
      document.addEventListener("pointerdown", outside, true);
      document.addEventListener("keydown", esc);
      addEventListener("scroll", close, { once: true, capture: true });
    } else {
      document.removeEventListener("pointerdown", outside, true);
      document.removeEventListener("keydown", esc);
    }
  });
  return d;
}

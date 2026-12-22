// Единый кабинет преподавателя (CONTRACT.md §11.7): одна панель «что проверяем» над всеми вкладками.
// Группа · Глава · Наряд · Задание · Период. Выбор живёт в адресе (#/t…?g=&ch=&wo=&task=&from=&to=) и в localStorage.
import type { Outline, Scope } from "../api/types.ts";
import { btn, field, h, icon } from "../ui/dom.ts";
import { fmtDate } from "../core/text.ts";
import type { Ctx } from "./ctx.ts";

export type TScope = { g: number | "all"; ch: string; wo: string | null; task: string | null; from: string | null; to: string | null };
export type TGroup = { id: number; name: string; specialty: string; students: number; online: number; blocked?: number };
export const SCOPE_KEY = "ksik-t-scope-v1";
const KEYS = ["g", "ch", "wo", "task", "from", "to"] as const;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export const DEFAULT_SCOPE: TScope = { g: "all", ch: "ch1", wo: null, task: null, from: null, to: null };

function parse(get: (k: string) => string | null): TScope {
  const g = get("g");
  const d = (v: string | null) => (v && DATE.test(v) ? v : null);
  return { g: !g || g === "all" || !/^\d+$/.test(g) ? "all" : Number(g), ch: get("ch") || "ch1", wo: get("wo") || null,
    task: get("task") || null, from: d(get("from")), to: d(get("to")) };
}

/** Адрес главнее (ссылкой можно поделиться); если в адресе области нет — последняя из localStorage. */
export function readScope(q: URLSearchParams): TScope {
  if (KEYS.some((k) => q.has(k))) return parse((k) => q.get(k));
  try {
    const saved = JSON.parse(localStorage.getItem(SCOPE_KEY) ?? "null") as Record<string, string> | null;
    if (saved) return parse((k) => (saved[k] == null ? null : String(saved[k])));
  } catch { /* по умолчанию */ }
  return { ...DEFAULT_SCOPE };
}

/** Убрать то, чего нет в банке/у преподавателя: чужая группа, наряд не той главы, задание не того наряда. */
export function normalizeScope(sc: TScope, outline: Outline, groups: { id: number }[]): TScope {
  const out = { ...sc };
  if (out.g !== "all" && !groups.some((g) => g.id === out.g)) out.g = "all";
  const ch = outline.chapters.find((c) => c.id === out.ch && c.available) ?? outline.chapters[0];
  out.ch = ch?.id ?? "ch1";
  const wo = ch?.workOrders.find((w) => w.id === out.wo || w.tasks.some((t) => t.key === out.task));
  out.wo = wo?.id ?? null;
  out.task = wo?.tasks.some((t) => t.key === out.task) ? out.task : null;
  if (out.from && out.to && out.from > out.to) [out.from, out.to] = [out.to, out.from];
  return out;
}

export function saveScope(sc: TScope): void {
  try { localStorage.setItem(SCOPE_KEY, JSON.stringify(sc)); } catch { /* приватный режим — только адрес */ }
}

/** Параметры области для адреса кабинета (по умолчанию — пусто). */
export function scopeParams(sc: TScope, p = new URLSearchParams()): URLSearchParams {
  if (sc.g !== "all") p.set("g", String(sc.g));
  if (sc.ch !== "ch1") p.set("ch", sc.ch);
  if (sc.task) p.set("task", sc.task); else if (sc.wo) p.set("wo", sc.wo);
  if (sc.from) p.set("from", sc.from);
  if (sc.to) p.set("to", sc.to);
  return p;
}
export function scopeHref(path: string, sc: TScope, extra?: Record<string, string>): string {
  const p = scopeParams(sc);
  for (const [k, v] of Object.entries(extra ?? {})) p.set(k, v);
  return `#/${path}${p.size ? "?" + p : ""}`;
}
/** Область для API (группа идёт отдельно — в пути). */
export function apiScope(sc: TScope): Scope {
  return { chapter: sc.ch, wo: sc.wo, task: sc.task, from: sc.from, to: sc.to };
}

export function woOf(outline: Outline, sc: TScope) {
  return outline.chapters.find((c) => c.id === sc.ch)?.workOrders.find((w) => w.id === sc.wo) ?? null;
}
export function taskOf(outline: Outline, sc: TScope) {
  return woOf(outline, sc)?.tasks.find((t) => t.key === sc.task) ?? null;
}
const shortT = (s: string, n = 46) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
const dd = (v: string) => fmtDate(`${v}T12:00:00`);

/** «Группа 52-55 · Глава 1 · Наряд 1.3 · №4 Найди… · 20.12.2026–22.12.2026» */
export function scopeText(sc: TScope, outline: Outline, groups: TGroup[]): string {
  const ch = outline.chapters.find((c) => c.id === sc.ch);
  const wo = woOf(outline, sc), t = taskOf(outline, sc);
  const parts = [sc.g === "all" ? "все группы" : `группа ${groups.find((g) => g.id === sc.g)?.name ?? "?"}`, `глава ${ch?.no ?? sc.ch.replace("ch", "")}`,
    wo ? `наряд ${wo.no}` : "все наряды", t ? `задание №${t.no} «${shortT(t.title, 40)}»` : wo ? "все задания" : null,
    sc.from || sc.to ? `период ${sc.from ? dd(sc.from) : "…"} – ${sc.to ? dd(sc.to) : "…"}` : "за всё время"];
  return parts.filter(Boolean).join(" · ");
}

const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export type TabId = "groups" | "errors" | "attest" | "export";
const TABS: [TabId, string, string][] = [["groups", "Группы и таблица", "t"], ["errors", "Частые ошибки", "t/errors"], ["attest", "Аттестация", "t/attestation"], ["export", "Выгрузка", "t/export"]];

/**
 * Рамка кабинета: подпись, панель области (постоянная), вкладки. Смена области — новый адрес (кнопка «Назад» работает),
 * вкладки несут область с собой. onChange(sc) по умолчанию переходит на тот же экран с новой областью.
 */
export function cabinetFrame(c: Ctx, o: { tab: TabId | null; sc: TScope; outline: Outline; groups: TGroup[]; path: string; keep?: Record<string, string>; note?: string | null }): HTMLElement {
  const { sc, outline, groups } = o;
  saveScope(sc);
  const go = (next: TScope) => {
    saveScope(next);
    location.hash = scopeHref(o.path, next, o.keep);
  };
  const gSel = h("select", { id: "sc-group", onchange: () => go({ ...sc, g: gSel.value === "all" ? "all" : Number(gSel.value) }) },
    h("option", { value: "all", selected: sc.g === "all" }, "все группы"),
    groups.map((g) => h("option", { value: String(g.id), selected: sc.g === g.id }, g.name))) as HTMLSelectElement;
  const chSel = h("select", { id: "sc-ch", onchange: () => go({ ...sc, ch: chSel.value, wo: null, task: null }) },
    outline.chapters.map((x) => h("option", { value: x.id, selected: x.id === sc.ch }, `Глава ${x.no} · ${shortT(x.title, 34)}`)),
    outline.soon.length ? h("optgroup", { label: "Скоро" }, outline.soon.map((x) => h("option", { value: `soon-${x.no}`, disabled: true }, `Глава ${x.no} · ${shortT(x.title, 30)} — скоро`))) : null) as HTMLSelectElement;
  const ch = outline.chapters.find((x) => x.id === sc.ch);
  const woSel = h("select", { id: "sc-wo", onchange: () => go({ ...sc, wo: woSel.value || null, task: null }) },
    h("option", { value: "", selected: !sc.wo }, "все наряды"),
    (ch?.workOrders ?? []).map((w) => h("option", { value: w.id, selected: w.id === sc.wo }, `${w.no} · ${shortT(w.title, 30)}`))) as HTMLSelectElement;
  const wo = woOf(outline, sc);
  const tSel = h("select", { id: "sc-task", disabled: !wo, onchange: () => go({ ...sc, task: tSel.value || null }) },
    h("option", { value: "", selected: !sc.task }, wo ? "все задания наряда" : "сначала выбери наряд"),
    (wo?.tasks ?? []).map((t) => h("option", { value: t.key, selected: t.key === sc.task }, `№${t.no} · ${t.type} · ${shortT(t.title, 40)}`))) as HTMLSelectElement;
  const from = h("input", { id: "sc-from", type: "date", value: sc.from ?? "", max: sc.to ?? undefined, onchange: () => go({ ...sc, from: from.value || null }) }) as HTMLInputElement;
  const to = h("input", { id: "sc-to", type: "date", value: sc.to ?? "", min: sc.from ?? undefined, onchange: () => go({ ...sc, to: to.value || null }) }) as HTMLInputElement;
  const today = new Date();
  const preset = (label: string, days: number | null) => {
    const f = days == null ? null : isoDay(new Date(today.getFullYear(), today.getMonth(), today.getDate() - days));
    const t = days == null ? null : isoDay(today);
    const on = sc.from === f && sc.to === t;
    return h("button", { type: "button", class: `chip-btn ${on ? "on" : ""}`, "aria-pressed": String(on), onclick: () => go({ ...sc, from: f, to: t }) }, label);
  };
  const period = h("div", { class: "sc-period", role: "group", "aria-labelledby": "sc-period-l" },
    h("div", { class: "sc-ph" }, h("span", { class: "field-label", id: "sc-period-l" }, "Период"),
      h("div", { class: "sc-presets" }, preset("сегодня", 0), preset("7 дн.", 6), preset("30 дн.", 29), preset("всё", null))),
    h("div", { class: "sc-dates" }, h("label", { class: "sr-only", for: "sc-from" }, "Период с (по Москве)"), from, h("span", { "aria-hidden": "true" }, "–"), h("label", { class: "sr-only", for: "sc-to" }, "по"), to));
  const crumb = h("p", { class: "sc-sum mono", role: "status" }, icon("target"), h("span", {}, "Проверяю: ", h("strong", {}, scopeText(sc, outline, groups))),
    sc.task || sc.wo ? h("a", { href: scopeHref(o.path, { ...sc, task: null, wo: sc.task ? sc.wo : null }, o.keep), class: "sc-up" }, sc.task ? "↑ весь наряд" : "↑ вся глава") : null,
    (sc.wo || sc.from || sc.to || sc.g !== "all") ? btn("Сбросить выбор", { kind: "link", onclick: () => go({ ...DEFAULT_SCOPE, ch: sc.ch }) }) : null);
  const tabs = h("nav", { class: "cab-tabs", "aria-label": "Разделы кабинета" },
    TABS.map(([id, label, path]) => h("a", { href: scopeHref(path, sc), class: id === o.tab ? "on" : "", "aria-current": id === o.tab ? "page" : false }, label)));
  // адрес всегда несёт область (даже если пришли по пункту шапки «Кабинет» без параметров)
  const want = scopeHref(o.path, sc, o.keep);
  if (!o.keep && location.hash.split("?")[0] === want.split("?")[0] && location.hash !== want && !/[?&](q|sort|dir|st|flags|behind|page)=/.test(location.hash)) history.replaceState(null, "", want);
  return h("div", { class: "cabinet" },
    h("h2", { class: "sr-only" }, "Кабинет преподавателя: что проверяем"),
    h("section", { class: "scope-bar", "aria-label": "Что проверяем: область для всех вкладок кабинета" },
      field("Группа", gSel), field("Глава", chSel), field("Наряд", woSel), field("Задание", tSel), period),
    h("div", { class: "cab-nav" }, tabs, crumb), o.note ? h("p", { class: "sc-note small" }, o.note) : "");
}

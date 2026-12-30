// Единый кабинет преподавателя (CONTRACT.md §11.7): одна панель «что проверяем» над всеми вкладками.
// Группа · Глава · Работа · Задание · Период. Выбор живёт в адресе (#/t…?g=&ch=&wo=&task=&from=&to=) и в localStorage.
import type { Outline, Scope } from "../api/types.ts";
import { field, h } from "../ui/dom.ts";
import { fmtDate, woName } from "../core/text.ts";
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

/** Убрать то, чего нет в банке/у преподавателя: чужая группа, работа не той главы, задание не того работы. */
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

/** «Группа 52-55 · Глава 1 · Работа 1.3 · №4 Найди… · 20.12.2026–22.12.2026» */
export function scopeText(sc: TScope, outline: Outline, groups: TGroup[]): string {
  const ch = outline.chapters.find((c) => c.id === sc.ch);
  const wo = woOf(outline, sc), t = taskOf(outline, sc);
  const parts = [sc.g === "all" ? "все группы" : `группа ${groups.find((g) => g.id === sc.g)?.name ?? "?"}`, `глава ${ch?.no ?? sc.ch.replace("ch", "")}`,
    wo ? `${woName(wo.no, true)}` : "все работы", t ? `задание №${t.no} «${shortT(t.title, 40)}»` : wo ? "все задания" : null,
    sc.from || sc.to ? `период ${sc.from ? dd(sc.from) : "…"} – ${sc.to ? dd(sc.to) : "…"}` : "за всё время"];
  return parts.filter(Boolean).join(" · ");
}

const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export type TabId = "groups" | "errors" | "attest" | "export";
const TABS: [TabId, string, string][] = [["groups", "Студенты", "t"], ["errors", "Ошибки", "t/errors"], ["attest", "Аттестация", "t/attestation"], ["export", "Выгрузка", "t/export"]];

/** «ДД.ММ.ГГГГ» ↔ «ГГГГ-ММ-ДД». Своё поле вместо input[type=date]: формат не зависит от языка браузера. */
export function isoToRu(iso: string | null): string {
  return iso && DATE.test(iso) ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}` : "";
}
export function ruToIso(ru: string): string | null | undefined {
  const t = ru.trim();
  if (!t) return null;
  const m = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(t);
  if (!m) return undefined;
  const d = new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  if (d.getFullYear() !== Number(m[3]) || d.getMonth() !== Number(m[2]) - 1 || d.getDate() !== Number(m[1])) return undefined;
  return `${m[3]}-${m[2]}-${m[1]}`;
}
export function dateField(id: string, label: string, iso: string | null, change: (iso: string | null) => void): HTMLElement {
  const inp = h("input", { id, class: "date-ru mono", type: "text", inputmode: "numeric", lang: "ru", autocomplete: "off", maxlength: 10, placeholder: "ДД.ММ.ГГГГ",
    value: isoToRu(iso), "aria-describedby": `${id}-hint` }) as HTMLInputElement;
  inp.addEventListener("input", () => {
    // точки ставятся сами: 23122026 → 23.12.2026
    const d = inp.value.replace(/\D/g, "").slice(0, 8);
    inp.value = d.length > 4 ? `${d.slice(0, 2)}.${d.slice(2, 4)}.${d.slice(4)}` : d.length > 2 ? `${d.slice(0, 2)}.${d.slice(2)}` : d;
    inp.removeAttribute("aria-invalid");
  });
  inp.addEventListener("change", () => {
    const v = ruToIso(inp.value);
    if (v === undefined) { inp.setAttribute("aria-invalid", "true"); return; }
    change(v);
  });
  return h("div", { class: "field date-f" }, h("label", { class: "field-label", for: id }, label), inp, h("span", { class: "sr-only", id: `${id}-hint` }, "Формат ДД.ММ.ГГГГ, по Москве"));
}

type PeriodId = "all" | "today" | "7" | "30" | "custom";
function periodOf(sc: TScope, today: Date): PeriodId {
  if (!sc.from && !sc.to) return "all";
  const t = isoDay(today);
  const back = (n: number) => isoDay(new Date(today.getFullYear(), today.getMonth(), today.getDate() - n));
  if (sc.to === t && sc.from === t) return "today";
  if (sc.to === t && sc.from === back(6)) return "7";
  if (sc.to === t && sc.from === back(29)) return "30";
  return "custom";
}

/**
 * Рамка кабинета (spec п. 12): одна строка выпадающих списков (Группа · Глава · Работа · [Задание] · Период [даты]) и вкладки.
 * Смена области — новый адрес (кнопка «Назад» работает), вкладки несут область с собой.
 */
export function cabinetFrame(c: Ctx, o: { tab: TabId | null; sc: TScope; outline: Outline; groups: TGroup[]; path: string; keep?: Record<string, string>; note?: string | null }): HTMLElement {
  const { sc, outline, groups } = o;
  saveScope(sc);
  const go = (next: TScope) => {
    saveScope(next);
    location.hash = scopeHref(o.path, next, o.keep);
  };
  void c;
  const gSel = h("select", { id: "sc-group", onchange: () => go({ ...sc, g: gSel.value === "all" ? "all" : Number(gSel.value) }) },
    h("option", { value: "all", selected: sc.g === "all" }, "Все группы"),
    groups.map((g) => h("option", { value: String(g.id), selected: sc.g === g.id }, g.name))) as HTMLSelectElement;
  const chSel = h("select", { id: "sc-ch", onchange: () => go({ ...sc, ch: chSel.value, wo: null, task: null }) },
    outline.chapters.map((x) => h("option", { value: x.id, selected: x.id === sc.ch }, `Глава ${x.no} · ${shortT(x.title, 34)}`))) as HTMLSelectElement;
  const ch = outline.chapters.find((x) => x.id === sc.ch);
  const woSel = h("select", { id: "sc-wo", onchange: () => go({ ...sc, wo: woSel.value || null, task: null }) },
    h("option", { value: "", selected: !sc.wo }, "Все работы"),
    (ch?.workOrders ?? []).map((w) => h("option", { value: w.id, selected: w.id === sc.wo }, `${w.no} · ${shortT(w.title, 30)}`))) as HTMLSelectElement;
  const wo = woOf(outline, sc);
  const tSel = wo ? h("select", { id: "sc-task", onchange: () => go({ ...sc, task: tSel!.value || null }) },
    h("option", { value: "", selected: !sc.task }, "Все задания"),
    wo.tasks.map((t) => h("option", { value: t.key, selected: t.key === sc.task }, `№${t.no} · ${shortT(t.title, 40)}`))) as HTMLSelectElement : null;
  const today = new Date();
  const per = periodOf(sc, today);
  const back = (n: number) => isoDay(new Date(today.getFullYear(), today.getMonth(), today.getDate() - n));
  const pSel = h("select", { id: "sc-period", onchange: () => {
    const v = pSel.value as PeriodId;
    const t = isoDay(today);
    if (v === "all") go({ ...sc, from: null, to: null });
    else if (v === "today") go({ ...sc, from: t, to: t });
    else if (v === "7") go({ ...sc, from: back(6), to: t });
    else if (v === "30") go({ ...sc, from: back(29), to: t });
    else go({ ...sc, from: back(13), to: t });
  } }, ([["all", "Всё время"], ["today", "Сегодня"], ["7", "7 дней"], ["30", "30 дней"], ["custom", "Свои даты…"]] as [PeriodId, string][])
    .map(([v, t]) => h("option", { value: v, selected: v === per }, t))) as HTMLSelectElement;
  const dates = per === "custom" ? [dateField("sc-from", "С", sc.from, (v) => go({ ...sc, from: v })), dateField("sc-to", "По", sc.to, (v) => go({ ...sc, to: v }))] : [];
  const tabs = h("nav", { class: "cab-tabs", "aria-label": "Разделы кабинета" },
    TABS.map(([id, label, path]) => h("a", { href: scopeHref(path, sc), class: id === o.tab ? "on" : "", "aria-current": id === o.tab ? "page" : false }, label)));
  // адрес всегда несёт область (даже если пришли по пункту шапки «Кабинет» без параметров)
  const want = scopeHref(o.path, sc, o.keep);
  if (!o.keep && location.hash.split("?")[0] === want.split("?")[0] && location.hash !== want && !/[?&](q|sort|dir|st|page)=/.test(location.hash)) history.replaceState(null, "", want);
  return h("div", { class: "cabinet" },
    h("section", { class: `scope-bar ${tSel ? "has-task" : ""} ${dates.length ? "has-dates" : ""}`.trim(), "aria-label": "Что проверяем: область для всех вкладок кабинета" },
      field("Группа", gSel), field("Глава", chSel), field("Работа", woSel), tSel ? field("Задание", tSel) : null, field("Период", pSel), ...dates),
    tabs, o.note ? h("p", { class: "sc-note small" }, o.note) : "");
}

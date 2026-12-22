// Кабинет преподавателя: 10 таблица группы (§11: фильтр по группе, поиск, сортировки, «Пройдено», массовые действия),
// 11 разбор студента (клики на фото, даты), аттестация (код на пару, проверка акта, защита), частые ошибки, выгрузка.
import type { Act, Api, AttemptDetail, AttemptRow, Cell, GroupTable } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { announce, badge, btn, field, h, icon, link, modal, nn, pad3, s, toast } from "../ui/dom.ts";
import type { Kid } from "../ui/dom.ts";
import { PhotoStage, cellOf } from "../ui/photo.ts";
import { fmtDate, fmtDay, fullName, matchName, plural, ruCollator, shortName } from "../core/text.ts";
import { caps, crumbs, errorBox } from "./ctx.ts";
import { apiScope, cabinetFrame, normalizeScope, readScope, scopeHref, scopeText, taskOf, woOf } from "./teacher-scope.ts";
import type { TScope } from "./teacher-scope.ts";
import type { Ctx } from "./ctx.ts";
import { TYPE_NAMES } from "./engines.ts";

type Group = { id: number; name: string; specialty: string; students: number; online: number };
type Row = GroupTable["rows"][number];
// §11.6: группа/блокировка/вход — на уровне строки (сервер); демо дублирует в StudentRef
const rGroup = (r: Row) => r.group ?? r.student.group ?? null;
const rBlocked = (r: Row) => r.blocked ?? r.student.blocked ?? false;
const rLogin = (r: Row) => r.lastLoginAt ?? r.student.lastLoginAt ?? null;
const PAGE = 30;

async function download(api: Api, sc: TScope, kind: "grades" | "attempts", ids?: number[]) {
  try {
    let href: string, revoke = false;
    if (api.tExportFile) { href = URL.createObjectURL(await api.tExportFile(sc.g, apiScope(sc), kind, ids)); revoke = true; }
    else href = api.tExportUrl(sc.g, apiScope(sc), kind, ids);
    const part = sc.task ? sc.task.split("/").slice(-2).join("-") : sc.wo ?? sc.ch;
    const period = sc.from || sc.to ? `-${sc.from ?? ""}_${sc.to ?? ""}` : "";
    const a = h("a", { href, download: `ksik-${sc.g}-${part}${period}-${kind}${ids?.length ? `-выбранные-${ids.length}` : ""}.csv`, class: "sr-only" });
    document.body.append(a); a.click(); a.remove();
    if (revoke) setTimeout(() => URL.revokeObjectURL(href), 5000);
    toast("CSV для журнала: UTF-8, разделитель «;».");
  } catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось выгрузить", "error"); }
}

function namesList(rows: Row[]): HTMLElement {
  const shown = rows.slice(0, 10);
  return h("ul", { class: "names", role: "list" }, shown.map((r) => h("li", {}, `${fullName(r.student.name)} · ${rGroup(r)?.name ?? ""}`)),
    rows.length > 10 ? h("li", { class: "muted" }, `и ещё ${rows.length - 10}`) : null);
}

/** Подтверждение удаления/блокировки (§11.4–11.5): число и ФИО (до 10, далее «и ещё N»). */
export async function confirmAction(api: Api, kind: "delete" | "block" | "unblock", rows: Row[], sc: TScope): Promise<boolean> {
  const n = rows.length;
  const who = `${n} ${plural(n, "профиль", "профиля", "профилей")}`;
  const body = kind === "delete"
    ? h("div", {}, h("p", {}, h("strong", {}, "Удаление необратимо: "), "стираются студент и все его попытки, акты и отметки. В журнал действий запишется, кто, когда и сколько удалил."), namesList(rows),
      h("p", { class: "muted small" }, "Сначала можно сохранить данные:"), btn("Выгрузить CSV выбранных", { icon: "download", cls: "sm", onclick: () => void download(api, sc, "grades", rows.map((r) => r.student.id)) }))
    : kind === "block"
      ? h("div", {}, h("p", {}, "Заблокированные не смогут войти (увидят «Учётная запись заблокирована. Обратитесь к преподавателю.»), их активные сессии сразу закроются. Данные сохраняются, разблокировать можно в любой момент."), namesList(rows))
      : h("div", {}, h("p", {}, "Студенты снова смогут входить."), namesList(rows));
  const v = await modal({ title: kind === "delete" ? `Удалить ${who}?` : kind === "block" ? `Заблокировать ${who}?` : `Разблокировать ${who}?`, body, cls: kind === "delete" ? "danger" : "",
    actions: [{ label: "Отмена", value: "cancel" }, { label: kind === "delete" ? `Удалить ${n}` : kind === "block" ? `Заблокировать ${n}` : `Разблокировать ${n}`, value: "ok", kind: kind === "delete" ? "danger" : "primary", icon: kind === "delete" ? "trash" : kind === "block" ? "block" : "unlock" }] });
  return v === "ok";
}

async function codeDialog(c: Ctx, groups: Group[], g: number | "all", ch: string) {
  const sel = h("select", {}, groups.map((x) => h("option", { value: String(x.id), selected: x.id === g }, x.name))) as HTMLSelectElement;
  const v = await modal({ title: "Код аттестации на пару", body: h("div", { class: "form-stack" }, field("Группа", sel), h("p", { class: "muted small" }, "Код одноразовый на студента, действует 90 минут. Выведи его на экран в начале пары.")),
    actions: [{ label: "Отмена", value: "cancel" }, { label: "Создать код", value: "ok", kind: "primary", icon: "key" }] });
  if (v !== "ok") return;
  try {
    const r = await c.api.tAttestationCode({ groupId: Number(sel.value), chapterId: ch });
    const big = h("p", { class: "code-show mono", tabindex: "-1" }, r.code);
    await modal({ title: `Код для группы ${groups.find((x) => x.id === Number(sel.value))?.name ?? ""}`, cls: "code-modal",
      body: h("div", {}, big, h("p", { class: "mono" }, `действует до ${fmtDate(r.closesAt, true)}`),
        btn("На весь экран (проектор)", { icon: "full", onclick: () => void big.requestFullscreen?.().catch(() => undefined) })),
      actions: [{ label: "Готово", value: "cancel", kind: "primary" }] });
  } catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось создать код", "error"); }
}

function cellView(cell: Cell | undefined): HTMLElement {
  if (!cell || cell.status === "not_started") return h("span", { class: "cell none", title: "не начат" }, "—");
  if (cell.status === "closed") return h("span", { class: "cell ok", title: `закрыт ${fmtDate(cell.closedAt, true)}` }, icon("check"), h("span", { class: "mono" }, String(cell.firstTryPct ?? "")), h("span", { class: "sr-only" }, " закрыт"));
  return h("span", { class: "cell prog", title: "в работе" }, h("span", { class: "mono" }, `${cell.correct}/${cell.total}`), h("span", { class: "mini" }, h("i", { class: "mini-fill" })), h("span", { class: "sr-only" }, " в работе"));
}
/** Ячейка задания (уровень «наряд»): решено / пробовал / не начинал + число попыток. */
function taskCellView(cell: Cell | undefined): HTMLElement {
  const n = cell?.attempts ?? cell?.total ?? 0;
  if (!cell || cell.status === "not_started") return h("span", { class: "cell none", title: "не приступал" }, "—");
  if (cell.status === "closed") {
    const first = cell.firstTryPct === 100;
    return h("span", { class: `cell ok ${first ? "" : "late"}`, title: `${first ? "верно с первой попытки" : `решено, попыток: ${n}`} · ${fmtDate(cell.closedAt, true)}` },
      icon(first ? "check" : "returns"), h("span", { class: "mono" }, `${n}`), h("span", { class: "sr-only" }, first ? " верно с первой" : ` решено с ${n}-й попытки`));
  }
  return h("span", { class: "cell bad", title: `не решено, попыток: ${n} · последняя ${fmtDate(cell.lastAt, true)}` }, icon("cross"), h("span", { class: "mono" }, `${n}`), h("span", { class: "sr-only" }, " не решено"));
}
const RESULT_RU: Record<string, string> = { correct: "верно", wrong: "неверно", partial: "частично" };

/** Общая загрузка для вкладок кабинета: группы, дерево глав, нормализованная область (адрес ← localStorage). */
async function cabinetData(c: Ctx) {
  const [{ groups }, outline] = await Promise.all([c.api.tGroups(), c.api.tOutline()]);
  const sc = normalizeScope(readScope(c.query), outline, groups);
  return { groups, outline, sc };
}

// ======================= 10 таблица группы (по области) =======================
export async function teacherGroupScreen(c: Ctx): Promise<void> {
  const { groups, outline, sc } = await cabinetData(c);
  const q = c.query;
  // в задании сначала те, кто отвечал (по дате последнего ответа), в главе и наряде — по ФИО
  const defSort = sc.task ? "last" : "name", defDir = sc.task ? "desc" : "asc";
  const state = {
    st: q.get("st") ?? "all", q: q.get("q") ?? "", sort: q.get("sort") ?? defSort, dir: (q.get("dir") ?? defDir) as "asc" | "desc",
    flags: q.get("flags") === "1", behind: q.get("behind") === "1", page: Number(q.get("page") ?? 1),
  };
  const level = sc.task ? "task" : sc.wo ? "wo" : "chapter";
  const wo = woOf(outline, sc), tk = taskOf(outline, sc);
  const ch = outline.chapters.find((x) => x.id === sc.ch);
  let data: GroupTable = { columns: [], rows: [] };
  let selected = new Set<number>();
  const extra = () => {
    const p: Record<string, string> = {};
    if (state.st !== "all") p.st = state.st;
    if (state.q) p.q = state.q;
    if (state.sort !== defSort) p.sort = state.sort;
    if (state.dir !== defDir) p.dir = state.dir;
    if (state.flags) p.flags = "1";
    if (state.behind) p.behind = "1";
    if (state.page > 1) p.page = String(state.page);
    return p;
  };
  const sync = () => history.replaceState(null, "", scopeHref("t", sc, extra()));
  const gName = sc.g === "all" ? "Все группы" : `Группа ${groups.find((x) => x.id === sc.g)?.name ?? ""}`;
  const title = h("h1", { class: "display-s" }, level === "chapter" ? `${gName} · Глава ${ch?.no ?? 1}` : level === "wo" ? `${gName} · Наряд ${wo!.no}` : `${gName} · ${wo!.no} · №${tk!.no}`);
  const sub = level === "chapter" ? null : h("p", { class: "lead t-sub" }, level === "wo" ? `«${wo!.title}» — по заданиям наряда` : `${tk!.type} «${tk!.title}» — по студентам`);
  const meta = h("p", { class: "mono muted" });
  const tableBox = h("div", { class: "tbl-wrap", tabindex: "0", role: "region", "aria-label": "Таблица (прокрутка)" });
  const bulk = h("div", { class: "bulk", role: "region", "aria-label": "Действия с выбранными", hidden: true });
  const info = h("p", { class: "mono small muted", role: "status" });
  const errs = h("div", { class: "fe-strip" });

  const stOpts: [string, string][] = level === "chapter"
    ? [["all", "все"], ["not_started", "не начали"], ["in_progress", "в работе"], ["completed", "прошли главу (допуск)"], ["exam_failed", "не сдали аттестацию"], ["blocked", "заблокированные"]]
    : [["all", "все"], ["not_started", "не приступали"], ["in_progress", level === "task" ? "пробовали, не решили" : "в работе"], ["completed", level === "task" ? "решили" : "решили всё"], ["first_wrong", "ошиблись с первой"], ["blocked", "заблокированные"]];
  if (!stOpts.some(([v]) => v === state.st)) state.st = "all";
  const stSel = h("select", { id: "f-st", onchange: () => { state.st = stSel.value; state.page = 1; draw(); } },
    stOpts.map(([v, t]) => h("option", { value: v, selected: state.st === v }, t))) as HTMLSelectElement;
  const search = h("input", { id: "f-q", type: "search", placeholder: "Поиск по фамилии или имени", value: state.q, autocomplete: "off",
    oninput: () => { state.q = search.value; state.page = 1; draw(); } }) as HTMLInputElement;
  const tog = (label: string, key: "flags" | "behind", ic?: string) => {
    const b = h("button", { type: "button", class: "btn secondary toggle", "aria-pressed": String(state[key]) }, ic ? icon(ic as never) : null, h("span", {}, label));
    b.addEventListener("click", () => { state[key] = !state[key]; b.setAttribute("aria-pressed", String(state[key])); state.page = 1; draw(); });
    return b;
  };
  const taskCols = () => data.columns.filter((x) => x.kind === "task");

  const filtered = (): Row[] => {
    let rows = data.rows.filter((r) => matchName(state.q, r.student.name));
    const att = (r: Row) => r.cells.attestation?.status;
    if (level === "chapter") {
      if (state.st === "not_started") rows = rows.filter((r) => (r.progressPct ?? 0) === 0 && Object.values(r.cells).every((x) => x.status === "not_started"));
      if (state.st === "in_progress") rows = rows.filter((r) => !r.completedAt && Object.values(r.cells).some((x) => x.status !== "not_started"));
      if (state.st === "completed") rows = rows.filter((r) => r.completedAt);
      if (state.st === "exam_failed") rows = rows.filter((r) => att(r) === "failed" && !r.completedAt);
    } else {
      const cs = (r: Row) => taskCols().map((x) => r.cells[x.id]);
      if (state.st === "not_started") rows = rows.filter((r) => cs(r).every((x) => !x || x.status === "not_started"));
      if (state.st === "in_progress") rows = rows.filter((r) => cs(r).some((x) => x && x.status !== "not_started") && !cs(r).every((x) => x?.status === "closed"));
      if (state.st === "completed") rows = rows.filter((r) => cs(r).every((x) => x?.status === "closed"));
      if (state.st === "first_wrong") rows = rows.filter((r) => cs(r).some((x) => x?.firstTryPct === 0));
    }
    if (state.st === "blocked") rows = rows.filter((r) => rBlocked(r));
    if (state.flags) rows = rows.filter((r) => r.flags > 0);
    if (state.behind) { const avg = data.rows.reduce((s2, r) => s2 + (r.progressPct ?? 0), 0) / (data.rows.length || 1); rows = rows.filter((r) => (r.progressPct ?? 0) < avg); }
    const key: Record<string, (r: Row) => string | number> = {
      name: (r) => `${r.student.name.last} ${r.student.name.first}`, group: (r) => `${rGroup(r)?.name ?? ""} ${r.student.name.last}`,
      progress: (r) => r.progressPct ?? 0, completed: (r) => r.completedAt ?? "", login: (r) => rLogin(r) ?? "", attestation: (r) => r.cells.attestation?.scorePct ?? -1,
      wo: (r) => r.cells.wo?.closedAt ?? "", attempts: (r) => r.task?.attempts ?? r.cells[tk?.key ?? ""]?.attempts ?? 0,
      first: (r) => (r.task?.firstTry == null ? -1 : r.task.firstTry ? 1 : 0), last: (r) => r.task?.lastAt ?? "", hint: (r) => r.task?.hintMax ?? 0,
    };
    const f = key[state.sort] ?? key.name!;
    rows.sort((a, b) => { const x = f(a), y = f(b); const r = typeof x === "number" && typeof y === "number" ? x - y : ruCollator.compare(String(x), String(y)); return state.dir === "asc" ? r : -r; });
    return rows;
  };

  const sortTh = (label: string, key: string, cls = "") => {
    const on = state.sort === key;
    return h("th", { scope: "col", class: cls, "aria-sort": on ? (state.dir === "asc" ? "ascending" : "descending") : "none" },
      h("button", { type: "button", class: "th-sort", onclick: () => { state.dir = on && state.dir === "asc" ? "desc" : "asc"; state.sort = key; draw(); } }, label, h("span", { class: "sort-ic", "aria-hidden": "true" }, on ? (state.dir === "asc" ? "↑" : "↓") : "↕")));
  };
  /** Заголовок колонки = переход вглубь (наряд → задания, задание → студенты). */
  const drillTh = (label: string, title: string, next: TScope, cls: string) =>
    h("th", { scope: "col", class: cls }, h("a", { class: "th-drill", href: scopeHref("t", next), title: `Открыть: ${title}` }, label, h("span", { class: "sr-only" }, ` — ${title}`)));

  const one = async (kind: "delete" | "block" | "unblock", r: Row) => act(kind, [r]);
  const act = async (kind: "delete" | "block" | "unblock", rows: Row[]) => {
    if (!rows.length || !(await confirmAction(c.api, kind, rows, sc))) return;
    try {
      const ids = rows.map((r) => r.student.id);
      if (kind === "delete") { const { deleted } = await c.api.tDeleteStudents(ids); toast(`Удалено профилей: ${deleted}.`); }
      else { const { updated } = await c.api.tBlockStudents(ids, kind === "block"); toast(`${kind === "block" ? "Заблокировано" : "Разблокировано"}: ${updated}.`); }
      ids.forEach((id) => selected.delete(id));
      await load();
    } catch (e) { toast(e instanceof ApiError ? e.message : "Действие не выполнено", "error"); }
  };
  const studentHref = (id: number, attemptId?: number | null) => scopeHref(attemptId ? `t/student/${id}/a/${attemptId}` : `t/student/${id}`, sc);

  const draw = () => {
    sync();
    const online = sc.g === "all" ? groups.reduce((s2, g) => s2 + g.online, 0) : groups.find((x) => x.id === sc.g)?.online ?? 0;
    meta.textContent = `${data.rows.length} ${plural(data.rows.length, "студент", "студента", "студентов")}${sc.from || sc.to ? " с ответами в периоде" : ""} · онлайн ${online} · обновлено ${fmtDate(new Date().toISOString(), true)}`;
    const rows = filtered();
    const pages = Math.max(1, Math.ceil(rows.length / PAGE));
    state.page = Math.min(state.page, pages);
    const pageRows = rows.slice((state.page - 1) * PAGE, state.page * PAGE);
    const allOnPage = pageRows.length > 0 && pageRows.every((r) => selected.has(r.student.id));
    const headBox = h("input", { type: "checkbox", "aria-label": "Выбрать всех на странице", checked: allOnPage,
      onchange: (e: Event) => { const on = (e.target as HTMLInputElement).checked; pageRows.forEach((r) => (on ? selected.add(r.student.id) : selected.delete(r.student.id))); draw(); } }) as HTMLInputElement;
    if (!allOnPage && pageRows.some((r) => selected.has(r.student.id))) headBox.indeterminate = true;
    const rowMenu = (r: Row) => h("td", { class: "act-cell" }, h("details", { class: "row-menu" }, h("summary", { class: "btn ghost sm" }, "Действия"),
      h("div", { class: "menu" },
        link("Разбор студента", studentHref(r.student.id), { kind: "ghost", icon: "search" }),
        rBlocked(r) ? btn("Разблокировать", { kind: "ghost", icon: "unlock", onclick: () => void one("unblock", r) }) : btn("Заблокировать", { kind: "ghost", icon: "block", onclick: () => void one("block", r) }),
        btn("Удалить профиль", { kind: "ghost", icon: "trash", cls: "danger-t", onclick: () => void one("delete", r) }))));
    const lead = (r: Row) => {
      const sel = selected.has(r.student.id);
      return [h("td", { class: "chk" }, h("input", { type: "checkbox", checked: sel, "aria-label": `Выбрать: ${fullName(r.student.name)}`, onchange: (e: Event) => { (e.target as HTMLInputElement).checked ? selected.add(r.student.id) : selected.delete(r.student.id); draw(); } })),
        h("th", { scope: "row", class: "name" }, h("a", { href: studentHref(r.student.id) }, shortName(r.student.name)),
          rBlocked(r) ? h("span", { class: "lock-tag", title: "Заблокирован" }, icon("block"), "заблок.") : null),
        sc.g === "all" ? h("td", { class: "mono" }, rGroup(r)?.name ?? "—") : null];
    };
    const leadHead = () => [h("th", { scope: "col", class: "chk" }, headBox), sortTh("ФИО", "name", "name"), sc.g === "all" ? sortTh("Группа", "group") : null];
    let head: Kid[], body: (r: Row) => Kid[];
    if (level === "chapter") {
      const wos = data.columns.filter((x) => x.kind === "wo");
      head = [...leadHead(), ...wos.map((x) => drillTh(x.no, `наряд ${x.no} «${x.title}» по заданиям`, { ...sc, wo: x.id, task: null }, "wo-col")),
        sortTh("Глава", "progress"), sortTh("Аттестация", "attestation"), h("th", { scope: "col" }, "Акт"), sortTh("Пройдено", "completed"), h("th", { scope: "col" }, "Флаги"), sortTh("Вход", "login"), h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Действия"))];
      body = (r) => {
        const a = r.cells.attestation;
        return [...lead(r), wos.map((x) => h("td", { class: "c" }, cellView(r.cells[x.id]))),
          h("td", { class: "mono" }, `${r.progressPct ?? 0} %`),
          h("td", { class: "mono" }, !a || a.status === "not_started" ? "—" : a.status === "passed" ? h("span", { class: "att ok" }, `${a.scorePct} %`, h("small", {}, " допуск")) : a.status === "failed" ? h("span", { class: "att bad" }, `${a.scorePct} %`, h("small", {}, " нет")) : "идёт"),
          h("td", {}, r.actState === "defended" ? h("span", { class: "ok-t" }, "защищён") : r.actState === "ready" ? "готов" : r.actState === "failed" ? h("span", { class: "bad-t" }, "не защищён") : "—"),
          h("td", { class: "mono" }, r.completedAt ? fmtDate(r.completedAt) : "—"),
          h("td", {}, r.flags ? h("span", { class: "flag-t" }, icon("flag"), String(r.flags), h("span", { class: "sr-only" }, " флагов")) : ""),
          h("td", { class: "mono" }, fmtDay(rLogin(r))), rowMenu(r)];
      };
    } else if (level === "wo") {
      const ts = taskCols();
      head = [...leadHead(), ...ts.map((x) => drillTh(`№${x.no}`, `задание №${x.no} «${x.title}» по студентам`, { ...sc, task: x.id }, "wo-col task-col")),
        sortTh("Решено", "progress"), sortTh("Наряд закрыт", "wo"), h("th", { scope: "col" }, "Флаги"), sortTh("Вход", "login"), h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Действия"))];
      body = (r) => [...lead(r), ts.map((x) => h("td", { class: "c" }, taskCellView(r.cells[x.id]))),
        h("td", { class: "mono" }, `${r.progressPct ?? 0} %`),
        h("td", { class: "mono" }, r.cells.wo?.status === "closed" ? fmtDate(r.cells.wo.closedAt, true) : r.cells.wo?.status === "in_progress" ? "в работе" : "—"),
        h("td", {}, r.flags ? h("span", { class: "flag-t" }, icon("flag"), String(r.flags)) : ""), h("td", { class: "mono" }, fmtDay(rLogin(r))), rowMenu(r)];
    } else {
      head = [...leadHead(), sortTh("Попыток", "attempts"), sortTh("Верно с первой", "first"), h("th", { scope: "col" }, "Последний ответ"), sortTh("Дата", "last"), sortTh("ТАКТ", "hint"),
        h("th", { scope: "col" }, "Разбор попытки"), h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Действия"))];
      body = (r) => {
        const t = r.task;
        const res = t?.lastResult;
        return [...lead(r),
          h("td", { class: "mono c" }, t?.attempts ? String(t.attempts) : "—"),
          h("td", {}, t?.firstTry == null ? h("span", { class: "muted" }, "—") : t.firstTry ? h("span", { class: "ok-t yn" }, icon("check"), "да") : h("span", { class: "bad-t yn" }, icon("cross"), "нет")),
          h("td", { class: "last-ans" }, res ? h("span", { class: `res-tag ${res}` }, RESULT_RU[res] ?? res) : null, h("span", { class: "ans-text", title: t?.lastAnswer ?? "" }, t?.lastAnswer || (res ? "" : "не приступал"))),
          h("td", { class: "mono" }, t?.lastAt ? fmtDate(t.lastAt, true) : "—"),
          h("td", { class: "mono" }, t?.attempts ? `${t.hintMax} из 3` : "—"),
          h("td", {}, t?.lastAttemptId ? link("клики и ответ", studentHref(r.student.id, t.lastAttemptId), { kind: "link", iconEnd: "arrow" }) : h("span", { class: "muted" }, "—")),
          rowMenu(r)];
      };
    }
    const table = h("table", { class: `tbl gtable lvl-${level}` },
      h("caption", { class: "sr-only" }, `${title.textContent}: ${level === "chapter" ? "статус нарядов, аттестация, даты" : level === "wo" ? "задания наряда: решено, попытки" : "попытки, первая попытка, последний ответ, дата"}`),
      h("thead", {}, h("tr", {}, head)),
      h("tbody", {}, pageRows.map((r) => h("tr", { class: `${selected.has(r.student.id) ? "sel" : ""} ${rBlocked(r) ? "blocked" : ""}` }, body(r)))));
    tableBox.replaceChildren(...nn(table, pageRows.length ? null : h("p", { class: "empty" }, sc.from || sc.to ? "В этом периоде ответов нет. Измени период или фильтры." : "Никого не нашлось. Измени поиск или фильтры.")));
    const pager = pages > 1 ? h("nav", { class: "pager", "aria-label": "Страницы" }, Array.from({ length: pages }, (_, i) => h("button", { type: "button", class: `btn ghost sm ${i + 1 === state.page ? "on" : ""}`, "aria-current": i + 1 === state.page ? "page" : false, onclick: () => { state.page = i + 1; draw(); } }, String(i + 1)))) : null;
    const hint = level === "chapter" ? "ячейка: статус наряда и % с первой попытки · клик по номеру наряда → задания наряда · клик по студенту → разбор"
      : level === "wo" ? "ячейка: решено (галочка — с первой попытки) или нет, число попыток · клик по №задания → по студентам"
        : "последний ответ — что выбрал студент; верный ответ и клики — в разборе попытки";
    info.replaceChildren(`показано ${pageRows.length} из ${rows.length}${rows.length !== data.rows.length ? ` (всего ${data.rows.length})` : ""} · ${hint}`, pager ?? "");
    const selRows = data.rows.filter((r) => selected.has(r.student.id));
    bulk.hidden = !selRows.length;
    bulk.replaceChildren(...nn(h("strong", {}, `Выбрано: ${selRows.length}`),
      allOnPage && rows.length > pageRows.length && selRows.length < rows.length ? btn(`Выбрать всех по фильтру (${rows.length})`, { kind: "link", onclick: () => { rows.forEach((r) => selected.add(r.student.id)); draw(); } }) : null,
      btn("Выгрузить CSV выбранных", { icon: "download", cls: "sm", onclick: () => void download(c.api, sc, "grades", selRows.map((r) => r.student.id)) }),
      btn("Заблокировать", { icon: "block", cls: "sm", onclick: () => void act("block", selRows.filter((r) => !rBlocked(r))) }),
      btn("Разблокировать", { icon: "unlock", cls: "sm", onclick: () => void act("unblock", selRows.filter((r) => rBlocked(r))) }),
      btn("Удалить", { kind: "danger", icon: "trash", cls: "sm", onclick: () => void act("delete", selRows) }),
      btn("Снять выбор", { kind: "link", onclick: () => { selected.clear(); draw(); } })));
    announce(`Показано ${rows.length}`);
  };
  const load = async () => {
    tableBox.replaceChildren(h("p", { class: "muted" }, "Загрузка…"));
    try {
      data = await c.api.tGroupTable(sc.g, apiScope(sc));
      const known = new Set(data.rows.map((r) => r.student.id));
      selected = new Set([...selected].filter((id) => known.has(id)));
      draw();
      const fe = await c.api.tFrequentErrors(sc.g, apiScope(sc));
      const allHref = scopeHref("t/errors", sc);
      errs.replaceChildren(...nn(h("div", {}, h("p", { class: "caps" }, "Типичные ошибки · К5"), h("a", { class: "small", href: allHref }, "все ошибки области →")),
        ...fe.rows.slice(0, 3).map((r) => h("div", { class: "fe" },
          h("p", { class: "row between" }, h("strong", {}, r.label), h("span", { class: "bad-t mono" }, `${r.wrongStudents} из ${r.totalStudents}`)),
          h("p", { class: "muted small" }, r.top.map((t) => `${t.label} (${t.count})`).join(", ")))),
        fe.rows.length ? null : h("p", { class: "muted small" }, "Ошибок в этой области пока нет.")));
    } catch (e) { tableBox.replaceChildren(errorBox(e)); }
  };

  c.root.className = "page teacher";
  c.root.append(...nn(
    cabinetFrame(c, { tab: "groups", sc, outline, groups, path: "t" }),
    h("div", { class: "t-head" },
      h("div", { class: "t-title" }, title, sub, meta),
      h("div", { class: "t-acts" },
        btn("Новая группа", { icon: "plus", onclick: async () => {
          const inp = h("input", { placeholder: "52-55", inputmode: "numeric", autocomplete: "off" }) as HTMLInputElement;
          const v = await modal({ title: "Новая группа", body: field("Номер группы", inp, "4 цифры через дефис, например 52-55. Студенты регистрируются с этим номером."), actions: [{ label: "Отмена", value: "cancel" }, { label: "Создать", value: "ok", kind: "primary" }] });
          if (v !== "ok") return;
          const d = inp.value.replace(/\D/g, "");
          try { await c.api.tCreateGroup(`${d.slice(0, 2)}-${d.slice(2, 4)}`); toast("Группа создана"); c.rerender(); } catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось", "error"); }
        } }),
        btn("Код аттестации на пару", { icon: "key", onclick: () => void codeDialog(c, groups, sc.g, sc.ch) }),
        btn("Выгрузить в журнал", { kind: "primary", icon: "download", onclick: () => void download(c.api, sc, "grades") }),
        h("p", { class: "mono tiny muted" }, `CSV (UTF-8, «;») по выбранной области · ${level === "chapter" ? "наряды с датами, %, аттестация, «Пройдено»" : level === "wo" ? "по заданиям: попытки, с 1-й, решено" : "попытки, с первой, последний ответ, дата"}`))),
    h("div", { class: "filters-row f3" },
      field("Статус", stSel), tog("Только с флагами", "flags", "flag"), tog("Только отстающие", "behind"),
      h("div", { class: "field grow" }, h("label", { for: "f-q", class: "field-label" }, "Поиск"), h("div", { class: "search" }, icon("search"), search))),
    bulk, tableBox, info,
    level === "chapter"
      ? h("div", { class: "legend-row mono small" }, h("span", {}, cellView({ status: "closed", firstTryPct: 86, correct: 0, total: 0, flags: 0 }), " наряд закрыт"),
        h("span", {}, cellView({ status: "in_progress", firstTryPct: null, correct: 3, total: 6, flags: 0 }), " в работе"), h("span", {}, "— не начат"), h("span", {}, icon("block"), " заблокирован"), h("span", {}, icon("flag"), " флаги поведения (без санкций)"))
      : level === "wo" ? h("div", { class: "legend-row mono small" }, h("span", {}, taskCellView({ status: "closed", firstTryPct: 100, correct: 1, total: 1, attempts: 1, flags: 0 }), " верно с первой"),
        h("span", {}, taskCellView({ status: "closed", firstTryPct: 0, correct: 1, total: 3, attempts: 3, flags: 0 }), " решено с 3-й"),
        h("span", {}, taskCellView({ status: "in_progress", firstTryPct: 0, correct: 0, total: 2, attempts: 2, flags: 0 }), " не решено, 2 попытки"), h("span", {}, "— не приступал")) : null,
    errs));
  await load();
}

// ======================= 11 разбор студента =======================
export async function teacherStudentScreen(c: Ctx): Promise<void> {
  const uid = Number(c.params.u);
  const { groups, outline, sc } = await cabinetData(c);
  const ch = sc.ch;
  const data = await c.api.tStudent(uid, apiScope(sc));
  const st = { ...data.student, group: data.group ?? data.student.group ?? null, blocked: data.blocked ?? data.student.blocked ?? false, lastLoginAt: data.lastLoginAt ?? data.student.lastLoginAt ?? null };
  c.title(`Разбор: ${shortName(st.name)}`);
  // группировка попыток по заданию (последний run): ошибки сверху
  const byTask = new Map<string, AttemptRow[]>();
  for (const a of [...data.attempts].reverse()) { const k = `${a.taskKey}|${a.mode}`; byTask.set(k, [...(byTask.get(k) ?? []), a]); }
  const withErrors = [...byTask.values()].filter((list) => list.some((a) => a.result !== "correct")).reverse();
  const selId = Number(c.params.a ?? withErrors[0]?.find((a) => a.result !== "correct")?.id ?? data.attempts[0]?.id ?? 0);
  const exam = data.exams[data.exams.length - 1];
  const detailBox = h("section", { class: "s-detail", "aria-live": "polite" });

  const actions = h("div", { class: "row end" },
    btn("Сбросить наряд", { kind: "danger", icon: "reset", onclick: async () => {
      const wo = data.workOrders.filter((w) => w.runId);
      if (!wo.length) { toast("Нет нарядов для сброса"); return; }
      const sel = h("select", {}, wo.map((w) => h("option", { value: String(w.runId) }, `Наряд ${w.no} «${w.title}»`))) as HTMLSelectElement;
      const v = await modal({ title: "Сбросить наряд?", body: h("div", { class: "form-stack" }, field("Наряд", sel), h("p", { class: "muted small" }, "Старое прохождение уйдёт в архив (не удаляется), студент начнёт наряд заново.")),
        actions: [{ label: "Отмена", value: "cancel" }, { label: "Сбросить", value: "ok", kind: "danger", icon: "reset" }] });
      if (v === "ok") { await c.api.tResetRun(Number(sel.value)); toast("Наряд сброшен"); c.rerender(); }
    } }),
    btn("Сменить вариант", { icon: "returns", onclick: async () => {
      const inp = h("input", { type: "number", min: 1, max: 100, value: String(st.variant || 1) }) as HTMLInputElement;
      const v = await modal({ title: "Сменить вариант", body: field("Вариант (1–100)", inp, "Новые задания пойдут в этом варианте; уже выданные не меняются."), actions: [{ label: "Отмена", value: "cancel" }, { label: "Сменить", value: "ok", kind: "primary" }] });
      if (v === "ok") { try { await c.api.tSetVariant(uid, ch, Number(inp.value)); toast("Вариант изменён"); c.rerender(); } catch (e) { toast(e instanceof ApiError ? e.message : "Ошибка", "error"); } }
    } }),
    exam?.passed && exam.examAttemptId ? btn("Отметить защиту", { kind: "primary", icon: "check", onclick: async () => {
      const cm = h("textarea", { rows: 3 }) as HTMLTextAreaElement;
      const v = await modal({ title: "Устная защита акта", body: field("Комментарий (необязательно)", cm), actions: [{ label: "Отмена", value: "cancel" }, { label: "Не зачтено", value: "no", kind: "danger" }, { label: "Зачтено", value: "yes", kind: "primary", icon: "check" }] });
      if (v === "yes" || v === "no") { await c.api.tOral(exam.examAttemptId!, v === "yes", cm.value || undefined); toast("Защита отмечена"); c.rerender(); }
    } }) : null,
    btn(st.blocked ? "Разблокировать" : "Заблокировать", { icon: st.blocked ? "unlock" : "block", onclick: async () => {
      const row = { student: st, group: st.group ?? undefined, blocked: st.blocked, cells: {}, flags: 0 } as GroupTable["rows"][number];
      if (await confirmAction(c.api, st.blocked ? "unblock" : "block", [row], sc)) { await c.api.tBlockStudents([uid], !st.blocked); c.rerender(); }
    } }),
    btn("Удалить профиль", { kind: "ghost", icon: "trash", cls: "danger-t", onclick: async () => {
      const row = { student: st, group: st.group ?? undefined, cells: {}, flags: 0 } as GroupTable["rows"][number];
      if (await confirmAction(c.api, "delete", [row], { ...sc, g: st.group?.id ?? "all" })) { await c.api.tDeleteStudents([uid]); toast("Профиль удалён"); location.hash = scopeHref("t", sc); }
    } }));

  const left = h("aside", { class: "s-left" },
    h("p", { class: "caps" }, `Ошибки студента · ${sc.task ? `задание №${taskOf(outline, sc)?.no ?? ""}` : sc.wo ? `наряд ${woOf(outline, sc)?.no ?? ""}` : `глава ${ch.replace("ch", "")}`}`),
    withErrors.length ? h("ul", { class: "err-cards", role: "list" }, withErrors.map((list) => {
      const last = list[list.length - 1]!, firstBad = list.find((a) => a.result !== "correct")!;
      return h("li", {}, h("a", { href: scopeHref(`t/student/${uid}/a/${firstBad.id}`, sc), class: `err-card ${list.some((a) => a.id === selId) ? "on" : ""}`, "aria-current": list.some((a) => a.id === selId) ? "true" : false },
        h("p", { class: "mono small" }, caps(firstBad.label)),
        h("p", {}, `${firstBad.errorCode ?? "ошибка"} · подсказка ${firstBad.hintLevel} из 3${firstBad.isReturn ? " · возврат" : ""}`),
        h("p", { class: "muted small" }, `попытка ${last.attemptNo}: ${last.result === "correct" ? "верно" : "неверно"} · ${fmtDate(last.answeredAt, true)}`)));
    })) : h("p", { class: "muted" }, sc.wo || sc.from || sc.to ? "В выбранной области ошибок нет." : "Ошибок нет."),
    exam ? h("div", { class: "err-card static" }, h("p", { class: "mono small" }, "АТТЕСТАЦИЯ"), h("p", {}, `${exam.correct} из ${exam.total} · ${exam.scorePct} %${exam.wrong.length ? `. Ошибки: ${exam.wrong.map((w) => `№${w.no}`).join(", ")}` : ""}`),
      h("p", { class: "muted small" }, `${exam.passed ? "допуск получен" : "нет допуска"} · ${fmtDate(exam.finishedAt ?? exam.at, true)}${exam.oral?.ok === true ? " · защита: зачтено" : exam.oral?.ok === false ? " · защита: не зачтено" : ""}`)) : null,
    data.flags.map((f) => h("div", { class: "flag-card" }, h("p", { class: "mono small" }, icon("flag"), ` ФЛАГ · ${fmtDate(f.at, true)}`),
      h("p", {}, { too_fast: `${f.count} ответов подряд быстрее 3 секунд.`, tab_hidden: `Уходил со вкладки: ${f.count} раз.`, copy: `Копирование текста: ${f.count}.`, paste: `Вставка текста: ${f.count}.`, spray: "Много отметок наугад.", same_errors: "Одинаковые ошибки с другим студентом.", two_devices: "Два устройства одновременно." }[f.kind] ?? f.kind),
      h("p", { class: "muted small" }, "Проверить на паре. Без санкций."))),
    h("p", { class: "caps" }, "Даты по нарядам"),
    h("table", { class: "tbl dates" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Наряд"), h("th", { scope: "col" }, "Статус"), h("th", { scope: "col" }, "Закрыт"))),
      h("tbody", {}, data.workOrders.map((w) => h("tr", {}, h("td", {}, `${w.no} ${w.title}`), h("td", {}, w.status === "closed" ? `закрыт · ${w.firstTryPct ?? "—"} %` : w.status === "in_progress" ? `в работе ${w.correct}/${w.total}` : "—"), h("td", { class: "mono" }, fmtDate(w.closedAt, true)))))));

  c.root.className = "page teacher-student";
  c.root.append(
    cabinetFrame(c, { tab: "groups", sc, outline, groups, path: c.params.a ? `t/student/${uid}/a/${c.params.a}` : `t/student/${uid}` }),
    h("div", { class: "ts-head" },
      crumbs([[st.group ? `Группа ${st.group.name}` : "Группы", scopeHref("t", { ...sc, g: st.group?.id ?? sc.g })], [scopeText({ ...sc, g: "all" }, outline, groups).split(" · ").slice(1, 4).join(" · "), null], ["К4 разбор попытки", null]]),
      h("div", { class: "row wrap" }, h("h1", { class: "display-s" }, shortName(st.name)), st.blocked ? badge("blocked") : null,
        h("p", { class: "mono muted" }, `${fullName(st.name)} · ${st.login} · вариант ${pad3(st.variant)} · аттестация ${exam ? `${exam.scorePct} %` : "—"} · защита ${exam?.oral?.ok === true ? "зачтено" : exam?.oral?.ok === false ? "не зачтено" : "не проведена"} · вход ${fmtDate(st.lastLoginAt, true)}`)),
      actions),
    h("div", { class: "ts-body" }, left, detailBox));
  if (selId) await renderAttempt(c, selId, detailBox, data.attempts, uid, sc);
  else detailBox.append(h("p", { class: "muted" }, "Попыток пока нет."));
}

async function renderAttempt(c: Ctx, id: number, box: HTMLElement, all: AttemptRow[], uid: number, sc: TScope) {
  const aHref = (aid: number) => scopeHref(`t/student/${uid}/a/${aid}`, sc);
  let d: AttemptDetail;
  try { d = (await c.api.tAttempt(id)).attempt; } catch (e) { box.replaceChildren(errorBox(e)); return; }
  const siblings = all.filter((a) => a.taskKey === d.taskKey && a.mode === d.mode).sort((a, b) => (a.shownAt < b.shownAt ? -1 : 1));
  const tabs = h("div", { class: "tabs", role: "tablist", "aria-label": "Попытки" }, siblings.map((a, i) => h("a", { role: "tab", href: aHref(a.id), class: a.id === id ? "on" : "", "aria-selected": String(a.id === id) },
    `Попытка ${i + 1} · ${a.result === "correct" ? "верно" : a.result === "partial" ? "частично" : "неверно"}`)));
  const ans = d.answer as Record<string, any>;
  const resp = d.response as Record<string, any>;
  let picked = "—", need = "—";
  const opt = (list: { id: string; text: string }[] | undefined, oid: string) => list?.find((o) => o.id === oid)?.text ?? oid;
  const p = d.payload as Record<string, any>;
  switch (d.task.engine) {
    case "find": {
      const clicks = d.actions.filter((a) => a.kind === "click");
      picked = (resp.marks as { x: number; y: number }[] ?? []).map((m, i) => `${cellOf(m.x, m.y)} · ${clicks.find((cl) => cl.x === m.x && cl.y === m.y)?.zoneName ?? `отметка ${i + 1}`}`).join("; ") || "—";
      need = d.zones.filter((z) => z.target).map((z) => z.name).join("; "); break;
    }
    case "label": picked = `${Object.keys(resp.assign ?? {}).length} зон подписано`; need = `${d.zones.length} зон: ${[...new Set(d.zones.map((z) => z.name))].join(", ")}`; break;
    case "choice": picked = (resp.selected ?? []).map((x: string) => opt(p.options, x)).join("; "); need = (ans.correct ?? []).map((x: string) => opt(p.options, x)).join("; "); break;
    case "match": picked = Object.entries(resp.pairs ?? {}).map(([l, r]) => `${opt(p.left, l)} → ${opt(p.right, r as string)}`).join("; "); need = Object.entries(ans.pairs ?? {}).map(([l, r]) => `${opt(p.left, l)} → ${opt(p.right, r as string)}`).join("; "); break;
    case "input": picked = resp.value ?? "—"; need = ans.number ? `${ans.number.value}${ans.number.tol ? ` ± ${ans.number.tol}` : ""}` : ans.hex != null ? `0x${Number(ans.hex).toString(16).toUpperCase()}` : (ans.text ?? []).join(" / "); break;
    case "uart": picked = resp.value ?? "—"; need = `0x${Number(ans.byte).toString(16).toUpperCase()}`; break;
    case "diag": picked = `${opt(p.causes, resp.cause)} / ${opt(p.actions, resp.action)}`; need = `${opt(p.causes, ans.cause)} / ${opt(p.actions, ans.action)} · осмотреть: ${(ans.mustInspect ?? []).join(", ")}`; break;
  }
  const firstAct = d.actions[0]?.tMs;
  const info = h("dl", { class: "kv" },
    h("div", {}, h("dt", {}, "Выбрал"), h("dd", { class: d.result === "correct" ? "ok-t" : "bad-t" }, picked)),
    h("div", {}, h("dt", {}, "Нужно"), h("dd", { class: "ok-t" }, need)),
    h("div", {}, h("dt", {}, "Код ошибки"), h("dd", { class: "mono" }, d.errorCode ?? "—")),
    h("div", {}, h("dt", {}, "Подсказки ТАКТ"), h("dd", {}, `ступень ${d.hintLevel} из 3`)),
    h("div", {}, h("dt", {}, "Время"), h("dd", {}, `показ ${fmtDate(d.shownAt, true)}`, h("br"), `${firstAct != null ? `первое действие ${Math.round(firstAct / 1000)} с · ` : ""}ответ ${Math.round(d.durationMs / 1000)} с`)),
    h("div", {}, h("dt", {}, "Масштаб"), h("dd", {}, `${Math.round((Math.max(1, ...d.actions.map((a) => a.zoom ?? 1))) * 100)} % (макс.)`)),
    h("div", {}, h("dt", {}, "Вариант"), h("dd", { class: "mono" }, `${pad3(d.variant)}${d.isReturn ? " · возврат" : ""}`)));
  const nav = h("div", { class: "row between" }, h("span", {}),
    h("div", { class: "row" }, d.neighbors.prevId ? link("предыдущая", aHref(d.neighbors.prevId), { kind: "link", icon: "back" }) : null,
      d.neighbors.nextId ? link("следующая", aHref(d.neighbors.nextId), { kind: "link", iconEnd: "arrow" }) : null));
  let photo: HTMLElement | null = null;
  if (d.photo && (d.task.engine === "find" || d.task.engine === "label")) {
    const stage = new PhotoStage({ photo: d.photo, title: "Фото, как видел студент", maxZoom: 4 });
    stage.polys = d.zones.filter((z) => z.target || d.task.engine === "label").map((z) => ({ id: z.id, poly: z.poly, state: "target" as const, label: d.task.engine === "find" ? `верно · ${z.name}` : z.name }));
    const marks = (resp.marks as { x: number; y: number }[] | undefined) ?? [];
    const clicks = d.actions.filter((a) => a.kind === "click");
    stage.marks = marks.map((m) => { const cl = clicks.find((x) => x.x === m.x && x.y === m.y); const hit = d.zones.some((z) => z.target && z.name === cl?.zoneName); return { x: m.x, y: m.y, verdict: hit ? "hit" as const : "miss" as const, zoneName: cl?.zoneName ?? undefined }; });
    photo = stage.el;
    requestAnimationFrame(() => stage.mount());
  }
  // лента времени
  const total = Math.max(d.durationMs, ...d.actions.map((a) => a.tMs), 1);
  const tl = s("svg", { class: "timeline", viewBox: "0 0 1000 70", role: "img", "aria-label": `Лента времени: ${d.actions.length} действий за ${Math.round(total / 1000)} с` },
    s("line", { class: "tl-axis", x1: 10, x2: 990, y1: 30, y2: 30 }),
    s("text", { class: "tl-t", x: 10, y: 16 }, "0 с"), s("text", { class: "tl-t", x: 990, y: 16, "text-anchor": "end" }, `${Math.round(total / 1000)} с`),
    s("text", { class: "tl-l", x: 10, y: 52 }, "показ"), s("text", { class: `tl-l ${d.result === "correct" ? "ok" : "bad"}`, x: 990, y: 52, "text-anchor": "end" }, d.result === "correct" ? "верно" : "ответ"),
    ...d.actions.filter((a) => a.kind === "click" || a.kind === "inspect" || a.kind === "assign" || a.kind === "select").slice(0, 30).map((a, i) => {
      const x = 10 + (980 * a.tMs) / total;
      const ok = a.zoneName ? d.zones.some((z) => z.target && z.name === a.zoneName) : null;
      return s("g", {}, s("line", { class: `tl-tick ${ok === false ? "bad" : ok ? "ok" : ""}`, x1: x, x2: x, y1: 22, y2: 38 }),
        s("text", { class: `tl-l ${ok === false ? "bad" : ok ? "ok" : ""}`, x, y: i % 2 ? 66 : 52, "text-anchor": "middle" }, a.kind === "click" ? `клик ${i + 1}${a.x != null ? ` · ${cellOf(a.x, a.y ?? 0)}` : ""}` : a.kind === "inspect" ? "осмотр" : "выбор"));
    }));
  box.replaceChildren(
    h("p", { class: "mono small" }, `${caps(d.label)} · ${d.task.type} «${TYPE_NAMES[d.task.type] ?? ""}» · ВАРИАНТ ${pad3(d.variant)} · ${d.mode === "train" ? "ТРЕНИРОВКА" : d.mode === "endless" ? "БЕСКОНЕЧНЫЙ ТЕСТ" : "АТТЕСТАЦИЯ"}`),
    h("h2", {}, d.task.title), h("div", { class: "row between wrap" }, tabs, nav),
    h("div", { class: `att-grid ${photo ? "" : "no-photo"}` }, photo, info),
    h("p", { class: "caps" }, "Лента времени"), tl,
    h("p", { class: "muted small" }, "Верный ответ видит только преподаватель."));
}

// ======================= аттестация: код, проверка акта, защита, результаты области =======================
export async function teacherAttestScreen(c: Ctx): Promise<void> {
  const { groups, outline, sc } = await cabinetData(c);
  const code = h("input", { id: "act-code", class: "mono", placeholder: "XXXXX-XXXXX", autocomplete: "off" }) as HTMLInputElement;
  const out = h("div", { class: "act-check", "aria-live": "polite" });
  const check = async () => {
    out.replaceChildren();
    try {
      const r = await c.api.tActCheck(code.value.trim());
      if (!r.valid || !r.act) { out.append(h("p", { class: "alert error" }, "Акт с таким кодом не найден.")); return; }
      out.append(actSummary(r.act));
    } catch (e) { out.append(errorBox(e)); }
  };
  const resBox = h("div", { class: "tbl-wrap" }, h("p", { class: "muted" }, "Загрузка…"));
  const chScope: TScope = { ...sc, wo: null, task: null };
  c.root.className = "page teacher";
  c.root.append(cabinetFrame(c, { tab: "attest", sc, outline, groups, path: "t/attestation",
    note: sc.wo ? "Аттестация сдаётся по всей главе: наряд и задание здесь не учитываются, группа и период — учитываются." : null }),
  h("div", { class: "attest-grid" },
    h("section", { class: "card" }, h("h2", {}, "Код на пару"), h("p", { class: "muted" }, "Код выводится на экран в начале пары. Студент вводит его на экране «Аттестация главы»."),
      btn("Создать код аттестации", { kind: "primary", icon: "key", onclick: () => void codeDialog(c, groups, sc.g === "all" ? groups[0]?.id ?? "all" : sc.g, sc.ch) }),
      c.api.mode === "demo" ? h("p", { class: "demo-hint" }, "Демо: студенты могут войти и по коду ", h("b", { class: "mono" }, "DEMO-0000"), ".") : null),
    h("section", { class: "card" }, h("h2", {}, "Проверить акт и отметить защиту"),
      h("form", { class: "row", onsubmit: (e: Event) => { e.preventDefault(); void check(); } }, field("Код проверки акта", code, "10 знаков с листа акта"), btn("Проверить", { type: "submit", kind: "primary", iconEnd: "arrow" })), out)),
  h("h2", { class: "sec-h" }, "Результаты аттестации по выбранной области"), resBox);
  try {
    const t = await c.api.tGroupTable(sc.g, apiScope(chScope));
    const localDay = (iso: string) => { const d = new Date(iso); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
    const inP = (iso: string | null | undefined) => !!iso && (!sc.from || localDay(iso) >= sc.from) && (!sc.to || localDay(iso) <= sc.to);
    const rows = t.rows.filter((r) => r.cells.attestation && r.cells.attestation.status !== "not_started" && (!sc.from && !sc.to || inP(r.cells.attestation.closedAt)))
      .sort((a, z) => ruCollator.compare(a.student.name.last, z.student.name.last));
    resBox.replaceChildren(rows.length ? h("table", { class: "tbl gtable" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "ФИО"), sc.g === "all" ? h("th", { scope: "col" }, "Группа") : null, h("th", { scope: "col" }, "Результат"), h("th", { scope: "col" }, "Дата"), h("th", { scope: "col" }, "Акт / защита"), h("th", { scope: "col" }, "Разбор"))),
      h("tbody", {}, rows.map((r) => { const a = r.cells.attestation!; return h("tr", {},
        h("th", { scope: "row", class: "name" }, shortName(r.student.name)), sc.g === "all" ? h("td", { class: "mono" }, rGroup(r)?.name ?? "—") : null,
        h("td", { class: "mono" }, a.status === "passed" ? h("span", { class: "att ok" }, `${a.scorePct} %`, h("small", {}, " допуск")) : a.status === "failed" ? h("span", { class: "att bad" }, `${a.scorePct} %`, h("small", {}, " нет")) : "идёт"),
        h("td", { class: "mono" }, fmtDate(a.closedAt, true)),
        h("td", {}, r.actState === "defended" ? h("span", { class: "ok-t" }, "защищён") : r.actState === "ready" ? "готов к защите" : r.actState === "failed" ? h("span", { class: "bad-t" }, "не защищён") : "—"),
        h("td", {}, link("разбор", scopeHref(`t/student/${r.student.id}`, chScope), { kind: "link", iconEnd: "arrow" }))); }))) : h("p", { class: "empty" }, "В этой области аттестацию ещё никто не сдавал."));
  } catch (e) { resBox.replaceChildren(errorBox(e)); }
}

function actSummary(a: Act): HTMLElement {
  return h("div", { class: "act-sum" },
    h("p", {}, icon("check"), h("strong", {}, " Акт подлинный "), `№ ${a.code} · ${fullName(a.student)} · гр. ${a.group} · ${a.chapter} · ${fmtDate(a.date)} · ${a.scorePct} %`),
    h("ol", {}, a.oral.questions.map((q) => h("li", {}, q))),
    h("p", {}, `Защита: ${a.oral.ok === true ? "зачтено" : a.oral.ok === false ? "не зачтено" : "не проведена"}`),
    link("Открыть акт", `#/act/${a.id}`, { kind: "secondary", icon: "print" }));
}

// ======================= частые ошибки (по области), выгрузка =======================
export async function teacherErrorsScreen(c: Ctx): Promise<void> {
  const { groups, outline, sc } = await cabinetData(c);
  const fe = await c.api.tFrequentErrors(sc.g, apiScope(sc));
  const drill = (key: string) => (sc.task ? null : link("открыть задание", scopeHref("t", { ...sc, task: key }), { kind: "link", iconEnd: "arrow" }));
  c.root.className = "page teacher";
  c.root.append(...nn(cabinetFrame(c, { tab: "errors", sc, outline, groups, path: "t/errors" }),
    h("h1", { class: "display-s" }, "Частые ошибки"),
    h("p", { class: "muted" }, sc.task ? "Что студенты выбирают вместо верного в этом задании." : sc.wo ? "Задания наряда, где ошибаются чаще всего." : "Десять заданий главы, где ошибаются чаще всего."),
    h("div", { class: "tbl-wrap" }, h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Задание"), h("th", { scope: "col" }, "Ошиблись"), h("th", { scope: "col" }, "Что выбирают вместо верного"), sc.task ? null : h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Открыть")))),
      h("tbody", {}, fe.rows.map((r) => h("tr", {}, h("td", {}, r.label), h("td", { class: "mono" }, `${r.wrongStudents} из ${r.totalStudents}`),
        h("td", {}, sc.task ? h("ul", { class: "fe-list", role: "list" }, r.top.map((t) => h("li", {}, h("span", { class: "mono bad-t" }, String(t.count)), " ", t.label))) : r.top.map((t) => `${t.label} (${t.count})`).join("; ")),
        sc.task ? null : h("td", {}, drill(r.taskKey))))))),
    fe.rows.length ? null : h("p", { class: "muted" }, "В этой области ошибок пока нет.")));
}

export async function teacherExportScreen(c: Ctx): Promise<void> {
  const { groups, outline, sc } = await cabinetData(c);
  const level = sc.task ? "task" : sc.wo ? "wo" : "chapter";
  const what = level === "chapter" ? "ФИО, группа, наряды с датами закрытия, % главы, аттестация и её дата, «Пройдено», последний вход"
    : level === "wo" ? "по каждому заданию наряда: попыток, верно с первой, дата решения; статус и дата закрытия наряда"
      : "попыток, верно с первой, последний результат и ответ словами, дата, подсказки ТАКТ";
  c.root.className = "page teacher";
  c.root.append(cabinetFrame(c, { tab: "export", sc, outline, groups, path: "t/export" }),
    h("h1", { class: "display-s" }, "Выгрузка в журнал"),
    h("p", { class: "lead" }, `CSV в UTF-8 с BOM, разделитель «;» — открывается в Excel и LibreOffice. Выгружается выбранная область: ${what}.`),
    h("div", { class: "row wrap" },
      btn("CSV оценок по области", { kind: "primary", icon: "download", onclick: () => void download(c.api, sc, "grades") }),
      btn("CSV всех попыток по области", { icon: "download", onclick: () => void download(c.api, sc, "attempts") })),
    h("h2", { class: "sec-h" }, "Та же область — по группам"),
    h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Группа"), h("th", { scope: "col" }, "Студентов"), h("th", { scope: "col" }, "Оценки"), h("th", { scope: "col" }, "Все попытки"))),
      h("tbody", {}, [{ id: "all" as const, name: "Все группы", students: groups.reduce((s2, g) => s2 + g.students, 0) }, ...groups].map((g) => h("tr", { class: g.id === sc.g ? "sel" : "" }, h("th", { scope: "row" }, g.name), h("td", { class: "mono" }, String(g.students)),
        h("td", {}, btn("CSV оценок", { icon: "download", cls: "sm", onclick: () => void download(c.api, { ...sc, g: g.id }, "grades") })),
        h("td", {}, btn("CSV попыток", { icon: "download", cls: "sm", onclick: () => void download(c.api, { ...sc, g: g.id }, "attempts") })))))));
}

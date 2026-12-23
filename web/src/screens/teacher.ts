// Кабинет преподавателя: 10 таблица группы (§11: фильтр по группе, поиск, сортировки, «Пройдено», массовые действия),
// 11 разбор студента (клики на фото, даты), аттестация (код на пару, проверка акта, защита), частые ошибки, выгрузка.
import { plainRich, woName } from "../core/text.ts";
import type { Access, Act, Api, AttemptDetail, AttemptRow, Cell, Grade, GroupTable, Outline, Schedule, ScheduleChange, ScheduleRow, ScheduleRule, StudentPatch } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { announce, btn, css, field, h, icon, link, modal, nn, pad3, rowMenu, s, toast } from "../ui/dom.ts";
import type { Kid } from "../ui/dom.ts";
import { PhotoStage } from "../ui/photo.ts";
import { groupField } from "../ui/group-field.ts";
import { timeCell, worksTable } from "../ui/works.ts";
import type { WorksTarget } from "../ui/works.ts";
import { fmtDate, fmtOver, fullName, matchStudent, plural, ruCollator, shortName, workTimeText } from "../core/text.ts";
import { addDays, fmtMsk, fmtMskAt, parseMsk } from "../core/msk.ts";
import { caps, errorBox } from "./ctx.ts";
import { apiScope, cabinetFrame, normalizeScope, readScope, scopeHref, taskOf, woOf } from "./teacher-scope.ts";
import type { TScope } from "./teacher-scope.ts";
import type { Ctx } from "./ctx.ts";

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

/** §14.3: «Сейчас» словами — по Москве, ДД.ММ.ГГГГ ЧЧ:ММ независимо от браузера. */
function accessLine(a: Access): string {
  if (a.state === "locked") return `Откроется ${fmtMskAt(a.opensAt)}`;
  if (a.state === "closed") return a.closesAt ? `Закрыт с ${fmtMsk(a.closesAt)}` : "Закрыт";
  return a.closesAt ? `Открыт · закроется ${fmtMskAt(a.closesAt)}` : "Открыт";
}
function ruleLine(r: ScheduleRule | null): string {
  if (!r) return "открыт";
  if (r.state === "closed") return "закрыт";
  const close = r.closesAt ? `, закроется ${fmtMsk(r.closesAt)}` : "";
  return r.state === "date" ? `откроется ${fmtMsk(r.opensAt)}${close}` : `открыт${close}`;
}

/** §14.3: «Расписание» — для группы (или «для всех моих групп», групповое главнее) по каждому наряду и аттестации:
 *  открыт сразу / откроется дата-время / закрыт, необязательная дата закрытия; «Открыть сейчас», «Закрыть сейчас»;
 *  «Открывать по одному наряду в N дней»; «Пройти заново — до N раз». Время московское, по часам сервера. */
async function scheduleDialog(c: Ctx, groups: Group[], outline: Outline, g: number | "all", chId: string) {
  let scope: number | "all" = g;
  let chapter = chId;
  const groupSel = h("select", { id: "sch-g" }, h("option", { value: "all", selected: g === "all" }, "Все мои группы (по умолчанию)"),
    groups.map((x) => h("option", { value: String(x.id), selected: x.id === g }, `Группа ${x.name}`))) as HTMLSelectElement;
  const chSel = h("select", { id: "sch-ch" }, outline.chapters.map((x) => h("option", { value: x.id, selected: x.id === chId }, `Глава ${x.no}`))) as HTMLSelectElement;
  const box = h("div", { class: "sch-box" }, h("p", { class: "muted" }, "Загрузка…"));
  const err = h("p", { class: "field-err", role: "alert", hidden: true });
  const nowLine = h("p", { class: "muted small sch-now" });
  type RowUi = { row: ScheduleRow; sel: HTMLSelectElement; opens: HTMLInputElement; closes: HTMLInputElement; status: HTMLElement; el: HTMLElement };
  let rows: RowUi[] = [];
  let sched: Schedule | null = null;
  const rtInp = h("input", { id: "sch-rt", type: "text", inputmode: "numeric", class: "tl-min mono", maxlength: 2, autocomplete: "off" }) as HTMLInputElement;
  const rtNote = h("span", { class: "muted small" });
  // «Открывать по одному наряду в N дней»
  const serFrom = h("select", { id: "sch-ser-wo" }) as HTMLSelectElement;
  const serStart = h("input", { id: "sch-ser-start", type: "text", class: "mono sch-dt", placeholder: "ДД.ММ.ГГГГ ЧЧ:ММ", autocomplete: "off", spellcheck: "false" }) as HTMLInputElement;
  const serStep = h("input", { id: "sch-ser-step", type: "text", inputmode: "numeric", class: "tl-min mono", value: "2", maxlength: 2, autocomplete: "off" }) as HTMLInputElement;

  const fail = (msg: string, el?: HTMLElement): false => { err.textContent = msg; err.hidden = false; el?.focus(); el?.setAttribute("aria-invalid", "true"); return false; };
  const syncInputs = (u: RowUi) => {
    const st = u.sel.value;
    u.opens.disabled = st !== "date";
    u.closes.disabled = st === "closed" || st === "";
    u.el.dataset.state = st || "inherit";
  };
  const paint = (u: RowUi, r: ScheduleRow) => {
    u.row = r;
    u.sel.value = r.rule?.state ?? "";
    u.opens.value = r.rule?.state === "date" && r.rule.opensAt ? fmtMsk(r.rule.opensAt) : "";
    u.closes.value = r.rule && r.rule.state !== "closed" && r.rule.closesAt ? fmtMsk(r.rule.closesAt) : "";
    u.status.replaceChildren(...nn(r.effective.state === "open" ? h("span", { class: "dot-ok", "aria-hidden": "true" }) : icon("lock"), accessLine(r.effective),
      r.source === "default" && scope !== "all" ? h("span", { class: "muted sch-src" }, ` · как для всех групп (${ruleLine(r.inherited)})`) : null));
    u.status.className = `sch-st st-${r.effective.state}`;
    syncInputs(u);
  };
  const change = (u: RowUi): ScheduleChange | null | false => {
    const st = (u.sel.value || null) as ScheduleRule["state"] | null;
    u.opens.removeAttribute("aria-invalid"); u.closes.removeAttribute("aria-invalid");
    const title = u.row.kind === "exam" ? u.row.title : `наряда ${u.row.no}`;
    let opensAt: string | null = null, closesAt: string | null = null;
    if (st === "date") {
      opensAt = parseMsk(u.opens.value);
      if (!opensAt) return fail(`Когда открыть ${title}: дата и время в виде ДД.ММ.ГГГГ ЧЧ:ММ, например 25.12.2026 09:00.`, u.opens);
    }
    if (st === "date" || st === "open") {
      if (u.closes.value.trim()) {
        closesAt = parseMsk(u.closes.value);
        if (!closesAt) return fail(`Когда закрыть ${title}: ДД.ММ.ГГГГ ЧЧ:ММ или пусто (не закрывать).`, u.closes);
        if (opensAt && closesAt <= opensAt) return fail(`Закрыть ${title} можно только позже, чем открыть.`, u.closes);
      }
    }
    const was = u.row.rule;
    const same = st === null ? was === null : was !== null && was.state === st
      && (st === "closed" || (was.opensAt ?? null) === opensAt && (was.closesAt ?? null) === closesAt);
    return same ? null : { kind: u.row.kind, target: u.row.target, state: st, opensAt, closesAt };
  };
  const quick = async (u: RowUi, state: "open" | "closed") => {
    err.hidden = true;
    const keep = state === "open" && u.row.rule?.closesAt && u.row.rule.state !== "closed" && sched && u.row.rule.closesAt > sched.serverNow ? u.row.rule.closesAt : null;
    try {
      const r = await c.api.tSetSchedule(scope, chapter, [{ kind: u.row.kind, target: u.row.target, state, opensAt: null, closesAt: keep }]);
      sched = r.schedule;
      const fresh = r.schedule.rows.find((x) => x.kind === u.row.kind && x.target === u.row.target);
      if (fresh) paint(u, fresh);
      toast(state === "open" ? `${u.row.kind === "exam" ? "Аттестация открыта" : `${woName(u.row.no)} открыт`}` : `${u.row.kind === "exam" ? "Аттестация закрыта" : `${woName(u.row.no)} закрыт`}`);
    } catch (e) { fail(e instanceof ApiError ? e.message : "Не удалось сохранить"); }
  };
  const load = async () => {
    err.hidden = true;
    try {
      const { schedule } = await c.api.tSchedule(scope, chapter);
      sched = schedule;
      nowLine.textContent = `Время московское, по часам сервера: сейчас ${fmtMsk(schedule.serverNow)}.`;
      const inherit = scope === "all" ? "Открыт (без правила)" : "Как для всех групп";
      rows = schedule.rows.map((r) => {
        const sel = h("select", { "aria-label": `${r.kind === "exam" ? r.title : `${woName(r.no)}`}: режим` },
          h("option", { value: "" }, inherit),
          h("option", { value: "open" }, "Открыт сразу"), h("option", { value: "date" }, "Откроется по дате"), h("option", { value: "closed" }, "Закрыт")) as HTMLSelectElement;
        const dt = (lbl: string) => h("input", { type: "text", class: "mono sch-dt", placeholder: "ДД.ММ.ГГГГ ЧЧ:ММ", autocomplete: "off", spellcheck: "false",
          "aria-label": `${r.kind === "exam" ? r.title : `${woName(r.no)}`}: ${lbl}` }) as HTMLInputElement;
        const u: RowUi = { row: r, sel, opens: dt("когда открыть"), closes: dt("когда закрыть (необязательно)"), status: h("p", {}), el: h("li", {}) };
        sel.addEventListener("change", () => { syncInputs(u); if (sel.value === "date" && !u.opens.value) u.opens.focus(); });
        u.el.className = `sch-row ${r.kind === "exam" ? "sch-exam" : ""}`.trim();
        u.el.append(
          h("div", { class: "sch-what" }, h("span", { class: "mono tl-no" }, r.kind === "exam" ? "А" : r.no), h("span", { class: "sch-title" }, r.title), u.status,
            h("span", { class: "sch-quick" },
              btn("Открыть сейчас", { kind: "link", cls: "sm", onclick: () => void quick(u, "open") }),
              btn("Закрыть сейчас", { kind: "link", cls: "sm", onclick: () => void quick(u, "closed") }))),
          h("label", { class: "sch-f" }, h("span", { class: "sch-l" }, "Режим"), sel),
          h("label", { class: "sch-f" }, h("span", { class: "sch-l" }, "Открыть"), u.opens),
          h("label", { class: "sch-f" }, h("span", { class: "sch-l" }, "Закрыть"), u.closes));
        paint(u, r);
        return u;
      });
      const wos = rows.filter((u) => u.row.kind === "wo");
      serFrom.replaceChildren(...wos.map((u) => h("option", { value: u.row.target }, `с наряда ${u.row.no}`)));
      const firstLocked = wos.find((u) => u.row.effective.state !== "open") ?? wos[0];
      if (firstLocked) serFrom.value = firstLocked.row.target;
      if (!serStart.value) serStart.value = fmtMsk(addDays(schedule.serverNow, 1)).slice(0, 11) + "09:00";
      const rt = schedule.retakes;
      rtInp.value = rt.value != null ? String(rt.value) : "";
      rtInp.placeholder = String(rt.default);
      rtNote.textContent = rt.value == null ? `по умолчанию ${rt.default}` : "";
      box.replaceChildren(h("ul", { class: "sch-list", role: "list" }, rows.map((u) => u.el)));
    } catch (e) { box.replaceChildren(errorBox(e)); }
  };
  groupSel.addEventListener("change", () => { scope = groupSel.value === "all" ? "all" : Number(groupSel.value); void load(); });
  chSel.addEventListener("change", () => { chapter = chSel.value; void load(); });
  void load();
  const fillSeries = () => {
    err.hidden = true;
    const start = parseMsk(serStart.value);
    const step = /^\d{1,2}$/.test(serStep.value.trim()) ? Number(serStep.value.trim()) : NaN;
    if (!start) { fail("Первый наряд: дата и время в виде ДД.ММ.ГГГГ ЧЧ:ММ.", serStart); return; }
    if (!Number.isInteger(step) || step < 1 || step > 30) { fail("Шаг — от 1 до 30 дней.", serStep); return; }
    const wos = rows.filter((u) => u.row.kind === "wo");
    const from = wos.findIndex((u) => u.row.target === serFrom.value);
    wos.slice(Math.max(0, from)).forEach((u, k) => {
      u.sel.value = "date"; u.opens.value = fmtMsk(addDays(start, k * step)); syncInputs(u);
    });
    toast(`Заполнено: ${wos.length - Math.max(0, from)} ${plural(wos.length - Math.max(0, from), "наряд", "наряда", "нарядов")} — проверь и нажми «Сохранить».`);
  };
  const save = async (): Promise<boolean> => {
    err.hidden = true;
    const items: ScheduleChange[] = [];
    for (const u of rows) {
      const ch = change(u);
      if (ch === false) return false;
      if (ch) items.push(ch);
    }
    const raw = rtInp.value.trim();
    const rt = raw === "" ? null : /^\d{1,2}$/.test(raw) ? Number(raw) : NaN;
    const max = sched?.retakes.max ?? 10;
    if (rt !== null && (!Number.isInteger(rt) || rt < 0 || rt > max)) return fail(`«Пройти заново» — от 0 до ${max} раз или пусто (по умолчанию).`, rtInp);
    const rtChanged = sched != null && rt !== sched.retakes.value;
    if (!items.length && !rtChanged) return true;
    try {
      const r = await c.api.tSetSchedule(scope, chapter, items, rtChanged ? rt : undefined);
      toast(r.changed ? "Расписание сохранено" : "Без изменений");
      return true;
    } catch (e) {
      const t = e instanceof ApiError ? String((e.extra as { target?: string }).target ?? "") : "";
      const u = rows.find((x) => x.row.target === t);
      return fail(e instanceof ApiError ? e.message : "Не удалось сохранить", u ? ((e as ApiError).extra.field === "closesAt" ? u.closes : u.opens) : undefined);
    }
  };
  await modal({ title: "Расписание работ", cls: "tl-modal sch-modal",
    body: h("div", { class: "form-stack" },
      h("div", { class: "row tl-scope" }, field("Для кого", groupSel), field("Глава", chSel)),
      nowLine, box,
      h("fieldset", { class: "sch-series" }, h("legend", {}, "Открывать по одному наряду"),
        h("div", { class: "sch-ser-row" }, serFrom,
          h("label", { class: "sch-f" }, h("span", { class: "sch-l" }, "первый"), serStart),
          h("label", { class: "sch-f sch-step" }, h("span", { class: "sch-l" }, "каждые"), h("span", { class: "tl-cell" }, serStep, h("span", { class: "muted small" }, "дн."))),
          btn("Заполнить", { kind: "secondary", cls: "sm", onclick: fillSeries }))),
      h("div", { class: "sch-rt" }, h("label", { for: "sch-rt" }, "«Пройти наряд заново» — до"), h("span", { class: "tl-cell" }, rtInp, h("span", { class: "muted small" }, "раз")), rtNote),
      err,
      h("p", { class: "muted small" }, "Закрытый наряд студент видит с замком и датой открытия, начатое сохраняется. Идущая аттестация при закрытии сдаётся сама с имеющимися ответами. Правило группы главнее «для всех групп».")),
    actions: [{ label: "Отмена", value: "cancel" }, { label: "Сохранить", value: "ok", kind: "primary" }],
    onOpen: (d) => {
      d.addEventListener("click", (e) => {
        const b = (e.target as Element | null)?.closest('[data-value="ok"]');
        if (!b) return;
        e.preventDefault(); e.stopImmediatePropagation();
        void save().then((ok) => { if (ok) d.close("ok"); });
      }, true);
    } });
}

/** §13.2: «Время на выполнение» — лимиты группы (или «для всех моих групп») на наряды главы и аттестацию, в минутах.
 *  Пусто — без ограничения. Отсчёт идёт с первого открытия студентом; наряд после срока не блокируется. */
async function timeLimitsDialog(c: Ctx, groups: Group[], outline: Outline, g: number | "all", chId: string) {
  let scope: number | "all" = g;
  let chapter = chId;
  const groupSel = h("select", { id: "tl-g" }, h("option", { value: "all", selected: g === "all" }, "Все мои группы (по умолчанию)"),
    groups.map((x) => h("option", { value: String(x.id), selected: x.id === g }, `Группа ${x.name}`))) as HTMLSelectElement;
  const chSel = h("select", { id: "tl-ch" }, outline.chapters.map((x) => h("option", { value: x.id, selected: x.id === chId }, `Глава ${x.no}`))) as HTMLSelectElement;
  const box = h("div", { class: "tl-box" }, h("p", { class: "muted" }, "Загрузка…"));
  const err = h("p", { class: "field-err", role: "alert", hidden: true });
  let inputs: { kind: "wo" | "exam"; target: string; inp: HTMLInputElement; was: number | null }[] = [];
  const load = async () => {
    err.hidden = true;
    try {
      const { limits } = await c.api.tTimeLimits(scope, chapter);
      inputs = [];
      const rows = limits.rows.map((r) => {
        const inp = h("input", { type: "text", inputmode: "numeric", class: "tl-min mono", value: r.minutes ?? "", placeholder: r.defaultMinutes != null ? String(r.defaultMinutes) : "—",
          "aria-label": `${r.kind === "exam" ? r.title : `${woName(r.no)} «${r.title}»`}, минут`, maxlength: 3, autocomplete: "off" }) as HTMLInputElement;
        inputs.push({ kind: r.kind, target: r.target, inp, was: r.minutes });
        const note = scope !== "all" && r.minutes == null && r.defaultMinutes != null ? `по умолчанию ${r.defaultMinutes} мин` : r.minutes == null ? "без ограничения" : "";
        return h("tr", { class: r.kind === "exam" ? "tl-exam" : "" },
          h("th", { scope: "row" }, h("span", { class: "mono tl-no" }, r.kind === "exam" ? "А" : r.no), r.kind === "exam" ? r.title : r.title),
          h("td", {}, h("span", { class: "tl-cell" }, inp, h("span", { class: "muted small" }, "мин"))),
          h("td", { class: "muted small" }, note));
      });
      box.replaceChildren(h("table", { class: "tbl tl-tbl" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Работа"), h("th", { scope: "col" }, "Минут"), h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Сейчас")))),
        h("tbody", {}, rows)));
    } catch (e) { box.replaceChildren(errorBox(e)); }
  };
  groupSel.addEventListener("change", () => { scope = groupSel.value === "all" ? "all" : Number(groupSel.value); void load(); });
  chSel.addEventListener("change", () => { chapter = chSel.value; void load(); });
  void load();
  const save = async (): Promise<boolean> => {
    const items: { kind: "wo" | "exam"; target: string; minutes: number | null }[] = [];
    for (const x of inputs) {
      const raw = x.inp.value.trim();
      const v = raw === "" ? null : /^\d{1,3}$/.test(raw) ? Number(raw) : NaN;
      if (v !== null && (!Number.isInteger(v) || v < 1 || v > 600)) { err.textContent = "Минуты — целое число от 1 до 600 или пусто (без ограничения)."; err.hidden = false; x.inp.focus(); return false; }
      if (v !== x.was) items.push({ kind: x.kind, target: x.target, minutes: v });
    }
    if (!items.length) return true;
    try {
      const r = await c.api.tSetTimeLimits(scope, chapter, items);
      toast(r.changed ? "Время сохранено" : "Без изменений");
      return true;
    } catch (e) { err.textContent = e instanceof ApiError ? e.message : "Не удалось сохранить"; err.hidden = false; return false; }
  };
  await modal({ title: "Время на выполнение", cls: "tl-modal",
    body: h("div", { class: "form-stack" },
      h("div", { class: "row tl-scope" }, field("Для кого", groupSel), field("Глава", chSel)),
      box, err,
      h("p", { class: "muted small" }, "Пусто — без ограничения. Отсчёт — с первого открытия студентом. Время вышло: аттестация сдаётся с теми ответами, что есть; наряд можно закончить, в таблице будет «превышено на N мин». Значение группы главнее «по умолчанию».")),
    actions: [{ label: "Отмена", value: "cancel" }, { label: "Сохранить", value: "ok", kind: "primary" }],
    onOpen: (d) => {
      // «Сохранить» закрывает окно только после успешного сохранения (ошибка остаётся видна в окне)
      d.addEventListener("click", (e) => {
        const b = (e.target as Element | null)?.closest('[data-value="ok"]');
        if (!b) return;
        e.preventDefault(); e.stopImmediatePropagation();
        void save().then((ok) => { if (ok) d.close("ok"); });
      }, true);
    } });
}

function cellView(cell: Cell | undefined): HTMLElement {
  if (!cell || cell.status === "not_started") return h("span", { class: "cell none", title: "не начат" }, "—");
  // §13.2: время выполнения — в подсказке; превышение — пометкой «+N мин» (словами для диктора)
  const tt = workTimeText(cell.time);
  const om = cell.time?.overMin ?? 0;
  const over = om > 0 ? h("span", { class: "cell-over", title: tt?.title ?? "" }, icon("clock"), om < 60 ? `+${om}` : `+${fmtOver(om)}`, h("span", { class: "sr-only" }, `${om < 60 ? " мин" : ""}: превышено время на ${fmtOver(om)}`)) : null;
  if (cell.status === "closed") return h("span", { class: "cell ok", title: [`закрыт ${fmtDate(cell.closedAt, true)}`, tt?.title].filter(Boolean).join(" · ") }, icon("check"), h("span", { class: "mono" }, String(cell.firstTryPct ?? "")), h("span", { class: "sr-only" }, " закрыт"), over);
  const fill = h("i", { class: "mini-fill" });
  css(fill, { width: `${cell.total ? Math.round((100 * cell.correct) / cell.total) : 0}%` });
  return h("span", { class: "cell prog", title: ["в работе", tt?.title].filter(Boolean).join(" · ") }, h("span", { class: "mono" }, `${cell.correct}/${cell.total}`), h("span", { class: "mini" }, fill), h("span", { class: "sr-only" }, " в работе"), over);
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

// ======================= «Студенты»: таблица по области (spec п. 12) =======================
export async function teacherGroupScreen(c: Ctx): Promise<void> {
  const { groups, outline, sc } = await cabinetData(c);
  const q = c.query;
  // в задании сначала те, кто отвечал (по дате последнего ответа), в главе и наряде — по ФИО
  const defSort = sc.task ? "last" : "name", defDir = sc.task ? "desc" : "asc";
  const state = { st: q.get("st") ?? "all", q: q.get("q") ?? "", sort: q.get("sort") ?? defSort, dir: (q.get("dir") ?? defDir) as "asc" | "desc", page: Number(q.get("page") ?? 1) };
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
    if (state.page > 1) p.page = String(state.page);
    return p;
  };
  const sync = () => history.replaceState(null, "", scopeHref("t", sc, extra()));
  const gName = sc.g === "all" ? "Все группы" : `Группа ${groups.find((x) => x.id === sc.g)?.name ?? ""}`;
  const title = h("h1", { class: "display-s" }, level === "chapter" ? `${gName} · Глава ${ch?.no ?? 1}` : level === "wo" ? `${gName} · ${woName(wo!.no)}` : `${gName} · ${wo!.no} · №${tk!.no}`);
  const sub = level === "chapter" ? null : h("p", { class: "t-sub" }, level === "wo" ? `«${wo!.title}» — по заданиям` : `«${plainRich(tk!.title)}» — по студентам`);
  const meta = h("p", { class: "mono muted small" });
  const tableBox = h("div", { class: "tbl-wrap", tabindex: "0", role: "region", "aria-label": "Таблица студентов (прокрутка)" });
  const actRow = h("div", { class: "act-row" });
  const info = h("p", { class: "mono small muted", role: "status" });

  const stOpts: [string, string][] = [["all", "Все"], ["behind", "Отстают"], ["flags", "С флагами"], ["blocked", "Заблокированы"],
    ...(level === "chapter"
      ? [["not_started", "Не начали"], ["completed", "Прошли главу"], ["exam_failed", "Не сдали аттестацию"]] as [string, string][]
      : [["not_started", "Не приступали"], ["in_progress", "Не решили"], ["completed", "Решили"], ["first_wrong", "Ошиблись с первой"]] as [string, string][])];
  if (!stOpts.some(([v]) => v === state.st)) state.st = "all";
  const stSel = h("select", { id: "f-st", "aria-label": "Статус", onchange: () => { state.st = stSel.value; state.page = 1; draw(); } },
    stOpts.map(([v, t]) => h("option", { value: v, selected: state.st === v }, t))) as HTMLSelectElement;
  const search = h("input", { id: "f-q", type: "search", placeholder: "Поиск по ФИО или группе", value: state.q, autocomplete: "off", "aria-label": "Поиск по ФИО или группе",
    oninput: () => { state.q = search.value; state.page = 1; draw(); } }) as HTMLInputElement;
  const taskCols = () => data.columns.filter((x) => x.kind === "task");

  const filtered = (): Row[] => {
    let rows = data.rows.filter((r) => matchStudent(state.q, { name: r.student.name, login: r.student.login, group: r.group?.name }));
    const att = (r: Row) => r.cells.attestation?.status;
    const cs = (r: Row) => taskCols().map((x) => r.cells[x.id]);
    switch (state.st) {
      case "behind": { const avg = data.rows.reduce((s2, r) => s2 + (r.progressPct ?? 0), 0) / (data.rows.length || 1); rows = rows.filter((r) => (r.progressPct ?? 0) < avg); break; }
      case "flags": rows = rows.filter((r) => r.flags > 0); break;
      case "blocked": rows = rows.filter((r) => rBlocked(r)); break;
      case "not_started": rows = level === "chapter" ? rows.filter((r) => Object.values(r.cells).every((x) => x.status === "not_started")) : rows.filter((r) => cs(r).every((x) => !x || x.status === "not_started")); break;
      case "completed": rows = level === "chapter" ? rows.filter((r) => r.completedAt) : rows.filter((r) => cs(r).every((x) => x?.status === "closed")); break;
      case "exam_failed": rows = rows.filter((r) => att(r) === "failed" && !r.completedAt); break;
      case "in_progress": rows = rows.filter((r) => cs(r).some((x) => x && x.status !== "not_started") && !cs(r).every((x) => x?.status === "closed")); break;
      case "first_wrong": rows = rows.filter((r) => cs(r).some((x) => x?.firstTryPct === 0)); break;
    }
    const key: Record<string, (r: Row) => string | number> = {
      name: (r) => `${r.student.name.last} ${r.student.name.first}`, group: (r) => `${rGroup(r)?.name ?? ""} ${r.student.name.last}`,
      progress: (r) => r.progressPct ?? 0, completed: (r) => r.completedAt ?? "", attestation: (r) => r.cells.attestation?.scorePct ?? -1,
      wo: (r) => r.cells.wo?.closedAt ?? "", attempts: (r) => r.task?.attempts ?? r.cells[tk?.key ?? ""]?.attempts ?? 0,
      first: (r) => (r.task?.firstTry == null ? -1 : r.task.firstTry ? 1 : 0), last: (r) => r.task?.lastAt ?? "",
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
  const newGroup = async () => {
    const inp = h("input", { placeholder: "52-55", inputmode: "numeric", autocomplete: "off" }) as HTMLInputElement;
    const v = await modal({ title: "Новая группа", body: field("Номер группы", inp, "4 цифры через дефис, например 52-55. Студенты регистрируются с этим номером."), actions: [{ label: "Отмена", value: "cancel" }, { label: "Создать", value: "ok", kind: "primary" }] });
    if (v !== "ok") return;
    const d = inp.value.replace(/\D/g, "");
    try { await c.api.tCreateGroup(`${d.slice(0, 2)}-${d.slice(2, 4)}`); toast("Группа создана"); c.rerender(); } catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось", "error"); }
  };
  const actions = h("div", { class: "act-main" },
    h("div", { class: "search grow" }, icon("search"), search), stSel,
    h("div", { class: "act-right" },
      btn("Код аттестации", { kind: "primary", icon: "key", onclick: () => void codeDialog(c, groups, sc.g, sc.ch) }),
      h("details", { class: "more", onclick: (e: Event) => { const d = e.currentTarget as HTMLDetailsElement; if ((e.target as Element).closest(".menu-item")) d.open = false; } },
        h("summary", { class: "btn secondary" }, h("span", { class: "btn-label" }, "Ещё"), h("span", { "aria-hidden": "true" }, "▾")),
        h("div", { class: "menu" },
          h("button", { type: "button", class: "menu-item", onclick: () => void scheduleDialog(c, groups, outline, sc.g, sc.ch) }, icon("lock"), "Расписание: открыть и закрыть работы…"),
          h("button", { type: "button", class: "menu-item", onclick: () => void timeLimitsDialog(c, groups, outline, sc.g, sc.ch) }, icon("clock"), "Время на выполнение…"),
          h("button", { type: "button", class: "menu-item", onclick: () => void newGroup() }, icon("plus"), "Новая группа"),
          h("button", { type: "button", class: "menu-item", onclick: () => void download(c.api, sc, "grades") }, icon("download"), "Выгрузить в журнал (CSV)")))));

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
    const menuCell = (r: Row) => h("td", { class: "act-cell" }, rowMenu(`Действия: ${fullName(r.student.name)}`, [
      { label: "Карточка студента", icon: "user", href: studentHref(r.student.id) },
      rBlocked(r) ? { label: "Разблокировать", icon: "unlock", onclick: () => void act("unblock", [r]) } : { label: "Заблокировать", icon: "block", onclick: () => void act("block", [r]) },
      { label: "Удалить профиль", icon: "trash", danger: true, onclick: () => void act("delete", [r]) }]));
    const lead = (r: Row) => {
      const sel = selected.has(r.student.id);
      return [h("td", { class: "chk" }, h("input", { type: "checkbox", checked: sel, "aria-label": `Выбрать: ${fullName(r.student.name)}`, onchange: (e: Event) => { (e.target as HTMLInputElement).checked ? selected.add(r.student.id) : selected.delete(r.student.id); draw(); } })),
        h("th", { scope: "row", class: "name" }, rBlocked(r) ? h("span", { class: "lock-tag", title: "Заблокирован" }, icon("lock"), h("span", { class: "sr-only" }, "заблокирован: ")) : null,
          h("a", { href: studentHref(r.student.id) }, `${r.student.name.last} ${r.student.name.first}`),
          r.flags ? h("span", { class: "flag-t", title: `Флаги поведения: ${r.flags}` }, icon("flag"), h("span", { class: "sr-only" }, ` флагов: ${r.flags}`)) : null),
        h("td", { class: "mono" }, rGroup(r)?.name ?? "—")];
    };
    const leadHead = () => [h("th", { scope: "col", class: "chk" }, headBox), sortTh("ФИО", "name", "name"), sortTh("Группа", "group")];
    const menuHead = h("th", { scope: "col", class: "act-cell" }, h("span", { class: "sr-only" }, "Действия"));
    let head: Kid[], body: (r: Row) => Kid[];
    if (level === "chapter") {
      const wos = data.columns.filter((x) => x.kind === "wo");
      head = [...leadHead(), ...wos.map((x) => drillTh(x.no, `${woName(x.no, true)} «${x.title}» по заданиям`, { ...sc, wo: x.id, task: null }, "wo-col")),
        sortTh("Глава", "progress"), sortTh("Аттестация", "attestation"), sortTh("Дата прохождения", "completed"), menuHead];
      body = (r) => {
        const a = r.cells.attestation;
        return [...lead(r), wos.map((x) => h("td", { class: "c" }, cellView(r.cells[x.id]))),
          h("td", { class: "mono" }, `${r.progressPct ?? 0} %`),
          h("td", { class: "mono" }, !a || a.status === "not_started" ? "—" : a.status === "passed" ? h("span", { class: "att ok" }, `${a.scorePct} %`) : a.status === "failed" ? h("span", { class: "att bad" }, `${a.scorePct} %`, h("span", { class: "sr-only" }, " не зачёт")) : "идёт"),
          h("td", { class: "mono" }, r.completedAt ? fmtDate(r.completedAt) : "—"), menuCell(r)];
      };
    } else if (level === "wo") {
      const ts = taskCols();
      head = [...leadHead(), ...ts.map((x) => drillTh(`№${x.no}`, `задание №${x.no} «${plainRich(x.title)}» по студентам`, { ...sc, task: x.id }, "wo-col task-col")),
        sortTh("Решено", "progress"), sortTh("Наряд закрыт", "wo"), menuHead];
      body = (r) => [...lead(r), ts.map((x) => h("td", { class: "c" }, taskCellView(r.cells[x.id]))),
        h("td", { class: "mono" }, `${r.progressPct ?? 0} %`),
        h("td", { class: "mono" }, r.cells.wo?.status === "closed" ? fmtDate(r.cells.wo.closedAt) : r.cells.wo?.status === "in_progress" ? "идёт" : "—"), menuCell(r)];
    } else {
      head = [...leadHead(), sortTh("Попыток", "attempts"), sortTh("С первой", "first"), h("th", { scope: "col" }, "Последний ответ"), sortTh("Дата", "last"), h("th", { scope: "col" }, "Разбор"), menuHead];
      body = (r) => {
        const t = r.task;
        const res = t?.lastResult;
        return [...lead(r),
          h("td", { class: "mono c" }, t?.attempts ? String(t.attempts) : "—"),
          h("td", {}, t?.firstTry == null ? h("span", { class: "muted" }, "—") : t.firstTry ? h("span", { class: "ok-t yn" }, icon("check"), "да") : h("span", { class: "bad-t yn" }, icon("cross"), "нет")),
          h("td", { class: "last-ans" }, res ? h("span", { class: `res-tag ${res}` }, RESULT_RU[res] ?? res) : null, h("span", { class: "ans-text", title: t?.lastAnswer ?? "" }, t?.lastAnswer || (res ? "" : "не приступал"))),
          h("td", { class: "mono" }, t?.lastAt ? fmtDate(t.lastAt, true) : "—"),
          h("td", {}, t?.lastAttemptId ? link("клики и ответ", studentHref(r.student.id, t.lastAttemptId), { kind: "link", iconEnd: "arrow" }) : h("span", { class: "muted" }, "—")),
          menuCell(r)];
      };
    }
    const table = h("table", { class: `tbl gtable lvl-${level}` },
      h("caption", { class: "sr-only" }, `${title.textContent}`),
      h("thead", {}, h("tr", {}, head)),
      h("tbody", {}, pageRows.map((r) => h("tr", { class: `${selected.has(r.student.id) ? "sel" : ""} ${rBlocked(r) ? "blocked" : ""}` }, body(r)))));
    tableBox.replaceChildren(...nn(table, pageRows.length ? null : h("p", { class: "empty" }, sc.from || sc.to ? "В этом периоде ответов нет. Измени период или фильтр." : "Никого не нашлось. Измени поиск или фильтр.")));
    const pager = pages > 1 ? h("nav", { class: "pager", "aria-label": "Страницы" }, Array.from({ length: pages }, (_, i) => h("button", { type: "button", class: `btn ghost sm ${i + 1 === state.page ? "on" : ""}`, "aria-current": i + 1 === state.page ? "page" : false, onclick: () => { state.page = i + 1; draw(); } }, String(i + 1)))) : null;
    info.replaceChildren(`показано ${pageRows.length} из ${rows.length}`, pager ?? "");
    // при выделении строк вместо строки действий — панель «Выбрано»
    const selRows = data.rows.filter((r) => selected.has(r.student.id));
    if (!selRows.length) { if (actRow.firstChild !== actions) actRow.replaceChildren(actions); }
    else actRow.replaceChildren(h("div", { class: "bulk", role: "region", "aria-label": "Действия с выбранными" },
      h("strong", {}, `Выбрано: ${selRows.length}`),
      allOnPage && rows.length > pageRows.length && selRows.length < rows.length ? btn(`Выбрать всех по фильтру (${rows.length})`, { kind: "link", onclick: () => { rows.forEach((r) => selected.add(r.student.id)); draw(); } }) : null,
      selRows.some((r) => !rBlocked(r)) ? btn("Заблокировать", { icon: "block", cls: "sm", onclick: () => void act("block", selRows.filter((r) => !rBlocked(r))) }) : null,
      selRows.some((r) => rBlocked(r)) ? btn("Разблокировать", { icon: "unlock", cls: "sm", onclick: () => void act("unblock", selRows.filter((r) => rBlocked(r))) }) : null,
      btn("CSV выбранных", { icon: "download", cls: "sm", onclick: () => void download(c.api, sc, "grades", selRows.map((r) => r.student.id)) }),
      btn("Удалить", { kind: "danger", icon: "trash", cls: "sm", onclick: () => void act("delete", selRows) }),
      btn("Снять выделение", { kind: "link", onclick: () => { selected.clear(); draw(); } })));
    announce(`Показано ${rows.length}`);
  };
  const load = async () => {
    tableBox.replaceChildren(h("p", { class: "muted" }, "Загрузка…"));
    try {
      data = await c.api.tGroupTable(sc.g, apiScope(sc));
      const known = new Set(data.rows.map((r) => r.student.id));
      selected = new Set([...selected].filter((id) => known.has(id)));
      draw();
    } catch (e) { tableBox.replaceChildren(errorBox(e)); }
  };

  c.root.className = "page teacher";
  c.root.append(...nn(
    cabinetFrame(c, { tab: "groups", sc, outline, groups, path: "t" }),
    h("div", { class: "t-head" }, title, sub, meta),
    actRow, tableBox, info));
  await load();
}

// ======================= карточка студента (spec п. 13, CONTRACT.md §12.2–12.3) =======================
export async function teacherStudentScreen(c: Ctx): Promise<void> {
  const uid = Number(c.params.u);
  const { groups, outline, sc } = await cabinetData(c);
  const [data, { profile }] = await Promise.all([c.api.tStudent(uid, apiScope(sc)), c.api.tStudentProfile(uid)]);
  const acc = data.account;
  const st = { ...data.student, group: data.group ?? data.student.group ?? null, blocked: acc?.blocked ?? data.blocked ?? data.student.blocked ?? false,
    lastLoginAt: acc?.lastLoginAt ?? data.lastLoginAt ?? data.student.lastLoginAt ?? null, name: acc?.name ?? data.student.name, login: acc?.login ?? data.student.login };
  c.title(`Студент: ${fullName(st.name)}`);
  const tab = c.params.a || c.query.get("tab") === "errors" ? "errors" : "works";
  const backSc: TScope = { ...sc, g: st.group?.id ?? sc.g };

  // ---------- левая колонка: данные, пароль, доступ, удаление ----------
  const mk = (id: string, v: string, ac = "off") => h("input", { id, value: v, autocomplete: ac, spellcheck: "false" }) as HTMLInputElement;
  const last = mk("s-last", st.name.last), first = mk("s-first", st.name.first), middle = mk("s-middle", st.name.middle ?? "");
  const grp = groupField({ id: "s-group", initial: st.group?.name ?? "", onChange: () => dirty() });
  const login = mk("s-login", st.login);
  login.classList.add("mono");
  const err = h("p", { class: "form-error", role: "alert", hidden: true });
  const save = btn("Сохранить", { kind: "primary", type: "submit", cls: "wide", disabled: true });
  const patch = () => {
    const p: StudentPatch = {};
    if (last.value.trim() !== st.name.last) p.last = last.value.trim();
    if (first.value.trim() !== st.name.first) p.first = first.value.trim();
    if ((middle.value.trim() || null) !== (st.name.middle ?? null)) p.middle = middle.value.trim() || null;
    const g = grp.value();
    if (g && g !== st.group?.name) p.group = g;
    if (login.value.trim().toLowerCase() !== st.login) p.login = login.value.trim().toLowerCase();
    return p;
  };
  const dirty = () => { save.disabled = Object.keys(patch()).length === 0; };
  [last, first, middle, login].forEach((x) => x.addEventListener("input", dirty));
  const form = h("form", { class: "sc-form", novalidate: true, onsubmit: async (e: Event) => {
    e.preventDefault();
    err.hidden = true;
    form.querySelectorAll("[aria-invalid]").forEach((x) => x.removeAttribute("aria-invalid"));
    const p = patch();
    if (!Object.keys(p).length) return;
    try {
      const r = await c.api.tUpdateStudent(uid, p);
      toast(`Сохранено: ${r.changed.length ? r.changed.map((x) => FIELD_RU[x] ?? x).join(", ") : "без изменений"}.`);
      c.rerender();
    } catch (ex) {
      const f = ex instanceof ApiError ? String((ex.extra as { field?: string }).field ?? "") : "";
      const el = f === "login" ? login : f === "group" ? null : f.endsWith("last") ? last : f.endsWith("first") ? first : f.endsWith("middle") ? middle : null;
      el?.setAttribute("aria-invalid", "true");
      err.textContent = ex instanceof ApiError ? (ex.code === "conflict" && f === "login" ? "Логин занят — выбери другой." : ex.message) : "Не удалось сохранить. Проверь связь.";
      err.hidden = false;
    }
  } },
    h("div", { class: "grid2" }, field("Фамилия", last), field("Имя", first)),
    h("div", { class: "grid2" }, field("Отчество", middle), h("div", { class: "field" }, h("span", { class: "field-label", id: "s-group-label" }, "Группа"), grp.el)),
    field("Логин", login), err, save);

  const pw = acc?.password;
  const shown = pw?.source === "teacher" && pw.teacherPassword ? pw.teacherPassword : null;
  const setPw = async () => {
    const own = h("input", { type: "text", autocomplete: "off", spellcheck: "false", class: "mono", minlength: 8 }) as HTMLInputElement;
    const v = await modal({ title: "Задать новый пароль?", body: h("div", { class: "form-stack" },
      h("p", {}, "Студент войдёт с новым паролем, его открытые сессии закроются. Пароль будет виден здесь, пока студент не сменит его сам."),
      field("Свой пароль (необязательно)", own, "Пусто — пароль из 8 символов сгенерируется сам")),
      actions: [{ label: "Отмена", value: "cancel" }, { label: "Задать пароль", value: "ok", kind: "primary", icon: "key" }] });
    if (v !== "ok") return;
    if (own.value && own.value.trim().length < 8) { toast("Свой пароль — не короче 8 символов.", "error"); return; }
    try { const r = await c.api.tSetPassword(uid, own.value.trim() || undefined); toast(`Новый пароль для ${r.login} задан.`); c.rerender(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось задать пароль", "error"); }
  };
  const pwBlock = h("section", { class: "sc-box", "aria-labelledby": "spw-h" }, h("h2", { id: "spw-h" }, "Пароль"),
    shown ? [h("div", { class: "pw-shown" }, h("output", { class: "mono pw-val", "aria-label": "Пароль от преподавателя" }, shown),
        btn("Скопировать", { kind: "secondary", cls: "sm", onclick: () => { void navigator.clipboard?.writeText(shown).then(() => toast("Пароль скопирован."), () => toast("Не удалось скопировать — перепишите вручную.", "error")); } })),
      h("p", { class: "muted small" }, `Студент ещё не менял этот пароль${pw?.setAt ? ` · задан ${fmtDate(pw.setAt, true)}${pw.setBy ? `, ${pw.setBy}` : ""}` : ""}.`)]
      : [h("p", { class: "pw-hidden" }, icon("lock"), "Пароль выбран студентом и скрыт."),
        h("p", { class: "muted small" }, "Студент сменил пароль — он виден только студенту. Можно задать новый.")],
    btn("Задать новый пароль", { kind: "secondary", icon: "key", cls: "wide", onclick: () => void setPw() }));

  const blockRow = { student: st, group: st.group ?? undefined, blocked: st.blocked, cells: {}, flags: 0 } as Row;
  const accessBlock = h("section", { class: "sc-box sc-access", "aria-labelledby": "sac-h" },
    h("h2", { id: "sac-h", class: "sr-only" }, "Доступ"),
    h("p", {}, h("span", { class: "muted" }, "Доступ: "), st.blocked ? h("span", { class: "bad-t" }, icon("lock"), " Заблокирован") : h("span", { class: "ok-t" }, h("span", { class: "dot-ok", "aria-hidden": "true" }), " Активен")),
    btn(st.blocked ? "Разблокировать" : "Заблокировать", { kind: "secondary", cls: "sm", icon: st.blocked ? "unlock" : "lock", onclick: async () => {
      if (await confirmAction(c.api, st.blocked ? "unblock" : "block", [blockRow], sc)) { await c.api.tBlockStudents([uid], !st.blocked); c.rerender(); }
    } }));
  const del = btn("Удалить профиль", { kind: "link", icon: "cross", cls: "danger-t del-link", onclick: async () => {
    const inp = h("input", { autocomplete: "off" }) as HTMLInputElement;
    const v = await modal({ title: "Удалить профиль?", cls: "danger", body: h("div", { class: "form-stack" },
      h("p", {}, h("strong", {}, "Удаление необратимо: "), `стираются студент ${fullName(st.name)} и все его попытки, акты и отметки.`),
      field(`Для подтверждения введите фамилию: ${st.name.last}`, inp)),
      actions: [{ label: "Отмена", value: "cancel" }, { label: "Удалить", value: "ok", kind: "danger", icon: "trash" }] });
    if (v !== "ok") return;
    if (inp.value.trim().toLocaleLowerCase("ru") !== st.name.last.toLocaleLowerCase("ru")) { toast("Фамилия не совпала — профиль не удалён.", "error"); return; }
    try { await c.api.tDeleteStudents([uid]); toast("Профиль удалён"); location.hash = scopeHref("t", backSc); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось удалить", "error"); }
  } });
  // §14.1–14.2: фото без повторов и перепрохождения нарядов
  const ph = data.photos;
  const again = data.workOrders.filter((w) => (w.passes?.length ?? 0) > 1);
  const shortKey = (k: string) => { const m = /wo-(\d+\.\d+)\/t(\d+)$/.exec(k); return m ? `${m[1]} №${m[2]}` : k.split("/").slice(-2).join(" "); };
  const photoBlock = ph ? h("section", { class: "sc-box sc-photos", "aria-labelledby": "sph-h" }, h("h2", { id: "sph-h" }, "Фото и перепрохождения"),
    h("dl", { class: "sc-kv" },
      h("div", {}, h("dt", {}, "Разных фото видел"), h("dd", { class: "mono" }, String(ph.seen))),
      h("div", { class: ph.repeats ? "warn" : "" }, h("dt", {}, "Повтор фото"), h("dd", { class: "mono" }, ph.repeats ? [icon("returns"), ` ${ph.repeats}`] : "0")),
      h("div", {}, h("dt", {}, "Прошёл заново"), h("dd", {}, again.length ? again.map((w) => `${w.no} — ${w.passes!.length - 1} ${plural(w.passes!.length - 1, "раз", "раза", "раз")}`).join(", ") : "—"))),
    ph.repeats ? h("p", { class: "small" }, `Фото в базе не хватило: ${ph.repeatTasks.map(shortKey).join(", ")} · последний раз ${fmtDate(ph.lastRepeatAt, true)}. Студенту выдано наименее давно показанное фото.`)
      : h("p", { class: "muted small" }, "Ни одно фото не повторилось.")) : null;
  const left = h("aside", { class: "sc-left" }, h("section", { class: "sc-box", "aria-labelledby": "sd-h" }, h("h2", { id: "sd-h" }, "Данные студента"), form), pwBlock, accessBlock, photoBlock, del);

  // ---------- правая колонка: ФИО, вкладки «Работы» | «Ошибки» ----------
  const exam = data.exams[data.exams.length - 1];
  const tabHref = (t: "works" | "errors") => scopeHref(`t/student/${uid}`, sc, t === "errors" ? { tab: "errors" } : undefined);
  const right = h("div", { class: "sc-right" },
    h("h1", { class: "display-s sc-name" }, fullName(st.name)),
    h("p", { class: "mono muted small" }, `группа ${st.group?.name ?? "—"} · вариант ${pad3(st.variant)} · последний вход ${fmtDate(st.lastLoginAt, true)}`),
    h("nav", { class: "sc-tabs", "aria-label": "Разделы карточки" },
      h("a", { href: tabHref("works"), class: tab === "works" ? "on" : "", "aria-current": tab === "works" ? "page" : false }, "Работы"),
      h("a", { href: tabHref("errors"), class: tab === "errors" ? "on" : "", "aria-current": tab === "errors" ? "page" : false }, "Ошибки")));

  if (tab === "works") {
    const drafts = new Set((await c.api.chapters()).chapters.filter((x) => x.draft).map((x) => x.id));
    const runIdOf = async (chId: string, woId: string) => {
      const d = chId === sc.ch ? data : await c.api.tStudent(uid, { chapter: chId });
      return d.workOrders.find((w) => w.id === woId)?.runId ?? null;
    };
    const menu = (t: WorksTarget): HTMLElement | null => {
      if (t.kind === "chapter") return rowMenu(`Оценка главы ${t.ch.no}`, [
        { label: t.ch.total.manual ? "Изменить оценку…" : "Поставить оценку…", icon: "edit", onclick: () => void gradeDialog(c, uid, t.ch) },
        t.ch.total.manual ? { label: "Снять ручную оценку", icon: "cross", onclick: async () => { await c.api.tSetGrade(uid, t.ch.id, null); toast("Ручная оценка снята"); c.rerender(); } } : null,
        { label: "Сменить вариант главы…", icon: "returns", onclick: () => void variantDialog(c, uid, t.ch.id, t.ch.id === sc.ch ? st.variant : null) }]);
      if (t.kind === "wo") return t.wo.status === "not_started" ? null : rowMenu(`Действия: ${woName(t.wo.no, true)}`, [
        { label: "Сбросить наряд", icon: "reset", danger: true, onclick: async () => {
          const runId = await runIdOf(t.ch.id, t.wo.id);
          if (!runId) { toast("Нет прохождения для сброса"); return; }
          const v = await modal({ title: `Сбросить ${woName(t.wo.no, true)}?`, body: h("p", {}, "Старое прохождение уйдёт в архив (не удаляется), студент начнёт наряд заново."),
            actions: [{ label: "Отмена", value: "cancel" }, { label: "Сбросить", value: "ok", kind: "danger", icon: "reset" }] });
          if (v === "ok") { await c.api.tResetRun(runId); toast("Наряд сброшен"); c.rerender(); }
        } },
        { label: "Сменить вариант главы…", icon: "returns", onclick: () => void variantDialog(c, uid, t.ch.id, t.ch.id === sc.ch ? st.variant : null) }]);
      const a = t.ch.attestation;
      if (!a.attempts) return null;
      return rowMenu(`Аттестация главы ${t.ch.no}`, [
        a.admitted && a.examAttemptId ? { label: "Отметить защиту…", icon: "check", onclick: () => void oralDialog(c, a.examAttemptId!) } : null,
        a.actId ? { label: "Акт", icon: "print", href: `#/act/${a.actId}` } : null]);
    };
    right.append(worksTable(profile, { caption: `Работы студента ${fullName(st.name)}`, menu, drafts }));
  } else {
    right.append(await errorsTab(c, uid, data, sc, outline, exam));
  }

  c.root.className = "page teacher-student";
  c.root.append(h("a", { class: "back", href: scopeHref("t", backSc) }, icon("back"), `Студенты${st.group ? ` · группа ${st.group.name}` : ""}`),
    h("div", { class: "sc-body" }, left, right));
  void groups;
}

const FIELD_RU: Record<string, string> = { last: "фамилия", first: "имя", middle: "отчество", group: "группа", login: "логин", blocked: "доступ", name: "ФИО" };

async function gradeDialog(c: Ctx, uid: number, ch: WorksTarget["ch"]) {
  const sel = h("select", {}, ([5, 4, 3, 2] as Grade[]).map((g) => h("option", { value: String(g), selected: (ch.total.manual?.grade ?? ch.total.autoGrade ?? 5) === g }, String(g)))) as HTMLSelectElement;
  const cm = h("textarea", { rows: 3 }, ch.total.manual?.comment ?? "") as HTMLTextAreaElement;
  const v = await modal({ title: `Оценка за главу ${ch.no}`, body: h("div", { class: "form-stack" },
    h("p", { class: "muted" }, `Автоматически: ${ch.total.autoGrade ?? "ещё нет"}. Ручная оценка главнее и видна студенту с пометкой «выставлено преподавателем».`),
    field("Оценка", sel), field("Комментарий (необязательно)", cm)),
    actions: [{ label: "Отмена", value: "cancel" }, { label: "Сохранить", value: "ok", kind: "primary" }] });
  if (v !== "ok") return;
  try { await c.api.tSetGrade(uid, ch.id, Number(sel.value) as Grade, cm.value.trim() || undefined); toast("Оценка сохранена"); c.rerender(); }
  catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось сохранить оценку", "error"); }
}
async function variantDialog(c: Ctx, uid: number, chId: string, cur: number | null) {
  const inp = h("input", { type: "number", min: 1, max: 100, value: String(cur || 1) }) as HTMLInputElement;
  const v = await modal({ title: "Сменить вариант", body: field("Вариант (1–100)", inp, "Новые задания пойдут в этом варианте; уже выданные не меняются."), actions: [{ label: "Отмена", value: "cancel" }, { label: "Сменить", value: "ok", kind: "primary" }] });
  if (v !== "ok") return;
  try { await c.api.tSetVariant(uid, chId, Number(inp.value)); toast("Вариант изменён"); c.rerender(); } catch (e) { toast(e instanceof ApiError ? e.message : "Ошибка", "error"); }
}
async function oralDialog(c: Ctx, examAttemptId: number) {
  const cm = h("textarea", { rows: 3 }) as HTMLTextAreaElement;
  const v = await modal({ title: "Устная защита акта", body: field("Комментарий (необязательно)", cm), actions: [{ label: "Отмена", value: "cancel" }, { label: "Не зачтено", value: "no", kind: "danger" }, { label: "Зачтено", value: "yes", kind: "primary", icon: "check" }] });
  if (v === "yes" || v === "no") { await c.api.tOral(examAttemptId, v === "yes", cm.value || undefined); toast("Защита отмечена"); c.rerender(); }
}

/** Вкладка «Ошибки»: список ошибочных заданий слева, разбор попытки справа (как раньше). */
async function errorsTab(c: Ctx, uid: number, data: Awaited<ReturnType<Api["tStudent"]>>, sc: TScope, outline: Awaited<ReturnType<Api["tOutline"]>>, exam: Awaited<ReturnType<Api["tStudent"]>>["exams"][number] | undefined): Promise<HTMLElement> {
  const byTask = new Map<string, AttemptRow[]>();
  for (const a of [...data.attempts].reverse()) { const k = `${a.taskKey}|${a.mode}`; byTask.set(k, [...(byTask.get(k) ?? []), a]); }
  const withErrors = [...byTask.values()].filter((list) => list.some((a) => a.result !== "correct")).reverse();
  const selId = Number(c.params.a ?? withErrors[0]?.find((a) => a.result !== "correct")?.id ?? data.attempts[0]?.id ?? 0);
  const detailBox = h("section", { class: "s-detail", "aria-live": "polite" });
  const chLinks = h("p", { class: "ch-pick" }, h("span", { class: "muted" }, "Глава: "), outline.chapters.map((x) =>
    h("a", { href: scopeHref(`t/student/${uid}`, { ...sc, ch: x.id, wo: null, task: null }, { tab: "errors" }), class: x.id === sc.ch ? "on" : "", "aria-current": x.id === sc.ch ? "true" : false }, String(x.no))));
  const left = h("div", { class: "s-left" }, chLinks,
    withErrors.length ? h("ul", { class: "err-cards", role: "list" }, withErrors.map((list) => {
      const last = list[list.length - 1]!, firstBad = list.find((a) => a.result !== "correct")!;
      return h("li", {}, h("a", { href: scopeHref(`t/student/${uid}/a/${firstBad.id}`, sc), class: `err-card ${list.some((a) => a.id === selId) ? "on" : ""}`, "aria-current": list.some((a) => a.id === selId) ? "true" : false },
        h("p", { class: "small" }, caps(firstBad.label)),
        h("p", { class: "muted small" }, `подсказка ${firstBad.hintLevel} из 3${firstBad.isReturn ? " · возврат" : ""} · попытка ${last.attemptNo}: ${last.result === "correct" ? "верно" : "неверно"} · ${fmtDate(last.answeredAt, true)}${last.late ? " · после срока" : ""}`)));
    })) : h("p", { class: "muted" }, "Ошибок нет."),
    exam ? h("div", { class: "err-card static" }, h("p", { class: "small" }, "Аттестация"), h("p", {}, `${exam.correct} из ${exam.total} · ${exam.scorePct} %${exam.wrong.length ? `. Ошибки: ${exam.wrong.map((w) => `№${w.no}`).join(", ")}` : ""}`),
      h("p", { class: "muted small" }, `${exam.passed ? "зачёт" : "не зачёт"} · ${fmtDate(exam.finishedAt ?? exam.at, true)}`)) : null,
    data.flags.map((f) => h("div", { class: "flag-card" }, h("p", { class: "small" }, icon("flag"), ` Флаг · ${fmtDate(f.at, true)}`),
      h("p", {}, { too_fast: `${f.count} ответов подряд быстрее 3 секунд.`, tab_hidden: `Уходил со вкладки: ${f.count} раз.`, copy: `Копирование текста: ${f.count}.`, paste: `Вставка текста: ${f.count}.`, spray: "Много отметок наугад.", same_errors: "Одинаковые ошибки с другим студентом.", two_devices: "Два устройства одновременно." }[f.kind] ?? f.kind),
      h("p", { class: "muted small" }, "Проверить на паре. Без санкций."))));
  const box = h("div", { class: "ts-body" }, left, detailBox);
  if (selId) await renderAttempt(c, selId, detailBox, data.attempts, uid, sc);
  else detailBox.append(h("p", { class: "muted" }, "Попыток пока нет."));
  return box;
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
      picked = (resp.marks as { x: number; y: number }[] ?? []).map((m, i) => `${i + 1} · ${clicks.find((cl) => cl.x === m.x && cl.y === m.y)?.zoneName ?? "мимо деталей"}`).join("; ") || "—";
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
    h("div", {}, h("dt", {}, "Время"), h("dd", {}, `показ ${fmtDate(d.shownAt, true)}`, h("br"), `${firstAct != null ? `первое действие ${Math.round(firstAct / 1000)} с · ` : ""}ответ ${Math.round(d.durationMs / 1000)} с`,
      d.late ? [h("br"), h("span", { class: "over-pill" }, icon("clock"), "ответ после срока")] : null)),
    h("div", {}, h("dt", {}, "Масштаб"), h("dd", {}, `${Math.round((Math.max(1, ...d.actions.map((a) => a.zoom ?? 1))) * 100)} % (макс.)`)),
    h("div", {}, h("dt", {}, "Вариант"), h("dd", { class: "mono" }, `${pad3(d.variant)}${d.isReturn ? " · возврат" : ""}${(d.pass ?? 1) > 1 ? ` · прохождение ${d.pass}` : ""}`,
      d.photoRepeat ? [h("br"), h("span", { class: "over-pill" }, icon("returns"), "повтор фото: новых в базе не осталось")] : null)));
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
        s("text", { class: `tl-l ${ok === false ? "bad" : ok ? "ok" : ""}`, x, y: i % 2 ? 66 : 52, "text-anchor": "middle" }, a.kind === "click" ? `клик ${i + 1}${a.zoneName ? ` · ${a.zoneName}` : ""}` : a.kind === "inspect" ? "осмотр" : "выбор"));
    }));
  box.replaceChildren(
    h("p", { class: "mono small" }, `${caps(d.label)} · вариант ${pad3(d.variant)} · ${d.mode === "train" ? "наряд" : d.mode === "endless" ? "тренировка" : "аттестация"}`),
    h("h2", {}, plainRich(d.task.title)), h("div", { class: "row between wrap" }, tabs, nav),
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
      h("form", { class: "row", onsubmit: (e: Event) => { e.preventDefault(); void check(); } }, field("Код проверки акта", code, "10 знаков с листа акта"), btn("Проверить", { type: "submit", kind: "secondary", iconEnd: "arrow" })), out)),
  h("h2", { class: "sec-h" }, "Результаты аттестации по выбранной области"), resBox);
  try {
    const t = await c.api.tGroupTable(sc.g, apiScope(chScope));
    const localDay = (iso: string) => { const d = new Date(iso); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
    const inP = (iso: string | null | undefined) => !!iso && (!sc.from || localDay(iso) >= sc.from) && (!sc.to || localDay(iso) <= sc.to);
    const rows = t.rows.filter((r) => r.cells.attestation && r.cells.attestation.status !== "not_started" && (!sc.from && !sc.to || inP(r.cells.attestation.closedAt)))
      .sort((a, z) => ruCollator.compare(a.student.name.last, z.student.name.last));
    resBox.replaceChildren(rows.length ? h("table", { class: "tbl gtable" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "ФИО"), sc.g === "all" ? h("th", { scope: "col" }, "Группа") : null, h("th", { scope: "col" }, "Результат"), h("th", { scope: "col" }, "Дата"), h("th", { scope: "col" }, "Время"), h("th", { scope: "col" }, "Акт / защита"), h("th", { scope: "col" }, "Разбор"))),
      h("tbody", {}, rows.map((r) => { const a = r.cells.attestation!; return h("tr", {},
        h("th", { scope: "row", class: "name" }, shortName(r.student.name)), sc.g === "all" ? h("td", { class: "mono" }, rGroup(r)?.name ?? "—") : null,
        h("td", { class: "mono" }, a.status === "passed" ? h("span", { class: "att ok" }, `${a.scorePct} %`, h("small", {}, " зачёт")) : a.status === "failed" ? h("span", { class: "att bad" }, `${a.scorePct} %`, h("small", {}, " не зачёт")) : "идёт"),
        h("td", { class: "mono" }, fmtDate(a.closedAt, true)),
        h("td", {}, timeCell(a.time)),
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
    h("div", { class: "tbl-wrap", tabindex: "0", role: "region", "aria-label": "Выгрузка по группам (прокрутка)" }, h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Группа"), h("th", { scope: "col" }, "Студентов"), h("th", { scope: "col" }, "Оценки"), h("th", { scope: "col" }, "Все попытки"))),
      h("tbody", {}, [{ id: "all" as const, name: "Все группы", students: groups.reduce((s2, g) => s2 + g.students, 0) }, ...groups].map((g) => h("tr", { class: g.id === sc.g ? "sel" : "" }, h("th", { scope: "row" }, g.name), h("td", { class: "mono" }, String(g.students)),
        h("td", {}, btn("CSV оценок", { icon: "download", cls: "sm", onclick: () => void download(c.api, { ...sc, g: g.id }, "grades") })),
        h("td", {}, btn("CSV попыток", { icon: "download", cls: "sm", onclick: () => void download(c.api, { ...sc, g: g.id }, "attempts") }))))))));
}

// Прохождение (spec п. 5–10): работа (train), тренировка (endless), вход в аттестацию по коду, аттестация, итог, акт.
import type { BehaviorEvent, ChapterDetail, EventKind, ExamAttemptState, ExamResult, LectureRef, RunState, ShotVia, Slot, SolvedSlot, WorkOrderProfile } from "../api/types.ts";
import { ShotDetector, isMacPlatform } from "../core/shot.ts";
import { ApiError } from "../api/types.ts";
import { announce, btn, h, icon, link, modal, pad3, rich, toast } from "../ui/dom.ts";
import { TaskNav, TimerView } from "../ui/tasknav.ts";
import { isStaff, logo } from "../ui/shell.ts";
import { creditLine, CUTOUT_CREDITS } from "../ui/poster.ts";
import { finale } from "../ui/finale.ts";
import type { FinStat } from "../ui/finale.ts";
import { nextAfterWo } from "../core/next.ts";
import { lectureHref } from "../ui/lecture.ts";
import { bigDigits, numChip } from "../ui/sheet.ts";
import { fmtDate, fmtDay, fmtOver, fmtSpent, plural, woName } from "../core/text.ts";
import { examAccessText, fmtMskAt } from "../core/msk.ts";
import { errorBox } from "./ctx.ts";
import type { Ctx } from "./ctx.ts";
import { TaskView, lectureLink } from "./task.ts";

const nn2 = (n: number | string) => String(n).padStart(2, "0");
const woOf = (ch: ChapterDetail, id: string | null) => {
  for (const s of ch.sections) { const w = s.workOrders.find((x) => x.id === id); if (w) return { w, s }; }
  return null;
};

/** Где студент сейчас: попытка на экране и номер задания (§25 — место флага). */
type Where = () => { attemptId?: number; no?: number };

/** Наблюдение М09 (без санкций, студенту ничего не показывается): уход со вкладки, копирование, вставка и §25 —
 *  «возможный скриншот» (косвенные признаки, core/shot.ts). У каждого события — место (попытка/номер задания). */
function watch(c: Ctx, runId: number, where: Where) {
  const send = (kind: EventKind, data?: { via: ShotVia }) => {
    const w = where();
    const ev: BehaviorEvent = { kind, at: new Date().toISOString(), ...(w.attemptId ? { attemptId: w.attemptId } : {}), ...(w.no ? { no: w.no } : {}), ...(data ? { data } : {}) };
    void c.api.events(runId, [ev]).catch(() => undefined);
  };
  const vis = () => send(document.hidden ? "tab_hidden" : "tab_visible");
  const copy = () => send("copy"), paste = () => send("paste");
  const shots = new ShotDetector((via) => send("screenshot", { via }), { mac: isMacPlatform(navigator as Navigator & { userAgentData?: { platform?: string } }) });
  const kd = (e: KeyboardEvent) => shots.keydown(e), ku = (e: KeyboardEvent) => shots.keyup(e), bl = () => shots.blur();
  document.addEventListener("visibilitychange", vis);
  document.addEventListener("copy", copy);
  document.addEventListener("paste", paste);
  // только слушаем (passive, без preventDefault): ни ввод, ни системные сочетания не блокируются
  window.addEventListener("keydown", kd, { capture: true, passive: true });
  window.addEventListener("keyup", ku, { capture: true, passive: true });
  window.addEventListener("blur", bl);
  c.onLeave(() => {
    document.removeEventListener("visibilitychange", vis); document.removeEventListener("copy", copy); document.removeEventListener("paste", paste);
    window.removeEventListener("keydown", kd, { capture: true }); window.removeEventListener("keyup", ku, { capture: true }); window.removeEventListener("blur", bl);
  });
}

// ======================= §14.3: работа закрыта расписанием =======================
/** Вместо заданий — замок, дата открытия (по Москве) и одна кнопка «К главе». Незаконченное сохранено на сервере. */
export function closedPanel(e: ApiError, chapterId: string | null, title?: string): HTMLElement {
  const opensAt = typeof e.extra.opensAt === "string" ? e.extra.opensAt : null;
  const exam = e.extra.kind === "exam";
  return h("section", { class: "closed-panel", role: "status", "aria-labelledby": "cl-h" },
    h("p", { class: "cl-lock", "aria-hidden": "true" }, icon("lock")),
    h("h1", { id: "cl-h", tabindex: "-1" }, title ?? (opensAt ? `${exam ? "Аттестация ещё не открыта" : "Работа ещё не открыта"}` : `${exam ? "Аттестация закрыта" : "Работа закрыта"} преподавателем`)),
    opensAt ? h("p", { class: "cl-when" }, `Откроется ${fmtMskAt(opensAt)}`, h("span", { class: "muted" }, " (МСК)")) : null,
    h("p", { class: "muted" }, opensAt ? "Начатое сохранено — продолжишь с того же места." : "Начатое сохранено — продолжишь, когда преподаватель откроет."),
    link("К главе", chapterId ? `#/chapter/${chapterId}` : "#/chapters", { kind: "primary", iconEnd: "arrow" }));
}

// ======================= старт работы / тренировки =======================
export async function startWoScreen(c: Ctx): Promise<void> {
  try {
    const { run } = await c.api.startWorkOrder(c.params.id!);
    location.replace(`#/run/${run.id}`);
  } catch (e) {
    if (!(e instanceof ApiError && e.code === "closed")) throw e;
    const { chapters } = await c.api.chapters().catch(() => ({ chapters: [] as { id: string }[] }));
    const chId = c.params.id!.startsWith("wo-") ? `ch${c.params.id!.slice(3).split(".")[0]}` : null;
    c.root.className = "page run";
    c.root.append(closedPanel(e, chapters.some((x) => x.id === chId) ? chId : null));
  }
}
export async function startEndlessScreen(c: Ctx): Promise<void> {
  const { run } = await c.api.startEndless(c.params.chapterId!);
  location.replace(`#/run/${run.id}`);
}

// ======================= работа и тренировка =======================
/** Следующий нерешённый номер после cur (по кругу); null — всё решено. */
function nextOpen(slots: Slot[], cur: number): number | null {
  const n = slots.length;
  for (let k = 1; k <= n; k++) {
    const no = ((cur - 1 + k) % n) + 1;
    if (slots[no - 1]?.status !== "solved") return no;
  }
  return null;
}

export async function runScreen(c: Ctx): Promise<void> {
  const runId = Number(c.params.id);
  let { run } = await c.api.run(runId);
  const { chapter: ch } = await c.api.chapter(run.chapterId);
  if (run.mode === "exam") { location.replace("#/chapters"); return; }
  let curAttempt: number | undefined;   // §25: попытка на экране (место флага); у решённого задания — только номер
  watch(c, runId, () => ({ attemptId: curAttempt, no: current ?? undefined }));
  const endless = run.mode === "endless";
  const found = woOf(ch, run.workOrderId);
  const lecture: LectureRef | null = found?.s.lecture ?? null;
  const score = h("span", { class: "end-score mono" });
  const area = h("div", { class: "task-area" });
  let current: number | null = null;
  let view: TaskView | null = null;
  // §13.1: ← Назад · Задание N из M · Вперёд → и сегменты-кнопки; §13.2: таймер
  const nav = new TaskNav({ label: endless ? "Вопросы раунда" : "Задания работы", onGo: (no) => void go(no), textRule: !endless });
  const timer = new TimerView();
  const refresh = (r: RunState) => {
    run = r;
    const slots = r.slots ?? [];
    if (r.status === "closed") nav.set(slots, null, "Готово");
    else nav.set(slots, current);
    timer.set(r.timer);
    score.textContent = `Верно ${r.correct} из ${slots.length || r.total}`;
  };
  if (!endless) {
    const lecId = found?.w.lectureId ?? null;
    c.root.className = "page run";
    c.root.append(h("div", { class: "run-bar has-chip has-nav" }, numChip(found?.w.no ?? nn2(ch.no)),
      h("a", { class: "back", href: `#/chapter/${ch.id}` }, icon("back"), h("span", {}, `${woName(found?.w.no ?? "")} «${found?.w.title ?? ""}»${(run.pass ?? 1) > 1 ? ` · прохождение ${run.pass}` : ""}`)),
      nav.el, timer.el,
      lecId ? h("a", { class: "run-lec", href: lectureHref(lecId), target: "_blank", rel: "noopener" }, icon("book"), h("span", {}, `Лекция ${lecId}`)) : h("span")), area);
  } else {
    c.root.className = "page run endless";
    c.root.append(h("div", { class: "run-bar end-bar has-chip has-nav" }, numChip(nn2(ch.no)),
      h("div", { class: "end-title" }, h("a", { class: "back", href: `#/chapter/${ch.id}` }, icon("back"), `Глава ${ch.no}`),
        h("h1", {}, "Тренировка"), h("p", { class: "muted small" }, "Без оценки. Ошибка вернётся в другом варианте."), score),
      nav.el), area);
  }
  refresh(run);

  const keys = (e: KeyboardEvent) => {
    if (current == null || !TaskNav.keyTarget(e)) return;
    const no = current + (e.key === "ArrowRight" ? 1 : -1);
    if (no >= 1 && no <= nav.count) { e.preventDefault(); void go(no); }
  };
  document.addEventListener("keydown", keys);
  c.onLeave(() => { view?.destroy(); timer.destroy(); document.removeEventListener("keydown", keys); });

  let busy = false;
  const go = async (no: number) => {
    if (busy) return;
    busy = true;
    try {
      if (view) { await view.flush(); view.destroy(); view = null; }
      curAttempt = undefined;
      let res;
      try { res = await c.api.openTask(runId, no); } catch (e) {
        // §14.3: работу закрыли — задания не показываем, прогресс сохранён на сервере
        area.replaceChildren(e instanceof ApiError && e.code === "closed" ? closedPanel(e, ch.id) : errorBox(e));
        if (e instanceof ApiError && e.code === "closed") { timer.set(null); nav.set(run.slots ?? [], null, "Закрыта"); }
        return;
      }
      if ("done" in res) {
        current = null; refresh(res.run);
        area.className = "task-area fin-area";
        area.replaceChildren(endless ? roundDone(c, ch, res.run) : await woDone(c, ch.id, res.run));
        area.querySelector<HTMLElement>(".fin-title")?.focus({ preventScroll: true });
        return;
      }
      current = no;
      refresh(res.run);
      if ("solved" in res) { area.className = "task-area"; area.replaceChildren(solvedCard(res, () => { const nx = nextOpen(res.run.slots ?? [], no); void go(nx ?? no); })); area.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true }); return; }
      curAttempt = res.attempt.id;
      view = new TaskView({
        api: c.api, bundle: res, container: area, lecture,
        onAnswered: (r) => { if (r.retry) curAttempt = r.retry.attemptId; refresh(r.run); }, onRun: refresh,
        onNext: () => { const nx = nextOpen(run.slots ?? [], no); void go(nx ?? no); },
      });
      area.querySelector<HTMLElement>(".task-title")?.focus?.({ preventScroll: true });
    } finally { busy = false; }
  };
  const slots = run.slots ?? [];
  const asked = Number(c.query.get("n"));
  const first = asked >= 1 && asked <= slots.length ? asked : (slots.findIndex((x) => x.status !== "solved") + 1 || 1);
  await go(first);
}

/** §13.1: решённое задание закрыто — только итог и «Дальше». */
function solvedCard(r: SolvedSlot, onNext: () => void): HTMLElement {
  const s = r.solved;
  return h("section", { class: "solved-card" },
    h("p", { class: "task-ok" }, icon("check"), "Решено верно"),
    h("h2", { tabindex: "-1" }, rich(s.title)),
    h("p", { class: "mono takt-ok-text" }, s.text),
    h("p", { class: "muted small" }, s.attempts <= 1 ? "С первой попытки. Ответ проверен — изменить его нельзя." : `Верно с ${s.attempts}-й попытки. Ответ проверен — изменить его нельзя.`),
    btn("Дальше", { kind: "primary", iconEnd: "arrow", onclick: onNext }));
}

// ======================= итоги на весь экран (правка 23.12, 13:15) =======================
const hm = (iso: string) => { const d = new Date(iso); return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };
/** Итог «Время»: сколько ушло; лимит и превышение — если был таймер. */
function timeStat(spentMin: number | null, limitMin: number | null, overMin: number, autoNote?: string | null): FinStat | null {
  if (spentMin == null) return null;
  const note = limitMin ? (overMin > 0 ? `лимит ${limitMin} мин · превышено на ${fmtOver(overMin)}` : autoNote ?? `лимит ${limitMin} мин · уложился`) : null;
  // число и единица не разрываются переносом («3 мин»)
  return { label: "Затрачено", value: spentMin < 1 ? "< 1 мин" : fmtSpent(spentMin), note: note?.replace(/(\d) (мин|ч|дн)/g, "$1\u00a0$2") ?? null, warn: overMin > 0 || !!autoNote };
}
const minutesBetween = (a: string | null | undefined, b: string | null | undefined) => a && b ? Math.max(0, Math.round((new Date(b).getTime() - new Date(a).getTime()) / 60_000)) : null;

/** «Работа закрыта»: главная кнопка — первая НЕзакрытая работа главы по порядку, затем аттестация, иначе — к главе.
 *  Карточка главы и профиль берутся заново: статус только что закрытой работы и время в них уже свежие. */
async function woDone(c: Ctx, chapterId: string, r: RunState): Promise<HTMLElement> {
  const staff = isStaff(c.me);
  const [{ chapter: ch }, prof] = await Promise.all([c.api.chapter(chapterId), staff ? Promise.resolve(null) : c.api.myProfile().catch(() => null)]);
  const ws = ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  const cur = ws.find((w) => w.id === r.workOrderId) ?? null;
  const wp: WorkOrderProfile | null = prof?.profile.chapters.find((x) => x.id === ch.id)?.workOrders.find((w) => w.id === r.workOrderId) ?? null;
  const step = nextAfterWo(ch, r.workOrderId, staff);
  announce("Работа закрыта");
  // §14.2: перепрохождение — итоги этого прохождения (в журнале остаётся первая сдача)
  const pass = r.pass ?? 1;
  const tasks = (pass > 1 ? [] : wp?.tasks ?? []).filter((x) => !x.mandatory);   // правка 30.12: % — без обязательных
  const answered = tasks.filter((t) => t.attempts > 0);
  const firstOk = tasks.filter((t) => t.firstTry === true).length;
  const errors = answered.reduce((n, t) => n + Math.max(0, t.attempts - 1), 0);
  const withErr = answered.filter((t) => t.attempts > 1).length;
  const pct = r.firstTryPct ?? wp?.firstTryPct ?? null;
  const t = wp?.time ?? (r.timer ? { spentMin: minutesBetween(r.timer.startedAt, r.timer.finishedAt), limitMin: r.timer.limitMin, overMin: r.timer.overMin } : null);
  const closedAt = cur?.closedAt ?? wp?.closedAt ?? null;
  const stats: FinStat[] = [
    { label: "С первой попытки", value: pct == null ? "—" : `${pct} %`, note: tasks.length ? `${firstOk} из ${tasks.length} ${plural(tasks.length, "задания", "заданий", "заданий")}` : null },
    ...(wp && pass === 1 ? [{ label: "Ошибок", value: String(errors), note: errors ? `в ${withErr} ${plural(withErr, "задании", "заданиях", "заданиях")}` : "без ошибок" }] : []),
    ...(t && pass === 1 ? [timeStat(t.spentMin, t.limitMin, t.overMin)].filter((x): x is FinStat => !!x) : []),
    ...(pass > 1 && r.timer?.finishedAt ? [timeStat(minutesBetween(r.timer.startedAt, r.timer.finishedAt), r.timer.limitMin, r.timer.overMin)].filter((x): x is FinStat => !!x) : []),
    ...(pass > 1 && cur?.firstTryPct != null ? [{ label: "В журнале", value: `${cur.firstTryPct} %`, note: "первая сдача" }] : []),
    ...(closedAt && pass === 1 ? [{ label: "Закрыта", value: fmtDay(closedAt), note: `${new Date(closedAt).getFullYear()} · ${hm(closedAt)}` }] : []),
  ];
  // §14.2: «Пройти заново» — новое прохождение с другими фото; осталось N из лимита преподавателя
  const rt = cur?.retake;
  const again = rt?.available && !staff ? btn(`Пройти заново · ещё ${rt.left}`, { kind: "secondary", icon: "returns", attrs: { title: `Можно ${rt.limit} ${plural(rt.limit, "раз", "раза", "раз")}, осталось ${rt.left}` }, onclick: async () => {
    try { const { run } = await c.api.retakeWorkOrder(r.workOrderId!); location.hash = `#/run/${run.id}`; }
    catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось начать заново", "error"); }
  } }) : null;
  const toChapter = (kind: string) => link("К главе", `#/chapter/${ch.id}`, { kind, iconEnd: kind === "primary" ? "arrow" : undefined });
  const primary = step.kind === "wo" ? link(`Дальше: ${woName(step.wo.no, true)}`, `#/work-order/${step.wo.id}`, { kind: "primary", iconEnd: "arrow" })
    : step.kind === "exam" ? link(`Дальше: аттестация главы ${ch.no}`, `#/attestation?chapter=${ch.id}`, { kind: "primary", iconEnd: "arrow" })
    : toChapter("primary");
  const no = cur?.no ?? wp?.no ?? nn2(ch.no);
  const waitLead = step.kind === "wait" ? (step.wo.access?.state === "locked" && step.wo.access.opensAt
    ? `Следующая ${woName(step.wo.no, true)} «${step.wo.title}» откроется ${fmtMskAt(step.wo.access.opensAt)} (МСК).`
    : `Следующая ${woName(step.wo.no, true)} «${step.wo.title}» пока закрыта преподавателем.`) : null;
  const lk = cur?.lock;
  const retakeNote = lk?.locked && !staff ? ` Работа зачтена: с первой попытки ${lk.scorePct} % (нужно ${lk.lockPct} %). Пройти заново нельзя — открыть её снова может только преподаватель.`
    : rt && !staff ? (rt.available ? ` Работу можно пройти заново ещё ${rt.left} ${plural(rt.left, "раз", "раза", "раз")} — с другими фото; в журнале останется первая сдача.`
    : rt.used >= rt.limit && rt.limit > 0 ? " Пройти заново больше нельзя — попытки закончились." : "") : "";
  if (lk?.locked) stats.push({ label: "Работа", value: "Зачтена", note: `заперта · открывает преподаватель` });
  // правка 30.12: обязательные вопросы — без них работа не зачтена
  const ms = r.mandatory ?? lk?.mandatory;
  if (ms) stats.push({ label: "Обязательные", value: `${ms.firstOk} из ${ms.total}`, note: ms.failed.length ? `с ошибкой № ${ms.failed.join(", ")}` : "все с первой попытки" });
  const mandNote = lk?.needMandatory && !staff && ms
    ? ` Работа не зачтена: ${ms.failed.length > 1 ? "обязательные вопросы" : "обязательный вопрос"} № ${ms.failed.join(", ")} решён${ms.failed.length > 1 ? "ы" : ""} не с первой попытки. Без ошибок в обязательных работа не засчитывается — пройди её заново.`
    : "";
  return finale({
    tone: lk?.needMandatory && !lk.locked ? "bad" : "ok", digits: no, stamp: lk?.locked ? "РАБОТА ЗАЧТЕНА" : lk?.needMandatory ? "НЕ ЗАЧТЕНА: ОБЯЗАТЕЛЬНЫЕ" : pass > 1 ? `ПРОХОЖДЕНИЕ ${pass} ЗАКРЫТО` : "РАБОТА ЗАКРЫТА",
    kicker: `Глава ${ch.no} · ${woName(no)}${cur ? ` «${cur.title}»` : ""}${pass > 1 ? ` · прохождение ${pass}` : ""}`,
    title: lk?.needMandatory && !lk.locked ? "Работа закрыта, но не зачтена." : "Все задания решены верно.",
    lead: ((step.kind === "wo" ? `Следующая незакрытая работа главы — ${step.wo.no} «${step.wo.title}».`
      : step.kind === "exam" ? "Все работы главы закрыты. Аттестация — на паре, её открывает преподаватель; потом устный ответ."
      : waitLead ?? "") + mandNote + retakeNote).trim() || null,
    // одна главная кнопка; «Пройти заново» — вторичная (к главе ведёт ссылка «← Работа …» в полосе)
    stats, primary, secondary: again ? [again] : [step.kind === "chapter" ? link("К главам", "#/chapters", { kind: "secondary" }) : toChapter("secondary")],
  });
}

function roundDone(c: Ctx, ch: ChapterDetail, r: RunState): HTMLElement {
  announce("Раунд закрыт");
  return finale({
    tone: "ok", digits: nn2(ch.no), stamp: "РАУНД ЗАКРЫТ",
    kicker: `Глава ${ch.no} · Тренировка`,
    title: "Раунд пройден.",
    lead: "Тренировка без оценки: ошибки вернулись в другом варианте и решены.",
    stats: [{ label: "Верно", value: `${r.correct} из ${r.total}` }, ...(r.firstTryPct != null ? [{ label: "С первой попытки", value: `${r.firstTryPct} %` }] : [])],
    primary: btn("Ещё раунд", { kind: "primary", iconEnd: "arrow", onclick: async () => { try { const { run } = await c.api.startEndless(ch.id); location.hash = `#/run/${run.id}`; } catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось", "error"); } } }),
    secondary: [link("К главе", `#/chapter/${ch.id}`, { kind: "secondary" })],
  });
}

// ======================= вход в аттестацию (§26: кода нет — открывает преподаватель по расписанию) =======================
export async function attestationScreen(c: Ctx): Promise<void> {
  const chId = c.query.get("chapter") ?? "ch1";
  const { chapter: ch } = await c.api.chapter(chId);
  const ws = ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  const closed = ws.filter((w) => w.status === "closed").length;
  const allClosed = closed === ws.length && ws.length > 0;
  const demo = c.api.mode === "demo";
  const a = ch.attestation;
  const acc = a.access ?? { state: "locked" as const, opensAt: null, closesAt: null };
  const errBox = h("div", { class: "code-err", role: "alert", hidden: true });
  const join = async () => {
    try {
      const { exam } = await c.api.attestationJoin(ch.id);
      location.hash = `#/exam/${exam.id}`;
    } catch (e) {
      errBox.replaceChildren(icon("cross"), h("div", {}, h("strong", {}, e instanceof ApiError ? e.message : "Нет связи — попробуй ещё раз.")));
      errBox.hidden = false;
    }
  };
  const canStart = allClosed || demo;
  // что видит студент: «Откроется 09.09.2027 в 15:00» / «Идёт до 16:00» / «Закрыта» / «Откроет преподаватель»
  const st = examAccessText(acc);
  const state = acc.state === "open" ? "open" : acc.state === "locked" ? "locked" : "closed";
  const used = acc.state === "open" && !a.available && !a.inProgress;
  const action = a.inProgress
    ? btn("Продолжить аттестацию", { kind: "primary", iconEnd: "arrow", cls: "wide", onclick: () => void join() })
    : acc.state === "open" && a.available && canStart
      ? btn("Начать аттестацию", { kind: "primary", iconEnd: "arrow", cls: "wide", onclick: () => void join() })
      : null;
  c.root.className = "page attest";
  c.root.append(h("section", { class: "code-card", "aria-labelledby": "code-h" },
    h("div", { class: "cc-head" },
      h("a", { class: "back", href: `#/chapter/${ch.id}` }, icon("back"), `Глава ${ch.no}`),
      h("h1", { id: "code-h" }, `Аттестация\u00a0· Глава\u00a0${ch.no}`),
      h("p", {}, "подсказок нет · нужно 80 % · потом устный ответ преподавателю"),
      bigDigits(nn2(ch.no), "cc-head-digits")),
    h("div", { class: `exam-when st-${state}`, role: "status" },
      acc.state === "open" ? h("span", { class: "dot-ok", "aria-hidden": "true" }) : icon("lock"),
      h("div", {}, h("p", { class: "ew-main" }, st, acc.state !== "closed" && (acc.opensAt || acc.closesAt) ? " (МСК)" : ""),
        acc.state === "locked" && acc.opensAt && acc.closesAt ? h("p", { class: "muted small" }, `Закроется ${fmtMskAt(acc.closesAt)} (МСК).`) : null,
        acc.state === "locked" && !acc.opensAt ? h("p", { class: "muted small" }, "Аттестацию открывает преподаватель на паре — тогда здесь появится кнопка «Начать аттестацию».") : null,
        acc.state === "closed" ? h("p", { class: "muted small" }, "Сейчас аттестация закрыта. Когда преподаватель откроет её снова, здесь появится кнопка.") : null,
        used ? h("p", { class: "small" }, "В это открытие ты уже сдал аттестацию. Пересдачу может открыть преподаватель.") : null)),
    !allClosed ? h("p", { class: "soft-note" }, icon("lock"), h("span", {}, `Сначала закрой все работы: ${closed} из ${ws.length}. `, h("a", { href: `#/chapter/${ch.id}` }, "К работам"),
      demo ? " (в демо можно начать и так)" : "")) : null,
    errBox, action,
    !action ? btn("Проверить снова", { kind: "secondary", icon: "returns", cls: "wide", onclick: () => c.rerender() }) : null,
    acc.state === "open" && acc.closesAt ? h("p", { class: "muted small" }, "Когда время выйдет, аттестация сдастся сама с теми ответами, что есть.") : null,
    h("p", { class: "muted small" }, "Итог главы: 20 % лабы + 30 % аттестация + 50 % устный ответ. Без устного ответа итога нет.")));
  if (action) requestAnimationFrame(() => action.focus());
}

// ======================= аттестация (без отклика, spec п. 9.1; §13.1 — классический тест) =======================
export async function examScreen(c: Ctx): Promise<void> {
  const id = Number(c.params.id);
  const st = await c.api.attestation(id);
  if (st.result) { location.replace(`#/result/${id}`); return; }
  let curAttempt: number | undefined;   // §25: место флага
  watch(c, st.exam.runId, () => ({ attemptId: curAttempt, no: current ?? undefined }));
  const total = st.exam.total;
  const area = h("div", { class: "task-area" });
  let slots: Slot[] = st.exam.slots ?? Array.from({ length: total }, (_, i) => ({ no: i + 1, status: "todo" as const }));
  let current: number | null = null;
  let view: TaskView | null = null;
  let done = false;
  const nav = new TaskNav({ label: "Вопросы аттестации", onGo: (no) => void go(no), textRule: false });
  const finish = async (auto = false) => {
    if (done) return;
    done = true;
    try {
      if (view && !auto) await view.flush();
      await c.api.attestationFinish(id);
      if (auto) toast("Время вышло — аттестация сдана автоматически с теми ответами, что были.");
      location.hash = `#/result/${id}`;
    } catch (e) { done = false; toast(e instanceof ApiError ? e.message : "Не удалось сдать, повтори", "error"); }
  };
  const timer = new TimerView({ exam: true, onExpire: () => void finish(true) });
  const draw = () => nav.set(slots, current, current ? `Вопрос ${current} из ${total}` : `Вопросов ${total}`);
  const refresh = (r: RunState) => { if (r.slots) slots = r.slots; draw(); timer.set(r.timer); };
  const submit = async () => {
    if (view) await view.flush();
    const answered = slots.filter((x) => x.status === "answered").length;
    const left = total - answered;
    const v = await modal({ title: "Сдать аттестацию?",
      body: h("div", {}, h("p", { class: "lead" }, `Ответов: ${answered} из ${total}${left ? `, без ответа: ${left}` : ""}.`),
        h("p", {}, left > 0 ? "Задания без ответа засчитываются как неверные. После сдачи изменить ответы нельзя." : "После сдачи изменить ответы нельзя."),
        left > 0 ? h("p", { class: "muted small" }, "Без ответа: ", slots.filter((x) => x.status !== "answered").map((x) => x.no).join(", ")) : null),
      actions: [{ label: "Вернуться", value: "cancel" }, { label: "Сдать", value: "ok", kind: "primary" }] });
    if (v === "ok") void finish();
  };
  c.root.className = "page run exam";
  c.root.append(h("div", { class: "run-bar has-chip has-nav" }, numChip(nn2(st.exam.chapterId.replace(/\D/g, "") || "1")),
    nav.el, timer.el,
    btn("Сдать аттестацию", { kind: "secondary", cls: "exam-submit", onclick: () => void submit() })), area);
  draw();
  timer.set(st.exam.timer ?? null);
  const keys = (e: KeyboardEvent) => {
    if (current == null || !TaskNav.keyTarget(e)) return;
    const no = current + (e.key === "ArrowRight" ? 1 : -1);
    if (no >= 1 && no <= total) { e.preventDefault(); void go(no); }
  };
  document.addEventListener("keydown", keys);
  c.onLeave(() => { view?.destroy(); timer.destroy(); document.removeEventListener("keydown", keys); });
  let busy = false;
  const go = async (no: number) => {
    if (busy || done) return;
    busy = true;
    try {
      if (view) { await view.flush(); view.destroy(); view = null; }
      let res;
      curAttempt = undefined;
      try { res = await c.api.openTask(st.exam.runId, no); } catch (e) { area.replaceChildren(errorBox(e)); return; }
      if ("done" in res || "solved" in res) { location.replace(`#/result/${id}`); return; }  // время вышло — сдано
      current = no;
      curAttempt = res.attempt.id;
      refresh(res.run);
      view = new TaskView({ api: c.api, bundle: res, container: area, lecture: null, examLast: no === total,
        onRun: refresh, onNext: () => void go(Math.min(total, no + 1)), onSubmit: () => void submit() });
      area.querySelector<HTMLElement>(".task-title")?.focus?.({ preventScroll: true });
    } finally { busy = false; }
  };
  await go((slots.findIndex((x) => x.status !== "answered") + 1) || 1);
}

// ======================= итог аттестации (spec п. 9.2): на весь экран =======================
export async function resultScreen(c: Ctx): Promise<void> {
  const id = Number(c.params.id);
  const { exam, result } = await c.api.attestation(id);
  if (!result) { location.replace(`#/exam/${id}`); return; }
  const { chapter: ch } = await c.api.chapter(exam.chapterId);
  c.root.className = "page fin-page";
  c.root.append(examFinale(ch, exam, result));
  c.root.querySelector<HTMLElement>(".fin-title")?.focus({ preventScroll: true });
}

const REVIEW_MAX = 5;
export function examFinale(ch: ChapterDetail, exam: ExamAttemptState, result: ExamResult): HTMLElement {
  const fin = result.finishedAt ?? result.at ?? null;
  const ok = result.passed;
  // «Что повторить»: лекции без повторов
  const seen = new Set<string>();
  const review = result.wrong.map((w) => w.lecture).filter((l): l is LectureRef => !!l && !seen.has(l.label) && !!seen.add(l.label));
  const tm = exam.timer ?? null;
  const spent = minutesBetween(exam.startedAt, fin);
  const auto = !!tm?.over;
  const stats: FinStat[] = [
    { label: "Результат", value: `${result.scorePct} %`, note: `верно ${result.correct} из ${result.total}` },
    { label: "Порог", value: `${result.passPct} %`, note: ok ? "пройден" : `не хватило ${Math.max(0, result.passPct - result.scorePct)} %` },
    ...[timeStat(spent, tm?.limitMin ?? null, 0, auto ? "время вышло — сдано автоматически" : null)].filter((x): x is FinStat => !!x),
    ...(fin ? [{ label: "Дата", value: fmtDay(fin), note: `${new Date(fin).getFullYear()} · ${hm(fin)}` }] : []),
  ];
  const primary = ok
    ? (result.actId ? link("Открыть акт к защите", `#/act/${result.actId}`, { kind: "primary", iconEnd: "arrow" }) : link("К главам", "#/chapters", { kind: "primary", iconEnd: "arrow" }))
    : (ch.hasEndless !== false ? link("Тренировка по главе", `#/endless/${ch.id}`, { kind: "primary", iconEnd: "arrow" }) : link("К главе", `#/chapter/${ch.id}`, { kind: "primary", iconEnd: "arrow" }));
  const secondary = ok
    ? [result.actId ? link("К главам", "#/chapters", { kind: "secondary" }) : link("К главе", `#/chapter/${ch.id}`, { kind: "secondary" })]
    : [ch.hasEndless !== false ? link("К главе", `#/chapter/${ch.id}`, { kind: "secondary" }) : link("К главам", "#/chapters", { kind: "secondary" })];
  announce(ok ? `Зачёт, ${result.scorePct} процентов` : `Не зачёт, ${result.scorePct} процентов`);
  return finale({
    tone: ok ? "ok" : "bad", digits: `${result.scorePct}%`, stamp: ok ? "ЗАЧЁТ" : "НЕ ЗАЧЁТ",
    kicker: `Аттестация · Глава ${ch.no} «${ch.title}»`,
    title: ok ? "Аттестация сдана." : "Аттестация не сдана.",
    lead: ok ? (result.actId ? "Следующий шаг — устный ответ преподавателю на паре: без него итога главы нет." : "Допуск к следующей главе получен.") : `Нужно ${result.passPct} %. Пересдачу откроет преподаватель — другим вариантом.`,
    stats, primary, secondary,
    extra: review.length ? h("div", { class: "fin-review" }, h("h2", {}, "Что повторить"),
      h("ul", { class: "review", role: "list" }, review.slice(0, REVIEW_MAX).map((l) => h("li", {}, lectureLink(l, false)))),
      review.length > REVIEW_MAX ? h("p", { class: "fin-more" }, `Ещё ${review.length - REVIEW_MAX} ${plural(review.length - REVIEW_MAX, "пункт", "пункта", "пунктов")} — в `, h("a", { href: "#/profile" }, "«Моих работах»"), ".") : null) : null,
    img: ok ? { src: "public/img/cutout-m2-up.png", cls: "cut-m2" } : null,
    credit: ok ? creditLine(CUTOUT_CREDITS.m2) : null,
  });
}

// ======================= акт =======================
export async function actScreen(c: Ctx): Promise<void> {
  const { act } = await c.api.act(Number(c.params.id));
  const chNo = /\d+/.exec(act.chapter)?.[0] ?? "1";
  const num = `${chNo}-${pad3(act.variant)}-${act.code.slice(0, 4)}`;
  // §26: устный ответ — третья оценка главы (из кабинета); «не ответил» — результаты главы аннулированы
  const state = act.oral.status === "graded" ? `Устный ответ: ${act.oral.enteredPoints} из 5` : act.oral.status === "no_answer" ? "Не ответил устно — итог аннулирован"
    : act.oral.ok === true ? "Защищён" : act.oral.ok === false ? "Не защищён" : "Ждёт устного ответа";
  c.title(`Акт № ${num}`);
  const paper = h("article", { class: "act-paper", "aria-label": "Печатная форма акта A4" },
    h("header", { class: "act-top" },
      h("div", { class: "act-brand" }, logo(), h("div", {}, h("strong", {}, "09.02.01 · Компьютерные системы и комплексы"))),
      h("p", { class: "mono right small" }, "МАСТЕРСКАЯ КСиК", h("br"), h("span", { class: "muted" }, "печатная форма A4 · альбомная"))),
    h("h1", { class: "act-title" }, `Акт выполненных работ № ${num}`),
    h("div", { class: "act-fields" },
      [["ФИО", `${act.student.last} ${act.student.first}${act.student.middle ? " " + act.student.middle : ""}`], ["Группа", act.group], ["Глава", act.chapter], ["Вариант", pad3(act.variant)], ["Дата", fmtDate(act.date)]]
        .map(([k, v]) => h("div", { class: "af" }, h("small", {}, k!), h("span", {}, v!)))),
    h("div", { class: "act-cols" },
      h("div", {},
        h("table", { class: "act-tbl" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Работа"), h("th", { scope: "col" }, "Название"), h("th", { scope: "col" }, "С 1-й попытки"), h("th", { scope: "col" }, "Статус"))),
          h("tbody", {}, act.workOrders.map((w) => h("tr", {}, h("td", { class: "mono" }, w.no), h("td", {}, w.title), h("td", { class: "mono" }, w.firstTryPct == null ? "—" : `${w.firstTryPct} %`), h("td", { class: "ok mono" }, "ЗАКРЫТ")))),
          h("tfoot", {}, h("tr", {}, h("td", { colspan: 3 }, h("strong", {}, `Аттестация главы: ${act.scorePct} % · нужно 80 %`)), h("td", { class: "mono" }, act.scorePct >= 80 ? "ЗАЧЁТ" : "—")))),
        h("div", { class: "act-code" }, h("div", { class: "qr", "aria-hidden": "true" }, "КОД"), h("div", {}, h("small", {}, "Код проверки акта"), h("p", { class: "mono code" }, act.code), h("small", {}, "Преподаватель вводит код в кабинете.")))),
      h("div", {}, h("h2", {}, "Устный ответ · вопросы по варианту"),
        h("ol", { class: "oral" }, act.oral.questions.map((q) => h("li", {}, h("p", {}, q), h("p", { class: "boxes" }, h("span", { class: "box" }, act.oral.ok === true ? icon("check") : null), "зачтено", h("span", { class: "box" }), "не зачтено")))))),
    h("footer", { class: "act-foot" },
      h("div", {}, h("p", {}, h("strong", {}, `Устный ответ: ${act.oral.status === "graded" ? `${act.oral.enteredPoints} из 5` : act.oral.status === "no_answer" ? "не ответил" : act.oral.ok === true ? "зачтено" : act.oral.ok === false ? "не зачтено" : "____ из 5"}`)), h("p", { class: "small" }, "Комментарий преподавателя: ", act.oral.comment ?? "______________________________")),
      h("table", { class: "gost" }, h("tbody", {},
        h("tr", {}, h("td", {}, "Разраб."), h("td", {}, `${act.student.last} ${act.student.first[0] ?? ""}.`), h("td", {}, fmtDate(act.date)), h("td", { rowspan: 2, class: "gost-title" }, h("strong", { class: "mono" }, num), h("br"), `Акт выполненных работ · Глава ${chNo}`)),
        h("tr", {}, h("td", {}, "Пров."), h("td", {}, "преподаватель"), h("td", {}, "")),
        h("tr", {}, h("td", { colspan: 3 }, "Аттестация главы. Устный ответ"), h("td", {}, `Мастерская КСиК · гр. ${act.group}`))))));
  c.root.className = "page act-page";
  c.root.append(paper, h("aside", { class: "act-side no-print" },
    h("a", { class: "back", href: isStaff(c.me) ? "#/t" : "#/profile" }, icon("back"), isStaff(c.me) ? "Кабинет" : "Мои работы"),
    h("p", { class: "caps" }, `Акт · ${state}`),
    h("p", {}, "Покажи акт преподавателю на паре. Он проверит код, задаст вопросы и поставит оценку за устный ответ (без неё итога главы нет)."),
    btn("Печать A4", { kind: "primary", icon: "print", cls: "wide", onclick: () => window.print() }),
    btn("Сохранить PDF", { icon: "download", cls: "wide", onclick: () => { toast("В окне печати выбери «Сохранить как PDF»."); window.print(); } })));
}

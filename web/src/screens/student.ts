// Студент (design/lead/simplify-spec.md): «Главы» с карточкой «Продолжить» (п. 3), глава одним экраном (п. 4),
// читалка лекций (п. 4.4, CONTRACT.md §12.4), профиль «Мои работы» (п. 11, §12.3), источники фото, доступность.
import type { ChapterCard, ChapterDetail, LectureChapter, WorkOrderCard } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { badge, btn, field, h, icon, link, segments, toast } from "../ui/dom.ts";
import { isStaff, prefControls } from "../ui/shell.ts";
import { posterDigits, chapterHeader, creditLine, CUTOUT_CREDITS, sourceLabel, sourceName } from "../ui/poster.ts";
import { block, inline, lectureHref } from "../ui/lecture.ts";
import { worksTable } from "../ui/works.ts";
import { bigDigits, flag, posterHead } from "../ui/sheet.ts";
import { dayKey, pickFacts } from "../core/facts.ts";
import { fmtDate, fullName, plural, woName } from "../core/text.ts";
import { examAccessText, fmtMskAt } from "../core/msk.ts";
import { woOpen } from "../core/next.ts";
import { passwordInput } from "./auth.ts";
import { passwordRules } from "../ui/policy-ui.ts";
import { passwordMessage } from "../core/policy.ts";
import type { Ctx } from "./ctx.ts";

const allWo = (ch: ChapterDetail) => ch.sections.flatMap((s) => s.workOrders);
const realWo = (ch: ChapterDetail) => allWo(ch).filter((w) => w.taskCount > 0);
const nn2 = (n: number) => String(n).padStart(2, "0");
/** Следующая работа, который можно делать сейчас (§14.3: закрытые расписанием пропускаем). */
function nextWo(ch: ChapterDetail): WorkOrderCard | null {
  const ws = realWo(ch).filter(woOpen);
  return ws.find((w) => w.status === "in_progress") ?? ws.find((w) => w.status === "not_started") ?? null;
}
/** §14.3: первая незакрытая работа, который ещё не открыт (или закрыт преподавателем). */
function waitingWo(ch: ChapterDetail): WorkOrderCard | null {
  return realWo(ch).find((w) => w.status !== "closed" && !woOpen(w)) ?? null;
}
/** «Откроется 25.12.2026 в 09:00» / «Закрыт преподавателем» — по Москве, независимо от браузера. */
export function accessText(a: WorkOrderCard["access"]): string {
  if (!a || a.state === "open") return "";
  return a.state === "locked" && a.opensAt ? `Откроется ${fmtMskAt(a.opensAt)}` : "Закрыта преподавателем";
}
const draftBadge = () => badge("draft", "Черновик на проверку");
function woSegs(w: WorkOrderCard): HTMLElement {
  return segments(Array.from({ length: w.total }, (_, i) => (i < w.correct ? "done" : i === w.correct ? "current" : "todo")), `Решено ${w.correct} из ${w.total}`);
}
function bar(pct: number, label: string): HTMLElement {
  const fill = h("span", { class: "bar-fill" });
  fill.style.setProperty("width", `${Math.max(0, Math.min(100, pct))}%`);
  return h("span", { class: "bar", role: "img", "aria-label": label }, fill);
}

// ======================= Главы (п. 3) =======================
export async function chaptersScreen(c: Ctx): Promise<void> {
  const [{ chapters }, lec] = await Promise.all([c.api.chapters(), c.api.lectures().catch(() => ({ chapters: [] as LectureChapter[] }))]);
  const real = chapters.filter((x) => !x.id.startsWith("plan-"));
  const open = real.filter((x) => x.state === "open");
  const details = new Map((await Promise.all(open.map((x) => c.api.chapter(x.id).then((r) => r.chapter)))).map((d) => [d.id, d]));
  const staff = isStaff(c.me);

  // «Продолжить»: работа идёт (сначала в проверенных главах), иначе следующая работа первой незакрытой главы
  const ordered = [...details.values()].sort((a, z) => Number(!!a.draft) - Number(!!z.draft) || a.no - z.no);
  let cont: { ch: ChapterDetail; wo: WorkOrderCard | null } | null = null;
  for (const d of ordered) { const w = realWo(d).find((x) => x.status === "in_progress" && woOpen(x)); if (w) { cont = { ch: d, wo: w }; break; } }
  if (!cont) for (const d of ordered) { if (d.completedAt) continue; cont = { ch: d, wo: nextWo(d) }; break; }

  let card: HTMLElement | null = null;
  if (cont?.wo) {
    const w = cont.wo, started = w.status === "in_progress";
    card = h("section", { class: "cont-card", "aria-labelledby": "cont-h" },
      h("div", { class: "cont-text" },
        h("p", { class: "caps" }, started ? "Продолжить" : "Начать"),
        h("h2", { id: "cont-h" }, `Глава ${cont.ch.no} · ${woName(w.no)} «${w.title}»`),
        started ? h("div", { class: "cont-prog" }, h("span", { class: "muted" }, `Задание ${Math.min(w.correct + 1, w.total)} из ${w.total}`), woSegs(w)) : h("p", { class: "muted" }, `${w.taskCount} ${plural(w.taskCount, "задание", "задания", "заданий")}`)),
      link(started ? "Продолжить" : "Начать", `#/work-order/${w.id}`, { kind: "primary", iconEnd: "arrow", cls: "cont-btn" }),
      bigDigits(nn2(cont.ch.no), "cc-digits"));
  } else if (cont && !staff && waitingWo(cont.ch)) {
    // §14.3: открытых работ нет — следующий откроется по расписанию преподавателя
    const w = waitingWo(cont.ch)!;
    card = h("section", { class: "cont-card wait", "aria-labelledby": "cont-h" },
      h("div", { class: "cont-text" }, h("p", { class: "caps" }, "Следующая работа"), h("h2", { id: "cont-h" }, `Глава ${cont.ch.no} · ${woName(w.no)} «${w.title}»`),
        h("p", { class: "cont-wait" }, icon("lock"), `${accessText(w.access)} (МСК)`)),
      link("К главе", `#/chapter/${cont.ch.id}`, { kind: "secondary", iconEnd: "arrow", cls: "cont-btn" }),
      bigDigits(nn2(cont.ch.no), "cc-digits"));
  } else if (cont && !staff && cont.ch.hasAttestation) {
    card = h("section", { class: "cont-card", "aria-labelledby": "cont-h" },
      h("div", { class: "cont-text" }, h("p", { class: "caps" }, "Все работы закрыты"), h("h2", { id: "cont-h" }, `Аттестация главы ${cont.ch.no}`),
        h("p", { class: "muted" }, `${examAccessText(cont.ch.attestation.access)}${cont.ch.attestation.access?.opensAt || cont.ch.attestation.access?.closesAt ? " (МСК)" : ""} · открывает преподаватель.`)),
      link("К аттестации", `#/attestation?chapter=${cont.ch.id}`, { kind: "primary", iconEnd: "arrow", cls: "cont-btn" }));
  }

  // строки глав
  const rows = real.map((ch) => chapterRow(ch, details.get(ch.id) ?? null));
  const soon = chapters.filter((x) => x.state === "soon");
  const soonLine = soon.length ? h("p", { class: "muted ch-soon" }, `Главы ${soon[0]!.no}–${soon[soon.length - 1]!.no} ведёт другой преподаватель.`) : null;

  // «Как это работает» — только при первом входе
  const howKey = `ksik-howto-${c.me!.login}`;
  const how = !staff && !localStorage.getItem(howKey) ? h("aside", { class: "howto", "aria-labelledby": "how-h" },
    h("h2", { id: "how-h" }, "Как это работает"),
    h("ol", { role: "list" },
      h("li", {}, h("span", { class: "n" }, "1"), "Открой главу и выполняй работы — наборы заданий на фото."),
      h("li", {}, h("span", { class: "n" }, "2"), "Ошибся — задание вернётся в другом варианте. Работа закрыта, когда всё верно."),
      h("li", {}, h("span", { class: "n" }, "3"), "Все работы закрыты — аттестация на паре (её открывает преподаватель), потом устный ответ.")),
    btn("Понятно", { kind: "secondary", onclick: (e) => { localStorage.setItem(howKey, "1"); (e.currentTarget as HTMLElement).closest(".howto")?.remove(); } })) : null;

  // ненавязчиво: пароль задал преподаватель (§12.2) — предложить сменить
  const pwKey = `ksik-pw-hint-${c.me!.login}`;
  const pwHint = c.me!.passwordFromTeacher && !sessionStorage.getItem(pwKey) ? h("p", { class: "soft-note" }, icon("key"),
    h("span", {}, "Пароль тебе задал преподаватель. Можно сменить его на свой — ", h("a", { href: "#/profile?password=1" }, "в профиле"), "."),
    h("button", { type: "button", class: "x-btn", "aria-label": "Скрыть подсказку", onclick: (e: Event) => { sessionStorage.setItem(pwKey, "1"); (e.currentTarget as HTMLElement).parentElement?.remove(); } }, icon("cross"))) : null;

  // «Из лекций» (правка 23.12): факты главы, в которой студент сейчас; подсказки к текущему работе не берём
  const factCh = cont?.ch ?? ordered[0] ?? null;
  const busy = new Set<string>(factCh ? realWo(factCh).filter((w) => w.status === "in_progress").map((w) => w.id) : []);
  if (cont?.wo) busy.add(cont.wo.id);
  const lc = factCh ? lec.chapters.find((x) => x.id === factCh.id) : undefined;
  const facts = lc ? factsBlock(lc, busy) : null;

  c.root.className = "page chapters";
  c.root.append(
    h("div", { class: "ch-main" },
      h("h1", { class: "page-title" }, "Главы"), pwHint, card,
      h("ul", { class: "ch-list", role: "list" }, rows), soonLine),
    h("div", { class: "ch-aside" }, how, facts));
}

/** Колонка «Из лекций»: 3 факта (на телефоне 2 — лишние скрывает CSS), у каждого ссылка на пункт лекции. */
function factsBlock(lc: LectureChapter, busy: ReadonlySet<string>): HTMLElement | null {
  const list = pickFacts(lc.lectureFacts ?? [], busy, dayKey(), 3);
  if (!list.length) return null;
  return h("section", { class: "facts", "aria-labelledby": "facts-h" },
    h("div", { class: "fx-head" },
      h("p", { class: "fx-kicker mono" }, `Глава ${lc.no} · меняются каждый день`),
      h("h2", { id: "facts-h" }, "Из лекций")),
    h("ol", { class: "fx-list", role: "list" }, list.map((f, i) => h("li", { class: "fx" },
      h("span", { class: "fx-n", "aria-hidden": "true" }, String(i + 1)),
      h("div", { class: "fx-body" },
        h("p", { class: "fx-text" }, f.text),
        h("a", { class: "fx-ref", href: lectureHref(f.lectureId, f.anchor) },
          h("span", { class: "fx-label" }, f.label), h("span", { class: "fx-sec" }, ` · ${f.section}`), icon("arrow")))))),
    flag([`ЛЕКЦИИ ГЛАВЫ ${lc.no}`, "МАСТЕРСКАЯ КСиК · 09.02.01"], "fx-flag"));
}

function chapterRow(ch: ChapterCard, d: ChapterDetail | null): HTMLElement {
  const ws = d ? realWo(d) : [];
  const closed = ws.filter((w) => w.status === "closed").length;
  const started = ws.some((w) => w.status !== "not_started");
  const st = ch.state === "locked" ? "locked" : ch.completedAt ? "passed" : started ? "current" : "open";
  const status = st === "locked" ? h("p", { class: "ch-st muted" }, icon("lock"), `Закрыто до аттестации главы ${ch.no - 1}`)
    : st === "passed" ? h("p", { class: "ch-st ok-t" }, icon("check"), `Зачёт ${ch.attestation.scorePct ?? ""} % · ${fmtDate(ch.completedAt)}`)
    : st === "current" ? h("p", { class: "ch-st" }, h("span", {}, `Идёт · закрыто ${closed} из ${ws.length} ${plural(ws.length, "работы", "работ", "работ")}`), bar(ws.length ? (100 * closed) / ws.length : 0, `Закрыто ${closed} из ${ws.length}`))
    : h("p", { class: "ch-st muted" }, ws.length ? `Не начата · ${ws.length} ${plural(ws.length, "работа", "работы", "работ")}` : "Работы готовятся");
  const inner = [h("span", { class: "ch-no", "aria-hidden": "true" }, nn2(ch.no)),
    h("div", { class: "ch-body" }, h("h2", {}, h("span", { class: "sr-only" }, `Глава ${ch.no}. `), ch.title, ch.draft ? draftBadge() : null), status),
    ch.state !== "locked" ? icon("arrow", "ch-arrow") : null];
  return h("li", {}, ch.state === "locked" ? h("div", { class: `ch-row st-${st}` }, inner) : h("a", { class: `ch-row st-${st}`, href: `#/chapter/${ch.id}` }, inner));
}

// ======================= Глава (п. 4) =======================
export async function chapterScreen(c: Ctx): Promise<void> {
  const [{ chapter: ch }, lec] = await Promise.all([c.api.chapter(c.params.id!), c.api.lectures().catch(() => ({ chapters: [] }))]);
  c.title(`Глава ${ch.no}. ${ch.title}`);
  const staff = isStaff(c.me);
  const ws = realWo(ch);
  const closed = ws.filter((w) => w.status === "closed").length;
  const nw = nextWo(ch);
  const locked = ch.state === "locked";
  const wait = !locked && !nw && !staff ? waitingWo(ch) : null;
  const main = locked ? null
    : nw ? link(`${nw.status === "in_progress" ? "Продолжить" : "Начать"} ${woName(nw.no, "acc")}`, `#/work-order/${nw.id}`, { kind: "primary", iconEnd: "arrow" })
    : ch.hasAttestation && !ch.completedAt && !staff ? link("К аттестации", `#/attestation?chapter=${ch.id}`, { kind: "primary", iconEnd: "arrow" }) : null;
  const head = chapterHeader(ch.headerPhoto);   // правка 30.12: свой предмет в цифре у каждой главы
  const ribbon = h("header", { class: "ch-ribbon" },
    h("div", { class: "rb-text" },
      h("a", { class: "back", href: "#/chapters" }, icon("back"), "Главы"),
      h("p", { class: "rb-k" }, `Глава ${ch.no}`, ch.draft ? draftBadge() : null),
      h("h1", {}, ch.title),
      h("p", { class: "rb-st" }, locked ? `Закрыто до аттестации главы ${ch.no - 1}` : ws.length ? `Закрыто ${closed} из ${ws.length} ${plural(ws.length, "работы", "работ", "работ")}` : "Работы готовятся"),
      wait ? h("p", { class: "rb-wait" }, icon("lock"), `${woName(wait.no)}: ${accessText(wait.access).toLowerCase()} (МСК)`) : null,
      main ? h("div", { class: "rb-act" }, main) : null),
    posterDigits({ text: nn2(ch.no), img: head.img, label: `Глава ${nn2(ch.no)}`, cls: "rb-digits" }),
    h("div", { class: "rb-credit" }, creditLine(head.credit)));

  const woRow = (w: WorkOrderCard) => {
    const again = w.passes?.[w.passes.length - 1];
    const st = again && again.no > 1 && again.status === "in_progress" ? h("span", { class: "st" }, icon("returns"), `Заново · прохождение ${again.no}`)
      : w.status === "closed" && w.lock?.locked && !staff ? h("span", { class: "st ok-t", title: `С первой попытки ${w.lock.scorePct} % — работа зачтена; открыть снова может только преподаватель` }, icon("lock"), `Зачтена · ${w.lock.scorePct} %`)
      // правка 30.12: ≥ 80 %, но обязательные вопросы не с первой попытки — не зачтена
      : w.status === "closed" && w.lock?.needMandatory && !staff ? h("span", { class: "st warn-t", title: `Обязательные № ${w.lock.mandatory?.failed.join(", ")} решены не с первой попытки — пройди работу заново` }, icon("returns"), "Не зачтена: обязательные")
      : w.status === "closed" ? h("span", { class: "st ok-t" }, "Закрыта", icon("check")) : w.status === "in_progress" ? h("span", { class: "st" }, `Идёт · ${w.correct} из ${w.total}`) : h("span", { class: "st muted" }, "Не начата");
    const inner = [h("span", { class: "lr-no mono" }, w.no), h("span", { class: "lr-body" }, h("strong", {}, w.title), h("span", { class: "muted" }, (w.lectureId ? `${w.client} · Лекция ${w.lectureId}` : w.client) + (w.mandatoryCount ? ` · обязательных ${w.mandatoryCount}` : ""))), st, icon("arrow", "lr-arrow")];
    // §14.3: закрыт расписанием — замок и дата открытия, открыть нельзя (кроме уже закрытой работы: итог виден)
    if (!locked && w.taskCount && !staff && !woOpen(w) && w.status !== "closed")
      return h("li", {}, h("div", { class: "lrow off wo-locked" }, inner.slice(0, 2), h("span", { class: "st lock-st" }, icon("lock"), accessText(w.access))));
    return h("li", {}, locked || !w.taskCount ? h("div", { class: "lrow off" }, inner.slice(0, 2), h("span", { class: "st muted" }, w.taskCount ? "Закрыта" : "Готовится")) : h("a", { class: "lrow", href: `#/work-order/${w.id}` }, inner));
  };
  const extra: HTMLElement[] = [];
  if (ch.hasEndless && !locked) extra.push(h("li", {}, h("a", { class: "lrow", href: `#/endless/${ch.id}` }, h("span", { class: "lr-no", "aria-hidden": "true" }, icon("returns")),
    h("span", { class: "lr-body" }, h("strong", {}, "Тренировка"), h("span", { class: "muted" }, "Вопросы главы без оценки")), h("span", {}), icon("arrow", "lr-arrow"))));
  if (ch.hasAttestation && !locked) {
    const ea = ch.attestation.access;
    // §26: кода нет — «Откроется 09.09.2027 в 15:00» / «Идёт до 16:00» / «Закрыта» / «Откроет преподаватель»
    const txt = ch.completedAt ? `Зачёт ${ch.attestation.scorePct ?? ""} %`
      : ch.attestation.inProgress ? "Начата — продолжить"
      : !staff ? `${examAccessText(ea)}${ea?.opensAt || ea?.closesAt ? " (МСК)" : ""}`
      : "Открывает преподаватель (Кабинет → «Аттестация: открыть / закрыть»)";
    const inner = [h("span", { class: "lr-no", "aria-hidden": "true" }, icon("lock")), h("span", { class: "lr-body" }, h("strong", {}, "Аттестация"), h("span", { class: "muted" }, txt)),
      ch.attestation.actId ? h("span", { class: "st" }, "акт") : h("span", {})];
    extra.push(h("li", {}, staff ? h("div", { class: "lrow off" }, inner)
      : ch.completedAt && ch.attestation.actId ? h("a", { class: "lrow", href: `#/act/${ch.attestation.actId}` }, inner, icon("arrow", "lr-arrow"))
      : h("a", { class: "lrow", href: `#/attestation?chapter=${ch.id}` }, inner, icon("arrow", "lr-arrow"))));
  }
  const lectures = lec.chapters.find((x) => x.id === ch.id || x.no === ch.no)?.lectures ?? [];
  c.root.className = "page chapter";
  // правка 30.12 (structure-round п. 2): сначала лекции, ниже — работы (тот же порядок на телефоне)
  c.root.append(ribbon,
    lectures.length ? h("section", { class: "ch-sec ch-lec", "aria-labelledby": "lec-h" }, h("h2", { id: "lec-h", class: "sec-title" }, "Лекции"),
      h("ul", { class: "lrows", role: "list" }, lectures.map((l) => h("li", {}, h("a", { class: "lrow", href: lectureHref(l.id) },
        h("span", { class: "lr-no mono" }, l.no), h("span", { class: "lr-body" }, h("strong", {}, l.title), l.status ? h("span", { class: "muted" }, shortStatus(l.status)) : null), h("span", {}), icon("arrow", "lr-arrow")))))) : "",
    h("section", { class: "ch-sec ch-wo", "aria-labelledby": "wo-h" }, h("h2", { id: "wo-h", class: "sec-title" }, "Работы"),
      h("ul", { class: "lrows", role: "list" }, ws.map(woRow), allWo(ch).filter((w) => !w.taskCount).map(woRow), extra)));
}

/** В списке — только начало пометки («черновик на проверку»); полный текст — на странице лекции. */
function shortStatus(t: string): string {
  // «пп. 10–23 восстановлены…» — точка после сокращения не конец фразы
  const first = t.split(/;|,|\.(?=\s+[А-ЯЁA-Z])|\.$/)[0]!.trim();
  return first.length > 60 ? first.slice(0, 59) + "…" : first;
}

// ======================= Лекция (п. 4.4) =======================
export async function lectureScreen(c: Ctx): Promise<void> {
  const { lecture: l } = await c.api.lecture(c.params.id!);
  c.title(`Лекция ${l.no}. ${l.title}`);
  const target = c.query.get("p");
  const chNo = l.chapterId.replace(/^ch/, "");
  const toc = l.sections.length > 2 ? h("nav", { class: "lec-toc", "aria-label": "Пункты лекции" }, h("p", { class: "caps" }, "Пункты"),
    h("ol", { role: "list" }, l.sections.map((s) => h("li", {}, h("a", { href: lectureHref(l.id, s.id), class: s.id === target ? "on" : "" }, s.no ? h("span", { class: "mono" }, s.no) : null, s.title))))) : null;
  const art = h("article", { class: "lec" },
    posterHead({ back: h("a", { class: "back", href: `#/chapter/${l.chapterId}` }, icon("back"), `Глава ${chNo}`),
      kicker: `Лекция ${l.no}`, title: l.title, titleCls: "lec-title", digits: l.no, cls: "lec-head" }),
    l.status ? h("p", { class: "lec-status" }, l.status) : null,
    l.intro.map(block),
    l.sections.map((s) => h("section", { id: s.id, class: `lec-sec ${s.id === target ? "target" : ""}`, tabindex: "-1", "aria-labelledby": `${s.id}-h` },
      h("h2", { id: `${s.id}-h` }, s.no ? h("span", { class: "mono" }, `${s.no}. `) : null, s.title), s.blocks.map(block))),
    l.questions.length ? h("section", { class: "lec-sec lec-q", "aria-labelledby": "q-h" }, h("h2", { id: "q-h" }, "Контрольные вопросы"),
      h("ol", {}, l.questions.map((q) => h("li", {}, inline(q))))) : null,
    l.workOrderId ? h("p", { class: "lec-wo" }, link(`К работе ${l.workOrderNo ?? l.no}`, `#/work-order/${l.workOrderId}`, { kind: "secondary", iconEnd: "arrow" })) : null);
  c.root.className = "page lecture";
  c.root.append(art, toc ?? h("div"));
  if (target) requestAnimationFrame(() => requestAnimationFrame(() => {
    const el = document.getElementById(target);
    if (el) { el.scrollIntoView({ block: "start" }); el.focus({ preventScroll: true }); }
  }));
}

// ======================= Профиль (п. 11) =======================
export async function profileScreen(c: Ctx): Promise<void> {
  const me = c.me!;
  const staff = isStaff(me);
  const side = h("aside", { class: "pf-side" }, passwordBlock(c), h("section", { class: "pf-box", "aria-labelledby": "set-h" }, h("h2", { id: "set-h" }, "Настройки"), prefControls()));
  if (staff) {
    c.root.className = "page profile";
    c.root.append(h("div", { class: "pf-main" }, posterHead({ title: fullName(me.name), titleCls: "name" }),
      h("p", { class: "mono muted" }, `${me.role === "admin" ? "администратор" : "преподаватель"} · логин ${me.login}`),
      h("p", { class: "pf-note" }, "Работы студентов — в ", h("a", { href: "#/t" }, "кабинете"), ".")), side);
    return;
  }
  const [{ profile }, { chapters }] = await Promise.all([c.api.myProfile(), c.api.chapters()]);
  const drafts = new Set(chapters.filter((x) => x.draft).map((x) => x.id));
  c.root.className = "page profile";
  c.root.append(h("div", { class: "pf-main" },
    posterHead({ title: fullName(me.name), titleCls: "name" }),
    h("p", { class: "mono muted" }, `группа ${me.group?.name ?? "—"} · логин ${me.login}`),
    h("h2", { class: "sec-title" }, "Мои работы"),
    worksTable(profile, { caption: "Мои работы: работы, задания и аттестация с оценками", drafts })), side);
  if (c.query.has("password")) requestAnimationFrame(() => document.getElementById("pw-h")?.scrollIntoView());
}

function passwordBlock(c: Ctx): HTMLElement {
  const me = c.me!;
  const box = h("section", { class: "pf-box", id: "password", "aria-labelledby": "pw-h" }, h("h2", { id: "pw-h" }, "Пароль"));
  const fromTeacher = !isStaff(me) && me.passwordFromTeacher;
  box.append(fromTeacher ? h("p", { class: "soft-note" }, icon("key"), h("span", {}, "Сейчас у тебя пароль, который задал преподаватель. Смени его на свой — тогда его будешь знать только ты."))
    : h("p", { class: "muted" }, isStaff(me) ? "В базе хранится только хеш пароля — сам пароль не видит никто." : "После смены пароль знаешь только ты (в базе — только его хеш). Забудешь — преподаватель выдаст одноразовую ссылку, по ней задашь новый."));
  const open = btn("Сменить пароль", { kind: "secondary", icon: "key", cls: "wide" });
  const old = passwordInput("pw-old", "current-password"), n1 = passwordInput("pw-new1", "new-password"), n2 = passwordInput("pw-new2", "new-password");
  const err = h("p", { class: "form-error", role: "alert", hidden: true });
  const rules = passwordRules(n1.input, () => ({ login: me.login, names: [me.name.last, me.name.first, me.name.middle] }));   // §24
  const form = h("form", { class: "form-stack pw-form", hidden: true, novalidate: true, onsubmit: async (e: Event) => {
    e.preventDefault();
    err.hidden = true;
    const pwP = rules.problems();
    if (pwP.length) { err.textContent = passwordMessage(pwP); err.hidden = false; n1.input.focus(); return; }
    if (n1.input.value !== n2.input.value) { err.textContent = "Новые пароли не совпадают."; err.hidden = false; n2.input.focus(); return; }
    try { await c.api.changePassword(old.input.value, n1.input.value); toast("Пароль сменён. Теперь его знаешь только ты."); c.rerender(); }
    catch (ex) { err.textContent = ex instanceof ApiError ? ex.message : "Не удалось сменить пароль. Проверь связь."; err.hidden = false; }
  } },
    field("Текущий пароль", old.wrap), field("Новый пароль", n1.wrap), rules.el, field("Новый пароль ещё раз", n2.wrap), err,
    h("div", { class: "row" }, btn("Сохранить", { kind: "primary", type: "submit" }), btn("Отмена", { kind: "link", onclick: () => { form.hidden = true; open.hidden = false; } })));
  open.addEventListener("click", () => { open.hidden = true; form.hidden = false; old.input.focus(); });
  box.append(open, form);
  return box;
}

// ======================= источники фото, доступность =======================
export async function creditsScreen(c: Ctx): Promise<void> {
  const items = new Map<string, { caption: string; credit: { title: string; author: string; license: string; licenseUrl: string; sourceUrl: string } }>();
  const bank = (c.api as { bank?: () => Promise<{ photos: Record<string, { caption: string; credit: { title: string; author: string; license: string; licenseUrl: string; sourceUrl: string } }> }> }).bank;
  if (bank) for (const [id, p] of Object.entries((await bank.call(c.api)).photos)) items.set(id, p);
  items.set("cut-dimm", { caption: "Вырезка для обложки главы (декор)", credit: CUTOUT_CREDITS.dimm });
  // правка 30.12: предметы в цифрах шапок глав
  for (const ch of c.me ? (await c.api.chapters().catch(() => ({ chapters: [] as ChapterCard[] }))).chapters : [])
    if (ch.headerPhoto) items.set(`head-${ch.id}`, { caption: `Шапка главы ${ch.no}: ${ch.headerPhoto.credit.title ?? "предмет главы"} (декор)`,
      credit: { title: ch.headerPhoto.credit.title ?? "", author: ch.headerPhoto.credit.author, license: ch.headerPhoto.credit.license, licenseUrl: ch.headerPhoto.credit.licenseUrl ?? "", sourceUrl: ch.headerPhoto.credit.sourceUrl ?? "" } });
  items.set("cut-m2", { caption: "Вырезка для итога аттестации (декор)", credit: CUTOUT_CREDITS.m2 });
  c.root.className = "page narrow";
  c.root.append(posterHead({ title: "Источники фото" }),
    h("p", { class: "lead" }, "В заданиях — только настоящие фото: со свободными лицензиями (CC0, CC BY, CC BY-SA) и из архива преподавателя (для учебного использования). Цветокоррекции и фильтров на фото заданий нет."),
    h("div", { class: "tbl-wrap", tabindex: "0", role: "region", "aria-label": "Фото и лицензии (прокрутка)" },
      h("table", { class: "tbl" }, h("caption", { class: "sr-only" }, "Фото и лицензии"),
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Что на фото"), h("th", { scope: "col" }, "Автор"), h("th", { scope: "col" }, "Лицензия"), h("th", { scope: "col" }, "Источник"))),
        h("tbody", {}, [...items.values()].map((p) => h("tr", {}, h("td", {}, p.caption), h("td", {}, p.credit.author),
          h("td", {}, p.credit.licenseUrl ? h("a", { href: p.credit.licenseUrl, rel: "license noopener", target: "_blank" }, p.credit.license) : p.credit.license),
          h("td", {}, p.credit.sourceUrl ? h("a", { href: p.credit.sourceUrl, rel: "noopener", target: "_blank" }, sourceName(p.credit.sourceUrl)) : sourceLabel(p.credit))))))),
    h("p", { class: "muted small" }, "Логотип — «Мастерская КСиК» (щит «М», надпись — Evolventa). Шрифты: Golos Text и JetBrains Mono (SIL OFL 1.1), Evolventa (LPPL 1.3c / GPLv2)."));
}

export function accessibilityScreen(c: Ctx): void {
  c.root.className = "page narrow";
  c.root.append(posterHead({ title: "Доступность" }),
    h("ul", { class: "prose" },
      h("li", {}, "Всё управляется с клавиатуры: Tab — по элементам, на фото — стрелки двигают прицел, Enter или пробел ставит отметку, плюс и минус меняют масштаб, 0 — вписать."),
      h("li", {}, "«Крупный текст» увеличивает шрифт на 25 %, «Анимация: выкл» останавливает движение (учитывается и системная настройка «уменьшить движение»)."),
      h("li", {}, "Состояния показаны цветом, формой и словом — не только цветом. Контраст текста — не ниже 4,5:1 (WCAG 2.2 AA)."),
      h("li", {}, "Нужно больше времени на аттестации — скажи преподавателю до начала.")),
    h("h2", {}, "Настройки"), prefControls());
}

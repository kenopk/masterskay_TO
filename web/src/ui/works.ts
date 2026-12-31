// «Мои работы» (spec п. 11.2, CONTRACT.md §12.3): одна таблица для профиля студента и карточки студента в кабинете.
// Строки: глава (итог справа) → работы (раскрываются в задания) → аттестация главы. Статусы — словами и значком, не только цветом.
import { plainRich, woName } from "../core/text.ts";
import type { ChapterProfile, StudentProfile, TaskProfile, WorkOrderProfile, WorkTime } from "../api/types.ts";
import { badge, h, icon } from "./dom.ts";
import { fmtDate, workTimeText } from "../core/text.ts";
import { pctText } from "../core/grading.ts";

export type WorksTarget = { kind: "chapter"; ch: ChapterProfile } | { kind: "wo"; ch: ChapterProfile; wo: WorkOrderProfile } | { kind: "att"; ch: ChapterProfile }
  | { kind: "oral"; ch: ChapterProfile };
export type WorksOpts = { menu?: (t: WorksTarget) => HTMLElement | null; drafts?: Set<string>; caption: string };

const verdict = (kind: "ok" | "bad" | "half" | "none", text: string) =>
  h("span", { class: `vd vd-${kind}` }, kind === "ok" ? icon("check") : kind === "bad" ? icon("cross") : h("span", { class: `vd-dot ${kind}`, "aria-hidden": "true" }), text);

function grade(g: number | null, pct: number | null): HTMLElement | string {
  if (g == null && pct == null) return "—";
  return h("span", { class: "gr" }, g != null ? h("strong", { class: `gr-n g${g}` }, String(g)) : null, pct != null ? h("span", { class: "mono gr-p" }, `${pct} %`) : null);
}

function taskResult(t: TaskProfile): HTMLElement {
  if (t.passed) return verdict("ok", t.firstTry ? "верно с 1-й попытки" : `верно с ${t.attempts}-й попытки`);
  if (t.attempts) return verdict("bad", `не решено · попыток ${t.attempts}`);
  return verdict("none", "не начато");
}

function woResult(w: WorkOrderProfile): HTMLElement {
  if (w.passed) return verdict("ok", "Зачёт");
  if (w.status === "in_progress") return verdict("half", `Идёт · ${w.solved} из ${w.total}`);
  return verdict("none", "Не начата");
}

/** §13.2: сколько ушло, начал → закончил, «превышено на N мин» (словами и значком, не только цветом). */
export function timeCell(t: WorkTime | null | undefined): HTMLElement | string {
  const x = workTimeText(t);
  if (!x) return "—";
  return h("span", { class: "wt", title: x.title },
    h("span", { class: "wt-spent" }, x.spent),
    h("small", { class: "wt-range muted mono" }, x.range),
    x.over ? h("span", { class: "over-pill" }, icon("clock"), x.over) : x.limit ? h("small", { class: "wt-lim muted" }, x.limit) : null);
}

export function chapterTotal(ch: ChapterProfile): HTMLElement {
  const t = ch.total;
  const f = ch.final;
  // §26: «не ответил» устно — итог аннулирован (данные не удалены); без устного — «ждёт устного ответа»
  if (f?.status === "annulled") return h("span", { class: "ch-total" }, verdict("bad", "Аннулировано"), h("small", { class: "muted" }, "не ответил устно"));
  if (t.manual) return h("span", { class: "ch-total" }, verdict("ok", `Итог ${t.manual.grade}`), h("small", { class: "manual" }, t.manual.label));
  if (f?.status === "ready") return h("span", { class: "ch-total" }, verdict("ok", `Итог ${f.grade} · ${pctText(f.totalPct)}`));
  const startedF = ch.workOrders.some((w) => w.status !== "not_started") || ch.attestation.attempts > 0;
  if (f && startedF && ch.attestation.attempts > 0) return h("span", { class: "ch-total" }, verdict("half", "Ждёт устного ответа"));
  if (t.passed) return h("span", { class: "ch-total" }, verdict("ok", `Зачёт${t.autoGrade ? ` · ${t.autoGrade}` : ""}`));
  const started = ch.workOrders.some((w) => w.status !== "not_started") || ch.attestation.attempts > 0;
  return h("span", { class: "ch-total muted" }, started ? `Идёт · закрыто ${t.workOrdersPassed} из ${t.workOrdersTotal}` : "Не начата");
}

export function worksTable(p: StudentProfile, o: WorksOpts): HTMLElement {
  const withMenu = !!o.menu;
  const cols = withMenu ? 5 : 4;
  const tbody = h("tbody", {});
  for (const ch of p.chapters) {
    const started = ch.workOrders.some((w) => w.status !== "not_started") || ch.attestation.attempts > 0 || !!ch.total.manual;
    const chRows: HTMLElement[] = [];
    const chBtn = h("button", { type: "button", class: "tw-toggle", "aria-expanded": String(started) },
      icon("chev", "tw-ic"), `Глава ${ch.no} · ${ch.title}`);
    const head = h("tr", { class: "tw-ch" },
      h("th", { scope: "rowgroup", colspan: 3 }, chBtn, o.drafts?.has(ch.id) ? badge("draft", "Черновик на проверку") : null),
      h("td", { class: "r" }, chapterTotal(ch)),
      withMenu ? h("td", { class: "tw-m" }, o.menu!({ kind: "chapter", ch })) : null);
    chBtn.addEventListener("click", () => {
      const open = chBtn.getAttribute("aria-expanded") !== "true";
      chBtn.setAttribute("aria-expanded", String(open));
      chRows.forEach((r) => { r.hidden = !open || (r.classList.contains("tw-task") && r.dataset.open !== "1"); });
    });
    tbody.append(head);
    if (ch.total.manual?.comment) {
      const r = h("tr", { class: "tw-note", hidden: !started }, h("td", { colspan: cols }, `Комментарий преподавателя: ${ch.total.manual.comment}`));
      chRows.push(r); tbody.append(r);
    }
    if (ch.final && (ch.attestation.attempts > 0 || ch.final.oral.status !== "none")) {   // §26: как считается итог
      const f = ch.final, w = f.weights;
      // §26.4: устно — балл 0..5; в итог идёт процентом по таблице настроек (4 → 80 %)
      const oralPart = f.oral.status === "graded" ? `${f.oral.countedPoints} из ${f.oral.max} → ${pctText(f.oral.countedPct)}` : f.oral.status === "no_answer" ? "не ответил" : "ждёт";
      const r = h("tr", { class: "tw-note tw-formula", hidden: !started }, h("td", { colspan: cols },
        `Итог = ${w.lab} % лабы (${pctText(f.labPct)}) + ${w.exam} % аттестация (${pctText(f.examPct)}) + ${w.oral} % устно (${oralPart})`,
        f.status === "ready" ? ` = ${pctText(f.totalPct)} → ${f.grade}` : f.status === "annulled" ? " → аннулировано" : " → ждёт устного ответа"));
      chRows.push(r); tbody.append(r);
    }
    for (const w of ch.workOrders) {
      const tasks: HTMLElement[] = [];
      const wBtn = h("button", { type: "button", class: "tw-toggle sub", "aria-expanded": "false", "aria-label": `Задания работы ${w.no}` }, icon("chev", "tw-ic"));
      const row = h("tr", { class: "tw-wo", hidden: !started },
        h("th", { scope: "row" }, h("span", { class: "tw-name" }, wBtn, `${woName(w.no)} «${w.title}»`)),
        h("td", {}, w.passed ? grade(w.grade, w.firstTryPct) : "—"),
        h("td", {}, woResult(w)),
        h("td", { class: "tw-time" }, timeCell(w.time)),
        withMenu ? h("td", { class: "tw-m" }, o.menu!({ kind: "wo", ch, wo: w })) : null);
      wBtn.addEventListener("click", () => {
        const open = wBtn.getAttribute("aria-expanded") !== "true";
        wBtn.setAttribute("aria-expanded", String(open));
        tasks.forEach((t) => { t.dataset.open = open ? "1" : ""; t.hidden = !open; });
      });
      chRows.push(row); tbody.append(row);
      for (const t of w.tasks) {
        const tr = h("tr", { class: "tw-task", hidden: true },
          h("th", { scope: "row" }, `Задание ${t.no} · ${plainRich(t.title)}`),
          h("td", {}, t.passed ? grade(t.grade, null) : ""),
          h("td", {}, taskResult(t)),
          h("td", { class: "tw-time mono small" }, t.closedAt ? fmtDate(t.closedAt, true) : ""),
          withMenu ? h("td", {}) : null);
        tasks.push(tr); chRows.push(tr); tbody.append(tr);
      }
    }
    const a = ch.attestation;
    if (o.drafts?.has(ch.id) && !a.attempts) continue; // у черновой главы аттестации пока нет
    const att = h("tr", { class: "tw-att", hidden: !started },
      h("th", { scope: "row" }, `Аттестация главы ${ch.no}`),
      h("td", {}, a.attempts ? grade(a.grade, a.scorePct) : "—"),
      h("td", {}, !a.attempts ? verdict("none", "Не начата") : a.admitted ? verdict("ok", "Зачёт") : verdict("bad", "Не зачёт"),
        a.actId ? h("a", { class: "tw-act", href: `#/act/${a.actId}` }, "акт") : null),
      h("td", { class: "tw-time" }, a.time ? timeCell(a.time) : h("span", { class: "mono" }, a.finishedAt ? fmtDate(a.finishedAt) : "—")),
      withMenu ? h("td", { class: "tw-m" }, o.menu!({ kind: "att", ch })) : null);
    chRows.push(att); tbody.append(att);
    const fo = ch.final?.oral;
    if (fo) {   // §26: устный ответ — третья оценка
      const oralRow = h("tr", { class: `tw-oral-row${fo.status === "no_answer" ? " annulled" : ""}`, hidden: !started },
        h("th", { scope: "row" }, `Устный ответ, глава ${ch.no}`),
        h("td", {}, fo.status === "graded" ? h("span", { class: "gr" }, h("span", { class: "mono gr-p" }, `${fo.countedPoints} из ${fo.max}`)) : "—"),
        h("td", {}, fo.status === "no_answer" ? verdict("bad", "Не ответил")
          : fo.status === "graded" ? verdict("ok", fo.capped ? `Учтено ${fo.countedPoints}, введено ${fo.enteredPoints}` : "Учтено")
          : verdict("none", "Ждёт устного ответа")),
        h("td", { class: "tw-time mono small" }, fo.at ? fmtDate(fo.at, true) : "—"),
        withMenu ? h("td", { class: "tw-m" }, o.menu!({ kind: "oral", ch })) : null);
      chRows.push(oralRow); tbody.append(oralRow);
    }
  }
  return h("div", { class: "tw-wrap", tabindex: "0", role: "region", "aria-label": `${o.caption} (прокрутка)` },
    h("table", { class: "tw" }, h("caption", { class: "sr-only" }, o.caption),
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Работа"), h("th", { scope: "col" }, "Оценка"), h("th", { scope: "col" }, "Итог"), h("th", { scope: "col" }, "Время и дата"),
        withMenu ? h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Действия")) : null)),
      tbody));
}

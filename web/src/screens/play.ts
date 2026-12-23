// Прохождение (spec п. 5–10): наряд (train), тренировка (endless), вход в аттестацию по коду, аттестация, итог, акт.
import type { AnswerResult, AttemptView, ChapterDetail, ExamAccepted, LectureRef, RunState } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { announce, btn, h, icon, link, modal, pad3, segments, toast } from "../ui/dom.ts";
import { isStaff, logo } from "../ui/shell.ts";
import { posterDigits, creditLine, CUTOUT_CREDITS } from "../ui/poster.ts";
import { lectureHref } from "../ui/lecture.ts";
import { bigDigits, numChip } from "../ui/sheet.ts";
import { fmtDate } from "../core/text.ts";
import { errorBox } from "./ctx.ts";
import type { Ctx } from "./ctx.ts";
import { TaskView, lectureLink } from "./task.ts";

const nn2 = (n: number | string) => String(n).padStart(2, "0");
const woOf = (ch: ChapterDetail, id: string | null) => {
  for (const s of ch.sections) { const w = s.workOrders.find((x) => x.id === id); if (w) return { w, s }; }
  return null;
};

/** Наблюдение М09 (без санкций): уход со вкладки, копирование, вставка. */
function watch(c: Ctx, runId: number) {
  const send = (kind: "tab_hidden" | "tab_visible" | "copy" | "paste") => void c.api.events(runId, [{ kind, at: new Date().toISOString() }]).catch(() => undefined);
  const vis = () => send(document.hidden ? "tab_hidden" : "tab_visible");
  const copy = () => send("copy"), paste = () => send("paste");
  document.addEventListener("visibilitychange", vis);
  document.addEventListener("copy", copy);
  document.addEventListener("paste", paste);
  c.onLeave(() => { document.removeEventListener("visibilitychange", vis); document.removeEventListener("copy", copy); document.removeEventListener("paste", paste); });
}

function runSegs(r: RunState): HTMLElement {
  const st: ("done" | "current" | "ret" | "todo")[] = [];
  for (let i = 0; i < r.total; i++) st.push(i < r.position ? "done" : i === r.position && r.status !== "closed" ? "current" : i < r.position + 1 + r.returns ? "ret" : "todo");
  return segments(st, `Решено ${r.position} из ${r.total}${r.returns ? `, вернётся ${r.returns}` : ""}`);
}

// ======================= старт наряда / тренировки =======================
export async function startWoScreen(c: Ctx): Promise<void> {
  const { run } = await c.api.startWorkOrder(c.params.id!);
  location.replace(`#/run/${run.id}`);
}
export async function startEndlessScreen(c: Ctx): Promise<void> {
  const { run } = await c.api.startEndless(c.params.chapterId!);
  location.replace(`#/run/${run.id}`);
}

// ======================= наряд и тренировка =======================
export async function runScreen(c: Ctx): Promise<void> {
  const runId = Number(c.params.id);
  let { run } = await c.api.run(runId);
  const { chapter: ch } = await c.api.chapter(run.chapterId);
  if (run.mode === "exam") { location.replace("#/chapters"); return; }
  watch(c, runId);
  const endless = run.mode === "endless";
  const found = woOf(ch, run.workOrderId);
  const lecture: LectureRef | null = found?.s.lecture ?? null;
  const taskNo = h("strong", { class: "task-no" });
  const segBox = h("div", { class: "seg-box" });
  const score = h("span", { class: "end-score mono" });
  const area = h("div", { class: "task-area" });
  const refresh = (r: RunState) => {
    run = r;
    taskNo.textContent = r.status === "closed" ? "Готово" : `Задание ${Math.min(r.position + 1, r.total)} из ${r.total}`;
    segBox.replaceChildren(runSegs(r));
    score.textContent = `Верно ${r.position} из ${r.total}`;
  };
  if (!endless) {
    // полоса наряда (spec п. 5): ← Наряд 1.3 «…» · Задание 4 из 9 + сегменты · Лекция
    const lecId = found?.w.lectureId ?? null;
    c.root.className = "page run";
    c.root.append(h("div", { class: "run-bar has-chip" }, numChip(found?.w.no ?? nn2(ch.no)),
      h("a", { class: "back", href: `#/chapter/${ch.id}` }, icon("back"), h("span", {}, `Наряд ${found?.w.no ?? ""} «${found?.w.title ?? ""}»`)),
      h("div", { class: "run-prog" }, taskNo, segBox),
      lecId ? h("a", { class: "run-lec", href: lectureHref(lecId), target: "_blank", rel: "noopener" }, icon("book"), h("span", {}, "Лекция")) : h("span")), area);
  } else {
    c.root.className = "page run endless";
    c.root.append(h("div", { class: "run-bar end-bar has-chip" }, numChip(nn2(ch.no)),
      h("div", { class: "end-title" }, h("a", { class: "back", href: `#/chapter/${ch.id}` }, icon("back"), `Глава ${ch.no}`),
        h("h1", {}, "Тренировка"), h("p", { class: "muted small" }, "Без оценки. Ошибка вернётся позже в другом варианте.")),
      h("div", { class: "run-prog" }, score, segBox)), area);
  }
  refresh(run);

  let view: TaskView | null = null;
  c.onLeave(() => view?.destroy());
  const show = async () => {
    view?.destroy(); view = null;
    let nx: { attempt: AttemptView } | { done: true; run: RunState };
    try { nx = await c.api.next(runId); } catch (e) { area.replaceChildren(errorBox(e)); return; }
    if ("done" in nx) { refresh(nx.run); area.replaceChildren(endless ? roundDone(c, ch, nx.run) : woDone(ch, nx.run)); return; }
    const a = nx.attempt;
    view = new TaskView({
      api: c.api, attempt: a, container: area, lecture,
      onAnswered: (res: AnswerResult | ExamAccepted) => { if (!("accepted" in res)) refresh(res.run); },
      onNext: () => void show(),
      nextAttempt: async () => { const n = await c.api.next(runId); return "attempt" in n ? n.attempt : null; },
    });
    area.querySelector<HTMLElement>(".task-title")?.focus?.({ preventScroll: true });
  };
  await show();
}

function woDone(ch: ChapterDetail, r: RunState): HTMLElement {
  const ws = ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  const i = ws.findIndex((w) => w.id === r.workOrderId);
  const next = ws.slice(i + 1).find((w) => w.status !== "closed") ?? ws.find((w) => w.status !== "closed" && w.id !== r.workOrderId);
  announce("Наряд закрыт");
  return h("section", { class: "done-card poster-block" }, bigDigits(ws[i]?.no ?? nn2(ch.no), "pb-digits"),
    h("p", { class: "stamp-big", role: "img", "aria-label": "Наряд закрыт" }, icon("check"), "НАРЯД ЗАКРЫТ"),
    h("h2", {}, "Все задания решены верно."),
    h("p", { class: "muted" }, `С первой попытки: ${r.firstTryPct ?? "—"} %`),
    next ? link(`Дальше: наряд ${next.no}`, `#/work-order/${next.id}`, { kind: "primary", iconEnd: "arrow" }) : link("К главе", `#/chapter/${ch.id}`, { kind: "primary", iconEnd: "arrow" }),
    next ? h("a", { href: `#/chapter/${ch.id}` }, "К главе") : h("p", { class: "muted" }, "Когда закрыты все наряды главы — аттестация на паре по коду преподавателя."));
}

function roundDone(c: Ctx, ch: ChapterDetail, r: RunState): HTMLElement {
  return h("section", { class: "done-card poster-block" }, bigDigits(nn2(ch.no), "pb-digits"),
    h("p", { class: "stamp-big" }, icon("check"), "РАУНД ЗАКРЫТ"),
    h("p", { class: "muted" }, `Верно ${r.correct} из ${r.total}`),
    btn("Ещё раунд", { kind: "primary", iconEnd: "arrow", onclick: async () => { try { const { run } = await c.api.startEndless(ch.id); location.hash = `#/run/${run.id}`; } catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось", "error"); } } }),
    h("a", { href: `#/chapter/${ch.id}` }, "К главе"));
}

// ======================= вход в аттестацию по коду (spec п. 9) =======================
const CODE_LEN = 8;
export async function attestationCodeScreen(c: Ctx): Promise<void> {
  const chId = c.query.get("chapter") ?? "ch1";
  const { chapter: ch } = await c.api.chapter(chId);
  const ws = ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  const closed = ws.filter((w) => w.status === "closed").length;
  const allClosed = closed === ws.length && ws.length > 0;
  const demo = c.api.mode === "demo";
  const cells: HTMLInputElement[] = [];
  const errBox = h("div", { class: "code-err", role: "alert", hidden: true });
  const go = btn("Начать аттестацию", { kind: "primary", iconEnd: "arrow", cls: "wide", disabled: true, onclick: () => void join() });
  const val = () => cells.map((x) => x.value).join("");
  const upd = () => { go.disabled = val().length !== CODE_LEN; };
  const spread = (text: string, from: number) => {
    const t = text.toUpperCase().replace(/[^0-9A-Z]/g, "").slice(0, CODE_LEN - from);
    [...t].forEach((ch2, i) => { cells[from + i]!.value = ch2; });
    cells[Math.min(CODE_LEN - 1, from + t.length)]!.focus();
    upd();
  };
  for (let i = 0; i < CODE_LEN; i++) {
    const inp = h("input", { class: "code-cell mono", maxlength: 1, autocomplete: "off", autocapitalize: "characters", spellcheck: "false", "aria-label": `Знак ${i + 1} из ${CODE_LEN}` }) as HTMLInputElement;
    inp.addEventListener("input", () => {
      const v = inp.value.toUpperCase().replace(/[^0-9A-Z]/g, "");
      if (v.length > 1) { spread(v, i); return; }
      inp.value = v;
      if (v && i < CODE_LEN - 1) cells[i + 1]!.focus();
      upd();
    });
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Backspace" && !inp.value && i > 0) { e.preventDefault(); cells[i - 1]!.value = ""; cells[i - 1]!.focus(); upd(); }
      if (e.key === "ArrowLeft" && i > 0) cells[i - 1]!.focus();
      if (e.key === "ArrowRight" && i < CODE_LEN - 1) cells[i + 1]!.focus();
      if (e.key === "Enter" && val().length === CODE_LEN) void join();
    });
    inp.addEventListener("paste", (e) => { e.preventDefault(); spread(e.clipboardData?.getData("text") ?? "", i); });
    cells.push(inp);
  }
  const join = async () => {
    const code = `${val().slice(0, 4)}-${val().slice(4)}`;
    try {
      const { exam } = await c.api.attestationJoin(code);
      location.hash = `#/exam/${exam.id}`;
    } catch (e) {
      errBox.replaceChildren(icon("cross"), h("div", {}, h("strong", {}, `Код не подошёл: ${e instanceof ApiError ? e.message : "нет связи"}`), h("p", {}, "Попроси новый — попытка не потрачена.")));
      errBox.hidden = false;
    }
  };
  const showCells = allClosed || demo;
  c.root.className = "page attest";
  c.root.append(h("section", { class: "code-card", "aria-labelledby": "code-h" },
    h("div", { class: "cc-head" },
      h("a", { class: "back", href: `#/chapter/${ch.id}` }, icon("back"), `Глава ${ch.no}`),
      h("h1", { id: "code-h" }, `Аттестация\u00a0· Глава\u00a0${ch.no}`),
      h("p", {}, "40 минут · подсказок нет · нужно 80 %"),
      bigDigits(nn2(ch.no), "cc-head-digits")),
    !allClosed ? h("p", { class: "soft-note" }, icon("lock"), h("span", {}, `Сначала закрой все наряды: ${closed} из ${ws.length}. `, h("a", { href: `#/chapter/${ch.id}` }, "К нарядам"))) : null,
    showCells ? [h("p", { class: "field-label", id: "code-l" }, "Код с доски"),
      h("div", { class: "code-cells", role: "group", "aria-labelledby": "code-l" }, cells.slice(0, 4), h("span", { class: "dash", "aria-hidden": "true" }, "–"), cells.slice(4)),
      demo ? h("p", { class: "demo-hint" }, "Демо: код ", h("b", { class: "mono" }, "DEMO-0000"), ".") : null,
      errBox, go] : null,
    h("p", { class: "muted small" }, "Нужно больше времени — скажите преподавателю до начала.")));
  if (showCells) requestAnimationFrame(() => cells[0]!.focus());
}

// ======================= аттестация (без отклика, spec п. 9.1) =======================
export async function examScreen(c: Ctx): Promise<void> {
  const id = Number(c.params.id);
  const st = await c.api.attestation(id);
  if (st.result) { location.replace(`#/result/${id}`); return; }
  watch(c, st.exam.runId);
  const timer = h("span", { class: "timer mono", role: "timer", "aria-live": "off" });
  const counter = h("strong", { class: "task-no" });
  const segBox = h("div", { class: "seg-box" });
  const area = h("div", { class: "task-area" });
  let answered = st.exam.answered;
  const total = st.exam.total;
  const finish = async (auto = false) => {
    try {
      await c.api.attestationFinish(id);
      if (auto) toast("Время вышло — аттестация сдана автоматически.");
      location.hash = `#/result/${id}`;
    } catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось сдать, повтори", "error"); }
  };
  const closes = new Date(st.exam.closesAt).getTime();
  const tick = () => {
    const left = Math.max(0, closes - Date.now());
    const m = Math.floor(left / 60000), s = Math.floor((left % 60000) / 1000);
    timer.textContent = `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    timer.classList.toggle("low", left < 5 * 60000);
    if (left <= 0) { clearInterval(iv); void finish(true); }
  };
  const iv = setInterval(tick, 1000);
  c.onLeave(() => clearInterval(iv));
  tick();
  const upd = () => {
    counter.textContent = `Вопрос ${Math.min(answered + 1, total)} из ${total}`;
    segBox.replaceChildren(segments(Array.from({ length: total }, (_, i) => (i < answered ? "done" : i === answered ? "current" : "todo")), `Отвечено ${answered} из ${total}`));
  };
  upd();
  c.root.className = "page run exam";
  c.root.append(h("div", { class: "run-bar has-chip" }, numChip(nn2(st.exam.chapterId.replace(/\D/g, "") || "1")),
    h("div", { class: "run-prog" }, counter, segBox),
    timer,
    btn("Сдать", { kind: "secondary", onclick: async () => {
      const left = total - answered;
      const v = await modal({ title: "Сдать аттестацию?", body: h("p", {}, left > 0 ? `Без ответа осталось заданий: ${left}. Они будут засчитаны как неверные.` : "Все задания отвечены. После сдачи изменить ответы нельзя."),
        actions: [{ label: "Вернуться", value: "cancel" }, { label: "Сдать", value: "ok", kind: "primary" }] });
      if (v === "ok") void finish();
    } })), area);
  let view: TaskView | null = null;
  c.onLeave(() => view?.destroy());
  const show = async () => {
    view?.destroy(); view = null;
    const nx = await c.api.next(st.exam.runId).catch((e) => { area.replaceChildren(errorBox(e)); return null; });
    if (!nx) return;
    if ("done" in nx) {
      area.replaceChildren(h("section", { class: "done-card poster-block" }, h("h2", {}, "Все задания отвечены"), h("p", {}, "Нажми «Сдать», чтобы увидеть результат."), btn("Сдать", { kind: "primary", iconEnd: "arrow", onclick: () => void finish() })));
      return;
    }
    view = new TaskView({ api: c.api, attempt: nx.attempt, container: area, lecture: null,
      onAnswered: () => { answered++; upd(); }, onNext: () => void show(), nextAttempt: async () => null });
  };
  await show();
}

// ======================= итог аттестации (spec п. 9.2) =======================
export async function resultScreen(c: Ctx): Promise<void> {
  const id = Number(c.params.id);
  const { exam, result } = await c.api.attestation(id);
  if (!result) { location.replace(`#/exam/${id}`); return; }
  const { chapter: ch } = await c.api.chapter(exam.chapterId);
  const fin = result.finishedAt ?? result.at ?? null;
  // «Что повторить»: лекции без повторов
  const seen = new Set<string>();
  const review = result.wrong.map((w) => w.lecture).filter((l): l is LectureRef => !!l && !seen.has(l.label) && !!seen.add(l.label));
  c.root.className = `page result ${result.passed ? "pass" : "fail"}`;
  c.root.append(h("section", { class: "res-text" },
    h("p", { class: "muted" }, `Аттестация · Глава ${ch.no} · ${fmtDate(fin ?? exam.startedAt)}`),
    h("h1", { class: `verdict ${result.passed ? "ok" : "bad"}` }, icon(result.passed ? "check" : "cross"), result.passed ? `Зачёт · ${result.scorePct} %` : `Не зачёт · ${result.scorePct} %`),
    h("p", { class: "lead" }, result.passed ? (result.actId ? "Следующий шаг — устная защита акта на паре." : "Допуск к следующей главе получен.") : `Нужно ${result.passPct} %. Пересдача на паре другим вариантом.`),
    h("div", { class: "row" }, link("К главам", "#/chapters", { kind: "primary", iconEnd: "arrow" }),
      result.passed && result.actId ? link("Акт", `#/act/${result.actId}`, { kind: "secondary", icon: "print" }) : null,
      ch.hasEndless !== false ? link("Тренировка по главе", `#/endless/${ch.id}`, { kind: "secondary" }) : null),
    review.length ? [h("h2", { class: "sec-title" }, "Что повторить"), h("ul", { class: "review", role: "list" }, review.map((l) => h("li", {}, lectureLink(l, false))))] : null),
    posterDigits({ text: `${result.scorePct}%`, img: result.passed ? { src: "public/img/cutout-m2-up.png", alt: "", cls: "cut-m2" } : undefined, outline: !result.passed, label: `${result.scorePct} процентов`, cls: "res-digits" }),
    result.passed ? h("div", { class: "res-credit" }, creditLine(CUTOUT_CREDITS.m2)) : "");
}

// ======================= акт =======================
export async function actScreen(c: Ctx): Promise<void> {
  const { act } = await c.api.act(Number(c.params.id));
  const chNo = /\d+/.exec(act.chapter)?.[0] ?? "1";
  const num = `${chNo}-${pad3(act.variant)}-${act.code.slice(0, 4)}`;
  const state = act.oral.ok === true ? "Защищён" : act.oral.ok === false ? "Не защищён" : "Готов к защите";
  c.title(`Акт № ${num}`);
  const paper = h("article", { class: "act-paper", "aria-label": "Печатная форма акта A4" },
    h("header", { class: "act-top" },
      h("div", { class: "act-brand" }, logo(), h("div", {}, h("strong", {}, "СПб ГБПОУ «Петровский колледж»"))),
      h("p", { class: "mono right small" }, "МАСТЕРСКАЯ КСиК", h("br"), h("span", { class: "muted" }, "печатная форма A4 · альбомная"))),
    h("h1", { class: "act-title" }, `Акт выполненных работ № ${num}`),
    h("div", { class: "act-fields" },
      [["ФИО", `${act.student.last} ${act.student.first}${act.student.middle ? " " + act.student.middle : ""}`], ["Группа", act.group], ["Глава", act.chapter], ["Вариант", pad3(act.variant)], ["Дата", fmtDate(act.date)]]
        .map(([k, v]) => h("div", { class: "af" }, h("small", {}, k!), h("span", {}, v!)))),
    h("div", { class: "act-cols" },
      h("div", {},
        h("table", { class: "act-tbl" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Наряд"), h("th", { scope: "col" }, "Название"), h("th", { scope: "col" }, "С 1-й попытки"), h("th", { scope: "col" }, "Статус"))),
          h("tbody", {}, act.workOrders.map((w) => h("tr", {}, h("td", { class: "mono" }, w.no), h("td", {}, w.title), h("td", { class: "mono" }, w.firstTryPct == null ? "—" : `${w.firstTryPct} %`), h("td", { class: "ok mono" }, "ЗАКРЫТ")))),
          h("tfoot", {}, h("tr", {}, h("td", { colspan: 3 }, h("strong", {}, `Аттестация главы: ${act.scorePct} % · нужно 80 %`)), h("td", { class: "mono" }, act.scorePct >= 80 ? "ЗАЧЁТ" : "—")))),
        h("div", { class: "act-code" }, h("div", { class: "qr", "aria-hidden": "true" }, "КОД"), h("div", {}, h("small", {}, "Код проверки акта"), h("p", { class: "mono code" }, act.code), h("small", {}, "Преподаватель вводит код в кабинете.")))),
      h("div", {}, h("h2", {}, "Устная защита · вопросы по варианту"),
        h("ol", { class: "oral" }, act.oral.questions.map((q) => h("li", {}, h("p", {}, q), h("p", { class: "boxes" }, h("span", { class: "box" }, act.oral.ok === true ? icon("check") : null), "зачтено", h("span", { class: "box" }), "не зачтено")))))),
    h("footer", { class: "act-foot" },
      h("div", {}, h("p", {}, h("strong", {}, `Защита: ${act.oral.ok === true ? "зачтено" : act.oral.ok === false ? "не зачтено" : "зачтено / не зачтено"}`)), h("p", { class: "small" }, "Комментарий преподавателя: ", act.oral.comment ?? "______________________________")),
      h("table", { class: "gost" }, h("tbody", {},
        h("tr", {}, h("td", {}, "Разраб."), h("td", {}, `${act.student.last} ${act.student.first[0] ?? ""}.`), h("td", {}, fmtDate(act.date)), h("td", { rowspan: 2, class: "gost-title" }, h("strong", { class: "mono" }, num), h("br"), `Акт выполненных работ · Глава ${chNo}`)),
        h("tr", {}, h("td", {}, "Пров."), h("td", {}, "преподаватель"), h("td", {}, "")),
        h("tr", {}, h("td", { colspan: 3 }, "Аттестация главы. Устная защита"), h("td", {}, `Петровский колледж · гр. ${act.group}`))))));
  c.root.className = "page act-page";
  c.root.append(paper, h("aside", { class: "act-side no-print" },
    h("a", { class: "back", href: isStaff(c.me) ? "#/t" : "#/profile" }, icon("back"), isStaff(c.me) ? "Кабинет" : "Мои работы"),
    h("p", { class: "caps" }, `Акт · ${state}`),
    h("p", {}, "Покажи акт преподавателю на паре. Он проверит код, задаст вопросы и отметит защиту."),
    btn("Печать A4", { kind: "primary", icon: "print", cls: "wide", onclick: () => window.print() }),
    btn("Сохранить PDF", { icon: "download", cls: "wide", onclick: () => { toast("В окне печати выбери «Сохранить как PDF»."); window.print(); } })));
}

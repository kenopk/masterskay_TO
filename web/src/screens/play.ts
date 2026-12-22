// Прохождение: наряд (train), 07 бесконечный тест, 17 вход в аттестацию по коду, аттестация, 08a/08b итог, 09 акт.
import type { AnswerResult, AttemptView, ChapterDetail, ExamAccepted, LectureRef, RunState } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { announce, badge, btn, h, icon, link, modal, pad3, segments, toast } from "../ui/dom.ts";
import { logo } from "../ui/shell.ts";
import { marquee, posterDigits, creditLine, CUTOUT_CREDITS } from "../ui/poster.ts";
import { fmtDate } from "../core/text.ts";
import { caps, crumbs, errorBox } from "./ctx.ts";
import type { Ctx } from "./ctx.ts";
import { TaskView } from "./task.ts";
import { TYPE_NAMES } from "./engines.ts";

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

// ======================= старт наряда / бесконечного теста =======================
export async function startWoScreen(c: Ctx): Promise<void> {
  const { run } = await c.api.startWorkOrder(c.params.id!);
  location.replace(`#/run/${run.id}`);
}
export async function startEndlessScreen(c: Ctx): Promise<void> {
  const { run } = await c.api.startEndless(c.params.chapterId!);
  location.replace(`#/run/${run.id}`);
}

// ======================= наряд и бесконечный тест =======================
export async function runScreen(c: Ctx): Promise<void> {
  const runId = Number(c.params.id);
  let { run } = await c.api.run(runId);
  const { chapter: ch } = await c.api.chapter(run.chapterId);
  if (run.mode === "exam") { location.replace("#/map"); return; }
  watch(c, runId);
  const endless = run.mode === "endless";
  const found = woOf(ch, run.workOrderId);
  const lecture: LectureRef | null = found?.s.lecture ?? null;
  const context = found ? `наряд ${found.w.no}` : "бесконечный тест";
  document.body.classList.toggle("scene-night", false);

  // --- шапка задания ---
  const taskNo = h("strong", { class: "task-no" });
  const segBox = h("div", { class: "seg-box" });
  const retLbl = h("span", { class: "ret mono" });
  const pctBig = h("span", { class: "big-pct" });
  const pctTxt = h("p", { class: "mono right" });
  const area = h("div", { class: "task-area" });
  const queue = h("ol", { class: "queue", role: "list" });
  const streakEl = h("span", { class: "streak-n" }, "0");
  let streak = 0, best = Number(localStorage.getItem("ksik-best-streak") ?? 0);
  const returned: string[] = [];
  const refresh = (r: RunState) => {
    run = r;
    taskNo.textContent = r.status === "closed" ? "Готово" : `Задание ${Math.min(r.position + 1, r.total)} из ${r.total}`;
    segBox.replaceChildren(runSegs(r));
    retLbl.textContent = r.returns ? `вернётся: ${r.returns}` : "";
    const pct = r.total ? Math.round((100 * r.position) / r.total) : 0;
    pctBig.textContent = `${pct} %`;
    pctTxt.replaceChildren(h("strong", {}, `ВЕРНО ${r.position} ИЗ ${r.total}`), h("br"), `осталось ${r.total - r.position} · вернутся ${r.returns}`);
    queue.replaceChildren(...(returned.length ? returned.map((t) => h("li", { class: "q-item" }, h("p", { class: "mono small" }, icon("returns"), " другой вариант"), h("strong", {}, t))) : [h("li", { class: "muted small" }, "Пока пусто: ошибки возвращаются сюда.")]));
    streakEl.textContent = String(streak);
  };

  if (!endless) {
    c.root.className = "page run";
    c.root.append(h("div", { class: "run-bar" },
      h("div", {}, h("p", { class: "mono caps-line" }, caps(`${"U" + ch.no} · наряд ${found?.w.no ?? ""} «${found?.w.title ?? ""}» · ${found?.w.client ?? ""}`)), taskNo),
      h("div", { class: "run-prog" }, h("p", { class: "mono small" }, "до 100 %", retLbl), segBox),
      link("Сохранить и выйти", `#/chapter/${ch.id}/orders`, { kind: "secondary", icon: "logout" })), area);
  } else {
    c.root.className = "page endless";
    c.root.append(
      h("header", { class: "end-head" },
        h("div", {}, crumbs([["План", "#/map"], [`U${ch.no} · Глава ${ch.no}`, `#/chapter/${ch.id}/orders`], ["Бесконечный тест до 100 %", null]]),
          h("h1", { class: "display-s" }, `Бесконечный тест · глава ${ch.no}`),
          h("p", { class: "muted" }, "Тест идёт, пока все задания не будут верны. Ошибка возвращается в другом варианте.")),
        h("div", { class: "end-score" }, pctTxt, pctBig)),
      segBox,
      h("div", { class: "end-body" },
        h("aside", { class: "end-left" },
          h("p", { class: "caps" }, "Серия"), h("div", { class: "rank" }, streakEl, h("div", {}, h("strong", {}, "верных подряд"), h("span", { class: "best" }, `лучшая серия: ${best}`))), h("hr"),
          h("p", { class: "caps" }, "Очередь возвратов"), queue, h("hr"),
          h("p", { class: "caps" }, "Порядок"), h("p", {}, h("strong", {}, `Перемешан · вариант ${pad3(run.variant)}`)), h("p", { class: "muted small" }, "Оценки здесь нет: это тренировка.")),
        h("div", { class: "end-main" }, area,
          h("div", { class: "end-foot" }, h("span", { class: "caps" }, "В серии смешаны"), h("span", { class: "types" }), link("Сохранить и выйти", `#/chapter/${ch.id}/orders`, { kind: "secondary", icon: "logout" })))));
  }
  refresh(run);

  let view: TaskView | null = null;
  c.onLeave(() => view?.destroy());
  const types = new Set<string>();
  const show = async () => {
    view?.destroy(); view = null;
    let nx: { attempt: AttemptView } | { done: true; run: RunState };
    try { nx = await c.api.next(runId); } catch (e) { area.replaceChildren(errorBox(e)); return; }
    if ("done" in nx) { refresh(nx.run); area.replaceChildren(endless ? roundDone(c, ch, nx.run) : woDone(c, ch, nx.run)); return; }
    const a = nx.attempt;
    types.add(a.task.type);
    const tEl = c.root.querySelector(".end-foot .types");
    tEl?.replaceChildren(...[...types].map((t) => h("span", { class: "tagbox mono" }, `${t} ${TYPE_NAMES[t]?.toLowerCase() ?? ""}`)));
    document.body.classList.toggle("scene-night", !endless && (a.task.engine === "find" || a.task.engine === "label") && !!a.photo);
    view = new TaskView({
      api: c.api, attempt: a, container: area, lecture, context,
      onAnswered: (res: AnswerResult | ExamAccepted) => {
        if ("accepted" in res) return;
        if (res.result === "correct") { streak++; if (streak > best) { best = streak; localStorage.setItem("ksik-best-streak", String(best)); } }
        else { streak = 0; if (res.requeued) returned.push(a.task.title); }
        refresh(res.run);
      },
      onNext: () => void show(),
      nextAttempt: async () => { const n = await c.api.next(runId); return "attempt" in n ? n.attempt : null; },
    });
    area.querySelector<HTMLElement>(".task-title")?.focus?.();
  };
  await show();
}

function woDone(c: Ctx, ch: ChapterDetail, r: RunState): HTMLElement {
  const ws = ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  const i = ws.findIndex((w) => w.id === r.workOrderId);
  const next = ws.slice(i + 1).find((w) => w.status !== "closed") ?? ws.find((w) => w.status !== "closed" && w.id !== r.workOrderId);
  announce("Наряд закрыт");
  void c;
  return h("section", { class: "done-card" },
    h("p", { class: "stamp-big", role: "img", "aria-label": "Наряд закрыт" }, icon("check"), "НАРЯД ЗАКРЫТ"),
    h("h2", {}, "Все задания решены верно — 100 %."),
    h("p", { class: "mono" }, `С первой попытки: ${r.firstTryPct ?? "—"} % · возвратов было: ${r.returns}`),
    h("div", { class: "row" },
      next ? link(`Наряд ${next.no} «${next.title}»`, `#/work-order/${next.id}`, { kind: "primary", iconEnd: "arrow" }) : null,
      link("К нарядам главы", `#/chapter/${ch.id}/orders`, { kind: "secondary", icon: "menu" })),
    !next ? h("p", { class: "muted" }, "Если закрыты все наряды главы — аттестация откроется на паре по коду преподавателя.") : null);
}

function roundDone(c: Ctx, ch: ChapterDetail, r: RunState): HTMLElement {
  return h("section", { class: "done-card" },
    h("p", { class: "stamp-big" }, icon("check"), "РАУНД ЗАКРЫТ НА 100 %"),
    h("p", { class: "mono" }, `Верно ${r.correct} из ${r.total}`),
    h("div", { class: "row" },
      btn("Новый раунд", { kind: "primary", icon: "returns", onclick: async () => { try { const { run } = await c.api.startEndless(ch.id); location.hash = `#/run/${run.id}`; } catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось", "error"); } } }),
      link("К нарядам главы", `#/chapter/${ch.id}/orders`, { kind: "secondary" })));
}

// ======================= 17 вход в аттестацию по коду =======================
const CODE_LEN = 8;
export async function attestationCodeScreen(c: Ctx): Promise<void> {
  const chId = c.query.get("chapter") ?? "ch1";
  const { chapter: ch } = await c.api.chapter(chId);
  const ws = ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  const closed = ws.filter((w) => w.status === "closed").length;
  const cells: HTMLInputElement[] = [];
  const errBox = h("div", { class: "code-err", role: "alert", hidden: true });
  const go = btn("Начать аттестацию", { kind: "primary", icon: "lock", cls: "wide", disabled: true, onclick: () => void join() });
  const val = () => cells.map((x) => x.value).join("");
  const upd = () => {
    const full = val().length === CODE_LEN;
    go.disabled = !full;
    go.querySelector("svg")?.replaceWith(icon(full ? "arrow" : "lock"));
  };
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
      errBox.replaceChildren(icon("cross"), h("div", {}, h("strong", {}, `Код «${code}» не подошёл: ${e instanceof ApiError ? e.message : "нет связи"}`), h("p", {}, "Попроси новый — это не попытка, она не потрачена.")));
      errBox.hidden = false;
    }
  };
  const minutes = 40;
  c.root.className = "page attest";
  c.root.append(
    h("div", { class: "att-left" },
      crumbs([["План", "#/map"], [`U${ch.no}`, `#/chapter/${ch.id}`], [`Глава ${ch.no}`, `#/chapter/${ch.id}/orders`], ["Аттестация", null]]),
      h("h1", { class: "display" }, `Аттестация главы ${ch.no}`),
      h("p", { class: "lead muted" }, `${ch.title} · допуск к главе ${ch.no + 1} от 80 %`),
      ch.attestation.available ? h("span", { class: "badge b-open" }, icon("clock"), `Открыта: ${closed} из ${ws.length} нарядов закрыто`)
        : h("span", { class: "badge b-locked" }, icon("lock"), `Закрыто нарядов: ${closed} из ${ws.length}`),
      h("table", { class: "rules" }, h("tbody", {},
        [["Задания", "до 20 заданий, смешанные типы, твой вариант"], ["Время", `${minutes} минут · таймер виден всегда`], ["Выключено", "ТАКТ, справочник и отклик «верно / неверно»"],
          ["Где", "только на паре в мастерской, по коду преподавателя"], ["Результат", "сразу после «Сдать»: процент и разбор ошибок"], ["Пересдача", "по новому коду, в другом варианте"]]
          .map(([k, v]) => h("tr", {}, h("th", { scope: "row" }, k!), h("td", {}, v!))))),
      h("p", { class: "muted small" }, "Нужно больше времени по медицинским причинам — скажи преподавателю до начала: он включит +50 % в кабинете.")),
    h("section", { class: "code-card", "aria-labelledby": "code-h" },
      h("p", { class: "caps" }, "Код на доске"), h("h2", { id: "code-h" }, "Введи код аттестации"),
      h("p", { class: "muted" }, `Его выводит преподаватель на экран в начале пары. ${CODE_LEN} знаков, буквы и цифры.`),
      h("div", { class: "code-cells", role: "group", "aria-labelledby": "code-h" }, cells.slice(0, 4), h("span", { class: "dash", "aria-hidden": "true" }, "–"), cells.slice(4)),
      h("p", { class: "mono small" }, icon("clock"), " Код действует ограниченное время, один раз для группы."),
      c.api.mode === "demo" ? h("p", { class: "demo-hint" }, "Демо: код ", h("b", { class: "mono" }, "DEMO-0000"), ch.attestation.available ? "" : " (в колледже код примут только после всех нарядов).") : null,
      errBox, go, h("p", { class: "muted small" }, `Кнопка откроется, когда введены все ${CODE_LEN} знаков.`)));
  requestAnimationFrame(() => cells[0]!.focus());
}

// ======================= аттестация (без отклика) =======================
export async function examScreen(c: Ctx): Promise<void> {
  const id = Number(c.params.id);
  const st = await c.api.attestation(id);
  if (st.result) { location.replace(`#/result/${id}`); return; }
  const { chapter: ch } = await c.api.chapter(st.exam.chapterId);
  watch(c, st.exam.runId);
  const timer = h("span", { class: "timer mono", role: "timer", "aria-live": "off" });
  const counter = h("strong", {});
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
  const upd = () => { counter.textContent = `Отвечено ${answered} из ${total}`; };
  upd();
  c.root.className = "page run exam";
  c.root.append(h("div", { class: "run-bar" },
    h("div", {}, h("p", { class: "mono caps-line" }, caps(`Аттестация · глава ${ch.no} · ${ch.title}`)), counter),
    h("p", { class: "mono" }, icon("clock"), " осталось ", timer),
    btn("Сдать", { kind: "primary", icon: "check", onclick: async () => {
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
      area.replaceChildren(h("section", { class: "done-card" }, h("h2", {}, "Все задания отвечены"), h("p", {}, "Нажми «Сдать», чтобы увидеть результат."), btn("Сдать", { kind: "primary", iconEnd: "arrow", onclick: () => void finish() })));
      return;
    }
    view = new TaskView({ api: c.api, attempt: nx.attempt, container: area, lecture: null,
      onAnswered: () => { answered++; upd(); }, onNext: () => void show(), nextAttempt: async () => null });
  };
  await show();
}

// ======================= 08a / 08b итог аттестации =======================
export async function resultScreen(c: Ctx): Promise<void> {
  const id = Number(c.params.id);
  const { exam, result } = await c.api.attestation(id);
  if (!result) { location.replace(`#/exam/${id}`); return; }
  const { chapter: ch } = await c.api.chapter(exam.chapterId);
  const fin = result.finishedAt ?? result.at ?? null;
  const mins = fin ? Math.max(1, Math.round((new Date(fin).getTime() - new Date(exam.startedAt).getTime()) / 60000)) : null;
  const date = fmtDate(fin ?? exam.startedAt);
  const kicker = `АТТЕСТАЦИЯ · ГЛАВА ${ch.no} · ${date}${ch.variant ? ` · ВАРИАНТ ${pad3(ch.variant)}` : ""}`;
  const wrongList = h("ol", { class: "errs", role: "list" }, result.wrong.map((w) => h("li", {}, h("span", { class: "mono" }, `№${w.no}`), h("span", {}, w.lecture?.label ?? "пункт лекции уточняется"))));
  const stat = (k: string, v: string) => h("div", { class: "stat" }, h("dt", { class: "mono" }, k), h("dd", {}, v));
  if (result.passed) {
    c.root.className = "page poster-page result pass";
    c.root.append(
      h("div", { class: "res-text" },
        h("p", { class: "mono" }, kicker),
        h("h1", { class: "display-xl" }, "Допуск получен"),
        h("dl", { class: "stats4" }, stat("РЕЗУЛЬТАТ", `${result.correct} из ${result.total}`), stat("ПОРОГ", `${result.passPct} %`), stat("ВРЕМЯ", mins ? `${mins} мин` : "—"), stat("ОТКРЫТО", `Глава ${ch.no + 1}`)),
        h("p", { class: "lead" }, "Следующий шаг: устная защита акта на паре. Вопросы составлены по твоему варианту."),
        h("div", { class: "row" }, result.actId ? link("Оформить акт", `#/act/${result.actId}`, { kind: "primary", iconEnd: "arrow" }) : null, link("К плану", "#/map", { kind: "secondary", icon: "map" })),
        result.wrong.length ? [h("p", { class: "caps" }, `Разбор ошибок · ${result.wrong.length}`), wrongList] : h("p", { class: "caps" }, "Ошибок нет"),
        creditLine(CUTOUT_CREDITS.m2)),
      posterDigits({ text: `${result.scorePct}%`, img: { src: "public/img/cutout-m2-up.png", alt: "", cls: "cut-m2" }, label: `${result.scorePct} процентов`, cls: "res-digits" }),
      marquee(`ДОПУСК ПОЛУЧЕН · ГЛАВА ${ch.no} · ${caps(ch.title)} · ${result.scorePct} % · `));
  } else {
    const need = Math.ceil((result.passPct / 100) * result.total) - result.correct;
    c.root.className = "page result fail";
    c.root.append(
      h("div", { class: "res-text" },
        h("p", { class: "mono" }, kicker), badge("failed"),
        h("h1", { class: "display" }, "Допуска пока нет"),
        h("p", { class: "lead" }, `Нужно ${result.passPct} %. У тебя ${result.correct} из ${result.total}, это ${result.scorePct} %. Пересдача на паре другим вариантом, по коду преподавателя.`),
        h("dl", { class: "stats4" }, stat("РЕЗУЛЬТАТ", `${result.correct} из ${result.total}`), stat("ПОРОГ", `${result.passPct} %`), stat("НЕ ХВАТИЛО", `${need} ${need === 1 ? "задание" : need < 5 ? "задания" : "заданий"}`), stat("ПЕРЕСДАЧА", "на паре")),
        h("p", { class: "caps" }, "План доработки · повтори пункты лекций"),
        h("ul", { class: "rework", role: "list" }, result.wrong.map((w) => h("li", {}, h("span", { class: "mono" }, `№${w.no}`), h("strong", {}, w.lecture?.label ?? "пункт лекции уточняется"), badge("returns")))),
        h("div", { class: "row" }, link("Начать доработку", `#/endless/${ch.id}`, { kind: "primary", iconEnd: "arrow" }), link("К плану", "#/map", { kind: "secondary", icon: "map" }))),
      h("aside", { class: "res-side" },
        h("div", { class: "takt hint" }, h("div", { class: "takt-h" }, icon("takt"), h("strong", {}, "ТАКТ"), h("span", { class: "mono" }, "разбор")),
          h("p", { class: "mono" }, result.wrong[0]?.lecture ? `Начни с пункта «${result.wrong[0].lecture.label}»: бесконечный тест главы вернёт такие задания в других вариантах.` : "Пройди бесконечный тест главы — он вернёт ошибки в других вариантах.")),
        posterDigits({ text: `${result.scorePct}%`, outline: true, label: `${result.scorePct} процентов`, cls: "res-digits fail" })));
  }
}

// ======================= 09 акт =======================
export async function actScreen(c: Ctx): Promise<void> {
  const { act } = await c.api.act(Number(c.params.id));
  const num = `U1-${pad3(act.variant)}-${act.code.slice(0, 4)}`;
  const state = act.oral.ok === true ? "Защищён" : act.oral.ok === false ? "Не защищён" : "Готов к защите";
  c.title(`Акт № ${num}`);
  const paper = h("article", { class: "act-paper", "aria-label": "Печатная форма акта A4" },
    h("header", { class: "act-top" },
      h("div", { class: "act-brand" }, logo(), h("div", {}, h("strong", {}, "СПб ГБПОУ «Петровский колледж»"), h("span", {}, "Отделение информационных технологий"))),
      h("p", { class: "mono right small" }, "МАСТЕРСКАЯ КСиК · 09.02.01 · ПМ.03", h("br"), h("span", { class: "muted" }, "печатная форма A4 · альбомная"))),
    h("h1", { class: "act-title" }, `Акт выполненных работ № ${num}`),
    h("div", { class: "act-fields" },
      [["ФИО", `${act.student.last} ${act.student.first}${act.student.middle ? " " + act.student.middle : ""}`], ["Группа", act.group], ["Глава", act.chapter], ["Вариант", pad3(act.variant)], ["Дата", fmtDate(act.date)]]
        .map(([k, v]) => h("div", { class: "af" }, h("small", {}, k!), h("span", {}, v!)))),
    h("div", { class: "act-cols" },
      h("div", {},
        h("table", { class: "act-tbl" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Наряд"), h("th", { scope: "col" }, "Название"), h("th", { scope: "col" }, "С 1-й попытки"), h("th", { scope: "col" }, "Статус"))),
          h("tbody", {}, act.workOrders.map((w) => h("tr", {}, h("td", { class: "mono" }, w.no), h("td", {}, w.title), h("td", { class: "mono" }, w.firstTryPct == null ? "—" : `${w.firstTryPct} %`), h("td", { class: "ok mono" }, "ЗАКРЫТ")))),
          h("tfoot", {}, h("tr", {}, h("td", { colspan: 3 }, h("strong", {}, `Аттестация главы: ${act.scorePct} % · допуск от 80 %`)), h("td", { class: "mono" }, act.scorePct >= 80 ? "ДОПУСК" : "—")))),
        h("div", { class: "act-code" }, h("div", { class: "qr", "aria-hidden": "true" }, "КОД"), h("div", {}, h("small", {}, "Код проверки акта"), h("p", { class: "mono code" }, act.code), h("small", {}, "Преподаватель вводит код в кабинете.")))),
      h("div", {}, h("h2", {}, `Устная защита · вопросы по варианту ${pad3(act.variant)}`),
        h("ol", { class: "oral" }, act.oral.questions.map((q) => h("li", {}, h("p", {}, q), h("p", { class: "boxes" }, h("span", { class: "box" }, act.oral.ok === true ? icon("check") : null), "зачтено", h("span", { class: "box" }), "не зачтено")))))),
    h("footer", { class: "act-foot" },
      h("div", {}, h("p", {}, h("strong", {}, `Защита: ${act.oral.ok === true ? "зачтено" : act.oral.ok === false ? "не зачтено" : "зачтено / не зачтено"}`)), h("p", { class: "small" }, "Комментарий преподавателя: ", act.oral.comment ?? "______________________________")),
      h("table", { class: "gost" }, h("tbody", {},
        h("tr", {}, h("td", {}, "Разраб."), h("td", {}, `${act.student.last} ${act.student.first[0] ?? ""}.`), h("td", {}, fmtDate(act.date)), h("td", { rowspan: 2, class: "gost-title" }, h("strong", { class: "mono" }, num), h("br"), `Акт выполненных работ · Глава ${act.chapter.split(" · ")[0] ?? ""}`)),
        h("tr", {}, h("td", {}, "Пров."), h("td", {}, "преподаватель"), h("td", {}, "")),
        h("tr", {}, h("td", { colspan: 3 }, "Аттестация главы. Устная защита"), h("td", {}, `Петровский колледж · ОИТ · гр. ${act.group}`))))));
  c.root.className = "page act-page";
  c.root.append(paper, h("aside", { class: "act-side no-print" },
    h("p", { class: "caps" }, "Акт · глава"), h("span", { class: `badge ${act.oral.ok ? "b-closed" : "b-open"}` }, icon("clock"), state),
    h("p", { class: "lead" }, "Покажи акт преподавателю на паре. Он проверит код, задаст вопросы и отметит защиту."),
    btn("Печать A4", { kind: "primary", icon: "print", cls: "wide", onclick: () => window.print() }),
    btn("Сохранить PDF", { icon: "download", cls: "wide", onclick: () => { toast("В окне печати выбери «Сохранить как PDF»."); window.print(); } }),
    h("p", { class: "caps" }, "Состояния акта"),
    h("ul", { class: "act-states", role: "list" },
      [["Черновик", "появится после аттестации"], ["Готов к защите", "сейчас"], ["Защищён", "отметка преподавателя"], ["Не защищён", "вернуть на доработку"]]
        .map(([k, v]) => h("li", { class: k === state ? "on" : "" }, h("strong", {}, k!), h("span", { class: "muted small" }, k === state ? "сейчас" : v!))))));
}


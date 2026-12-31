// §24: ошибка «Не получилось. Нет задания ch1/wo-1.1/t1» на живом сайте — в localStorage прогресс прежнего банка.
// Проверяем: вход и продолжение без ошибки (перенос по карте или тихий сброс), текст без внутренних id, «Начать заново».
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, STORE_KEY } from "../../web/src/api/mock.ts";
import { DemoServer, TASK_GONE_TEXT, expandStore, reconcileRuns } from "../../web/src/api/mock-server.ts";
import type { Run, Store } from "../../web/src/api/mock-server.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
let bank: DemoBank;
let tmp = "";
before(() => {
  tmp = mkdtempSync(join(tmpdir(), "ksik-gone-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", join(tmp, "live")], { cwd: ROOT, stdio: "pipe" });
  bank = JSON.parse(readFileSync(join(tmp, "live", "bank.demo.json"), "utf8"));
});
after(() => { if (tmp) rmSync(tmp, { recursive: true, force: true }); });

const PW = "Гайка-Шпиль-7";
const ID_RX = /ch\d|wo-|\/t\d|\bt\d+\b|run \d/;
const silence = () => { const w = console.warn; console.warn = () => undefined; return () => { console.warn = w; }; };

function item(taskKey: string, extra: Partial<Run["items"][number]> = {}) {
  return { taskKey, variant: 7, shown: [0], fails: 0, solved: false, firstTry: null, returns: 0, ...extra };
}
function att(id: number, runId: number, userId: number, itemIdx: number, taskKey: string, answered = false) {
  const at = "2026-12-29T10:00:00.000Z";
  return { id, runId, userId, itemIdx, taskKey, instance: 0, variant: 7, isReturn: false, attemptNo: 1, hintLevel: 0, shownAt: at,
    answeredAt: answered ? at : null, response: null, result: answered ? "wrong" : null, errorCode: null, score: 0, actions: [], inspected: [],
    stored: null, mode: "train", draft: null };
}
/** Хранилище «как в браузере до обновления»: студент с прохождениями на заданиях прежних банков. */
async function legacyStore(opts: { mergesApplied: boolean }) {
  const kv = new MemoryKV();
  const api = new MockApi({ bank, kv, seed: false });
  const { user } = await api.register({ group: "53-55", last: "Старов", first: "Пётр", middle: null, login: "starov", password: PW });
  const st = JSON.parse(kv.getItem(STORE_KEY)!) as Store;
  const ch = bank.chapters[0]!;
  const w11 = ch.workOrders.find((w) => w.no === "1.1")!, w12 = ch.workOrders.find((w) => w.no === "1.2")!;
  const at = "2026-12-29T10:00:00.000Z";
  const base = { userId: user.id, chapterId: ch.id, current: null, startedAt: at, closedAt: null, archived: false, round: 0 };
  // 1) 2e1b159 и раньше: работа wo-1.1 (10 работ) с заданием t1 — на 45ff904 его уже не было → «Нет задания ch1/wo-1.1/t1»
  const r1: Run = { ...base, id: 501, mode: "train", workOrderId: "wo-1.1", status: "in_progress", items: [item("ch1/wo-1.1/t1"), item("ch1/wo-1.1/t2")], queue: [0, 1], current: 601 };
  // 2) работа 1.1 (wo-1.9) после слияния, но банк снова обновился: одно задание исчезло совсем (нет и в карте)
  const r2: Run = { ...base, id: 502, mode: "train", workOrderId: w11.id, status: "in_progress", items: [item(w11.tasks[0]!), item("ch1/wo-1.9/zz-gone")], queue: [0, 1], current: 602 };
  // 3) тренировка (endless) по ключам прежнего банка: один переносится картой, другой исчез
  const r3: Run = { ...base, id: 503, mode: "endless", workOrderId: null, status: "in_progress", round: 1, items: [item("ch1/wo-1.1/t1"), item("ch1/wo-1.5/zz-gone")], queue: [0, 1], current: null };
  // 4) закрытая работа 1.2 на прежнем составе (в банке задания нет) — не должна ломать главу, профиль, кабинет
  const r4: Run = { ...base, id: 504, mode: "train", workOrderId: w12.id, status: "closed", closedAt: at, items: [item("ch1/wo-1.10/zz-gone", { solved: true, firstTry: true })], queue: [], current: null };
  st.runs.push(r1, r2, r3, r4);
  st.attempts.push(att(601, 501, user.id, 0, "ch1/wo-1.1/t1") as never, att(602, 502, user.id, 1, "ch1/wo-1.9/zz-gone") as never,
    att(603, 504, user.id, 0, "ch1/wo-1.10/zz-gone", true) as never);
  st.seq = 1000;
  if (opts.mergesApplied) st.merges = [ch.merge!.id]; else delete st.merges;
  kv.setItem(STORE_KEY, JSON.stringify(st));
  return { kv, api, user, ch, w11, w12 };
}

for (const mergesApplied of [false, true]) {
  test(`старый прогресс (${mergesApplied ? "после слияния" : "до слияния, как 45ff904"}): вход и продолжение без ошибки`, async () => {
    const restore = silence();
    try {
      const { kv, user, ch, w11, w12 } = await legacyStore({ mergesApplied });
      const api = new MockApi({ bank, kv, seed: false });   // «перезагрузка страницы»
      await api.logout(); await api.login("starov", PW);
      const { chapters } = await api.chapters();
      assert.ok(chapters.length);
      const { chapter } = await api.chapter(ch.id);
      const cards = chapter.sections.flatMap((s) => s.workOrders);
      assert.equal(cards.find((w) => w.id === w11.id)!.status, "not_started");   // прежнее прохождение — в архиве
      assert.equal(cards.find((w) => w.id === w12.id)!.status, "not_started");
      // «Продолжить» работу 1.1: новое прохождение по текущему банку, задание открывается
      const { run } = await api.startWorkOrder(w11.id);
      assert.ok(![501, 502].includes(run.id));
      assert.equal(run.total, w11.perRun ?? w11.tasks.length);   // §27: выдаётся perRun (100) из базы
      const nx = await api.next(run.id);
      assert.ok(!("done" in nx) && nx.attempt.task.key.startsWith(`${ch.id}/${w11.id}/`));
      const o = await api.openTask(run.id, 2);
      assert.ok("attempt" in o);
      // тренировка — новый раунд без ошибки
      const en = await api.startEndless(ch.id);
      assert.notEqual(en.run.id, 503);
      await api.next(en.run.id);
      // открытая вкладка со старым прохождением: человеческий текст без id + адрес «Начать заново»
      for (const id of [501, 502, 503]) {
        await assert.rejects(api.run(id), (e: unknown) => e instanceof ApiError && e.code === "task_gone" && e.message === TASK_GONE_TEXT
          && !ID_RX.test(e.message) && typeof e.extra.restart === "string" && (e.extra.restart as string).startsWith("#/"));
      }
      await assert.rejects(api.run(502), (e: unknown) => (e as ApiError).extra.restart === `#/work-order/${w11.id}`);
      await assert.rejects(api.run(501), (e: unknown) => (e as ApiError).extra.restart === `#/work-order/${w11.id}`);   // wo-1.1 → wo-1.9 по карте
      await assert.rejects(api.run(503), (e: unknown) => (e as ApiError).extra.restart === `#/endless/${ch.id}`);
      // профиль и кабинет не падают; в истории карточки — строка без id
      await api.myProfile();
      const st = expandStore(JSON.parse(kv.getItem(STORE_KEY)!));
      for (const id of [501, 502, 503, 504]) assert.ok(st.runs.find((r) => r.id === id)!.archived, `run ${id}`);
      assert.equal(st.attempts.filter((a) => [601, 602, 603].includes(a.id)).length, 3);   // ничего не удалено
      const texts = st.history.filter((h) => h.userId === user.id && (h.action === "task_gone" || h.action === "wo_merge")).map((h) => h.text ?? "");
      assert.ok(texts.length >= 1);
    } finally { restore(); }
  });
}

test("перенос по карте: живое прохождение тренировки с перенесённым ключом продолжается, не сбрасывается", async () => {
  const restore = silence();
  try {
    const { kv, user, ch } = await legacyStore({ mergesApplied: true });
    const st = JSON.parse(kv.getItem(STORE_KEY)!) as Store;
    const key = Object.keys(ch.merge!.tasks).find((k) => (bank.tasks[ch.merge!.tasks[k]!]?.instances.length ?? 0) > 0)!;
    const r: Run = { id: 777, userId: user.id, mode: "endless", chapterId: ch.id, workOrderId: null, status: "in_progress", round: 1,
      items: [item(key, { shown: [] })], queue: [0], current: null, startedAt: "2026-12-29T10:00:00.000Z", closedAt: null, archived: false };
    st.runs = st.runs.filter((x) => x.mode !== "endless").concat(r);
    kv.setItem(STORE_KEY, JSON.stringify(st));
    const api = new MockApi({ bank, kv, seed: false });
    const nx = await api.next(777);
    assert.ok(!("done" in nx));
    assert.equal(nx.attempt.task.key, ch.merge!.tasks[key]);   // задание найдено по карте переноса (на новом месте)
    const left = expandStore(JSON.parse(kv.getItem(STORE_KEY)!)).runs.find((x) => x.id === 777)!;
    assert.ok(!left.archived);
    assert.equal(left.items[0]!.taskKey, key);                 // в хранилище ключ не переписан
  } finally { restore(); }
});

test("если задание всё же исчезло во время запроса — task_gone без id, прохождение в архив, «Начать заново» создаёт новое", async () => {
  const restore = silence();
  try {
    const { kv, user, w11 } = await legacyStore({ mergesApplied: true });
    const st = expandStore(JSON.parse(kv.getItem(STORE_KEY)!));
    st.runs = []; st.attempts = [];   // только новое прохождение работы 1.1
    st.session = user.id;
    const srv = new DemoServer(st, bank);
    const { run } = await srv.startWorkOrder(w11.id);
    await srv.next(run.id);   // выдано первое задание (попытка без ответа)
    // банк «обновился» под ногами (без reconcileRuns): задание прохождения исчезло
    const r = st.runs.find((x) => x.id === run.id)!;
    r.items[0]!.taskKey = "ch1/wo-1.9/zz-vanished";
    st.attempts.filter((a) => a.runId === r.id).forEach((a) => (a.taskKey = "ch1/wo-1.9/zz-vanished"));
    await assert.rejects(srv.startWorkOrder(w11.id), (e: unknown) => e instanceof ApiError && e.code === "task_gone" && !ID_RX.test(e.message)
      && e.extra.restart === `#/work-order/${w11.id}`);
    assert.ok(r.archived);
    const again = await srv.startWorkOrder(w11.id);   // кнопка «Начать заново» ведёт сюда же
    assert.notEqual(again.run.id, run.id);
    assert.equal(reconcileRuns(st, bank), 0);         // остальное хранилище согласовано
  } finally { restore(); }
});

test("аттестация в процессе: исчезнувшие задания убираются из прохождения, попытки отвязываются (не удаляются)", () => {
  const restore = silence();
  try {
    const keys = bank.chapters[0]!.attestation!.tasks.slice(0, 3);
    const st = { runs: [{ id: 1, userId: 5, mode: "exam", chapterId: "ch1", workOrderId: null, status: "in_progress", items: [item(keys[0]!), item("ch1/attestation/zz-gone"), item(keys[1]!)],
      queue: [0, 1, 2], current: 12, startedAt: "x", closedAt: null, archived: false, round: 0 }],
      attempts: [att(11, 1, 5, 0, keys[0]!), att(12, 1, 5, 1, "ch1/attestation/zz-gone"), att(13, 1, 5, 2, keys[1]!)], history: [], audit: [] } as unknown as Store;
    assert.equal(reconcileRuns(st, bank), 1);
    const r = st.runs[0]!;
    assert.deepEqual(r.items.map((i) => i.taskKey), [keys[0], keys[1]]);
    assert.deepEqual(r.queue, [0, 1]);
    assert.equal(r.current, null);
    assert.deepEqual(st.attempts.map((a) => [a.id, a.runId, a.itemIdx]), [[11, 1, 0], [12, -1, 1], [13, 1, 1]]);
    assert.ok(!r.archived);
  } finally { restore(); }
});

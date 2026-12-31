// Правки 29.12 в демо (MockApi — зеркало сервера): распиновка (скрепка и «расставь»), закрытие работы на 80 % и
// «Открыть снова» преподавателем с журналом, свой порядок вариантов у студента, совпадения неверных ответов.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, DEMO_TEACHER } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { AnswerResult, AttemptView, PayloadPinout, TaskBundle } from "../../web/src/api/types.ts";
import { solve } from "../../web/src/core/solve.ts";
import { instanceOf, trackedKv, wholeWork } from "./instance.ts";
import { samePayload, shufflePayload } from "../../web/src/core/shuffle.ts";

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = wholeWork(JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8")));   // §27: механика — на всей базе работы
  rmSync(out, { recursive: true, force: true });   // 30.12 (раунд безопасности): не оставлять 220 МБ в /tmp
});
const fresh = (seed = false) => new MockApi({ bank, kv: trackedKv(), seed });   // правка 31.12: экземпляр попытки — из хранилища (instance.ts)
const isErr = (code: string) => (e: unknown) => e instanceof ApiError && e.code === code;
const reg = (api: MockApi, login: string, group = "52-55") => api.register({ group, last: login.replace(/[^A-Za-z]/g, "") || "Тестов", first: "Тест", middle: null, login, password: "Гайка-Шпиль-7" });
function inst(a: AttemptView): number {
  return instanceOf(bank.tasks[a.task.key]!, a, false);
}
function respond(a: AttemptView, ok: boolean) {
  const i = inst(a);
  const t = bank.tasks[a.task.key]!.instances[i]!;
  const pz = Object.fromEntries((t.photos ?? []).map((p) => [p, bank.zones[p] ?? []]));
  return solve(a.task.engine, a.payload as Record<string, any>, bank.answers[a.task.key]![i]!, ok, t.photo ? bank.zones[t.photo] ?? [] : [], pz);
}
async function playAll(api: MockApi, runId: number) {
  for (let g = 0; g < 600; g++) {
    const nx = await api.next(runId);
    if ("done" in nx) return nx.run;
    const { response, inspect, locate } = respond(nx.attempt, true);
    for (const p of inspect) await api.inspect(nx.attempt.id, p);
    for (const q of locate ?? []) await api.locate(nx.attempt.id, q.x, q.y);
    await api.answer(nx.attempt.id, response as never, []);
  }
  throw new Error("работа не закрылась");
}
const pinTask = (mode: "short" | "assign") => {
  const key = Object.keys(bank.tasks).find((k) => bank.tasks[k]!.engine === "pinout" && (bank.tasks[k]!.instances[0]!.payload as unknown as PayloadPinout).mode === mode && k.includes("/wo-"))!;
  const wo = bank.chapters[0]!.workOrders.find((w) => w.tasks.includes(key))!;
  return { key, wo, no: wo.tasks.indexOf(key) + 1 };
};

test("§16 демо: скрепка — PS_ON# + COM запускает БП, КЗ и «ничего» по данным; сигналов в payload нет", async () => {
  const api = fresh();
  await reg(api, "pinshort");
  const { wo, no } = pinTask("short");
  const { run } = await api.startWorkOrder(wo.id);
  let b = (await api.openTask(run.id, no)) as TaskBundle;
  const p = b.attempt.payload as PayloadPinout;
  assert.equal(p.mode, "short");
  assert.ok(!JSON.stringify(p).includes("PS_ON") && !JSON.stringify(p).includes("signal"));
  assert.ok(p.source.title);
  const ans = bank.answers[b.attempt.task.key]![inst(b.attempt)]!;
  const pin = (kind: string) => Number(Object.entries(ans.signals as Record<string, string>).find(([, s]) => ans.kinds[s] === kind)![0]);
  let r = (await api.answer(b.attempt.id, { pins: [pin("power"), pin("ground")] }, [])) as AnswerResult;
  assert.equal(r.result, "wrong");
  assert.equal(r.feedback.pinout?.result, "short");
  assert.match(r.feedback.text, /замыкани/i);
  b = (await api.openTask(run.id, no)) as TaskBundle;
  r = (await api.answer(b.attempt.id, { pins: [pin("pson"), pin("ground")] }, [])) as AnswerResult;
  assert.equal(r.result, "correct");
  assert.equal(r.feedback.pinout?.result, "start");
  assert.match(r.feedback.text, /запустил/i);
});

test("§16 демо: расставь — эквиваленты (любой COM), «неверно N из M» без номеров, ряд ошибки со 2-й ступени", async () => {
  const api = fresh();
  await reg(api, "pinassign");
  const { wo, no } = pinTask("assign");
  const { run } = await api.startWorkOrder(wo.id);
  let b = (await api.openTask(run.id, no)) as TaskBundle;
  const key = bank.answers[b.attempt.task.key]![inst(b.attempt)]!;
  const acc = key.accept as Record<string, string[]>;
  const nos = Object.keys(acc);
  const right = Object.fromEntries(nos.map((n) => [n, acc[n]![0]!]));
  const bad = { ...right, [nos[0]!]: (b.attempt.payload as PayloadPinout).labels!.find((l) => !acc[nos[0]!]!.includes(l.id))!.id };
  let r = (await api.answer(b.attempt.id, { assign: bad }, [])) as AnswerResult;
  assert.equal(r.result, "partial");
  assert.equal(r.feedback.pinout?.right, nos.length - 1);
  assert.equal(r.feedback.pinout?.row, undefined);
  assert.match(r.feedback.text, /Неверно 1 из/);
  b = (await api.openTask(run.id, no)) as TaskBundle;
  r = (await api.answer(b.attempt.id, { assign: bad }, [])) as AnswerResult;
  assert.equal(r.feedback.pinout?.row, key.pinRows[nos[0]!]);
  assert.ok(!("wrong" in (r.feedback.pinout ?? {})));
  b = (await api.openTask(run.id, no)) as TaskBundle;
  r = (await api.answer(b.attempt.id, { assign: right }, [])) as AnswerResult;
  assert.equal(r.result, "correct");
});

test("§17 демо: ≥ 80 % с первой попытки — работа закрыта; открыть снова может только преподаватель; журнал", async () => {
  const api = fresh(true);
  await reg(api, "strong");
  // правка 30.12: в главе 1 две работы — берём самую короткую
  const wo = bank.chapters[0]!.workOrders.filter((w) => w.tasks.length).sort((x, y) => x.tasks.length - y.tasks.length)[0]!;
  const { run } = await api.startWorkOrder(wo.id);
  const closed = await playAll(api, run.id);
  assert.equal(closed.status, "closed");
  let card = (await api.chapter("ch1")).chapter.sections.flatMap((s) => s.workOrders).find((w) => w.id === wo.id)!;
  assert.equal(card.lock?.locked, true);
  assert.equal(card.retake?.available, false);
  await assert.rejects(api.retakeWorkOrder(wo.id), isErr("locked_by_score"));
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const tab = await api.tGroupTable("all", { chapter: "ch1" });
  const row = tab.rows.find((x) => x.student.login === "strong")!;
  assert.equal(row.cells[wo.id]!.lock?.locked, true);
  const r = await api.tReopen(wo.id, { ids: [row.student.id], reason: "пересдача" });
  assert.deepEqual([r.reopened, r.skipped], [1, 0]);
  assert.equal((await api.tReopen(wo.id, { ids: [row.student.id] })).skipped, 1);
  const log = await api.tReopenLog("all", "ch1");
  assert.equal(log.rows[0]!.student.id, row.student.id);
  assert.ok(log.rows[0]!.by);
  assert.equal(log.rows[0]!.reason, "пересдача");
  await api.logout();
  await api.login("strong", "Гайка-Шпиль-7");
  card = (await api.chapter("ch1")).chapter.sections.flatMap((s) => s.workOrders).find((w) => w.id === wo.id)!;
  assert.equal(card.lock?.locked, false);
  assert.equal(card.lock?.reopens, 1);
  assert.equal(card.status, "not_started");                      // прежнее прохождение — в архиве
  const again = await api.startWorkOrder(wo.id);
  assert.equal(again.run.status, "in_progress");
  assert.notEqual(again.run.variant, closed.variant);           // другой вариант
});

test("§17 демо: свой порядок вариантов у студента; одинаковые неверные ответы в группе → «Совпадения»", async () => {
  const opts = Array.from({ length: 6 }, (_, i) => ({ id: `o${i}`, text: `${i}` }));
  const a = shufflePayload("choice", { options: opts }, 1, "k", 0).options, b = shufflePayload("choice", { options: opts }, 2, "k", 0).options;
  assert.notDeepEqual(a.map((o: { id: string }) => o.id), b.map((o: { id: string }) => o.id));
  assert.ok(samePayload({ options: a }, { options: b }));
  assert.deepEqual(shufflePayload("choice", { options: opts, photos: ["x"] }, 2, "k", 0).options, opts);
  const api = fresh(true);
  // задание без фото: экземпляр — по варианту; преподаватель ставит троим один вариант → один и тот же экземпляр
  const key = bank.chapters[0]!.merge?.tasks["ch1/wo-1.2/t5"] ?? "ch1/wo-1.2/t5";   // правка 30.12: место задания после слияния работ
  const wo = bank.chapters[0]!.workOrders.find((w) => w.tasks.includes(key))!;
  const no = wo.tasks.indexOf(key) + 1;
  const ppl = [["sov1", "52-55"], ["sov2", "52-55"], ["sov3", "53-55"]] as const;
  const ids: number[] = [];
  for (const [login, group] of ppl) { ids.push((await reg(api, login, group)).user.id); await api.logout(); }
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  for (const id of ids) await api.tSetVariant(id, "ch1", 7);
  await api.logout();
  for (const [login] of ppl) {
    await api.login(login, "Гайка-Шпиль-7");
    const { run } = await api.startWorkOrder(wo.id);
    const bdl = (await api.openTask(run.id, no)) as TaskBundle;
    // один и тот же неверный вариант (по id: у каждого студента свой порядок вариантов на экране)
    const correct = bank.answers[key]![inst(bdl.attempt)]!.correct as string[];
    const wrong = (bdl.attempt.payload as { options: { id: string }[] }).options.map((o) => o.id).filter((x) => !correct.includes(x)).sort()[0]!;
    const r = (await api.answer(bdl.attempt.id, { selected: [wrong] }, [])) as AnswerResult;
    assert.notEqual(r.result, "correct");
    await api.logout();
  }
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const rows = (await api.tCoincidences("all", "ch1")).rows.filter((x) => x.taskKey === key && x.students.some((y) => y.login.startsWith("sov")));
  assert.equal(rows.length, 1);
  assert.deepEqual(rows[0]!.students.map((x) => x.login).sort(), ["sov1", "sov2"]);
  assert.equal(rows[0]!.group, "52-55");
});

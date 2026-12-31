// Правка 30.12 в демо (MockApi — зеркало сервера): обязательные вопросы (зачёт только когда все с первой попытки, в 80 %
// не входят, без «совпадений») и корзина «Удалённые студенты» (мягкое удаление, восстановление, удалить навсегда).
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, DEMO_TEACHER } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { AttemptView, RunState } from "../../web/src/api/types.ts";
import { solve } from "../../web/src/core/solve.ts";
import { instanceOf, trackedKv, wholeWork } from "./instance.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = wholeWork(JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8")));   // §27: задания — по месту в работе
  rmSync(out, { recursive: true, force: true });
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
/** Проходит работу; wrongOnce — ключи заданий, где первая попытка неверная (вариант с наименьшим id — у всех одинаковый). */
async function play(api: MockApi, runId: number, wrongOnce: Set<string> = new Set()): Promise<RunState> {
  const done = new Set<string>();
  for (let g = 0; g < 800; g++) {
    const nx = await api.next(runId);
    if ("done" in nx) return nx.run;
    const a = nx.attempt;
    if (wrongOnce.has(a.task.key) && !done.has(a.task.key)) {
      done.add(a.task.key);
      const key = bank.answers[a.task.key]![inst(a)]!;
      const bad = (a.payload as { options: { id: string }[] }).options.map((o) => o.id).filter((x) => !(key.correct as string[]).includes(x)).sort()[0]!;
      await api.answer(a.id, { selected: [bad] } as never, []);
      continue;
    }
    const { response, inspect, locate } = respond(a, true);
    for (const p of inspect) await api.inspect(a.id, p);
    for (const q of locate ?? []) await api.locate(a.id, q.x, q.y);
    await api.answer(a.id, response as never, []);
  }
  throw new Error("работа не закрылась");
}
const woCard = async (api: MockApi, id: string) => (await api.chapter("ch1")).chapter.sections.flatMap((s) => s.workOrders).find((w) => w.id === id)!;
const mandWo = () => bank.chapters[0]!.workOrders.find((w) => (w.mandatory?.length ?? 0) > 0 && w.tasks.length <= 60) ?? bank.chapters[0]!.workOrders.find((w) => w.mandatory?.length)!;

test("правка 30.12 демо: обязательные — в банке у всех один экземпляр, в задании метка и свой порядок вариантов", async () => {
  const wo = mandWo();
  assert.ok(wo, "в банке есть работа с обязательными");
  const key = wo.mandatory![0]!;
  assert.equal(bank.tasks[key]!.mandatory, true);
  assert.deepEqual([...new Set(bank.tasks[key]!.variantMap)], [0]);
  const no = wo.tasks.indexOf(key) + 1;
  const orders = new Set<string>();
  const api = fresh();   // одно хранилище: у студентов разные id (порядок вариантов — от id студента)
  for (const lg of ["mand.a", "mand.b", "mand.c"]) {
    await api.logout();
    await reg(api, lg);
    const { run } = await api.startWorkOrder(wo.id);
    const b = await api.openTask(run.id, no);
    assert.ok("attempt" in b);
    assert.equal(b.attempt.task.mandatory, true);
    assert.equal(b.attempt.task.block, "Обязательные вопросы");
    assert.equal(b.attempt.photo, null);
    assert.equal(inst(b.attempt), 0);
    orders.add((b.attempt.payload as { options: { id: string }[] }).options.map((o) => o.id).join(","));
    const slot = b.run.slots!.find((s) => s.no === no)!;
    assert.equal(slot.mandatory, true);
  }
  assert.ok(orders.size > 1, "порядок вариантов у студентов разный");
});

test("правка 30.12 демо: ошибка в обязательном — работа не зачтена (≥ 80 % по обычным), заново без ошибок — зачтена", async () => {
  const wo = mandWo();
  const api = fresh();
  await reg(api, "mand.fail");
  const m0 = wo.mandatory![0]!;
  const { run } = await api.startWorkOrder(wo.id);
  const st = await play(api, run.id, new Set([m0]));
  assert.equal(st.status, "closed");
  assert.equal(st.firstTryPct, 100, "обязательные в % не входят");
  assert.deepEqual(st.mandatory!.failed, [wo.tasks.indexOf(m0) + 1]);
  assert.equal(st.mandatory!.total, wo.mandatory!.length);
  let card = await woCard(api, wo.id);
  assert.equal(card.lock?.locked, false);
  assert.equal(card.lock?.needMandatory, true);
  assert.equal(card.mandatoryCount, wo.mandatory!.length);
  assert.equal(card.retake?.available, true);
  const again = (await api.retakeWorkOrder(wo.id)).run;
  const st2 = await play(api, again.id);
  assert.deepEqual(st2.mandatory!.failed, []);
  card = await woCard(api, wo.id);
  assert.equal(card.lock?.locked, true);
  await assert.rejects(api.retakeWorkOrder(wo.id), isErr("locked_by_score"));
});

test("правка 30.12 демо: одинаковые ошибки в обязательном — не «совпадения»; ячейка кабинета «обяз.»", async () => {
  const wo = mandWo();
  const api = fresh(true);
  const m0 = wo.mandatory![0]!;
  for (const lg of ["same.a", "same.b"]) {
    await reg(api, lg);
    const { run } = await api.startWorkOrder(wo.id);
    await play(api, run.id, new Set([m0]));
    await api.logout();
  }
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const co = await api.tCoincidences("all", "ch1");
  assert.ok(co.rows.every((r) => r.taskKey !== m0), "обязательный не в «Совпадениях»");
  const tab = await api.tGroupTable("all", { chapter: "ch1" });
  const row = tab.rows.find((r) => r.student.login === "same.a")!;
  const cell = row.cells[wo.id]!;
  assert.equal(cell.lock?.needMandatory, true);
  assert.equal(cell.lock?.mandatory?.total, wo.mandatory!.length);
  assert.equal(cell.lock?.mandatory?.firstOk, wo.mandatory!.length - 1);
});

test("правка 30.12 демо: корзина — удалить, не войти, не видно в таблице, восстановить с прогрессом, удалить навсегда", async () => {
  const api = fresh(true);
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const seeded = await api.tDeletedStudents("all");
  assert.equal(seeded.rows.length, 1, "в демо один профиль уже в корзине");
  assert.equal((seeded.keepDays), 180);
  assert.equal(seeded.autoPurge, false);
  const tab0 = await api.tGroupTable("all", { chapter: "ch1" });
  assert.ok(!tab0.rows.some((r) => r.student.id === seeded.rows[0]!.id));
  const victim = tab0.rows.find((r) => Object.values(r.cells).some((c) => c.status === "closed"))!;
  const before = await api.tStudent(victim.student.id, { chapter: "ch1" });
  const r = await api.tDeleteStudents([victim.student.id]);
  assert.deepEqual([r.deleted, r.trash], [1, true]);
  const trash = await api.tDeletedStudents("all");
  assert.equal(trash.rows.length, 2);
  const row = trash.rows.find((x) => x.id === victim.student.id)!;
  assert.ok(row.deletedBy && row.deletedAt && row.purgeAt > row.deletedAt);
  assert.ok(row.closed >= 1);
  assert.ok(!(await api.tGroupTable("all", { chapter: "ch1" })).rows.some((x) => x.student.id === victim.student.id));
  await assert.rejects(api.tStudent(victim.student.id, { chapter: "ch1" }), isErr("not_found"));
  // восстановить можно только из корзины; навсегда — только со словом
  await assert.rejects(api.tRestoreStudents([tab0.rows.find((x) => x.student.id !== victim.student.id)!.student.id]), isErr("forbidden"));
  assert.equal((await api.tRestoreStudents([victim.student.id])).restored, 1);
  const after = await api.tStudent(victim.student.id, { chapter: "ch1" });
  assert.deepEqual(after.workOrders, before.workOrders, "прогресс тот же");
  await assert.rejects(api.tPurgeStudents([seeded.rows[0]!.id], "да"), isErr("bad_request"));
  assert.equal((await api.tPurgeStudents([seeded.rows[0]!.id], "удалить")).purged, 1);
  assert.equal((await api.tDeletedStudents("all")).rows.length, 0);
});

test("правка 30.12 демо: удалённый студент не входит; логин держит удалённый профиль — подсказка про восстановление", async () => {
  const api = fresh(true);
  await reg(api, "gone.s");
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const id = (await api.tGroupTable("all", { chapter: "ch1" })).rows.find((r) => r.student.login === "gone.s")!.student.id;
  await api.tDeleteStudents([id]);
  await api.logout();
  await assert.rejects(api.login("gone.s", "Гайка-Шпиль-7"), isErr("deleted"));
  await assert.rejects(reg(api, "gone.s"), (e: unknown) => e instanceof ApiError && e.code === "conflict" && /восстановить/.test(e.message));
});

test("правка 30.12: подписи в гнезде распиновки не обрезаются «…» — главное до скобок, перенос", async () => {
  const { pinLines } = await import("../../web/src/core/text.ts");
  assert.deepEqual(pinLines("COM (земля)").lines, ["COM"]);
  assert.deepEqual(pinLines("+3,3 В").lines, ["+3,3 В"]);
  assert.deepEqual(pinLines("CARD_PWR_STABLE (S1)").lines, ["CARD_PWR_", "STABLE"]);
  assert.deepEqual(pinLines("Head Phone Detection (вставлены наушники)").lines, ["Head Phone", "Detection"]);
  assert.deepEqual(pinLines("не используется (Reserved)").lines, ["не исп."]);
  assert.deepEqual(pinLines("P11: раскрутка по очереди / индикатор активности").lines, ["P11"]);
  for (const t of ["SSTX− (передача USB 3)", "+12 В или регулируемое (питание)", "PS_ON# (включение БП)", "MIC Detection (вставлен микрофон)"]) {
    const r = pinLines(t);
    assert.ok(r.lines.length <= 3 && r.lines.every((l) => !l.includes("…")), t);
    assert.ok(r.lines.every((l) => l.length <= (r.size === 9 ? 13 : r.size === 10 ? 11 : 10)), `${t}: ${r.lines.join("|")} @${r.size}`);
  }
});

// Правка заказчика 31.12.2026 (CONTRACT §27): за прохождение выдаётся perRun заданий из базы (по умолчанию 100).
// core/pick.ts = server/pick.py (общие случаи tests/fixtures/pick-cases.json) и демо (MockServer.runKeys).
// Банк демо: tests/fixtures/content с bank.json → tasksPerRun = 1 (в wo-1.3 два задания find — выдаётся одно).
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, STORE_KEY } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import type { AttemptView, RunState } from "../../web/src/api/types.ts";
import { pickTasks, pickSummary, type PickMeta } from "../../web/src/core/pick.ts";
import { solve } from "../../web/src/core/solve.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
type Case = { title: string; keys: string[]; meta: Record<string, PickMeta>; n: number; seed: string; seen: string[]; stale: string[]; expect: string[] };
const CASES: Case[] = JSON.parse(readFileSync(join(ROOT, "tests/fixtures/pick-cases.json"), "utf8"));

let tmp = "", bankAll: DemoBank, bankOne: DemoBank;
before(() => {
  tmp = mkdtempSync(join(tmpdir(), "ksik-pick-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--content", "tests/fixtures/content", "--out", join(tmp, "all")], { cwd: ROOT, stdio: "pipe" });
  cpSync(join(ROOT, "tests/fixtures/content"), join(tmp, "c"), { recursive: true });
  const bj = JSON.parse(readFileSync(join(tmp, "c", "bank.json"), "utf8"));
  writeFileSync(join(tmp, "c", "bank.json"), JSON.stringify({ ...bj, tasksPerRun: 1 }));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--content", join(tmp, "c"), "--out", join(tmp, "one")], { cwd: ROOT, stdio: "pipe" });
  bankAll = JSON.parse(readFileSync(join(tmp, "all", "bank.demo.json"), "utf8"));
  bankOne = JSON.parse(readFileSync(join(tmp, "one", "bank.demo.json"), "utf8"));
});
after(() => { if (tmp) rmSync(tmp, { recursive: true, force: true }); });

test("§27 core/pick.ts = server/pick.py: общие случаи", async () => {
  for (const c of CASES) {
    const out = await pickTasks({ keys: c.keys, meta: (k) => c.meta[k]!, n: c.n, seed: c.seed, seen: new Set(c.seen), stale: new Set(c.stale) });
    assert.deepEqual(out, c.expect, c.title);
  }
  const big = CASES.find((c) => c.title.startsWith("340"))!;
  const s = pickSummary(big.expect, (k) => big.meta[k]!);
  assert.equal(s.total, 100);
  assert.ok(s.interactivePct >= 70, `интерактивных ${s.interactivePct} %`);
});

function inst(bank: DemoBank, a: AttemptView): number {
  const t = bank.tasks[a.task.key]!;
  return t.instances.findIndex((x) => samePayload(x.payload, a.payload) && (x.photo ?? null) === (a.photo?.id ?? null));
}
async function play(api: MockApi, bank: DemoBank, runId: number, wrongFirst = false): Promise<RunState | null> {
  let wrong = wrongFirst;
  for (let g = 0; g < 50; g++) {
    const nx = await api.next(runId);
    if ("done" in nx) return nx.run;
    const a = nx.attempt;
    if (wrong) {
      wrong = false;
      const r = await api.answer(a.id, { marks: [{ x: 0.001, y: 0.999 }] } as never, []);
      assert.equal((r as { result: string }).result, "wrong");
      continue;
    }
    const i = inst(bank, a);
    const t = bank.tasks[a.task.key]!.instances[i]!;
    const { response } = solve(a.task.engine, a.payload as Record<string, any>, bank.answers[a.task.key]![i]!, true, t.photo ? bank.zones[t.photo] ?? [] : [], {});
    await api.answer(a.id, response as never, []);
  }
  return null;
}
const card = async (api: MockApi, id: string) => (await api.chapter("ch1")).chapter.sections.flatMap((s) => s.workOrders).find((w) => w.id === id)!;
const runKeys = (kv: MemoryKV, runId: number): string[] => {
  const st = JSON.parse(kv.getItem(STORE_KEY)!);
  const r = (st.runs as { id: number; items: { taskKey?: string; t?: string }[] }[]).find((x) => x.id === runId)!;
  return r.items.map((i) => i.taskKey ?? i.t ?? "");
};

test("§27 демо: выдаётся perRun заданий, «Пройти заново» — сначала невиденные", async () => {
  const kv = new MemoryKV();
  const api = new MockApi({ bank: bankOne, kv, seed: false });
  await api.register({ group: "52-55", last: "Выборов", first: "Тест", middle: null, login: "pick.s", password: "Гайка-Шпиль-7" });
  let c = await card(api, "wo-1.3");
  assert.deepEqual([c.taskCount, c.bankCount, c.total], [1, 2, 1]);
  const { run } = await api.startWorkOrder("wo-1.3");
  assert.equal(run.slots!.length, 1);
  const st = await play(api, bankOne, run.id, true);
  assert.equal(st?.status, "closed");
  assert.equal(st?.firstTryPct, 0, "80 % считается от выданных");
  c = await card(api, "wo-1.3");
  assert.equal(c.retake!.available, true);
  const prof = await api.myProfile();
  const pw = prof.profile.chapters.flatMap((x) => x.workOrders).find((w) => w.id === "wo-1.3")!;
  assert.deepEqual([pw.total, pw.tasks.map((t) => t.no)], [1, [1]]);
  const first = runKeys(kv, run.id);
  const { run: run2 } = await api.retakeWorkOrder("wo-1.3");
  const second = runKeys(kv, run2.id);
  assert.equal(second.length, 1);
  assert.notDeepEqual(second, first, "второе прохождение — другое (невиденное) задание");
});

test("§27 демо: прежнее прохождение на всю базу — не начатое заменяется, начатое доводится как есть", async () => {
  const kv = new MemoryKV();
  const a1 = new MockApi({ bank: bankAll, kv, seed: false });
  await a1.register({ group: "52-55", last: "Старов", first: "Тест", middle: null, login: "legacy.s", password: "Гайка-Шпиль-7" });
  const { run: r1 } = await a1.startWorkOrder("wo-1.3");
  assert.equal(r1.slots!.length, 2);
  const { run: r2 } = await a1.startWorkOrder("wo-1.2");
  assert.equal(r2.slots!.length, 2);
  await play(a1, bankAll, r2.id, false).catch(() => null);   // начато: хотя бы один ответ
  const a2 = new MockApi({ bank: bankOne, kv, seed: false });
  const { run: n1 } = await a2.startWorkOrder("wo-1.3");
  assert.notEqual(n1.id, r1.id);
  assert.equal(n1.slots!.length, 1);
  const st = JSON.parse(kv.getItem(STORE_KEY)!);
  assert.equal(st.runs.find((x: { id: number }) => x.id === r1.id).archived, true, "старое — в архиве, не удалено");
  const c2 = await card(a2, "wo-1.2");
  assert.ok(c2.total === 2 || c2.status === "closed", "начатое прохождение wo-1.2 — как было");
});

// Решение заказчика 01.01.2027 (CONTRACT §29): выдача по корзинам — в 1.1 за прохождение 30 устных, 30 с кристаллами
// процессора и видеокарты, 20 с кристаллами чипа МК, 20 с фото МК. core/pick.ts = server/pick.py (общие случаи
// tests/fixtures/bucket-cases.json) и демо (MockServer.runKeys / offPlan / fitRun) на мини-банке
// tests/fixtures/make_bucket_content.py (wo-1.4: корзины x = 2 (q1, q2, m1) и y = 2 (q3, q4, m2), tasksPerRun = 4).
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, STORE_KEY } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import type { AttemptView } from "../../web/src/api/types.ts";
import { bucketCaps, mixOrder, offBuckets, pickTasks, type BucketInfo, type PickMeta } from "../../web/src/core/pick.ts";
import { solve } from "../../web/src/core/solve.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
type Case = { title: string; kinds: Record<string, string> | null; keys: string[]; meta: Record<string, PickMeta>; n: number; seed: string; buckets: Record<string, number>;
  seen: string[]; stale: string[]; keep: string[]; expect: string[]; mixed: string[]; info: BucketInfo; caps: Record<string, number>;
  off: { what: string; run: string[]; touched: string[]; expect: boolean }[] };
const CASES: Case[] = JSON.parse(readFileSync(join(ROOT, "tests/fixtures/bucket-cases.json"), "utf8"));
const OF: Record<string, string> = { q1: "x", q2: "x", m1: "x", q3: "y", q4: "y", m2: "y" };
const WO = "wo-1.4";

let tmp = "", bank: DemoBank;
before(() => {
  tmp = mkdtempSync(join(tmpdir(), "ksik-bk-"));
  execFileSync("python3", ["-I", "tests/fixtures/make_bucket_content.py", tmp], { cwd: ROOT, stdio: "pipe" });
  execFileSync("python3", ["-I", "tools/build_bank.py", "--content", join(tmp, "content"), "--out", join(tmp, "bank")], { cwd: ROOT, stdio: "pipe" });
  bank = JSON.parse(readFileSync(join(tmp, "bank", "bank.demo.json"), "utf8"));
});
after(() => { if (tmp) rmSync(tmp, { recursive: true, force: true }); });

test("§29 core/pick.ts = server/pick.py: выдача по корзинам, нехватка, перевод, «не по корзинам»", async () => {
  for (const c of CASES) {
    const meta = (k: string) => c.meta[k]!;
    const info: Partial<BucketInfo> = {};
    const out = await pickTasks({ keys: c.keys, meta, n: c.n, seed: c.seed, seen: new Set(c.seen), stale: new Set(c.stale),
      keep: c.keep.length ? c.keep : undefined, buckets: c.buckets, info, kinds: c.kinds });
    assert.deepEqual(out, c.expect, c.title);
    assert.deepEqual(info, c.info, c.title);
    assert.deepEqual(await mixOrder(out, meta, c.seed, c.keep), c.mixed, c.title);
    assert.deepEqual(bucketCaps(c.keys, meta, c.n, c.buckets), c.caps, c.title);
    for (const o of c.off) assert.equal(offBuckets(o.run, c.keys, meta, c.n, c.buckets, new Set(o.touched)), o.expect, `${c.title}: ${o.what}`);
  }
  const base = CASES[0]!;
  const cnt: Record<string, number> = {};
  for (const k of base.expect) { const b = base.meta[k]!.bucket!; cnt[b] = (cnt[b] ?? 0) + 1; }
  assert.deepEqual(cnt, { oral: 30, "die-cpu-gpu": 30, "die-mcu": 20, "mcu-photo": 20 }, "1.1: 30 + 30 + 20 + 20 = 100");
});

const keysOf = (kv: MemoryKV, runId: number): string[] =>
  (JSON.parse(kv.getItem(STORE_KEY)!).runs as { id: number; items: { taskKey: string }[] }[]).find((x) => x.id === runId)!.items.map((i) => i.taskKey);
const perBucket = (keys: string[]) => {
  const out: Record<string, number> = { x: 0, y: 0 };
  for (const k of keys) out[OF[k.split("/").pop()!]!]! += 1;
  return out;
};
/** Прохождение «как до §29» (по 70/30): q1, q2, m1, m2 — в корзине x три задания, в y одно */
function setLegacy(kv: MemoryKV, runId: number): void {
  const st = JSON.parse(kv.getItem(STORE_KEY)!);
  const r = st.runs.find((x: { id: number }) => x.id === runId);
  r.items = ["q1", "q2", "m1", "m2"].map((t) => ({ taskKey: `ch1/${WO}/${t}`, variant: 1 }));
  r.queue = [0, 1, 2, 3]; r.current = null;
  kv.setItem(STORE_KEY, JSON.stringify(st));
}
function inst(a: AttemptView): number {
  const t = bank.tasks[a.task.key]!;
  return t.instances.findIndex((x) => samePayload(x.payload, a.payload) && (x.photo ?? null) === (a.photo?.id ?? null));
}
async function answerNo(api: MockApi, runId: number, no: number): Promise<string> {
  const o = await api.openTask(runId, no);
  assert.ok("attempt" in o);
  const a = o.attempt, i = inst(a);
  const { response } = solve(a.task.engine, a.payload as Record<string, any>, bank.answers[a.task.key]![i]!, true, [], {});
  await api.answer(a.id, response as never, []);
  return a.task.key;
}
async function student(kv: MemoryKV, login: string): Promise<MockApi> {
  const api = new MockApi({ bank, kv, seed: false });
  await api.register({ group: "52-55", last: "Корзинов", first: "Тест", middle: null, login, password: "Гайка-Шпиль-7" });
  return api;
}

test("§29 демо: новое прохождение — по корзинам, обязательные в своих корзинах", async () => {
  const kv = new MemoryKV();
  const api = await student(kv, "bk.new");
  const { run } = await api.startWorkOrder(WO);
  const keys = keysOf(kv, run.id);
  assert.deepEqual(perBucket(keys), { x: 2, y: 2 });
  assert.deepEqual(keys.filter((k) => k.includes("/m")).map((k) => k.split("/").pop()).sort(), ["m1", "m2"]);
  const { run: again } = await api.startWorkOrder(WO);
  assert.deepEqual([again.id, keysOf(kv, again.id)], [run.id, keys], "повторный вход — то же");
});

test("§29 демо: не начатое прохождение по 70/30 — заново по корзинам; начатое — переводится, ответ сохраняется", async () => {
  const kv = new MemoryKV();
  const api = await student(kv, "bk.old");
  const { run: r1 } = await api.startWorkOrder(WO);
  setLegacy(kv, r1.id);
  const a2 = new MockApi({ bank, kv, seed: false });
  const { run: n1 } = await a2.startWorkOrder(WO);
  assert.notEqual(n1.id, r1.id, "не начатое — заменено");
  assert.equal(JSON.parse(kv.getItem(STORE_KEY)!).runs.find((x: { id: number }) => x.id === r1.id).archived, true, "старое — в архиве");
  assert.deepEqual(perBucket(keysOf(kv, n1.id)), { x: 2, y: 2 });
  // начатое: № 2 (q2) отвечено
  setLegacy(kv, n1.id);
  const a3 = new MockApi({ bank, kv, seed: false });
  const done = await answerNo(a3, n1.id, 2);
  const a4 = new MockApi({ bank, kv, seed: false });
  await a4.chapters();   // §28: уже на списке глав
  const keys = keysOf(kv, n1.id);
  assert.equal(keys[0], done, "отвеченное — первым");
  assert.deepEqual(perBucket(keys), { x: 2, y: 2 });
  const { run } = await a4.startWorkOrder(WO);
  assert.deepEqual([run.id, run.slots![0]!.status, run.slots!.length], [n1.id, "solved", 4]);
  assert.deepEqual(keysOf(kv, n1.id), keys, "повторно не переводится");
  const fits = JSON.parse(kv.getItem(STORE_KEY)!).audit.filter((x: { what: string }) => x.what === "run_fit").length;
  assert.equal(fits, 1);
});

test("§29 демо: отвеченных в корзине больше её числа — прохождение не трогается", async () => {
  const kv = new MemoryKV();
  const api = await student(kv, "bk.over");
  const { run } = await api.startWorkOrder(WO);
  setLegacy(kv, run.id);
  const a2 = new MockApi({ bank, kv, seed: false });
  await answerNo(a2, run.id, 1);
  await answerNo(a2, run.id, 2);
  await a2.startWorkOrder(WO);
  assert.deepEqual(keysOf(kv, run.id).map((k) => k.split("/").pop()), ["q1", "q2", "m1", "m2"]);
});

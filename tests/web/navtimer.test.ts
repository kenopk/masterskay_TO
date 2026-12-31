// §13: Назад/Вперёд с черновиками, аттестация как классический тест, время на выполнение — демо-сервер (MockApi)
// ведёт себя как сервер (tests/server/test_nav_timer.py). Время — через инъекцию часов (без ожидания).
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { openExam } from "./exam-open.ts";
import { MockApi, MemoryKV, DEMO_TEACHER } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { legacyBank } from "./legacy.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { AnswerResult, AttemptView, Response, SolvedSlot, TaskBundle } from "../../web/src/api/types.ts";
import { solve } from "../../web/src/core/solve.ts";
import { instanceOf, trackedKv } from "./instance.ts";

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe", env: { ...process.env, PYTHONHASHSEED: "0" } });
  bank = legacyBank(JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8")));   // правка 30.12: механика §13 — на живом банке, разложенном в прежние работы (tests/web/legacy.ts)
  rmSync(out, { recursive: true, force: true });   // раунд C: не оставлять папки в /tmp
});

const isErr = (code: string) => (e: unknown) => e instanceof ApiError && e.code === code;
// правка 31.12: хранилище текущего MockApi — экземпляр попытки берётся из него (tests/web/instance.ts), а не по совпадению текста:
// у двух экземпляров одного задания видимое может совпадать (выбор фото случаен) → «верный» ответ проверялся чужим ключом.
const freshKv = trackedKv;
function respond(a: AttemptView, ok: boolean) {
  const key = bank.answers[a.task.key]!;
  const t = bank.tasks[a.task.key]!;
  const i = instanceOf(t, a);
  const inst = t.instances[i]!;
  const pz = Object.fromEntries((inst.photos ?? []).map((p) => [p, bank.zones[p] ?? []]));
  return solve(a.task.engine, a.payload as Record<string, any>, key[i]!, ok, inst.photo ? bank.zones[inst.photo] ?? [] : [], pz);
}
const bundle = (x: unknown) => { assert.ok(x && typeof x === "object" && "attempt" in x, "ожидалось задание"); return x as TaskBundle; };

test("§13.1 наряд: Назад/Вперёд, черновик до проверки, ошибка → тот же номер, решённое закрыто", async () => {
  const api = new MockApi({ bank, kv: freshKv(), seed: false });
  await api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: null, login: "ivanov", password: "Гайка-Шпиль-7" });
  const { run } = await api.startWorkOrder("wo-1.3");
  assert.ok(run.slots!.every((x) => x.status === "todo"));
  assert.equal(run.timer, null, "у 52-55 лимита нет");
  const n = run.slots!.length;
  const o2 = bundle(await api.openTask(run.id, 2));
  assert.equal(o2.attempt.task.no, 2);
  assert.equal(o2.attempt.task.of, n);
  assert.equal(o2.draft, null);
  const wrong2 = respond(o2.attempt, false).response as Response;
  await api.saveDraft(o2.attempt.id, wrong2);
  const o1 = bundle(await api.openTask(run.id, 1));
  assert.equal(o1.run.slots![1]!.status, "draft");
  const back = bundle(await api.openTask(run.id, 2));
  assert.equal(back.attempt.id, o2.attempt.id, "та же попытка — смена номера не тратит попытку");
  assert.deepEqual(back.draft, wrong2);
  // ошибка на первом: тот же номер, прежний ответ — черновик новой попытки, подсказка ТАКТ сохраняется
  const w1 = respond(o1.attempt, false);
  for (const p of w1.inspect) await api.inspect(o1.attempt.id, p);
  for (const q of w1.locate ?? []) await api.locate(o1.attempt.id, q.x, q.y);
  const r = (await api.answer(o1.attempt.id, w1.response as Response, [])) as AnswerResult;
  assert.equal(r.result, "wrong");
  assert.equal(r.late, false);
  assert.equal(r.run.slots![0]!.status, "retry");
  const again = bundle(await api.openTask(run.id, 1));
  assert.equal(again.attempt.id, r.retry!.attemptId);
  assert.deepEqual(again.draft, w1.response);
  assert.equal(again.prev?.result, "wrong");
  assert.ok(again.prev?.feedback?.text);
  const ok1 = respond(again.attempt, true);
  for (const p of ok1.inspect) await api.inspect(again.attempt.id, p);
  for (const q of ok1.locate ?? []) await api.locate(again.attempt.id, q.x, q.y);
  const r2 = (await api.answer(again.attempt.id, ok1.response as Response, [])) as AnswerResult;
  assert.equal(r2.result, "correct");
  const solved = (await api.openTask(run.id, 1)) as SolvedSlot;
  assert.ok("solved" in solved);
  assert.equal(solved.solved.attempts, 2);
  await assert.rejects(api.saveDraft(o1.attempt.id, w1.response as Response), isErr("conflict"));
  await assert.rejects(api.openTask(run.id, n + 1), isErr("bad_request"));
});

test("§13.1 аттестация: свободная навигация, ответы — черновики, проверка только при сдаче, после сдачи не изменить", async () => {
  const api = new MockApi({ bank, kv: freshKv(), seed: false });
  await api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: null, login: "ivanov", password: "Гайка-Шпиль-7" });
  await openExam(api, "52-55");
  const { exam } = await api.attestationJoin("ch1");
  const n = exam.total;
  assert.equal(exam.slots!.length, n);
  const ids: number[] = [];
  const answers: Response[] = [];
  for (let no = n; no >= 1; no--) {  // с конца — навигация свободная
    const o = bundle(await api.openTask(exam.runId, no));
    ids[no] = o.attempt.id;
    const ok = respond(o.attempt, true);
    for (const p of ok.inspect) await api.inspect(o.attempt.id, p);
    for (const q of ok.locate ?? []) await api.locate(o.attempt.id, q.x, q.y);
    answers[no] = ok.response as Response;
    if (no !== n) await api.saveDraft(o.attempt.id, respond(o.attempt, false).response as Response);
  }
  for (let no = 1; no < n; no++) await api.saveDraft(ids[no]!, answers[no]!);
  await api.saveDraft(ids[1]!, null);
  let st = await api.attestation(exam.id);
  assert.equal(st.exam.answered, n - 2);
  assert.deepEqual(st.exam.slots!.slice(0, 2).map((x) => x.status), ["todo", "answered"]);
  assert.equal(st.result, null);
  await api.saveDraft(ids[1]!, answers[1]!);
  const reopened = bundle(await api.openTask(exam.runId, 1));
  assert.deepEqual(reopened.draft, answers[1]);
  assert.equal(reopened.prev, null, "в аттестации отклика нет");
  const { result } = await api.attestationFinish(exam.id);
  assert.equal(result.correct, n - 1);
  assert.deepEqual(result.wrong.map((w) => w.no), [n]);
  await assert.rejects(api.saveDraft(ids[2]!, answers[2]!), isErr("conflict"));
  st = await api.attestation(exam.id);
  assert.deepEqual(st.result, result);
});

test("§13.2 лимиты: демо-пример 53-55, по умолчанию и групповое, старт, остаток, после срока, время в кабинете и профиле", async () => {
  let now = new Date("2026-12-23T09:00:00Z");
  const api = new MockApi({ bank, kv: freshKv(), seed: true, now: () => now });
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const { groups } = await api.tGroups();
  const g = groups.find((x) => x.name === "53-55")!;
  let lim = (await api.tTimeLimits(g.id, "ch1")).limits;
  const row = (t: string) => lim.rows.find((r) => r.target === t)!;
  assert.equal(row("wo-1.3").minutes, 15, "демо: наряд 1.3 — 15 минут");
  assert.equal(row("ch1").minutes, 20, "демо: аттестация главы 1 — 20 минут");
  assert.equal(row("ch1").kind, "exam");
  lim = (await api.tSetTimeLimits("all", "ch1", [{ kind: "wo", target: "wo-1.2", minutes: 30 }])).limits;
  assert.equal(lim.group, null);
  lim = (await api.tTimeLimits(g.id, "ch1")).limits;
  assert.deepEqual([row("wo-1.2").minutes, row("wo-1.2").effective, row("wo-1.2").source], [null, 30, "default"]);
  await assert.rejects(api.tSetTimeLimits(g.id, "ch1", [{ kind: "wo", target: "wo-1.3", minutes: 0 }]), isErr("bad_request"));
  await assert.rejects(api.tSetTimeLimits(g.id, "ch1", [{ kind: "wo", target: "wo-9", minutes: 5 }]), isErr("bad_request"));
  // демо: в таблице 53-55 есть закрывшие наряд 1.3 позже срока
  const tab = await api.tGroupTable(g.id, "ch1");
  assert.ok(tab.rows.some((r) => (r.cells["wo-1.3"]?.time?.overMin ?? 0) > 0), "есть «превышено на N мин»");
  await api.logout();
  await api.register({ group: "53-55", last: "Новый", first: "Студент", middle: null, login: "novy", password: "Гайка-Шпиль-7" });
  await assert.rejects(api.tTimeLimits(g.id, "ch1"), isErr("forbidden"));
  const { run } = await api.startWorkOrder("wo-1.3");
  assert.equal(run.timer!.limitMin, 15);
  assert.equal(run.timer!.leftSec, 900);
  assert.equal(run.timer!.over, false);
  now = new Date(now.getTime() + 14 * 60_000);
  const o = bundle(await api.openTask(run.id, 1));
  assert.equal(o.run.timer!.leftSec, 60);
  now = new Date(now.getTime() + 3 * 60_000 + 30_000);
  const o1 = bundle(await api.openTask(run.id, 1));
  assert.deepEqual([o1.run.timer!.leftSec, o1.run.timer!.over, o1.run.timer!.overMin], [0, true, 3]);
  const ok = respond(o1.attempt, true);
  for (const p of ok.inspect) await api.inspect(o1.attempt.id, p);
  for (const q of ok.locate ?? []) await api.locate(o1.attempt.id, q.x, q.y);
  const r = (await api.answer(o1.attempt.id, ok.response as Response, [])) as AnswerResult;
  assert.equal(r.result, "correct");
  assert.equal(r.late, true, "наряд не блокируется, ответ помечен «после срока»");
  const prof = (await api.myProfile()).profile;
  const w13 = prof.chapters[0]!.workOrders.find((w) => w.id === "wo-1.3")!;
  assert.equal(w13.time!.limitMin, 15);
  assert.equal(w13.time!.overMin, 3);  // наряд ещё идёт — считается до «сейчас»
  assert.equal(w13.time!.timeUp, true);
});

test("§13.2 аттестация: по истечении времени сдаётся автоматически с теми ответами, что есть", async () => {
  let now = new Date("2026-12-23T09:00:00Z");
  const api = new MockApi({ bank, kv: freshKv(), seed: true, now: () => now });
  await api.register({ group: "53-55", last: "Новый", first: "Студент", middle: null, login: "novy", password: "Гайка-Шпиль-7" });
  const { exam } = await api.attestationJoin("ch1");   // §26: у 53-55 в демо аттестация открыта
  assert.equal(exam.timer!.limitMin, 20);
  assert.equal(exam.timer!.leftSec, 1200);
  assert.equal(exam.closesAt, "2026-12-23T09:20:00.000Z");
  const o = bundle(await api.openTask(exam.runId, 1));
  const ok = respond(o.attempt, true);
  for (const p of ok.inspect) await api.inspect(o.attempt.id, p);
  for (const q of ok.locate ?? []) await api.locate(o.attempt.id, q.x, q.y);
  await api.saveDraft(o.attempt.id, ok.response as Response);
  now = new Date("2026-12-23T09:35:00Z");
  const st = await api.attestation(exam.id);
  assert.ok(st.result, "сдана при первом запросе после срока");
  assert.equal(st.result!.correct, 1);
  assert.equal(st.result!.finishedAt, "2026-12-23T09:20:00.000Z", "дата сдачи = срок");
  await assert.rejects(api.saveDraft(o.attempt.id, null), isErr("conflict"));
  const prof = (await api.myProfile()).profile;
  assert.equal(prof.chapters[0]!.attestation.time!.overMin, 0);
  assert.equal(prof.chapters[0]!.attestation.time!.spentMin, 20);
});

// ---------- правка 23.12 (13:15): «Наряд закрыт» → «Дальше» ведёт на первый НЕзакрытый наряд главы по порядку ----------
import { nextAfterWo } from "../../web/src/core/next.ts";
import type { ChapterDetail, WorkOrderCard } from "../../web/src/api/types.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";

async function closeWo(api: MockApi, woId: string) {
  const { run } = await api.startWorkOrder(woId);
  for (let no = 1; no <= run.slots!.length; no++) {
    const o = bundle(await api.openTask(run.id, no));
    const ok = respond(o.attempt, true);
    for (const p of ok.inspect) await api.inspect(o.attempt.id, p);
    for (const q of ok.locate ?? []) await api.locate(o.attempt.id, q.x, q.y);
    const r = (await api.answer(o.attempt.id, ok.response as Response, [])) as AnswerResult;
    assert.equal(r.result, "correct");
  }
  const done = await api.openTask(run.id, 1);
  assert.ok("done" in done, `наряд ${woId} закрыт`);
  return run.id;
}

test("«Дальше» после наряда: первый незакрытый по порядку (1.3 закрыт, 1.2 нет → 1.2), затем аттестация", async () => {
  const api = new MockApi({ bank, kv: freshKv(), seed: false });
  await api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: null, login: "ivanov", password: "Гайка-Шпиль-7" });
  const ws = (ch: ChapterDetail) => ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  // наряды Лаб (order-v3 МЕТОДИСТА) стоят первыми — закрываем их, дальше порядок 1.1 → 1.2 → 1.3
  const labs: string[] = ws((await api.chapter("ch1")).chapter).map((w) => w.id).filter((id) => id === "wo-1.9" || id === "wo-1.10");
  for (const l of labs) await closeWo(api, l);
  const ids = ws((await api.chapter("ch1")).chapter).map((w) => w.id).filter((id) => !(labs as string[]).includes(id));
  assert.ok(ids.length >= 3 && ids[0] === "wo-1.1" && ids[1] === "wo-1.2" && ids[2] === "wo-1.3");
  // закрыли 1.1 → 1.2
  await closeWo(api, "wo-1.1");
  let st = nextAfterWo((await api.chapter("ch1")).chapter, "wo-1.1");
  assert.equal(st.kind === "wo" && st.wo.id, "wo-1.2");
  // закрыли 1.3, а 1.2 ещё нет → предлагается 1.2, а не 1.4
  await closeWo(api, "wo-1.3");
  st = nextAfterWo((await api.chapter("ch1")).chapter, "wo-1.3");
  assert.equal(st.kind === "wo" && st.wo.id, "wo-1.2");
  // устаревшая карточка (текущий наряд ещё «в работе») не предлагает его же
  const stale = structuredClone((await api.chapter("ch1")).chapter);
  ws(stale).find((w) => w.id === "wo-1.2")!.status = "in_progress";
  st = nextAfterWo(stale, "wo-1.2");
  assert.equal(st.kind === "wo" && st.wo.id, ids.find((id) => !["wo-1.1", "wo-1.2", "wo-1.3"].includes(id)));
});

test("«Дальше» после наряда: все закрыты → аттестация; аттестации нет / сдана / преподаватель → к главе", () => {
  const wo = (id: string, status: WorkOrderCard["status"]): WorkOrderCard => ({ id, no: id.slice(3), title: id, client: "", request: "", types: [], taskCount: 3, status, correct: 0, total: 3, returns: 0, firstTryPct: null });
  const ch = (wos: WorkOrderCard[], extra: Partial<ChapterDetail> = {}): ChapterDetail => ({
    id: "ch1", no: 1, title: "Глава", state: "open", pk: [], hasAttestation: true, completedAt: null,
    sections: [{ id: "s1", no: "1", title: "", lecture: null, workOrders: wos }], ...extra } as unknown as ChapterDetail);
  const all = [wo("wo-1.1", "closed"), wo("wo-1.2", "closed"), wo("wo-1.3", "closed")];
  assert.deepEqual(nextAfterWo(ch(all), "wo-1.3"), { kind: "exam" });
  assert.deepEqual(nextAfterWo(ch(all, { hasAttestation: false }), "wo-1.3"), { kind: "chapter" });
  assert.deepEqual(nextAfterWo(ch(all, { completedAt: "2026-12-20T10:00:00Z" }), "wo-1.3"), { kind: "chapter" });
  assert.deepEqual(nextAfterWo(ch(all), "wo-1.3", true), { kind: "chapter" });
  // наряд без заданий («готовится») не предлагается
  const prep = [wo("wo-1.1", "closed"), { ...wo("wo-1.2", "not_started"), taskCount: 0 }, wo("wo-1.3", "closed")];
  assert.deepEqual(nextAfterWo(ch(prep), "wo-1.3"), { kind: "exam" });
  const mid = [wo("wo-1.1", "not_started"), wo("wo-1.2", "in_progress"), wo("wo-1.3", "closed")];
  const s = nextAfterWo(ch(mid), "wo-1.3");
  assert.equal(s.kind === "wo" && s.wo.id, "wo-1.1");
});

// MockApi (сервер в браузере) и роутер — без браузера: память вместо localStorage, банк — собранный из content/.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, DEMO_CODE, DEMO_TEACHER } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { AnswerResult, AttemptView, ExamAccepted } from "../../web/src/api/types.ts";
import { solve } from "../../web/src/core/solve.ts";

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8"));
});

const fresh = (seed = false) => new MockApi({ bank, kv: new MemoryKV(), seed });
const isErr = (code: string) => (e: unknown) => e instanceof ApiError && e.code === code;

function respond(a: AttemptView, ok: boolean) {
  const key = bank.answers[a.task.key]!;
  const t = bank.tasks[a.task.key]!;
  // экземпляр — по payload (у демо он совпадает с instances[i].payload)
  const i = t.instances.findIndex((x) => JSON.stringify(x.payload) === JSON.stringify(a.payload) && (x.photo ?? null) === (a.photo?.id ?? null) && (x.title ?? t.title) === a.task.title && (x.sub ?? t.sub) === a.task.sub);
  const inst = t.instances[i]!;
  return solve(a.task.engine, a.payload as Record<string, any>, key[i]!, ok, inst.photo ? bank.zones[inst.photo] ?? [] : []);
}

async function registerStudent(api: MockApi, login = "ivanov.ii") {
  return api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: "Иванович", login, password: "пароль-123" });
}

test("§11.1: регистрация с группой, вход группа+логин, неверная группа — отказ", async () => {
  const api = fresh();
  await assert.rejects(api.register({ group: "5255", last: "И", first: "И", middle: null, login: "abc", password: "12345678" }), isErr("bad_request"));
  const { user } = await registerStudent(api);
  assert.equal(user.group?.name, "52-55");
  await assert.rejects(registerStudent(api), isErr("conflict"));
  await api.logout();
  await assert.rejects(api.login("53-55", "ivanov.ii", "пароль-123"), isErr("bad_credentials"));
  await assert.rejects(api.login("52-55", "ivanov.ii", "не тот"), isErr("bad_credentials"));
  const r = await api.login("52-55", "IVANOV.II", "пароль-123");
  assert.equal(r.user.login, "ivanov.ii");
});

test("главы: карточка главы 1 и плановые главы", async () => {
  const api = fresh();
  await registerStudent(api);
  const { chapters } = await api.chapters();
  assert.equal(chapters[0]!.id, "ch1");
  assert.equal(chapters[0]!.state, "open");
  assert.ok(chapters.some((c) => c.id === "plan-2"));
  const { chapter } = await api.chapter("ch1");
  assert.ok(chapter.sections.some((s) => s.workOrders.length > 0));
});

test("наряд: верные ответы закрывают наряд, closedAt и firstTryPct = 100", async () => {
  const api = fresh();
  await registerStudent(api);
  const wo = bank.chapters[0]!.workOrders.find((w) => w.tasks.length)!;
  const { run } = await api.startWorkOrder(wo.id);
  for (let g = 0; g < 50; g++) {
    const nx = await api.next(run.id);
    if ("done" in nx) break;
    const again = await api.next(run.id);
    assert.ok("attempt" in again && again.attempt.id === nx.attempt.id, "next идемпотентен");
    const { response, inspect } = respond(nx.attempt, true);
    for (const p of inspect) await api.inspect(nx.attempt.id, p);
    const res = (await api.answer(nx.attempt.id, response as never, [])) as AnswerResult;
    assert.equal(res.result, "correct", nx.attempt.task.key);
    assert.equal(res.feedback.level, 0);
    const replay = (await api.answer(nx.attempt.id, response as never, [])) as AnswerResult;
    assert.equal(replay.replayed, true);
  }
  const { chapter } = await api.chapter("ch1");
  const card = chapter.sections.flatMap((s) => s.workOrders).find((w) => w.id === wo.id)!;
  assert.equal(card.status, "closed");
  assert.equal(card.firstTryPct, 100);
  assert.ok(card.closedAt);
});

test("лестница ТАКТ: 1 → 2 (зона поиска) → 3 (лекция, возврат другим вариантом), ответ не раскрыт", async () => {
  const api = fresh();
  await registerStudent(api);
  const key = Object.keys(bank.tasks).find((k) => bank.tasks[k]!.engine === "find" && bank.tasks[k]!.key.includes("/wo-"))!;
  const wo = bank.chapters[0]!.workOrders.find((w) => w.tasks.includes(key))!;
  const { run } = await api.startWorkOrder(wo.id);
  let nx = await api.next(run.id);
  while ("attempt" in nx && nx.attempt.task.key !== key) {
    const { response, inspect } = respond(nx.attempt, true);
    for (const p of inspect) await api.inspect(nx.attempt.id, p);
    await api.answer(nx.attempt.id, response as never, []);
    nx = await api.next(run.id);
  }
  assert.ok("attempt" in nx);
  let att = nx.attempt;
  const levels: number[] = [];
  for (let i = 0; i < 3; i++) {
    const { response } = respond(att, false);
    const res = (await api.answer(att.id, response as never, [])) as AnswerResult;
    levels.push(res.feedback.level);
    assert.notEqual(res.result, "correct");
    assert.ok(!JSON.stringify(res).includes('"targets"'), "ключ не уходит в отклик");
    if (i === 1) assert.ok(res.feedback.focus, "2-я ступень — зона поиска");
    if (i < 2) { assert.ok(res.retry); const n2 = await api.next(run.id); assert.ok("attempt" in n2); att = n2.attempt; assert.equal(att.hintLevel, i + 1); }
    else { assert.equal(res.requeued, true); assert.equal(res.retry, null); }
  }
  assert.deepEqual(levels, [1, 2, 3]);
});

test("бесконечный тест: раунд из пула, ошибка возвращает вопрос", async () => {
  const api = fresh();
  await registerStudent(api);
  const { run } = await api.startEndless("ch1");
  assert.equal(run.mode, "endless");
  const first = await api.next(run.id);
  assert.ok("attempt" in first);
  const { response } = respond(first.attempt, false);
  const res = (await api.answer(first.attempt.id, response as never, [])) as AnswerResult;
  assert.equal(res.requeued, true);
  for (let g = 0; g < 80; g++) {
    const nx = await api.next(run.id);
    if ("done" in nx) { assert.equal(nx.run.status, "closed"); return; }
    const r = respond(nx.attempt, true);
    for (const p of r.inspect) await api.inspect(nx.attempt.id, p);
    await api.answer(nx.attempt.id, r.response as never, []);
  }
  assert.fail("раунд не закрылся");
});

test("аттестация по коду DEMO-0000: без отклика, итог, акт с кодом XXXXX-XXXXX", async () => {
  const api = fresh();
  await registerStudent(api);
  await assert.rejects(api.attestationJoin("XXXX-0000"), isErr("code_invalid"));
  const { exam } = await api.attestationJoin(DEMO_CODE);
  for (let g = 0; g < 50; g++) {
    const nx = await api.next(exam.runId);
    if ("done" in nx) break;
    const r = respond(nx.attempt, true);
    for (const p of r.inspect) await api.inspect(nx.attempt.id, p).catch(() => undefined);
    const acc = (await api.answer(nx.attempt.id, r.response as never, [])) as ExamAccepted;
    assert.equal(acc.accepted, true);
    assert.ok(!("feedback" in acc));
    assert.equal(acc.run.correct, 0, "в аттестации до «Сдать» результат не виден (§11.6)");
  }
  const { result } = await api.attestationFinish(exam.id);
  assert.equal(result.passed, true);
  assert.ok(result.actId);
  const { act } = await api.act(result.actId!);
  assert.match(act.code, /^[0-9A-HJKMNP-TV-Z]{5}-[0-9A-HJKMNP-TV-Z]{5}$/);
  assert.ok(act.oral.questions.length > 0);
});

test("кабинет: демо-группы, все группы, удаление и блокировка (§11.4–11.5)", async () => {
  const api = fresh(true);
  await assert.rejects(api.login(null, DEMO_TEACHER.login, "нет"), isErr("bad_credentials"));
  await api.login(null, DEMO_TEACHER.login, DEMO_TEACHER.password);
  const { groups } = await api.tGroups();
  assert.ok(groups.length >= 3);
  const all = await api.tGroupTable("all", "ch1");
  assert.ok(all.rows.length >= 20, "кабинет не пустой");
  assert.ok(all.rows.some((r) => r.completedAt), "есть прошедшие главу");
  assert.ok(all.rows.some((r) => r.student.blocked), "есть заблокированный");
  const withAttempts = all.rows.find((r) => r.progressPct! > 0)!;
  const s = await api.tStudent(withAttempts.student.id, "ch1");
  assert.ok(s.attempts.length > 0);
  const d = await api.tAttempt(s.attempts[0]!.id);
  assert.ok(d.attempt.answer);
  const fe = await api.tFrequentErrors("all", "ch1");
  assert.ok(Array.isArray(fe.rows));
  const csv = await api.tExportFile!("all", "ch1", "grades", [withAttempts.student.id]);
  const bytes = new Uint8Array(await csv.arrayBuffer());
  assert.deepEqual([...bytes.slice(0, 3)], [0xef, 0xbb, 0xbf], "UTF-8 с BOM");
  assert.ok((await csv.text()).includes("Пройдено"));

  // блокировка
  const victim = all.rows.find((r) => !r.student.blocked)!;
  assert.equal((await api.tBlockStudents([victim.student.id], true)).updated, 1);
  await api.logout();
  await assert.rejects(api.login(victim.student.group!.name, victim.student.login, "demo12345"), isErr("blocked"));
  await api.login(null, DEMO_TEACHER.login, DEMO_TEACHER.password);
  await api.tBlockStudents([victim.student.id], false);
  // удаление (каскад)
  const ids = all.rows.slice(0, 3).map((r) => r.student.id);
  assert.deepEqual(await api.tDeleteStudents(ids), { deleted: 3 });
  const after = await api.tGroupTable("all", "ch1");
  assert.equal(after.rows.length, all.rows.length - 3);
  await assert.rejects(api.tStudent(ids[0]!, "ch1"), isErr("not_found"));
});

test("§11.6: преподаватель создаёт группу, студент регистрируется в ней", async () => {
  const api = fresh(true);
  await api.login(null, DEMO_TEACHER.login, DEMO_TEACHER.password);
  await assert.rejects(api.tCreateGroup("5255"), isErr("bad_request"));
  const { group } = await api.tCreateGroup("57-55");
  assert.equal(group.name, "57-55");
  await assert.rejects(api.tCreateGroup("57-55"), isErr("conflict"));
  await api.logout();
  const { user } = await api.register({ group: "57-55", last: "Петров", first: "Пётр", middle: null, login: "petrov.p", password: "пароль-123" });
  assert.equal(user.group?.name, "57-55");
});

test("студенту закрыт кабинет", async () => {
  const api = fresh();
  await registerStudent(api);
  await assert.rejects(api.tGroups(), isErr("forbidden"));
});

test("§11.7 единый кабинет: область глава → наряд → задание, период по Москве, CSV и ошибки по области", async () => {
  const api = fresh(true);
  await api.login(null, DEMO_TEACHER.login, DEMO_TEACHER.password);
  const o = await api.tOutline();
  const ch = o.chapters[0]!;
  assert.equal(ch.id, "ch1");
  assert.ok(ch.workOrders.length >= 3 && ch.workOrders[0]!.tasks.length > 0);
  assert.ok(o.soon.length > 0, "будущие главы — «скоро»");
  const wo = ch.workOrders.find((w) => w.id === "wo-1.1")!;
  const chapter = await api.tGroupTable("all", { chapter: "ch1" });
  assert.equal(chapter.level, "chapter");
  const t = await api.tGroupTable("all", { chapter: "ch1", wo: wo.id });
  assert.equal(t.level, "wo");
  assert.deepEqual(t.columns.map((c) => c.id), wo.tasks.map((x) => x.key));
  assert.ok(t.columns.every((c) => c.kind === "task"));
  assert.equal(t.rows.length, chapter.rows.length, "без периода — все студенты");
  const tried = t.rows.find((r) => (r.cells[wo.tasks[0]!.key]?.attempts ?? 0) > 0)!;
  assert.ok(tried, "кто-то делал первое задание 1.1");
  assert.ok(tried.cells.wo, "ячейка самого наряда");
  const key = wo.tasks[0]!.key;
  const tk = await api.tGroupTable("all", { chapter: "ch1", task: key });
  assert.equal(tk.level, "task");
  assert.equal(tk.scope?.wo, wo.id, "наряд выводится из задания");
  const row = tk.rows.find((r) => r.student.id === tried.student.id)!;
  assert.equal(row.task!.attempts, tried.cells[key]!.attempts);
  assert.ok(row.task!.lastAt && row.task!.lastAttemptId && typeof row.task!.lastAnswer === "string");
  const det = await api.tAttempt(row.task!.lastAttemptId!);
  assert.equal(det.attempt.taskKey, key);
  // разбор студента и частые ошибки — по области
  const st = await api.tStudent(tried.student.id, { chapter: "ch1", task: key });
  assert.ok(st.attempts.length > 0 && st.attempts.every((a) => a.taskKey === key));
  const fe = await api.tFrequentErrors("all", { chapter: "ch1", task: key });
  assert.ok(fe.rows.every((r) => r.taskKey === key));
  // период: день последнего ответа (по Москве) — студент в списке; день в будущем — список пуст
  const msk = new Date(new Date(row.task!.lastAt!).getTime() + 3 * 3600_000).toISOString().slice(0, 10);
  const day = await api.tGroupTable("all", { chapter: "ch1", task: key, from: msk, to: msk });
  assert.ok(day.rows.some((r) => r.student.id === tried.student.id));
  assert.ok(day.rows.length <= tk.rows.length);
  assert.equal((await api.tGroupTable("all", { chapter: "ch1", from: "2099-01-01" })).rows.length, 0);
  // неверная область — 400, как на сервере
  await assert.rejects(api.tGroupTable("all", { chapter: "ch1", wo: "wo-9" }), isErr("bad_request"));
  await assert.rejects(api.tGroupTable("all", { chapter: "ch1", wo: "wo-1.2", task: key }), isErr("bad_request"));
  await assert.rejects(api.tGroupTable("all", { chapter: "ch1", from: "2026-02-30" }), isErr("bad_request"));
  await assert.rejects(api.tGroupTable("all", { chapter: "ch1", from: "2026-12-22", to: "2026-12-01" }), isErr("bad_request"));
  // CSV по области
  const csvWo = await (await api.tExportFile!("all", { chapter: "ch1", wo: wo.id }, "grades")).text();
  assert.ok(csvWo.split("\r\n")[0]!.includes("№1: попыток"));
  const csvT = await (await api.tExportFile!("all", { chapter: "ch1", task: key }, "grades")).text();
  assert.ok(csvT.split("\r\n")[0]!.includes("Последний ответ"));
  const att = await (await api.tExportFile!("all", { chapter: "ch1", task: key }, "attempts")).text();
  assert.ok(att.split("\r\n").filter(Boolean).length > 1);
});

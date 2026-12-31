// MockApi (сервер в браузере) и роутер — без браузера: память вместо localStorage, банк — собранный из content/.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { openExam } from "./exam-open.ts";
import { MockApi, MemoryKV, DEMO_TEACHER, SEED_PASSWORD } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { AnswerResult, AttemptView, ExamAccepted } from "../../web/src/api/types.ts";
import { solve } from "../../web/src/core/solve.ts";
import { instanceOf, trackedKv } from "./instance.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8"));
  rmSync(out, { recursive: true, force: true });   // раунд C: не оставлять папки в /tmp
});

const fresh = (seed = false) => new MockApi({ bank, kv: trackedKv(), seed });   // правка 31.12: экземпляр попытки — из хранилища (instance.ts)
const isErr = (code: string) => (e: unknown) => e instanceof ApiError && e.code === code;

function respond(a: AttemptView, ok: boolean) {
  const key = bank.answers[a.task.key]!;
  const t = bank.tasks[a.task.key]!;
  // экземпляр — из хранилища демо, иначе по виду (у двух экземпляров вид может совпадать — правка 31.12, tests/web/instance.ts)
  const i = instanceOf(t, a);
  const inst = t.instances[i]!;
  const pz = Object.fromEntries((inst.photos ?? []).map((p) => [p, bank.zones[p] ?? []]));
  return solve(a.task.engine, a.payload as Record<string, any>, key[i]!, ok, inst.photo ? bank.zones[inst.photo] ?? [] : [], pz);
}

async function registerStudent(api: MockApi, login = "ivanov.ii") {
  return api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: "Иванович", login, password: "Гайка-Шпиль-7" });
}

test("§12.1: группа только при регистрации, вход = логин + пароль, логин уникален для всех", async () => {
  const api = fresh();
  await assert.rejects(api.register({ group: "5255", last: "И", first: "И", middle: null, login: "abc", password: "12345678" }), isErr("bad_request"));
  const { user } = await registerStudent(api);
  assert.equal(user.group?.name, "52-55");
  assert.equal(user.passwordFromTeacher, false);
  await assert.rejects(registerStudent(api), isErr("conflict"));
  await assert.rejects(api.register({ group: "53-55", last: "Другой", first: "Иван", middle: null, login: "IVANOV.II", password: "Гайка-Шпиль-7" }), isErr("conflict"));
  await api.logout();
  await assert.rejects(api.login("ivanov.ii", "не тот"), isErr("bad_credentials"));
  const r = await api.login("IVANOV.II", "Гайка-Шпиль-7");
  assert.equal(r.user.login, "ivanov.ii");
  assert.equal(r.user.group?.name, "52-55");
  await api.logout();
  const old = await api.login("53-55", "ivanov.ii", "Гайка-Шпиль-7"); // старая форма экрана: группа игнорируется
  assert.equal(old.user.login, "ivanov.ii");
});

test("главы: карточка главы 1, черновые главы 2–3 (preview) и плановые главы", async () => {
  const api = fresh();
  await registerStudent(api);
  const { chapters } = await api.chapters();
  assert.equal(chapters[0]!.id, "ch1");
  assert.equal(chapters[0]!.state, "open");
  assert.equal(chapters[0]!.draft ?? null, null);
  for (const id of ["ch2", "ch3"]) {
    const c = chapters.find((x) => x.id === id)!;
    assert.ok(c, id);
    assert.equal(c.state, "open", `${id}: preview открывает главу без допуска`);
    assert.equal(c.preview, true);
    assert.equal(typeof c.draft, "string");
  }
  assert.ok(chapters.some((c) => c.id === "plan-4" && c.state === "soon"));
  assert.ok(!chapters.some((c) => c.id === "plan-2"));
  const { chapter } = await api.chapter("ch1");
  assert.ok(chapter.sections.some((s) => s.workOrders.length > 0));
  // черновое задание главы 2 помечено draft
  const ch2 = await api.chapter("ch2");
  const wo = ch2.chapter.sections.flatMap((s) => s.workOrders).find((w) => w.taskCount > 0)!;
  assert.equal(wo.draft, true);
  const { run } = await api.startWorkOrder(wo.id);
  const nx = await api.next(run.id);
  assert.ok("attempt" in nx && nx.attempt.task.draft === true);
});

test("§12.6: глава без preview закрыта до допуска по предыдущей", async () => {
  const strict: DemoBank = { ...bank, chapters: bank.chapters.map((c) => (c.id === "ch2" ? { ...c, preview: false } : c)) };
  const api = new MockApi({ bank: strict, kv: new MemoryKV(), seed: false });
  await registerStudent(api);
  const { chapters } = await api.chapters();
  assert.equal(chapters.find((c) => c.id === "ch2")!.state, "locked");
  assert.equal(chapters.find((c) => c.id === "ch3")!.state, "open");
  const wo = strict.chapters.find((c) => c.id === "ch2")!.workOrders.find((w) => w.tasks.length)!;
  await assert.rejects(api.startWorkOrder(wo.id), isErr("forbidden"));
  await assert.rejects(api.startEndless("ch2"), (e: unknown) => e instanceof ApiError && (e.code === "forbidden" || e.code === "conflict"));
});

test("наряд: верные ответы закрывают наряд, closedAt и firstTryPct = 100", async () => {
  const api = fresh();
  await registerStudent(api);
  const wo = bank.chapters[0]!.workOrders.find((w) => w.tasks.length)!;
  const { run } = await api.startWorkOrder(wo.id);
  for (let g = 0; g < 600; g++) {
    const nx = await api.next(run.id);
    if ("done" in nx) break;
    const again = await api.next(run.id);
    assert.ok("attempt" in again && again.attempt.id === nx.attempt.id, "next идемпотентен");
    const { response, inspect, locate } = respond(nx.attempt, true);
    for (const p of inspect) await api.inspect(nx.attempt.id, p);
    for (const q of locate ?? []) await api.locate(nx.attempt.id, q.x, q.y);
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
    const { response, inspect, locate } = respond(nx.attempt, true);
    for (const p of inspect) await api.inspect(nx.attempt.id, p);
    for (const q of locate ?? []) await api.locate(nx.attempt.id, q.x, q.y);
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
  for (let g = 0; g < 600; g++) {
    const nx = await api.next(run.id);
    if ("done" in nx) { assert.equal(nx.run.status, "closed"); return; }
    const r = respond(nx.attempt, true);
    for (const p of r.inspect) await api.inspect(nx.attempt.id, p);
    for (const q of r.locate ?? []) await api.locate(nx.attempt.id, q.x, q.y);
    await api.answer(nx.attempt.id, r.response as never, []);
  }
  assert.fail("раунд не закрылся");
});

test("§26 аттестация без кода: закрыта, пока преподаватель не откроет; без отклика, итог, акт с кодом XXXXX-XXXXX", async () => {
  const api = fresh();
  await registerStudent(api);
  await assert.rejects(api.attestationJoin("ch1"), isErr("closed"));
  const card0 = (await api.chapters()).chapters.find((c) => c.id === "ch1")!;
  assert.deepEqual(card0.attestation.access, { state: "locked", opensAt: null, closesAt: null });
  assert.equal(card0.attestation.available, false);
  await openExam(api, "52-55");
  assert.equal((await api.chapters()).chapters.find((c) => c.id === "ch1")!.attestation.available, true);
  const { exam } = await api.attestationJoin("ch1");
  for (let g = 0; g < 600; g++) {
    const nx = await api.next(exam.runId);
    if ("done" in nx) break;
    const r = respond(nx.attempt, true);
    for (const p of r.inspect) await api.inspect(nx.attempt.id, p).catch(() => undefined);
    for (const q of r.locate ?? []) await api.locate(nx.attempt.id, q.x, q.y).catch(() => undefined);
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
  const victimPw = SEED_PASSWORD;   // §22: пароли в демо только хешами; у сидов — общий демо-пароль
  await api.logout();
  await assert.rejects(api.login(victim.student.login, victimPw), isErr("blocked"));
  await api.login(null, DEMO_TEACHER.login, DEMO_TEACHER.password);
  await api.tBlockStudents([victim.student.id], false);
  // удаление — правка 30.12: в корзину (восстановление — trash.test.ts)
  const ids = all.rows.slice(0, 3).map((r) => r.student.id);
  assert.deepEqual(await api.tDeleteStudents(ids), { deleted: 3, trash: true, keepDays: 180 });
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
  const { user } = await api.register({ group: "57-55", last: "Петров", first: "Пётр", middle: null, login: "petrov.p", password: "Гайка-Шпиль-7" });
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
  assert.ok(ch.workOrders.length >= 2 && ch.workOrders[0]!.tasks.length > 0);   // правка 30.12: в главе 1 две работы
  assert.ok(o.soon.length > 0, "будущие главы — «скоро»");
  const wo = ch.workOrders[0]!;   // работа 1.1 (wo-1.9)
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
  await assert.rejects(api.tGroupTable("all", { chapter: "ch1", wo: ch.workOrders[1]!.id, task: key }), isErr("bad_request"));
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

test("§12.2/§22 карточка: преподаватель правит ФИО, группу, логин, блокировку; пароль не виден — только хеш", async () => {
  const api = fresh(true);
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const all = await api.tGroupTable("all", "ch1");
  const withPw = [];
  for (const r of all.rows) { const a = (await api.tStudent(r.student.id, "ch1")).account!; if (a.password.source === "teacher") withPw.push(a); }
  assert.ok(withPw.length > 0, "в демо есть студенты с паролем от преподавателя");
  assert.ok(withPw.every((a) => !("teacherPassword" in a.password)), "§22: самого пароля в карточке нет");
  const created = (await api.tAddStudents(all.groups![0]!.id, [{ last: "Ёлкина", first: "Анна" }])).created[0]!;
  assert.match(created.tempPassword, /^[a-hjkmnp-zA-HJKMNP-Z2-9!#%+=?@_-]{10}$/);   // §24
  let acc = (await api.tStudent(created.id, "ch1")).account!;
  assert.equal(acc.password.source, "teacher");
  assert.ok(!JSON.stringify(acc).includes(created.tempPassword));
  assert.equal(acc.password.setBy, "Демо Преподаватель");
  assert.equal(acc.history[0]!.text, "Создан преподавателем");
  const own = await api.tSetPassword(created.id, "Ключ-2026!");
  assert.ok(!JSON.stringify(own).includes("Ключ-2026!"), "в ответе пароля нет");
  await assert.rejects(api.tSetPassword(created.id, "short"), isErr("bad_request"));
  await assert.rejects(api.tSetPassword(created.id, ""), isErr("bad_request"));
  const gen = { password: "Ключ-2026!" };
  // правка карточки
  const taken = all.rows[0]!.student.login;
  await assert.rejects(api.tUpdateStudent(created.id, { login: taken.toUpperCase() }), isErr("conflict"));
  await assert.rejects(api.tUpdateStudent(created.id, { login: DEMO_TEACHER.login }), isErr("conflict"));
  await assert.rejects(api.tUpdateStudent(created.id, { group: "5355" }), isErr("bad_request"));
  await assert.rejects(api.tUpdateStudent(created.id, { group: "99-99" }), isErr("not_found"));
  await assert.rejects(api.tUpdateStudent(created.id, { last: "" }), isErr("bad_request"));
  const upd = await api.tUpdateStudent(created.id, { last: "Ёлкина-Петрова", middle: "Сергеевна", group: "54-55", login: "elkina.as" });
  assert.deepEqual(upd.changed.sort(), ["group", "last", "login", "middle"]);
  assert.equal(upd.account.group?.name, "54-55");
  assert.equal(upd.account.history[0]!.text, "Данные изменены преподавателем");
  // студент входит паролем от преподавателя → предложение сменить; после смены пароль не виден
  await api.logout();
  const me = await api.login("elkina.as", gen.password);
  assert.equal(me.user.passwordFromTeacher, true);
  assert.equal(me.user.mustChangePassword, false);
  await assert.rejects(api.changePassword("не тот", "Мой-Пароль-1"), isErr("bad_credentials"));
  await api.changePassword(gen.password, "Мой-Пароль-1");
  assert.equal((await api.me())!.user.passwordFromTeacher, false);
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  acc = (await api.tStudent(created.id, "ch1")).account!;
  assert.deepEqual(acc.password, { source: "student", setAt: null, setBy: null, resetLink: null });
  assert.ok(acc.history.some((h) => h.text === "Сменил пароль сам"));
  // блокировка из карточки
  assert.equal((await api.tUpdateStudent(created.id, { blocked: true })).account.blocked, true);
  await api.logout();
  await assert.rejects(api.login("elkina.as", "Мой-Пароль-1"), isErr("blocked"));
});

test("§12.3 профиль с оценками: наряд, аттестация, итог главы", async () => {
  const api = fresh();
  await registerStudent(api);
  const ch = bank.chapters[0]!;
  const wos = ch.workOrders.filter((w) => w.tasks.length);
  for (const [n, wo] of wos.entries()) {
    const { run } = await api.startWorkOrder(wo.id);
    let wrongOnce = n === 0;
    for (let g = 0; g < 1000; g++) {   // правка 30.12: работы по 280–340 заданий
      const nx = await api.next(run.id);
      if ("done" in nx) break;
      const { response, inspect, locate } = respond(nx.attempt, !wrongOnce);
      for (const p of inspect) await api.inspect(nx.attempt.id, p).catch(() => undefined);
      for (const q of locate ?? []) await api.locate(nx.attempt.id, q.x, q.y).catch(() => undefined);
      let res = (await api.answer(nx.attempt.id, response as never, [])) as AnswerResult;
      wrongOnce = false;
      while (res.retry) {
        const view = (await api.next(run.id)) as { attempt: AttemptView };
        const r2 = respond(view.attempt, true);
        for (const p of r2.inspect) await api.inspect(view.attempt.id, p).catch(() => undefined);
        for (const q of r2.locate ?? []) await api.locate(view.attempt.id, q.x, q.y).catch(() => undefined);
        res = (await api.answer(view.attempt.id, r2.response as never, [])) as AnswerResult;
      }
    }
  }
  let p = (await api.myProfile()).profile;
  assert.equal(p.rules.admitPct, 80);
  const c1 = p.chapters[0]!;
  assert.equal(c1.workOrders.length, wos.length);
  assert.ok(c1.workOrders.every((w) => w.status === "closed" && w.passed && w.grade !== null && w.closedAt));
  const w0 = c1.workOrders[0]!;
  // правка 30.12: в работе 1.1 ≈ 245 обычных заданий — одна ошибка из них даёт 99,6 %, а firstTryPct округлён до 100
  assert.ok(w0.firstTryPct! <= 100, "первое задание первого наряда — со второй попытки (ниже — firstTry === false)");
  assert.ok(w0.tasks.some((t) => t.firstTry === false && t.grade === 2));
  assert.equal(c1.workOrders[1]!.grade, 5);
  // 24.12.2026: номер наряда позиционный («1.1» — Лаба 1), лекция — лекция участка (у лаб её нет)
  assert.equal(w0.lectureId, wos[0]!.lectureId ?? null);
  assert.deepEqual(wos.map((w) => w.no), wos.map((_, i) => `${ch.no}.${i + 1}`));
  assert.equal(wos[0]!.lectureId, "1.1");   // правка 30.12: работа 1.1 (wo-1.9) ↔ лекция 1.1
  assert.equal(c1.attestation.scorePct, null);
  assert.equal(c1.total.passed, false);
  // аттестация (§26: открывает преподаватель)
  await openExam(api, "52-55");
  const { exam } = await api.attestationJoin("ch1");
  for (let g = 0; g < 600; g++) {
    const nx = await api.next(exam.runId);
    if ("done" in nx) break;
    const r = respond(nx.attempt, true);
    for (const pid of r.inspect) await api.inspect(nx.attempt.id, pid).catch(() => undefined);
    for (const q of r.locate ?? []) await api.locate(nx.attempt.id, q.x, q.y).catch(() => undefined);
    await api.answer(nx.attempt.id, r.response as never, []);
  }
  await api.attestationFinish(exam.id);
  p = (await api.myProfile()).profile;
  const t = p.chapters[0]!.total;
  assert.equal(p.chapters[0]!.attestation.admitted, true);
  assert.equal(t.passed, true);
  // §26: итог 20/30/50 — без устного ответа «ждёт устного ответа» (автооценки нет)
  assert.equal(t.autoGrade, null);
  assert.equal(t.status, "waiting_oral");
  assert.equal(p.chapters[0]!.final!.status, "waiting_oral");
});

test("§12.3 ручная оценка у преподавателя видна студенту с пометкой", async () => {
  const api = fresh(true);
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const rows = (await api.tGroupTable("all", "ch1")).rows;
  // §26: итог есть — устный ответ поставлен; правка 31.12: и глава пройдена (все работы, их теперь три, зачтены) — в демо это самый сильный студент
  let done = rows[0]!;
  for (const r of rows.filter((x) => x.completedAt && x.final?.status === "ready"))
    if ((await api.tStudentProfile(r.student.id)).profile.chapters[0]!.total.passed) { done = r; break; }
  const before = (await api.tStudentProfile(done.student.id)).profile.chapters[0]!.total;
  assert.equal(before.passed, true);
  assert.equal(before.source, "auto");
  await assert.rejects(api.tSetGrade(done.student.id, "ch1", 6 as never), isErr("bad_request"));
  const after = (await api.tSetGrade(done.student.id, "ch1", 3, "Устная защита")).profile.chapters[0]!.total;
  assert.equal(after.grade, 3);
  assert.equal(after.source, "teacher");
  assert.equal(after.manual?.label, "выставлено преподавателем");
  assert.equal(after.manual?.by, "Демо Преподаватель");
  const back = (await api.tSetGrade(done.student.id, "ch1", null)).profile.chapters[0]!.total;
  assert.equal(back.source, "auto");
  // студент видит свою ручную оценку
  await api.tSetGrade(done.student.id, "ch1", 4);
  const pw = "Ручной-Пароль-1";
  await api.tSetPassword(done.student.id, pw);
  await api.logout();
  await api.login(done.student.login, pw);
  const mine = (await api.myProfile()).profile.chapters[0]!.total;
  assert.equal(mine.manual?.grade, 4);
  await assert.rejects(api.tStudentProfile(done.student.id), isErr("forbidden"));
});

test("§12.4 лекции: список по главам, текст блоками, наряд ↔ лекция", async () => {
  const api = fresh();
  await assert.rejects(api.lectures(), isErr("unauthorized"));
  await registerStudent(api);
  const { chapters } = await api.lectures();
  assert.deepEqual(chapters, bank.lectureChapters ?? []);
  // факты «Из лекций» (content/chapter-1/facts.json): каждый ведёт на существующий пункт лекции
  const facts = chapters.find((c) => c.id === "ch1")?.lectureFacts ?? [];
  assert.ok(facts.length >= 3, "у главы 1 есть факты");
  for (const f of facts) {
    assert.ok(bank.lectures?.[f.lectureId]?.sections.some((s) => s.id === f.anchor), `${f.id}: пункт ${f.anchor}`);
    assert.ok(f.text.length > 0 && f.text.length <= 320);
    assert.ok(!("answers" in f) && !("correct" in f));
  }
  const first = chapters[0]?.lectures[0];
  if (!first) return; // лекций ещё нет в content/
  const { lecture } = await api.lecture(first.id);
  assert.equal(lecture.id, first.id);
  assert.ok(lecture.sections.length > 0);
  assert.ok(lecture.sections.every((s) => s.blocks.every((b) => typeof b.t === "string")));
  await assert.rejects(api.lecture("9.99"), isErr("not_found"));
  if (first.workOrderId) {
    const { chapter } = await api.chapter(lecture.chapterId);
    const wo = chapter.sections.flatMap((s) => s.workOrders).find((w) => w.id === first.workOrderId)!;
    assert.equal(wo.lectureId, first.id);
  }
});

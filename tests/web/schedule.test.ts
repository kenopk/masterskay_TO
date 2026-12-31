// §14: без повторов фото, «Пройти наряд заново», расписание открытия/закрытия работ — демо-сервер (MockApi) ведёт себя
// как сервер (tests/server/test_photos_schedule.py). Время — через инъекцию часов (без ожидания).
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { openExam } from "./exam-open.ts";
import { MockApi, MemoryKV, DEMO_STUDENT, DEMO_TEACHER } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { legacyBank } from "./legacy.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { AnswerResult, AttemptView, ChapterDetail, Response, TaskBundle, WorkOrderCard } from "../../web/src/api/types.ts";
import { solve } from "../../web/src/core/solve.ts";
import { instanceOf, trackedKv } from "./instance.ts";
import { choosePhoto } from "../../web/src/core/photos.ts";
import { addDays, fmtMsk, fmtMskAt, mskTomorrowAt, parseMsk } from "../../web/src/core/msk.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";
import { LOCKS } from "../../web/src/api/mock-server.ts";

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = legacyBank(JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8")));   // правка 30.12: механика §14 — на живом банке, разложенном в прежние работы (tests/web/legacy.ts)
  rmSync(out, { recursive: true, force: true });   // раунд C: не оставлять папки в /tmp
});

const isErr = (code: string) => (e: unknown) => e instanceof ApiError && e.code === code;
const bundle = (x: unknown) => { assert.ok(x && typeof x === "object" && "attempt" in x, "ожидалось задание"); return x as TaskBundle; };
function respond(a: AttemptView, ok: boolean) {
  const key = bank.answers[a.task.key]!;
  const t = bank.tasks[a.task.key]!;
  const i = instanceOf(t, a);   // правка 31.12: из хранилища демо (tests/web/instance.ts)
  const inst = t.instances[i]!;
  const pz = Object.fromEntries((inst.photos ?? []).map((p) => [p, bank.zones[p] ?? []]));
  return solve(a.task.engine, a.payload as Record<string, any>, key[i]!, ok, inst.photo ? bank.zones[inst.photo] ?? [] : [], pz);
}
/** Проходит наряд верно; возвращает фото по порядку показа. */
async function playWo(api: MockApi, runId: number): Promise<string[]> {
  const shown: string[] = [];
  for (let guard = 0; guard < 600; guard++) {
    const nx = await api.next(runId);
    if ("done" in nx) return shown;
    if (nx.attempt.photo) shown.push(nx.attempt.photo.id);
    const ok = respond(nx.attempt, true);
    for (const p of ok.inspect) await api.inspect(nx.attempt.id, p);
    for (const q of ok.locate ?? []) await api.locate(nx.attempt.id, q.x, q.y);
    const r = (await api.answer(nx.attempt.id, ok.response as Response, [])) as AnswerResult;
    assert.equal(r.result, "correct", nx.attempt.task.key);
  }
  throw new Error("наряд не закрылся");
}
const woCard = (ch: ChapterDetail, id: string): WorkOrderCard => ch.sections.flatMap((s) => s.workOrders).find((w) => w.id === id)!;

test("§14 время по Москве: формат ДД.ММ.ГГГГ ЧЧ:ММ независимо от браузера, разбор ввода", () => {
  assert.equal(fmtMsk("2026-12-25T06:00:00Z"), "25.12.2026 09:00");
  assert.equal(fmtMskAt("2026-12-31T21:30:00Z"), "01.01.2027 в 00:30");
  assert.equal(parseMsk("25.12.2026 9:00"), "2026-12-25T06:00:00Z");
  assert.equal(parseMsk("01.01.2027"), "2026-12-31T21:00:00Z");
  assert.equal(parseMsk("31.02.2027 10:00"), null);
  assert.equal(parseMsk("2027-01-01"), null);
  assert.equal(addDays("2026-12-25T06:00:00Z", 2), "2026-12-27T06:00:00Z");
  assert.equal(mskTomorrowAt(new Date("2026-12-23T22:30:00Z"), 9), "2026-12-25T06:00:00Z", "в Москве уже 24-е — завтра 25-е");
});

test("§14.1а выбор экземпляра: случайно среди невиденных фото; всё видено — наименее давно показанное с отметкой", async () => {
  const t = bank.tasks["ch1/wo-1.3/t1"]!;
  const base = { key: t.key, variant: 17, variantMap: t.variantMap, instances: t.instances.map((_, i) => i), photoOf: (i: number) => t.instances[i]?.photo ?? null };
  const first = await choosePhoto({ ...base, seen: new Map() });
  assert.equal(first.repeat, false);
  const firstPhotos = new Set<string>();
  for (let k = 0; k < 30; k++) firstPhotos.add(t.instances[(await choosePhoto({ ...base, seen: new Map() })).instance]!.photo!);
  assert.ok(firstPhotos.size > 1, "ничего не видел — фото случайное, не по варианту");
  const seen = new Map([[t.instances[first.instance]!.photo!, "2026-12-20T10:00:00Z"]]);
  for (let k = 0; k < 20; k++) {
    const second = await choosePhoto({ ...base, seen });
    assert.equal(second.repeat, false);
    assert.notEqual(t.instances[second.instance]!.photo, t.instances[first.instance]!.photo);
  }
  const all = new Map<string, string>([...new Set(t.instances.map((x) => x.photo!))].map((p, k) => [p, `2026-12-20T10:${String(10 + k).padStart(2, "0")}:00Z`] as const));
  const oldest = [...all.entries()].sort((a, z) => (a[1] < z[1] ? -1 : 1))[0]![0];
  all.set(oldest, "2026-12-19T00:00:00Z");
  const rep = await choosePhoto({ ...base, seen: all });
  assert.equal(rep.repeat, true);
  assert.equal(t.instances[rep.instance]!.photo, oldest);
});

test("§14.1–14.2 «Пройти заново»: ни одного повторного фото, пока они есть; журнал — первая сдача; лимит; счётчик повторов", async (tc) => {
  // у 1.1/t9 (плата МК) фото в общей базе прибавляются: на время теста оставляем 3 фото, чтобы 4-е прохождение дало повтор
  const T11 = "ch1/wo-1.1/t9";   // раунд B: кристаллы (t1) переехали в 1.1/1.2 — берём фото-задание платы МК
  const lockPct = LOCKS.pct;   // §17 закрытие на 80 % проверяет lock.test.ts; здесь — механика «Пройти заново»
  LOCKS.pct = 101;
  tc.after(() => { LOCKS.pct = lockPct; });
  const saved = { inst: bank.tasks[T11]!.instances, ans: bank.answers[T11]!, vmap: bank.tasks[T11]!.variantMap };
  const keep = [...new Set(saved.inst.map((x) => x.photo))].slice(0, 3);
  const idx = saved.inst.map((x, i) => (keep.includes(x.photo) ? i : -1)).filter((i) => i >= 0);
  bank.tasks[T11]!.instances = idx.map((i) => saved.inst[i]!);
  bank.answers[T11] = idx.map((i) => saved.ans[i]!);
  bank.tasks[T11]!.variantMap = saved.vmap.map((v, k) => (idx.includes(v) ? idx.indexOf(v) : k % idx.length));
  // раунд 3: в 1.3 добавлены серии и другие фото-задания (по 4 фото за раз) — на 4 прохождения без повторов
  // базы mb пока не хватает; механизм проверяем на прежних пяти фото-заданиях наряда
  const R3 = /\/(mbsr1|mbsr2|iosr|mbwhat|iowhat|mbtag|iocount|compare|diesr|diewhat|diecmp|diecount|mbchip|mbnb|mbbus|mcucmp)$/;
  const wos = bank.chapters[0]!.workOrders.filter((w) => w.id === "wo-1.3" || w.id === "wo-1.1");
  const savedTasks = wos.map((w) => w.tasks);
  for (const w of wos) w.tasks = w.tasks.filter((k) => !R3.test(k));
  tc.after(() => {
    Object.assign(bank.tasks[T11]!, { instances: saved.inst, variantMap: saved.vmap }); bank.answers[T11] = saved.ans;
    wos.forEach((w, i) => { w.tasks = savedTasks[i]!; });
  });
  let now = new Date("2026-12-23T09:00:00Z");
  const api = new MockApi({ bank, kv: trackedKv(), seed: true, now: () => now });
  await api.register({ group: "52-55", last: "Новый", first: "Студент", middle: null, login: "novy", password: "Гайка-Шпиль-7" });
  const seenAll: string[] = [];
  // наряд 1.3: пять заданий на фото (общие базы mb/socket) — 4 прохождения без единого повтора
  const r1 = (await api.startWorkOrder("wo-1.3")).run;
  // ошибка на первом задании с фото: тот же экземпляр (то же фото) — не новый показ; возврат после 3 ошибок — другое фото
  // (раскладка 31.12: в прежней wo-1.3 первым может оказаться вопрос без фото)
  let first = 1;
  while (!bundle(await api.openTask(r1.id, first)).attempt.photo) first++;
  const o = bundle(await api.openTask(r1.id, first));
  let aid = o.attempt.id;
  let res: AnswerResult | null = null;
  for (let k = 0; k < 3; k++) {
    const w = respond(bundle(await api.openTask(r1.id, first)).attempt, false);
    res = (await api.answer(aid, w.response as Response, [])) as AnswerResult;
    if (res.retry) { assert.equal(bundle(await api.openTask(r1.id, first)).attempt.photo?.id, o.attempt.photo?.id); aid = res.retry.attemptId; }
  }
  assert.equal(res!.requeued, true);
  seenAll.push(o.attempt.photo!.id);
  seenAll.push(...(await playWo(api, r1.id)));
  assert.equal(new Set(seenAll).size, seenAll.length, "в первом прохождении фото не повторяются (и возврат — другим фото)");
  const firstPct = (await api.run(r1.id)).run.firstTryPct;
  for (const pass of [2, 3, 4]) {
    now = new Date(now.getTime() + 3600_000);
    const { run } = await api.retakeWorkOrder("wo-1.3");
    assert.equal(run.pass, pass);
    assert.equal((await api.retakeWorkOrder("wo-1.3")).run.id, run.id, "повтор запроса — то же прохождение");
    assert.equal((await api.startWorkOrder("wo-1.3")).run.id, run.id);
    seenAll.push(...(await playWo(api, run.id)));
  }
  assert.equal(new Set(seenAll).size, seenAll.length, "за 4 прохождения ни одного одинакового фото");
  await assert.rejects(api.retakeWorkOrder("wo-1.3"), isErr("conflict"));
  const ch = (await api.chapter("ch1")).chapter;
  const c13 = woCard(ch, "wo-1.3");
  assert.equal(c13.firstTryPct, firstPct, "в журнале — результат первой сдачи");
  assert.deepEqual(c13.passes!.map((p) => [p.no, p.status]), [[1, "closed"], [2, "closed"], [3, "closed"], [4, "closed"]]);
  assert.deepEqual(c13.retake, { used: 3, limit: 3, left: 0, available: false });
  assert.equal((await api.startWorkOrder("wo-1.3")).run.status, "closed", "закрытый наряд не начинается сам заново");
  // наряд 1.1: у задания 1 (кристаллы) фото меньше, чем 4 прохождения — в 4-м повтор с отметкой для преподавателя
  const t11 = bank.tasks[T11]!;
  const nPhotos = new Set(t11.instances.map((x) => x.photo).filter(Boolean)).size;
  assert.ok(nPhotos < 4 && t11.instances.every((x) => x.photo), `в банке у 1.1/t9 теперь ${nPhotos} фото — подобрать другое задание для проверки повтора`);
  await playWo(api, (await api.startWorkOrder("wo-1.1")).run.id);
  for (let k = 0; k < 3; k++) { now = new Date(now.getTime() + 3600_000); await playWo(api, (await api.retakeWorkOrder("wo-1.1")).run.id); }
  const me = (await api.me())!.user;
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const card = await api.tStudent(me.id, "ch1");
  assert.ok(card.photos!.repeats >= 1);
  assert.ok(card.photos!.repeatTasks.includes(T11));
  assert.ok(card.photos!.seen >= new Set(seenAll).size);
  assert.ok(card.attempts.some((a) => a.photoRepeat && a.pass === 4));
  assert.ok(card.attempts.every((a) => !a.photoRepeat || a.taskKey === T11), "повтор только там, где фото не хватило");
  // преподаватель: «Пройти заново» — до 5 раз для группы
  const g = (await api.tGroups()).groups.find((x) => x.name === "52-55")!;
  const s1 = (await api.tSchedule(g.id, "ch1")).schedule;
  assert.deepEqual(s1.retakes, { value: null, default: 3, effective: 3, max: 10 });
  assert.equal((await api.tSetSchedule(g.id, "ch1", [], 5)).schedule.retakes.effective, 5);
  await assert.rejects(api.tSetSchedule(g.id, "ch1", [], 11), isErr("bad_request"));
  await api.logout();
  await api.login("novy", "Гайка-Шпиль-7");
  assert.equal((await api.retakeWorkOrder("wo-1.3")).run.pass, 5);
});

test("§14.3 расписание: откроется/закрыт, 403 closed, прогресс сохраняется, «для всех групп» и групповое", async () => {
  let now = new Date("2026-12-23T09:00:00Z");
  const api = new MockApi({ bank, kv: trackedKv(), seed: true, now: () => now });
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const g = (await api.tGroups()).groups.find((x) => x.name === "52-55")!;
  const opensAt = parseMsk("25.12.2026 09:00")!;
  const s = (await api.tSetSchedule(g.id, "ch1", [{ kind: "wo", target: "wo-1.3", state: "date", opensAt, closesAt: parseMsk("26.12.2026 18:00") }])).schedule;
  const row = s.rows.find((x) => x.target === "wo-1.3")!;
  assert.deepEqual(row.rule, { state: "date", opensAt: "2026-12-25T06:00:00Z", closesAt: "2026-12-26T15:00:00Z" });
  assert.equal(row.effective.state, "locked");
  await assert.rejects(api.tSetSchedule(g.id, "ch1", [{ kind: "wo", target: "wo-1.3", state: "date" }]), isErr("bad_request"));
  await assert.rejects(api.tSetSchedule(g.id, "ch1", [{ kind: "wo", target: "wo-1.3", state: "date", opensAt, closesAt: opensAt }]), isErr("bad_request"));
  await assert.rejects(api.tSetSchedule(99999, "ch1", [{ kind: "wo", target: "wo-1.3", state: "open" }]), isErr("forbidden"));
  // «для всех моих групп»: 1.1 закрыт, но у 53-55 — открыт (групповое главнее)
  await api.tSetSchedule("all", "ch1", [{ kind: "wo", target: "wo-1.1", state: "closed" }]);
  const g53 = (await api.tGroups()).groups.find((x) => x.name === "53-55")!;
  await api.tSetSchedule(g53.id, "ch1", [{ kind: "wo", target: "wo-1.1", state: "open" }]);
  await api.logout();
  await api.register({ group: "52-55", last: "Новый", first: "Студент", middle: null, login: "novy", password: "Гайка-Шпиль-7" });
  await assert.rejects(api.tSchedule("all", "ch1"), isErr("forbidden"));
  let ch = (await api.chapter("ch1")).chapter;
  assert.deepEqual(woCard(ch, "wo-1.3").access, { state: "locked", opensAt: "2026-12-25T06:00:00Z", closesAt: "2026-12-26T15:00:00Z" });
  assert.equal(woCard(ch, "wo-1.1").access!.state, "closed");
  assert.equal(woCard(ch, "wo-1.2").access!.state, "open");
  await assert.rejects(api.startWorkOrder("wo-1.3"), (e: unknown) => e instanceof ApiError && e.code === "closed" && e.status === 403
    && e.extra.opensAt === "2026-12-25T06:00:00Z" && e.message.includes("25.12.2026 в 09:00"));
  now = new Date("2026-12-25T06:00:00Z");
  const { run } = await api.startWorkOrder("wo-1.3");
  const o = bundle(await api.openTask(run.id, 1));
  const wrong = respond(o.attempt, false).response as Response;
  await api.saveDraft(o.attempt.id, wrong);
  // дата закрытия — посреди наряда: ни заданий, ни ответов; черновик сохранён
  now = new Date("2026-12-26T15:00:00Z");
  ch = (await api.chapter("ch1")).chapter;
  assert.equal(woCard(ch, "wo-1.3").access!.state, "closed");
  await assert.rejects(api.openTask(run.id, 1), isErr("closed"));
  await assert.rejects(api.next(run.id), isErr("closed"));
  await assert.rejects(api.saveDraft(o.attempt.id, null), isErr("closed"));
  await assert.rejects(api.answer(o.attempt.id, wrong, []), isErr("closed"));
  await assert.rejects(api.startWorkOrder("wo-1.3"), isErr("closed"));
  // открыли снова — продолжает с того же места
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  await api.tSetSchedule(g.id, "ch1", [{ kind: "wo", target: "wo-1.3", state: "open" }]);
  await api.logout();
  await api.login("novy", "Гайка-Шпиль-7");
  const back = bundle(await api.openTask(run.id, 1));
  assert.equal(back.attempt.id, o.attempt.id);
  assert.deepEqual(back.draft, wrong);
});

test("§14.3 аттестация: закрыта — не войти; закрыли во время сдачи — сдаётся сама с имеющимися ответами", async () => {
  let now = new Date("2026-12-23T09:00:00Z");
  const api = new MockApi({ bank, kv: trackedKv(), seed: true, now: () => now });
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const g = (await api.tGroups()).groups.find((x) => x.name === "52-55")!;
  await api.tSetSchedule(g.id, "ch1", [{ kind: "exam", target: "ch1", state: "closed" }]);
  await api.logout();
  await api.register({ group: "52-55", last: "Новый", first: "Студент", middle: null, login: "novy", password: "Гайка-Шпиль-7" });
  await assert.rejects(api.attestationJoin("ch1"), isErr("closed"));
  const card = (await api.chapters()).chapters.find((c) => c.id === "ch1")!;
  assert.equal(card.attestation.access!.state, "closed");
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  await api.tSetSchedule(g.id, "ch1", [{ kind: "exam", target: "ch1", state: "open" }]);
  await api.logout();
  await api.login("novy", "Гайка-Шпиль-7");
  const { exam } = await api.attestationJoin("ch1");
  const o = bundle(await api.openTask(exam.runId, 1));
  const ok = respond(o.attempt, true);
  for (const p of ok.inspect) await api.inspect(o.attempt.id, p);
  for (const q of ok.locate ?? []) await api.locate(o.attempt.id, q.x, q.y);
  await api.saveDraft(o.attempt.id, ok.response as Response);
  now = new Date("2026-12-23T09:05:00Z");
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  await api.tSetSchedule(g.id, "ch1", [{ kind: "exam", target: "ch1", state: "closed" }]);
  now = new Date("2026-12-23T09:07:00Z");
  await api.tGroupTable(g.id, "ch1");                     // любой запрос — и кабинет тоже
  await api.logout();
  await api.login("novy", "Гайка-Шпиль-7");
  const st = await api.attestation(exam.id);
  assert.ok(st.result);
  assert.equal(st.result!.correct, 1);
  assert.equal(new Date(st.result!.finishedAt!).getTime(), Date.parse("2026-12-23T09:05:00Z"), "дата сдачи = момент закрытия");
});

test("§14.3 демо-сид: у 53-55 наряды 1.5–1.8 откроются по одному в 2 дня с завтрашнего дня 9:00 МСК", async () => {
  const now = new Date("2026-12-23T12:00:00Z");
  const api = new MockApi({ bank, kv: trackedKv(), seed: true, now: () => now });
  await api.login(DEMO_STUDENT.login, DEMO_STUDENT.password);
  const ch = (await api.chapter("ch1")).chapter;
  const exp = ["2026-12-24T06:00:00Z", "2026-12-26T06:00:00Z", "2026-12-28T06:00:00Z", "2026-12-30T06:00:00Z"];
  ["wo-1.5", "wo-1.6", "wo-1.7", "wo-1.8"].forEach((id, k) => {
    const w = woCard(ch, id);
    if (!w?.taskCount) return;
    assert.deepEqual(w.access, { state: "locked", opensAt: exp[k], closesAt: null }, id);
  });
  assert.equal(woCard(ch, "wo-1.1").access!.state, "open");
});

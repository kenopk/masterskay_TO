// §26 (31.12.2026): аттестация по расписанию без кода, устный ответ — третья оценка, итог 20/30/50, капча — демо-сервер
// ведёт себя как сервер (tests/server/test_round_oral.py); итог считается по общим случаям tests/fixtures/grading-cases.json.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, DEMO_STUDENT, DEMO_TEACHER } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { Challenge } from "../../web/src/api/types.ts";
import { capHint, capLine, finalOf, gradingOf, howTotal, labPct, loadGrading, oralPct, oralText, pctToPoints, pointsOf, scaleText, totalText, DEFAULT_GRADING } from "../../web/src/core/grading.ts";
import { MemoryKV as KV2, STORE_KEY } from "../../web/src/api/mock.ts";
import { leadingZeroBits, powOk, solvePow } from "../../web/src/core/pow.ts";
import { examAccessText, fmtMskUntil } from "../../web/src/core/msk.ts";
import { answerOk, inside } from "../../web/src/api/mock-captcha.ts";
import { openExam, execOf } from "./exam-open.ts";

const CASES = JSON.parse(readFileSync(new URL("../fixtures/grading-cases.json", import.meta.url), "utf8")) as {
  grading: typeof DEFAULT_GRADING; final: { name: string; lab: number | null; exam: number | null; oral: Record<string, unknown> | null; expect: Record<string, unknown> }[];
  lab: { name: string; works: { status: string; firstTryPct: number | null }[]; expect: number | null }[];
  pctToPoints: [number, number][]; oralPct: [number, number][]; scaleText: string; howTotal: string[] };
let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8"));
  rmSync(out, { recursive: true, force: true });
});
const isErr = (code: string) => (e: unknown) => e instanceof ApiError && e.code === code;

test("§26 итог: те же случаи, что у сервера (grading-cases.json)", () => {
  for (const c of CASES.final) {
    const f = finalOf(c.lab, c.exam, c.oral as never, CASES.grading);
    const o = f.oral;
    const got = { status: f.status, totalPct: f.totalPct, grade: f.grade, enteredPoints: o.enteredPoints, countedPoints: o.countedPoints,
      capPoints: o.capPoints, labPoints: o.labPoints, examPoints: o.examPoints, countedPct: o.countedPct, capped: o.capped,
      oralText: oralText(f), totalText: totalText(f), hint: capHint(f), capLine: capLine(f) };
    assert.deepEqual(got, c.expect, c.name);
  }
  for (const w of CASES.lab) assert.equal(labPct(w.works), w.expect, w.name);
  assert.deepEqual(loadGrading({ weights: { lab: "x" } }).weights, DEFAULT_GRADING.weights);
  // §26.4: перевод балла, миграция %, текст «Как считается итог» — те же, что у сервера
  const g = loadGrading(CASES.grading);
  assert.deepEqual(g, DEFAULT_GRADING);
  for (const [pct, pts] of CASES.pctToPoints) assert.equal(pctToPoints(g, pct), pts, String(pct));
  for (const [pts, pct] of CASES.oralPct) assert.equal(oralPct(g, pts), pct, String(pts));
  assert.equal(scaleText(g), CASES.scaleText);
  assert.deepEqual(howTotal(g), CASES.howTotal);
  assert.deepEqual(howTotal(gradingOf(finalOf(80, 80, null, g))), CASES.howTotal, "кабинет берёт настройки из ChapterFinal.rules");
  assert.equal(pointsOf(g, null), 2);
  assert.deepEqual(loadGrading({ oral: { max: 5, toPct: [[5, 100], [3, 50], [0, 10]] } }).oral.toPct, [[5, 100], [3, 50], [0, 10]]);
  assert.deepEqual(loadGrading({ oral: { max: "пять", toPct: [[5, "сто"]] } }).oral, DEFAULT_GRADING.oral);
});

test("§26 веса — из bank.demo.json → grading (копия server/grading.json)", () => {
  assert.deepEqual(bank.grading?.weights, { lab: 20, exam: 30, oral: 50 });
  assert.deepEqual(bank.grading?.oral, { max: 5, toPct: [[5, 100], [4, 80], [3, 60], [2, 40], [1, 20], [0, 0]] });
  assert.ok((bank.captcha?.items.length ?? 0) > 50, "пары «фото × деталь» для вопроса капчи");
  assert.ok(["verified", "checked"].includes(bank.captcha!.tier));
});

test("§26 «Откроется 09.09.2027 в 15:00» / «Идёт до 16:00» / «Закрыта» / «Откроет преподаватель»", () => {
  const now = new Date("2027-09-09T12:30:00Z");   // 15:30 МСК
  assert.equal(examAccessText({ state: "locked", opensAt: "2027-09-09T12:00:00Z", closesAt: "2027-09-09T13:00:00Z" }, now), "Откроется 09.09.2027 в 15:00");
  assert.equal(examAccessText({ state: "open", opensAt: "2027-09-09T12:00:00Z", closesAt: "2027-09-09T13:00:00Z" }, now), "Идёт до 16:00");
  assert.equal(fmtMskUntil("2027-09-10T13:00:00Z", now), "10.09.2027 в 16:00");
  assert.equal(examAccessText({ state: "closed", opensAt: null, closesAt: "2027-09-09T13:00:00Z" }, now), "Закрыта");
  assert.equal(examAccessText({ state: "locked", opensAt: null, closesAt: null }, now), "Откроет преподаватель");
});

test("§26 демо: расписание аттестации с датой и временем по Москве, закрытие сдаёт начатую", async () => {
  let now = new Date("2027-09-09T11:00:00Z");
  const api = new MockApi({ bank, kv: new MemoryKV(), seed: true, now: () => now });
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const g = (await api.tGroups()).groups.find((x) => x.name === "52-55")!;
  await assert.rejects(api.tSetSchedule(g.id, "ch1", [{ kind: "exam", target: "ch1", state: "date", opensAt: "2027-09-09T12:00:00Z", closesAt: "2027-09-09T12:00:00Z" }]), isErr("bad_request"));
  const r = await api.tSetSchedule(g.id, "ch1", [{ kind: "exam", target: "ch1", state: "date", opensAt: "2027-09-09T12:00:00Z", closesAt: "2027-09-09T13:00:00Z" }]);
  assert.deepEqual(r.schedule.rows.find((x) => x.kind === "exam")!.effective, { state: "locked", opensAt: "2027-09-09T12:00:00Z", closesAt: "2027-09-09T13:00:00Z" });
  await api.logout();
  await api.register({ group: "52-55", last: "Новый", first: "Студент", middle: null, login: "novy", password: "Гайка-Шпиль-7" });
  await assert.rejects(api.attestationJoin("ch1"), (e: unknown) => e instanceof ApiError && e.code === "closed" && /09\.09\.2027 в 15:00/.test(e.message));
  now = new Date("2027-09-09T12:10:00Z");
  const ex = (await api.attestationJoin("ch1")).exam;
  assert.equal(ex.closesAt, "2027-09-09T13:00:00.000Z");
  assert.equal((await api.chapters()).chapters.find((c) => c.id === "ch1")!.attestation.inProgress, ex.id);
  now = new Date("2027-09-09T13:05:00Z");
  const card = (await api.chapters()).chapters.find((c) => c.id === "ch1")!;
  assert.equal(card.attestation.access!.state, "closed");
  const got = await api.attestation(ex.id);
  assert.ok(got.result, "сдана автоматически");
  assert.equal((await execOf(api)((s) => s.st.examAttempts.find((e) => e.id === ex.id)!.finishedAt)), "2027-09-09T13:00:00.000Z");
});

test("§26 демо: устный ответ — не выше меньшей из лаб и аттестации, «не ответил» аннулирует, снять — ждёт", async () => {
  const api = new MockApi({ bank, kv: new MemoryKV(), seed: true });
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const t = await api.tGroupTable("all", "ch1");
  assert.ok(t.rows.every((r) => r.final), "итог в каждой строке таблицы");
  const statuses = new Set(t.rows.map((r) => r.final!.status));
  assert.ok(statuses.has("waiting_oral") && statuses.has("annulled") && statuses.has("ready"), [...statuses].join(","));
  assert.ok(t.rows.some((r) => r.final!.oral.capped), "в демо есть устная выше лаб/аттестации — учтено меньше");
  const demo = t.rows.find((r) => r.student.login === DEMO_STUDENT.login)!;
  // §26.4: балл 0..5 целый; прежнее поле pct — 400
  for (const bad of [{ points: 6 }, { points: -1 }, { points: 4.5 }, { points: "4" as unknown as number }, { pct: 90 } as unknown as { points: number }])
    await assert.rejects(api.tSetOral(demo.student.id, "ch1", bad), (e: unknown) => e instanceof ApiError && e.code === "bad_request" && e.extra.field === "points", JSON.stringify(bad));
  const r1 = await api.tSetOral(demo.student.id, "ch1", { points: 5 });
  const g = loadGrading(bank.grading);
  const cap = Math.min(pointsOf(g, r1.final.labPct), pointsOf(g, r1.final.examPct));
  assert.equal(r1.final.oral.capPoints, cap);
  assert.deepEqual([r1.final.oral.enteredPoints, r1.final.oral.countedPoints, r1.final.oral.countedPct], [5, cap, oralPct(g, cap)]);
  if (cap < 5) assert.match(r1.hint!, /не может быть выше.*введено 5, учтено/);
  const r0 = await api.tSetOral(demo.student.id, "ch1", { points: 0 });
  assert.deepEqual([r0.final.oral.countedPoints, r0.final.oral.countedPct, r0.final.oral.capped], [0, 0, false]);
  const r2 = await api.tSetOral(demo.student.id, "ch1", { points: null, noAnswer: true, comment: "не пришёл" });
  assert.equal(r2.final.status, "annulled");
  const prof = (await api.tStudentProfile(demo.student.id)).profile.chapters[0]!;
  assert.equal(prof.total.status, "annulled");
  assert.equal(prof.total.grade, null);
  assert.ok(prof.workOrders.some((w) => w.status !== "not_started"), "данные не удалены");
  const r3 = await api.tSetOral(demo.student.id, "ch1", { points: null });
  assert.equal(r3.final.status, "waiting_oral");
  const hist = (await api.tStudent(demo.student.id, "ch1")).account!.history.map((h) => h.text);
  assert.ok(hist.some((x) => /не ответил/.test(x)) && hist.some((x) => /отметка снята/.test(x)), hist.join(" | "));
  assert.ok(hist.some((x) => /Устный ответ \(глава 1\): 5 из 5/.test(x)), hist.join(" | "));
  const csv = await (await api.tExportFile!("all", "ch1", "grades")).text();
  assert.match(csv, /Устно;Итог/);
  await api.logout();
  await api.login(DEMO_STUDENT.login, DEMO_STUDENT.password);
  const mine = (await api.myProfile()).profile.chapters[0]!;
  assert.equal(mine.final!.status, "waiting_oral");
});

test("§26 демо: аттестация без правила закрыта; после «Открыть сейчас» — одна попытка на открытие", async () => {
  const api = new MockApi({ bank, kv: new MemoryKV(), seed: false });
  await api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: null, login: "ivanov", password: "Гайка-Шпиль-7" });
  await assert.rejects(api.attestationJoin("ch1"), (e: unknown) => e instanceof ApiError && e.code === "closed" && /откроет преподаватель/.test(e.message));
  await openExam(api, "52-55");
  const ex = (await api.attestationJoin("ch1")).exam;
  await api.attestationFinish(ex.id);
  await assert.rejects(api.attestationJoin("ch1"), isErr("conflict"));
  assert.equal((await api.chapters()).chapters.find((c) => c.id === "ch1")!.attestation.available, false);
  await openExam(api, "52-55");   // закрыли и открыли снова — новое открытие, новая попытка
  await execOf(api)((s) => { const r = s.st.schedule.find((x) => x.kind === "exam")!; r.at = "2030-01-01T00:00:00Z"; });
  const ex2 = (await api.attestationJoin("ch1")).exam;
  assert.notEqual(ex2.id, ex.id);
});

test("§26 капча: доказательство работы (Web Crypto) — то же правило, что у сервера", async () => {
  assert.equal(leadingZeroBits(new Uint8Array([0, 0x0f, 0xff])), 12);
  assert.equal(leadingZeroBits(new Uint8Array([0x80])), 0);
  const nonce = await solvePow("abc", 8);
  assert.ok(await powOk("abc", nonce, 8));
  // тот же вызов на сервере: python3 server/captcha.py pow_ok — проверяем перекрёстно известной парой
  const py = execFileSync("python3", ["-I", "-c", `import sys; sys.path.insert(0, '.'); from server import captcha; print(captcha.pow_ok('abc', '${nonce}', 8), captcha.solve('xyz', 10))`],
    { cwd: new URL("../..", import.meta.url).pathname }).toString().trim().split(" ");
  assert.equal(py[0], "True");
  assert.ok(await powOk("xyz", py[1]!, 10));
  assert.ok(inside(0.3, 0.3, [[0.2, 0.2], [0.4, 0.2], [0.4, 0.5], [0.2, 0.5]]));
  assert.ok(answerOk({ zones: [[[0.2, 0.2], [0.4, 0.2], [0.4, 0.5]]], alt: "12" }, { text: " 12 " }));
  assert.ok(!answerOk({ zones: [[[0.2, 0.2], [0.4, 0.2], [0.4, 0.5]]], alt: "12" }, { x: 0.9, y: 0.9 }));
});

test("§26 капча в демо: без доказательства — captcha_failed; 3 неверных пароля — вопрос по фото; ответ текстом пускает", async () => {
  const api = new MockApi({ bank, kv: new MemoryKV(), seed: false, captcha: true, powBits: 6 });
  const solveCh = async (ch: Challenge, answer?: { text: string }) => ({ id: ch.id, nonce: await solvePow(ch.id, ch.bits), ...(answer ? { answer } : {}) });
  await assert.rejects(api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: null, login: "ivanov", password: "Гайка-Шпиль-7" }), isErr("captcha_failed"));
  let ch = (await api.authChallenge("register")).challenge;
  assert.equal(ch.question, null);
  await api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: null, login: "ivanov", password: "Гайка-Шпиль-7", proof: await solveCh(ch) });
  await api.logout();
  for (let k = 0; k < 3; k++) {
    ch = (await api.authChallenge("login", "ivanov")).challenge;
    await assert.rejects(api.login("ivanov", "Неверный-пароль-1", await solveCh(ch)), isErr("bad_credentials"));
  }
  ch = (await api.authChallenge("login", "ivanov")).challenge;
  assert.ok(ch.question, "при подозрении — вопрос");
  assert.equal(ch.question!.kind, "photo");
  assert.match(ch.question!.ask, /^Отметь на фото: /);
  assert.match(ch.question!.alt.ask, /^Сколько будет /);
  assert.ok(!JSON.stringify(ch).includes("zones"), "зон в вызове нет");
  // без ответа — captcha_wrong и новый вопрос
  const e = await api.login("ivanov", "Гайка-Шпиль-7", await solveCh(ch)).catch((x: unknown) => x);
  assert.ok(e instanceof ApiError && e.code === "captcha_wrong");
  const ch2 = (e as ApiError).extra.challenge as Challenge;
  const m = /Сколько будет (\S+) плюс (\S+)\?/.exec(ch2.question!.alt.ask)!;
  const W = ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять", "десять"];
  const sum = W.indexOf(m[1]!) + W.indexOf(m[2]!);
  const ok = await api.login("ivanov", "Гайка-Шпиль-7", await solveCh(ch2, { text: String(sum) }));
  assert.equal(ok.user.login, "ivanov");
});

test("§26.4 демо: прежние устные 0..100 % в хранилище → балл по порогам (как миграция v10 сервера)", async () => {
  const kv = new KV2();
  const api = new MockApi({ bank, kv, seed: true });
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const t0 = await api.tGroupTable("all", "ch1");
  assert.ok(t0.rows.some((r) => r.final?.oral.status === "graded"), "в демо есть устные оценки");
  // старый формат: enteredPct вместо enteredPoints
  const raw = JSON.parse(kv.getItem(STORE_KEY)!);
  assert.ok((raw.orals as { noAnswer: boolean }[]).filter((o) => !o.noAnswer).length >= 2, "в хранилище несколько устных оценок");
  const pcts = [90, 78, 30];
  let k = 0;
  for (const o of raw.orals as Record<string, unknown>[]) {
    if (o.noAnswer) { o.enteredPct = null; delete o.enteredPoints; continue; }
    o.enteredPct = pcts[k++ % pcts.length]; delete o.enteredPoints;
  }
  kv.setItem(STORE_KEY, JSON.stringify(raw));
  const t1 = await api.tGroupTable("all", "ch1");
  const after = JSON.parse(kv.getItem(STORE_KEY)!).orals as { enteredPoints: number | null; legacyPct?: number | null; noAnswer: boolean; enteredPct?: number }[];
  assert.ok(after.every((o) => o.enteredPct === undefined), "старое поле убрано");
  const want: Record<number, number> = { 90: 5, 78: 4, 30: 2 };
  for (const o of after) if (!o.noAnswer) assert.equal(o.enteredPoints, want[o.legacyPct!], String(o.legacyPct));
  assert.ok(t1.rows.filter((r) => r.final?.oral.status === "graded").every((r) => [5, 4, 2].includes(r.final!.oral.enteredPoints!)));
});

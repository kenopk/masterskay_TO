// §24 (правка 31.12): ФИО только буквами, правило паролей — в браузере (core/policy.ts) и в демо-сервере.
// Общие случаи с сервером — tests/fixtures/policy-cases.json (tests/server/test_policy.py).
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MockApi, MemoryKV, DEMO_STUDENT, DEMO_TEACHER, STORE_KEY } from "../../web/src/api/mock.ts";
import { LEGACY_DEMO_PASSWORDS, SEED_PASSWORD } from "../../web/src/api/mock-seed.ts";
import { pwHash } from "../../web/src/api/mock-server.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import { nameProblem, normalizeName, passwordMessage, passwordProblems, setCommonPasswords, tempPassword, commonPasswordsLoaded } from "../../web/src/core/policy.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
const CASES = JSON.parse(readFileSync(`${ROOT}tests/fixtures/policy-cases.json`, "utf8")) as {
  passwords: { pw: string; login: string | null; names: (string | null)[]; problems: string[] }[];
  names: { in: string; norm: string; ok: boolean; message: string | null }[];
};
const COMMON = readFileSync(`${ROOT}server/data/common-passwords.txt`, "utf8");
let miniBank: DemoBank;
before(() => {
  setCommonPasswords(COMMON);
  miniBank = { version: "t", chapters: [], tasks: {}, photos: {}, zones: {}, errors: {}, plan: [] } as unknown as DemoBank;
});
const PW = "Гайка-Шпиль-7";
const isErr = (code: string, field?: string) => (e: unknown) => e instanceof ApiError && e.code === code && (field === undefined || (e.extra as { field?: string }).field === field);

test("общие случаи (как server/policy.py)", () => {
  assert.ok(commonPasswordsLoaded());
  for (const c of CASES.passwords) assert.deepEqual(passwordProblems(c.pw, c.login, c.names), c.problems, c.pw);
  for (const c of CASES.names) {
    assert.equal(normalizeName(c.in), c.norm, c.in);
    assert.equal(nameProblem(c.in, "Фамилия"), c.message, c.in);
  }
});

test("тексты без внутренних кодов; первичный пароль проходит правило", () => {
  assert.equal(passwordMessage(["length", "upper"]), "Пароль — не короче 8 символов; не хватает: заглавной буквы.");
  for (const code of ["common", "sequence", "repeat", "personal", "edges"] as const) assert.doesNotMatch(passwordMessage([code]), /common|sequence|repeat|personal|edges/);
  for (let i = 0; i < 200; i++) {
    const p = tempPassword(Math.random, "ivanov", ["Иванов", "Иван"]);
    assert.equal(p.length, 10);
    assert.deepEqual(passwordProblems(p, "ivanov", ["Иванов", "Иван"]), []);
    assert.doesNotMatch(p, /[0O1lIio]/);
  }
});

test("демо: регистрация — ФИО только буквами, SQLi/XSS в ФИО отклоняются, пароль по правилу", async () => {
  const api = new MockApi({ bank: miniBank, kv: new MemoryKV(), seed: false });
  const body = { group: "52-55", last: "Иванов", first: "Иван", middle: null as string | null, login: "ivanov", password: PW };
  const payloads = ["4545", "Иванов2", "Анна_Мария", "<script>alert(1)</script>", "x'); DROP TABLE user;--", "' OR '1'='1", "=HYPERLINK(1)"];
  for (const bad of payloads) {
    await assert.rejects(api.register({ ...body, last: bad }), isErr("bad_request", "name.last"), bad);
    await assert.rejects(api.register({ ...body, first: bad }), isErr("bad_request", "name.first"), bad);
    await assert.rejects(api.register({ ...body, middle: bad }), isErr("bad_request", "name.middle"), bad);
  }
  for (const [pw, code] of [["Abcdefg1", "special"], ["abcdef1!", "upper"], ["Ab1!", "length"], ["Qwerty123!", "common"], ["Password1!", "common"],
    ["Йцукен-фыва1", "sequence"], ["Zz9!zzzz", "repeat"], ["Ivanov-2007!", "personal"]] as const) {
    await assert.rejects(api.register({ ...body, password: pw }), (e: unknown) => isErr("bad_request", "password")(e) && ((e as ApiError).extra.problems as string[]).includes(code), pw);
  }
  const { user } = await api.register({ ...body, last: "  римский -  Корсаков ", first: "О’Нил", middle: "Ёжиков" });
  assert.deepEqual(user.name, { last: "римский-Корсаков", first: "О'Нил", middle: "Ёжиков" });
});

test("демо: то же правило для смены пароля, ссылки сброса и пароля от преподавателя; первичный пароль", async () => {
  const kv = new MemoryKV();
  const api = new MockApi({ bank: miniBank, kv, seed: false });
  await api.register({ group: "52-55", last: "Ёлкина", first: "Анна", middle: null, login: "elkina", password: PW });
  await assert.rejects(api.changePassword(PW, "Elkina-2026!"), isErr("bad_request", "newPassword"));
  await assert.rejects(api.changePassword(PW, "Password1!"), isErr("bad_request", "newPassword"));
  await api.changePassword(PW, "Винт-Шуруп-8");
  // преподаватель (вручную создаём учётку преподавателя в хранилище демо без сида)
  const st = JSON.parse(kv.getItem(STORE_KEY)!);
  st.users.push({ id: 9001, login: "teacher", role: "teacher", name: { last: "Демо", first: "Преподаватель", middle: null }, groupId: null,
    pw: await pwHash(DEMO_TEACHER.password), blocked: false, createdAt: new Date().toISOString(), lastLoginAt: null, failed: 0, lockedUntil: null,
    variants: {}, mustChange: false, teacherPwAt: null, teacherPwBy: null });
  kv.setItem(STORE_KEY, JSON.stringify(st));
  await api.login("teacher", DEMO_TEACHER.password);
  const sid = st.users.find((u: { login: string }) => u.login === "elkina").id as number;
  await assert.rejects(api.tSetPassword(sid, "elkina-123"), isErr("bad_request", "password"));
  await assert.rejects(api.tSetPassword(sid, "Anna-Elkina-1"), (e: unknown) => isErr("bad_request", "password")(e) && ((e as ApiError).extra.problems as string[]).includes("personal"));
  await api.tSetPassword(sid, "Болт-Гайка-9");
  const g = st.groups[0].id as number;
  const { created } = await api.tAddStudents(g, [{ last: "Петров", first: "Пётр" }]);
  assert.deepEqual(passwordProblems(created[0]!.tempPassword), []);
  await assert.rejects(api.tAddStudents(g, [{ last: "Петров1", first: "Пётр" }]), isErr("bad_request", "students.0.last"));
  await assert.rejects(api.tUpdateStudent(sid, { last: "<b>x</b>" }), isErr("bad_request", "name.last"));
  const link = await api.tResetLink(sid);
  await api.logout();
  await assert.rejects(api.resetPassword(link.token, "Anna-Elkina-1"), isErr("bad_request", "newPassword"));
  await api.resetPassword(link.token, "Шайба-Болт-4");   // ссылка не сгорела от ошибки
});

test("демо-входы: новые пароли проходят правило; старое хранилище с прежним паролем входит кнопкой", async () => {
  for (const [p, login, names] of [[DEMO_STUDENT.password, "student", []], [DEMO_TEACHER.password, "teacher", ["Демо", "Преподаватель"]], [SEED_PASSWORD, "belova.aa", ["Белова", "Анна"]]] as const)
    assert.deepEqual(passwordProblems(p, login, [...names]), [], p);
  const kv = new MemoryKV();
  const api = new MockApi({ bank: miniBank, kv, seed: false });
  await api.register({ group: "53-55", last: "Демо", first: "Студент", middle: null, login: "student", password: PW });
  const st = JSON.parse(kv.getItem(STORE_KEY)!);
  st.users[0].pw = await pwHash(LEGACY_DEMO_PASSWORDS.student);   // как в браузере до §24
  st.session = null;
  kv.setItem(STORE_KEY, JSON.stringify(st));
  const { user } = await api.demoLogin!("student");
  assert.equal(user.login, "student");
  await api.logout();
  await api.login("student", DEMO_STUDENT.password);              // пароль заменён на новый
  await assert.rejects(api.login("student", LEGACY_DEMO_PASSWORDS.student), isErr("bad_credentials"));
});

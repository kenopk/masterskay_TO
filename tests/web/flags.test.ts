// §25 (31.12.2026): место флага («1.1 · задание 15»), ссылка на попытку, счётчики по видам и работам, флаг «возможный
// скриншот» (детектор без ложных срабатываний на обычный ввод), валидация и лимиты событий в демо, место в ведомости.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, DEMO_TEACHER, STORE_KEY } from "../../web/src/api/mock.ts";
import { DemoServer, FLAG_LIMITS, expandStore, pwHash } from "../../web/src/api/mock-server.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { ShotVia } from "../../web/src/api/types.ts";
import { ShotDetector, SHOT_DEDUP_MS, isMacPlatform } from "../../web/src/core/shot.ts";
import type { KeyLike } from "../../web/src/core/shot.ts";
import { flagLines, placeLabel } from "../../web/src/core/flags.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
const PW = "Гайка-Шпиль-7";
let bank: DemoBank;
let tmp = "";
before(() => {
  tmp = mkdtempSync(join(tmpdir(), "ksik-flags-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--content", join(ROOT, "tests/fixtures/content"), "--out", join(tmp, "b")], { cwd: ROOT, stdio: "pipe" });
  bank = JSON.parse(readFileSync(join(tmp, "b", "bank.demo.json"), "utf8"));
});
after(() => { if (tmp) rmSync(tmp, { recursive: true, force: true }); });

// ---------------------------------------------------------------- детектор «возможного скриншота»
function detector(mac: boolean) {
  let t = 1_000_000;
  const got: ShotVia[] = [];
  const d = new ShotDetector((v) => got.push(v), { mac, now: () => t });
  const down = (key: string, code = "", mods: Partial<KeyLike> = {}) => d.keydown({ key, code, ...mods });
  const up = (key: string, code = "", mods: Partial<KeyLike> = {}) => d.keyup({ key, code, ...mods });
  return { d, got, down, up, wait: (ms: number) => { t += ms; } };
}

test("скриншот: обычный ввод, Shift+буквы, Ctrl+C/V, Alt+Tab, одна клавиша Win — без флага", () => {
  for (const mac of [false, true]) {
    const { d, got, down, up, wait } = detector(mac);
    for (const ch of "Привет, Мир 123") { down(ch, `Key${ch}`); up(ch, `Key${ch}`); }
    down("Shift", "ShiftLeft", { shiftKey: true }); down("S", "KeyS", { shiftKey: true }); up("S", "KeyS", { shiftKey: true }); up("Shift", "ShiftLeft");
    down("Control", "ControlLeft", { ctrlKey: true }); down("c", "KeyC", { ctrlKey: true }); up("c", "KeyC"); up("Control", "ControlLeft");
    down("Alt", "AltLeft", { altKey: true }); down("Tab", "Tab", { altKey: true }); d.blur(); wait(3000);
    down("Meta", "MetaLeft", { metaKey: true }); up("Meta", "MetaLeft"); d.blur(); wait(3000);   // Win — меню «Пуск»
    down("Shift", "ShiftLeft", { shiftKey: true }); down("#", "Digit3", { shiftKey: true }); up("Shift", "ShiftLeft");   // «№»/«#» без Cmd
    down("Meta", "MetaLeft", { metaKey: true }); down("Shift", "ShiftLeft", { metaKey: true, shiftKey: true });
    down("ArrowLeft", "ArrowLeft", { metaKey: true, shiftKey: true });   // Win+Shift+← (окно на другой монитор), фокус не уходит
    up("Shift", "ShiftLeft"); up("Meta", "MetaLeft"); wait(1500); d.blur();
    assert.deepEqual(got, [], mac ? "mac" : "win");
  }
});

test("скриншот: PrintScreen (только keyup), Win+Shift+S, потеря фокуса ≤ 1 с, Cmd+Shift+3/4/5; один флаг на сочетание", () => {
  const w = detector(false);
  w.up("PrintScreen", "PrintScreen");
  w.wait(SHOT_DEDUP_MS + 1);
  w.down("Meta", "MetaLeft", { metaKey: true }); w.down("Shift", "ShiftLeft", { metaKey: true, shiftKey: true });
  w.down("S", "KeyS", { metaKey: true, shiftKey: true }); w.d.blur();   // keydown S и потеря фокуса — один флаг
  w.wait(SHOT_DEDUP_MS + 1);
  w.down("Meta", "MetaLeft", { metaKey: true }); w.down("Shift", "ShiftLeft", { metaKey: true, shiftKey: true });
  w.wait(800); w.d.blur();   // система съела S, окно «Ножниц» забрало фокус
  w.wait(SHOT_DEDUP_MS + 1);
  w.down("Shift", "ShiftLeft", { shiftKey: true }); w.down("Meta", "MetaLeft", { metaKey: true, shiftKey: true });
  w.wait(1200); w.d.blur();   // позже 1 с — не считаем
  w.down("s", "KeyS", { metaKey: true, shiftKey: true, altKey: true });   // c Alt — другое сочетание
  assert.deepEqual(w.got, ["printscreen", "win_shift_s", "meta_shift_blur"]);
  const m = detector(true);
  m.down("Meta", "MetaLeft", { metaKey: true }); m.down("Shift", "ShiftLeft", { metaKey: true, shiftKey: true });
  m.down("$", "Digit4", { metaKey: true, shiftKey: true }); m.d.blur();
  m.wait(SHOT_DEDUP_MS + 1); m.down("%", "Digit5", { metaKey: true, shiftKey: true });
  m.wait(SHOT_DEDUP_MS + 1); m.down("#", "Digit3", { metaKey: true, shiftKey: true, ctrlKey: true });   // в буфер обмена
  m.wait(SHOT_DEDUP_MS + 1); m.down("S", "KeyS", { metaKey: true, shiftKey: true });   // на Mac Cmd+Shift+S — не снимок
  m.wait(SHOT_DEDUP_MS + 1); m.down("Meta", "MetaLeft", { metaKey: true }); m.down("Shift", "ShiftLeft", { metaKey: true, shiftKey: true }); m.d.blur();   // Cmd+Shift+Tab и т. п.
  assert.deepEqual(m.got, ["mac_shift_4", "mac_shift_5", "mac_shift_3"]);
  assert.equal(isMacPlatform({ userAgentData: { platform: "macOS" } }), true);
  assert.equal(isMacPlatform({ platform: "Win32" }), false);
});

// ---------------------------------------------------------------- подписи (= server/flags.py, server/journal.py)
test("подписи места и строки ведомости совпадают с сервером", () => {
  assert.equal(placeLabel("train", "1.1", "1", 15), "1.1 · задание 15");
  assert.equal(placeLabel("train", "1.2", "1", 3, 2), "1.2 · задание 3 · прохождение 2");
  assert.equal(placeLabel("exam", null, "1", 7), "Аттестация гл. 1 · вопрос 7");
  assert.equal(placeLabel("endless", null, "2", 4), "Тренировка гл. 2 · вопрос 4");
  assert.equal(placeLabel("train", "1.1", "1", null), "1.1 · место неизвестно");
  const golden = JSON.parse(readFileSync(join(ROOT, "tests/fixtures/journal-golden.json"), "utf8")) as { parts: Record<string, string> };
  const cm = Object.entries(golden.parts).filter(([k]) => k.startsWith("xl/comments")).map(([, v]) => v).join("");
  for (const line of flagLines("1.5", [{ kind: "copy", n: 3, nos: [4, 15, 22] }, { kind: "tab_hidden", n: 11, nos: [1, 2, 3, 5, 8, 9, 10, 12, 14] }, { kind: "paste", n: 2, nos: [] }]))
    assert.ok(cm.includes(line), line);
});

// ---------------------------------------------------------------- демо-сервер
async function world() {
  const kv = new MemoryKV();
  const api = new MockApi({ bank, kv, seed: false });
  const { user } = await api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: null, login: "ivanov", password: PW });
  return { kv, api, user };
}
async function asTeacher(kv: MemoryKV, api: MockApi) {
  const st = JSON.parse(kv.getItem(STORE_KEY)!);
  if (!st.users.some((u: { login: string }) => u.login === "teacher")) {
    st.users.push({ id: 9001, login: "teacher", role: "teacher", name: { last: "Демо", first: "Преподаватель", middle: null }, groupId: null,
      pw: await pwHash(DEMO_TEACHER.password), blocked: false, createdAt: new Date().toISOString(), lastLoginAt: null, failed: 0, lockedUntil: null,
      variants: {}, mustChange: false, teacherPwAt: null, teacherPwBy: null });
    kv.setItem(STORE_KEY, JSON.stringify(st));
  }
  await api.logout();
  await api.login("teacher", DEMO_TEACHER.password);
}

test("демо: место у флага, ссылка на попытку (и неотвеченную), счётчики, скриншот, ведомость", async () => {
  const { kv, api, user } = await world();
  const wo = bank.chapters[0]!.workOrders.find((w) => w.tasks.length >= 2)!;
  const { run } = await api.startWorkOrder(wo.id);
  const o = await api.openTask(run.id, 2);
  assert.ok("attempt" in o);
  const aid = o.attempt.id;
  const now = new Date().toISOString();
  await api.events(run.id, [{ kind: "copy", at: now, attemptId: aid }, { kind: "tab_hidden", at: now, attemptId: aid }, { kind: "tab_visible", at: now },
    { kind: "screenshot", at: now, attemptId: aid, data: { via: "printscreen" } }, { kind: "screenshot", at: now, attemptId: aid, data: { via: "win_shift_s" } },
    { kind: "copy", at: now, no: 1 }]);
  await asTeacher(kv, api);
  const d = await api.tStudent(user.id, "ch1");
  const shot = d.flags.find((f) => f.kind === "screenshot")!;
  assert.equal(d.flags.filter((f) => f.kind === "screenshot").length, 1, "одно сочетание — один флаг");
  assert.equal(shot.place!.label, `${wo.no} · задание 2`);
  assert.equal(shot.place!.attemptId, aid);
  assert.equal(shot.via, "printscreen");
  const one = d.flags.find((f) => f.kind === "copy" && f.place?.no === 1)!;
  assert.equal(one.place!.label, `${wo.no} · задание 1`);
  assert.equal(one.place!.attemptId, null, "задание 1 не открывалось — ссылки нет");
  assert.deepEqual(d.flagCounts!.all, { copy: 2, tab_hidden: 1, screenshot: 1 });
  assert.deepEqual(d.flagCounts!.works.map((w) => [w.label, w.total]), [[`Работа ${wo.no}`, 4]]);
  // просмотр попытки по ссылке — неотвеченная: без ответа, место как у флага
  const at = (await api.tAttempt(aid)).attempt;
  assert.equal(at.response, null);
  assert.equal(at.answered, false);
  assert.equal(at.place, `${wo.no} · задание 2`);
  // ведомость: строки флагов с номерами заданий (как у сервера, journal_flags)
  const st = expandStore(JSON.parse(kv.getItem(STORE_KEY)!));
  const jb = { ...bank, journal: { version: 1, lab: [wo.id], pr: [], final: ["ch1"] } } as DemoBank;   // работа — в столбце «Лаб №1»
  const srv = new DemoServer(st, jb, () => new Date());
  const model = await srv.exportJournal("all");
  const infos = model.groups.flatMap((g) => g.students.flatMap((x) => [...Object.values(x.pr), ...Object.values(x.lab)]));
  const withFlags = infos.find((x) => x.flags?.length);
  assert.ok(withFlags, "флаги в примечании ведомости");
  assert.deepEqual(withFlags!.flags!.find((f) => f.kind === "screenshot")!.nos, [2]);
});

test("демо: старые флаги без места — «место неизвестно», вход с двух устройств — «при входе»", async () => {
  const { kv, api, user } = await world();
  const st = JSON.parse(kv.getItem(STORE_KEY)!);
  st.flags.push({ userId: user.id, kind: "tab_hidden", at: "2026-12-20T10:00:00.000Z", count: 3, attemptId: null },
    { userId: user.id, kind: "two_devices", at: "2026-12-20T10:00:00.000Z", count: 2, attemptId: null });
  kv.setItem(STORE_KEY, JSON.stringify(st));
  await asTeacher(kv, api);
  const d = await api.tStudent(user.id, "ch1");
  assert.equal(d.flags.find((f) => f.kind === "tab_hidden")!.place!.label, "место неизвестно");
  assert.equal(d.flags.find((f) => f.kind === "two_devices")!.place!.label, "при входе");
  assert.equal(d.flagCounts!.all.tab_hidden, 3);
});

test("демо: валидация событий и лимиты (на прохождение — молча, на студента — 429)", async () => {
  const { api } = await world();
  const wo = bank.chapters[0]!.workOrders.find((w) => w.tasks.length >= 2)!;
  const { run } = await api.startWorkOrder(wo.id);
  const now = new Date().toISOString();
  const bad = (e: unknown) => e instanceof ApiError && e.code === "bad_request";
  for (const ev of [{ kind: "screenshot", at: now }, { kind: "screenshot", at: now, data: { via: "x" } }, { kind: "hack", at: now }, { kind: "copy", at: now, no: -1 }])
    await assert.rejects(api.events(run.id, [ev as never]), bad);
  const old = FLAG_LIMITS.perRun;
  FLAG_LIMITS.perRun = 3;
  try {
    const r = await api.events(run.id, Array.from({ length: 6 }, () => ({ kind: "tab_hidden" as const, at: now })));
    assert.equal(r.stored, 3);
  } finally { FLAG_LIMITS.perRun = old; }
  await api.events(run.id, Array.from({ length: 200 }, () => ({ kind: "copy" as const, at: now })));
  await assert.rejects(api.events(run.id, Array.from({ length: 200 }, () => ({ kind: "copy" as const, at: now }))), (e: unknown) => e instanceof ApiError && e.code === "rate_limited");
});

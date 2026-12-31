// Правка 30.12 (structure-round; CONTRACT §23) в демо: глава из двух работ — миграция прогресса в localStorage
// (applyMerges, зеркало server/merge.py), предмет в цифре шапки (headerPhoto), порядок «лекции выше работ».
// Банки: tests/fixtures/content (до) и tests/fixtures/make_merged_content.py (после: wo-1.3 влита в wo-1.2).
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, DEMO_STUDENT, DEMO_TEACHER, STORE_KEY } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import type { AttemptView, RunState } from "../../web/src/api/types.ts";
import { solve } from "../../web/src/core/solve.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";
import { chapterHeader, DEFAULT_HEADER } from "../../web/src/ui/poster.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
let oldBank: DemoBank, newBank: DemoBank, liveBank: DemoBank;
let tmp = "";
before(() => {
  tmp = mkdtempSync(join(tmpdir(), "ksik-struct-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--content", "tests/fixtures/content", "--out", join(tmp, "old")], { cwd: ROOT, stdio: "pipe" });
  execFileSync("python3", ["-I", "tests/fixtures/make_merged_content.py", join(tmp, "c"), "--header"], { cwd: ROOT, stdio: "pipe" });
  execFileSync("python3", ["-I", "tools/build_bank.py", "--content", join(tmp, "c"), "--out", join(tmp, "new")], { cwd: ROOT, stdio: "pipe" });
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", join(tmp, "live")], { cwd: ROOT, stdio: "pipe" });
  oldBank = JSON.parse(readFileSync(join(tmp, "old", "bank.demo.json"), "utf8"));
  newBank = JSON.parse(readFileSync(join(tmp, "new", "bank.demo.json"), "utf8"));
  liveBank = JSON.parse(readFileSync(join(tmp, "live", "bank.demo.json"), "utf8"));
});
after(() => { if (tmp) rmSync(tmp, { recursive: true, force: true }); });

function inst(bank: DemoBank, a: AttemptView): number {
  const t = bank.tasks[a.task.key]!;
  return t.instances.findIndex((x) => samePayload(x.payload, a.payload) && (x.photo ?? null) === (a.photo?.id ?? null) && (x.title ?? t.title) === a.task.title);
}
async function play(api: MockApi, bank: DemoBank, runId: number, stopAfter = Infinity): Promise<RunState | null> {
  for (let g = 0; g < 400 && g < stopAfter; g++) {
    const nx = await api.next(runId);
    if ("done" in nx) return nx.run;
    const a = nx.attempt;
    const i = inst(bank, a);
    const t = bank.tasks[a.task.key]!.instances[i]!;
    const pz = Object.fromEntries((t.photos ?? []).map((p) => [p, bank.zones[p] ?? []]));
    const { response, inspect, locate } = solve(a.task.engine, a.payload as Record<string, any>, bank.answers[a.task.key]![i]!, true, t.photo ? bank.zones[t.photo] ?? [] : [], pz);
    for (const p of inspect) await api.inspect(a.id, p);
    for (const q of locate ?? []) await api.locate(a.id, q.x, q.y);
    await api.answer(a.id, response as never, []);
  }
  return null;
}
const wosOf = async (api: MockApi) => (await api.chapter("ch1")).chapter.sections.flatMap((s) => s.workOrders);

test("§23.1 демо: слияние работ — прежние прохождения в архив, вход и экраны не ломаются, новая работа — заново", async () => {
  const kv = new MemoryKV();
  const a1 = new MockApi({ bank: oldBank, kv, seed: false });
  await a1.register({ group: "52-55", last: "Слиянов", first: "Тест", middle: null, login: "merge.s", password: "Гайка-Шпиль-7" });
  let { run } = await a1.startWorkOrder("wo-1.3");
  assert.equal((await play(a1, oldBank, run.id))?.status, "closed");
  ({ run } = await a1.startWorkOrder("wo-1.1"));
  await play(a1, oldBank, run.id);
  ({ run } = await a1.startWorkOrder("wo-1.2"));
  await play(a1, oldBank, run.id, 1);
  assert.deepEqual((await wosOf(a1)).map((w) => [w.id, w.status]), [["wo-1.1", "closed"], ["wo-1.2", "in_progress"], ["wo-1.3", "closed"]]);
  assert.equal((await wosOf(a1)).find((w) => w.id === "wo-1.3")!.lock?.locked, true);

  // тот же браузер (localStorage), новый банк
  const a2 = new MockApi({ bank: newBank, kv, seed: false });
  const me = await a2.me();
  assert.equal(me?.user.login, "merge.s", "сессия и учётка целы");
  const wos = await wosOf(a2);
  assert.deepEqual(wos.map((w) => [w.id, w.no, w.status]), [["wo-1.1", "1.1", "closed"], ["wo-1.2", "1.2", "not_started"]]);
  assert.equal(wos[1]!.taskCount, 4);
  assert.equal(wos[1]!.lock?.locked, false, "зачёт 80 % старой работы на новую не переносится");
  await a2.chapters();
  await a2.myProfile();
  ({ run } = await a2.startWorkOrder("wo-1.2"));
  assert.equal(run.total, 4);
  await assert.rejects(a2.startWorkOrder("wo-1.3"), (e: unknown) => e instanceof ApiError && e.status === 404);
  const store = JSON.parse(kv.getItem(STORE_KEY)!);
  assert.deepEqual(store.merges, ["test-merge-1"]);
  const archived = (store.runs as { workOrderId: string; archived?: boolean; mode: string }[]).filter((r) => r.mode === "train")
    .map((r) => [r.workOrderId, !!r.archived]).sort();
  assert.deepEqual(archived, [["wo-1.1", false], ["wo-1.2", false], ["wo-1.2", true], ["wo-1.3", true]]);

  // повторный запуск не архивирует новое прохождение
  const a3 = new MockApi({ bank: newBank, kv, seed: false });
  assert.equal((await wosOf(a3)).find((w) => w.id === "wo-1.2")!.status, "in_progress");
});

test("§23.1 демо: кабинет после слияния — история «Работы главы объединены», таблица и Excel", async () => {
  const kv = new MemoryKV();
  const a1 = new MockApi({ bank: oldBank, kv, seed: true, now: () => new Date("2026-12-30T10:00:00Z") });
  await a1.register({ group: "52-55", last: "Слиянов", first: "Тест", middle: null, login: "merge.t", password: "Гайка-Шпиль-7" });
  const { run } = await a1.startWorkOrder("wo-1.3");
  await play(a1, oldBank, run.id);
  const uid = (await a1.me())!.user.id;
  const a2 = new MockApi({ bank: newBank, kv, seed: true, now: () => new Date("2026-12-30T11:00:00Z") });
  await a2.logout();
  await a2.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const card = await a2.tStudent(uid, "ch1");
  const h = card.account.history.find((x) => x.action === "wo_merge");
  assert.ok(h, "в истории карточки есть слияние");
  // правка 31.12: прежние номера помечены и подписаны названием (номер 1.3 теперь у новой работы)
  assert.match(h!.text, /\(номера до объединения: [^)]*1\.3 «[^»]+» закрыта 100 %, зачтена 80 %/);
  const groups = await a2.tGroups();
  for (const g of groups.groups) await a2.tGroupTable(g.id, "ch1");
  const blob = await a2.tExportFile("all", "ch1", "xlsx");
  assert.ok(blob.size > 1000);
});

test("§23.3 headerPhoto: банк → глава → шапка; без поля — общий DDR4", async () => {
  const hp = newBank.chapters[0]!.headerPhoto!;
  assert.equal(hp.src, "media/headers/ch1-test.png");
  assert.deepEqual(hp.fit.band, [28, 0, 44, 50]);
  const api = new MockApi({ bank: newBank, kv: new MemoryKV(), seed: false });
  await api.register({ group: "52-55", last: "Шапкин", first: "Тест", middle: null, login: "head.s", password: "Гайка-Шпиль-7" });
  const ch = (await api.chapter("ch1")).chapter;
  assert.deepEqual(ch.headerPhoto, hp);
  assert.deepEqual(chapterHeader(ch.headerPhoto).img, { src: hp.src, alt: "", cls: "cut-hp", fit: hp.fit });
  assert.equal(chapterHeader(ch.headerPhoto).credit.author, "Тест Тестов");
  assert.equal(chapterHeader(null).img.src, DEFAULT_HEADER.src);
  assert.equal(chapterHeader(undefined).credit.license, "CC BY-SA 4.0");
  const old = new MockApi({ bank: oldBank, kv: new MemoryKV(), seed: false });
  await old.register({ group: "52-55", last: "Шапкин", first: "Тест", middle: null, login: "head.o", password: "Гайка-Шпиль-7" });
  assert.equal((await old.chapter("ch1")).chapter.headerPhoto, null);
});

test("structure-round п. 2: на экране главы лекции выше работ", () => {
  const src = readFileSync(join(ROOT, "web/src/screens/student.ts"), "utf8");
  const body = src.slice(src.indexOf("export async function chapterScreen"), src.indexOf("function shortStatus"));
  const app = body.slice(body.lastIndexOf("c.root.append(ribbon"));
  assert.ok(app.indexOf('"lec-h"') > 0 && app.indexOf('"wo-h"') > app.indexOf('"lec-h"'), "секция «Лекции» добавляется раньше «Работы»");
  const css = readFileSync(join(ROOT, "web/styles/app.css"), "utf8");
  assert.doesNotMatch(css, /\.ch-(lec|wo)\s*\{[^}]*order\s*:/, "CSS не переставляет блоки обратно");
});

test("structure-round п. 1, 5: в живом банке работы главы 1 — как в chapter.json (1.1, 1.2, 1.3…), журнал Лаб №N = работа 1.N, ПР пусто", () => {
  const ch = liveBank.chapters.find((c) => c.id === "ch1")!;
  const real = ch.workOrders.filter((w) => w.tasks.length);
  // правка 31.12: список работ читается из content (сейчас wo-1.9, wo-1.10, wo-1.11), номер — по позиции
  const listed = (JSON.parse(readFileSync(join(ROOT, "content/chapter-1/chapter.json"), "utf8")) as { workOrders: string[] }).workOrders.map((f) => f.replace(/\.json$/, ""));
  assert.ok(listed.length >= 3 && listed[2] === "wo-1.11", "работа 1.3 = wo-1.11");
  assert.deepEqual(real.map((w) => [w.id, w.no]), listed.map((id, k) => [id, `1.${k + 1}`]));
  const j = (liveBank as unknown as { journal: { lab: string[]; pr: string[] } }).journal;
  assert.deepEqual(j.lab, listed, "Лаб №1…№N = работы главы по порядку");
  assert.deepEqual(j.pr, []);
  // ссылки аттестации и тренировки — только на задания существующих работ
  const keys = new Set(ch.workOrders.flatMap((w) => w.tasks));
  for (const k of [...(ch.attestation?.tasks ?? []), ...(ch.endless?.tasks ?? [])])
    if (/\/wo-/.test(k)) assert.ok(keys.has(k), `ссылка ${k} ведёт в существующую работу`);
  // карта переноса: все цели существуют, старых работ в главе нет
  if (ch.merge) {
    for (const [src, dst] of Object.entries(ch.merge.workOrders)) {
      assert.ok(real.some((w) => w.id === dst), `${src} → ${dst}`);
      if (src !== dst) assert.ok(!ch.workOrders.some((w) => w.id === src), `${src} убрана из главы`);
    }
    for (const dst of Object.values(ch.merge.tasks)) assert.ok(keys.has(dst), dst);
  }
});

test("§23.1 демо-сид на живом банке (большие работы 1.1–1.3): демо-студент, лимит 54-55 на 1.1 и «позже срока», хранилище влезает", async () => {
  const kv = new MemoryKV();
  const api = new MockApi({ bank: liveBank, kv, seed: true, now: () => new Date("2026-12-30T12:00:00Z") });
  await api.login(DEMO_STUDENT.login, DEMO_STUDENT.password);
  const wos = await wosOf(api);
  // правка 31.12: работы после второй (1.3 = wo-1.11) у демо-студента не начаты
  assert.deepEqual(wos.slice(0, 2).map((w) => [w.id, w.status]), [["wo-1.9", "closed"], ["wo-1.10", "in_progress"]]);
  assert.ok(wos.length >= 3 && wos.slice(2).every((w) => w.status === "not_started"), JSON.stringify(wos.map((w) => [w.id, w.status])));
  assert.equal(wos[0]!.lock?.locked, true, "1.1 закрыта без ошибок — зачтена");
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const g = (await api.tGroups()).groups.find((x) => x.name === "54-55")!;
  const lim = (await api.tTimeLimits(g.id, "ch1")).limits.rows.find((r) => r.target === "wo-1.9")!;
  assert.ok(lim.minutes! >= 15, "лимит на 1.1 у 54-55");
  const tab = await api.tGroupTable(g.id, "ch1");
  assert.ok(tab.rows.filter((r) => (r.cells["wo-1.9"]?.time?.overMin ?? 0) > 0).length >= 2, "двое сдали 1.1 позже срока");
  assert.ok(tab.rows.some((r) => r.cells["wo-1.10"]?.status === "closed"), "кто-то закрыл обе работы");
  // правка 31.12: работа 1.3 (wo-1.11) в демо начата у сильных студентов (уровни 5–6); самый сильный закрыл все работы главы
  const all = await Promise.all((await api.tGroups()).groups.map((x) => api.tGroupTable(x.id, "ch1")));
  const c13 = all.flatMap((t) => t.rows.map((r) => r.cells["wo-1.11"]?.status));
  assert.ok(c13.filter((x) => x === "in_progress").length >= 3, `1.3 в демо: ${c13.join(",")}`);
  assert.equal(c13.filter((x) => x === "closed").length, 1, "1.3 закрыл один (пример «глава пройдена»)");
  const raw = kv.getItem(STORE_KEY)!;
  assert.ok(raw.length < 4_600_000, `демо-хранилище ${raw.length} символов`);
  assert.deepEqual(JSON.parse(raw).merges, [liveBank.chapters[0]!.merge!.id], "слияние отмечено применённым (сид уже на новом банке)");
});

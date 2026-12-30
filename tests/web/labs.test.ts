// Раунд «Лабы и интерактив»: разметка текста, подписи нарядов, факты стенда, перевод «двоичная → HEX», выбор
// экземпляра серии без повтора фото, демо-API: место неисправности, серия, порядок, построй кадр.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import type { AnswerResult, AttemptView, Response } from "../../web/src/api/types.ts";
import { parseRich, plainRich, woName } from "../../web/src/core/text.ts";
import { splitFact } from "../../web/src/api/mock-server.ts";
import { hexBinText } from "../../web/src/core/takt.ts";
import { choosePhoto } from "../../web/src/core/photos.ts";
import { solve } from "../../web/src/core/solve.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8"));
  rmSync(out, { recursive: true, force: true });   // раунд C: не оставлять папки в /tmp
});

test("разметка: **жирный**, _курсив_, вложенность; CPU_FAN — не курсив", () => {
  assert.deepEqual(parseRich("Ответ в **_HEX_** — шестнадцатеричной"), [
    { text: "Ответ в " }, { text: "HEX", italic: true, bold: true }, { text: " — шестнадцатеричной" }]);
  assert.deepEqual(parseRich("Найди колодку CPU_FAN и SYS_FAN."), [{ text: "Найди колодку CPU_FAN и SYS_FAN." }]);
  assert.deepEqual(parseRich("это _важно_, да"), [{ text: "это " }, { text: "важно", italic: true }, { text: ", да" }]);
  assert.equal(plainRich("Байт **0x41** (_HEX_)"), "Байт 0x41 (HEX)");
});

test("подпись работы (бывший «наряд», правка 29.12): номер → «Работа 1.3», строка «Лаба 1» — как есть", () => {
  assert.equal(woName("1.3"), "Работа 1.3");
  assert.equal(woName("1.3", true), "работа 1.3");
  assert.equal(woName("1.3", "acc"), "работу 1.3");
  assert.equal(woName("Лаба 1"), "Лаба 1");
  assert.equal(woName("Лаба 2", true), "Лаба 2");
});

test("факт стенда: «Чем · Должно быть · Есть · Почему» → поля таблицы", () => {
  assert.deepEqual(splitFact("Чем: мультиметр · Должно быть: 5 В · Есть: 3,29 В: питание с 3.3V · Почему: мало"),
    { tool: "мультиметр", expect: "5 В", actual: "3,29 В: питание с 3.3V", why: "мало" });
  assert.deepEqual(splitFact("Провод идёт на D0."), {});
});

test("E-HEX-BIN: перевод двоичного числа студента по тетрадам", () => {
  const t = hexBinText("00101101");
  assert.match(t, /0010 = 2, 1101 = D, ответ 0x2D/);
});

test("серия: экземпляр свежий, только если не видено ни одно его фото", async () => {
  const photos = [["a", "b"], ["c", "d"]];
  const o = { key: "k", variant: 1, variantMap: Array(100).fill(0), instances: [0, 1], photoOf: (i: number) => photos[i]![0]!, photosOf: (i: number) => photos[i]! };
  const got = new Set<number>();
  for (let k = 0; k < 2; k++) got.add((await choosePhoto({ ...o, seen: new Map(), rand: () => k })).instance);
  assert.deepEqual([...got].sort(), [0, 1], "ничего не видено — любой экземпляр (случайно)");
  for (let k = 0; k < 20; k++) assert.equal((await choosePhoto({ ...o, seen: new Map([["b", "2026-12-20"]]) })).instance, 1);
});

/** Номер экземпляра по показанному заданию (как respond в api.test.ts). */
function instOf(a: AttemptView): number {
  const t = bank.tasks[a.task.key]!;
  return t.instances.findIndex((x) => samePayload(x.payload, a.payload) && (x.photo ?? null) === (a.photo?.id ?? null) && (x.title ?? t.title) === a.task.title);
}

async function student(login = "petrov.p") {
  const api = new MockApi({ bank, kv: new MemoryKV(), seed: false });
  await api.register({ group: "52-55", last: "Петров", first: "Пётр", middle: null, login, password: "пароль-123" });
  return api;
}

async function openNo(api: MockApi, wo: string, no: number): Promise<AttemptView> {
  const { run } = await api.startWorkOrder(wo);
  const b = await api.openTask(run.id, no);
  assert.ok("attempt" in b);
  return b.attempt;
}
const noOf = (wo: string, id: string) => {
  const ch = bank.chapters.find((c) => c.workOrders.some((w) => w.id === wo))!;
  return ch.workOrders.find((w) => w.id === wo)!.tasks.indexOf(`${ch.id}/${wo}/${id}`) + 1;
};

test("демо: стенд — клик мимо «Здесь ошибки нет», в место неисправности — засчитывается; без места — E-DIAG-NOLOCATE", async () => {
  // ищем сценарий с местом неисправности на фото (у «скорость в программе» его нет)
  for (let k = 0; k < 30; k++) {
    const api = await student(`stud${k}`);
    const a = await openNo(api, "wo-1.2", 1);
    const key = bank.answers[a.task.key]![instOf(a)]!;
    if (!key.faultZones?.length) continue;
    for (const p of key.mustInspect) await api.inspect(a.id, p);
    const r1 = await api.answer(a.id, { cause: key.cause, action: key.action }, []) as AnswerResult;
    assert.equal(r1.errorCode, "E-DIAG-NOLOCATE");
    const aid = r1.retry!.attemptId;
    assert.deepEqual(await api.locate(aid, 0.02, 0.02), { hit: false, text: "Здесь ошибки нет" });
    const z = key.faultZones[0];
    const xs = z.poly.map((q: number[]) => q[0]), ys = z.poly.map((q: number[]) => q[1]);
    const hit = await api.locate(aid, (Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2);
    assert.equal(hit.hit, true);
    const r2 = await api.answer(aid, { cause: key.cause, action: key.action }, []) as AnswerResult;
    assert.equal(r2.result, "correct");
    return;
  }
  assert.fail("не нашёлся сценарий стенда с местом неисправности");
});

test("демо: серия Лабы 2 — верные отметки засчитаны, одна мимо → частично с вердиктами по шагам", async () => {
  const api = await student();
  const a = await openNo(api, "wo-1.10", noOf("wo-1.10", "lab2"));
  assert.equal(a.task.engine, "series");
  assert.ok((a.photos?.length ?? 0) >= 4, "в серии 4 фото");
  const key = bank.answers[a.task.key]![instOf(a)]!;
  const pz = Object.fromEntries((a.photos ?? []).map((p) => [p.id, bank.zones[p.id] ?? []]));
  const bad = solve("series", a.payload as Record<string, any>, key, false, [], pz).response;
  const r = await api.answer(a.id, bad as Response, []) as AnswerResult;
  assert.equal(r.result, "partial");
  const v = r.feedback.marks!.map((m) => m.verdict);
  assert.equal(v[v.length - 1], "miss");
  assert.ok(v.slice(0, -1).every((x) => x === "hit"));
  const good = solve("series", a.payload as Record<string, any>, key, true, [], pz).response;
  const r2 = await api.answer(r.retry!.attemptId, good as Response, []) as AnswerResult;
  assert.equal(r2.result, "correct");
  // соседние шаги — разные фото и разные вопросы
  const steps = (a.payload as { steps: { photo: number; title: string }[] }).steps;
  for (let i = 1; i < steps.length; i++) assert.ok(steps[i]!.photo !== steps[i - 1]!.photo || steps[i]!.title !== steps[i - 1]!.title);
});

test("демо: порядок и построй кадр UART", async () => {
  const api = await student();
  // порядок сборки без фото шагов — в наряде «Сборка» главы 2 (раунд 3: в Лабу 1 только с фото шагов)
  const o = await openNo(api, "wo-2.15", noOf("wo-2.15", "order"));
  const ok = bank.answers[o.task.key]![instOf(o)]!;
  const r = await api.answer(o.id, { order: [...ok.order].reverse() }, []) as AnswerResult;
  assert.notEqual(r.result, "correct");
  const api2 = await student();
  const u = await openNo(api2, "wo-1.2", noOf("wo-1.2", "uartbuild"));
  assert.equal(u.task.engine, "uartbuild");
  assert.match(u.task.title, /\*\*0x[0-9A-F]{2}\*\*/);
  const k = bank.answers[u.task.key]![instOf(u)]!;
  const data = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => ((k.byte >> i) & 1) as 0 | 1);
  const r1 = await api2.answer(u.id, { bits: [1, ...data, 1] }, []) as AnswerResult;
  assert.equal(r1.errorCode, "E-UART-START");
  const r2 = await api2.answer(r1.retry!.attemptId, { bits: [0, ...data, 1] }, []) as AnswerResult;
  assert.equal(r2.result, "correct");
});

test("§14.1а демо: 10 входов подряд в Лабу 1, Лабу 2 и 1.1 (открыл — вышел) → 10 разных первых фото; черновик держит фото", async () => {
  const api = await student("sidorov.s");
  const firstPhoto = (a: AttemptView): string => {
    const steps = (a.payload as { steps?: { photo: number }[] }).steps;
    return steps?.length && a.photos ? a.photos[steps[0]!.photo]!.id : a.photo!.id;
  };
  for (const wo of ["wo-1.9", "wo-1.10"]) {   // раунд B: в 1.3 (wo-1.1) первое задание теперь без фото — кристаллы ушли в 1.1/1.2
    const seen: string[] = [];
    let last: AttemptView | null = null;
    let runId = 0;
    for (let k = 0; k < 10; k++) {
      const { run } = await api.startWorkOrder(wo);
      if (runId) assert.equal(run.id, runId, "то же прохождение — прогресс не теряется");
      runId = run.id;
      const o = await api.openTask(run.id, 1);
      assert.ok("attempt" in o, wo);
      last = o.attempt;
      seen.push(firstPhoto(o.attempt));
      if (o.attempt.task.engine === "series") {   // правка 30.12: в серии все фото разные и у каждого есть вопрос
        const ids = (o.attempt.photos ?? []).map((p) => p.id);
        assert.equal(new Set(ids).size, ids.length, `${wo}: ${ids.join(", ")}`);
        assert.ok(ids.length >= 4, `${wo}: ${ids.length} фото`);
        const asked = new Set((o.attempt.payload as { steps: { photo: number }[] }).steps.map((st) => st.photo));
        assert.equal(asked.size, ids.length, `${wo}: вопросы не по всем фото`);
      }
    }
    const pool = new Set(bank.tasks[last!.task.key]!.instances.map((x) => {
      const st = (x.payload as { steps?: { photo: number }[] }).steps;
      return st?.length && x.photos ? x.photos[st[0]!.photo]! : x.photo!;
    }));
    assert.equal(new Set(seen).size, Math.min(10, pool.size), `${wo}: ${seen.join(", ")}`);
    // черновик — при новом входе то же фото
    await api.saveDraft(last!.id, { marks: [] } as never);
    const { run } = await api.startWorkOrder(wo);
    const o = await api.openTask(run.id, 1);
    assert.ok("attempt" in o);
    assert.equal(firstPhoto(o.attempt), seen[seen.length - 1], `${wo}: черновик сохраняет фото`);
  }
});

test("правка 30.12 демо: 10 входов в Лабу 1 и Лабу 2 → в каждой серии все фото разные (5 фото = 5 плат)", async () => {
  const api = await student("ivanova.m");
  for (const wo of ["wo-1.9", "wo-1.10"]) {
    let nSeries = 0;
    for (let k = 0; k < 10; k++) {
      const { run } = await api.startWorkOrder(wo);
      for (let no = 1; no <= run.total; no++) {
        const o = await api.openTask(run.id, no);
        if (!("attempt" in o) || o.attempt.task.engine !== "series") continue;
        nSeries++;
        const ids = (o.attempt.photos ?? []).map((p) => p.id);
        const want = wo === "wo-1.10" && !/diesr$/.test(o.attempt.task.key) ? 5 : 4;   // серия кристаллов — 4 снимка
        assert.equal(ids.length, want, `${wo} №${no}`);
        assert.equal(new Set(ids).size, want, `${wo} №${no}: ${ids.join(", ")}`);
        const asked = new Set((o.attempt.payload as { steps: { photo: number }[] }).steps.map((st) => st.photo));
        assert.equal(asked.size, want, `${wo} №${no}: вопросы не по всем фото`);
      }
    }
    assert.ok(nSeries >= 10, `${wo}: серий открыто ${nSeries}`);
  }
});

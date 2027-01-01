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

import { wholeWork } from "./instance.ts";

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = wholeWork(JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8")));   // §27: механика — на всей базе работы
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
  await api.register({ group: "52-55", last: "Петров", first: "Пётр", middle: null, login, password: "Гайка-Шпиль-7" });
  return api;
}

/** правка 30.12 (§23.1): прежний ключ «wo-1.2/t1» → его место после слияния работ (по карте переноса банка) → [работа, №]. */
function moved(old: string): [string, number] {
  const key = `ch1/${old}`;
  const ch = bank.chapters.find((c) => c.id === "ch1")!;
  const k = bank.tasks[key] ? key : ch.merge?.tasks[key] ?? key;
  const w = ch.workOrders.find((x) => x.tasks.includes(k))!;
  assert.ok(w, `задание ${old} есть в банке`);
  return [w.id, w.tasks.indexOf(k) + 1];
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
    const a = await openNo(api, ...moved("wo-1.2/t1"));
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
  const u = await openNo(api2, ...moved("wo-1.2/uartbuild"));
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
  // D (30.12): раньше тест ждал ровно min(10, пул) разных первых фото — на CI wo-1.10 дал 9 из 10: у серий фото
  // пересекаются, и при некоторых случайных выборах «полностью невиденные» экземпляры кончаются раньше 10-го входа —
  // тогда по §14.1а повтор законен. Теперь проверяется само правило §14.1а на каждом входе по состоянию «видел»
  // ДО входа (из хранилища демо), без зависимости от случайности: пока есть экземпляр, у которого не видено ни одно фото,
  // выбран именно такой (значит, первое фото новое); когда таких нет — экземпляр с наименьшим числом виденных фото.
  const kv = new MemoryKV();
  const api = new MockApi({ bank, kv, seed: false });
  await api.register({ group: "52-55", last: "Сидоров", first: "Семён", middle: null, login: "sidorov.s", password: "Гайка-Шпиль-7" });
  const seenNow = (): Set<string> => {
    const st = JSON.parse(kv.getItem("ksik-demo-v1") ?? "{}") as { photoSeen?: { photoId: string }[] };
    return new Set((st.photoSeen ?? []).map((x) => x.photoId));
  };
  const instPhotos = (x: { photos?: string[]; photo?: string | null }): string[] => x.photos?.length ? x.photos : x.photo ? [x.photo] : [];
  const firstPhoto = (a: AttemptView): string => {
    const steps = (a.payload as { steps?: { photo: number }[] }).steps;
    return steps?.length && a.photos ? a.photos[steps[0]!.photo]!.id : a.photo!.id;
  };
  for (const wo of ["wo-1.9", "wo-1.10"]) {   // раунд B: в 1.3 (wo-1.1) первое задание теперь без фото — кристаллы ушли в 1.1/1.2
    const seen: string[] = [];
    let last: AttemptView | null = null;
    let runId = 0;
    let freshEntries = 0;
    let no = 1;   // §29: в 1.1 задания вперемешку из корзин — берём первое задание прохождения с ≥ 4 экземплярами с разными фото
    for (let k = 0; k < 10; k++) {
      const before = seenNow();
      const { run } = await api.startWorkOrder(wo);
      if (runId) assert.equal(run.id, runId, "то же прохождение — прогресс не теряется");
      if (!runId) {
        const items = (JSON.parse(kv.getItem("ksik-demo-v1")!).runs as { id: number; items: { taskKey: string }[] }[]).find((x) => x.id === run.id)!.items;
        const leads = (key: string) => new Set(bank.tasks[key]!.instances.map((x) => instPhotos(x as never)[0]).filter(Boolean)).size;
        no = 1 + Math.max(0, items.findIndex((it) => leads(it.taskKey) >= 4));
      }
      runId = run.id;
      const o = await api.openTask(run.id, no);
      assert.ok("attempt" in o, wo);
      last = o.attempt;
      const shown = o.attempt.photos?.length ? o.attempt.photos.map((p) => p.id) : [o.attempt.photo!.id];
      const insts = bank.tasks[o.attempt.task.key]!.instances.map((x) => instPhotos(x as never)).filter((ps) => ps.length);
      const seenCount = (ps: string[]) => ps.filter((p) => before.has(p)).length;
      const minSeen = Math.min(...insts.map(seenCount));
      assert.equal(seenCount(shown), minSeen, `${wo} вход ${k + 1}: выбран не самый «невиденный» экземпляр`);
      if (minSeen === 0) {   // был полностью невиденный экземпляр — первое фото обязано быть новым
        assert.ok(!before.has(firstPhoto(o.attempt)), `${wo} вход ${k + 1}: первое фото уже видено`);
        assert.ok(!seen.includes(firstPhoto(o.attempt)), `${wo} вход ${k + 1}: повтор первого фото`);
        freshEntries++;
      } else {   // невиденных нет: среди равных по числу виденных — тот, чьё первое фото не видено (если такой есть)
        const leadOf = (x: { photos?: string[]; photo?: string | null; payload: unknown }) => {
          const st2 = (x.payload as { steps?: { photo: number }[] }).steps;
          return st2?.length && x.photos ? x.photos[st2[0]!.photo]! : x.photo ?? null;
        };
        const tie = bank.tasks[o.attempt.task.key]!.instances.filter((x) => instPhotos(x as never).length && seenCount(instPhotos(x as never)) === minSeen);
        if (tie.some((x) => { const l = leadOf(x as never); return l != null && !before.has(l); }))
          assert.ok(!before.has(firstPhoto(o.attempt)), `${wo} вход ${k + 1}: было невиденное первое фото`);
      }
      seen.push(firstPhoto(o.attempt));
      if (o.attempt.task.engine === "series") {   // правка 30.12: в серии все фото разные и у каждого есть вопрос
        const ids = (o.attempt.photos ?? []).map((p) => p.id);
        assert.equal(new Set(ids).size, ids.length, `${wo}: ${ids.join(", ")}`);
        assert.ok(ids.length >= 4, `${wo}: ${ids.length} фото`);
        const asked = new Set((o.attempt.payload as { steps: { photo: number }[] }).steps.map((st) => st.photo));
        assert.equal(asked.size, ids.length, `${wo}: вопросы не по всем фото`);
      }
    }
    // база не пустая: хотя бы первые 4 входа (по числу фото в серии) — гарантированно новые фото
    assert.ok(freshEntries >= 4, `${wo}: новых фото только ${freshEntries}`);
    assert.equal(new Set(seen.slice(0, freshEntries)).size, freshEntries, `${wo}: ${seen.join(", ")}`);
    // черновик — при новом входе то же фото
    await api.saveDraft(last!.id, { marks: [] } as never);
    const { run } = await api.startWorkOrder(wo);
    const o = await api.openTask(run.id, no);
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
        // правка 30.12: в слитых работах серии по 4 и по 5 фото (Лаба 2 — 5 плат, новые серии 1.2 — 4 платы) — главное: все разные и по каждому вопрос
        const want = ids.length;
        assert.ok(want >= 4, `${wo} №${no}: фото в серии ${want}`);
        if (/\/lab2$/.test(o.attempt.task.key)) assert.equal(want, 5, `${wo} №${no}: Лаба 2 — 5 плат`);
        assert.equal(new Set(ids).size, want, `${wo} №${no}: ${ids.join(", ")}`);
        const asked = new Set((o.attempt.payload as { steps: { photo: number }[] }).steps.map((st) => st.photo));
        assert.equal(asked.size, want, `${wo} №${no}: вопросы не по всем фото`);
      }
    }
    assert.ok(nSeries >= 10, `${wo}: серий открыто ${nSeries}`);
  }
});

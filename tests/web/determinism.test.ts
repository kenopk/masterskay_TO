// Правка 31.12: нестабильный navtimer «Дальше после наряда» (closeWo: wrong в одном прогоне из нескольких).
// 1) Сборка банка не зависит от PYTHONHASHSEED (зоны фото — по порядку id, а не множества).
// 2) Корень: экземпляр фото-задания демо-сервер выбирает случайно, а у двух экземпляров видимое может совпадать
//    (w1-t9: nano-gravitech-leds / …~2). Тест находил экземпляр по тексту и брал первый → «верный» ответ по чужому ключу.
//    Теперь экземпляр берётся из хранилища демо (tests/web/instance.ts) — проверяем на синтетической паре близнецов.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import type { AnswerResult, Response, TaskBundle } from "../../web/src/api/types.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";
import { solve } from "../../web/src/core/solve.ts";
import { attemptInstance } from "./instance.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
let tmp = "";
before(() => { tmp = mkdtempSync(join(tmpdir(), "ksik-det-")); });
after(() => { if (tmp) rmSync(tmp, { recursive: true, force: true }); });   // не оставлять папки в /tmp

function build(seed: string): Record<string, unknown> {
  const out = join(tmp, `b${seed}`);
  execFileSync("python3", ["-I", "tools/build_bank.py", "--content", "tests/fixtures/content", "--out", out], { cwd: ROOT, stdio: "pipe", env: { ...process.env, PYTHONHASHSEED: seed } });
  const b = JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8")) as Record<string, unknown>;
  delete b.builtAt;
  return b;
}

test("сборка банка детерминирована: разный PYTHONHASHSEED — тот же bank.demo.json (кроме builtAt), зоны по порядку id", () => {
  const first = build("1");
  for (const seed of ["2", "3", "4", "5"]) assert.equal(JSON.stringify(build(seed)), JSON.stringify(first), `PYTHONHASHSEED=${seed}`);
  const ids = Object.keys(first.zones as object);
  assert.deepEqual(ids, [...ids].sort());
});

test("экземпляр попытки — из хранилища демо: близнецы с разными ключами, случайный выбор второго — ответ верный", async () => {
  const bank = build("0") as unknown as DemoBank;
  const key = "ch1/wo-1.1/t1";   // label на фото: добавим второй экземпляр с тем же видом, но другим ключом
  const t = bank.tasks[key]!;
  assert.equal(t.engine, "label");
  const twin = structuredClone(t.instances[0]!);
  t.instances.push(twin);
  const k0 = bank.answers[key]![0] as { accept: Record<string, string[]> };
  const zs = Object.keys(k0.accept);
  assert.ok(zs.length >= 2);
  const k1 = structuredClone(k0);
  [k1.accept[zs[0]!], k1.accept[zs[1]!]] = [k0.accept[zs[1]!]!, k0.accept[zs[0]!]!];   // другой верный ответ
  bank.answers[key]!.push(k1);
  // выбор экземпляра (core/photos.ts randInt) всегда даёт индекс 1 — второй из близнецов
  const real = globalThis.crypto;
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: { subtle: real.subtle, getRandomValues: <T extends ArrayBufferView>(b: T) => { (b as unknown as Uint8Array)[0] = 1; return b; } } });
  try {
    const kv = new MemoryKV();
    const api = new MockApi({ bank, kv, seed: false });
    await api.register({ group: "52-55", last: "Иванов", first: "Иван", middle: null, login: "ivanov", password: "Гайка-Шпиль-7" });
    const { run } = await api.startWorkOrder("wo-1.1");
    const o = (await api.openTask(run.id, 1)) as TaskBundle;
    assert.equal(o.attempt.task.key, key);
    assert.equal(attemptInstance(kv, o.attempt.id), 1, "сервер выдал второй экземпляр");
    const bySig = t.instances.findIndex((x) => samePayload(x.payload, o.attempt.payload) && (x.photo ?? null) === (o.attempt.photo?.id ?? null));
    assert.equal(bySig, 0, "по видимому — первый из близнецов (так тест и ошибался)");
    const zones = bank.zones[t.instances[1]!.photo!] ?? [];
    const wrongWay = solve("label", o.attempt.payload as Record<string, any>, bank.answers[key]![0]!, true, zones);
    const rightWay = solve("label", o.attempt.payload as Record<string, any>, bank.answers[key]![1]!, true, zones);
    assert.notDeepEqual(wrongWay.response, rightWay.response);
    const r = (await api.answer(o.attempt.id, rightWay.response as Response, [])) as AnswerResult;
    assert.equal(r.result, "correct", "ключ экземпляра из хранилища — верный");
  } finally {
    Object.defineProperty(globalThis, "crypto", { configurable: true, value: real });
  }
});

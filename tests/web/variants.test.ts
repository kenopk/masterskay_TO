import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { H, pickReturn, returnVariant, studentVariant } from "../../web/src/core/variants.ts";

const fx = JSON.parse(readFileSync(new URL("../fixtures/hash-cases.json", import.meta.url), "utf8"));

test("H совпадает с Python (hash-cases.json)", async () => {
  for (const c of fx.cases) assert.equal(await H(c.s), c.H, c.s);
});

test("вариант студента в 1..100 и детерминирован", async () => {
  const a = await studentVariant("demo", "student", "ch1");
  assert.ok(a >= 1 && a <= 100);
  assert.equal(a, await studentVariant("demo", "student", "ch1"));
});

test("возвраты обходят все 100 вариантов без повторов", () => {
  const seen = new Set<number>();
  for (let k = 0; k < 100; k++) seen.add(returnVariant(47, k));
  assert.equal(seen.size, 100);
});

test("возврат берёт другой экземпляр, если он есть", () => {
  const map = Array.from({ length: 100 }, (_, i) => i % 3);
  const v = 1;
  const vk = pickReturn(v, map, new Set([map[v - 1]!]));
  assert.notEqual(map[vk - 1], map[v - 1]);
});

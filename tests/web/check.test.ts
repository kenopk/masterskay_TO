// Общие случаи проверки ответов: та же таблица гоняется в tests/server/test_checks.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { check } from "../../web/src/core/check.ts";

const fx = JSON.parse(readFileSync(new URL("../fixtures/check-cases.json", import.meta.url), "utf8"));

for (const c of fx.cases) {
  test(`check: ${c.name}`, () => {
    const ctx = { ...(c.photo ? fx.ctxPhoto : {}), inspected: c.inspected ?? [], ...(c.photos ? { photos: { p1: fx.ctxPhoto, p2: fx.ctxPhoto } } : {}) };
    const r = check(c.engine, c.payload, c.answer, c.response, ctx);
    assert.equal(r.result, c.expect.result);
    assert.equal(r.errorCode, c.expect.errorCode);
    assert.equal(r.score, c.expect.score);
    if (c.expect.marks) assert.deepEqual(r.marks?.map((m) => m.zoneId), c.expect.marks);
    for (const [k, v] of Object.entries(c.expect.pinout ?? {})) assert.deepEqual((r.pinout as Record<string, unknown>)[k], v, k);
    for (const [k, v] of Object.entries(c.expect.info ?? {})) assert.deepEqual((r.info as Record<string, unknown>)[k], v, k);   // движки 1.2 (§20)
  });
}

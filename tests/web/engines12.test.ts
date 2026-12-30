// Раунд B 30.12: движки работы 1.2 (CONTRACT.md §20) в демо: формулы ползунков = Python, отклик ТАКТ не раскрывает ответ,
// демо-API (MockApi) на мини-банке tests/fixtures/content + wo-1.12 (tests/fixtures/engines12): провода, ползунок, анализатор,
// осциллограмма, согласование, выводы модуля; свой порядок вариантов у студента; ответ словами для кабинета.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import type { AnswerResult, AttemptView, PayloadLogic, PayloadScope, PayloadWire, Response } from "../../web/src/api/types.ts";
import { adcCode, crystalModel, i2cModel, ohm } from "../../web/src/core/models12.ts";
import { ENGINES12, answerText12, feedback12, solve12, wireGroups } from "../../web/src/core/check12.ts";
import { shufflePayload } from "../../web/src/core/shuffle.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
const near = (a: number, b: number) => Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b)) || (a === Infinity && b === Infinity);

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-e12-"));
  try {
    execFileSync("python3", ["-I", "tests/fixtures/engines12/build.py", "--content", "tests/fixtures/content", "--out", out], { cwd: ROOT, stdio: "pipe" });
    bank = JSON.parse(readFileSync(join(out, "bank", "bank.demo.json"), "utf8"));
  } finally {
    rmSync(out, { recursive: true, force: true });   // не оставлять папки в /tmp
  }
});

test("формулы ползунков: TypeScript = Python (models12.json)", () => {
  const fx = JSON.parse(readFileSync(join(ROOT, "tests/fixtures/models12.json"), "utf8"));
  for (const c of fx.cases) {
    if (c.model === "i2c-pullup") {
      const m = i2cModel(c.x, c.params);
      for (const k of ["tr", "vol", "i"]) assert.ok(near(m[k as "tr"], c.out[k]), `${k} ${c.x}`);
      assert.equal(m.ok, c.out.ok);
    } else if (c.model === "crystal") {
      const m = crystalModel(c.x, c.params);
      assert.ok(near(m.cl, c.out.cl) && near(m.d, c.out.d));
    } else assert.equal(adcCode(c.x, c.params), c.out.code, `adc ${JSON.stringify(c.params)} ${c.x}`);
  }
  assert.equal(ohm(4700), "4,7 кОм");
  assert.equal(ohm(330), "330 Ом");
});

test("провода: группы по проводам, отклик 1-й ступени без названия цепи, со 2-й — цепь", () => {
  const p = { devices: [{ id: "a", kind: "mcu", pins: [{ id: "1" }, { id: "2" }] }, { id: "b", kind: "sensor", pins: [{ id: "1" }] }] };
  const { root } = wireGroups(p, [["a.1", "b.1"]]);
  assert.equal(root.get("a.1"), root.get("b.1"));
  assert.notEqual(root.get("a.2"), root.get("b.1"));
  const r = { result: "partial" as const, score: 0.5, errorCode: "E-WIRE-OPEN", info: { right: 3, total: 5, bad: ["SDA"] } };
  const l1 = feedback12("wire", r, 1, undefined, {}, {});
  assert.match(l1.text, /Верно 3 из 5 цепей/);
  assert.doesNotMatch(l1.text, /SDA/);
  assert.equal(l1.view.net, undefined);
  assert.equal(feedback12("wire", r, 2, undefined, {}, {}).view.net, "SDA");
  assert.match(feedback12("wire", r, 1, "Текст методиста.", {}, {}).text, /Текст методиста\./);
});

async function api(login = "petrov"): Promise<MockApi> {
  const a = new MockApi({ bank, kv: new MemoryKV(), seed: false });
  await a.register({ group: "52-55", last: "Петров", first: "Пётр", middle: null, login, password: "Гайка-Шпиль-7" });
  return a;
}
async function open(a: MockApi, no: number): Promise<AttemptView> {
  const { run } = await a.startWorkOrder("wo-1.12");
  const b = await a.openTask(run.id, no);
  assert.ok("attempt" in b);
  return b.attempt;
}
const keyOf = (att: AttemptView) => bank.answers[att.task.key]![0] as Record<string, any>;
const answer = async (a: MockApi, id: number, r: Response) => (await a.answer(id, r as Record<string, any>, [])) as AnswerResult;

test("демо: все задания wo-1.12 решаются по ключу, ответов в payload нет", async () => {
  assert.equal(Object.keys(ENGINES12).length, 6);
  const a = await api();
  for (let no = 1; no <= 14; no++) {
    const att = await open(a, no);
    const js = JSON.stringify(att.payload);
    for (const leak of ['"nets":', '"accept":', '"correct":', '"bridges":', '"acks":', '"addr":']) assert.ok(!js.includes(leak), `${no}: ${leak}`);
    const r = await answer(a, att.id, solve12(att.task.engine, att.payload as Record<string, any>, keyOf(att)) as Response);
    assert.equal(r.result, "correct", `${no} ${att.task.engine} ${r.feedback.text}`);
  }
});

test("демо: провода — ступени ТАКТ, перемена ответа после ошибки", async () => {
  const a = await api();
  const att = await open(a, 2);
  const p = att.payload as PayloadWire;
  assert.equal(p.devices.filter((d) => d.kind === "sensor").length, 3);
  const ok = solve12("wire", p, keyOf(att)).wires as string[][];
  const many = [...ok, ["r3.1", "s2.SDA"], ["r3.2", "s2.VCC"]];
  let r = await answer(a, att.id, { wires: many } as Response);
  assert.equal(r.errorCode, "E-WIRE-PULL-MANY");
  assert.deepEqual(r.feedback.info, { right: 5, total: 6 });
  r = await answer(a, r.retry!.attemptId, { wires: many } as Response);
  assert.equal(r.feedback.info?.net, "подтяжка SDA");
  r = await answer(a, r.retry!.attemptId, { wires: ok } as Response);
  assert.equal(r.result, "correct");
});

test("демо: анализатор I²C — 8-битный адрес, осциллограмма — частично, свой порядок причин", async () => {
  const a = await api();
  const att = await open(a, 10);
  const p = att.payload as PayloadLogic;
  assert.deepEqual(p.bits.slice(0, 9), [1, 0, 0, 1, 0, 0, 0, 1, 0]);
  const r = await answer(a, att.id, { addr: "0x91", rw: "R", acks: ["A", "A", "N"] } as Response);
  assert.equal(r.errorCode, "E-I2C-ADDR-8BIT");
  assert.equal(r.feedback.info?.field, undefined);
  const sc = await open(a, 11);
  const k = keyOf(sc);
  const ps = sc.payload as PayloadScope;
  const r2 = await answer(a, sc.id, { cause: k.cause, tool: ps.tools!.find((t) => t.id !== k.tool)!.id } as Response);
  assert.deepEqual([r2.result, r2.feedback.info], ["partial", { right: 1, total: 2 }]);
  const pubCauses = (bank.tasks[sc.task.key]!.instances[0]!.payload as PayloadScope).causes.map((c) => c.id);
  const orders = new Set([1, 2, 3, 4, 5, 6].map((u) => (shufflePayload("scope", { causes: pubCauses.map((id) => ({ id })) }, u, sc.task.key, 0).causes as { id: string }[]).map((c) => c.id).join()));
  assert.ok(orders.size > 1, "порядок причин свой у разных студентов");
});

test("кабинет: ответ словами", () => {
  assert.equal(answerText12("pinpick", {}, { pins: ["GPIO2", "GPIO9"] }), "GPIO2, GPIO9");
  assert.equal(answerText12("slider", { unit: "Ом" }, { value: 4700 }), "4700 Ом");
  const w = answerText12("wire", { devices: [{ id: "mcu", name: "ESP32", pins: [{ id: "SDA", name: "SDA" }] }, { id: "s1", name: "BME280", pins: [{ id: "SDA", name: "SDA" }] }] }, { wires: [["mcu.SDA", "s1.SDA"]] });
  assert.equal(w, "проводов 1: ESP32:SDA — BME280:SDA");
});

// Чистые функции клиента: группа «52-55», поиск по ФИО (ё=е), CSV, код акта, лестница ТАКТ.
import { test } from "node:test";
import assert from "node:assert/strict";
import { groupDigits, joinGroup, splitGroup, isGroup } from "../../web/src/core/group.ts";
import { digitsOnly, isGroupQuery, matchName, matchStudent, normName, plural } from "../../web/src/core/text.ts";
import { toCsv } from "../../web/src/core/csv.ts";
import { actCode, crockford50 } from "../../web/src/core/actcode.ts";
import { taktText } from "../../web/src/core/takt.ts";

test("группа: вставка «52-55» и «5255» раскладывается, дефис ставится сам", () => {
  assert.deepEqual(splitGroup("52-55"), ["52", "55"]);
  assert.deepEqual(splitGroup("5255"), ["52", "55"]);
  assert.deepEqual(splitGroup(" 52 55 7"), ["52", "55"]);
  assert.equal(groupDigits("ab5c"), "5");
  assert.equal(joinGroup("52", "55"), "52-55");
  assert.equal(joinGroup("5", "55"), null);
  assert.ok(isGroup("53-55") && !isGroup("5355") && !isGroup("53-5"));
});

test("поиск по ФИО: регистр, ё=е, частично, имя или фамилия", () => {
  const n = { last: "Ковалёва", first: "Екатерина", middle: "Олеговна" };
  assert.ok(matchName("ковалева", n));
  assert.ok(matchName("КОВАЛ", n));
  assert.ok(matchName("екат", n));
  assert.ok(matchName("екатерина ковалёва", n));
  assert.ok(!matchName("смирнов", n));
  assert.equal(normName("  ЁЛКИНА  Дарья "), "елкина дарья");
  assert.equal(plural(21, "студент", "студента", "студентов"), "студент");
  assert.equal(plural(12, "студент", "студента", "студентов"), "студентов");
  assert.equal(plural(3, "студент", "студента", "студентов"), "студента");
});

test("CSV: BOM, «;», кавычки", () => {
  const s = toCsv([["ФИО", "Комментарий"], ["Иванов И.", 'сказал "да"; ушёл']]);
  assert.ok(s.startsWith("\uFEFFФИО;Комментарий\r\n"));
  assert.ok(s.includes('"сказал ""да""; ушёл"'));
});

test("код акта: 10 символов Crockford, детерминирован", async () => {
  assert.equal(crockford50(new Uint8Array(8)), "00000-00000");
  assert.equal(crockford50(new Uint8Array([255, 255, 255, 255, 255, 255, 255, 255])), "ZZZZZ-ZZZZZ");
  const a = await actCode("demo", "act|x|52-55|ch1|47|85|2026-12-22");
  assert.equal(a, await actCode("demo", "act|x|52-55|ch1|47|85|2026-12-22"));
  assert.notEqual(a, await actCode("demo", "act|x|52-55|ch1|47|90|2026-12-22"));
});

test("ТАКТ: ступени не раскрывают ответ", () => {
  const base = { engine: "find", result: "wrong" as const, errorCode: "E-X", payload: { mode: "all" }, answer: { targets: ["m2"], takt1: { sata: "Ты отметил разъёмы SATA." } }, response: {},
    marks: [{ verdict: "miss" as const, zoneName: "разъёмы SATA", zoneId: "sata" }], lecture: { label: "Лекция 1.3, п. 4", url: null } };
  assert.equal(taktText({ ...base, level: 1 }), "Ты отметил разъёмы SATA.");
  assert.match(taktText({ ...base, level: 2 }), /зоне поиска/);
  assert.match(taktText({ ...base, level: 3 }), /Лекция 1\.3, п\. 4/);
  const ch = taktText({ ...base, engine: "choice", level: 1, payload: { multiple: false, options: [{ id: "a", text: "AM5" }] }, response: { selected: ["a"] }, marks: undefined });
  assert.match(ch, /AM5/);
});

// ---- «Из лекций» на экране «Главы» (правка 23.12) ----
import { pickFacts, dayKey } from "../../web/src/core/facts.ts";
import type { LectureFact } from "../../web/src/api/types.ts";

const fact = (id: string, avoid: string[] = [], draft = false): LectureFact =>
  ({ id, text: id, lectureId: "1.1", anchor: "1.1-p5", label: "Лекция 1.1, п. 5", section: "", draft, avoid });

test("факты: не показываем подсказки к наряду, в котором студент; черновые — последними; набор стабилен за день", () => {
  const all = [fact("a", ["wo-1.3"]), fact("b"), fact("c", ["wo-1.1"]), fact("d", [], true), fact("e")];
  const got = pickFacts(all, new Set(["wo-1.3"]), "2026-12-23", 3);
  assert.equal(got.length, 3);
  assert.ok(got.every((f) => f.id !== "a"));
  assert.ok(got.every((f) => !f.draft), "черновой факт не нужен, пока хватает проверенных");
  assert.deepEqual(pickFacts(all, new Set(["wo-1.3"]), "2026-12-23", 3).map((f) => f.id), got.map((f) => f.id));
  assert.equal(pickFacts(all, new Set(["wo-1.3", "wo-1.1"]), "2026-12-23", 9).at(-1)!.id, "d");
  assert.deepEqual(pickFacts([], new Set(), "x", 3), []);
  assert.equal(dayKey(new Date(2026, 11, 3)), "2026-12-03");
});

test("одно поле поиска: буквы — ФИО/логин, цифры — группа (§11.2, правка 23.12)", () => {
  const a = { name: { last: "Ковалёва", first: "Екатерина", middle: "Олеговна" }, login: "kovaleva.e", group: "52-55" };
  const b = { name: { last: "Смирнов", first: "Кирилл", middle: null }, login: "smirnov.k", group: "53-55" };
  const hit = (q: string) => [a, b].filter((s) => matchStudent(q, s)).map((s) => s.name.last);
  // пусто — без фильтра
  assert.deepEqual(hit(""), ["Ковалёва", "Смирнов"]);
  assert.deepEqual(hit("   "), ["Ковалёва", "Смирнов"]);
  // буквы: фамилия, имя, отчество, без регистра, ё = е, логин
  assert.deepEqual(hit("ковалева"), ["Ковалёва"]);
  assert.deepEqual(hit("КОВАЛЁ"), ["Ковалёва"]);
  assert.deepEqual(hit("кирилл"), ["Смирнов"]);
  assert.deepEqual(hit("олеговна"), ["Ковалёва"]);
  assert.deepEqual(hit("smirnov"), ["Смирнов"]);
  assert.deepEqual(hit("нет такого"), []);
  // цифры: префикс группы по цифрам
  assert.deepEqual(hit("5"), ["Ковалёва", "Смирнов"]);
  assert.deepEqual(hit("52"), ["Ковалёва"]);
  assert.deepEqual(hit("52-"), ["Ковалёва"]);
  assert.deepEqual(hit("52-5"), ["Ковалёва"]);
  assert.deepEqual(hit("52-55"), ["Ковалёва"]);
  assert.deepEqual(hit("525"), ["Ковалёва"]);
  assert.deepEqual(hit("5255"), ["Ковалёва"]);
  assert.deepEqual(hit("  53"), ["Смирнов"]);
  assert.deepEqual(hit("55"), []);          // префикс, а не «где-то внутри»
  assert.deepEqual(hit("52-56"), []);
  assert.ok(!matchStudent("52", { name: a.name }));  // нет группы — нет совпадения
  assert.ok(isGroupQuery(" 5") && !isGroupQuery("к5") && !isGroupQuery(""));
  assert.equal(digitsOnly("52-55"), "5255");
});

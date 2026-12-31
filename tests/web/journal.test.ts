// Раунд C: ведомость Excel в демо (core/xlsx.ts) совпадает с сервером (server/journal.py) по golden-фикстуре;
// zip читается (сигнатуры, CRC); демо-выгрузка из MockApi — лист группы, формулы без посещаемости, примечания.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { col, crc32, layout, renderParts, toXlsx } from "../../web/src/core/xlsx.ts";
import type { JournalModel } from "../../web/src/core/xlsx.ts";
import { MockApi, MemoryKV, DEMO_TEACHER } from "../../web/src/api/mock.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";

const golden = JSON.parse(readFileSync(new URL("../fixtures/journal-golden.json", import.meta.url), "utf8")) as { model: JournalModel; parts: Record<string, string> };

test("ведомость: части книги совпадают с сервером побайтно (golden)", () => {
  const parts = renderParts(golden.model);
  assert.deepEqual(Object.keys(parts).sort(), Object.keys(golden.parts).sort());
  for (const [k, v] of Object.entries(golden.parts)) assert.equal(parts[k], v, k);
});

/** Мини-читатель zip (stored): имя → текст; проверяет CRC каждой части. */
function unzip(b: Uint8Array): Record<string, string> {
  const dv = new DataView(b.buffer, b.byteOffset, b.byteLength), dec = new TextDecoder();
  const out: Record<string, string> = {};
  let p = 0;
  while (dv.getUint32(p, true) === 0x04034b50) {
    const crc = dv.getUint32(p + 14, true), size = dv.getUint32(p + 18, true), nl = dv.getUint16(p + 26, true), xl = dv.getUint16(p + 28, true);
    assert.equal(dv.getUint16(p + 8, true), 0, "метод stored");
    const name = dec.decode(b.subarray(p + 30, p + 30 + nl));
    const data = b.subarray(p + 30 + nl + xl, p + 30 + nl + xl + size);
    assert.equal(crc32(data), crc, `CRC ${name}`);
    out[name] = dec.decode(data);
    p += 30 + nl + xl + size;
  }
  assert.equal(dv.getUint32(b.length - 22, true), 0x06054b50, "конец центрального каталога");
  assert.equal(dv.getUint16(b.length - 22 + 10, true), Object.keys(out).length);
  return out;
}

test("zip: первая часть [Content_Types].xml, CRC верны, содержимое не меняется", () => {
  const z = unzip(toXlsx(golden.parts));
  assert.equal(Object.keys(z)[0], "[Content_Types].xml");
  assert.deepEqual(z, golden.parts);
  assert.equal(crc32(new TextEncoder().encode("123456789")), 0xCBF43926);
});

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe" });
  bank = JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8"));
  rmSync(out, { recursive: true, force: true });
});

test("демо: Excel-ведомость из кабинета — лист группы, формулы, без посещаемости, примечания", async () => {
  const api = new MockApi({ bank, kv: new MemoryKV(), seed: true });
  await api.login("teacher", DEMO_TEACHER.password);
  const blob = await api.tExportFile!("all", "ch1", "xlsx");
  assert.match(blob.type, /spreadsheetml\.sheet/);
  const z = unzip(new Uint8Array(await blob.arrayBuffer()));
  const wb = z["xl/workbook.xml"]!;
  assert.ok(/<sheet name="Подробно"/.test(wb) && /<sheet name="Соответствие"/.test(wb));
  const s1 = z["xl/worksheets/sheet1.xml"]!;
  for (const t of ["Итого", "Предварительная оценка", "Финал", "Устно", "итого ПР", "ПР №1", "ПР №18", "итого ЛР", "Лаб №1", "Лаб №5", "ВЕС ОЦЕНОК"]) assert.ok(s1.includes(`>${t}<`), t);
  for (const v of Object.values(z)) assert.ok(!v.includes("Посещени"), "посещаемость убрана");
  // §26: Итого = 20 % лабы + 30 % Финал + 50 % Устно (Устно не выше итого ЛР и Финала), «не ответил» → «аннулировано»
  // §26.4: «Устно» — балл; предел — меньшая из оценок ЛР и Финала в баллах; в Итого — процент по таблице (LOOKUP)
  assert.ok(s1.includes("<f>IF(H3=&quot;не ответил&quot;,&quot;аннулировано&quot;,IF(H3=&quot;&quot;,&quot;ждёт устного ответа&quot;,IF($AH$3=0,0,(I3*$AJ$3+AB3*$AI$3+G3*$AK$3+"
    + "LOOKUP(MAX(0,MIN(H3,IF(AB3&gt;=85,5,IF(AB3&gt;=75,4,IF(AB3&gt;=50,3,2))),IF(N(G3)&gt;=85,5,IF(N(G3)&gt;=75,4,IF(N(G3)&gt;=50,3,2))))),{0,1,2,3,4,5},{0,20,40,60,80,100})"
    + "*$AL$3)/$AH$3)))</f>"), "Итого с устным");
  assert.ok(Object.values(z).some((v) => /Устный ответ, глава 1: (введено )?\d из 5/.test(v)), "примечание к «Устно» — балл из 5");
  assert.ok(s1.includes('<c r="AI3" s="6"><v>20</v></c><c r="AJ3" s="6"><v>0</v></c><c r="AK3" s="6"><v>30</v></c><c r="AL3" s="6"><v>50</v></c>'));
  assert.ok(Object.values(z).some((v) => v.includes("аннулировано")), "в демо есть «не ответил» → аннулировано");
  // правка 31.12: Лаб №3 = работа 1.3 (wo-1.11) — столбец заполнен из соответствия банка, итого ЛР — среднее J..N (все лабы)
  const lab3 = (bank as unknown as { journal: { lab: string[] } }).journal.lab[2];
  assert.equal(lab3, "wo-1.11");
  const det = Object.values(z).join("");
  assert.ok(/Лаб №3<\/t><\/is><\/c><c [^>]*><is><t xml:space="preserve">Работа 1\.3<\/t>/.test(det), "в «Подробно» Лаб №3 = Работа 1.3");
  assert.ok(det.includes(">Интерфейсы, слоты и разъёмы материнской платы<"), "название работы 1.3 в ведомости");
  const L = layout({ prCols: 18, labCols: 5 });
  const c3 = col(L.lab0 + 2);   // столбец «Лаб №3»
  assert.ok(new RegExp(`<c r="${c3}2"[^>]*><is><t xml:space="preserve">Лаб №3<`).test(s1));
  assert.ok(Object.values(z).some((v) => new RegExp(`<c r="${c3}\\d+" s="\\d+"><v>\\d+(\\.\\d+)?</v></c>`).test(v)), `значение в столбце Лаб №3 (${c3})`);
  assert.ok(s1.includes(`<f>IFERROR(AVERAGE(${col(L.lab0)}3:${col(L.labN)}3),0)</f>`), "итого ЛР — среднее по всем столбцам лаб");
  assert.ok(Object.keys(z).some((k) => /^xl\/comments\d+\.xml$/.test(k)), "есть примечания (демо-студент закрыл работы)");
  const cm = Object.entries(z).find(([k]) => /^xl\/comments\d+\.xml$/.test(k))![1];
  assert.match(cm, /Закрыта: \d\d\.\d\d\.\d{4} \d\d:\d\d/);
  assert.match(cm, /Попыток \(ответов\): \d+; прохождений: \d+/);
  assert.match(cm, /Последняя попытка: /);
});

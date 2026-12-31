// Правка 31.12 (работа 1.3, итог ПРОГРАММИСТА-1): (1) подписи проводов в T29 не вылезают за колонку — перенос в две
// строки по словам, «…» только если и в две не влезло, полная подпись в title и aria-label; на телефоне (390 px) тоже;
// (2) метки булавок в «подпиши» на фото — буквы A, B, C… (без I и O), а не номера: порядок зон перемешан.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { charsIn, pinMarker, wrapLabel } from "../../web/src/core/labelfit.ts";

// ---------- мини-DOM: то, что нужно h/s/btn/icon и движку проводов ----------
class El {
  tagName: string; attrs = new Map<string, string>(); children: (El | Txt)[] = []; parent: El | null = null; hidden = false;
  classList = { add() {}, remove() {}, toggle() { return false; }, contains: () => false };
  style = { setProperty: () => undefined };
  constructor(tag: string) { this.tagName = tag; }
  setAttribute(k: string, v: string) { this.attrs.set(k, String(v)); }
  getAttribute(k: string) { return this.attrs.get(k) ?? null; }
  get textContent(): string { return this.children.map((c) => c.textContent).join(""); }
  set textContent(v: string) { this.children = [new Txt(v)]; }
  get isConnected() { return true; }
  append(...k: (El | Txt | string)[]) { for (const x of k) { const n = typeof x === "string" ? new Txt(x) : x; if (n instanceof El) n.parent = this; this.children.push(n); } }
  replaceChildren(...k: (El | Txt | string)[]) { this.children = []; this.append(...k); }
  addEventListener() {}
  removeEventListener() {}
  querySelectorAll() { return []; }
  querySelector() { return null; }
  closest(sel: string): El | null { return /input/.test(sel) && this.tagName === "input" ? this : null; }
  all(pred: (e: El) => boolean, out: El[] = []): El[] { for (const c of this.children) if (c instanceof El) { if (pred(c)) out.push(c); c.all(pred, out); } return out; }
}
class Txt { textContent: string; constructor(t: string) { this.textContent = t; } }
(globalThis as Record<string, unknown>).document = { createElement: (t: string) => new El(t), createElementNS: (_n: string, t: string) => new El(t),
  createTextNode: (t: string) => new Txt(t), body: new El("body"), activeElement: null,
  addEventListener() {}, removeEventListener() {}, querySelector: () => null };
(globalThis as Record<string, unknown>).Node = El;
(globalThis as Record<string, unknown>).Element = El;

const ROOT = new URL("../..", import.meta.url).pathname;
type Dev = { id: string; name: string; kind: string; sub?: string; col?: number; pins: { id: string; name: string }[] };
let tmp = "";
let wirePayloads: { key: string; devices: Dev[] }[] = [];
before(() => {
  tmp = mkdtempSync(join(tmpdir(), "ksik-mk-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", tmp], { cwd: ROOT, stdio: "pipe", env: { ...process.env, PYTHONHASHSEED: "0" } });
  const bank = JSON.parse(readFileSync(join(tmp, "bank.demo.json"), "utf8")) as { tasks: Record<string, { engine: string; instances: { payload: { devices?: Dev[] } }[] }> };
  for (const [key, t] of Object.entries(bank.tasks)) if (t.engine === "wire") for (const i of t.instances) if (i.payload.devices) wirePayloads.push({ key, devices: i.payload.devices });
});
after(() => { if (tmp) rmSync(tmp, { recursive: true, force: true }); });   // не оставлять папки в /tmp

test("wrapLabel: короткая — как есть; длинная — по словам перед скобкой; не влезла в две строки — «…»", () => {
  assert.deepEqual(wrapLabel("+12 В (жёлтый)", 27), { lines: ["+12 В (жёлтый)"], cut: false });
  assert.deepEqual(wrapLabel("+5VSB (дежурное питание) (фиолетовый)", 27), { lines: ["+5VSB (дежурное питание)", "(фиолетовый)"], cut: false });
  assert.deepEqual(wrapLabel("PS_ON#  (включение БП)\n(зелёный)", 14), { lines: ["PS_ON#", "(включение БП…"], cut: true }, "третья строка не помещается — «…» в конце второй");
  const long = wrapLabel("очень длинная подпись вывода, которая никак не помещается в две строки колонки", 20);
  assert.equal(long.cut, true);
  assert.equal(long.lines.length, 2);
  assert.ok(long.lines.every((l) => l.length <= 20));
  assert.match(long.lines[1]!, /…$/);
  const word = wrapLabel("СуперДлинноеСловоБезПробелов", 10, 3);
  assert.ok(word.lines.every((l) => l.length <= 10), "слово длиннее строки режется");
  assert.equal(charsIn(220, 13), 28);
});

test("pinMarker: буквы A…Z без I и O (24 — ровно ATX 24-pin), дальше двухбуквенные; не цифры", () => {
  const ms = Array.from({ length: 24 }, (_, i) => pinMarker(i));
  assert.equal(ms.join(""), "ABCDEFGHJKLMNPQRSTUVWXYZ");
  assert.ok(!ms.includes("I") && !ms.includes("O"));
  assert.equal(pinMarker(24), "AA");
  assert.equal(pinMarker(25), "AB");
  assert.equal(new Set(Array.from({ length: 200 }, (_, i) => pinMarker(i))).size, 200, "метки не повторяются");
  for (let i = 0; i < 200; i++) assert.doesNotMatch(pinMarker(i), /\d/);
});

async function renderWire(devices: Dev[], compact: boolean) {
  (globalThis as Record<string, unknown>).matchMedia = () => ({ matches: compact });
  const { WireEngine } = await import("../../web/src/screens/engine-wire.ts");
  const work = new El("div"), controls = new El("div");
  const host = { attempt: { id: 1, payload: { devices }, task: { title: "t" } }, work, controls, exam: false, changed() {}, log() {}, submit() {} };
  new WireEngine(host as never);
  return work;
}
async function wireEngine(devices: Dev[]) {
  (globalThis as Record<string, unknown>).matchMedia = () => ({ matches: false });
  const { WireEngine } = await import("../../web/src/screens/engine-wire.ts");
  const work = new El("div"), controls = new El("div");
  const log: string[] = [];
  const host = { attempt: { id: 1, payload: { devices }, task: { title: "t" } }, work, controls, exam: false, changed() {}, log(k: string) { log.push(k); }, submit() {} };
  return { eng: new WireEngine(host as never) as unknown as Record<string, any>, work, controls, log };
}
/** все подписи выводов: строки, полная подпись (title), рамка устройства; проверка «в колонку» по числу знаков */
function checkFit(work: El, compact: boolean, where: string) {
  const svg = work.all((e) => e.getAttribute("class") === "w12-svg")[0]!;
  const vb = svg.getAttribute("viewBox")!.split(" ").map(Number);
  const pins = work.all((e) => (e.getAttribute("class") ?? "").startsWith("w12-pin") && e.getAttribute("data-pin") != null);
  assert.ok(pins.length > 0, where);
  let cut = 0;
  for (const p of pins) {
    const title = p.all((e) => e.tagName === "title")[0]?.textContent ?? "";
    const label = p.all((e) => (e.getAttribute("class") ?? "").startsWith("w12-pin-t"))[0];
    const aria = p.getAttribute("aria-label") ?? "";
    if (!label) continue;   // резистор на широком экране — подпись у корпуса
    const lines = label.all((e) => e.tagName === "tspan").map((t) => t.textContent);
    const name = aria.replace(/^.*?, вывод /, "").replace(/, (проводов|выбран).*$/, "");
    assert.ok(title.endsWith(name), `${where}: полная подпись в title — ${title} / ${name}`);
    assert.ok(lines.length >= 1 && lines.length <= 2, `${where}: ${lines.length} строк`);
    // ширина колонки: 240 (широкий экран, крайние колонки) или 230 (телефон); середина — половина 160
    const hit = p.all((e) => e.tagName === "rect")[0]!;
    const avail = Number(hit.getAttribute("width")) - 12 - 17;
    for (const l of lines) assert.ok(l.length <= charsIn(avail, 13), `${where}: «${l}» шире колонки (${avail} px)`);
    if (label.getAttribute("data-full")) cut++;
    else assert.equal(lines.join(" ").replace(/\s+/g, " "), name.replace(/\s+/g, " "), `${where}: без «…» подпись целиком`);
    const x = Number(hit.getAttribute("x")), w = Number(hit.getAttribute("width"));
    assert.ok(x >= vb[0]! && x + w <= vb[0]! + vb[2]!, `${where}: зона нажатия внутри схемы`);
  }
  return { pins: pins.length, cut, compact };
}

test("wire: «Собери разъём ATX 24-pin» — подписи в две строки внутри колонки 240 и на телефоне 230, title и aria-label полные", async () => {
  const atx = wirePayloads.find((w) => w.devices.some((d) => d.pins.some((p) => /дежурное питание\) \(фиолетовый\)/.test(p.name))));
  assert.ok(atx, "в банке есть провода ATX с цветами");
  for (const compact of [false, true]) {
    const work = await renderWire(atx.devices, compact);
    const r = checkFit(work, compact, `ATX ${compact ? "телефон" : "экран"}`);
    assert.equal(r.cut, 0, "в две строки помещается всё — без «…»");
    const vsb = work.all((e) => (e.getAttribute("aria-label") ?? "").includes("+5VSB (дежурное питание) (фиолетовый)"))[0]!;
    const lines = vsb.all((e) => e.tagName === "tspan").map((t) => t.textContent);
    assert.deepEqual(lines, ["+5VSB (дежурное питание)", "(фиолетовый)"]);
  }
});

test("wire: все схемы банка (1.2 и 1.3) — подписи выводов, имена и подзаголовки устройств не шире рамки", async () => {
  assert.ok(wirePayloads.length >= 15);
  let total = 0, cut = 0;
  for (const [n, w] of wirePayloads.entries()) for (const compact of [false, true]) {
    const work = await renderWire(w.devices, compact);
    const r = checkFit(work, compact, `${w.key} #${n} ${compact ? "телефон" : "экран"}`);
    total += r.pins; cut += r.cut;
    for (const g of work.all((e) => (e.getAttribute("class") ?? "").startsWith("w12-dev"))) {
      const rect = g.all((e) => e.getAttribute("class") === "w12-body")[0]!;
      const bw = Number(rect.getAttribute("width"));
      const name = g.all((e) => e.getAttribute("class") === "w12-name")[0]!;
      const nameText = name.children.filter((c) => c instanceof Txt).map((c) => c.textContent).join("");
      assert.ok(nameText.length <= charsIn(bw - 16, 16, 0.62), `${w.key}: имя «${nameText}»`);
      for (const t of g.all((e) => e.tagName === "tspan")) assert.ok(t.textContent.length <= charsIn(bw - 12, 12, 0.58), `${w.key}: подзаголовок «${t.textContent}»`);
    }
  }
  assert.ok(total > 500);
  assert.equal(cut, 0, "сейчас ни одна подпись не обрезана");
});

test("label (pins): булавки — буквы pinMarker, тексты движка без «номер», PhotoStage рисует строку метки", async () => {
  const src = readFileSync(join(ROOT, "web/src/screens/engines.ts"), "utf8");
  const cls = src.slice(src.indexOf("class LabelEngine"), src.indexOf("class DiagEngine"));
  assert.match(cls, /pin: this\.p\.pins \? pinMarker\(i\) : undefined/);
  assert.doesNotMatch(cls, /[Нн]омер(а|у)? (на фото|узла|не выбран)|С номера|`Номер /, "в «подпиши» нет «номеров» — только метки");
  assert.match(cls, /Буквы[^"]*не номера контактов/, "подсказка: буквы — не номера контактов");
  const photo = readFileSync(join(ROOT, "web/src/ui/photo.ts"), "utf8");
  assert.match(photo, /pin\?: string \}/);
  assert.match(photo, /"text-anchor": "middle" \}, p\.pin\)\);/);
  assert.doesNotMatch(photo, /String\(p\.pin\)/);
});

test("§28.5 wire: выбранная линия подсвечена на схеме, у выводов и в списке (aria-selected); Delete удаляет, в полях ввода — нет", async () => {
  const w = wirePayloads.find((x) => x.devices.length >= 2 && x.devices.every((d) => d.pins.length >= 2))!;
  const { eng, work, controls, log } = await wireEngine(w.devices);
  const ids = w.devices.flatMap((d) => d.pins.map((p) => `${d.id}.${p.id}`));
  const a = `${w.devices[0]!.id}.${w.devices[0]!.pins[0]!.id}`, b = `${w.devices[1]!.id}.${w.devices[1]!.pins[0]!.id}`;
  const c2 = `${w.devices[1]!.id}.${w.devices[1]!.pins[1]!.id}`;
  assert.ok(ids.includes(a) && ids.includes(b));
  eng.add(a, b); eng.add(a, c2);
  eng.pickWire(0);
  const cls = (e: El) => e.getAttribute("class") ?? "";
  const wires = work.all((e) => cls(e).startsWith("w12-wire"));
  assert.deepEqual(wires.map((e) => cls(e)), ["w12-wire dim", "w12-wire sel"], "выбранная — поверх, остальные бледнее");
  const lit = work.all((e) => cls(e).includes("wsel") && e.getAttribute("data-pin") != null).map((e) => e.getAttribute("data-pin"));
  assert.deepEqual(lit.sort(), [a, b].sort(), "подсвечены оба вывода выбранной линии");
  const pinA = work.all((e) => e.getAttribute("data-pin") === a)[0]!;
  assert.match(pinA.getAttribute("aria-label")!, /конец выбранной линии/);
  assert.ok(pinA.all((e) => cls(e) === "w12-wsel-bg").length === 1, "подпись вывода с фоном-подсветкой");
  const lis = controls.all((e) => e.tagName === "li");
  assert.deepEqual(lis.map((e) => [cls(e), e.getAttribute("aria-selected")]), [["w12-li sel", "true"], ["w12-li", "false"]], "строка в списке выделена");
  const del = controls.all((e) => cls(e).includes("w12-delsel"))[0]!;
  assert.equal(del.hidden, false, "кнопка «Удалить линию» видна");
  assert.match(del.textContent, /Удалить линию/);
  // Delete в поле ввода — не удаляет
  const inField = { key: "Delete", target: new El("input"), preventDefault() {} };
  eng.onKey(inField);
  assert.equal(eng.wires.length, 2);
  let prevented = false;
  eng.onKey({ key: "Delete", target: null, preventDefault() { prevented = true; } });
  assert.equal(eng.wires.length, 1, "Delete удалил выбранную линию");
  assert.ok(prevented);
  assert.deepEqual(eng.wires[0], [a, c2]);
  assert.equal(eng.selWire, null);
  assert.ok(log.includes("unmark"), "удаление записано в действия");
  eng.pickWire(0);
  eng.onKey({ key: "Backspace", target: null, preventDefault() {} });
  assert.equal(eng.wires.length, 0, "Backspace — тоже");
  eng.destroy();
});

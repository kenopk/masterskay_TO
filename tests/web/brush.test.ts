// Правка 31.12 (работа 1.3, «пучки»): «кисть» в движках pinout (assign) и label (pins).
// Нажал подпись без выбранного контакта → каждый тап/Enter по контакту ставит её; повторное нажатие подписи или Esc — снять;
// клавиатура и экранный диктор (клик без указателя, detail = 0); формат ответа тот же ({ assign }).
import { test } from "node:test";
import assert from "node:assert/strict";
import { Brush } from "../../web/src/core/brush.ts";

// ---------- мини-DOM (то, что нужно h/s/css/announce и движку распиновки) ----------
type Ev = { key?: string; detail?: number; preventDefault(): void; stopPropagation(): void; stopImmediatePropagation(): void; target?: El; defaultPrevented?: boolean };
class El {
  tagName: string; attrs = new Map<string, string>(); children: (El | Txt)[] = []; listeners = new Map<string, ((e: Ev) => void)[]>();
  parent: El | null = null; hidden = false; className = "";
  classList = { add: (c: string) => this.cls(c, true), remove: (c: string) => this.cls(c, false), toggle: (c: string, on?: boolean) => this.cls(c, on ?? !this.has(c)), contains: (c: string) => this.has(c) };
  style = { setProperty: () => undefined };
  constructor(tag: string) { this.tagName = tag.toUpperCase(); }
  has(c: string) { return (this.attrs.get("class") ?? "").split(/\s+/).includes(c); }
  private cls(c: string, on: boolean) { const s = new Set((this.attrs.get("class") ?? "").split(/\s+/).filter(Boolean)); on ? s.add(c) : s.delete(c); this.attrs.set("class", [...s].join(" ")); return on; }
  setAttribute(k: string, v: string) { this.attrs.set(k, String(v)); }
  getAttribute(k: string) { return this.attrs.get(k) ?? null; }
  removeAttribute(k: string) { this.attrs.delete(k); }
  get id() { return this.attrs.get("id") ?? ""; } set id(v: string) { this.attrs.set("id", v); }
  get textContent(): string { return this.children.map((c) => c.textContent).join(""); }
  set textContent(v: string) { this.children = [new Txt(v)]; }
  get isConnected() { return true; }
  append(...k: (El | Txt | string)[]) { for (const x of k) { const n = typeof x === "string" ? new Txt(x) : x; if (n instanceof El) n.parent = this; this.children.push(n); } }
  replaceChildren(...k: (El | Txt | string)[]) { this.children = []; this.append(...k); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); }
  addEventListener(t: string, f: (e: Ev) => void) { this.listeners.set(t, [...(this.listeners.get(t) ?? []), f]); }
  removeEventListener() {}
  /** событие с всплытием по родителям (как keydown/click в браузере) */
  fire(type: string, init: Partial<Ev> = {}): Ev {
    let stopped = false;
    const e: Ev = { ...init, target: this, preventDefault() { e.defaultPrevented = true; }, stopPropagation() { stopped = true; }, stopImmediatePropagation() { stopped = true; } };
    for (let n: El | null = this; n && !stopped; n = n.parent) for (const f of n.listeners.get(type) ?? []) f(e);
    return e;
  }
  all(pred: (e: El) => boolean, out: El[] = []): El[] { for (const c of this.children) if (c instanceof El) { if (pred(c)) out.push(c); c.all(pred, out); } return out; }
  scrollIntoView() {}
  focus() { doc.activeElement = this; }
  /** только [attr="value"] — то, что движку нужно для возврата фокуса */
  querySelector(sel: string): El | null {
    const m = /^\[([\w-]+)="([^"]*)"\]$/.exec(sel);
    return m ? this.all((e) => e.getAttribute(m[1]!) === m[2])[0] ?? null : null;
  }
}
class Txt { textContent: string; constructor(t: string) { this.textContent = t; } }
const body = new El("body");
const doc: Record<string, unknown> = {};
(globalThis as Record<string, unknown>).document = Object.assign(doc, { activeElement: null as El | null, createElement: (t: string) => new El(t), createElementNS: (_n: string, t: string) => new El(t),
  createTextNode: (t: string) => new Txt(t), body, addEventListener() {}, removeEventListener() {}, elementFromPoint: () => null });
(globalThis as Record<string, unknown>).Node = El;
(globalThis as Record<string, unknown>).requestAnimationFrame = (f: () => void) => setTimeout(f, 0);

test("Brush: подпись без выбранного контакта — кисть; повтор — снять; другая — сменить; с выбранным — подписать как раньше", () => {
  const b = new Brush();
  assert.equal(b.chip("v12", true), "put", "контакт выбран — обычная подпись");
  assert.equal(b.id, null);
  assert.equal(b.chip("v12", false), "brush_on");
  assert.equal(b.id, "v12");
  assert.deepEqual(b.tap(undefined), { label: "v12" }, "тап ставит кисть");
  assert.deepEqual(b.tap("gnd"), { label: "v12" }, "поверх другой подписи");
  assert.deepEqual(b.tap("v12"), { label: null }, "по той же подписи — снять");
  assert.equal(b.chip("gnd", true), "brush_on", "с кистью другая подпись меняет кисть (даже если что-то выбрано)");
  assert.equal(b.id, "gnd");
  assert.equal(b.chip("gnd", false), "brush_off");
  assert.equal(b.tap("x"), null, "без кисти тап — обычный выбор контакта");
  b.chip("v5", false);
  assert.equal(b.escape(), true);
  assert.equal(b.escape(), false);
  assert.equal(b.id, null);
});

// разъём 2×3: 6 контактов, подписи +12 В (3 шт.), земля (3 шт.), лишняя
const PAYLOAD = {
  mode: "assign", source: { title: "тест" }, labels: [{ id: "v12", text: "+12 В" }, { id: "gnd", text: "Земля (GND)" }, { id: "v5", text: "+5 В" }],
  connector: { name: "Тест 6-pin", view: "вид со стороны контактов", rows: 2, cols: 3, latch: "top", chamfer: [], blocked: [],
    pins: [1, 2, 3, 4, 5, 6].map((no) => ({ no, row: no <= 3 ? 0 : 1, col: (no - 1) % 3, shape: "square" })) },
};

async function pinoutEngine() {
  const { PinoutEngine } = await import("../../web/src/screens/engine-pinout.ts");
  const work = new El("div"), controls = new El("div");
  const log: { kind: string; data?: unknown }[] = [];
  let changed = 0;
  const host = { attempt: { id: 77, payload: PAYLOAD, task: { title: "t" } }, work, controls, exam: false,
    changed: () => { changed++; }, log: (kind: string, d?: { data?: unknown }) => log.push({ kind, data: d?.data }), submit() {},
    inspect: async () => ({}), locate: async () => ({ hit: false, text: "" }) };
  const eng = new PinoutEngine(host as never);
  const chip = (id: string) => controls.all((e) => e.has("pin-chip") && e.getAttribute("data-id") === id)[0]!;
  const pin = (no: number) => work.all((e) => e.getAttribute("data-pin") === String(no))[0]!;
  const status = () => controls.all((e) => e.has("pin-status"))[0]!.textContent;
  return { eng, work, controls, chip, pin, status, log, changed: () => changed };
}

test("pinout: кисть — тап по контакту ставит подпись на каждый, повторное нажатие подписи снимает, ответ тот же { assign }", async () => {
  const t = await pinoutEngine();
  assert.match(t.status(), /кисть/i, "подсказка про кисть, пока ничего не выбрано");
  assert.equal(t.eng.response(), null);
  // клик мышью обрабатывает pointerup (короткое нажатие); клавиатура/диктор — click без указателя (detail 0)
  t.chip("v12").fire("click", { detail: 0 });
  assert.equal(t.chip("v12").getAttribute("aria-pressed"), "true", "кисть видна диктору");
  assert.ok(t.chip("v12").has("brush"));
  assert.match(t.status(), /Кисть: «\+12 В»/);
  for (const no of [1, 2, 3]) t.pin(no).fire("click");
  assert.deepEqual(t.eng.response(), { assign: { 1: "v12", 2: "v12", 3: "v12" } });
  // контакт с этой же подписью — снять (исправить промах), кисть остаётся
  t.pin(3).fire("click");
  assert.deepEqual(t.eng.response(), { assign: { 1: "v12", 2: "v12" } });
  t.pin(3).fire("keydown", { key: "Enter" });   // клавиатура: Enter по контакту ставит кисть
  assert.deepEqual(t.eng.response(), { assign: { 1: "v12", 2: "v12", 3: "v12" } });
  // другая подпись — кисть меняется
  t.chip("gnd").fire("click", { detail: 0 });
  assert.equal(t.chip("v12").getAttribute("aria-pressed"), "false");
  assert.equal(t.chip("gnd").getAttribute("aria-pressed"), "true");
  for (const no of [4, 5, 6]) t.pin(no).fire("keydown", { key: " " });
  assert.deepEqual(t.eng.response(), { assign: { 1: "v12", 2: "v12", 3: "v12", 4: "gnd", 5: "gnd", 6: "gnd" } });
  // повторное нажатие той же подписи — кисть снята; дальше тап по контакту — обычный выбор
  t.chip("gnd").fire("click", { detail: 0 });
  assert.equal(t.chip("gnd").getAttribute("aria-pressed"), "false");
  assert.doesNotMatch(t.status(), /Кисть:/);
  t.pin(6).fire("click");
  assert.match(t.status(), /выбран контакт 6/);
  // с выбранным контактом подпись ставится на него (как раньше), а не берётся кистью
  t.chip("v5").fire("click", { detail: 0 });
  assert.equal((t.eng.response() as { assign: Record<string, string> }).assign["6"], "v5");
  assert.equal(t.chip("v5").getAttribute("aria-pressed"), "false");
  assert.ok(t.log.some((l) => l.kind === "select" && (l.data as { brush?: string | null })?.brush === "v12"), "в журнале действий видно взятие кисти");
  assert.ok(t.changed() >= 7);
});

test("pinout: Esc снимает кисть (всплывает с контакта и с подписи), второй Esc — выбор контакта; клик мышью не дублирует нажатие", async () => {
  const t = await pinoutEngine();
  t.chip("v12").fire("click", { detail: 0 });
  const e1 = t.pin(2).fire("keydown", { key: "Escape" });
  assert.equal(e1.defaultPrevented, true);
  assert.equal(t.chip("v12").getAttribute("aria-pressed"), "false", "Esc с контакта снял кисть");
  t.chip("gnd").fire("click", { detail: 0 });
  t.chip("gnd").fire("keydown", { key: "Escape" });
  assert.equal(t.chip("gnd").getAttribute("aria-pressed"), "false", "Esc с подписи снял кисть");
  t.pin(4).fire("click");
  assert.match(t.status(), /выбран контакт 4/);
  t.pin(4).fire("keydown", { key: "Escape" });
  assert.doesNotMatch(t.status(), /выбран контакт/);
  const e3 = t.pin(4).fire("keydown", { key: "Escape" });
  assert.notEqual(e3.defaultPrevented, true, "нечего снимать — Esc уходит дальше (экран задания)");
  // клик указателем (detail ≥ 1) обрабатывает pointerup — click его не повторяет
  t.chip("v12").fire("click", { detail: 1 });
  assert.equal(t.chip("v12").getAttribute("aria-pressed"), "false");
  // повторный тап по выбранному контакту снимает выбор → следующая подпись становится кистью
  t.pin(1).fire("click"); t.pin(1).fire("click");
  t.chip("v12").fire("click", { detail: 0 });
  assert.equal(t.chip("v12").getAttribute("aria-pressed"), "true");
  t.eng.reset();
  assert.equal(t.chip("v12").getAttribute("aria-pressed"), "false", "«Сбросить» снимает и кисть");
  assert.equal(t.eng.response(), null);
});

test("label (pins): кисть подключена — подпись без выбранного номера, тап/Enter по номеру, Esc; без pins — как раньше", async () => {
  const src = (await import("node:fs")).readFileSync(new URL("../../web/src/screens/engines.ts", import.meta.url), "utf8");
  const cls = src.slice(src.indexOf("class LabelEngine"), src.indexOf("class DiagEngine"));
  assert.match(cls, /new Brush\(\)/);
  assert.match(cls, /onTap: [^\n]*this\.tapZone\(z\)/, "тап по фото идёт через кисть");
  assert.match(cls, /this\.brush\.id !== null && this\.sel && \(e\.key === "Enter" \|\| e\.key === " "\)/, "Enter/Пробел ставит кисть на зону под курсором");
  assert.match(cls, /onclick: \(\) => this\.chipPress\(l\.id\)/);
  assert.match(cls, /"aria-pressed": this\.p\.pins \? String\(this\.brush\.id === l\.id\) : null/, "кисть видна диктору");
  assert.match(cls, /disabled: !this\.sel && !this\.p\.pins/, "у «подпиши» подпись нажимается и без выбранного номера");
  assert.match(cls, /this\.sel = this\.p\.pins \? null : this\.p\.zones\[0\]\?\.id \?\? null/, "у «подпиши» сначала номер не выбран");
  assert.match(cls, /if \(!this\.p\.pins\) \{ this\.put\(lid\); return; \}/, "у «разметь кристалл» без номеров — как раньше");
  const css = (await import("node:fs")).readFileSync(new URL("../../web/styles/app.css", import.meta.url), "utf8");
  assert.match(css, /\.lbl-name\.brush, \.pin-chip\.brush \{/);
  assert.match(css, /\.lbl-side \{ display: contents; \}/);
});

test("pinout: фокус клавиатуры остаётся на том же контакте и подписи после перерисовки (Enter кистью, Esc доходит)", async () => {
  const t = await pinoutEngine();
  t.chip("v12").focus();
  t.chip("v12").fire("click", { detail: 0 });
  assert.equal(doc.activeElement, t.chip("v12"), "фокус на новой кнопке той же подписи");
  t.pin(2).focus();
  t.pin(2).fire("keydown", { key: "Enter" });
  assert.equal((doc.activeElement as El).getAttribute("data-pin"), "2", "фокус на перерисованном контакте 2");
  (doc.activeElement as El).fire("keydown", { key: "Escape" });
  assert.equal(t.chip("v12").getAttribute("aria-pressed"), "false", "Esc с перерисованного контакта снял кисть");
  doc.activeElement = null;
});

// Раунд C/B (30.12): глазок пароля, флаги по цветам (контраст, CSS = легенда), деление кристаллов в банке, «линия данных».
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { check } from "../../web/src/core/check.ts";

// ---------- мини-DOM (только то, что нужно h/icon/s и полям пароля) ----------
class El {
  tagName: string; attrs = new Map<string, string>(); children: (El | Txt)[] = []; listeners = new Map<string, ((e: unknown) => void)[]>();
  parent: El | null = null; classList = { add: (c: string) => this.cls(c, true), remove: (c: string) => this.cls(c, false), toggle: (c: string, on?: boolean) => this.cls(c, on ?? !this.has(c)), contains: (c: string) => this.has(c) };
  style = { setProperty: () => undefined };
  constructor(tag: string) { this.tagName = tag.toUpperCase(); }
  private has(c: string) { return (this.attrs.get("class") ?? "").split(/\s+/).includes(c); }
  private cls(c: string, on: boolean) { const s = new Set((this.attrs.get("class") ?? "").split(/\s+/).filter(Boolean)); on ? s.add(c) : s.delete(c); this.attrs.set("class", [...s].join(" ")); return on; }
  setAttribute(k: string, v: string) { this.attrs.set(k, String(v)); }
  getAttribute(k: string) { return this.attrs.get(k) ?? null; }
  get id() { return this.attrs.get("id") ?? ""; } set id(v: string) { this.attrs.set("id", v); }
  get type() { return this.attrs.get("type") ?? ""; } set type(v: string) { this.attrs.set("type", v); }
  get title() { return this.attrs.get("title") ?? ""; } set title(v: string) { this.attrs.set("title", v); }
  get textContent(): string { return this.children.map((c) => c.textContent).join(""); }
  set textContent(v: string) { this.children = [new Txt(v)]; }
  append(...k: (El | Txt | string)[]) { for (const x of k) { const n = typeof x === "string" ? new Txt(x) : x; if (n instanceof El) n.parent = this; this.children.push(n); } }
  replaceChildren(...k: (El | Txt | string)[]) { this.children = []; this.append(...k); }
  addEventListener(t: string, f: (e: unknown) => void) { this.listeners.set(t, [...(this.listeners.get(t) ?? []), f]); }
  removeEventListener() {}
  click() { for (const f of this.listeners.get("click") ?? []) f({ preventDefault() {}, stopPropagation() {}, target: this }); }
  matches(sel: string) { return sel.split(",").some((s) => s.trim().toUpperCase() === this.tagName); }
  querySelector(sel: string): El | null { for (const c of this.children) if (c instanceof El) { if (c.matches(sel)) return c; const r = c.querySelector(sel); if (r) return r; } return null; }
}
class Txt { textContent: string; constructor(t: string) { this.textContent = t; } }
(globalThis as Record<string, unknown>).document = { createElement: (t: string) => new El(t), createElementNS: (_n: string, t: string) => new El(t), createTextNode: (t: string) => new Txt(t),
  addEventListener() {}, removeEventListener() {} };
(globalThis as Record<string, unknown>).Node = El;

test("пароль: скрыт по умолчанию, глазок «Показать пароль»/«Скрыть пароль», aria-pressed", async () => {
  const { passwordInput, passwordOutput } = await import("../../web/src/ui/password.ts");
  const f = passwordInput("pw", "current-password") as unknown as { input: El; eye: El; wrap: El };
  assert.equal(f.input.type, "password");
  assert.equal(f.eye.getAttribute("aria-pressed"), "false");
  assert.equal(f.eye.getAttribute("aria-label"), "Показать пароль");
  assert.equal(f.eye.getAttribute("aria-controls"), "pw");
  assert.equal(f.eye.getAttribute("type"), "button");
  f.eye.click();
  assert.equal(f.input.type, "text");
  assert.equal(f.eye.getAttribute("aria-pressed"), "true");
  assert.equal(f.eye.getAttribute("aria-label"), "Скрыть пароль");
  f.eye.click();
  assert.equal(f.input.type, "password");
  // карточка студента: пароль от преподавателя тоже скрыт точками, пока не нажат глазок
  const o = passwordOutput("abcd1234", "Пароль от преподавателя") as unknown as { out: El; eye: El };
  assert.equal(o.out.textContent, "••••••••");
  assert.match(o.out.getAttribute("aria-label")!, /скрыт/);
  o.eye.click();
  assert.equal(o.out.textContent, "abcd1234");
  o.eye.click();
  assert.equal(o.out.textContent, "••••••••");
});

test("флаги: у каждого вида свой цвет и буква, цвет в CSS = легенда, контраст ≥ 4.5 (буква) и ≥ 3 (плашка)", async () => {
  const { FLAG_META, FLAG_ORDER, flagBadge } = await import("../../web/src/ui/flags.ts");
  const css = readFileSync(new URL("../../web/styles/app.css", import.meta.url), "utf8");
  const lum = (hex: string) => {
    const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * c[0]! + 0.7152 * c[1]! + 0.0722 * c[2]!;
  };
  const ratio = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x! + 0.05) / (y! + 0.05); };
  assert.equal(new Set(FLAG_ORDER.map((k) => FLAG_META[k].color)).size, FLAG_ORDER.length, "цвета разные");
  assert.equal(new Set(FLAG_ORDER.map((k) => FLAG_META[k].letter)).size, FLAG_ORDER.length, "буквы разные");
  assert.equal(FLAG_META.copy.color, "#C2410C"); // оранжевый
  assert.equal(FLAG_META.tab_hidden.color, "#7A4B22"); // коричневый
  for (const k of FLAG_ORDER) {
    const m = new RegExp(`\\.flag-${k} \\{ background: (#[0-9A-F]{6}); \\}`, "i").exec(css);
    assert.ok(m, `в app.css нет .flag-${k}`);
    assert.equal(m![1]!.toUpperCase(), FLAG_META[k].color.toUpperCase(), k);
    assert.ok(ratio("#FFFFFF", FLAG_META[k].color) >= 4.5, `${k}: белая буква ${ratio("#FFFFFF", FLAG_META[k].color).toFixed(2)}`);
    const b = flagBadge(k, 3) as unknown as El;
    assert.match(b.getAttribute("title")!, /сигнал, не наказание/);
    assert.match(b.getAttribute("aria-label")!, new RegExp(FLAG_META[k].name));
    assert.ok(b.textContent.startsWith(FLAG_META[k].letter) && b.textContent.endsWith("3"));
  }
});

let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  execFileSync("python3", ["-I", "tools/build_bank.py", "--out", out], { cwd: new URL("../..", import.meta.url).pathname, stdio: "pipe", env: { ...process.env, PYTHONHASHSEED: "0" } });
  bank = JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8"));
  rmSync(out, { recursive: true, force: true });
});

test("кристаллы (правка 30.12): «Что на кристалле» целиком в работе 1.1 (wo-1.9), дублей split_dies нет; работы главы — как в chapter.json", () => {
  // раунд B делил кристаллы: cpu-* → wo-1.9, chip-* → wo-1.10 (tools/split_dies.py). В раунде «структура главы» МЕТОДИСТ
  // слил главу в две работы и вернул кристаллы одним блоком в 1.1 (w1-*, все типы) — дубли cpu-/chip- убраны.
  const photosOf = (key: string) => bank.tasks[key]!.instances.flatMap((i) => [i.photo, ...((i as { photos?: string[] }).photos ?? [])]).filter(Boolean) as string[];
  const die = (k: string) => photosOf(k).some((p) => p.startsWith("die-"));
  const ch = bank.chapters[0]!;
  const in19 = ch.workOrders.find((w) => w.id === "wo-1.9")!.tasks.filter(die);
  assert.ok(in19.length >= 5, `в 1.1 заданий на кристаллах: ${in19.length}`);
  assert.deepEqual(Object.keys(bank.tasks).filter((k) => /^ch1\/wo-1\.9\/cpu-|^ch1\/wo-1\.10\/chip-/.test(k)), [], "дублей split_dies нет");
  // карта переноса: прежние cpu-*/chip-*/wo-1.1 — на задания 1.1
  for (const [o, n] of Object.entries(ch.merge?.tasks ?? {}))
    if (/\/wo-1\.(9\/cpu-|10\/chip-)/.test(o)) assert.ok(n.startsWith("ch1/wo-1.9/"), `${o} → ${n}`);
  const wos = ch.workOrders;
  // правка 31.12: число работ берётся из content/chapter-1/chapter.json (сейчас три: 1.1, 1.2, 1.3 = wo-1.11), номер — по позиции
  const listed = (JSON.parse(readFileSync(new URL("../../content/chapter-1/chapter.json", import.meta.url), "utf8")) as { workOrders: string[] })
    .workOrders.map((f) => f.replace(/\.json$/, ""));
  assert.deepEqual(wos.map((w) => w.id), listed);
  assert.deepEqual(wos.map((w) => w.no), listed.map((_, k) => `1.${k + 1}`));
  assert.deepEqual(listed.slice(0, 2), ["wo-1.9", "wo-1.10"], "1.1 и 1.2 на месте");
  // обязательные — в конце базы своей работы (раскладка 31.12: в 1.1 их нет, в 1.2 и 1.3 есть); в прохождении — вперемешку (§28)
  let withMand = 0;
  for (const w of wos) {
    const nos = w.tasks.map((k) => bank.tasks[k]!.mandatory === true);
    const firstM = nos.indexOf(true);
    if (firstM < 0) continue;
    withMand++;
    assert.ok(firstM > 0 && nos.slice(firstM).every(Boolean), `${w.id}: после обязательных обычных нет`);
  }
  assert.ok(withMand >= 1, "обязательные вопросы есть хотя бы в одной работе главы 1");
});

test("линия данных: генератор и проверка (MSB/LSB, инверсия, частично), SPI режимы 0–3", () => {
  const byKey = (k: string) => ({ t: bank.tasks[k]!, a: bank.answers[k]! });
  const { t: line, a: la } = byKey("ch1/wo-1.10/linebits");
  assert.equal(line.instances.length, 100);
  const p0 = line.instances[0]!.payload as { mode: string; bytes: string[]; order: string; n: number };
  assert.equal(p0.mode, "line"); assert.equal(p0.order, "msb"); assert.match(p0.bytes[0]!, /^[01]{4} [01]{4}$/);
  const want = p0.bytes[0]!.replace(" ", "").split("").map(Number);
  assert.deepEqual(la[0]!.bits, want, "MSB: биты как в записи слева направо");
  assert.equal(check("uartbuild", p0, la[0]!, { bits: want }).result, "correct");
  assert.equal(check("uartbuild", p0, la[0]!, { bits: [...want].reverse() }).errorCode, "E-LINE-ORDER");
  assert.equal(check("uartbuild", p0, la[0]!, { bits: want.map((b) => 1 - b) }).errorCode, "E-LINE-INV");
  const one = [...want]; one[3] = 1 - one[3]!;
  const r1 = check("uartbuild", p0, la[0]!, { bits: one });
  assert.deepEqual([r1.result, r1.errorCode], ["partial", "E-LINE-BITS"]);
  assert.equal(check("uartbuild", p0, la[0]!, { bits: [0, 1] }).result, "wrong");
  const { t: l2, a: l2a } = byKey("ch1/wo-1.10/linebits2");
  const p2 = l2.instances[0]!.payload as { bytes: string[]; order: string; n: number };
  assert.equal(p2.n, 2); assert.equal(p2.order, "lsb"); assert.match(p2.bytes[0]!, /^0x[0-9A-F]{2}$/);
  const b0 = parseInt(p2.bytes[0]!, 16);
  assert.deepEqual(l2a[0]!.bits.slice(0, 8), [0, 1, 2, 3, 4, 5, 6, 7].map((k) => (b0 >> k) & 1), "LSB: младший бит первым");
  const { t: spi } = byKey("ch1/wo-1.10/spibits");
  const modes = new Set(spi.instances.map((i) => { const p = i.payload as { cpol: number; cpha: number }; return p.cpol * 2 + p.cpha; }));
  assert.deepEqual([...modes].sort(), [0, 1, 2, 3]);
  assert.ok(!JSON.stringify(spi.instances).includes('"bits"'), "ответ не в payload");
});

test("демо-хранилище: компактное сохранение влезает в localStorage и читается обратно без потерь", async () => {
  const { MockApi, MemoryKV } = await import("../../web/src/api/mock.ts");
  const { compactStore, expandStore } = await import("../../web/src/api/mock-server.ts");
  const kv = new MemoryKV();
  const api = new MockApi({ bank, kv, seed: true });
  await api.demoLogin!("student");
  const raw = kv.getItem("ksik-demo-v1")!;
  // квота localStorage браузера ~5 млн символов; 4 млн проверены в Chrome (правка 30.12) — запас под рост работ
  assert.ok(raw.length < 4_600_000, `демо-хранилище ${raw.length} символов — не влезет в localStorage, вход в демо «зависнет»`);
  const st = expandStore(JSON.parse(raw));
  const again = JSON.stringify(compactStore(expandStore(JSON.parse(JSON.stringify(compactStore(st))))));
  assert.equal(again, JSON.stringify(compactStore(st)), "compact ∘ expand устойчиво");
  const open = st.attempts.find((a) => a.answeredAt && a.stored && st.runs.find((r) => r.id === a.runId)?.status === "in_progress");
  if (open) assert.ok("feedback" in (open.stored as object));
  assert.ok(st.attempts.every((a) => Array.isArray(a.actions) && Array.isArray(a.inspected) && a.score !== undefined));
  assert.ok(st.runs.every((r) => r.items.every((i) => Array.isArray(i.shown) && typeof i.solved === "boolean")));
  const t0 = Date.now();
  await api.chapters();
  assert.ok(Date.now() - t0 < 10_000, "второй запрос не пересобирает демо");
});

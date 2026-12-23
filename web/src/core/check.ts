// Проверка ответов для ДЕМО (MockApi). Зеркало server/checks.py — CONTRACT.md §7.
// Обе реализации обязаны проходить tests/fixtures/check-cases.json.
// Чистые функции: без DOM, без хранилища, без времени.

export type CheckResult = {
  result: "correct" | "wrong" | "partial";
  score: number;
  errorCode: string | null;
  marks?: { index: number; zoneId: string }[];
};
export type Zone = { id: string; name: string; poly?: [number, number][]; background?: true };
export type PhotoCtx = { zones: Zone[]; width: number; height: number };
export type CheckCtx = { zones?: Zone[]; width?: number; height?: number; inspected?: string[]; photos?: Record<string, PhotoCtx> };
type Obj = Record<string, any>;

const DEFAULT_TOL = 0.006;

function err(answer: Obj, engine: string, key?: string | null): string {
  const errs: Obj = answer.errors ?? {};
  if (key != null && key in errs) return errs[key];
  return answer.defaultError ?? `E-${engine.toUpperCase()}-WRONG`;
}

function res(result: CheckResult["result"], code: string | null, extra: Partial<CheckResult> = {}): CheckResult {
  const score = { correct: 1, partial: 0.5, wrong: 0 }[result];
  return { result, score, errorCode: result === "correct" ? null : code, ...extra };
}

// ---------- геометрия (доли 0..1; расстояния — в пикселях исходного снимка) ----------
export function pointInPoly(x: number, y: number, poly: [number, number][]): boolean {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i]!;
    const [xj, yj] = poly[j]!;
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export function distToPolyPx(x: number, y: number, poly: [number, number][], w: number, h: number): number {
  const px = x * w, py = y * h;
  let best = Infinity;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i]!, b = poly[(i + 1) % poly.length]!;
    const ax = a[0] * w, ay = a[1] * h, dx = b[0] * w - ax, dy = b[1] * h - ay;
    const L = dx * dx + dy * dy;
    const t = L === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / L));
    best = Math.min(best, Math.hypot(px - (ax + t * dx), py - (ay + t * dy)));
  }
  return best;
}

export function zoneAt(x: number, y: number, zones: Zone[], w: number, h: number, tol: number, prefer: string[] = []): string {
  const tolPx = tol * Math.max(w, h);
  const hits = zones
    .filter((z) => z.poly && (pointInPoly(x, y, z.poly) || distToPolyPx(x, y, z.poly, w, h) <= tolPx))
    .map((z) => z.id);
  return hits.find((id) => prefer.includes(id)) ?? hits[0] ?? "background";
}

// ---------- движки ----------
function checkFind(payload: Obj, answer: Obj, response: Obj, ctx: CheckCtx): CheckResult {
  const marks: { x: number; y: number }[] = response.marks ?? [];
  const targets: string[] = answer.targets;
  const tol: number = answer.tol ?? DEFAULT_TOL;
  const hit = marks.map((m) => zoneAt(m.x, m.y, ctx.zones ?? [], ctx.width ?? 1, ctx.height ?? 1, tol, targets));
  const out = hit.map((zoneId, i) => ({ index: i + 1, zoneId }));
  if (!marks.length) return res("wrong", err(answer, "find"), { marks: out });
  if (payload.mode === "single") {
    const z = hit[hit.length - 1]!;
    return res(targets.includes(z) ? "correct" : "wrong", err(answer, "find", z), { marks: out });
  }
  const found = new Set(hit.filter((z) => targets.includes(z)));
  const extra = hit.filter((z) => !targets.includes(z));
  if (found.size === targets.length && !extra.length) return res("correct", null, { marks: out });
  return res(found.size ? "partial" : "wrong", err(answer, "find", extra[0] ?? null), { marks: out });
}

function checkLabel(payload: Obj, answer: Obj, response: Obj): CheckResult {
  const assign: Obj = response.assign ?? {};
  let ok = 0;
  let firstBad: string | null = null;
  for (const z of payload.zones as { id: string }[]) {
    const lab = assign[z.id];
    if (lab != null && (answer.accept[z.id] ?? []).includes(lab)) ok++;
    else if (firstBad == null && lab != null) firstBad = lab;
  }
  if (ok === payload.zones.length) return res("correct", null);
  return res(ok ? "partial" : "wrong", err(answer, "label", firstBad));
}

function checkChoice(payload: Obj, answer: Obj, response: Obj): CheckResult {
  const sel = [...new Set<string>(response.selected ?? [])];
  const correct = new Set<string>(answer.correct);
  if (sel.length === correct.size && sel.every((s) => correct.has(s))) return res("correct", null);
  const bad = sel.filter((s) => !correct.has(s));
  const good = sel.filter((s) => correct.has(s));
  return res(good.length && payload.multiple ? "partial" : "wrong", err(answer, "choice", bad[0] ?? null));
}

function checkMatch(_payload: Obj, answer: Obj, response: Obj): CheckResult {
  const pairs: Obj = response.pairs ?? {};
  const want: Obj = answer.pairs;
  const keys = Object.keys(want);
  const ok = keys.filter((k) => pairs[k] === want[k]).length;
  if (ok === keys.length && Object.keys(pairs).length === keys.length) return res("correct", null);
  return res(ok ? "partial" : "wrong", err(answer, "match"));
}

export function normText(s: string): string {
  return (s ?? "").trim().replace(/\s+/g, " ").toLowerCase();
}

export function parseNumber(s: string, unit: string | null): number | null {
  let t = (s ?? "").trim().replace(/\u00a0/g, " ");
  if (unit && t.toLowerCase().endsWith(unit.toLowerCase())) t = t.slice(0, -unit.length);
  t = t.replace(/ /g, "").replace(/,/g, ".");
  return /^[+-]?[0-9]+(\.[0-9]+)?$/.test(t) ? Number(t) : null;
}

export function parseHex(s: string): number | null {
  let t = (s ?? "").trim().toLowerCase().replace(/ /g, "");
  if (t.startsWith("0x")) t = t.slice(2);
  else if (t.endsWith("h")) t = t.slice(0, -1);
  return /^[0-9a-f]+$/.test(t) ? parseInt(t, 16) : null;
}

function checkInput(payload: Obj, answer: Obj, response: Obj): CheckResult {
  const raw: string = response.value ?? "";
  if (payload.kind === "number") {
    const v = parseNumber(raw, payload.unit ?? null);
    const n = answer.number;
    return res(v !== null && Math.abs(v - n.value) <= n.tol ? "correct" : "wrong", err(answer, "input", normText(raw)));
  }
  if (payload.kind === "hex") {
    if (parseHex(raw) === answer.hex) return res("correct", null);
    if (binaryInsteadOfHex(raw, answer.hex) && !(normText(raw) in (answer.errors ?? {}))) return res("wrong", "E-HEX-BIN");
    return res("wrong", err(answer, "input", normText(raw)));
  }
  const ok = (answer.text as string[]).map(normText).includes(normText(raw));
  return res(ok ? "correct" : "wrong", err(answer, "input", normText(raw)));
}

export function bitReverse8(b: number): number {
  return parseInt(b.toString(2).padStart(8, "0").split("").reverse().join(""), 2);
}

/** Двоичная запись: 8 цифр 0/1 (пробелы, 0b, суффикс b допускаются) → число; иначе null. Зеркало parse_bin. */
export function parseBin(s: string): number | null {
  let t = (s ?? "").trim().toLowerCase().replace(/[ _]/g, "");
  if (t.startsWith("0b")) t = t.slice(2);
  else if (t.endsWith("b") && t.length === 9) t = t.slice(0, -1);
  return /^[01]{8}$/.test(t) ? parseInt(t, 2) : null;
}
/** Ввёл верную ДВОИЧНУЮ запись там, где нужен HEX. */
export function binaryInsteadOfHex(raw: string, want: number): boolean {
  return !(raw ?? "").trim().toLowerCase().startsWith("0x") && parseBin(raw) === want;
}

function checkUart(payload: Obj, answer: Obj, response: Obj): CheckResult {
  const raw: string = response.value ?? "";
  const b: number = answer.byte;
  if (payload.ask === "bin") {
    const v = parseBin(raw);
    if (v === b) return res("correct", null);
    if (v !== null && v === bitReverse8(b)) return res("wrong", "E-UART-LINE");
    if (parseHex(raw) === b && !/^\s*[01]{8}\s*$/.test(raw)) return res("wrong", "E-UART-NEEDBIN");
    return res("wrong", err(answer, "uart"));
  }
  const v = parseHex(raw);
  if (v === b) return res("correct", null);
  if (binaryInsteadOfHex(raw, b)) return res("wrong", "E-HEX-BIN");
  if (v !== null && v === bitReverse8(b)) return res("wrong", "E-UART-MSB");
  const vb = parseBin(raw);
  if (vb !== null && vb === bitReverse8(b)) return res("wrong", "E-UART-LINE");
  return res("wrong", err(answer, "uart"));
}

/** Построй кадр 8N1: bits = [старт, d0..d7 (младший первым), стоп]. */
function checkUartBuild(_payload: Obj, answer: Obj, response: Obj): CheckResult {
  const bits: number[] = response.bits ?? [];
  if (bits.length !== 10) return res("wrong", err(answer, "uartbuild"));
  const b: number = answer.byte;
  const data = bits.slice(1, 9);
  const want = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => (b >> i) & 1);
  const eq = (x: number[], y: number[]) => x.length === y.length && x.every((v, i) => v === y[i]);
  const frameOk = bits[0] === 0 && bits[9] === 1;
  const frameCode = bits[0] !== 0 ? "E-UART-START" : "E-UART-STOP";
  if (frameOk && eq(data, want)) return res("correct", null);
  if (eq(data, want)) return res("partial", frameCode);
  if (eq(data, [...want].reverse())) return res("wrong", "E-UART-MSB");
  if (!frameOk) return res("wrong", frameCode);
  return res("wrong", err(answer, "uartbuild"));
}

/** Серия «найди узел»: одна отметка на вопрос; засчитано, если в любой зоне из targets шага. Зеркало check_series. */
function checkSeries(payload: Obj, answer: Obj, response: Obj, ctx: CheckCtx): CheckResult {
  const marks: ({ x: number; y: number } | null)[] = response.marks ?? [];
  const steps: Obj[] = answer.steps;
  const photos: string[] = payload.photos ?? [];
  const out: { index: number; zoneId: string }[] = [];
  let ok = 0;
  let firstBad: [Obj, string | null] | null = null;
  steps.forEach((st, i) => {
    const m = marks[i];
    const pid = photos[payload.steps[i].photo]!;
    const pc = ctx.photos?.[pid] ?? { zones: [], width: 1, height: 1 };
    if (!m || typeof m !== "object") { out.push({ index: i + 1, zoneId: null as unknown as string }); if (!firstBad) firstBad = [st, null]; return; }
    const z = zoneAt(m.x, m.y, pc.zones, pc.width, pc.height, answer.tol ?? DEFAULT_TOL, st.targets);
    out.push({ index: i + 1, zoneId: z });
    if ((st.targets as string[]).includes(z)) ok++;
    else if (!firstBad) firstBad = [st, z];
  });
  if (ok === steps.length) return res("correct", null, { marks: out });
  let code: string = answer.defaultError ?? "E-SERIES-MISS";
  if (firstBad) {
    const [st, z] = firstBad as [Obj, string | null];
    code = st.errors?.[z ?? ""] ?? st.defaultError ?? code;
  }
  return res(ok ? "partial" : "wrong", code, { marks: out });
}

function checkOrder(_payload: Obj, answer: Obj, response: Obj): CheckResult {
  const got: string[] = response.order ?? [];
  const want: string[] = answer.order;
  if (got.length === want.length && got.every((v, i) => v === want[i])) return res("correct", null);
  const same = got.filter((v, i) => v === want[i]).length;
  return res(same * 2 >= want.length && got.length === want.length ? "partial" : "wrong", err(answer, "order"));
}

/** Стенд: зона неисправности под кликом (ключ faultZones) или null — «Здесь ошибки нет». */
export function locate(answer: Obj, x: number, y: number, w: number, h: number): { id: string; label?: string } | null {
  const zones: Zone[] = (answer.faultZones ?? []).filter((z: Zone) => z.poly);
  const id = zoneAt(x, y, zones, w, h, answer.tol ?? DEFAULT_TOL);
  return (zones.find((z) => z.id === id) as { id: string; label?: string } | undefined) ?? null;
}

function checkDiag(_payload: Obj, answer: Obj, response: Obj, ctx: CheckCtx): CheckResult {
  const inspected = new Set(ctx.inspected ?? []);
  const causeOk = response.cause === answer.cause;
  const actionOk = response.action === answer.action;
  if (!(answer.mustInspect as string[]).every((p) => inspected.has(p))) return res("wrong", "E-DIAG-NOINSPECT");
  const faults: string[] = (answer.faultZones ?? []).map((z: { id: string }) => `@${z.id}`);
  if (faults.length && !faults.some((f) => inspected.has(f))) return res("wrong", "E-DIAG-NOLOCATE");
  if (causeOk && actionOk) return res("correct", null);
  const key = !actionOk ? response.action : response.cause;
  return res(causeOk || actionOk ? "partial" : "wrong", err(answer, "diag", key));
}

const ENGINES: Record<string, (p: Obj, a: Obj, r: Obj, c: CheckCtx) => CheckResult> = {
  find: checkFind, label: checkLabel, choice: checkChoice, match: checkMatch,
  input: checkInput, uart: checkUart, diag: checkDiag, uartbuild: checkUartBuild, series: checkSeries, order: checkOrder,
};

export function check(engine: string, payload: Obj, answer: Obj, response: Obj, ctx: CheckCtx = {}): CheckResult {
  const fn = ENGINES[engine];
  if (!fn) throw new Error(`неизвестный движок ${engine}`);
  return fn(payload, answer, response ?? {}, ctx);
}

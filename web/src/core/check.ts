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
export type CheckCtx = { zones?: Zone[]; width?: number; height?: number; inspected?: string[] };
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
    return res(parseHex(raw) === answer.hex ? "correct" : "wrong", err(answer, "input", normText(raw)));
  }
  const ok = (answer.text as string[]).map(normText).includes(normText(raw));
  return res(ok ? "correct" : "wrong", err(answer, "input", normText(raw)));
}

export function bitReverse8(b: number): number {
  return parseInt(b.toString(2).padStart(8, "0").split("").reverse().join(""), 2);
}

function checkUart(_payload: Obj, answer: Obj, response: Obj): CheckResult {
  const v = parseHex(response.value ?? "");
  if (v === answer.byte) return res("correct", null);
  if (v !== null && v === bitReverse8(answer.byte)) return res("wrong", "E-UART-MSB");
  return res("wrong", err(answer, "uart"));
}

function checkDiag(_payload: Obj, answer: Obj, response: Obj, ctx: CheckCtx): CheckResult {
  const inspected = new Set(ctx.inspected ?? []);
  const causeOk = response.cause === answer.cause;
  const actionOk = response.action === answer.action;
  if (!(answer.mustInspect as string[]).every((p) => inspected.has(p))) return res("wrong", "E-DIAG-NOINSPECT");
  if (causeOk && actionOk) return res("correct", null);
  const key = !actionOk ? response.action : response.cause;
  return res(causeOk || actionOk ? "partial" : "wrong", err(answer, "diag", key));
}

const ENGINES: Record<string, (p: Obj, a: Obj, r: Obj, c: CheckCtx) => CheckResult> = {
  find: checkFind, label: checkLabel, choice: checkChoice, match: checkMatch,
  input: checkInput, uart: checkUart, diag: checkDiag,
};

export function check(engine: string, payload: Obj, answer: Obj, response: Obj, ctx: CheckCtx = {}): CheckResult {
  const fn = ENGINES[engine];
  if (!fn) throw new Error(`неизвестный движок ${engine}`);
  return fn(payload, answer, response ?? {}, ctx);
}

// Какие задания выдать за одно прохождение работы — правка заказчика 31.12.2026 (CONTRACT §27).
// Зеркало server/pick.py (общие случаи — tests/fixtures/pick-cases.json).
// База работы не урезается: при старте прохождения выдаётся perRun заданий (по умолчанию 100): все обязательные,
// интерактивных ≥ 70 % от выданных (если хватает места и заданий), остальное — по участкам лекции (каждое следующее —
// из участка, откуда взято меньше всего); сначала невиденные студентом задания, затем с невиденным фото (§14.1а);
// при равенстве — H(seed|ключ). pickTasks — выбранные в порядке базы; порядок прохождения даёт mixOrder (§28):
// пачки интерактивных и текстовых по 1–3 чередуются, у каждого студента свой порядок. В работе ≤ perRun заданий — все.
import { H } from "./variants.ts";

export const TEXT_ENGINES = new Set(["choice", "input", "uart", "scope"]);
export const INTERACTIVE_PCT = 70;

export type PickMeta = { mandatory?: boolean; engine?: string | null; type?: string | null; lecture?: { label?: string | null } | null };

export const isInteractive = (engine: string | null | undefined): boolean => !TEXT_ENGINES.has(engine ?? "");
export const topicOf = (m: PickMeta): string => m.lecture?.label || m.type || "";

export async function pickTasks(o: {
  keys: string[]; meta: (key: string) => PickMeta; n: number; seed: string;
  seen?: ReadonlySet<string>; stale?: ReadonlySet<string>; interactivePct?: number;
  /** §28: задания, которые остаются (перевод начатого прохождения на 100 — уже отвеченные), не больше n */
  keep?: readonly string[];
}): Promise<string[]> {
  const { keys, meta, n, seed } = o;
  if (keys.length <= n) return [...keys];
  const seen = o.seen ?? new Set<string>(), stale = o.stale ?? new Set<string>();
  const pct = o.interactivePct ?? INTERACTIVE_PCT;
  const kset = new Set(o.keep ?? []);
  const fixed = keys.filter((k) => kset.has(k));
  fixed.push(...keys.filter((k) => meta(k).mandatory && !kset.has(k)).slice(0, Math.max(0, n - fixed.length)));
  const fset = new Set(fixed);
  const mand = fixed;
  const rest = Math.max(0, n - mand.length);
  const inter = keys.filter((k) => !fset.has(k) && !meta(k).mandatory && isInteractive(meta(k).engine));
  const text = keys.filter((k) => !fset.has(k) && !meta(k).mandatory && !isInteractive(meta(k).engine));
  const need = Math.max(0, Math.ceil((pct * n) / 100) - mand.filter((k) => isInteractive(meta(k).engine)).length);
  let wantI = Math.min(inter.length, rest, need);
  const wantT = Math.min(text.length, rest - wantI);
  wantI = Math.min(inter.length, rest - wantT);
  const h = new Map<string, number>();
  for (const k of [...inter, ...text]) h.set(k, await H(`${seed}|${k}`));
  const taken = new Map<string, number>();   // общий счёт по участкам: текстовые добирают участки, не покрытые интерактивными
  const chosen = new Set([...mand, ...spread(inter, wantI, meta, h, seen, stale, taken), ...spread(text, wantT, meta, h, seen, stale, taken)]);
  return keys.filter((k) => chosen.has(k));
}

function spread(cands: string[], m: number, meta: (k: string) => PickMeta, h: Map<string, number>,
  seen: ReadonlySet<string>, stale: ReadonlySet<string>, taken: Map<string, number>): string[] {
  const tier = (k: string): [number, number] => [seen.has(k) ? 1 : 0, stale.has(k) ? 1 : 0];
  const left = [...cands].sort((a, z) => {
    const ta = tier(a), tz = tier(z);
    return ta[0] - tz[0] || ta[1] - tz[1] || h.get(a)! - h.get(z)! || (a < z ? -1 : a > z ? 1 : 0);
  });
  const out: string[] = [];
  while (out.length < m && left.length) {
    const t0 = tier(left[0]!);
    let bestI = 0, best: number | null = null;
    for (let i = 0; i < left.length; i++) {
      const t = tier(left[i]!);
      if (t[0] !== t0[0] || t[1] !== t0[1]) break;
      const r = taken.get(topicOf(meta(left[i]!))) ?? 0;
      if (best == null || r < best) { bestI = i; best = r; if (r === 0) break; }
    }
    const k = left.splice(bestI, 1)[0]!;
    const tp = topicOf(meta(k));
    taken.set(tp, (taken.get(tp) ?? 0) + 1);
    out.push(k);
  }
  return out;
}

async function parts(total: number, runs: number, cap: number, seed: string, tag: string): Promise<number[]> {
  const out = new Array<number>(runs).fill(1);
  for (let j = 0; j < total - runs; j++) {
    const free = out.map((v, i) => (v < cap ? i : -1)).filter((i) => i >= 0);
    out[free[(await H(`${seed}|part|${tag}|${j}`)) % free.length]!]! += 1;
  }
  return out;
}

export const MAX_RUN = 3;
const ceilDiv = (a: number, b: number) => Math.floor((a + b - 1) / b);

/** §28 = server/pick.py mix: head (уже отвеченные при переводе на 100) — первыми, как были; остальные — пачками
 *  интерактивных и текстовых по 1..3 вперемешку; число и длина пачек — от seed, внутри вида — по H(seed|mix|ключ). */
export async function mixOrder(keys: string[], meta: (k: string) => PickMeta, seed: string, head: readonly string[] = []): Promise<string[]> {
  const all = new Set(keys);
  const hd = head.filter((k) => all.has(k));
  const hs = new Set(hd);
  const rest = keys.filter((k) => !hs.has(k));
  const hk = new Map<string, number>();
  for (const k of rest) hk.set(k, await H(`${seed}|mix|${k}`));
  const order = (l: string[]) => l.sort((a, z) => hk.get(a)! - hk.get(z)! || (a < z ? -1 : a > z ? 1 : 0));
  const ii = order(rest.filter((k) => isInteractive(meta(k).engine)));
  const tt = order(rest.filter((k) => !isInteractive(meta(k).engine)));
  const a = ii.length, b = tt.length;
  if (!a || !b) return [...hd, ...ii, ...tt];
  const capA = Math.max(MAX_RUN, ceilDiv(a, b + 1)), capB = Math.max(MAX_RUN, ceilDiv(b, a + 1));
  const loA = ceilDiv(a, capA), loB = ceilDiv(b, capB);
  const pairs: [number, number][] = [];
  for (let ra = loA; ra <= a; ra++) for (const rb of [ra - 1, ra, ra + 1]) if (rb >= loB && rb <= b) pairs.push([ra, rb]);
  const [ra, rb] = pairs[(await H(`${seed}|runs`)) % pairs.length]!;
  let firstI: boolean;
  if (ra > rb) firstI = true;
  else if (rb > ra) firstI = false;
  else if (hd.length) firstI = !isInteractive(meta(hd[hd.length - 1]!).engine);
  else firstI = (await H(`${seed}|first`)) % 2 === 0;
  const pa = await parts(a, ra, capA, seed, "i"), pb = await parts(b, rb, capB, seed, "t");
  const out = [...hd];
  let i = 0, t = 0;
  for (let r = 0; r < Math.max(ra, rb); r++) {
    for (const isI of firstI ? [true, false] : [false, true]) {
      if (isI && r < ra) { out.push(...ii.slice(i, i + pa[r]!)); i += pa[r]!; }
      else if (!isI && r < rb) { out.push(...tt.slice(t, t + pb[r]!)); t += pb[r]!; }
    }
  }
  return out;
}

/** Самая длинная серия заданий одного вида подряд */
export function longestRun(keys: string[], meta: (k: string) => PickMeta): number {
  let best = 0, cur = 0, prev: boolean | null = null;
  for (const k of keys) { const v = isInteractive(meta(k).engine); cur = v === prev ? cur + 1 : 1; prev = v; best = Math.max(best, cur); }
  return best;
}

export function pickSummary(keys: string[], meta: (k: string) => PickMeta) {
  const inter = keys.filter((k) => isInteractive(meta(k).engine)).length;
  return { total: keys.length, mandatory: keys.filter((k) => meta(k).mandatory).length, interactive: inter,
    interactivePct: keys.length ? Math.round((1000 * inter) / keys.length) / 10 : 0 };
}

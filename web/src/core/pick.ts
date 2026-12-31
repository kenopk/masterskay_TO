// Какие задания выдать за одно прохождение работы — правка заказчика 31.12.2026 (CONTRACT §27).
// Зеркало server/pick.py (общие случаи — tests/fixtures/pick-cases.json).
// База работы не урезается: при старте прохождения выдаётся perRun заданий (по умолчанию 100): все обязательные,
// интерактивных ≥ 70 % от выданных (если хватает места и заданий), остальное — по участкам лекции (каждое следующее —
// из участка, откуда взято меньше всего); сначала невиденные студентом задания, затем с невиденным фото (§14.1а);
// при равенстве — H(seed|ключ). Выданные — в порядке базы. В работе ≤ perRun заданий — выдаются все.
import { H } from "./variants.ts";

export const TEXT_ENGINES = new Set(["choice", "input", "uart", "scope"]);
export const INTERACTIVE_PCT = 70;

export type PickMeta = { mandatory?: boolean; engine?: string | null; type?: string | null; lecture?: { label?: string | null } | null };

export const isInteractive = (engine: string | null | undefined): boolean => !TEXT_ENGINES.has(engine ?? "");
export const topicOf = (m: PickMeta): string => m.lecture?.label || m.type || "";

export async function pickTasks(o: {
  keys: string[]; meta: (key: string) => PickMeta; n: number; seed: string;
  seen?: ReadonlySet<string>; stale?: ReadonlySet<string>; interactivePct?: number;
}): Promise<string[]> {
  const { keys, meta, n, seed } = o;
  if (keys.length <= n) return [...keys];
  const seen = o.seen ?? new Set<string>(), stale = o.stale ?? new Set<string>();
  const pct = o.interactivePct ?? INTERACTIVE_PCT;
  const mand = keys.filter((k) => meta(k).mandatory);
  const rest = Math.max(0, n - mand.length);
  const inter = keys.filter((k) => !meta(k).mandatory && isInteractive(meta(k).engine));
  const text = keys.filter((k) => !meta(k).mandatory && !isInteractive(meta(k).engine));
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

export function pickSummary(keys: string[], meta: (k: string) => PickMeta) {
  const inter = keys.filter((k) => isInteractive(meta(k).engine)).length;
  return { total: keys.length, mandatory: keys.filter((k) => meta(k).mandatory).length, interactive: inter,
    interactivePct: keys.length ? Math.round((1000 * inter) / keys.length) / 10 : 0 };
}

// Генератор ответов по ключу — ТОЛЬКО для демо-данных (сгенерированные студенты в кабинете) и тестов.
// В сборке колледжа ключей в браузере нет, этот модуль там ничего не делает.
import { bitReverse8, pointInPoly, zoneAt } from "./check.ts";
import { ENGINES12, solve12 } from "./check12.ts";   // раунд B 30.12 (§20)

type Obj = Record<string, any>;
type Zone = { id: string; poly?: [number, number][] };

export function centroid(poly: [number, number][]): { x: number; y: number } {
  // центр рамки — для прямоугольных и почти прямоугольных зон лежит внутри; у невыпуклой зоны (жгут кабелей «Г»)
  // центр может выпасть наружу — тогда среднее вершин, иначе первая точка сетки 12×12 внутри зоны
  const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
  const r4 = (v: number) => +v.toFixed(4);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const c = { x: r4((x0 + x1) / 2), y: r4((y0 + y1) / 2) };
  if (pointInPoly(c.x, c.y, poly)) return c;
  const m = { x: r4(xs.reduce((a, b) => a + b, 0) / xs.length), y: r4(ys.reduce((a, b) => a + b, 0) / ys.length) };
  if (pointInPoly(m.x, m.y, poly)) return m;
  for (let i = 1; i < 12; i++) for (let j = 1; j < 12; j++) {
    const q = { x: r4(x0 + ((x1 - x0) * i) / 12), y: r4(y0 + ((y1 - y0) * j) / 12) };
    if (pointInPoly(q.x, q.y, poly)) return q;
  }
  return c;
}

/** Ответ студента: верный (ok=true) или типичная ошибка. */
export function solve(engine: string, payload: Obj, answer: Obj, ok: boolean, zones: Zone[] = [], photoZones: Record<string, Zone[]> = {}):
  { response: Obj; inspect: string[]; locate?: { x: number; y: number }[] } {
  if (engine in ENGINES12) return { response: solve12(engine, payload, answer, ok), inspect: [] };
  switch (engine) {
    case "series": {
      const marks = (answer.steps as { targets: string[] }[]).map((st, i) => {
        const pid = payload.photos[payload.steps[i].photo];
        const z = (photoZones[pid] ?? []).find((q) => q.id === st.targets[0] && q.poly);
        return z ? centroid(z.poly!) : { x: 0.01, y: 0.01 };
      });
      if (!ok && marks.length) marks[marks.length - 1] = { x: 0.01, y: 0.01 };
      return { response: { marks }, inspect: [] };
    }
    case "order": {
      const order = [...answer.order];
      if (!ok && order.length > 1) [order[0], order[1]] = [order[1], order[0]];
      return { response: { order }, inspect: [] };
    }
    case "pinout": {
      if (answer.mode === "short") {
        const sig = Object.entries(answer.signals ?? {}) as [string, string][];
        const kind = (k: string) => (answer.kinds ?? {})[k] ?? "signal";
        const ps = sig.find(([, v]) => kind(v) === "pson"), gnd = sig.filter(([, v]) => kind(v) === "ground");
        const pins = ok && ps && gnd[0] ? [Number(ps[0]), Number(gnd[0][0])] : gnd.length > 1 ? [Number(gnd[0]![0]), Number(gnd[1]![0])] : sig.slice(0, 2).map(([k]) => Number(k));
        return { response: { pins }, inspect: [] };
      }
      const assign: Obj = {};
      for (const [no, ids] of Object.entries(answer.accept ?? {}) as [string, string[]][]) assign[no] = ids[0];
      if (!ok) {
        const ks = Object.keys(assign);
        const other = ks.find((k) => assign[k] !== assign[ks[0]!]);
        if (ks[0] && other) [assign[ks[0]], assign[other]] = [assign[other], assign[ks[0]]];
      }
      return { response: { assign }, inspect: [] };
    }
    case "uartbuild": {
      if (payload.mode === "line" || payload.mode === "spi") {   // раунд B: неверно — все биты инвертированы
        const want: number[] = answer.bits ?? [];
        return { response: { bits: ok ? [...want] : want.map((x) => 1 - x) }, inspect: [] };
      }
      const data = [0, 1, 2, 3, 4, 5, 6, 7].map((k) => (answer.byte >> k) & 1);
      return { response: { bits: [0, ...(ok ? data : [...data].reverse()), 1] }, inspect: [] };
    }
    case "find": {
      const byId = (id: string) => zones.find((z) => z.id === id && z.poly);
      if (ok) {
        const ts: string[] = payload.mode === "single" ? [answer.targets[0]] : answer.targets;
        return { response: { marks: ts.map((t) => byId(t)).filter(Boolean).map((z) => centroid(z!.poly!)) }, inspect: [] };
      }
      // неверная отметка не должна попасть в зону-цель или рядом с ней (зоны перекрываются; проверка прощает промах
      // на долю кадра) — иначе «неверный» ответ иногда засчитывался (нестабильная «лестница ТАКТ» в api.test.ts)
      const targetZones = zones.filter((z) => z.poly && answer.targets.includes(z.id));
      const clear = (z: Zone | undefined) => !!z?.poly && !answer.targets.includes(z.id)
        && zoneAt(centroid(z.poly).x, centroid(z.poly).y, targetZones as never, 1, 1, 0.05) === "background";
      const wrongZone = Object.keys(answer.errors ?? {}).map(byId).find(clear) ?? zones.find(clear);
      return { response: { marks: [wrongZone ? centroid(wrongZone.poly!) : { x: 0.03, y: 0.03 }] }, inspect: [] };
    }
    case "label": {
      const assign: Obj = {};
      for (const z of payload.zones as { id: string }[]) assign[z.id] = answer.accept[z.id]?.[0];
      if (!ok) {
        const ids = Object.keys(assign);
        const wrong = (payload.labels as { id: string }[]).find((l) => !Object.values(assign).includes(l.id));
        if (ids[0] && wrong) assign[ids[0]] = wrong.id;
      }
      return { response: { assign }, inspect: [] };
    }
    case "choice": {
      if (ok) return { response: { selected: [...answer.correct] }, inspect: [] };
      const bad = (payload.options as { id: string }[]).find((o) => !answer.correct.includes(o.id));
      return { response: { selected: bad ? [bad.id] : [] }, inspect: [] };
    }
    case "match": {
      const pairs: Obj = { ...answer.pairs };
      if (!ok) {
        const k = Object.keys(pairs);
        if (k.length > 1) [pairs[k[0]!], pairs[k[1]!]] = [pairs[k[1]!], pairs[k[0]!]];
      }
      return { response: { pairs }, inspect: [] };
    }
    case "input": {
      if (payload.kind === "number") return { response: { value: ok ? String(answer.number.value).replace(".", ",") : String(answer.number.value * 10 + 7) }, inspect: [] };
      if (payload.kind === "hex") return { response: { value: ok ? "0x" + answer.hex.toString(16).toUpperCase() : "0x00" }, inspect: [] };
      return { response: { value: ok ? answer.text[0] : "не знаю" }, inspect: [] };
    }
    case "uart": {
      const rev = bitReverse8(answer.byte);
      const b = ok ? answer.byte : rev !== answer.byte ? rev : answer.byte ^ 1;
      if (payload.ask === "bin") return { response: { value: b.toString(2).padStart(8, "0") }, inspect: [] };
      return { response: { value: "0x" + b.toString(16).toUpperCase().padStart(2, "0") }, inspect: [] };
    }
    case "diag": {
      const fz = (answer.faultZones ?? []) as Zone[];
      if (ok) return { response: { cause: answer.cause, action: answer.action }, inspect: [...answer.mustInspect],
        locate: fz[0]?.poly ? [centroid(fz[0].poly)] : [] };
      const badAction = (payload.actions as { id: string }[]).find((a) => a.id !== answer.action);
      const pts = (payload.points as { id: string }[]).map((p) => p.id).filter((p) => !answer.mustInspect.includes(p));
      return { response: { cause: answer.cause, action: badAction?.id ?? answer.action }, inspect: pts.slice(0, 2) };
    }
  }
  return { response: {}, inspect: [] };
}

/** Детерминированный ГПСЧ (mulberry32) для демо-данных. */
export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

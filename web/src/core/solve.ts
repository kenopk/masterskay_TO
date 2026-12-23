// Генератор ответов по ключу — ТОЛЬКО для демо-данных (сгенерированные студенты в кабинете) и тестов.
// В сборке колледжа ключей в браузере нет, этот модуль там ничего не делает.
import { bitReverse8 } from "./check.ts";

type Obj = Record<string, any>;
type Zone = { id: string; poly?: [number, number][] };

export function centroid(poly: [number, number][]): { x: number; y: number } {
  // центр рамки — для прямоугольных и почти прямоугольных зон лежит внутри
  const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
  return { x: +((Math.min(...xs) + Math.max(...xs)) / 2).toFixed(4), y: +((Math.min(...ys) + Math.max(...ys)) / 2).toFixed(4) };
}

/** Ответ студента: верный (ok=true) или типичная ошибка. */
export function solve(engine: string, payload: Obj, answer: Obj, ok: boolean, zones: Zone[] = [], photoZones: Record<string, Zone[]> = {}):
  { response: Obj; inspect: string[]; locate?: { x: number; y: number }[] } {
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
    case "uartbuild": {
      const data = [0, 1, 2, 3, 4, 5, 6, 7].map((k) => (answer.byte >> k) & 1);
      return { response: { bits: [0, ...(ok ? data : [...data].reverse()), 1] }, inspect: [] };
    }
    case "find": {
      const byId = (id: string) => zones.find((z) => z.id === id && z.poly);
      if (ok) {
        const ts: string[] = payload.mode === "single" ? [answer.targets[0]] : answer.targets;
        return { response: { marks: ts.map((t) => byId(t)).filter(Boolean).map((z) => centroid(z!.poly!)) }, inspect: [] };
      }
      const wrongZone = Object.keys(answer.errors ?? {}).map(byId).find(Boolean)
        ?? zones.find((z) => z.poly && !answer.targets.includes(z.id));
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

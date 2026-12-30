// §17 защита от обмена ответами (демо-зеркало server/locks.py): свой порядок вариантов у каждого студента
// и подпись ответа для поиска одинаковых неверных ответов. Хеш — FNV-1a (синхронно; с сервером совпадать не обязан:
// порядок зависит от id студента, а id в демо и на сервере разные).
import { SHUFFLE12 } from "./check12.ts";   // раунд B 30.12: причины/приборы осциллограммы, блоки согласования
type Obj = Record<string, any>;

export function fnv(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h >>> 0;
}
const shuffled = <T>(lst: T[], seed: string): T[] =>
  [...lst].map((o) => ({ o, k: fnv(`${seed}|${typeof o === "object" && o && "id" in (o as Obj) ? (o as Obj).id : String(o)}`) }))
    .sort((a, b) => a.k - b.k).map((x) => x.o);

/** Копия payload с порядком, своим для студента (как shuffle_payload сервера). «Сравни» (вариант = фото) не трогаем. */
export function shufflePayload(engine: string, payload: Obj, userId: number, taskKey: string, instance: number): Obj {
  const seed = `pshuf|${userId}|${taskKey}|${instance}`;
  const p: Obj = { ...payload };
  if (engine === "choice" && !p.photos && Array.isArray(p.options)) p.options = shuffled(p.options, `${seed}|options`);
  else if ((engine === "label" || engine === "pinout") && Array.isArray(p.labels)) p.labels = shuffled(p.labels, `${seed}|labels`);
  else if (engine === "match") for (const k of ["left", "right"]) { if (Array.isArray(p[k])) p[k] = shuffled(p[k], `${seed}|${k}`); }
  else if (engine === "diag") for (const k of ["causes", "actions"]) { if (Array.isArray(p[k])) p[k] = shuffled(p[k], `${seed}|${k}`); }
  else if (engine === "order" && Array.isArray(p.items)) p.items = shuffled(p.items, `${seed}|items`);
  else if (SHUFFLE12[engine]) for (const k of SHUFFLE12[engine]!) { if (Array.isArray(p[k])) p[k] = shuffled(p[k], `${seed}|${k}`); }
  return p;
}

const canon = (v: unknown): string => {
  if (Array.isArray(v)) return `[${v.map(canon).join(",")}]`;
  if (v && typeof v === "object") return `{${Object.keys(v as Obj).sort().map((k) => `${JSON.stringify(k)}:${canon((v as Obj)[k])}`).join(",")}}`;
  return JSON.stringify(v);
};
/** Подпись ответа (как answer_sig сервера): find/series — по зонам отметок, иначе канонический ответ. */
export function answerSig(engine: string, response: Obj, marks?: { zoneId: string | null }[] | null): string {
  if ((engine === "find" || engine === "series") && marks) {
    const z = marks.map((m) => String(m.zoneId));
    return String(fnv(canon({ z: engine === "find" ? [...z].sort() : z })));
  }
  let r: Obj = { ...response };
  if (engine === "choice") r.selected = [...(r.selected ?? [])].sort();
  if (engine === "input" || engine === "uart") r = { value: String(r.value ?? "").split(/\s+/).filter(Boolean).join(" ").toLowerCase().replace(/,/g, ".") };
  return String(fnv(canon(r)));
}

/** Тот же payload с точностью до порядка списков с id (порядок у студента свой) — для тестов и разбора. */
export function samePayload(a: unknown, b: unknown): boolean {
  const norm = (v: unknown): unknown => {
    if (Array.isArray(v)) {
      const n = v.map(norm);
      return n.every((x) => x && typeof x === "object" && "id" in (x as Obj)) ? [...n].sort((x, y) => String((x as Obj).id).localeCompare(String((y as Obj).id))) : n;
    }
    if (v && typeof v === "object") return Object.fromEntries(Object.keys(v as Obj).sort().map((k) => [k, norm((v as Obj)[k])]));
    return v;
  };
  return JSON.stringify(norm(a)) === JSON.stringify(norm(b));
}

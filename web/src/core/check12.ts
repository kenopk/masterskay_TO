// Проверка движков работы 1.2 для ДЕМО (MockApi). Зеркало server/checks12.py — CONTRACT.md §20.
// wire «Проведи провода», slider «Подбери номинал», logic «Анализатор I²C», scope «Осциллограмма»,
// place «Собери согласование», pinpick «Выводы на схеме модуля». Чистые функции.
type Obj = Record<string, any>;
export type Info12 = { right?: number; total?: number; bad?: string[]; first?: string | null; slot?: string | null; found?: number; extra?: number };
export type Result12 = { result: "correct" | "wrong" | "partial"; score: number; errorCode: string | null; info: Info12 };

function res(result: Result12["result"], code: string | null, info: Info12): Result12 {
  return { result, score: { correct: 1, partial: 0.5, wrong: 0 }[result], errorCode: result === "correct" ? null : code, info };
}
function err(answer: Obj, engine: string, key?: string | null): string {
  const e: Obj = answer.errors ?? {};
  if (key != null && key in e) return e[key];
  return answer.defaultError ?? `E-${engine.toUpperCase()}-WRONG`;
}
export function parseHex12(s: unknown): number | null {
  let t = String(s ?? "").trim().toLowerCase().replace(/ /g, "");
  if (t.startsWith("0x")) t = t.slice(2);
  else if (t.endsWith("h")) t = t.slice(0, -1);
  return t && t.length <= 8 && /^[0-9a-f]+$/.test(t) ? parseInt(t, 16) : null;
}

// ======================= wire =======================
type Dev = { id: string; name?: string; kind?: string; value?: string; pins?: { id: string; name?: string }[] };
function pinSet(payload: Obj): { pins: Set<string>; resPins: Set<string>; res: Map<string, { pins: string[]; value?: string }> } {
  const pins = new Set<string>(), resPins = new Set<string>(), res = new Map<string, { pins: string[]; value?: string }>();
  for (const d of (payload.devices ?? []) as Dev[]) {
    const ids = (d.pins ?? []).map((p) => `${d.id}.${p.id}`);
    ids.forEach((x) => pins.add(x));
    if (d.kind === "res") { ids.forEach((x) => resPins.add(x)); res.set(d.id, { pins: ids, value: d.value }); }
  }
  return { pins, resPins, res };
}
/** Связные группы выводов по проводам (корень — наименьший по строке, как в Python max/min). */
export function wireGroups(payload: Obj, wires: unknown[]): { root: Map<string, string>; groups: Map<string, Set<string>> } {
  const { pins } = pinSet(payload);
  const parent = new Map<string, string>([...pins].map((p) => [p, p]));
  const find = (p: string): string => { while (parent.get(p) !== p) { parent.set(p, parent.get(parent.get(p)!)!); p = parent.get(p)!; } return p; };
  for (const w of wires ?? []) {
    if (!Array.isArray(w) || w.length !== 2) continue;
    const [a, b] = w as string[];
    if (parent.has(a!) && parent.has(b!) && a !== b) {
      const ra = find(a!), rb = find(b!);
      if (ra !== rb) { if (ra < rb) parent.set(rb, ra); else parent.set(ra, rb); }
    }
  }
  const root = new Map<string, string>(), groups = new Map<string, Set<string>>();
  for (const p of pins) { const r = find(p); root.set(p, r); if (!groups.has(r)) groups.set(r, new Set()); groups.get(r)!.add(p); }
  return { root, groups };
}
function netKind(n: Obj): string | null {
  if (n.kind === "power" || n.kind === "ground") return n.kind;
  const name = String(n.name ?? "").toUpperCase();
  if (name === "GND" || name === "ЗЕМЛЯ") return "ground";
  if (["VCC", "3V3", "+3V3", "5V", "+5V", "VBUS", "VDD"].includes(name)) return "power";
  return null;
}
export const bridgeLabel = (br: Obj): string => br.label ?? `резистор ${br.a}–${br.b}`;

function checkWire(payload: Obj, answer: Obj, response: Obj): Result12 {
  const wires = response.wires ?? [];
  const { resPins, res: resMap } = pinSet(payload);
  const { root, groups } = wireGroups(payload, wires);
  const nets: Obj[] = answer.nets ?? [];
  const bridges: Obj[] = answer.bridges ?? [];
  const owner = new Map<string, string>();
  for (const n of nets) for (const p of n.pins as string[]) owner.set(p, n.name);
  const codes: [number, string][] = [];
  const bad: string[] = [];
  const kinds = new Map(nets.map((n) => [n.name as string, netKind(n)]));
  for (const g of groups.values()) {
    const ks = new Set([...g].filter((p) => owner.has(p)).map((p) => kinds.get(owner.get(p)!)));
    if (ks.has("power") && ks.has("ground")) { codes.push([0, "E-WIRE-SHORT-POWER"]); break; }
  }
  for (const m of (answer.mistakes ?? []) as Obj[]) {
    const [a, b] = m.pins as string[];
    if (root.has(a!) && root.has(b!) && root.get(a!) === root.get(b!)) codes.push([1, m.code]);
  }
  let netOk = 0;
  for (const n of nets) {
    const req: string[] = n.pins;
    const rs = new Set(req.filter((p) => root.has(p)).map((p) => root.get(p)!));
    if (rs.size !== 1) { codes.push([4, "E-WIRE-OPEN"]); bad.push(n.name); continue; }
    const g = new Set([...groups.get([...rs][0]!)!].filter((p) => !resPins.has(p)));
    let extra = new Set([...g].filter((p) => !req.includes(p)));
    const pool = new Set<string>(n.oneOf ?? []);
    const picked = [...extra].filter((p) => pool.has(p));
    extra = new Set([...extra].filter((p) => !pool.has(p)));
    if (pool.size && !picked.length) { codes.push([4, "E-WIRE-OPEN"]); bad.push(n.name); continue; }
    if (picked.length > 1) picked.forEach((p) => extra.add(p));
    if (extra.size) {
      const short = [...extra].some((p) => owner.has(p) && owner.get(p) !== n.name);
      codes.push(short ? [3, "E-WIRE-SHORT"] : [5, "E-WIRE-EXTRA"]); bad.push(n.name); continue;
    }
    netOk++;
  }
  for (const g of groups.values()) {
    const real = [...g].filter((p) => !resPins.has(p));
    if (g.size > 1 && ![...g].some((p) => owner.has(p)) && real.length > 1) { codes.push([5, "E-WIRE-EXTRA"]); bad.push("лишний провод"); }
  }
  const count = bridges.map(() => 0);
  for (const [rid, rv] of resMap) {
    if (rv.pins.length !== 2) continue;
    const g1 = groups.get(root.get(rv.pins[0]!)!)!, g2 = groups.get(root.get(rv.pins[1]!)!)!;
    if (g1.size === 1 && g2.size === 1) continue;
    const n1 = [...g1].sort().find((p) => owner.has(p)), n2 = [...g2].sort().find((p) => owner.has(p));
    const a = n1 ? owner.get(n1)! : null, b = n2 ? owner.get(n2)! : null;
    if (a === null || b === null || a === b) { codes.push([6, "E-WIRE-RES-BAD"]); bad.push(`резистор ${rid.toUpperCase()}`); continue; }
    const hit = bridges.findIndex((br) => (br.a === a && br.b === b) || (br.a === b && br.b === a));
    if (hit < 0) { codes.push([6, "E-WIRE-RES-BAD"]); bad.push(`резистор ${rid.toUpperCase()}`); }
    else if (bridges[hit]!.value && rv.value !== bridges[hit]!.value) { codes.push([6, bridges[hit]!.valueCode ?? "E-WIRE-RES-VALUE"]); bad.push(bridgeLabel(bridges[hit]!)); }
    else count[hit]!++;
  }
  let okBr = 0;
  bridges.forEach((br, i) => {
    const need = Number(br.count ?? 1);
    if (count[i] === need) okBr++;
    else {
      codes.push([7, count[i]! < need ? (br.missCode ?? "E-WIRE-PULL-NONE") : (br.manyCode ?? "E-WIRE-PULL-MANY")]);
      if (!bad.includes(bridgeLabel(br))) bad.push(bridgeLabel(br));
    }
  });
  const total = nets.length + bridges.length, right = netOk + okBr;
  const order = [...nets.map((n) => n.name as string), ...bridges.map(bridgeLabel)];
  const idx = (x: string) => (order.includes(x) ? order.indexOf(x) : order.length);
  const badSorted = [...new Set(bad)].map((x, i) => ({ x, i })).sort((p, q) => idx(p.x) - idx(q.x) || p.i - q.i).map((o) => o.x);
  const info = { right, total, bad: badSorted };
  if (!codes.length) return res("correct", null, info);
  const code = [...codes].map((c, i) => ({ c, i })).sort((p, q) => p.c[0] - q.c[0] || p.i - q.i)[0]!.c[1];
  return res(right ? "partial" : "wrong", code, info);
}

// ======================= slider =======================
export const close12 = (a: number, b: number): boolean => Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b));
function checkSlider(_payload: Obj, answer: Obj, response: Obj): Result12 {
  const v = response.value;
  if (typeof v !== "number" || !Number.isFinite(v)) return res("wrong", err(answer, "slider"), {});
  const acc: number[] = answer.accept ?? [];
  if (acc.some((a) => close12(v, a))) return res("correct", null, {});
  if (acc.length && v < Math.min(...acc)) return res("wrong", answer.lowCode ?? err(answer, "slider"), {});
  if (acc.length && v > Math.max(...acc)) return res("wrong", answer.highCode ?? err(answer, "slider"), {});
  return res("wrong", err(answer, "slider"), {});
}

// ======================= logic =======================
function checkLogic(payload: Obj, answer: Obj, response: Obj): Result12 {
  const ask: string[] = payload.ask ?? ["addr", "rw", "acks"];
  const fields: Record<string, boolean> = {};
  let code: string | null = null;
  for (const f of ask) {
    let ok: boolean;
    if (f === "addr") {
      const v = parseHex12(response.addr);
      ok = v === answer.addr;
      if (!ok && code === null) code = v === ((answer.addr << 1) | (answer.rw === "R" ? 1 : 0)) || v === answer.addr << 1 ? "E-I2C-ADDR-8BIT" : "E-I2C-ADDR";
    } else if (f === "rw") {
      ok = response.rw === answer.rw;
      if (!ok && code === null) code = "E-I2C-RW";
    } else if (f === "acks") {
      const got: string[] = response.acks ?? [];
      ok = got.length === answer.acks.length && got.every((x, i) => x === answer.acks[i]);
      if (!ok && code === null) code = "E-I2C-ACK";
    } else if (f === "data") {
      const got: string[] = response.data ?? [];
      ok = got.length === answer.data.length && got.every((g, i) => parseHex12(g) === answer.data[i]);
      if (!ok && code === null) code = "E-I2C-DATA";
    } else continue;
    fields[f] = ok;
  }
  const keys = Object.keys(fields);
  const right = keys.filter((k) => fields[k]).length;
  const info = { right, total: keys.length, first: ask.find((f) => fields[f] === false) ?? null };
  if (right === keys.length) return res("correct", null, info);
  return res(right ? "partial" : "wrong", (answer.errors ?? {})[code!] ?? code, info);
}

// ======================= scope =======================
function checkScope(payload: Obj, answer: Obj, response: Obj): Result12 {
  const causeOk = response.cause === answer.cause;
  const needTool = Boolean(payload.tools?.length);
  const toolOk = needTool ? response.tool === answer.tool : true;
  const right = Number(causeOk) + (needTool ? Number(toolOk) : 0);
  const info = { right, total: needTool ? 2 : 1 };
  if (causeOk && toolOk) return res("correct", null, info);
  return res(right ? "partial" : "wrong", err(answer, "scope", !causeOk ? response.cause : response.tool), info);
}

// ======================= place =======================
function checkPlace(payload: Obj, answer: Obj, response: Obj): Result12 {
  const got: Obj = response.place ?? {};
  const acc: Obj = answer.accept ?? {};
  let right = 0, firstBad: string | null = null, firstSlot: string | null = null;
  for (const sl of (payload.slots ?? []) as { id: string }[]) {
    const v = got[sl.id];
    if (v != null && (acc[sl.id] ?? []).includes(v)) right++;
    else if (firstSlot === null) { firstSlot = sl.id; firstBad = v ?? null; }
  }
  const total = (payload.slots ?? []).length;
  const info = { right, total, slot: firstSlot };
  if (right === total) return res("correct", null, info);
  return res(right ? "partial" : "wrong", err(answer, "place", firstBad), info);
}

// ======================= pinpick =======================
function checkPinpick(_payload: Obj, answer: Obj, response: Obj): Result12 {
  const sel = [...new Set<string>(response.pins ?? [])];
  const want = new Set<string>(answer.correct);
  const good = sel.filter((p) => want.has(p)), extra = sel.filter((p) => !want.has(p));
  const info = { found: good.length, total: want.size, extra: extra.length };
  if (!extra.length && good.length === want.size) return res("correct", null, info);
  return res(good.length ? "partial" : "wrong", err(answer, "pinpick", extra[0] ?? null), info);
}

export const ENGINES12: Record<string, (p: Obj, a: Obj, r: Obj) => Result12> = {
  wire: checkWire, slider: checkSlider, logic: checkLogic, scope: checkScope, place: checkPlace, pinpick: checkPinpick,
};
export const SHUFFLE12: Record<string, string[]> = { scope: ["causes", "tools"], place: ["items"] };

// ======================= отклик ТАКТ (зеркало checks12.feedback) =======================
export const CODE_TEXT12: Record<string, string> = {
  "E-WIRE-SHORT-POWER": "Короткое замыкание: питание соединено с землёй. Так плата сгорит — найди провод между VCC и GND.",
  "E-WIRE-SHORT": "Две разные цепи соединены между собой. У каждого сигнала — своя линия.",
  "E-WIRE-OPEN": "Не все выводы подключены: где-то не хватает провода (питание, земля или линия данных).",
  "E-WIRE-EXTRA": "Есть лишнее соединение: провод идёт к выводу, который в этой схеме не нужен.",
  "E-WIRE-5V": "Датчик на 3,3 В подключён к 5 В. Питание датчиков — от вывода 3V3.",
  "E-WIRE-UART-SAME": "UART соединяется крест-накрест: TX одного устройства → RX другого. TX с TX не соединяют.",
  "E-WIRE-I2C-SWAP": "Линии I²C перепутаны: SDA соединяется с SDA, SCL — с SCL.",
  "E-WIRE-SPI-SWAP": "Линии данных SPI перепутаны: MOSI мастера идёт на MOSI (SDI) ведомого, MISO — на MISO (SDO).",
  "E-WIRE-SPI-CS": "У каждого ведомого SPI свой вывод CS. Общий CS включит все устройства сразу.",
  "E-WIRE-PULL-NONE": "Не хватает подтягивающего резистора: линия с открытым стоком без подтяжки к питанию не поднимется в 1.",
  "E-WIRE-PULL-MANY": "Подтяжек слишком много: на шину ставят одну пару резисторов на всю шину, а не на каждый датчик.",
  "E-WIRE-RES-BAD": "Резистор подключён не туда: подтяжка ставится между линией и питанием.",
  "E-WIRE-RES-VALUE": "Номинал резистора не тот. Посмотри, какой номинал нужен по документу.",
  "E-I2C-RP-LOW": "Сопротивление слишком маленькое: ток через открытый транзистор велик, уровень «0» (VOL) поднимается выше 0,4 В.",
  "E-I2C-RP-HIGH": "Сопротивление слишком большое: фронт нарастания tr = 0,8473·Rp·Cb длиннее допустимого для этого режима.",
  "E-XTAL-LOW": "Ёмкость нагрузки получилась меньше, чем требует кварц: CL = C/2 + Cs. Частота уйдёт вверх.",
  "E-XTAL-HIGH": "Ёмкость нагрузки получилась больше, чем требует кварц: CL = C/2 + Cs. Частота уйдёт вниз.",
  "E-ADC-LOW": "Напряжение маловато: код АЦП ещё не тот. N = floor(Uвх / Vref · 2^n).",
  "E-ADC-HIGH": "Напряжение великовато. Помни: выше Vref код не растёт — АЦП в насыщении.",
  "E-I2C-ADDR-8BIT": "Ты записал 8-битный байт вместе с битом R/W. Адрес I²C — первые 7 бит после START.",
  "E-I2C-ADDR": "Адрес прочитан неверно. Это первые 7 бит после START, старший бит первым.",
  "E-I2C-RW": "Проверь бит R/W — восьмой бит после START: 0 — запись, 1 — чтение.",
  "E-I2C-ACK": "Проверь ACK/NACK: в девятом такте ACK — приёмник прижимает SDA к 0, NACK — линия остаётся в 1.",
  "E-I2C-DATA": "Байт данных прочитан неверно: 8 бит старшим вперёд, бит читается, пока SCL = 1.",
};
const ENGINE_TEXT12: Record<string, string> = {
  wire: "Схема собрана неверно.", slider: "Значение не подходит. Посмотри на график.", logic: "Кадр прочитан неверно.",
  scope: "Неверно. Сверь картинку на экране прибора с признаками неисправности.", place: "Не все блоки на своих местах.",
  pinpick: "Не все выводы отмечены верно.",
};
export type View12 = { right?: number; total?: number; net?: string; field?: string; slot?: string; found?: number; extra?: number };

export function feedback12(engine: string, r: Result12, level: number, takt1: string | undefined, _answer: Obj, payload: Obj): { text: string; view: View12 } {
  const info = r.info ?? {};
  const say = takt1 || CODE_TEXT12[r.errorCode ?? ""] || ENGINE_TEXT12[engine] || "Неверно.";
  let text: string, view: View12 = {};
  if (engine === "wire") {
    text = `Верно ${info.right ?? 0} из ${info.total ?? 0} цепей. ${say}`;
    view = { right: info.right ?? 0, total: info.total ?? 0 };
    if (level >= 2 && info.bad?.length) { view.net = info.bad[0]; text += ` Первая ошибка — в цепи «${info.bad[0]}».`; }
  } else if (engine === "logic") {
    text = `Неверно ${(info.total ?? 0) - (info.right ?? 0)} из ${info.total ?? 0}. ` + (level >= 2 ? say : "Сверь каждое поле с диаграммой.");
    view = { right: info.right ?? 0, total: info.total ?? 0 };
    if (level >= 2 && info.first) view.field = info.first;
  } else if (engine === "place") {
    text = `На месте ${info.right ?? 0} из ${info.total ?? 0} блоков. ${say}`;
    view = { right: info.right ?? 0, total: info.total ?? 0 };
    if (level >= 2 && info.slot) {
      view.slot = info.slot;
      const line = ((payload.slots ?? []) as { id: string; line?: string }[]).find((s) => s.id === info.slot)?.line;
      if (line) text += ` Первая ошибка — на линии «${line}».`;
    }
  } else if (engine === "pinpick") {
    text = `Найдено ${info.found ?? 0} из ${info.total ?? 0}${info.extra ? `, лишних ${info.extra}` : ""}. ${say}`;
    view = { found: info.found ?? 0, total: info.total ?? 0, extra: info.extra ?? 0 };
  } else if (engine === "scope") {
    text = say;
    view = { right: info.right ?? 0, total: info.total ?? 0 };
  } else text = say;
  return { text: text.trim(), view };
}
export function okInfo12(engine: string, r: Result12): View12 {
  const i = r.info ?? {};
  if (["wire", "logic", "place", "scope"].includes(engine)) return { right: i.right ?? 0, total: i.total ?? 0 };
  if (engine === "pinpick") return { found: i.found ?? 0, total: i.total ?? 0, extra: i.extra ?? 0 };
  return {};
}

const opt = (lst: { id: string; text: string }[] | undefined, id: unknown) => lst?.find((o) => o.id === id)?.text ?? String(id);
/** Ответ словами для кабинета (зеркало checks12.answer_text). */
export function answerText12(engine: string, p: Obj, r: Obj): string {
  switch (engine) {
    case "wire": {
      const names = new Map<string, string>();
      for (const d of (p.devices ?? []) as Dev[]) for (const q of d.pins ?? []) names.set(`${d.id}.${q.id}`, `${d.name ?? d.id}:${q.name ?? q.id}`);
      const w: string[][] = r.wires ?? [];
      return w.length ? `проводов ${w.length}: ` + w.map(([a, b]) => `${names.get(a!) ?? a} — ${names.get(b!) ?? b}`).join("; ") : "нет проводов";
    }
    case "slider": return "value" in r ? `${r.value} ${p.unit ?? ""}`.trim() : "не выбрано";
    case "logic": {
      const parts: string[] = [];
      if ("addr" in r) parts.push(`адрес ${r.addr}`);
      if ("rw" in r) parts.push(`R/W ${r.rw}`);
      if ("acks" in r) parts.push("ACK " + r.acks.join(" "));
      if ("data" in r) parts.push("данные " + r.data.join(" "));
      return parts.join("; ") || "пусто";
    }
    case "scope": return `${opt(p.causes, r.cause)} / ${opt(p.tools, r.tool)}`;
    case "place": {
      const lines = new Map(((p.slots ?? []) as { id: string; line?: string }[]).map((s) => [s.id, s.line ?? s.id]));
      return Object.entries(r.place ?? {}).map(([k, v]) => `${lines.get(k) ?? k} → ${opt(p.items, v)}`).join("; ") || "пусто";
    }
    case "pinpick": return (r.pins ?? []).join(", ") || "ничего не отмечено";
  }
  return "";
}

/** Ответ по ключу — только демо-данные и тесты (ok=false — типичная ошибка). */
export function solve12(engine: string, payload: Obj, answer: Obj, ok = true): Obj {
  switch (engine) {
    case "wire": {
      const wires: string[][] = [];
      const used = new Set<string>();
      for (const n of answer.nets as Obj[]) {
        const req: string[] = [...n.pins];
        const pool = ((n.oneOf ?? []) as string[]).filter((p) => !used.has(p));
        if (pool.length) { req.push(pool[0]!); used.add(pool[0]!); }
        req.slice(1).forEach((p) => wires.push([req[0]!, p]));
      }
      const first = new Map((answer.nets as Obj[]).map((n) => [n.name as string, n.pins[0] as string]));
      const resl = ((payload.devices ?? []) as Dev[]).filter((d) => d.kind === "res");
      for (const br of (answer.bridges ?? []) as Obj[]) {
        for (let i = 0; i < Number(br.count ?? 1); i++) {
          const k = resl.findIndex((d) => !br.value || d.value === br.value);
          const r = resl.splice(k, 1)[0]!;
          wires.push([`${r.id}.${r.pins![0]!.id}`, first.get(br.a)!], [`${r.id}.${r.pins![1]!.id}`, first.get(br.b)!]);
        }
      }
      if (!ok && wires.length) wires.pop();
      return { wires };
    }
    case "slider": {
      const vals: number[] = payload.values ?? [];
      if (ok) return { value: answer.accept[0] };
      return { value: vals.find((v) => !(answer.accept as number[]).some((a) => close12(a, v))) ?? vals[0] };
    }
    case "logic": {
      const out: Obj = {};
      for (const f of (payload.ask ?? []) as string[]) {
        if (f === "addr") out.addr = "0x" + (ok ? answer.addr : (answer.addr << 1)).toString(16).toUpperCase().padStart(2, "0");
        if (f === "rw") out.rw = answer.rw;
        if (f === "acks") out.acks = [...answer.acks];
        if (f === "data") out.data = (answer.data as number[]).map((x) => "0x" + x.toString(16).toUpperCase().padStart(2, "0"));
      }
      return out;
    }
    case "scope": {
      const cause = ok ? answer.cause : ((payload.causes ?? []) as { id: string }[]).find((c) => c.id !== answer.cause)?.id ?? answer.cause;
      return { cause, ...(payload.tools?.length ? { tool: answer.tool } : {}) };
    }
    case "place": {
      const place: Obj = Object.fromEntries(Object.entries(answer.accept as Obj).map(([k, v]) => [k, v[0]]));
      if (!ok) {
        const k = Object.keys(place)[0];
        const other = ((payload.items ?? []) as { id: string }[]).find((i) => !(answer.accept[k!] ?? []).includes(i.id));
        if (k && other) place[k] = other.id;
      }
      return { place };
    }
    case "pinpick": return { pins: ok ? [...answer.correct] : (answer.correct as string[]).slice(0, -1) };
  }
  return {};
}

// Правка 30.12 (§23.1): живой банк, разложенный обратно в прежние работы главы 1 (wo-1.9, wo-1.10, wo-1.1 … wo-1.8)
// по карте переноса chapter.merge. Нужен тестам механики (навигация и таймер §13, «Пройти заново», фото без повторов и
// расписание §14), написанным на небольших работах вроде 1.3: механика та же, а задания и фото — живые.
// Новые задания (которых нет в карте) остаются в своих работах wo-1.9 / wo-1.10. Банк копируется, исходный не меняется.
import type { BankChapter, BankWorkOrder, DemoBank } from "../../web/src/api/bank.ts";

export function legacyBank(live: DemoBank): DemoBank {
  const bank = structuredClone(live) as DemoBank;
  const ch = bank.chapters.find((c) => c.id === "ch1") as BankChapter | undefined;
  const m = ch?.merge;
  if (!ch || !m) return bank;
  const back = new Map(Object.entries(m.tasks).map(([o, n]) => [n, o] as const));   // новый ключ → прежний
  const groups = new Map<string, string[]>();
  for (const w of ch.workOrders) for (const k of w.tasks) {
    const old = back.get(k) ?? k;
    const wo = old.split("/")[1]!;
    groups.set(wo, [...(groups.get(wo) ?? []), old]);
    if (old !== k) {
      bank.tasks[old] = { ...bank.tasks[k]!, key: old };
      bank.answers[old] = bank.answers[k]!;
    }
  }
  // ссылки аттестации и тренировки — тоже на прежние ключи
  for (const pool of [ch.attestation, ch.endless]) if (pool) pool.tasks = pool.tasks.map((k) => back.get(k) ?? k);
  const order = ["wo-1.9", "wo-1.10", "wo-1.1", "wo-1.2", "wo-1.3", "wo-1.4", "wo-1.5", "wo-1.6", "wo-1.7", "wo-1.8"].filter((id) => groups.has(id));
  const base = new Map(ch.workOrders.map((w) => [w.id, w] as const));
  const wos: BankWorkOrder[] = order.map((id, i) => {
    const keys = groups.get(id)!;
    keys.forEach((k, j) => { bank.tasks[k] = { ...bank.tasks[k]!, no: j + 1 }; });
    const tpl = base.get(id) ?? ch.workOrders[0]!;
    const mand = keys.filter((k) => bank.tasks[k]!.mandatory);
    const w = { ...tpl, id, no: `${ch.no}.${i + 1}`, section: id.slice(3), title: base.get(id)?.title ?? m.old?.[id]?.title ?? id,
      tasks: keys, types: [...new Set(keys.map((k) => bank.tasks[k]!.type))].sort(), mandatory: mand.length ? mand : undefined,
      lectureId: base.get(id)?.lectureId ?? null } as BankWorkOrder;
    if (!w.mandatory) delete (w as { mandatory?: string[] }).mandatory;
    return w;
  });
  ch.workOrders = wos;
  ch.sections = wos.map((w) => ({ id: w.section, no: w.section, title: w.title, lecture: ch.sections.find((s) => s.workOrders.includes(w.id))?.lecture ?? null, workOrders: [w.id] }));
  delete (ch as { merge?: unknown }).merge;
  return bank;
}

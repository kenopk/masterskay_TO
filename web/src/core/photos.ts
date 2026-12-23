// Без повторов фото (CONTRACT §14.1) — зеркало server/photos.py.choose: экземпляр задания с фото, которого студент ещё не видел.
// Порядок: экземпляр варианта студента → первый вариант по шагу возврата v_k (§6.5) с невиденным фото → любой экземпляр
// с невиденным фото по H("fresh|задание|вариант|экземпляр") → (всё видено) наименее давно показанное фото, repeat = true.
import { H, VARIANTS, returnVariant } from "./variants.ts";

export type PhotoPick = { instance: number; variant: number; repeat: boolean };

export async function choosePhoto(o: {
  key: string; variant: number; variantMap: number[]; instances: number[];
  photoOf: (instance: number) => string | null;
  /** фото → когда последний раз показано (ISO) */
  seen: ReadonlyMap<string, string>;
}): Promise<PhotoPick> {
  const { key, variant, variantMap, instances, photoOf, seen } = o;
  const nominal = instances.includes(variantMap[variant - 1] ?? -1) ? variantMap[variant - 1]! : instances[0] ?? 0;
  const fresh = (i: number) => { const p = photoOf(i); return !p || !seen.has(p); };
  if (!instances.some((i) => photoOf(i))) return { instance: nominal, variant, repeat: false };
  if (fresh(nominal)) return { instance: nominal, variant, repeat: false };
  for (let k = 1; k < VARIANTS; k++) {
    const vk = returnVariant(variant, k);
    const i = variantMap[vk - 1];
    if (i === undefined || !instances.includes(i)) continue;  // неполная таблица вариантов (банк собирается) — пропуск
    if (fresh(i)) return { instance: i, variant: vk, repeat: false };
  }
  const h = new Map<number, number>();
  for (const i of instances) h.set(i, await H(`fresh|${key}|${variant}|${i}`));
  const byHash = (a: number, z: number) => h.get(a)! - h.get(z)! || a - z;
  const free = instances.filter(fresh);
  if (free.length) return { instance: [...free].sort(byHash)[0]!, variant, repeat: false };
  const last = (i: number) => seen.get(photoOf(i) ?? "") ?? "";
  const best = [...instances].sort((a, z) => (last(a) < last(z) ? -1 : last(a) > last(z) ? 1 : byHash(a, z)))[0]!;
  const back = variantMap.indexOf(best);
  return { instance: best, variant: back >= 0 ? back + 1 : variant, repeat: true };
}

// Без повторов фото и случайный выбор (CONTRACT §14.1, §14.1а) — зеркало server/photos.py.choose.
// Экземпляр с фото выбирается СЛУЧАЙНО (crypto.getRandomValues; без зависимости от студента, варианта и задания) среди
// экземпляров, у которых ни одно фото не видено. Невиденных нет — наименьшее число виденных фото → первое показываемое
// фото не видено → наименее давно показанное → случайно; repeat = true. Задание без фото — экземпляр варианта.

export type PhotoPick = { instance: number; variant: number; repeat: boolean };

/** Случайное целое 0..n-1 (криптостойкий генератор, если есть). */
export function randInt(n: number): number {
  if (n <= 1) return 0;
  const c = (globalThis as { crypto?: Crypto }).crypto;
  if (c?.getRandomValues) {
    const lim = Math.floor(0x100000000 / n) * n;
    const buf = new Uint32Array(1);
    do c.getRandomValues(buf); while (buf[0]! >= lim);
    return buf[0]! % n;
  }
  return Math.floor(Math.random() * n);
}

export async function choosePhoto(o: {
  key: string; variant: number; variantMap: number[]; instances: number[];
  photoOf: (instance: number) => string | null;
  /** серия / сравни: все фото экземпляра (свежий — если не видено ни одно); по умолчанию [photoOf] */
  photosOf?: (instance: number) => string[];
  /** фото, которое студент видит первым (у серии — фото первого шага); по умолчанию первое из photosOf */
  leadOf?: (instance: number) => string | null;
  /** фото → когда последний раз показано (ISO) */
  seen: ReadonlyMap<string, string>;
  /** генератор 0..n-1 (для тестов); по умолчанию randInt */
  rand?: (n: number) => number;
}): Promise<PhotoPick> {
  const { variant, variantMap, instances, photoOf, seen } = o;
  const pics = o.photosOf ?? ((i: number) => { const p = photoOf(i); return p ? [p] : []; });
  const lead = o.leadOf ?? ((i: number) => pics(i)[0] ?? null);
  const rand = o.rand ?? randInt;
  const nominal = instances.includes(variantMap[variant - 1] ?? -1) ? variantMap[variant - 1]! : instances[0] ?? 0;
  const withPhoto = instances.filter((i) => pics(i).length);
  if (!withPhoto.length) return { instance: nominal, variant, repeat: false };
  type R = [number, number, string];
  const rank = (i: number): R => {
    const ps = pics(i);
    const n = ps.filter((p) => seen.has(p)).length;
    const l = lead(i);
    return [n, l != null && seen.has(l) ? 1 : 0, ps.map((p) => seen.get(p) ?? "").sort().pop() ?? ""];
  };
  const cmp = (a: R, z: R) => a[0] - z[0] || a[1] - z[1] || (a[2] < z[2] ? -1 : a[2] > z[2] ? 1 : 0);
  const ranks = new Map(withPhoto.map((i) => [i, rank(i)] as const));
  let best: R | null = null;
  for (const r of ranks.values()) if (!best || cmp(r, best) < 0) best = r;
  const cands = withPhoto.filter((i) => cmp(ranks.get(i)!, best!) === 0).sort((a, z) => a - z);
  const inst = cands[rand(cands.length)]!;
  const back = variantMap[variant - 1] === inst ? variant : variantMap.indexOf(inst) >= 0 ? variantMap.indexOf(inst) + 1 : variant;
  return { instance: inst, variant: back, repeat: best![0] > 0 };
}

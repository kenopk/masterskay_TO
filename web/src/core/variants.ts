// Детерминированные варианты — CONTRACT.md §6. Python-зеркало: tools/build_bank.py (H), сервер.
// crypto.subtle есть в браузере (защищённый контекст: https и localhost) и в Node.js 22.

export const VARIANTS = 100;
export const RETURN_STEP = 37; // взаимно просто со 100: обход всех вариантов

/** H(s) = первые 4 байта SHA-256(UTF-8 s), big-endian (беззнаковое 32-бит). */
export async function H(s: string): Promise<number> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return new DataView(d).getUint32(0, false);
}

/** Вариант студента по главе: 1..100. */
export async function studentVariant(salt: string, login: string, chapterId: string): Promise<number> {
  return 1 + ((await H(`variant|${salt}|${login}|${chapterId}`)) % VARIANTS);
}

/** k-й возврат «другим вариантом»: v_k = 1 + (v − 1 + 37·k) mod 100. */
export function returnVariant(v: number, k: number): number {
  return 1 + ((v - 1 + RETURN_STEP * k) % VARIANTS);
}

/** Первый вариант возврата, у которого экземпляр не из shown (если все экземпляры показаны — следующий по шагу). */
export function pickReturn(v: number, variantMap: number[], shown: Set<number>): number {
  for (let k = 1; k < VARIANTS; k++) {
    const vk = returnVariant(v, k);
    if (!shown.has(variantMap[vk - 1]!)) return vk;
  }
  return returnVariant(v, 1);
}

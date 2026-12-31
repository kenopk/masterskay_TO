// Капча §26: невидимое доказательство работы (proof-of-work) — браузер подбирает число nonce, чтобы
// SHA-256(«id:nonce») начинался с `bits` нулевых бит (Web Crypto, crypto.subtle.digest). Тот же счёт — server/captcha.py.
// Считается в основном потоке пачками (await между пачками — страница не замирает): Worker из строки адреса
// запретили бы Trusted Types (CSP require-trusted-types-for 'script').

export function leadingZeroBits(d: Uint8Array): number {
  let n = 0;
  for (const b of d) {
    if (b === 0) { n += 8; continue; }
    return n + Math.clz32(b) - 24;
  }
  return n;
}

const enc = new TextEncoder();
export async function powOk(id: string, nonce: string, bits: number): Promise<boolean> {
  return leadingZeroBits(new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(`${id}:${nonce}`)))) >= bits;
}

/** Подобрать nonce. onProgress(хешей) — для индикатора; signal — отменить (новый вызов). Обычно ≤ 1–2 с при bits 15. */
export async function solvePow(id: string, bits: number, opts: { batch?: number; signal?: { aborted: boolean }; onProgress?: (n: number) => void } = {}): Promise<string> {
  const batch = opts.batch ?? 512;
  if (bits <= 0) return "0";
  for (let start = 0; ; start += batch) {
    if (opts.signal?.aborted) throw new Error("aborted");
    const ds = await Promise.all(Array.from({ length: batch }, (_, i) => crypto.subtle.digest("SHA-256", enc.encode(`${id}:${start + i}`))));
    for (let i = 0; i < ds.length; i++) if (leadingZeroBits(new Uint8Array(ds[i]!)) >= bits) return String(start + i);
    opts.onProgress?.(start + batch);
  }
}

// Код акта (CONTRACT.md §4.3): HMAC-SHA-256(ключ, каноническая строка) → первые 50 бит →
// 10 символов Crockford Base32 группами XXXXX-XXXXX. В демо ключ «demo» (подделку не ловит — честно).
// Web Crypto: SubtleCrypto.importKey / sign — https://developer.mozilla.org/en-US/docs/Web/API/SubtleCrypto/sign

const CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";

export function crockford50(bytes: Uint8Array): string {
  let bits = 0n;
  for (let i = 0; i < 7; i++) bits = (bits << 8n) | BigInt(bytes[i] ?? 0);
  bits >>= 6n; // 56 → 50 бит
  let out = "";
  for (let i = 9; i >= 0; i--) out += CROCKFORD[Number((bits >> BigInt(i * 5)) & 31n)];
  return `${out.slice(0, 5)}-${out.slice(5)}`;
}

/** Каноническая строка акта: поля через «|» в фиксированном порядке. */
export function actCanon(a: { login: string; group: string; chapterId: string; variant: number; scorePct: number; date: string }): string {
  return ["act", a.login, a.group, a.chapterId, a.variant, a.scorePct, a.date].join("|");
}

export async function actCode(key: string, canon: string): Promise<string> {
  const enc = new TextEncoder();
  const k = await crypto.subtle.importKey("raw", enc.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(canon)));
  return crockford50(sig);
}

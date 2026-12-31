// §26 капча в демо — то же, что server/captcha.py, но вызовы живут в памяти вкладки (демо без сервера: любую проверку
// в браузере обходит сам браузер — это показ того, как работает защита на сервере колледжа, а не защита демо).
import { ApiError } from "./types.ts";
import type { CaptchaProof, CaptchaQuestion, Challenge } from "./types.ts";
import type { DemoServer } from "./mock-server.ts";
import { powOk } from "../core/pow.ts";

const NUM_WORDS = ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять", "десять"];
const TTL_SEC = 300;
type Row = { purpose: "login" | "register"; bits: number; expires: number; used: boolean; question: CaptchaQuestion | null;
  answer: { zones: [number, number][][]; alt: string } | null };

function rnd(n: number): number {
  const a = new Uint32Array(1);
  crypto.getRandomValues(a);
  return a[0]! % n;
}
function token(): string {
  const b = new Uint8Array(18);
  crypto.getRandomValues(b);
  return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
/** Точка внутри многоугольника (как captcha._inside сервера). */
export function inside(x: number, y: number, poly: [number, number][]): boolean {
  let ins = false;
  for (let i = 0, n = poly.length; i < n; i++) {
    const [x1, y1] = poly[i]!, [x2, y2] = poly[(i + 1) % n]!;
    if ((y1 > y) !== (y2 > y) && x < ((x2 - x1) * (y - y1)) / ((y2 - y1) || 1e-12) + x1) ins = !ins;
  }
  return ins;
}
export function answerOk(ans: { zones: [number, number][][]; alt: string }, given: unknown): boolean {
  if (!given || typeof given !== "object") return false;
  const g = given as { text?: unknown; x?: unknown; y?: unknown };
  if (typeof g.text === "string") return g.text.trim().replace(/ /g, "") === ans.alt;
  const { x, y } = g;
  if (typeof x !== "number" || typeof y !== "number" || x < 0 || x > 1 || y < 0 || y > 1) return false;
  return ans.zones.some((p) => inside(x, y, p));
}

export class DemoCaptcha {
  private rows = new Map<string, Row>();
  readonly bits: number;
  constructor(bits: number) { this.bits = bits; }

  /** Подозрение (как suspicion сервера; адреса в демо нет): ≥ 3 неверных пароля подряд или недавняя блокировка учётки. */
  suspicion(s: DemoServer, purpose: string, login?: string | null): string | null {
    if (purpose !== "login" || !login?.trim()) return null;
    const u = s.byLogin(login);
    if (!u) return null;
    if ((u.failStreak ?? 0) >= 3) return "user_streak";
    if (u.lockedUntil && new Date(u.lockedUntil).getTime() > s.now().getTime() - 55 * 60_000) return "user_locked";
    return null;
  }

  private question(s: DemoServer): [CaptchaQuestion, Row["answer"]] {
    const a = 2 + rnd(8), c = 1 + rnd(9);
    const altAsk = `Сколько будет ${NUM_WORDS[a]} плюс ${NUM_WORDS[c]}? Напиши ответ цифрами.`;
    const items = (s.bank.captcha?.items ?? []).filter((x) => s.bank.photos[x.photo]);
    if (!items.length) return [{ kind: "text", ask: altAsk, photo: null, alt: { ask: altAsk } }, { zones: [], alt: String(a + c) }];
    const it = items[rnd(items.length)]!;
    const ph = s.bank.photos[it.photo]!;
    return [{ kind: "photo", ask: `Отметь на фото: ${it.ask}`, photo: { src: ph.src, width: ph.width, height: ph.height }, alt: { ask: altAsk }, tier: s.bank.captcha?.tier ?? null },
      { zones: it.zones, alt: String(a + c) }];
  }

  challenge(s: DemoServer, purpose: "login" | "register", login?: string | null, force = false): Challenge {
    const id = token();
    const reason = force ? "forced" : this.suspicion(s, purpose, login);
    const q = reason ? this.question(s) : null;
    const expires = s.now().getTime() + TTL_SEC * 1000;
    this.rows.set(id, { purpose, bits: this.bits, expires, used: false, question: q?.[0] ?? null, answer: q?.[1] ?? null });
    if (q) s.secEvent("captcha_shown", null, { reason, purpose });
    return { id, bits: this.bits, expiresAt: new Date(expires).toISOString(), ttlSec: TTL_SEC, question: q?.[0] ?? null };
  }

  private fail(s: DemoServer, status: number, code: "captcha_failed" | "captcha_required" | "captcha_wrong", msg: string, purpose: "login" | "register", login: string | undefined, question: boolean): ApiError {
    if (code !== "captcha_required") s.secEvent("captcha_failed", null, { why: code, purpose });
    return new ApiError(status, code, msg, { challenge: this.challenge(s, purpose, login, question) });
  }

  async verify(s: DemoServer, proof: CaptchaProof | undefined, purpose: "login" | "register", login?: string): Promise<void> {
    const row = proof?.id ? this.rows.get(proof.id) : undefined;
    const need = this.suspicion(s, purpose, login);
    if (!row || row.used || row.purpose !== purpose || row.expires <= s.now().getTime() || !proof || !(await powOk(proof.id, String(proof.nonce), row.bits)))
      throw this.fail(s, 400, "captcha_failed", "Проверка браузера не прошла (страница долго была открыта?). Пробуем ещё раз.", purpose, login, !!need);
    row.used = true;
    if (row.question) {
      if (!answerOk(row.answer!, proof.answer)) throw this.fail(s, 400, "captcha_wrong", "Ответ на вопрос не подошёл. Вот новый вопрос.", purpose, login, true);
      return;
    }
    if (need) throw this.fail(s, 403, "captcha_required", "Перед входом ответь на вопрос — слишком много неудачных попыток.", purpose, login, true);
  }
}

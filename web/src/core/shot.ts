// §25 (31.12.2026): «возможный скриншот» — только косвенные признаки, которые видит браузер. Надёжно поймать снимок
// экрана из страницы нельзя: Win+Shift+S, Cmd+Shift+3/4/5 перехватывает система, PrintScreen в Windows часто
// приходит только как keyup; снимок телефоном или сторонней программой не виден совсем. Поэтому флаг — повод
// поговорить, а не доказательство. Детектор ничего не блокирует и студенту ничего не показывает.
import type { ShotVia } from "../api/types.ts";

/** Нужные поля KeyboardEvent (в тестах — простые объекты). */
export type KeyLike = { key: string; code?: string; metaKey?: boolean; shiftKey?: boolean; ctrlKey?: boolean; altKey?: boolean };

export const SHOT_BLUR_MS = 1000;   // потеря фокуса не позже 1 с после Shift+Win — похоже на «Ножницы» (Win+Shift+S)
export const SHOT_DEDUP_MS = 2000;  // одна комбинация даёт несколько сигналов (keydown, keyup, blur) — один флаг

const isMetaKey = (k: string) => k === "Meta" || k === "OS" || k === "Super" || k === "Win";
const isPrint = (e: KeyLike) => e.key === "PrintScreen" || e.code === "PrintScreen" || e.key === "Snapshot";
const MAC_DIGITS: Record<string, ShotVia> = { Digit3: "mac_shift_3", Digit4: "mac_shift_4", Digit5: "mac_shift_5" };

/** На Mac (Cmd = metaKey) — только Cmd+Shift+3/4/5; в Windows/Linux — PrintScreen, Win+Shift+S и потеря фокуса
 *  сразу после Shift+Win. Обычный ввод (буквы, Shift+буква, Ctrl+C, Alt+Tab, одна клавиша Win) флаг не ставит. */
export class ShotDetector {
  private meta = false;
  private shift = false;
  private comboAt = -Infinity;   // когда последний раз Shift и Win/Cmd были нажаты вместе
  private lastFire = -Infinity;

  private onShot: (via: ShotVia) => void;
  private opts: { mac: boolean; now?: () => number };
  constructor(onShot: (via: ShotVia) => void, opts: { mac: boolean; now?: () => number }) { this.onShot = onShot; this.opts = opts; }

  private t(): number { return this.opts.now ? this.opts.now() : Date.now(); }

  private fire(via: ShotVia): void {
    const t = this.t();
    if (t - this.lastFire < SHOT_DEDUP_MS) return;
    this.lastFire = t;
    this.onShot(via);
  }

  keydown(e: KeyLike): void {
    if (isMetaKey(e.key)) this.meta = true;
    if (e.key === "Shift") this.shift = true;
    const meta = !!e.metaKey || this.meta;
    const shift = !!e.shiftKey || this.shift;
    if (meta && shift) this.comboAt = this.t(); else if (!isMetaKey(e.key) && e.key !== "Shift") this.comboAt = -Infinity;
    if (!meta || !shift || e.altKey) return;
    if (this.opts.mac) {
      const via = MAC_DIGITS[e.code ?? ""];
      if (via) this.fire(via);
    } else if (e.code === "KeyS") {
      this.fire("win_shift_s");
    }
  }

  keyup(e: KeyLike): void {
    if (isPrint(e)) this.fire("printscreen");   // в Windows PrintScreen часто приходит только как keyup
    if (isMetaKey(e.key)) this.meta = false;
    if (e.key === "Shift") this.shift = false;
  }

  /** Окно потеряло фокус (window blur). Отпускание клавиш после этого браузер не пришлёт — состояние сбрасываем. */
  blur(): void {
    if (!this.opts.mac && this.t() - this.comboAt <= SHOT_BLUR_MS) this.fire("meta_shift_blur");
    this.meta = false;
    this.shift = false;
    this.comboAt = -Infinity;
  }
}

/** Mac или нет — по платформе браузера (userAgentData, иначе platform/userAgent). */
export function isMacPlatform(nav: { platform?: string; userAgent?: string; userAgentData?: { platform?: string } } | undefined): boolean {
  const p = nav?.userAgentData?.platform || nav?.platform || nav?.userAgent || "";
  return /mac|iphone|ipad|ipod/i.test(p);
}

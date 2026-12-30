// Формулы ползунков работы 1.2 (зеркало tools/engines12.py: i2c_model, crystal_model, adc_code).
// Клиент рисует по ним живой график; что засчитывается — решает сервер (список допустимых значений в ключе).
type Obj = Record<string, any>;

export const I2C_MODES: Record<string, { tr: number; iol: number; name: string }> = {
  standard: { tr: 1000, iol: 3, name: "Standard-mode, 100 кГц" },
  fast: { tr: 300, iol: 3, name: "Fast-mode, 400 кГц" },
  fastplus: { tr: 120, iol: 20, name: "Fast-mode Plus, 1 МГц" },
};

/** UM10204: tr = 0,8473·Rp·Cb (нс при Ом и пФ); VOL — делитель Rp/Rd открытого выхода; ток — мА. */
export function i2cModel(rp: number, p: Obj): { tr: number; vol: number; i: number; trMax: number; volMax: number; iolMax: number; ok: boolean } {
  const vdd = Number(p.vdd), cb = Number(p.cbPf), rd = Number(p.rdOhm ?? 0);
  const tr = (0.8473 * rp * cb) / 1000;
  const vol = rd > 0 ? (vdd * rd) / (rp + rd) : 0;
  const i = rp + rd > 0 ? (vdd / (rp + rd)) * 1000 : Infinity;
  const m = I2C_MODES[p.mode ?? "standard"] ?? I2C_MODES.standard!;
  const volMax = vdd > 2 ? 0.4 : 0.2 * vdd;
  return { tr, vol, i, trMax: m.tr, volMax, iolMax: m.iol, ok: tr <= m.tr + 1e-9 && vol <= volMax + 1e-9 && i <= m.iol + 1e-9 };
}

export function crystalModel(c: number, p: Obj): { cl: number; d: number } {
  const cl = c / 2 + Number(p.csPf);
  return { cl, d: Math.abs(cl - Number(p.clPf)) };
}

export function adcCode(u: number, p: Obj): number {
  const n = Number(p.bits);
  return Math.min(2 ** n - 1, Math.max(0, Math.floor((u * 2 ** n) / Number(p.vref) + 1e-9)));
}

/** Число по-русски: запятая, до digits значащих знаков после запятой без хвостовых нулей. */
export function ru(v: number, digits = 2): string {
  if (!Number.isFinite(v)) return "∞";
  return (Math.round(v * 10 ** digits) / 10 ** digits).toString().replace(".", ",");
}
/** Сопротивление: 4,7 кОм / 330 Ом. */
export function ohm(v: number): string {
  return v >= 1e6 ? `${ru(v / 1e6)} МОм` : v >= 1000 ? `${ru(v / 1000)} кОм` : `${ru(v)} Ом`;
}

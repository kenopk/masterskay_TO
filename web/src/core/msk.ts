// Время для людей — по Москве (UTC+3, без перехода на летнее время с 2014 г.), формат ДД.ММ.ГГГГ ЧЧ:ММ
// независимо от часового пояса и языка браузера (CONTRACT §14.3). В API время — ISO 8601 UTC, решает сервер.
export const MSK_OFFSET_MIN = 180;
const pad = (n: number) => String(n).padStart(2, "0");
const shift = (iso: string) => new Date(new Date(iso).getTime() + MSK_OFFSET_MIN * 60_000);

/** «25.12.2026 09:00» (по Москве). */
export function fmtMsk(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = shift(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return `${pad(d.getUTCDate())}.${pad(d.getUTCMonth() + 1)}.${d.getUTCFullYear()} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
}
/** «25.12.2026 в 09:00» — для фраз «Откроется …». */
export function fmtMskAt(iso: string | null | undefined): string {
  return fmtMsk(iso).replace(" ", " в ");
}
/** «ДД.ММ.ГГГГ ЧЧ:ММ» (можно без времени — тогда 00:00; разделители . / пробел) по Москве → ISO UTC или null. */
export function parseMsk(text: string): string | null {
  const m = /^\s*(\d{1,2})[./](\d{1,2})[./](\d{4})(?:[\sT,]+(\d{1,2})[:.](\d{2}))?\s*$/.exec(text);
  if (!m) return null;
  const [dd, mm, yy, hh, mi] = [Number(m[1]), Number(m[2]), Number(m[3]), Number(m[4] ?? 0), Number(m[5] ?? 0)];
  if (mm < 1 || mm > 12 || dd < 1 || dd > 31 || hh > 23 || mi > 59 || yy < 2000 || yy > 2100) return null;
  const t = Date.UTC(yy, mm - 1, dd, hh, mi) - MSK_OFFSET_MIN * 60_000;
  const back = shift(new Date(t).toISOString());
  if (back.getUTCDate() !== dd || back.getUTCMonth() !== mm - 1) return null;  // 31.02 и т. п.
  return new Date(t).toISOString().replace(".000Z", "Z");
}
/** Сдвиг на n суток (по Москве нет переходов времени — ровно n × 24 ч). */
export function addDays(iso: string, n: number): string {
  return new Date(new Date(iso).getTime() + n * 86_400_000).toISOString().replace(".000Z", "Z");
}
/** Завтра в hh:mm по Москве относительно момента now. */
export function mskTomorrowAt(now: Date, hh: number, mm = 0): string {
  const d = shift(now.toISOString());
  const t = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() + 1, hh, mm) - MSK_OFFSET_MIN * 60_000;
  return new Date(t).toISOString().replace(".000Z", "Z");
}

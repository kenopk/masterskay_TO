// CSV для журнала (CONTRACT.md §4.4): UTF-8 с BOM, разделитель «;», CRLF (RFC 4180 — кавычки удваиваются).

export function csvCell(v: unknown): string {
  const s = v == null ? "" : String(v);
  return /[";\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function toCsv(rows: unknown[][]): string {
  return "\uFEFF" + rows.map((r) => r.map(csvCell).join(";")).join("\r\n") + "\r\n";
}

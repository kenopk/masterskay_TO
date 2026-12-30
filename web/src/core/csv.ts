// CSV для журнала (CONTRACT.md §4.4): UTF-8 с BOM, разделитель «;», CRLF (RFC 4180 — кавычки удваиваются).

export function csvCell(v: unknown): string {
  let s = v == null ? "" : String(v);
  // §22: CSV injection — ячейка, начинающаяся с = + - @ Tab CR, Excel принял бы за формулу: апостроф впереди (как server/teacher.py _cell)
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
  return /[";\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function toCsv(rows: unknown[][]): string {
  return "\uFEFF" + rows.map((r) => r.map(csvCell).join(";")).join("\r\n") + "\r\n";
}

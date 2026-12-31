// Правка 31.12: подписи в SVG-схемах (провода T29) и метки булавок на фото (label с pins).
// SVG-текст сам не переносится — длинная подпись вылезала за колонку («+5VSB (дежурное питание) (фиолетовый)» в 240 px).
// wrapLabel делит подпись на строки по словам (обычно перед скобкой), что не влезло — «…»; полная подпись остаётся
// в title и aria-label (экранный диктор читает её целиком). Ширина — по числу символов с запасом (моноширинный 13 px ≈ 7,3 px).

export type Wrapped = { lines: string[]; cut: boolean };

/** Подпись в не более maxLines строк по maxChars символов. Слово длиннее строки режется; лишнее — «…» в последней строке. */
export function wrapLabel(text: string, maxChars: number, maxLines = 2): Wrapped {
  const n = Math.max(2, Math.floor(maxChars));
  const t = text.replace(/\s+/g, " ").trim();
  if (t.length <= n) return { lines: [t], cut: false };
  const lines: string[] = [];
  let cur = "";
  for (let w of t.split(" ")) {
    while (w.length > n) {                       // слово длиннее строки — режем по месту
      if (cur) { lines.push(cur); cur = ""; }
      lines.push(w.slice(0, n)); w = w.slice(n);
    }
    if (!cur) cur = w;
    else if (cur.length + 1 + w.length <= n) cur += " " + w;
    else { lines.push(cur); cur = w; }
  }
  if (cur) lines.push(cur);
  if (lines.length <= maxLines) return { lines, cut: false };
  const keep = lines.slice(0, maxLines);
  const last = keep[maxLines - 1]!;
  keep[maxLines - 1] = (last.length >= n ? last.slice(0, n - 1) : last).replace(/[\s,;:(]+$/, "") + "…";
  return { lines: keep, cut: true };
}

/** Сколько символов влезает в px при размере шрифта fontPx; k — средняя ширина знака в долях кегля (моно ≈ 0,6). */
export function charsIn(px: number, fontPx: number, k = 0.6): number {
  return Math.max(2, Math.floor(px / (fontPx * k)));
}

// Буквы меток булавок: без I и O (не спутать с 1 и 0). 24 буквы — ровно на ATX 24-pin; дальше AA, AB…
const LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ";

/** Метка булавки по порядку на экране: A, B, C … — не номер контакта (порядок зон перемешан, «7» читалось как контакт 7). */
export function pinMarker(i: number): string {
  const n = LETTERS.length;
  if (i < n) return LETTERS[i]!;
  return LETTERS[Math.floor(i / n) - 1]! + LETTERS[i % n]!;
}

// Лестница подсказок ТАКТ (CONTRACT.md §4.2): 1 — что отмечено/выбрано, 2 — зона поиска / направление,
// 3 — пункт лекции и возврат другим вариантом. Верный ответ не раскрывается. Чистые функции (без DOM).
import type { LectureRef } from "../api/types.ts";

type Obj = Record<string, any>;
export type TaktIn = {
  engine: string; level: 1 | 2 | 3; result: "wrong" | "partial";
  errorCode: string | null; payload: Obj; answer: Obj; response: Obj;
  marks?: { index?: number; verdict: "hit" | "miss"; zoneName: string; zoneId: string }[];
  lecture: LectureRef | null;
};

const optText = (opts: { id: string; text: string }[] | undefined, id: string | undefined) =>
  opts?.find((o) => o.id === id)?.text ?? "—";

/** E-HEX-BIN: ввёл верную двоичную запись вместо HEX — объяснить и перевести его же число (как hex_bin_text сервера). */
export function hexBinText(raw: string): string {
  const t = (raw ?? "").replace(/\s+/g, "");
  const b = t.replace(/^0b/i, "").replace(/b$/i, "");
  const v = parseInt(b, 2) || 0;
  return `${b} — это двоичная запись (система счисления по основанию 2). Здесь нужен HEX — шестнадцатеричная система: `
    + `${b.slice(0, 4)} = ${(v >> 4).toString(16).toUpperCase()}, ${b.slice(4, 8)} = ${(v & 15).toString(16).toUpperCase()}, `
    + `ответ 0x${v.toString(16).toUpperCase().padStart(2, "0")}. Двоичное число верное, запиши его в HEX.`;
}

const CODE_TEXT: Record<string, string> = {
  "E-UART-LINE": "Ты записал биты в том порядке, как они идут по линии. Первым идёт младший бит — в записи числа он справа. Переверни порядок.",
  "E-UART-NEEDBIN": "Здесь нужен ответ в двоичном виде: 8 цифр 0 и 1, старший бит слева.",
  "E-UART-START": "Кадр начинается со старт-бита: линия уходит из 1 в 0. Проверь первую клетку.",
  "E-UART-STOP": "Кадр заканчивается стоп-битом: линия возвращается в 1. Проверь последнюю клетку.",
  "E-DIAG-NOLOCATE": "Покажи на фото место неисправности: кликни туда, где ошибка в проводке. Если ошибка в программе, на фото её нет.",
};

function level1(t: TaktIn): string {
  const { engine, payload, answer, response } = t;
  if (t.errorCode === "E-HEX-BIN") return hexBinText(String(response.value ?? ""));
  if (t.errorCode && CODE_TEXT[t.errorCode] && engine !== "series") return CODE_TEXT[t.errorCode]!;
  switch (engine) {
    case "find": {
      const miss = (t.marks ?? []).filter((m) => m.verdict === "miss");
      const hits = (t.marks ?? []).filter((m) => m.verdict === "hit");
      if (!t.marks?.length) return "Отметок нет. Кликни по фото там, где нужная деталь.";
      if (miss.length) {
        const z = miss[0]!;
        const special = answer.takt1?.[z.zoneId];
        if (special) return special;
        const names = [...new Set(miss.map((m) => m.zoneName))].join(", ");
        return `Ты отметил: ${names}. Это не то, что просят в задании.`;
      }
      return hits.length ? "Отмеченное засчитано, но найдено не всё. Посмотри на снимок ещё раз." : "Это не то, что просят в задании.";
    }
    case "label": {
      const zones: { id: string }[] = payload.zones ?? [];
      const ok = zones.filter((z) => (answer.accept?.[z.id] ?? []).includes(response.assign?.[z.id])).length;
      const empty = zones.filter((z) => !response.assign?.[z.id]).length;
      return `Подписано верно: ${ok} из ${zones.length}.` + (empty ? ` Без подписи: ${empty}.` : "");
    }
    case "choice": {
      const sel: string[] = response.selected ?? [];
      if (!sel.length) return "Ничего не выбрано.";
      const names = sel.map((id) => `«${optText(payload.options, id)}»`).join(", ");
      return payload.multiple ? `Ты выбрал: ${names}. Набор неверный: есть лишнее или выбрано не всё.` : `Ты выбрал ${names}. Это не так.`;
    }
    case "match": {
      const keys = Object.keys(answer.pairs ?? {});
      const ok = keys.filter((k) => response.pairs?.[k] === answer.pairs[k]).length;
      return `Верных пар: ${ok} из ${keys.length}.`;
    }
    case "input":
      return `Ты ввёл «${String(response.value ?? "").trim() || "пусто"}». Это неверно.`;
    case "uart":
      if (t.errorCode === "E-UART-MSB") return "Похоже, ты читал биты старшим вперёд. В UART первым после старт-бита идёт младший бит (бит 0).";
      return `Ты ввёл «${String(response.value ?? "").trim() || "пусто"}». Байт собран неверно.`;
    case "series": {
      const bad = (t.marks ?? []).filter((m) => m.verdict !== "hit").map((m) => m.index);
      return `Мимо в вопросах ${bad.join(", ")} из ${t.marks?.length ?? 0}: отмеченное красным — не тот узел. Остальные ответы верны.`;
    }
    case "order": {
      const want: string[] = answer.order ?? [];
      const ok = (response.order ?? []).filter((v: string, i: number) => v === want[i]).length;
      return `На своём месте шагов: ${ok} из ${want.length}.`;
    }
    case "uartbuild":
      if (t.payload.mode === "line" || t.payload.mode === "spi") {   // раунд B: «линия данных» / SPI
        if (t.errorCode === "E-LINE-ORDER") return t.payload.order === "lsb" ? "Биты стоят старшим вперёд, а по заданию первым идёт младший бит." : "Биты стоят младшим вперёд, а по заданию первым идёт старший бит.";
        if (t.errorCode === "E-LINE-INV") return "Всё наоборот: импульс вверх — это 1, низкий уровень — 0.";
        return "Часть битов на линии стоит неверно. Сверь каждую тетраду (4 бита) с записью.";
      }
      if (t.errorCode === "E-UART-MSB") return "Биты данных стоят старшим вперёд. По линии первым после старт-бита идёт младший бит (бит 0).";
      return "Байт в кадре собран неверно. Переведи его в двоичный вид и расставь биты младшим вперёд.";
    case "diag": {
      if (t.errorCode === "E-DIAG-NOINSPECT") return "Вывод без осмотра не засчитывается. Сначала осмотри места, где может быть причина.";
      const c = response.cause === answer.cause, a = response.action === answer.action;
      if (c && !a) return "Причина найдена верно, но действие её не устраняет.";
      if (!c && a) return "Действие подходит, но причина названа неверно.";
      return `Причина «${optText(payload.causes, response.cause)}» не подтверждается фактами.`;
    }
  }
  return "Неверно. Попробуй ещё раз.";
}

function level2(t: TaktIn): string {
  switch (t.engine) {
    case "find": return "Ищи в выделенной зоне поиска: нужная деталь там.";
    case "label": return "Сверь границы зон: кэш, ядра и интерфейсы различаются по рисунку на кристалле.";
    case "choice": return t.payload.multiple ? "Проверь каждый вариант отдельно: верно или нет." : "Исключи варианты, которые точно не подходят, и сравни оставшиеся.";
    case "match": return "Начни с пары, в которой уверен, потом исключай.";
    case "input": return t.payload.kind === "hex" ? "Ответ — в шестнадцатеричном виде, например 0x41." : t.payload.kind === "number" ? "Проверь единицы измерения и округление." : "Проверь написание термина.";
    case "uart": return "Выпиши 8 бит данных, разверни порядок (бит 0 — первый) и переведи в HEX.";
    case "diag": return "Сравни факты с нормой: где написано «не норма»? Причина там.";
    case "series": return "Перечитай вопрос: узел назван точно (например, кулер процессора — не вентилятор корпуса).";
    case "order": return "Подумай, что нельзя установить, пока не стоит предыдущая деталь.";
    case "uartbuild": return t.payload.mode === "line" || t.payload.mode === "spi"
      ? `Разбей запись на тетрады по 4 бита и переноси их на линию ${t.payload.order === "lsb" ? "с младшего (правого) бита" : "слева направо, со старшего бита"}.`
      : "Порядок: старт 0 → биты 0…7 (младший первым) → стоп 1.";
  }
  return "Посмотри на условие ещё раз.";
}

export function taktText(t: TaktIn): string {
  const base = t.level === 1 ? level1(t) : t.level === 2 ? `${level1(t)} ${level2(t)}` : "";
  if (t.level === 3) {
    const lec = t.lecture ? ` Повтори: ${t.lecture.label}.` : "";
    return `Третья ошибка в этом задании. Оно вернётся позже в другом варианте.${lec}`;
  }
  return base;
}

// Флаги поведения в кабинете (раунд C п. 5): свой цвет, буква и подсказка у каждого вида — различимо без цвета
// (WCAG 1.4.1), белая буква на цветной плашке ≥ 4.5:1, плашка к белому фону ≥ 3:1. Цвета — из брендбука и тёплых тонов.
import type { FlagKind } from "../api/types.ts";
import { h } from "./dom.ts";
import { helpTip, hlist, hp } from "./help.ts";

export type FlagMeta = { letter: string; name: string; hint: string; color: string; /** §25: подпись в счётчике «Скопировал: 3» */ tally: string };
/** Порядок — порядок показа в строке и в легенде. Цвет дублируется классом .flag-<вид> в app.css. */
export const FLAG_META: Record<FlagKind, FlagMeta> = {
  copy: { letter: "К", name: "Копировал", tally: "Скопировал", color: "#C2410C", hint: "Копировал текст со страницы задания (Ctrl+C)." },
  tab_hidden: { letter: "В", name: "Уходил со вкладки", tally: "Ушёл со вкладки", color: "#7A4B22", hint: "Сворачивал окно или переключался на другую вкладку во время работы." },
  // §25: оливковый — единственный зелёный тон среди флагов (не путается с бирюзой «С»), белая буква 6,1:1
  screenshot: { letter: "Э", name: "Возможный скриншот", tally: "Возможный скриншот", color: "#4D6B12",
    hint: "Похоже на снимок экрана: нажал PrintScreen, Win+Shift+S или Cmd+Shift+3/4/5, либо окно потеряло фокус сразу после Shift+Win. Снимки телефоном и сторонними программами не видны; флаг — повод поговорить, не доказательство." },
  paste: { letter: "П", name: "Вставлял", tally: "Вставил", color: "#A5277A", hint: "Вставлял текст в поле ответа (Ctrl+V)." },
  too_fast: { letter: "Б", name: "Слишком быстро", tally: "Слишком быстро", color: "#4E5AA2", hint: "Несколько ответов подряд быстрее 3 секунд — мог отвечать наугад или по готовым ответам." },
  too_fast_pin: { letter: "Р", name: "Быстро на распиновке", tally: "Быстро на распиновке", color: "#00699F", hint: "Расставил контакты разъёма быстрее секунды на контакт." },
  same_errors: { letter: "С", name: "Одинаковые ошибки", tally: "Одинаковые ошибки", color: "#2E7F7E", hint: "Тот же неверный ответ, что у соседа по группе, почти в то же время (окно 10 минут)." },
  spray: { letter: "Н", name: "Отметки наугад", tally: "Отметки наугад", color: "#545565", hint: "Много отметок на фото подряд — «тыкал» в надежде попасть." },
  two_devices: { letter: "2", name: "Два устройства", tally: "Два устройства", color: "#242538", hint: "Работал одновременно с двух устройств." },
};
export const FLAG_ORDER = Object.keys(FLAG_META) as FlagKind[];

/** Плашка одного вида: буква (+ число, если больше одного). */
export function flagBadge(kind: FlagKind, n = 1): HTMLElement {
  const m = FLAG_META[kind] ?? { letter: "?", name: kind, tally: kind, hint: "", color: "#545565" };
  const tip = `${m.name}${n > 1 ? ` · ${n}` : ""}. ${m.hint} Это сигнал, не наказание.`;
  return h("span", { class: `flag-b flag-${kind}`, title: tip, role: "img", "aria-label": `Флаг «${m.name}»${n > 1 ? `: ${n}` : ""}` },
    h("span", { class: "flag-l", "aria-hidden": "true" }, m.letter), n > 1 ? h("span", { class: "flag-n", "aria-hidden": "true" }, String(n)) : null);
}

/** Все флаги строки — по видам, в порядке FLAG_ORDER. */
export function flagBadges(kinds: Partial<Record<FlagKind, number>> | undefined, total = 0): HTMLElement | null {
  const list = FLAG_ORDER.filter((k) => (kinds?.[k] ?? 0) > 0);
  if (!list.length && !total) return null;
  return h("span", { class: "flag-set" }, list.length ? list.map((k) => flagBadge(k, kinds![k]!))
    : h("span", { class: "flag-b flag-other", title: `Флаги поведения: ${total}`, role: "img", "aria-label": `Флагов: ${total}` }, h("span", { class: "flag-l", "aria-hidden": "true" }, "!")));
}

/** §25: счётчик по видам строкой: «Скопировал: 3 · Ушёл со вкладки: 7 · Возможный скриншот: 2». */
export function flagTally(kinds: Partial<Record<FlagKind, number>> | undefined): string {
  return FLAG_ORDER.filter((k) => (kinds?.[k] ?? 0) > 0).map((k) => `${FLAG_META[k].tally}: ${kinds![k]}`).join(" · ");
}

/** Легенда флагов (для «?» и карточки студента). */
export function flagLegend(): HTMLElement {
  return h("ul", { class: "flag-legend" }, FLAG_ORDER.map((k) => h("li", {}, flagBadge(k), h("span", {}, h("strong", {}, FLAG_META[k].name), ` — ${FLAG_META[k].hint}`))));
}

/** «?» к флагам: что это, легенда, без наказаний. */
export function flagsHelp(): HTMLElement {
  return helpTip("Флаги поведения", [
    hp("Игра сама замечает необычное поведение во время работы и ставит рядом с фамилией цветную плашку с буквой. Наведите на плашку — будет подсказка; число на плашке — сколько раз."),
    flagLegend(),
    hp(h("strong", {}, "Это только сигнал, не наказание. "), "Оценку флаги не меняют, студент их не видит. Флаг — повод подойти и спросить на паре: например, «ушёл со вкладки» бывает, когда студент открыл лекцию."),
    hp(h("strong", {}, "«Возможный скриншот» — честно: "), "браузер не умеет надёжно видеть снимки экрана. Игра замечает только косвенные признаки: клавишу PrintScreen, сочетания Win+Shift+S и Cmd+Shift+3/4/5 (если система их пропустила) и уход окна сразу после Shift+Win. Снимки телефоном и сторонними программами не видны. Флаг — повод поговорить, не доказательство."),
    hlist(["Фильтр «С флагами» в таблице показывает только таких студентов.", "В карточке студента (вкладка «Ошибки») у каждого флага — где он был: «1.1 · задание 15 · 14:32». Это ссылка: откроется это задание с ответом студента.", "Там же — счётчик по видам, всего и по каждой работе."]),
  ], { wide: true });
}

// Мотив «320» (постеры 320-летия Петербурга, «чуть-чуть»): гигантские цифры внахлёст и за край,
// ч/б вырезка детали, переплетённая с цифрами; бегущая строка с кнопкой «Пауза» (WCAG 2.2.2).
import { btn, h, icon } from "./dom.ts";
import type { HeaderPhoto } from "../api/types.ts";

/** Цифры + вырезка, переплетённые: цифры за фото → фото → копия цифр перед фото, обрезанная до полосы (clip в CSS). */
export function posterDigits(opts: { text: string; img?: { src: string; alt: string; cls: string; fit?: HeaderPhoto["fit"] }; outline?: boolean; label: string; cls?: string }): HTMLElement {
  const fit = opts.img?.fit;
  const el = h("div", { class: `poster-digits ${opts.cls ?? ""} ${opts.outline ? "outline" : ""} ${fit?.band ? "hp-band" : ""}`.replace(/\s+/g, " ").trim(), role: "img", "aria-label": opts.label },
    h("span", { class: "pd-back", "aria-hidden": "true" }, opts.text),
    opts.img ? h("img", { class: `pd-img ${opts.img.cls}`, src: opts.img.src, alt: "", "aria-hidden": "true" }) : null,
    opts.img ? h("span", { class: "pd-front", "aria-hidden": "true" }, opts.text) : null);
  if (fit) {   // правка 30.12: своё кадрирование предмета главы (CSSOM — разрешено CSP, без style="")
    el.style.setProperty("--hp-x", `${fit.x * 100}%`);
    el.style.setProperty("--hp-y", `${fit.y * 100}%`);
    el.style.setProperty("--hp-h", `${fit.h * 100}%`);
    el.style.setProperty("--hp-rot", `${fit.rotate}deg`);
    if (fit.band) fit.band.forEach((v, i) => el.style.setProperty(`--hp-b${i + 1}`, `${v}%`));
  }
  return el;
}

/** Правка 30.12 (structure-round п. 4): предмет в цифре главы — headerPhoto главы или общий модуль DDR4 (как было). */
export const DEFAULT_HEADER: HeaderPhoto & { cls: string } = {
  src: "public/img/cutout-dimm-up.png", cls: "cut-dimm", fit: { x: 0.3, y: -0.1, h: 1.2, rotate: 0 },
  credit: { title: "Модуль памяти DDR4 Crucial Ballistix", author: "ITEagle Europe - Sebastiaan Broekhoven", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Crucial_Ballistix_Sport_8GB_DDR4-2400_UDIMM_BLS4G4D240FSA.jpg" },
};
export function chapterHeader(hp: HeaderPhoto | null | undefined): { img: { src: string; alt: string; cls: string; fit?: HeaderPhoto["fit"] }; credit: HeaderPhoto["credit"] } {
  if (!hp) return { img: { src: DEFAULT_HEADER.src, alt: "", cls: DEFAULT_HEADER.cls }, credit: DEFAULT_HEADER.credit };
  return { img: { src: hp.src, alt: "", cls: "cut-hp", fit: hp.fit }, credit: hp.credit };
}

export function marquee(text: string, onField = false): HTMLElement {
  const run = h("div", { class: "mq-run", "aria-hidden": "true" }, h("span", {}, text), h("span", {}, text));
  const pauseBtn = btn("Пауза", { kind: "ghost", icon: "pause", cls: "mq-pause" });
  const el = h("div", { class: `marquee ${onField ? "on-field" : ""}` }, h("p", { class: "sr-only" }, text), run, pauseBtn);
  pauseBtn.addEventListener("click", () => {
    const paused = el.classList.toggle("paused");
    pauseBtn.querySelector(".btn-label")!.textContent = paused ? "Пуск" : "Пауза";
    pauseBtn.querySelector("svg")?.replaceWith(icon(paused ? "play" : "pause"));
    pauseBtn.setAttribute("aria-pressed", String(paused));
  });
  pauseBtn.setAttribute("aria-pressed", "false");
  return el;
}

/** Строка кредита фото: «ФОТО · Название — Автор, Лицензия, Источник». */
export function creditLine(c: { title?: string; author: string; license: string; licenseUrl?: string; sourceUrl?: string }, caption?: string): HTMLElement {
  const title = (caption ?? c.title ?? "").replace(/^File:/, "").replace(/\.(jpe?g|png)$/i, "");
  return h("p", { class: "credit mono" }, "ФОТО · ", title ? `${title} — ` : "", c.author, ", ",
    c.licenseUrl ? h("a", { href: c.licenseUrl, rel: "noopener license", target: "_blank" }, c.license) : c.license, ", ",
    c.sourceUrl ? h("a", { href: c.sourceUrl, rel: "noopener", target: "_blank" }, sourceName(c.sourceUrl)) : sourceLabel(c));
}

/** Подпись ссылки на источник фото: Commons или сайт-источник (снимки кристаллов Zeptobars, CC BY 3.0). */
export function sourceName(url: string): string {
  return /^https:\/\/([a-z0-9-]+\.)*zeptobars\.com\//i.test(url) ? "Zeptobars" : "Wikimedia Commons";
}

/** Источник фото без ссылки: своя съёмка мастерской, архив преподавателя или (по умолчанию) Commons. */
export function sourceLabel(c: { license: string; sourceUrl?: string }): string {
  if (c.sourceUrl) return sourceName(c.sourceUrl);
  if (c.license === "собственный снимок") return "Мастерская КСиК";
  if (c.license.startsWith("предоставлено преподавателем")) return "архив преподавателя";
  return "Wikimedia Commons";
}

/** Кредиты декоративных вырезок (обложки): из design/photos/credits.json. */
export const CUTOUT_CREDITS = {
  dimm: { title: "Модуль памяти DDR4 Crucial Ballistix", author: "ITEagle Europe - Sebastiaan Broekhoven", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Crucial_Ballistix_Sport_8GB_DDR4-2400_UDIMM_BLS4G4D240FSA.jpg" },
  m2: { title: "SSD M.2 Samsung 970 EVO Plus 250 ГБ", author: "Jacek Halicki", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:2023_Nap%C4%99d_Samsung_970_EVO_Plus_250GB_(1).jpg" },
};

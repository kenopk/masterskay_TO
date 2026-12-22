// «Атлас» (макет 12): коллекция реальных объектов, которые стажёр встретил в заданиях.
// Карточка открывается, когда фото впервые показано в задании; хранится в этом браузере (не оценка, не секрет).
import type { PhotoView } from "../api/types.ts";

const KEY = "ksik-atlas-v1";
export type AtlasCard = { photo: PhotoView; context: string; at: string };

export function atlas(login: string): AtlasCard[] {
  try { return (JSON.parse(localStorage.getItem(KEY) ?? "{}")[login] ?? []) as AtlasCard[]; } catch { return []; }
}

let who = "";
export function setAtlasUser(login: string): void { who = login; }

export function rememberPhoto(photo: PhotoView, context: string): boolean {
  if (!who) return false;
  let all: Record<string, AtlasCard[]> = {};
  try { all = JSON.parse(localStorage.getItem(KEY) ?? "{}"); } catch { /* заново */ }
  const list = all[who] ?? [];
  if (list.some((c) => c.photo.id === photo.id)) return false;
  list.push({ photo, context, at: new Date().toISOString() });
  all[who] = list;
  try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { /* квота */ }
  return true;
}

/** Категория карточки — по подписи фото (для фильтров атласа). */
export function categoryOf(caption: string): string {
  const c = caption.toLowerCase();
  if (/сокет|lga|am[45]/.test(c)) return "Сокеты";
  if (/кристалл|die/.test(c)) return "Кристаллы";
  if (/arduino|esp32|stm32|nucleo|микроконтр/.test(c)) return "Платы МК";
  if (/ssd|m\.2|накоп|hdd|диск/.test(c)) return "Накопители";
  if (/разъём|панел|rj45|usb|i\/o/.test(c)) return "Разъёмы";
  return "Платы";
}
export const ATLAS_CATS = ["Сокеты", "Кристаллы", "Разъёмы", "Платы МК", "Накопители", "Платы"];

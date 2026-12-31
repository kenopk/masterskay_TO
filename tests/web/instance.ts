// Правка 31.12 (нестабильный navtimer «Дальше после наряда»): какой экземпляр задания выдал демо-сервер.
// Экземпляр фото-задания MockApi выбирает случайно (core/photos.ts choosePhoto, randInt), а у двух экземпляров бывает
// одинаковое всё, что видит студент (w1-t9: nano-gravitech-leds и …~2 — разные ключи). Поиск по payload/фото/тексту
// тогда брал первый из них, и «верный» ответ иногда проверялся чужим ключом (closeWo: wrong; так же падала «лестница ТАКТ»
// в api.test.ts). Здесь экземпляр берётся из хранилища демо (то же, что сервер записал в попытку) — тесты детерминированы.
import { MemoryKV, STORE_KEY } from "../../web/src/api/mock.ts";
import { expandStore } from "../../web/src/api/mock-server.ts";
import { samePayload } from "../../web/src/core/shuffle.ts";
import type { AttemptView } from "../../web/src/api/types.ts";

type StoreLike = Parameters<typeof expandStore>[0];
type TaskLike = { title: string; sub?: string | null; instances: { payload: unknown; photo?: string | null; title?: string; sub?: string | null }[] };

/** Номер экземпляра попытки attemptId по хранилищу kv (null — нет хранилища или попытки). */
export function attemptInstance(kv: MemoryKV, attemptId: number): number | null {
  const raw = kv.getItem(STORE_KEY);
  if (!raw) return null;
  const st = expandStore(JSON.parse(raw) as StoreLike);
  const a = st.attempts.find((x) => x.id === attemptId);
  return a ? a.instance : null;
}

// ---------- общий помощник для respond() в тестах: хранилище последнего созданного MockApi ----------
let last: MemoryKV | null = null;
/** Новое хранилище демо, которое запомнит instanceOf (вместо new MemoryKV() в тестах). */
export function trackedKv(): MemoryKV { last = new MemoryKV(); return last; }
/** Экземпляр попытки: из хранилища последнего trackedKv (если вид совпадает), иначе — первый с тем же видом. */
export function instanceOf(t: TaskLike, a: AttemptView, withSub = true): number {
  const same = (x: TaskLike["instances"][number]) => samePayload(x.payload, a.payload) && (x.photo ?? null) === (a.photo?.id ?? null)
    && (x.title ?? t.title) === a.task.title && (!withSub || (x.sub ?? t.sub ?? null) === (a.task.sub ?? null));
  const stored = last ? attemptInstance(last, a.id) : null;
  if (stored != null && t.instances[stored] && same(t.instances[stored]!)) return stored;
  return t.instances.findIndex(same);
}

// ---------- §27 (31.12): тесты движков обращаются к заданиям по номеру в базе работы ----------
/** Банк без выборки perRun: прохождение = вся база работы (как до §27). Для тестов механики движков, расписания,
 *  замков, которые открывают конкретное задание по его месту в работе. Выборка 100 заданий — tests/web/pick.test.ts. */
export function wholeWork<B extends { chapters: { workOrders: { perRun?: number }[] }[] }>(bank: B): B {
  for (const ch of bank.chapters) for (const w of ch.workOrders) delete w.perRun;
  return bank;
}

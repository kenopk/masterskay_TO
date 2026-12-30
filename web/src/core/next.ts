// Что предложить после закрытой работы (правка заказчика 23.12, 13:15): первая НЕзакрытая работа главы по порядку,
// а не «следующий за текущим». Все закрыты — аттестация главы (если она есть и ещё не сдана), иначе — к главе.
// Карточку главы нужно брать свежую (после закрытия работы), иначе статус текущего работы устарел.
// §14.3: работа, закрытая расписанием, не предлагается: первый незакрытый ещё не открыт — «wait» (откроется тогда-то).
import type { ChapterDetail, WorkOrderCard } from "../api/types.ts";

export type NextStep =
  | { kind: "wo"; wo: WorkOrderCard }
  | { kind: "wait"; wo: WorkOrderCard }
  | { kind: "exam" }
  | { kind: "chapter" };

/** §14.3: работа открыта по расписанию (карточка без access — открыт, как до расписания). */
export const woOpen = (w: WorkOrderCard) => (w.access?.state ?? "open") === "open";

export function nextAfterWo(ch: ChapterDetail, doneWoId: string | null, staff = false): NextStep {
  const ws = ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  const todo = ws.filter((w) => w.status !== "closed" && w.id !== doneWoId);
  const wo = todo.find(woOpen);
  if (wo && ch.state !== "locked") return { kind: "wo", wo };
  if (todo.length && ch.state !== "locked") return { kind: "wait", wo: todo[0]! };
  if (!todo.length && !staff && ch.hasAttestation && !ch.completedAt && ch.state !== "locked") return { kind: "exam" };
  return { kind: "chapter" };
}

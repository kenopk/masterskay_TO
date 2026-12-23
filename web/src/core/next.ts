// Что предложить после закрытого наряда (правка заказчика 23.12, 13:15): первый НЕзакрытый наряд главы по порядку,
// а не «следующий за текущим». Все закрыты — аттестация главы (если она есть и ещё не сдана), иначе — к главе.
// Карточку главы нужно брать свежую (после закрытия наряда), иначе статус текущего наряда устарел.
import type { ChapterDetail, WorkOrderCard } from "../api/types.ts";

export type NextStep =
  | { kind: "wo"; wo: WorkOrderCard }
  | { kind: "exam" }
  | { kind: "chapter" };

export function nextAfterWo(ch: ChapterDetail, doneWoId: string | null, staff = false): NextStep {
  const ws = ch.sections.flatMap((s) => s.workOrders).filter((w) => w.taskCount > 0);
  const wo = ws.find((w) => w.status !== "closed" && w.id !== doneWoId);
  if (wo && ch.state !== "locked") return { kind: "wo", wo };
  if (!wo && !staff && ch.hasAttestation && !ch.completedAt && ch.state !== "locked") return { kind: "exam" };
  return { kind: "chapter" };
}

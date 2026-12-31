// §26: кода аттестации нет — в тестах демо аттестацию «открывает преподаватель» строкой расписания (как «Открыть сейчас»).
import type { MockApi } from "../../web/src/api/mock.ts";
import type { DemoServer } from "../../web/src/api/mock-server.ts";

type Exec = { exec<T>(fn: (s: DemoServer) => T | Promise<T>): Promise<T> };

export async function openExam(api: MockApi, group: string, chapterId = "ch1", closesAt: string | null = null): Promise<void> {
  await (api as unknown as Exec).exec((s) => {
    const g = s.ensureGroup(group);
    s.st.schedule = s.st.schedule.filter((r) => !(r.groupId === g.id && r.kind === "exam" && r.target === chapterId));
    s.st.schedule.push({ groupId: g.id, teacherId: null, kind: "exam", target: chapterId, state: "open", opensAt: null, closesAt, by: 0,
      at: s.now().toISOString().replace(/\.\d+Z$/, "Z") });
  });
}
export function execOf(api: MockApi): Exec["exec"] {
  return (api as unknown as Exec).exec.bind(api);
}

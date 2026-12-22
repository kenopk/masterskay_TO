// Демо-данные для кабинета преподавателя: 3 группы, ~24 вымышленных студента с историей прохождения.
// История не рисуется руками — она «проигрывается» через тот же DemoServer (те же проверки, лестница, возвраты),
// поэтому разбор попытки (экран 11) показывает настоящие клики по фото. Все люди вымышлены.
import { DemoServer, DEMO_CODE, sha256hex } from "./mock-server.ts";
import type { Store, User } from "./mock-server.ts";
import type { DemoBank } from "./bank.ts";
import type { Action, AttemptView } from "./types.ts";
import { rng, solve } from "../core/solve.ts";

export const DEMO_TEACHER = { login: "teacher", password: "ksik-demo" };
export const DEMO_STUDENT = { group: "53-55", login: "student", password: "student" };
export const SEED_PASSWORD = "demo12345";

const MEN = [["Алексеев", "Денис"], ["Васильев", "Максим"], ["Гришин", "Павел"], ["Егоров", "Никита"], ["Ильин", "Тимофей"], ["Морозов", "Илья"], ["Смирнов", "Кирилл"],
  ["Орлов", "Артём"], ["Фёдоров", "Глеб"], ["Ершов", "Роман"], ["Кузнецов", "Матвей"], ["Лебедев", "Даниил"], ["Соколов", "Иван"], ["Зайцев", "Лев"]];
const WOMEN = [["Белова", "Анна"], ["Дмитриева", "София"], ["Жукова", "Вера"], ["Ковалёва", "Екатерина"], ["Попова", "Алиса"], ["Новикова", "Мария"],
  ["Ёлкина", "Дарья"], ["Сергеева", "Полина"], ["Тихонова", "Ксения"], ["Яковлева", "Ульяна"]];
const MID_M = ["Андреевич", "Сергеевич", "Игоревич", "Олегович", "Павлович"];
const MID_W = ["Андреевна", "Сергеевна", "Игоревна", "Олеговна", "Павловна"];

export async function seedDemo(st: Store, bank: DemoBank, realNow: Date = new Date()): Promise<void> {
  let clock = realNow.getTime() - 12 * 86400_000;
  const srv = new DemoServer(st, bank, () => new Date(clock));
  const rnd = rng(2027);
  const groups = ["52-55", "53-55", "54-55"].map((n) => srv.ensureGroup(n));
  const mk = async (login: string, role: User["role"], name: User["name"], groupId: number | null, pw: string | null): Promise<User> => {
    const u: User = { id: ++st.seq, login, role, name, groupId, pw: pw === null ? null : await sha256hex(pw), blocked: false,
      createdAt: new Date(clock).toISOString(), lastLoginAt: null, failed: 0, lockedUntil: null, variants: {}, mustChange: false };
    st.users.push(u);
    return u;
  };
  await mk(DEMO_TEACHER.login, "teacher", { last: "Демо", first: "Преподаватель", middle: null }, null, DEMO_TEACHER.password);
  await mk(DEMO_STUDENT.login, "student", { last: "Демо", first: "Студент", middle: null }, groups[1]!.id, null);

  const ch = bank.chapters[0];
  if (!ch) { st.seeded = true; return; }
  const wos = ch.workOrders.filter((w) => w.tasks.length);
  const people: { last: string; first: string; mid: string }[] = [];
  MEN.forEach(([l, f], i) => people.push({ last: l!, first: f!, mid: MID_M[i % MID_M.length]! }));
  WOMEN.forEach(([l, f], i) => people.push({ last: l!, first: f!, mid: MID_W[i % MID_W.length]! }));

  const students: User[] = [];
  for (let i = 0; i < people.length; i++) {
    const p = people[i]!;
    const g = groups[i % 3]!;
    const login = `${translitShort(p.last)}.${translitShort(p.first[0]!)}${translitShort(p.mid[0]!)}`;
    students.push(await mk(login, "student", { last: p.last, first: p.first, middle: p.mid }, g.id, SEED_PASSWORD));
  }

  const play = async (u: User, runId: number, skill: number) => {
    for (let guard = 0; guard < 80; guard++) {
      const nx = srv.next(runId);
      if ("done" in nx) return;
      const a = nx.attempt;
      clock += 4000 + Math.floor(rnd() * 25000);
      const ok = rnd() < skill;
      const key = bank.answers[a.task.key]?.[instanceOf(srv, a)] ?? {};
      const inst = bank.tasks[a.task.key]!.instances[instanceOf(srv, a)]!;
      const zones = inst.photo ? bank.zones[inst.photo] ?? [] : [];
      const { response, inspect } = solve(a.task.engine, a.payload as Record<string, any>, key, ok, zones);
      for (const pid of inspect) srv.inspect(a.id, pid);
      const actions: Action[] = [];
      let t = 2000 + Math.floor(rnd() * 4000);
      for (const m of (response.marks ?? []) as { x: number; y: number }[]) { actions.push({ seq: actions.length + 1, kind: "click", tMs: t, x: m.x, y: m.y, zoom: 1 }); t += 3000 + Math.floor(rnd() * 5000); }
      if (!actions.length) actions.push({ seq: 1, kind: "select", tMs: t });
      srv.answer(a.id, response, actions);
    }
  };

  for (let i = 0; i < students.length; i++) {
    const u = students[i]!;
    st.session = u.id;
    clock = realNow.getTime() - (11 - (i % 5)) * 86400_000 + Math.floor(rnd() * 3600_000);
    u.lastLoginAt = new Date(clock).toISOString();
    const level = i % 7; // 0 — ничего, 1..n — сколько нарядов, 6 — всё + аттестация
    const skill = 0.55 + rnd() * 0.4;
    const nWo = level === 0 ? 0 : Math.min(wos.length, level >= 5 ? wos.length : level);
    for (let w = 0; w < nWo; w++) {
      const { run } = await srv.startWorkOrder(wos[w]!.id);
      const partial = w === nWo - 1 && level < 5 && rnd() < 0.5;
      if (partial) {
        const nx = srv.next(run.id);
        if (!("done" in nx)) {
          clock += 8000;
          const key = bank.answers[nx.attempt.task.key]?.[instanceOf(srv, nx.attempt)] ?? {};
          const inst = bank.tasks[nx.attempt.task.key]!.instances[instanceOf(srv, nx.attempt)]!;
          const { response } = solve(nx.attempt.task.engine, nx.attempt.payload as Record<string, any>, key, true, inst.photo ? bank.zones[inst.photo] ?? [] : []);
          srv.answer(nx.attempt.id, response, [{ seq: 1, kind: "click", tMs: 5000, ...((response.marks?.[0]) ?? {}) }]);
        }
      } else {
        await play(u, run.id, skill);
      }
      clock += 86400_000 * (0.3 + rnd());
      u.lastLoginAt = new Date(Math.min(clock, realNow.getTime() - 3600_000)).toISOString();
    }
    if (level >= 5 && wos.length) {
      const { exam } = await srv.attestationJoin(DEMO_CODE);
      await play(u, exam.runId, level === 6 ? 0.95 : 0.6);
      const { result } = await srv.attestationFinish(exam.id);
      if (result.passed && i % 2 === 0) {
        const ea = st.examAttempts.find((e) => e.id === exam.id);
        if (ea) ea.oralOk = true;
      }
    }
    if (i % 6 === 2) st.flags.push({ userId: u.id, kind: "too_fast", at: new Date(clock).toISOString(), count: 6, attemptId: null });
    if (i % 8 === 5) st.flags.push({ userId: u.id, kind: "tab_hidden", at: new Date(clock).toISOString(), count: 3, attemptId: null });
  }
  const blocked = students[students.length - 2];
  if (blocked) blocked.blocked = true;
  st.session = null;
  st.seeded = true;
}

function instanceOf(srv: DemoServer, a: AttemptView): number {
  return srv.st.attempts.find((x) => x.id === a.id)?.instance ?? 0;
}

const TR: Record<string, string> = { а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "kh", ц: "ts", ч: "ch", ш: "sh", щ: "shch", ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya" };
function translitShort(s: string): string { return [...s.toLowerCase()].map((c) => TR[c] ?? c).join(""); }

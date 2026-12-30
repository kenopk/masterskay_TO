// Демо-данные для кабинета преподавателя: 3 группы, ~24 вымышленных студента с историей прохождения.
// История не рисуется руками — она «проигрывается» через тот же DemoServer (те же проверки, лестница, возвраты),
// поэтому разбор попытки (экран 11) показывает настоящие клики по фото. Все люди вымышлены.
import { DemoServer, DEMO_CODE, pwHash, SEC_TEXT } from "./mock-server.ts";
import type { Store, User } from "./mock-server.ts";
import type { DemoBank } from "./bank.ts";
import type { Action, AttemptView } from "./types.ts";
import { rng, solve } from "../core/solve.ts";
import { addDays, mskTomorrowAt } from "../core/msk.ts";

export const DEMO_TEACHER = { login: "teacher", password: "ksik-demo" };
/** §12.1: вход без группы (group оставлен для старого экрана входа и подсказки «твоя группа 53-55») */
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
  // §22: хеш общего демо-пароля считается один раз (PBKDF2 20 000 итераций × 30 учёток замедлял первое открытие демо)
  const hashes = new Map<string, string>();
  const hashOf = async (pw: string) => { if (!hashes.has(pw)) hashes.set(pw, await pwHash(pw)); return hashes.get(pw)!; };
  const mk = async (login: string, role: User["role"], name: User["name"], groupId: number | null, pw: string | null): Promise<User> => {
    const u: User = { id: ++st.seq, login, role, name, groupId, pw: pw === null ? null : await hashOf(pw), blocked: false,
      createdAt: new Date(clock).toISOString(), lastLoginAt: null, failed: 0, lockedUntil: null, variants: {}, mustChange: false,
      teacherPwAt: null, teacherPwBy: null };
    st.users.push(u);
    return u;
  };
  const teacher = await mk(DEMO_TEACHER.login, "teacher", { last: "Демо", first: "Преподаватель", middle: null }, null, DEMO_TEACHER.password);
  const demoStudent = await mk(DEMO_STUDENT.login, "student", { last: "Демо", first: "Студент", middle: null }, groups[1]!.id, null);

  const ch = bank.chapters[0];
  if (!ch) { st.seeded = true; return; }
  // §13.2: пример лимитов — группе 53-55 на работу 1.3 — 15 минут, на аттестацию главы 1 — 20 минут
  const g5355 = groups[1]!;
  if (ch.workOrders.some((w) => w.id === "wo-1.3")) st.limits.push({ groupId: g5355.id, teacherId: null, kind: "wo", target: "wo-1.3", minutes: 15, by: teacher.id, at: new Date(clock).toISOString() });
  if (ch.attestation?.tasks.length) st.limits.push({ groupId: g5355.id, teacherId: null, kind: "exam", target: ch.id, minutes: 20, by: teacher.id, at: new Date(clock).toISOString() });
  const wos = ch.workOrders.filter((w) => w.tasks.length);
  const people: { last: string; first: string; mid: string }[] = [];
  MEN.forEach(([l, f], i) => people.push({ last: l!, first: f!, mid: MID_M[i % MID_M.length]! }));
  WOMEN.forEach(([l, f], i) => people.push({ last: l!, first: f!, mid: MID_W[i % MID_W.length]! }));

  const students: User[] = [];
  for (let i = 0; i < people.length; i++) {
    const p = people[i]!;
    const g = groups[i % 3]!;
    const login = `${translitShort(p.last)}.${translitShort(p.first[0]!)}${translitShort(p.mid[0]!)}`;
    // §12.2/§22: каждому третьему пароль задал преподаватель и студент его ещё не сменил (сам пароль — только хеш)
    const fromTeacher = i % 3 === 0;
    if (fromTeacher) for (let k = 0; k < 8; k++) rnd();   // прежний tempPassword(rnd): последовательность демо-данных та же
    const u = await mk(login, "student", { last: p.last, first: p.first, middle: p.mid }, g.id, SEED_PASSWORD);
    st.history.push({ userId: u.id, at: u.createdAt, action: fromTeacher ? "student_created" : "register", by: fromTeacher ? teacher.id : u.id });
    if (fromTeacher) { u.teacherPwAt = u.createdAt; u.teacherPwBy = teacher.id; }
    students.push(u);
  }

  const photoZones = (inst: { photos?: string[] }) => Object.fromEntries((inst.photos ?? []).map((p) => [p, bank.zones[p] ?? []]));
  const play = async (u: User, runId: number, skill: number, pauseAfter = -1) => {
    for (let guard = 0; guard < 600; guard++) {
      if (guard === pauseAfter) clock += (18 + Math.floor(rnd() * 10)) * 60_000;  // отвлёкся — работа сдана позже срока
      const nx = await srv.next(runId);
      if ("done" in nx) return;
      const a = nx.attempt;
      clock += 4000 + Math.floor(rnd() * 25000);
      const ok = rnd() < skill;
      const key = bank.answers[a.task.key]?.[instanceOf(srv, a)] ?? {};
      const inst = bank.tasks[a.task.key]!.instances[instanceOf(srv, a)]!;
      const zones = inst.photo ? bank.zones[inst.photo] ?? [] : [];
      const { response, inspect, locate } = solve(a.task.engine, a.payload as Record<string, any>, key, ok, zones, photoZones(inst));
      for (const pid of inspect) srv.inspect(a.id, pid);
      for (const p of locate ?? []) srv.locate(a.id, p.x, p.y);
      const actions: Action[] = [];
      let t = 2000 + Math.floor(rnd() * 4000);
      for (const m of (response.marks ?? []) as { x: number; y: number }[]) { actions.push({ seq: actions.length + 1, kind: "click", tMs: t, x: m.x, y: m.y, zoom: 1 }); t += 3000 + Math.floor(rnd() * 5000); }
      if (!actions.length) actions.push({ seq: 1, kind: "select", tMs: t });
      await srv.answer(a.id, response, actions);
    }
  };

  for (let i = 0; i < students.length; i++) {
    const u = students[i]!;
    st.session = u.id;
    clock = realNow.getTime() - (11 - (i % 5)) * 86400_000 + Math.floor(rnd() * 3600_000);
    u.lastLoginAt = new Date(clock).toISOString();
    const level = i % 7; // 0 — ничего, 1..n — сколько работ, 6 — всё + аттестация
    const skill = 0.55 + rnd() * 0.4;
    const nWo = level === 0 ? 0 : Math.min(wos.length, level >= 5 ? wos.length : level);
    for (let w = 0; w < nWo; w++) {
      const { run } = await srv.startWorkOrder(wos[w]!.id);
      const partial = w === nWo - 1 && level < 5 && rnd() < 0.5;
      if (partial) {
        const nx = await srv.next(run.id);
        if (!("done" in nx)) {
          clock += 8000;
          const key = bank.answers[nx.attempt.task.key]?.[instanceOf(srv, nx.attempt)] ?? {};
          const inst = bank.tasks[nx.attempt.task.key]!.instances[instanceOf(srv, nx.attempt)]!;
          const { response } = solve(nx.attempt.task.engine, nx.attempt.payload as Record<string, any>, key, true, inst.photo ? bank.zones[inst.photo] ?? [] : [], photoZones(inst));
          await srv.answer(nx.attempt.id, response, [{ seq: 1, kind: "click", tMs: 5000, ...((response.marks?.[0]) ?? {}) }]);
        }
      } else {
        // §13.2: двое из 53-55 закрыли работу 1.3 позже срока (лимит 15 мин) — в кабинете видно «превышено на N мин»
        await play(u, run.id, skill, wos[w]!.id === "wo-1.3" && (i === 4 || i === 13) ? 4 : -1);
      }
      clock += 86400_000 * (0.3 + rnd());
      u.lastLoginAt = new Date(Math.min(clock, realNow.getTime() - 3600_000)).toISOString();
    }
    // §14.2: самые сильные прошли работы 1.1 и 1.2 заново — в карточке видны перепрохождения (и «повтор фото», где фото мало)
    if (level === 6) {
      // первый из них прошёл 1.1 заново все 3 раза: у задания 1 фото кристаллов меньше 4 — в карточке «повтор фото»
      // раунд B: заново — две самые короткие работы из первых четырёх (Лабы выросли до 94–128 заданий, хранилище демо не влезало)
      const small = wos.slice(0, 4).filter((x) => x.tasks.length > 0).sort((x, y) => x.tasks.length - y.tasks.length).slice(0, 2)
        .sort((x, y) => wos.indexOf(x) - wos.indexOf(y));
      for (const w of i === 6 ? [small[0]!, small[0]!, small[0]!, ...small.slice(1, 2)] : small) {
        clock += 3600_000;
        // §17: закрыта на 80 % — сначала преподаватель открыл её снова (в журнале «кто открыл» видно)
        const lk = srv.lockState(u, w.id);
        const mine = st.runs.filter((r) => r.userId === u.id && r.workOrderId === w.id && r.mode === "train" && !r.archived);
        if (lk.locked) {   // как reopen_wo сервера: прохождения — в архив, новое — с другим вариантом
          (st.reopens ??= []).push({ userId: u.id, woId: w.id, teacherId: teacher.id, at: new Date(Math.min(clock - 600_000, realNow.getTime() - 3600_000)).toISOString(),
            scorePct: lk.scorePct, lastRunId: Math.max(0, ...mine.map((r) => r.id)), reason: "пересдача по просьбе" });
          for (const r of mine) r.archived = true;
          st.history.push({ userId: u.id, at: new Date(clock).toISOString(), action: "wo_reopen", by: teacher.id });
        }
        const { run } = lk.locked ? await srv.startWorkOrder(w.id) : await srv.retakeWorkOrder(w.id);
        await play(u, run.id, 0.9);
      }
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
  // демо-студент: две работы закрыты, работа 1.3 — идёт, в черновой главе 2 начата первая работа (профиль и кабинет не пустые)
  const partial = async (runId: number, n: number, okRate = 1) => {
    for (let k = 0; k < n; k++) {
      const nx = await srv.next(runId);
      if ("done" in nx) return;
      clock += 9000 + Math.floor(rnd() * 20000);
      const inst = bank.tasks[nx.attempt.task.key]!.instances[instanceOf(srv, nx.attempt)]!;
      const key = bank.answers[nx.attempt.task.key]?.[instanceOf(srv, nx.attempt)] ?? {};
      const { response, inspect, locate } = solve(nx.attempt.task.engine, nx.attempt.payload as Record<string, any>, key, rnd() < okRate, inst.photo ? bank.zones[inst.photo] ?? [] : [], photoZones(inst));
      for (const pid of inspect) srv.inspect(nx.attempt.id, pid);
      for (const p of locate ?? []) srv.locate(nx.attempt.id, p.x, p.y);
      await srv.answer(nx.attempt.id, response, [{ seq: 1, kind: "click", tMs: 6000, ...((response.marks?.[0]) ?? {}) }]);
    }
  };
  st.session = demoStudent.id;
  clock = realNow.getTime() - 6 * 86400_000;
  // демо-студент: закрыты работы лекций 1.1 и 1.2 (wo-1.1, wo-1.2); лабы (работы 1.1–1.2 по порядку) не начаты —
  // заказчик проверяет случайные фото при каждом входе (правка 24.12.2026)
  const demoClosed = ["wo-1.1", "wo-1.2"].map((id) => wos.findIndex((x) => x.id === id)).map((k, j) => (k >= 0 ? k : j));
  // §17: первая — без ошибок (зачтена и заперта, видно «Открыть снова» у преподавателя), вторая — с ошибками (можно «Пройти заново»)
  for (const [w, skill] of [[demoClosed[0]!, 1], [demoClosed[1]!, 0.7]] as const) {
    if (!wos[w]) continue;
    const { run } = await srv.startWorkOrder(wos[w]!.id);
    await play(demoStudent, run.id, skill);
    clock += 86400_000 * 1.2;
  }
  const wo13 = wos.find((w) => w.id === "wo-1.3") ?? wos[2];
  if (wo13) {
    const { run } = await srv.startWorkOrder(wo13.id);
    await partial(run.id, 5, 0.8);
    // §13.2: отсчёт 15 минут у демо-студента начнётся, когда студент сам откроет работу 1.3 (таймер виден сразу)
    const r = st.runs.find((x) => x.id === run.id);
    if (r) { r.timerStartedAt = null; r.limitMin = null; r.timeUpAt = null; }
  }
  const ch2wo = bank.chapters.find((x) => x.id === "ch2")?.workOrders.find((w) => w.tasks.length);
  if (ch2wo) { clock += 86400_000; const { run } = await srv.startWorkOrder(ch2wo.id); await partial(run.id, 2); }
  demoStudent.lastLoginAt = new Date(Math.min(clock, realNow.getTime() - 3600_000)).toISOString();

  // §17: пример для вкладки «Совпадения»: двое одногруппников без прохождений дали одинаковые неверные ответы
  // на три задания без фото (один вариант главы — один экземпляр) с разницей в пару минут → флаги same_errors, «цепочка» из 3
  const idle = students.filter((u) => !st.runs.some((r) => r.userId === u.id));
  const pair = idle.flatMap((a, i) => idle.slice(i + 1).filter((b) => b.groupId === a.groupId).map((b) => [a, b] as const))[0];
  const w12 = wos.find((w) => w.id === "wo-1.2");
  const keys = w12 ? ["t5", "t7", "t8"].map((t) => `ch1/wo-1.2/${t}`).filter((k) => w12.tasks.includes(k) && bank.tasks[k]?.engine === "choice") : [];
  if (pair && w12 && keys.length) {
    clock = realNow.getTime() - 2 * 86400_000;
    for (const u of pair) u.variants[ch.id] = 7;
    for (const u of pair) {
      st.session = u.id;
      const { run } = await srv.startWorkOrder(w12.id);
      for (const k of keys) {
        clock += 70_000;
        const b = await srv.openTask(run.id, w12.tasks.indexOf(k) + 1);
        if (!("attempt" in b)) continue;
        const key = bank.answers[k]?.[instanceOf(srv, b.attempt)] ?? {};
        const wrong = ((b.attempt.payload as { options?: { id: string }[] }).options ?? []).map((o) => o.id).filter((x) => !(key.correct ?? []).includes(x)).sort()[0];
        if (wrong) await srv.answer(b.attempt.id, { selected: [wrong] }, [{ seq: 1, kind: "select", tMs: 9000 }]);
      }
      clock -= 70_000 * keys.length - 60_000;   // второй — через минуту после первого
    }
  }

  const blocked = students[students.length - 2];
  if (blocked) blocked.blocked = true;
  // правка 30.12: пример корзины «Удалённые студенты» — один профиль удалён 3 дня назад (со всем прогрессом, можно восстановить)
  const trashed = students[students.length - 3];
  if (trashed) { trashed.deletedAt = new Date(realNow.getTime() - 3 * 86400_000).toISOString(); trashed.deletedBy = teacher.id;
    st.history.push({ userId: trashed.id, at: trashed.deletedAt, action: "student_deleted", by: teacher.id }); }
  // §14.3: расписание группы 53-55 — работы 1.5–1.8 откроются по одному в 2 дня, с завтрашнего дня в 9:00 по Москве
  const first = mskTomorrowAt(realNow, 9);
  ["wo-1.5", "wo-1.6", "wo-1.7", "wo-1.8"].filter((id) => wos.some((w) => w.id === id)).forEach((id, k) => {
    st.schedule.push({ groupId: g5355.id, teacherId: null, kind: "wo", target: id, state: "date", opensAt: addDays(first, 2 * k), closesAt: null,
      by: teacher.id, at: realNow.toISOString().replace(".000Z", "Z").replace(/\.\d+Z$/, "Z") });
  });
  // §22: пример журнала «Подозрительные входы» (в демо адреса нет — «этот браузер»; устройства — для наглядности)
  const sus = students.filter((u) => !u.blocked && !u.deletedAt);
  const ev = (minAgo: number, kind: keyof typeof SEC_TEXT, u: User | undefined, device: string, details: Record<string, unknown> = {}) => {
    st.security ??= [];
    st.security.push({ id: ++st.seq, at: new Date(realNow.getTime() - minAgo * 60_000).toISOString(), kind, text: SEC_TEXT[kind], student: null,
      ip: kind === "ip_many_logins" ? "10.20.0.17" : "10.20.0.3", device, details: { ...details, userId: u?.id ?? null } });
  };
  const a1 = sus[4], a2 = sus[9], a3 = sus[14];
  if (a1 && a2 && a3) {
    ev(3 * 1440, "login_new_place", a2, "Chrome · Android");
    ev(2 * 1440 + 30, "login_failed", a1, "Яндекс Браузер · Windows", { inARow: 1 });
    ev(2 * 1440 + 29, "login_failed", a1, "Яндекс Браузер · Windows", { inARow: 2 });
    ev(2 * 1440 + 28, "login_failed", a1, "Яндекс Браузер · Windows", { inARow: 3 });
    ev(2 * 1440 + 27, "login_after_fails", a1, "Яндекс Браузер · Windows", { fails: 3 });
    ev(1440 + 5, "ip_many_logins", undefined, "Chrome · Windows", { distinct: 6, windowMin: 10 });
    for (let k = 0; k < 5; k++) ev(95 - k, "login_failed", a3, "Firefox · Linux", { inARow: k + 1 });
    ev(90, "login_locked", a3, "Firefox · Linux", { minutes: 5 });
    ev(60, "reset_link_issued", a3, "Chrome · Windows", { ttlMin: 30, by: teacher.id });
    ev(52, "reset_link_used", a3, "Firefox · Linux");
    ev(20, "exam_code_bad", a2, "Chrome · Android");
  }
  st.session = null;
  st.seeded = true;
}

function instanceOf(srv: DemoServer, a: AttemptView): number {
  return srv.st.attempts.find((x) => x.id === a.id)?.instance ?? 0;
}

const TR: Record<string, string> = { а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "kh", ц: "ts", ч: "ch", ш: "sh", щ: "shch", ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya" };
function translitShort(s: string): string { return [...s.toLowerCase()].map((c) => TR[c] ?? c).join(""); }

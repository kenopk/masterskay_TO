// Демо-данные для кабинета преподавателя: 3 группы, ~24 вымышленных студента с историей прохождения.
// История не рисуется руками — она «проигрывается» через тот же DemoServer (те же проверки, лестница, возвраты),
// поэтому разбор попытки (экран 11) показывает настоящие клики по фото. Все люди вымышлены.
import { DemoServer, oralHistText, pwHash, SEC_TEXT } from "./mock-server.ts";
import type { Flag, Store, User } from "./mock-server.ts";
import type { DemoBank } from "./bank.ts";
import type { Action, AttemptView } from "./types.ts";
import { rng, solve } from "../core/solve.ts";
import { addDays, mskTomorrowAt } from "../core/msk.ts";

// §24: демо-пароли проходят правило паролей (на экране входа их нет — кнопки «Войти как …»)
export const DEMO_TEACHER = { login: "teacher", password: "Ksik-Master-26" };
/** §12.1: вход без группы (group оставлен для старого экрана входа и подсказки «твоя группа 53-55») */
export const DEMO_STUDENT = { group: "53-55", login: "student", password: "Ksik-Ucheba-26" };
export const SEED_PASSWORD = "Demo-Ksik-2026";
/** прежние демо-пароли (хранилища браузеров до §24): кнопка демо-входа принимает их один раз и меняет на новые */
export const LEGACY_DEMO_PASSWORDS = { teacher: "ksik-demo", student: "student" } as const;

const MEN = [["Алексеев", "Денис"], ["Васильев", "Максим"], ["Гришин", "Павел"], ["Егоров", "Никита"], ["Ильин", "Тимофей"], ["Морозов", "Илья"], ["Смирнов", "Кирилл"],
  ["Орлов", "Артём"], ["Фёдоров", "Глеб"], ["Ершов", "Роман"], ["Кузнецов", "Матвей"], ["Лебедев", "Даниил"], ["Соколов", "Иван"], ["Зайцев", "Лев"]];
const WOMEN = [["Белова", "Анна"], ["Дмитриева", "София"], ["Жукова", "Вера"], ["Ковалёва", "Екатерина"], ["Попова", "Алиса"], ["Новикова", "Мария"],
  ["Ёлкина", "Дарья"], ["Сергеева", "Полина"], ["Тихонова", "Ксения"], ["Яковлева", "Ульяна"]];
const MID_M = ["Андреевич", "Сергеевич", "Игоревич", "Олегович", "Павлович"];
const MID_W = ["Андреевна", "Сергеевна", "Игоревна", "Олеговна", "Павловна"];

/** правка 31.12: сколько ответов в каждой работе после второй (1.3 и дальше) у сильных студентов большой главы — «начата» */
const EXTRA_ANSWERS = 20;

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
  const g5355 = groups[1]!;
  const wos = ch.workOrders.filter((w) => w.tasks.length);
  // правка 30.12: глава из двух больших работ (живой банк); банки с прежними работами (wo-1.3 и т. д.) — сид как раньше
  const big = !wos.some((w) => w.id === "wo-1.3") && wos.some((w) => w.tasks.length > 120);
  // правка 30.12: в главе 1 две большие работы — примеры строятся по позиции, а не по старым id (wo-1.3 и т. п.)
  // §13.2: пример лимитов — группе 53-55 на работу «limWo» (прежде wo-1.3, теперь вторая работа) — ~30 с на задание, на аттестацию главы 1 — 20 минут
  const limWo = big ? wos[0] : wos.find((w) => w.id === "wo-1.3") ?? wos[1] ?? wos[0];
  const limMin = big && limWo ? Math.max(15, Math.ceil((limWo.tasks.length * 30) / 60) + 5) : 15;   // прежние работы — 15 минут, как было
  // правка 30.12: в большой главе лимит на 1.1 — у 54-55 (демо-студент из 53-55 закрывает 1.1, и в полосе итога не было бы «Время вышло»)
  const limGroup = big ? groups[2]! : g5355;
  if (limWo) st.limits.push({ groupId: limGroup.id, teacherId: null, kind: "wo", target: limWo.id, minutes: limMin, by: teacher.id, at: new Date(clock).toISOString() });
  if (ch.attestation?.tasks.length) st.limits.push({ groupId: g5355.id, teacherId: null, kind: "exam", target: ch.id, minutes: 20, by: teacher.id, at: new Date(clock).toISOString() });
  let examNo = 0;   // §26: порядковый номер сдавшего аттестацию (для примеров устного ответа)
  // §26: кода больше нет — на время сида аттестация открыта всем демо-группам (в конце — пример расписания)
  const seedAt = new Date(clock).toISOString().replace(/\.\d+Z$/, "Z");
  if (ch.attestation?.tasks.length) for (const g of groups) st.schedule.push({ groupId: g.id, teacherId: null, kind: "exam", target: ch.id, state: "open", opensAt: null, closesAt: null, by: teacher.id, at: seedAt });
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
  const play = async (u: User, runId: number, skill: number, pauseAfter = -1, limit = Infinity) => {
    // правка 30.12: работы по 280–340 заданий — до 2000 ответов на прохождение; limit — ответить на столько и бросить (начатая работа)
    for (let guard = 0; guard < Math.min(2000, limit); guard++) {
      if (guard === pauseAfter) clock += (limMin + 3 + Math.floor(rnd() * 10)) * 60_000;  // отвлёкся дольше лимита — работа сдана позже срока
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
    if (big) {
      // правка 30.12: две большие работы (≈280 и ≈340 заданий). Пройти всё каждым — сид в браузере идёт минутами, а хранилище
      // не влезает в localStorage. План по уровню: 1–3 — 1.1 начата (8/40/60 ответов); 4 — 1.1 и 1.2 начаты; 5 — 1.1 закрыта,
      // 1.2 начата; 6 — обе закрыты (+ аттестация). Лимит 54-55 — на 1.1, двое (i = 5, 20) сдали её позже срока.
      // хранилище демо ≈ 670 символов на ответ, квота localStorage ~5 млн: закрывают обе работы трое, 1.1 — ещё трое
      // правка 31.12: работ может быть больше двух (1.3 = wo-1.11 и дальше) — план по позициям: первые две как раньше,
      // каждая следующая у уровней 5–6 только начата (EXTRA_ANSWERS ответов); самый сильный (i = 6) закрывает все работы —
      // в кабинете есть пример «глава пройдена» (итог, ручная оценка, полная строка ведомости). Хранилище — в пределах сторожа (< 4,6 млн)
      const plan: [number, number][] = [...([[], [[0, 8]], [[0, 40]], [[0, 60]], [[0, 30], [1, 10]], [[0, Infinity], [1, 15]], [[0, Infinity], [1, Infinity]]][level] as [number, number][]),
        ...(level >= 5 ? wos.slice(2).map((_, k) => [k + 2, level === 6 && i === 6 ? Infinity : EXTRA_ANSWERS] as [number, number]) : [])];
      for (const [w, limit] of plan) {
        if (!wos[w]) continue;
        const { run } = await srv.startWorkOrder(wos[w]!.id);
        await play(u, run.id, skill, wos[w]!.id === limWo?.id && (i === 5 || i === 20) && limit === Infinity ? 4 : -1, limit);   // двое из 54-55 сдали 1.1 позже срока
        clock += 86400_000 * (0.3 + rnd());
        u.lastLoginAt = new Date(Math.min(clock, realNow.getTime() - 3600_000)).toISOString();
      }
    }
    for (let w = 0; w < (big ? 0 : nWo); w++) {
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
        // §13.2: двое из 53-55 закрыли работу с лимитом позже срока — в кабинете видно «превышено на N мин»
        await play(u, run.id, skill, wos[w]!.id === limWo?.id && (i === 4 || i === 13) ? 4 : -1);
      }
      clock += 86400_000 * (0.3 + rnd());
      u.lastLoginAt = new Date(Math.min(clock, realNow.getTime() - 3600_000)).toISOString();
    }
    // §14.2: самые сильные прошли работу заново — в карточке видны перепрохождения (и «повтор фото», где фото мало)
    if (level === 6) {
      // правка 30.12: в главе две большие работы (≈150 и ≈200 заданий) — заново только самая короткая (первый — дважды),
      // иначе хранилище демо не влезает в localStorage (тест-сторож roundc < 4,6 млн символов)
      // правка 31.12: заново — только из работ, которые этот студент закрыл (сколько бы работ ни было в главе и какой бы длины)
      const closedByMe = wos.filter((x) => st.runs.some((r) => r.userId === u.id && r.workOrderId === x.id && r.status === "closed"));
      const small = closedByMe.slice(0, 4).sort((x, y) => x.tasks.length - y.tasks.length).slice(0, big ? 1 : 2)
        .sort((x, y) => wos.indexOf(x) - wos.indexOf(y));
      for (const w of big ? (i === 6 ? small : []) : i === 6 && small[0] ? [small[0], small[0], small[0], ...small.slice(1, 2)] : small) {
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
    if ((big ? level === 6 : level >= 5) && wos.length) {   // правка 30.12: в большой главе аттестация — у закрывших обе работы
      const { exam } = await srv.attestationJoin(ch.id);
      await play(u, exam.runId, level === 6 ? 0.95 : 0.6);
      const { result } = await srv.attestationFinish(exam.id);
      // §26: устный ответ — третья оценка: часть ответила (у некоторых введённое выше лаб/аттестации — учтено меньше),
      // один «не ответил» (итог аннулирован), остальные ждут устного ответа
      // §26.4: балл 0..5. По порядку сдавших: 1-й — 5 (выше лаб — учтено меньше), 2-й — 4 (не сдал аттестацию — 2), 3-й — «не ответил»,
      // дальше: 4-й ждёт, 5-й — 3…
      const n = examNo++ % 5;
      const oral = n === 2 ? { enteredPoints: null, noAnswer: true } : n === 0 ? { enteredPoints: 5, noAnswer: false } : n === 1 ? { enteredPoints: result.passed ? 4 : 2, noAnswer: false }
        : n === 4 ? { enteredPoints: 3, noAnswer: false } : null;
      if (oral) {
        const at = new Date(Math.min(clock + 86400_000, realNow.getTime() - 3600_000)).toISOString();
        (st.orals ??= []).push({ userId: u.id, chapterId: ch.id, ...oral, comment: oral.noAnswer ? "не пришёл на устный ответ" : null, by: teacher.id, at });
        st.history.push({ userId: u.id, at, action: "oral_set", by: teacher.id, text: oralHistText(ch.no, { points: oral.enteredPoints, noAnswer: oral.noAnswer }, null) });
      }
    }
    // §25: флаги с местом (прохождение · номер задания, как у студента) — по попыткам этого студента, без rnd()
    const mine = st.attempts.filter((a) => a.userId === u.id && a.mode === "train" && a.answeredAt);
    const put = (kind: Flag["kind"], k: number, extra: Partial<Flag> = {}) => {
      const a = mine.length ? mine[(k * 7 + i * 3) % mine.length]! : null;
      const at = a ? new Date(new Date(a.shownAt).getTime() + 4000 + k * 1000).toISOString().replace(/\.\d{3}Z$/, "Z") : new Date(clock).toISOString();
      st.flags.push({ userId: u.id, kind, at, count: 1, attemptId: a?.id ?? null, runId: a?.runId ?? null, no: a ? a.itemIdx + 1 : null, ...extra });
    };
    if (i % 6 === 2) put("too_fast", 1, { count: 6 });
    if (i % 4 === 1) { put("copy", 2); put("copy", 5); put("tab_hidden", 3); }
    if (i % 5 === 3) { put("screenshot", 4, { via: "printscreen" }); put("screenshot", 9, { via: "win_shift_s" }); put("tab_hidden", 6); }
    // флаг «до 31.12» без места — в кабинете «место неизвестно»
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
  // правка 30.12: в главе 1 две работы. Демо-студент: работа 1.1 закрыта без ошибок (зачтена на 80 %, у преподавателя —
  // «Открыть снова»), работа 1.2 начата (5 ответов; нетронутые задания с фото при каждом входе получают новые фото — §14.1а).
  // В старом банке из 10 работ (мини-банк тестов) — как раньше: закрыты wo-1.1 и wo-1.2, wo-1.3 начата.
  const two = !wos.some((w) => w.id === "wo-1.3");
  const demoClosed = two ? [0] : ["wo-1.1", "wo-1.2"].map((id) => wos.findIndex((x) => x.id === id)).map((k, j) => (k >= 0 ? k : j));
  // §17: первая — без ошибок (зачтена и заперта), вторая (только в старом банке) — с ошибками (можно «Пройти заново»)
  for (const [w, skill] of [[demoClosed[0], 1], [demoClosed[1], 0.7]] as const) {
    if (w === undefined || !wos[w]) continue;
    const { run } = await srv.startWorkOrder(wos[w]!.id);
    await play(demoStudent, run.id, skill);
    clock += 86400_000 * 1.2;
  }
  const woGoing = two ? wos[1] : wos.find((w) => w.id === "wo-1.3") ?? wos[2];
  if (woGoing) {
    const { run } = await srv.startWorkOrder(woGoing.id);
    await partial(run.id, 5, 0.8);
    // §13.2: отсчёт лимита у демо-студента начнётся, когда студент сам откроет работу (таймер виден сразу)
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
  // правка 30.12: задания прежней wo-1.2 (t5, t7, t8) — по карте переноса (moved.json), где бы они ни лежали теперь
  const moved = (k: string) => ch.merge?.tasks[k] ?? k;
  const keys0 = ["t5", "t7", "t8"].map((t) => moved(`ch1/wo-1.2/${t}`));
  const w12 = wos.find((w) => keys0.some((k) => w.tasks.includes(k)));
  const plain = (k: string) => bank.tasks[k]?.engine === "choice" && !bank.tasks[k]?.mandatory && !bank.tasks[k]?.instances.some((x) => x.photo);
  if (pair && w12 && keys0.some((k) => w12.tasks.includes(k) && plain(k))) {
    clock = realNow.getTime() - 2 * 86400_000;
    for (const u of pair) u.variants[ch.id] = 7;
    // §27: у каждого своя выборка из 100 заданий — берём задания без фото, выданные обоим (сначала прежние t5, t7, t8)
    const runs: number[] = [];
    for (const u of pair) { st.session = u.id; runs.push((await srv.startWorkOrder(w12.id)).run.id); }
    const itemsOf = (id: number) => st.runs.find((r) => r.id === id)?.items.map((it) => it.taskKey) ?? [];
    const both = itemsOf(runs[0]!).filter((k) => plain(k) && itemsOf(runs[1]!).includes(k));
    const keys = [...keys0.filter((k) => both.includes(k)), ...both.filter((k) => !keys0.includes(k))].slice(0, 3);
    for (const [j, u] of pair.entries()) {
      st.session = u.id;
      const run = { id: runs[j]! };
      for (const k of keys) {
        clock += 70_000;
        const b = await srv.openTask(run.id, itemsOf(run.id).indexOf(k) + 1);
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
  // §14.3: расписание. Старый банк (10 работ): у 53-55 работы 1.5–1.8 откроются по одному в 2 дня с завтрашнего дня в 9:00 МСК.
  // Правка 30.12 (две работы): у группы 54-55 работа 1.2 откроется завтра в 9:00 МСК (демо-студент в 53-55 — ему ничего не закрыто).
  const first = mskTomorrowAt(realNow, 9);
  const schedAt = realNow.toISOString().replace(".000Z", "Z").replace(/\.\d+Z$/, "Z");
  const later = ["wo-1.5", "wo-1.6", "wo-1.7", "wo-1.8"].filter((id) => wos.some((w) => w.id === id));
  if (later.length) later.forEach((id, k) => {
    st.schedule.push({ groupId: g5355.id, teacherId: null, kind: "wo", target: id, state: "date", opensAt: addDays(first, 2 * k), closesAt: null, by: teacher.id, at: schedAt });
  });
  else if (two && wos[1]) st.schedule.push({ groupId: groups[2]!.id, teacherId: null, kind: "wo", target: wos[1].id, state: "date", opensAt: first, closesAt: null, by: teacher.id, at: schedAt });
  // §26: аттестация по расписанию: 53-55 (демо-студент) — открыта сейчас; 54-55 — завтра 15:00–16:00 МСК; 52-55 — закрыта
  if (ch.attestation?.tasks.length) {
    // 53-55 — то же правило, что во время сида (та же сессия: сдавшие не получают вторую попытку)
    st.schedule = st.schedule.filter((r) => r.kind !== "exam" || r.groupId === g5355.id);
    st.schedule.push({ groupId: groups[2]!.id, teacherId: null, kind: "exam", target: ch.id, state: "date", opensAt: mskTomorrowAt(realNow, 15), closesAt: mskTomorrowAt(realNow, 16), by: teacher.id, at: schedAt });
    st.schedule.push({ groupId: groups[0]!.id, teacherId: null, kind: "exam", target: ch.id, state: "closed", opensAt: null, closesAt: schedAt, by: teacher.id, at: schedAt });
  }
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
    ev(18, "captcha_shown", undefined, "Firefox · Linux", { reason: "user_streak", purpose: "login" });
  }
  st.session = null;
  st.seeded = true;
}

function instanceOf(srv: DemoServer, a: AttemptView): number {
  return srv.st.attempts.find((x) => x.id === a.id)?.instance ?? 0;
}

const TR: Record<string, string> = { а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "kh", ц: "ts", ч: "ch", ш: "sh", щ: "shch", ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya" };
function translitShort(s: string): string { return [...s.toLowerCase()].map((c) => TR[c] ?? c).join(""); }

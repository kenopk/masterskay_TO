// MockApi — «сервер в браузере» для демо на GitHub Pages (CONTRACT.md §3).
// Тот же интерфейс Api и тот же JSON, что у сервера. Логика — DemoServer (mock-server.ts), данные — localStorage
// (ключ ksik-demo-v1), банк — content/bank.demo.json (С ОТВЕТАМИ: демо, не аттестация).
import { ApiError } from "./types.ts";
import type { Action, Api, BehaviorEvent, CaptchaProof, Challenge, Grade, Me, RegisterBody, Response, ScheduleChange, Scope, StudentPatch } from "./types.ts";
import { DemoCaptcha } from "./mock-captcha.ts";
import type { DemoBank } from "./bank.ts";
import { DemoServer, applyMerges, checkNewPassword, compactStore, emptyStore, expandStore, migrateOralPoints, pwCheck, pwHash, reconcileRuns } from "./mock-server.ts";
import type { Store } from "./mock-server.ts";
import { seedDemo, DEMO_STUDENT, DEMO_TEACHER, LEGACY_DEMO_PASSWORDS } from "./mock-seed.ts";
import { ensureCommonPasswords, setCommonPasswords } from "../core/policy.ts";
import { toCsv } from "../core/csv.ts";
import { renderParts, toXlsx } from "../core/xlsx.ts";
const XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export { DEMO_SALT } from "./mock-server.ts";
export { DEMO_TEACHER, DEMO_STUDENT, SEED_PASSWORD } from "./mock-seed.ts";
export const STORE_KEY = "ksik-demo-v1";
/** версия формата Store: другая — демо-данные пересоздаются (v3 — §12: логин без группы, пароль от преподавателя, оценки; v4 — §13: черновики, лимиты времени;
 *  v5 — §14: виденные фото, «Пройти заново», расписание) */
export const STORE_VERSION = 5;

/** Хранилище: в браузере localStorage, в тестах Node — память. */
export interface KV { getItem(k: string): string | null; setItem(k: string, v: string): void; removeItem?(k: string): void }
export class MemoryKV implements KV {
  private m = new Map<string, string>();
  getItem(k: string) { return this.m.get(k) ?? null; }
  setItem(k: string, v: string) { this.m.set(k, v); }
  removeItem(k: string) { this.m.delete(k); }
}

export class MockApi implements Api {
  readonly mode = "demo" as const;
  private bankP: Promise<DemoBank>;
  private kv: KV;
  private now: () => Date;
  private seed: boolean;
  private chain: Promise<unknown> = Promise.resolve();
  /** §26 капча (демо): вызовы в памяти вкладки; в Node (тесты) по умолчанию выключена — включить opts.captcha */
  readonly captcha: DemoCaptcha | null;

  constructor(opts: { bankUrl?: string; bank?: DemoBank; kv?: KV; now?: () => Date; seed?: boolean; commonPasswords?: string | string[];
    captcha?: boolean; powBits?: number } = {}) {
    if (opts.commonPasswords) setCommonPasswords(opts.commonPasswords);
    this.captcha = (opts.captcha ?? typeof location !== "undefined") ? new DemoCaptcha(opts.powBits ?? 15) : null;
    this.kv = opts.kv ?? globalThis.localStorage;
    this.now = opts.now ?? (() => new Date());
    this.seed = opts.seed ?? true;
    this.bankP = opts.bank
      ? Promise.resolve(opts.bank)
      : fetch(opts.bankUrl ?? "content/bank.demo.json").then((r) => {
          if (!r.ok) throw new ApiError(500, "internal", "Демо: не загрузился банк заданий");
          return r.json() as Promise<DemoBank>;
        });
  }

  private load(): Store | null {
    try {
      const s = JSON.parse(this.kv.getItem(STORE_KEY) ?? "null") as Store | null;
      if (s && s.v === STORE_VERSION) return expandStore(s);
    } catch { /* повреждённое хранилище — начинаем заново */ }
    return null;
  }

  /** Все вызовы — по очереди (как запросы к одному серверу), состояние сохраняется после каждого. */
  private exec<T>(fn: (srv: DemoServer) => T | Promise<T>): Promise<T> {
    const run = async () => {
      const bank = await this.bankP;
      if (typeof location !== "undefined") await ensureCommonPasswords();   // §24: список распространённых паролей
      let st = this.load();
      if (!st) {
        st = emptyStore();
        // §27: в новом хранилище переносить нечего — слияния текущего банка считаем применёнными (иначе выданные
        // по 100 заданий прохождения сида выглядели бы «прохождениями прежнего банка» и уходили бы в архив)
        st.merges = bank.chapters.flatMap((c) => (c.merge ? [c.merge.id] : []));
        if (this.seed) await seedDemo(st, bank, this.now());
        else st.seeded = true;
      }
      applyMerges(st, bank, this.now());   // правка 30.12 (§23.1): работы главы слиты — прежние прохождения в архив, вход не ломается
      reconcileRuns(st, bank, this.now()); // §24: ссылки на исчезнувшие задания — по карте переноса или тихо в архив
      migrateOralPoints(st, bank);         // §26.4: устные оценки 0..100 % → балл 0..5 по порогам (как миграция v10 сервера)
      const srv = new DemoServer(st, bank, this.now);
      try {
        return await fn(srv);
      } finally {
        try { this.kv.setItem(STORE_KEY, JSON.stringify(compactStore(st))); }
        catch { /* квота localStorage — демо продолжит работать до перезагрузки */ }
      }
    };
    const p = this.chain.then(run, run);
    this.chain = p.catch(() => undefined);
    return p;
  }

  /** Банк демо (для экрана «Источники фото»). */
  bank(): Promise<DemoBank> { return this.bankP; }

  /** «Сбросить демо»: стереть прогресс этого браузера, демо-группы сгенерируются заново. */
  async resetDemo(): Promise<void> {
    await this.chain.catch(() => undefined);
    if (this.kv.removeItem) this.kv.removeItem(STORE_KEY);
    else this.kv.setItem(STORE_KEY, "null");
  }

  // 4.1
  login(login: string, password: string, proof?: CaptchaProof): Promise<{ user: Me }>;
  login(group: string | null, login: string, password: string): Promise<{ user: Me }>;
  login(a: string | null, b: string, c?: string | CaptchaProof) {
    const [login, password, proof] = c === undefined || typeof c === "object" ? [a ?? "", b, c] : [b, c, undefined]; // §12.1: группа больше не нужна
    return this.exec(async (s) => {
      if (this.captcha) await this.captcha.verify(s, proof, "login", login);   // §26: как на сервере
      return s.login(login, password);
    });
  }
  authChallenge(purpose: "login" | "register", login?: string): Promise<{ challenge: Challenge }> {
    return this.exec((s) => ({ challenge: (this.captcha ?? new DemoCaptcha(0)).challenge(s, purpose, login) }));
  }
  demoLogin(role: "student" | "teacher") {
    const d = role === "teacher" ? DEMO_TEACHER : DEMO_STUDENT;
    // §24: в хранилище до смены демо-паролей — прежний пароль принимается один раз и заменяется новым (без промаха входа)
    return this.exec(async (s) => {
      const u = s.st.users.find((x) => x.login === d.login);
      if (u?.pw && !(await pwCheck(d.password, u.pw)) && (await pwCheck(LEGACY_DEMO_PASSWORDS[role], u.pw))) u.pw = await pwHash(d.password);
      return s.login(d.login, d.password);
    });
  }
  register(body: RegisterBody) {
    return this.exec(async (s) => {
      if (this.captcha) await this.captcha.verify(s, body.proof, "register");
      return s.register(body);
    });
  }
  logout() { return this.exec((s) => { s.st.session = null; return { ok: true as const }; }); }
  me() { return this.exec((s) => { try { return { user: s.me(s.sessionUser()) }; } catch { return null; } }); }
  changePassword(_old: string, newPassword: string) {
    return this.exec(async (s) => {
      const u = s.sessionUser();
      checkNewPassword(newPassword, "newPassword", u.login, [u.name.last, u.name.first, u.name.middle]);   // §24
      if (u.pw !== null && !(await pwCheck(_old, u.pw))) throw new ApiError(401, "bad_credentials", "Старый пароль неверный");
      u.pw = await pwHash(newPassword); u.mustChange = false;
      u.teacherPwAt = null; u.teacherPwBy = null; // §12.2/§22: только хеш; отметка «задал преподаватель» снимается
      s.st.resets = (s.st.resets ?? []).filter((r) => r.userId !== u.id);
      s.history(u.id, "change_password", u.id);
      return { ok: true as const };
    });
  }
  // §12
  myProfile() { return this.exec((s) => s.myProfile()); }
  lectures() { return this.exec((s) => s.lectures()); }
  lecture(id: string) { return this.exec((s) => s.lecture(id)); }
  // 4.2
  chapters() { return this.exec((s) => s.chapters()); }
  chapter(id: string) { return this.exec((s) => s.chapter(id)); }
  startWorkOrder(woId: string) { return this.exec((s) => s.startWorkOrder(woId)); }
  retakeWorkOrder(woId: string) { return this.exec((s) => s.retakeWorkOrder(woId)); }
  startEndless(chapterId: string) { return this.exec((s) => s.startEndless(chapterId)); }
  run(runId: number) { return this.exec((s) => s.run(runId)); }
  next(runId: number) { return this.exec((s) => s.next(runId)); }
  openTask(runId: number, no: number) { return this.exec((s) => s.openTask(runId, no)); }
  saveDraft(attemptId: number, response: Response | null) { return this.exec((s) => s.saveDraft(attemptId, response as Record<string, any> | null)); }
  answer(attemptId: number, response: Response, actions: Action[]) { return this.exec((s) => s.answer(attemptId, response as Record<string, any>, actions)); }
  inspect(attemptId: number, pointId: string) { return this.exec((s) => s.inspect(attemptId, pointId)); }
  locate(attemptId: number, x: number, y: number) { return this.exec((s) => s.locate(attemptId, x, y)); }
  events(runId: number, events: BehaviorEvent[]) { return this.exec((s) => s.events(runId, events)); }
  // 4.3
  attestationJoin(chapterId: string) { return this.exec((s) => s.attestationJoin(chapterId)); }
  attestationFinish(id: number) { return this.exec((s) => s.attestationFinish(id)); }
  attestation(id: number) { return this.exec((s) => s.attestation(id)); }
  act(id: number) { return this.exec((s) => s.act(id)); }
  // 4.4
  tGroups() { return this.exec((s) => s.tGroups()); }
  tGroupTable(g: number | "all", sc: Scope | string) { return this.exec((s) => s.tGroupTable(g, sc)); }
  tOutline() { return this.exec((s) => s.tOutline()); }
  tStudent(u: number, sc: Scope | string) { return this.exec((s) => s.tStudent(u, sc)); }
  tAttempt(a: number) { return this.exec((s) => s.tAttempt(a)); }
  tFrequentErrors(g: number | "all", sc: Scope | string) { return this.exec((s) => s.tFrequentErrors(g, sc)); }
  tExportUrl(_g: number | "all", _sc: Scope | string, _kind: "grades" | "attempts" | "xlsx", _ids?: number[]) { return ""; }
  /** Демо: CSV собирается в браузере (у сервера — ссылка tExportUrl). */
  tExportFile(g: number | "all", sc: Scope | string, kind: "grades" | "attempts" | "xlsx", ids?: number[]) {
    // раунд C: ведомость Excel собирается в браузере тем же алгоритмом, что на сервере (core/xlsx.ts ↔ server/journal.py)
    if (kind === "xlsx") return this.exec(async (s) => new Blob([toXlsx(renderParts(await s.exportJournal(g, ids))) as BlobPart], { type: XLSX_MIME }));
    return this.exec(async (s) => new Blob([toCsv(await s.exportRows(g, sc, kind, ids))], { type: "text/csv;charset=utf-8" }));
  }
  tResetPassword(u: number) { return this.exec((s) => s.tResetPassword(u)); }
  tResetLink(u: number) { return this.exec((s) => s.tResetLink(u)); }
  tSecurityLog(group: number | "all", days?: number) { return this.exec((s) => s.tSecurityLog(group, days)); }
  resetInfo(token: string) { return this.exec((s) => s.resetInfo(token)); }
  resetPassword(token: string, newPassword: string) { return this.exec((s) => s.resetPassword(token, newPassword)); }
  tActCheck(code: string) { return this.exec((s) => s.tActCheck(code)); }
  tSetOral(u: number, chapterId: string, body: { points: number | null; noAnswer?: boolean; comment?: string }) { return this.exec((s) => s.tSetOral(u, chapterId, body)); }
  tResetRun(runId: number) { return this.exec((s) => s.tResetRun(runId)); }
  tReopen(woId: string, target: ({ ids: number[] } | { groupId: number }) & { reason?: string }) { return this.exec((s) => s.tReopen(woId, target)); }
  tReopenLog(group: number | "all", chapterId: string) { return this.exec((s) => s.tReopenLog(group, chapterId)); }
  tCoincidences(group: number | "all", chapterId: string) { return this.exec((s) => s.tCoincidences(group, chapterId)); }
  tSetVariant(u: number, chapterId: string, variant: number) { return this.exec((s) => s.tSetVariant(u, chapterId, variant)); }
  tAddStudents(g: number, students: { last: string; first: string; middle?: string }[]) { return this.exec((s) => s.tAddStudents(g, students)); }
  tUpdateStudent(u: number, patch: StudentPatch) { return this.exec((s) => s.tUpdateStudent(u, patch)); }
  tSetPassword(u: number, password: string) { return this.exec((s) => s.tSetPassword(u, password)); }
  tStudentProfile(u: number) { return this.exec((s) => s.tStudentProfile(u)); }
  tTimeLimits(group: number | "all", chapterId: string) { return this.exec((s) => s.tTimeLimits(group, chapterId)); }
  tSetTimeLimits(group: number | "all", chapterId: string, limits: { kind: "wo" | "exam"; target: string; minutes: number | null }[]) { return this.exec((s) => s.tSetTimeLimits(group, chapterId, limits)); }
  tSchedule(group: number | "all", chapterId: string) { return this.exec((s) => s.tSchedule(group, chapterId)); }
  tSetSchedule(group: number | "all", chapterId: string, rows: ScheduleChange[], retakes?: number | null) { return this.exec((s) => s.tSetSchedule(group, chapterId, rows, retakes)); }
  tSetGrade(u: number, chapterId: string, grade: Grade | null, comment?: string) { return this.exec((s) => s.tSetGrade(u, chapterId, grade, comment)); }
  tDeleteStudents(ids: number[]) { return this.exec((s) => s.tDeleteStudents(ids)); }
  tDeletedStudents(group: number | "all") { return this.exec((s) => s.tDeletedStudents(group)); }
  tRestoreStudents(ids: number[]) { return this.exec((s) => s.tRestoreStudents(ids)); }
  tPurgeStudents(ids: number[], confirm: string) { return this.exec((s) => s.tPurgeStudents(ids, confirm)); }
  tBlockStudents(ids: number[], blocked: boolean) { return this.exec((s) => s.tBlockStudents(ids, blocked)); }
  tCreateGroup(name: string) { return this.exec((s) => s.tCreateGroup(name)); }
}

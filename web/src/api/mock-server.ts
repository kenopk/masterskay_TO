// DemoServer — «сервер в браузере» для демо (CONTRACT.md §3, §4, §6, §7, §11).
// Повторяет логику сервера: варианты от seed, лестница ТАКТ, очередь возвратов другим вариантом,
// тренировка (endless), аттестация, акт, кабинет преподавателя. Работает над объектом Store в памяти;
// MockApi загружает/сохраняет его в localStorage. Время — через now() (для демо-данных и тестов).
import { ApiError } from "./types.ts";
import type {
  Act, Action, AnswerResult, AttemptDetail, AttemptRow, AttemptView, Cell, ChapterCard, ChapterDetail, ExamAccepted,
  BehaviorEvent, ExamAttemptState, ExamResult, Fact, FlagCounts, FlagPlace, FlagRow, FrequentError, ShotVia, Grade, GradeRules, GroupTable, Lecture, LectureChapter, LectureRef, Me, Mode,
  Name, Outline, RunDone, RunState, Scope, ScopeLevel, Slot, SolvedSlot, StudentAccount, StudentPatch, StudentProfile, ChapterProfile, StudentRef,
  TaskBundle, TaskStat, TimeLimits, Timer, WorkOrderCard, WorkOrderProfile, WorkTime,
  Access, PhotoStats, PhotoView, Retake, Schedule, ScheduleChange, ScheduleRule, WoLock, ReopenRow, Coincidence, CoincidencePair,
  MandatorySummary, DeletedStudent, DeletedStudents,
  ResetLink as ResetLinkT, SecurityEvent, SecurityEventKind, SecurityLog,
} from "./types.ts";
import { toScope } from "./types.ts";
import { FLAG_VIEW_ORDER, placeLabel, whereLabel } from "../core/flags.ts";
import type { JournalFlag } from "../core/flags.ts";
import type { BankChapter, BankInstance, BankTask, BankWorkOrder, DemoBank } from "./bank.ts";
import { errorLabel, locateTask } from "./bank.ts";
import { check, locate, zoneAt } from "../core/check.ts";
import type { PhotoCtx, PinoutDetail, Zone } from "../core/check.ts";
import { H, pickReturn, studentVariant } from "../core/variants.ts";
import { hexBinText, taktText } from "../core/takt.ts";
import { answerSig, shufflePayload } from "../core/shuffle.ts";
import { loadMap, resolveMap, withGrading, NO_ORAL } from "../core/xlsx.ts";
import type { JInfo, JOral, JournalMap, JournalModel, JStudent } from "../core/xlsx.ts";
import { capHint, finalOf, labPct, loadGrading, oralText, pctToPoints, totalText } from "../core/grading.ts";
import type { ChapterFinal } from "./types.ts";
import { ENGINES12, answerText12, feedback12, okInfo12 } from "../core/check12.ts";   // раунд B 30.12 (§20)
import type { Result12 } from "../core/check12.ts";
import { isGroup } from "../core/group.ts";
import { actCanon, actCode } from "../core/actcode.ts";
import { choosePhoto } from "../core/photos.ts";
import { isInteractive, mixOrder, offBuckets, pickTasks, type BucketInfo } from "../core/pick.ts";
import { fmtMskAt } from "../core/msk.ts";
import { nameProblem, normalizeName, passwordMessage, passwordProblems, tempPassword as policyTempPassword } from "../core/policy.ts";   // §24

export const DEMO_SALT = "demo";
export const DEMO_ACT_KEY = "demo";
export const DEFAULT_TOL = 0.006;

export type User = {
  id: number; login: string; role: Me["role"]; name: Name; groupId: number | null;
  pw: string | null; // §22: pbkdf2$итерации$соль$хеш (старые хранилища — SHA-256 hex); null — встроенная демо-учётка, любой пароль
  blocked: boolean; createdAt: string; lastLoginAt: string | null; failed: number; lockedUntil: string | null;
  variants: Record<string, number>; mustChange: boolean;
  /** §12.2/§22: пароль задал преподаватель (кто и когда; самого пароля нет — только хеш в pw), пока студент не сменит его сам */
  teacherPwAt: string | null; teacherPwBy: number | null;
  /** §22: неверных паролей подряд до успешного входа (событие «вход после нескольких неверных паролей») */
  failStreak?: number;
  /** правка 30.12: в корзине «Удалённые студенты» (как user.deleted_at / deleted_by сервера) */
  deletedAt?: string | null; deletedBy?: number | null;
};
export type Group = { id: number; name: string; specialty: string };
export type Item = { taskKey: string; variant: number; shown: number[]; fails: number; solved: boolean; firstTry: boolean | null; returns: number; result?: string };
export type Run = {
  id: number; userId: number; mode: Mode; chapterId: string; workOrderId: string | null; status: "in_progress" | "closed";
  items: Item[]; queue: number[]; current: number | null; startedAt: string; closedAt: string | null; archived: boolean; round: number;
  examAttemptId?: number;
  /** §13.2: отсчёт с первого открытия под лимитом; лимит обновляется, пока run открыт; когда время вышло */
  timerStartedAt?: string | null; limitMin?: number | null; timeUpAt?: string | null;
  /** §14.2: номер прохождения работы (1 — первое, 2.. — «Пройти заново») */
  pass?: number;
};
export type Attempt = {
  id: number; runId: number; userId: number; itemIdx: number; taskKey: string; instance: number; variant: number;
  isReturn: boolean; attemptNo: number; hintLevel: 0 | 1 | 2 | 3; shownAt: string; answeredAt: string | null;
  response: Record<string, any> | null; result: AnswerResult["result"] | null; errorCode: string | null; score: number;
  actions: Action[]; inspected: string[]; stored: AnswerResult | ExamAccepted | null; mode: Mode;
  /** §13.1: черновик ответа до проверки (работа) / до сдачи (аттестация); §13.2: ответ после срока */
  draft?: Record<string, any> | null; late?: boolean;
  /** §14.1: выдано уже виденное фото (невиденных в пуле не осталось) */
  photoRepeat?: boolean;
  /** §17: подпись неверного ответа (совпадения одногруппников) */
  sig?: string | null;
};
export type ExamCode = { id: number; code: string; groupId: number | null; chapterId: string; closesAt: string; maxAttempts: number; minutes: number };
export type ExamAttempt = {
  id: number; userId: number; runId: number; chapterId: string; examId: number; startedAt: string; closesAt: string;
  finishedAt: string | null; result: ExamResult | null; oralOk: boolean | null; oralComment: string | null; actId: number | null;
  autoFinished?: boolean;
  /** §26: сессия аттестации (начало окна расписания); одна попытка на сессию */
  windowAt?: string;
};
/** §26: устный ответ по главе (как таблица oral_grade сервера) */
export type OralRow = { userId: number; chapterId: string; enteredPoints: number | null; noAnswer: boolean; comment: string | null; by: number; at: string;
  /** до 31.12.2026 (вечер) — проценты 0..100; migrateOralPoints переводит в балл по порогам и оставляет прежний % здесь */ legacyPct?: number | null;
  /** (старый формат хранилища) */ enteredPct?: number | null };
/** §13.2: лимит времени (как таблица time_limit сервера): groupId или (groupId null + teacherId) — «для всех моих групп». */
export type LimitRow = { groupId: number | null; teacherId: number | null; kind: "wo" | "exam"; target: string; minutes: number; by: number; at: string };
export type ActRow = { id: number; examAttemptId: number; code: string; date: string };
/** §14.1: какие фото студент уже видел (как таблица photo_seen сервера). */
export type SeenRow = { userId: number; photoId: string; firstAt: string; lastAt: string; times: number };
/** §14.3: правило расписания (как таблица schedule сервера); §14.2: «Пройти заново» — сколько раз (retake_limit). */
export type ScheduleRow = { groupId: number | null; teacherId: number | null; kind: "wo" | "exam"; target: string; state: ScheduleRule["state"];
  opensAt: string | null; closesAt: string | null; by: number; at: string };
export type RetakeRow = { groupId: number | null; teacherId: number | null; value: number; by: number; at: string };
/** §17: «Открыть снова» (как таблица wo_reopen сервера) */
export type ReopenStore = { userId: number; woId: string; teacherId: number; at: string; scorePct: number | null; lastRunId: number; reason?: string | null };
/** = server/locks.py (LOCKS.pct, LOCKS.windowMin); объект — чтобы тесты механики «Пройти заново» могли отключить закрытие */
export const LOCKS = { pct: 80, windowMin: 10, chainMin: 3 };
/** = server/config.py RETAKES_DEFAULT / RETAKES_MAX */
export const RETAKES_DEFAULT = 3;
export const RETAKES_MAX = 10;
const isoS = (d: Date) => d.toISOString().replace(".000Z", "Z");
export type Flag = { userId: number; kind: FlagRow["kind"]; at: string; count: number; attemptId: number | null;
  /** §17 same_errors: с кем совпало */
  with?: number[];
  /** §25: место — прохождение и номер задания, как видел студент (нет у флагов до 31.12 — «место неизвестно»); признак скриншота */
  runId?: number | null; no?: number | null; via?: ShotVia };
/** §25: = server/flags.py (лимиты событий поведения) */
export const FLAG_LIMITS = { perRun: 3000, perUserWindow: 300, windowMin: 10, shotDedupMs: 2000 };
const SHOT_VIA: ShotVia[] = ["printscreen", "win_shift_s", "mac_shift_3", "mac_shift_4", "mac_shift_5", "meta_shift_blur"];
const CLIENT_KINDS = ["tab_hidden", "tab_visible", "copy", "paste", "screenshot"];
export type GradeOverride = { userId: number; chapterId: string; grade: Grade; comment: string | null; by: number; at: string };
export type HistoryRow = { userId: number; at: string; action: string; by: number; fields?: string[]; /** правка 30.12: готовый текст (wo_merge) */ text?: string };
export type Store = {
  v: 5; seq: number; session: number | null; seeded: boolean;
  users: User[]; groups: Group[]; runs: Run[]; attempts: Attempt[]; codes: ExamCode[];
  examAttempts: ExamAttempt[]; acts: ActRow[]; flags: Flag[]; audit: { at: string; who: number; what: string; n: number }[];
  /** §12: ручные оценки главы и история карточки студента (как audit_log сервера по user:{id}) */
  grades: GradeOverride[]; history: HistoryRow[];
  /** §13.2 */
  limits: LimitRow[];
  /** §14 */
  photoSeen: SeenRow[]; schedule: ScheduleRow[]; retakes: RetakeRow[];
  /** §17 (необязательно: старые хранилища браузера без поля) */
  reopens?: ReopenStore[];
  /** §22: одноразовые ссылки сброса (только SHA-256 токена) и журнал подозрительных входов */
  resets?: ResetRow[]; security?: SecurityEvent[];
  /** правка 30.12 (§23.1): применённые слияния работ (chapter.merge.id), как setting merge:<id> сервера */
  merges?: string[];
  /** §26: устные ответы (третья оценка) */
  orals?: OralRow[];
};
export type ResetRow = { sha: string; userId: number; by: number; createdAt: string; expiresAt: string; usedAt: string | null };

/** Превышение в минутах (вверх), как timing.over_min сервера. */
export function overMin(end: Date, dl: Date): number {
  return end <= dl ? 0 : Math.ceil((end.getTime() - dl.getTime()) / 60_000);
}

// ---------- раунд B 30.12: компактное хранение демо в localStorage ----------
// Работы 1.1 и 1.2 выросли (94 и 128 заданий): хранилище демо-группы перевалило за 6,6 млн символов и не сохранялось
// (квота localStorage) — тогда каждый запрос заново строил демо-группы и вход «висел». При сохранении убираем поля
// со значением по умолчанию у попыток и пунктов прохождения, а у попыток закрытых/сброшенных прохождений храним из
// сохранённого результата только итог и текст отклика (разметка зон нужна лишь в открытом прохождении). При чтении — обратно.
const ATT_DEF: Record<string, unknown> = { photoRepeat: false, isReturn: false, response: null, result: null, errorCode: null, score: 0,
  actions: [], inspected: [], stored: null, draft: null, answeredAt: null, hintLevel: 0, attemptNo: 1, mode: "train" };
const ITEM_DEF: Record<string, unknown> = { shown: [], fails: 0, solved: false, firstTry: null, returns: 0 };
const isDef = (v: unknown, d: unknown) => v === d || (Array.isArray(v) && Array.isArray(d) && v.length === 0 && d.length === 0);
function strip<T extends object>(o: T, d: Record<string, unknown>): Partial<T> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(o)) if (!(k in d && isDef(v, d[k]))) out[k] = v;
  return out as Partial<T>;
}
function fill<T>(o: Record<string, unknown>, d: Record<string, unknown>): T {
  for (const [k, v] of Object.entries(d)) if (!(k in o)) o[k] = Array.isArray(v) ? [] : v;
  return o as T;
}
/** Хранилище → объект для JSON (меньше), не меняя st. */
export function compactStore(st: Store): unknown {
  const done = new Set(st.runs.filter((r) => r.status === "closed" || r.archived).map((r) => r.id));
  return { ...st,
    runs: st.runs.map((r) => ({ ...r, items: r.items.map((i) => strip(i, ITEM_DEF)) })),
    attempts: st.attempts.map((a) => {
      const c = strip(a, ATT_DEF) as Record<string, unknown>;
      const sr = a.stored as { result?: string; feedback?: { level?: number; text?: string } } | null;
      if (sr && done.has(a.runId) && a.mode !== "exam" && "result" in sr) c.stored = { result: sr.result, feedback: { level: sr.feedback?.level ?? 0, text: sr.feedback?.text ?? "" }, z: 1 };
      return c;
    }) };
}
/** Обратное к compactStore (на месте). */
export function expandStore(st: Store): Store {
  // §22: старые хранилища — открытый пароль от преподавателя стираем (остаётся только хеш и отметка «кто задал»)
  for (const u of st.users ?? []) delete (u as { teacherPw?: unknown }).teacherPw;
  st.resets ??= []; st.security ??= [];
  for (const r of st.runs ?? []) r.items = r.items.map((i) => fill<Item>(i as unknown as Record<string, unknown>, ITEM_DEF));
  st.attempts = (st.attempts ?? []).map((a) => {
    const x = fill<Attempt>(a as unknown as Record<string, unknown>, ATT_DEF);
    const sr = x.stored as Record<string, unknown> | null;
    if (sr && sr.z === 1) { delete sr.z; Object.assign(sr, { score: x.score, errorCode: x.errorCode, retry: null, requeued: false }); }
    return x;
  });
  return st;
}

export function emptyStore(): Store {
  return { v: 5, seq: 100, session: null, seeded: false, users: [], groups: [], runs: [], attempts: [], codes: [], examAttempts: [], acts: [], flags: [], audit: [],
    grades: [], history: [], limits: [], photoSeen: [], schedule: [], retakes: [], resets: [], security: [] };
}

/** Правка 30.12 (§23.1, зеркало server/merge.py): работы главы слиты — один раз на merge.id прохождения затронутых работ,
 *  начатые на прежнем банке, уходят в архив (ничего не удаляется), в историю карточки — что было закрыто и зачтено.
 *  «Прежний банк» в демо = прохождение работы, которой нет в банке, или с другим набором заданий. Возвращает число прохождений в архив. */
export function applyMerges(st: Store, bank: DemoBank, now: Date = new Date()): number {
  let moved = 0;
  st.merges ??= [];
  for (const ch of bank.chapters) {
    const m = ch.merge;
    if (!m || st.merges.includes(m.id)) continue;
    const targets = new Map(ch.workOrders.map((w) => [w.id, new Set(w.tasks)]));
    const affected = new Set([...Object.keys(m.workOrders), ...Object.values(m.workOrders)]);
    const stale = (r: Run) => {
      const cur = targets.get(r.workOrderId!);
      if (!cur) return true;
      const keys = new Set(r.items.map((i) => i.taskKey));
      return keys.size !== cur.size || [...keys].some((k) => !cur.has(k));
    };
    const runs = st.runs.filter((r) => r.mode === "train" && !r.archived && r.workOrderId && affected.has(r.workOrderId) && stale(r));
    const byUser = new Map<number, Map<string, Run[]>>();
    for (const r of runs.sort((a, z) => a.id - z.id)) {
      const u = byUser.get(r.userId) ?? new Map<string, Run[]>();
      u.set(r.workOrderId!, [...(u.get(r.workOrderId!) ?? []), r]);
      byUser.set(r.userId, u);
    }
    for (const [userId, perWo] of byUser) {
      const works: MergeWork[] = [];
      for (const [wo, rs] of perWo) {
        const closed = rs.filter((r) => r.status === "closed");
        const pct = (r: Run) => (r.items.length ? (100 * r.items.filter((i) => i.solved && i.firstTry === true).length) / r.items.length : 0);
        const reopen = Math.max(0, ...(st.reopens ?? []).filter((x) => x.userId === userId && x.woId === wo).map((x) => x.lastRunId));
        works.push({ workOrder: wo, no: m.old?.[wo]?.no ?? null, title: m.old?.[wo]?.title ?? null, to: m.workOrders[wo] ?? wo, status: closed.length ? "closed" : "in_progress",
          closedAt: closed[0]?.closedAt ?? null, firstTryPct: closed.length ? Math.round(pct(closed[0]!)) : null,
          locked: closed.some((r) => r.id > reopen && pct(r) >= LOCKS.pct), runs: rs.map((r) => r.id),
          answers: st.attempts.filter((a) => rs.some((r) => r.id === a.runId) && a.answeredAt).length });
      }
      st.history.push({ userId, at: now.toISOString(), action: "wo_merge", by: 0, text: mergeText(works) });
    }
    for (const r of runs) r.archived = true;
    moved += runs.length;
    st.merges.push(m.id);
    st.audit.push({ at: now.toISOString(), who: 0, what: `merge_apply ${m.id}`, n: runs.length });
  }
  return moved;
}
/** §24: текст для человека, когда задания прохождения исчезли из банка (внутренние id — только в console). */
export const TASK_GONE_TEXT = "Задание обновилось — начнём эту работу заново";

/** §24 (ошибка «Нет задания ch1/wo-1.1/t1» на живом сайте): в localStorage прогресс прежнего банка, а задания в банке
 *  уже нет. Вызывается при каждой загрузке хранилища (после applyMerges). Задание «на месте», если ключ есть в банке или
 *  переносится картой merge.tasks и все выданные экземпляры (номера фото) в нём существуют. Иначе:
 *  работа и тренировка — прохождение тихо в архив (ничего не удаляется; работа начнётся заново, в историю карточки —
 *  строка), аттестация в процессе — исчезнувшие задания убираются из прохождения (попытки по ним отвязываются).
 *  Ключи не переписываются: перенесённые задания находит DemoServer.task() по карте. Возвращает число исправленных. */
export function reconcileRuns(st: Store, bank: DemoBank, now: Date = new Date()): number {
  const resolve = (k: string): BankTask | null => {
    const t = bank.tasks[k];
    if (t) return t;
    for (const ch of bank.chapters) { const m = ch.merge?.tasks[k]; if (m && bank.tasks[m]) return bank.tasks[m]!; }
    return null;
  };
  const byRun = new Map<number, Attempt[]>();
  for (const a of st.attempts) { const l = byRun.get(a.runId); if (l) l.push(a); else byRun.set(a.runId, [a]); }
  let fixed = 0;
  for (const r of st.runs) {
    if (r.archived || (r.mode === "exam" && r.status === "closed")) continue;
    const atts = byRun.get(r.id) ?? [];
    const woGone = r.mode === "train" && !!r.workOrderId && !bank.chapters.some((c) => c.workOrders.some((w) => w.id === r.workOrderId));
    const ok = r.items.map((it, i) => {
      if (woGone) return false;   // работы больше нет в банке (её задания перенесены) — прохождение прежней структуры
      const t = resolve(it.taskKey);
      if (!t) return false;
      const n = t.instances.length;
      return it.shown.every((x) => x < n) && atts.every((a) => a.itemIdx !== i || (a.instance < n && a.taskKey === it.taskKey));
    });
    if (ok.every(Boolean)) continue;
    const gone = r.items.filter((_, i) => !ok[i]).map((it) => it.taskKey);
    if (typeof console !== "undefined") console.warn("[ksik] прохождение", r.id, "— нет заданий в банке:", gone.join(", "));
    fixed++;
    if (r.mode === "exam") {
      const map = new Map<number, number>();
      r.items = r.items.filter((_, i) => { if (ok[i]) map.set(i, map.size); return ok[i]; });
      r.queue = r.queue.filter((i) => map.has(i)).map((i) => map.get(i)!);
      for (const a of atts) {
        if (map.has(a.itemIdx)) a.itemIdx = map.get(a.itemIdx)!;
        else { a.runId = -r.id; if (r.current === a.id) r.current = null; }   // отвязана, не удалена
      }
      st.audit.push({ at: now.toISOString(), who: 0, what: `task_gone exam run ${r.id}`, n: gone.length });
      continue;
    }
    r.archived = true;
    if (r.mode === "train" && r.workOrderId) {
      const w = bank.chapters.flatMap((c) => c.workOrders).find((x) => x.id === r.workOrderId);
      st.history.push({ userId: r.userId, at: now.toISOString(), action: "task_gone", by: 0,
        text: `Задания работы ${w?.no ?? ""} обновились — прежнее прохождение в архиве, работа начнётся заново`.replace("работы  ", "работы ") });
    }
    st.audit.push({ at: now.toISOString(), who: 0, what: `task_gone run ${r.id}`, n: gone.length });
  }
  return fixed;
}

export type MergeWork = { workOrder: string; no: string | null; title?: string | null; to: string; status: "closed" | "in_progress"; closedAt: string | null;
  firstTryPct: number | null; locked: boolean; runs: number[]; answers: number };
/** = server/teacher.py merge_text. Правка 31.12: номера — прежние (до объединения), с названием: номер 1.3 теперь у новой работы
 *  («Интерфейсы, слоты и разъёмы…»), а прежняя wo-1.1 тоже звалась «1.3» — без пометки строка путала. */
export function mergeText(works: MergeWork[]): string {
  const parts = works.map((w) => {
    let st = w.status === "closed" ? (w.firstTryPct != null ? `закрыта ${w.firstTryPct} %` : "закрыта") : "начата";
    if (w.locked) st += ", зачтена 80 %";
    return `${w.no ?? w.workOrder}${w.title ? ` «${w.title}»` : ""} ${st}`;
  });
  return "Работы главы объединены — прежние прохождения в архиве" + (parts.length ? ` (номера до объединения: ${parts.join("; ")})` : "");
}

/** Правила оценивания — зеркало server/config.py (§12.3). */
export const DEMO_RULES: GradeRules = {
  thresholds: [{ minPct: 90, grade: 5 }, { minPct: 75, grade: 4 }, { minPct: 60, grade: 3 }], minGrade: 2,
  woPass: "closed", admitPct: 80, chapterGrade: "mean",
};
export function gradeFor(pct: number | null): Grade | null {
  if (pct == null) return null;
  for (const t of DEMO_RULES.thresholds) if (pct >= t.minPct) return t.grade;
  return DEMO_RULES.minGrade as Grade;
}
export function chapterGrade(wo: (Grade | null)[], att: Grade | null): Grade | null {
  if (att == null || wo.some((g) => g == null)) return null;
  if (DEMO_RULES.chapterGrade === "attestation") return att;
  const vals = [...(wo as Grade[]), att];
  return Math.floor(vals.reduce((a, b) => a + b, 0) / vals.length + 0.5) as Grade;
}
/** Первичный пароль от преподавателя (§24): 10 символов, все классы, без похожих букв — как server/policy.py. */
export function tempPassword(rand: () => number = Math.random, login?: string, names: string[] = []): string { return policyTempPassword(rand, login, names); }
/** §24: проверка нового пароля (то же правило и тот же ответ 400, что check_new_password сервера). */
export function checkNewPassword(pw: unknown, field: string, login?: string | null, names: (string | null | undefined)[] = []): string {
  if (typeof pw !== "string") throw err(400, "bad_request", "Введи пароль", { field, problems: ["length"] });
  const problems = passwordProblems(pw, login, names);
  if (problems.length) throw err(400, "bad_request", passwordMessage(problems), { field, problems });
  return pw;
}
/** §24: часть ФИО — нормализация и «только буквы, пробел, дефис, апостроф» (= server/auth.py name_part). */
export function namePart(v: unknown, field: string, label: string, required = true): string | null {
  if ((v === undefined || v === null) && !required) return null;
  if (typeof v !== "string") throw err(400, "bad_request", `${label}: нужна строка`, { field });
  const msg = nameProblem(v, label, required);
  if (msg) throw err(400, "bad_request", msg, { field });
  return normalizeName(v) || null;
}
const HISTORY_TEXT: Record<string, string> = {
  register: "Зарегистрировался", student_created: "Создан преподавателем", set_password: "Пароль задан преподавателем",
  change_password: "Сменил пароль сам", student_update: "Данные изменены преподавателем", grade_set: "Итоговая оценка",
  set_variant: "Вариант назначен", wo_reopen: "Работа открыта снова", wo_merge: "Работы главы объединены", task_gone: "Задания работы обновились",
  student_deleted: "Удалён в корзину", student_restored: "Восстановлен из корзины",
  reset_link_issued: "Выдана ссылка сброса пароля", reset_link_used: "Пароль сброшен по ссылке",
};
const LOGIN_RX = /^[A-Za-z0-9][A-Za-z0-9._-]{2,39}$/;

const err = (status: number, code: ConstructorParameters<typeof ApiError>[1], msg: string, extra: Record<string, unknown> = {}) => new ApiError(status, code, msg, extra);
export const BLOCKED_MSG = "Учётная запись заблокирована. Обратитесь к преподавателю.";
export const DELETED_MSG = "Учётная запись удалена преподавателем. Если это ошибка, обратитесь к преподавателю — профиль можно восстановить.";
/** = server/config.py TRASH_KEEP_DAYS / TRASH_AUTOPURGE / PURGE_WORD (правка 30.12) */
export const TRASH = { keepDays: 180, autoPurge: false, word: "УДАЛИТЬ" };

export async function sha256hex(s: string): Promise<string> {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  return [...d].map((b) => b.toString(16).padStart(2, "0")).join("");
}
const hex = (b: Uint8Array) => [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
/** §22: пароль в демо — PBKDF2-SHA-256 с солью 16 байт (WebCrypto; scrypt в браузере нет). Демо — не граница безопасности
 *  (ответы видны в браузере), но открытых паролей и несолёных хешей больше нет. */
export const PW_ITER = 20_000;
async function pbkdf2(pw: string, salt: Uint8Array, iter: number): Promise<string> {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(pw), "PBKDF2", false, ["deriveBits"]);
  return hex(new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: salt as BufferSource, iterations: iter }, key, 256)));
}
export async function pwHash(pw: string): Promise<string> {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  return `pbkdf2$${PW_ITER}$${hex(salt)}$${await pbkdf2(pw, salt, PW_ITER)}`;
}
export async function pwCheck(pw: string, stored: string): Promise<boolean> {
  const m = /^pbkdf2\$(\d{1,7})\$([0-9a-f]{32})\$([0-9a-f]{64})$/.exec(stored);
  if (!m) return stored === (await sha256hex(pw));   // старое хранилище браузера (SHA-256)
  const salt = new Uint8Array(m[2]!.match(/../g)!.map((x) => parseInt(x, 16)));
  return (await pbkdf2(pw, salt, Number(m[1]))) === m[3];
}
/** §22: токен ссылки сброса — 32 случайных байта (base64url, 43 символа), как secrets.token_urlsafe(32) */
export function resetToken(): string {
  const b = crypto.getRandomValues(new Uint8Array(32));
  let bin = "";
  for (const x of b) bin += String.fromCharCode(x);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
/** = server/guard.py EVENTS */
export const SEC_TEXT: Record<SecurityEventKind, string> = {
  login_failed: "Неверный пароль", login_locked: "5 неверных паролей подряд — вход закрыт на 5 минут",
  login_after_fails: "Вход после нескольких неверных паролей", login_new_place: "Вход с нового адреса или устройства",
  login_blocked: "Попытка входа в заблокированную учётку", login_deleted: "Попытка входа в удалённую учётку",
  login_unknown: "Попытка входа с несуществующим логином", ip_many_logins: "С одного адреса пробуют много разных логинов",
  rate_limited: "Сработал лимит запросов (ответ 429)", reset_link_issued: "Выдана одноразовая ссылка сброса пароля",
  reset_link_used: "Пароль сброшен по одноразовой ссылке", reset_link_bad: "Неверная или просроченная ссылка сброса",
  exam_code_bad: "Неверный код аттестации (до 31.12.2026: кода больше нет)",
  captcha_shown: "Перед входом показан вопрос по фото (подозрение на перебор)",
  captcha_failed: "Неверный ответ на вопрос по фото или проверка браузера не пройдена",
};
/** = server/guard.py device_label: «Chrome · Windows» (сам User-Agent не храним) */
export function deviceLabel(ua: string): string {
  const b = ([["Edg/", "Edge"], ["YaBrowser/", "Яндекс Браузер"], ["OPR/", "Opera"], ["Firefox/", "Firefox"], ["Chrome/", "Chrome"], ["Safari/", "Safari"]] as const).find(([k]) => ua.includes(k))?.[1] ?? "браузер?";
  const o = ([["Android", "Android"], ["iPhone", "iOS"], ["iPad", "iPadOS"], ["Windows", "Windows"], ["Mac OS X", "macOS"], ["CrOS", "ChromeOS"], ["Linux", "Linux"]] as const).find(([k]) => ua.includes(k))?.[1] ?? "система?";
  return `${b} · ${o}`;
}
const RESET_TTL_MIN = 30;

/** Текст «Чем: … · Должно быть: … · Есть: … · Почему: …» → поля таблицы (≥ 3 части). Как split_fact сервера. */
export function splitFact(text: string): Partial<Fact> {
  const LAB: [string, "tool" | "expect" | "actual" | "why"][] = [["Чем:", "tool"], ["Должно быть:", "expect"], ["Есть:", "actual"], ["Почему:", "why"]];
  const out: Partial<Record<"tool" | "expect" | "actual" | "why", string>> = {};
  let last: "tool" | "expect" | "actual" | "why" | null = null;
  for (const part of text.split(" · ")) {
    const hit = LAB.find(([l, k]) => part.startsWith(l) && !(k in out));
    if (hit) { out[hit[1]] = part.slice(hit[0].length).trim(); last = hit[1]; }
    else if (last) out[last] += " · " + part;
  }
  return Object.keys(out).length >= 3 ? out : {};
}

/** Найденное на фото место неисправности (стенд) — как located_view сервера. */
function locatedView(z: { id: string; label?: string; poly?: [number, number][] }): Fact {
  const xs = (z.poly ?? [[0.5, 0.5]]).map((q) => q[0]), ys = (z.poly ?? [[0.5, 0.5]]).map((q) => q[1]);
  const r4 = (v: number) => Math.round(v * 1e4) / 1e4;
  const at = { x: r4((Math.min(...xs) + Math.max(...xs)) / 2), y: r4((Math.min(...ys) + Math.max(...ys)) / 2) };
  return { pointId: `@${z.id}`, label: z.label ?? "Место неисправности", text: "Неисправность здесь", norm: false, extra: null, located: true, at };
}

export class DemoServer {
  st: Store;
  bank: DemoBank;
  now: () => Date;

  constructor(st: Store, bank: DemoBank, now: () => Date = () => new Date()) {
    this.st = st;
    this.bank = bank;
    this.now = now;
  }

  private iso(): string { return this.now().toISOString(); }
  private id(): number { return ++this.st.seq; }

  // ================= люди =================
  me(u: User): Me {
    const g = u.groupId != null ? this.st.groups.find((x) => x.id === u.groupId) : undefined;
    return { id: u.id, login: u.login, role: u.role, name: u.name, group: g ? { id: g.id, name: g.name } : null, mustChangePassword: u.mustChange,
      passwordFromTeacher: u.teacherPwAt != null };
  }
  sessionUser(): User {
    const u = this.st.users.find((x) => x.id === this.st.session);
    if (!u || u.blocked || u.deletedAt) { this.st.session = null; throw err(401, "unauthorized", "Нужно войти"); }
    return u;
  }
  teacher(): User {
    const u = this.sessionUser();
    if (u.role === "student") throw err(403, "forbidden", "Только для преподавателя");
    return u;
  }
  groupByName(name: string): Group | undefined { return this.st.groups.find((g) => g.name === name); }
  ensureGroup(name: string): Group {
    let g = this.groupByName(name);
    if (!g) { g = { id: this.id(), name, specialty: "КСиК" }; this.st.groups.push(g); }
    return g;
  }

  /** §12.1: логин уникален для всех (без учёта регистра) */
  byLogin(login: string): User | undefined {
    const lg = login.trim().toLowerCase();
    return this.st.users.find((x) => x.login.toLowerCase() === lg);
  }
  /** §22: событие в журнал подозрительных входов (как guard.event сервера; адреса в демо нет — «этот браузер») */
  secEvent(kind: SecurityEventKind, userId: number | null, details: Record<string, unknown> = {}) {
    const ua = typeof navigator !== "undefined" ? navigator.userAgent : "";
    (this.st.security ??= []).push({ id: this.id(), at: this.iso(), kind, text: SEC_TEXT[kind], student: null, ip: "этот браузер (демо)",
      device: deviceLabel(ua), details: { ...details, userId } });
    if (this.st.security.length > 300) this.st.security.splice(0, this.st.security.length - 300);
  }
  async login(login: string, password: string): Promise<{ user: Me }> {
    if (!login?.trim() || !password) throw err(400, "bad_request", "Введи логин и пароль");
    const u = this.byLogin(login);
    const bad = () => err(401, "bad_credentials", "Неверный логин или пароль");
    if (!u) { this.secEvent("login_unknown", null); throw bad(); }
    if (u.lockedUntil && new Date(u.lockedUntil) > this.now()) {
      const sec = Math.ceil((new Date(u.lockedUntil).getTime() - this.now().getTime()) / 1000);
      throw err(423, "locked", `Слишком много попыток. Подожди ${Math.ceil(sec / 60)} мин.`, { retryAfterSec: sec });
    }
    if (u.pw !== null && !(await pwCheck(password, u.pw))) {
      u.failed++;
      u.failStreak = (u.failStreak ?? 0) + 1;
      this.secEvent("login_failed", u.id, { inARow: u.failStreak });
      if (u.failed >= 5) { u.lockedUntil = new Date(this.now().getTime() + 5 * 60_000).toISOString(); u.failed = 0; this.secEvent("login_locked", u.id, { minutes: 5 }); }
      throw bad();
    }
    if (u.deletedAt) { this.secEvent("login_deleted", u.id); throw err(403, "deleted", DELETED_MSG); }
    if (u.blocked) { this.secEvent("login_blocked", u.id); throw err(403, "blocked", BLOCKED_MSG); }
    if ((u.failStreak ?? 0) >= 3) this.secEvent("login_after_fails", u.id, { fails: u.failStreak });
    u.failStreak = 0;
    if (u.pw !== null && !u.pw.startsWith("pbkdf2$")) u.pw = await pwHash(password);   // старый SHA-256 → PBKDF2
    u.failed = 0; u.lockedUntil = null; u.lastLoginAt = this.iso();
    this.st.session = u.id;
    return { user: this.me(u) };
  }

  async register(b: { group: string; last: string; first: string; middle: string | null; login: string; password: string }): Promise<{ user: Me }> {
    const last = namePart(b.last, "name.last", "Фамилия")!, first = namePart(b.first, "name.first", "Имя")!;
    const middle = namePart(b.middle, "name.middle", "Отчество", false);
    const login = b.login?.trim().toLowerCase();
    if (!isGroup(b.group)) throw err(400, "bad_request", "Номер группы — 4 цифры, например 52-55", { field: "group" });
    if (!/^[a-z0-9._-]{3,32}$/.test(login ?? "")) throw err(400, "bad_request", "Логин: 3–32 символа, латиница, цифры, точка, дефис", { field: "login" });
    checkNewPassword(b.password, "password", login, [last, first, middle]);
    const g = this.ensureGroup(b.group);
    const taken = this.byLogin(login);
    if (taken?.deletedAt) throw err(409, "conflict", `Логин «${login}» занят удалённым профилем. Если это твой профиль, попроси преподавателя восстановить его (Кабинет → Ещё → Удалённые студенты).`, { field: "login" });
    if (taken) throw err(409, "conflict", `Логин «${login}» уже занят — придумай другой`, { field: "login" });
    const u: User = {
      id: this.id(), login, role: "student", name: { last, first, middle }, groupId: g.id, pw: await pwHash(b.password),
      blocked: false, createdAt: this.iso(), lastLoginAt: this.iso(), failed: 0, lockedUntil: null, variants: {}, mustChange: false,
      teacherPwAt: null, teacherPwBy: null,
    };
    this.st.users.push(u);
    this.history(u.id, "register", u.id);
    this.st.session = u.id;
    return { user: this.me(u) };
  }

  // ================= главы =================
  chapterOf(id: string): BankChapter {
    const c = this.bank.chapters.find((x) => x.id === id);
    if (!c) throw err(404, "not_found", "Нет такой главы");
    return c;
  }
  async variant(u: User, chapterId: string): Promise<number> {
    u.variants[chapterId] ??= await studentVariant(DEMO_SALT, u.login, chapterId);
    return u.variants[chapterId]!;
  }
  /** §24: прохождение, с которым сейчас работает запрос (для ответа task_gone: что начать заново). */
  private ctxRun: Run | null = null;
  task(key: string): BankTask {
    const t = this.bank.tasks[key] ?? this.bank.tasks[this.movedKey(key) ?? ""];
    if (!t) throw this.taskGone(key);
    return t;
  }
  /** §24: задания нет в банке — человеческий текст без id (id — только в console), прохождение студента — в архив
   *  (сохранится в finally MockApi.exec), extra.restart — адрес, где эта работа начнётся заново. */
  taskGone(key: string, r: Run | null = this.ctxRun): ApiError {
    if (typeof console !== "undefined") console.warn("[ksik] нет задания в банке:", key, r ? `(прохождение ${r.id})` : "");
    const mine = r && r.userId === this.st.session;
    if (mine && r.mode !== "exam") r.archived = true;
    // работа прежней структуры (wo-1.1 из 10 работ) → та, куда её перенесла карта слияния (wo-1.9), иначе — глава
    const wo = r?.workOrderId ? [r.workOrderId, ...this.bank.chapters.map((c) => c.merge?.workOrders[r.workOrderId!])]
      .find((w) => w && this.bank.chapters.some((c) => c.workOrders.some((x) => x.id === w))) : undefined;
    const restart = !r ? "#/chapters" : r.mode === "train" && wo ? `#/work-order/${wo}`
      : r.mode === "endless" ? `#/endless/${r.chapterId}` : `#/chapter/${r.chapterId}`;
    return err(409, "task_gone", TASK_GONE_TEXT, { restart });
  }
  /** правка 30.12 (§23.1): ключ задания после слияния работ (старые попытки в демо показываются на новом месте задания) */
  movedKey(key: string): string | undefined {
    if (this.bank.tasks[key]) return key;
    for (const ch of this.bank.chapters) { const k = ch.merge?.tasks[key]; if (k && this.bank.tasks[k]) return k; }
    return undefined;
  }
  private liveRuns(u: User): Run[] { return this.st.runs.filter((r) => r.userId === u.id && !r.archived); }

  woCard(u: User, ch: BankChapter, woId: string): WorkOrderCard {
    const w = ch.workOrders.find((x) => x.id === woId)!;
    const runs = this.liveRuns(u).filter((r) => r.mode === "train" && r.workOrderId === woId).sort((a, z) => a.id - z.id);
    const closed = runs.filter((r) => r.status === "closed").sort((a, z) => (a.closedAt! < z.closedAt! ? -1 : 1));
    const open = runs.find((r) => r.status === "in_progress");
    const cur = open ?? closed[closed.length - 1];
    const first = closed[0];
    // как progress сервера: сводка — по первому закрывшему работу прохождению (журнал), иначе по начатому
    const st = (first ?? cur) ? this.runState((first ?? cur)!) : null;
    const access = this.access(u, "wo", woId);
    const lock = this.lockState(u, woId, runs);
    const retake = this.retakeInfo(u, runs, lock);
    retake.available = retake.available && access.state === "open";
    return {
      id: w.id, no: w.no, title: w.title, client: w.client, request: w.request, types: w.types, taskCount: this.perRun(w), bankCount: w.tasks.length,
      status: closed.length ? "closed" : open ? "in_progress" : "not_started",
      correct: st?.correct ?? 0, total: st?.total ?? this.perRun(w), returns: st?.returns ?? 0,
      firstTryPct: first ? this.runState(first).firstTryPct : (st?.firstTryPct ?? null),
      closedAt: first?.closedAt ?? null, runId: cur?.id ?? null, lectureId: w.lectureId ?? null,
      draft: !!w.draft, access, retake, lock, pass: runs.length ? runs[runs.length - 1]!.pass ?? 1 : 0,
      ...(w.mandatory?.length ? { mandatoryCount: w.mandatory.length } : {}),
      passes: runs.map((r) => ({ no: r.pass ?? 1, status: r.status, startedAt: r.startedAt, closedAt: r.closedAt, firstTryPct: r.status === "closed" ? this.runState(r).firstTryPct : null })),
    };
  }
  /** §14.2 (как retake_info сервера); §17: зачтена на 80 % — нельзя (открывает преподаватель, прохождения — в архив) */
  retakeInfo(u: User, runs: Run[], lock?: WoLock): Retake {
    const used = runs.filter((r) => (r.pass ?? 1) > 1).length;
    const limit = this.retakeLimit(u.groupId);
    const cur = runs[runs.length - 1];
    return { used, limit, left: Math.max(0, limit - used), available: !!cur && cur.status === "closed" && used < limit && !lock?.locked };
  }
  /** §17: закрыта ли работа (как locks.lock_state сервера): прохождение после последнего «Открыть снова» с первой попытки ≥ 80 % */
  lockState(u: User, woId: string, runs?: Run[]): WoLock {
    runs ??= this.liveRuns(u).filter((r) => r.mode === "train" && r.workOrderId === woId).sort((a, z) => a.id - z.id);
    const ro = (this.st.reopens ?? []).filter((x) => x.userId === u.id && x.woId === woId);
    const last = ro[ro.length - 1];
    // без округления: 24 из 30 = 80 % — да, 23 из 30 — нет (как raw_first_pct сервера)
    // правка 30.12: обязательные вопросы в процент не входят; зачёт — ещё и все обязательные с первой попытки
    const raw = (r: Run) => { const base = this.regularItems(r); return base.length ? (100 * base.filter((i) => i.solved && i.firstTry === true).length) / base.length : 0; };
    const after = last?.lastRunId ?? 0;
    const scoreOk = runs.filter((r) => r.status === "closed" && r.id > after && raw(r) >= LOCKS.pct);
    const hit = scoreOk.filter((r) => this.mandatorySummary(r)?.ok ?? true).map((r) => ({ r, pct: this.runState(r).firstTryPct }));
    const by = last ? this.st.users.find((x) => x.id === last.teacherId) : undefined;
    const out: WoLock = { locked: hit.length > 0, scorePct: hit.length ? hit[hit.length - 1]!.pct : null, lockedAt: hit[0]?.r.closedAt ?? null, lockPct: LOCKS.pct,
      reopens: ro.length, reopenedAt: last?.at ?? null, reopenedBy: by ? `${by.name.last} ${by.name.first.slice(0, 1)}.` : null };
    const closed = runs.filter((r) => r.status === "closed" && r.id > after);
    if (closed.length) {
      const ref = hit.length ? hit[hit.length - 1]!.r : closed[closed.length - 1]!;
      const ms = this.mandatorySummary(ref);
      if (ms) { out.mandatory = ms; out.needMandatory = !hit.length && scoreOk.includes(ref); }
    }
    return out;
  }
  /** правка 30.12: обязательный ли вопрос (как Bank.mandatory сервера) */
  isMandatory(key: string): boolean { return !!this.bank.tasks[key]?.mandatory; }
  /** задания прохождения без обязательных (если в работе есть и обычные) — для «% с первой попытки» */
  private regularItems(r: Run): Item[] {
    if (r.mode !== "train") return r.items;
    const reg = r.items.filter((i) => !this.isMandatory(i.taskKey));
    return reg.length ? reg : r.items;
  }
  /** правка 30.12: обязательные вопросы прохождения (как locks.mandatory_summary сервера) */
  mandatorySummary(r: Run): MandatorySummary | null {
    if (r.mode !== "train") return null;
    const mk = r.items.map((it, i) => ({ it, no: i + 1 })).filter((x) => this.isMandatory(x.it.taskKey));
    if (!mk.length) return null;
    const firstOk = mk.filter((x) => x.it.firstTry === true).length;
    return { total: mk.length, firstOk, solved: mk.filter((x) => x.it.solved).length, failed: mk.filter((x) => x.it.firstTry === false).map((x) => x.no),
      todo: mk.filter((x) => x.it.firstTry == null).map((x) => x.no), ok: firstOk === mk.length, nos: mk.map((x) => x.no) };
  }
  retakeLimit(groupId: number | null): number {
    if (groupId == null) return RETAKES_DEFAULT;
    const g = this.st.retakes.find((x) => x.groupId === groupId);
    if (g) return g.value;
    const d = this.st.retakes.filter((x) => x.groupId == null).map((x) => x.value);
    return d.length ? Math.min(...d) : RETAKES_DEFAULT;
  }

  // ================= §14.3 расписание =================
  private ruleOf(x: ScheduleRow | undefined): (ScheduleRule & { setAt: string }) | null {
    return x ? { state: x.state, opensAt: x.opensAt, closesAt: x.closesAt, setAt: x.at } : null;
  }
  /** «для всех моих групп»: в демо все группы — группы демо-преподавателя; из нескольких — самое строгое */
  defaultRule(kind: "wo" | "exam", target: string): (ScheduleRule & { setAt: string }) | null {
    const rows = this.st.schedule.filter((x) => x.groupId == null && x.kind === kind && x.target === target).map((x) => this.ruleOf(x)!);
    if (!rows.length) return null;
    const rank = (r: ScheduleRule) => ({ open: 0, date: 1, closed: 2 }[r.state] * 1e13 + (r.opensAt ? new Date(r.opensAt).getTime() : 0));
    const best = { ...rows.sort((a, z) => rank(z) - rank(a))[0]! };
    const closes = rows.filter((r) => r.closesAt && r.state !== "closed").map((r) => r.closesAt!).sort();
    if (best.state !== "closed" && closes.length) best.closesAt = closes[0]!;
    return best;
  }
  groupRule(groupId: number, kind: "wo" | "exam", target: string) {
    return this.ruleOf(this.st.schedule.find((x) => x.groupId === groupId && x.kind === kind && x.target === target));
  }
  resolveRule(groupId: number | null, kind: "wo" | "exam", target: string): (ScheduleRule & { setAt: string }) | null {
    if (groupId == null) return null;
    return this.groupRule(groupId, kind, target) ?? this.defaultRule(kind, target);
  }
  statusOf(rule: (ScheduleRule & { setAt?: string }) | null, t: Date = this.now(), kind: "wo" | "exam" = "wo"): Access {
    if (!rule) return kind === "exam" ? { state: "locked", opensAt: null, closesAt: null } : { state: "open", opensAt: null, closesAt: null };   // §26
    if (rule.state === "closed") return { state: "closed", opensAt: null, closesAt: rule.closesAt ?? rule.setAt ?? null };
    if (rule.state === "date" && rule.opensAt && t < new Date(rule.opensAt)) return { state: "locked", opensAt: rule.opensAt, closesAt: rule.closesAt };
    if (rule.closesAt && t >= new Date(rule.closesAt)) return { state: "closed", opensAt: null, closesAt: rule.closesAt };
    return { state: "open", opensAt: rule.state === "date" ? rule.opensAt : null, closesAt: rule.closesAt };
  }
  access(u: User | undefined, kind: "wo" | "exam", target: string): Access {
    if (!u || u.role !== "student") return this.statusOf(null);
    return this.statusOf(this.resolveRule(u.groupId, kind, target), this.now(), kind);
  }
  /** §26: действующее окно аттестации (как schedule.exam_window сервера): начало сессии и «закрыть в …», иначе null. */
  examWindow(u: User | undefined, chapterId: string): { opensAt: string; closesAt: string | null } | null {
    if (!u || u.role !== "student" || u.groupId == null) return null;
    const rule = this.resolveRule(u.groupId, "exam", chapterId);
    if (!rule || this.statusOf(rule, this.now(), "exam").state !== "open") return null;
    return { opensAt: rule.state === "date" && rule.opensAt ? rule.opensAt : rule.setAt, closesAt: rule.closesAt };
  }
  examOpenFor(u: User, chapterId: string): boolean {
    const w = this.examWindow(u, chapterId);
    return !!w && !this.st.examAttempts.some((e) => e.userId === u.id && e.chapterId === chapterId && e.windowAt === w.opensAt && e.finishedAt);
  }
  requireAccess(u: User, kind: "wo" | "exam", target: string, label: string): void {
    const st = this.access(u, kind, target);
    if (st.state === "open") return;
    const what = kind === "wo" ? `Работа ${label}` : `Аттестация ${label}`;
    const a = "а";   // «работа» и «аттестация» — женского рода
    const msg = st.state === "locked" && st.opensAt ? `${what} ещё закрыт${a}. Откроется ${fmtMskAt(st.opensAt)} (МСК).`
      : st.state === "locked" && kind === "exam" ? `${what} ещё не открыта. Её откроет преподаватель на паре.`
      : `${what} закрыт${a} преподавателем. Незаконченное сохранено — продолжишь, когда откроют.`;
    throw err(403, "closed", msg, { kind, target, state: st.state, opensAt: st.opensAt, closesAt: st.closesAt });
  }
  private requireRunAccess(u: User, r: Run): void {
    if (r.mode !== "train" || !r.workOrderId) return;
    const w = this.bank.chapters.flatMap((c) => c.workOrders).find((x) => x.id === r.workOrderId);
    this.requireAccess(u, "wo", r.workOrderId, w?.no ?? "");
  }
  private woWithTasks(ch: BankChapter) { return ch.workOrders.filter((w) => w.tasks.length > 0); }

  lastExam(u: User, chapterId: string): ExamAttempt | undefined {
    return this.st.examAttempts.filter((e) => e.userId === u.id && e.chapterId === chapterId).sort((a, z) => z.id - a.id)[0];
  }
  firstPassed(u: User, chapterId: string): ExamAttempt | undefined {
    return this.st.examAttempts.filter((e) => e.userId === u.id && e.chapterId === chapterId && e.result?.passed).sort((a, z) => a.id - z.id)[0];
  }

  /** §12.6 (как server/play.py chapter_state): первая глава открыта; следующая — после допуска по предыдущей; preview — без допуска. */
  chapterState(u: User, ch: BankChapter): "open" | "locked" {
    if (ch.preview) return "open";
    const prev = this.bank.chapters.filter((c) => c.no < ch.no).sort((a, z) => z.no - a.no)[0];
    return !prev || this.firstPassed(u, prev.id) ? "open" : "locked";
  }
  private requireOpen(u: User, ch: BankChapter): void {
    if (u.role === "student" && this.chapterState(u, ch) !== "open") throw err(403, "forbidden", `Глава ${ch.no} откроется после аттестации главы ${ch.no - 1}`);
  }

  card(u: User, ch: BankChapter): ChapterCard {
    const wos = this.woWithTasks(ch);
    const closed = wos.filter((w) => this.woCard(u, ch, w.id).status === "closed").length;
    const ex = this.lastExam(u, ch.id);
    const fp = this.firstPassed(u, ch.id);
    const access = this.access(u, "exam", ch.id);
    return {
      id: ch.id, no: ch.no, title: ch.title, room: ch.room, state: this.chapterState(u, ch),
      draft: ch.draft ?? null, preview: !!ch.preview,
      headerPhoto: ch.headerPhoto ?? null,   // правка 30.12: предмет в цифре шапки (null — общий DDR4)
      progressPct: wos.length ? Math.round((100 * closed) / wos.length) : 0,
      completedAt: fp?.finishedAt ?? null,
      attestation: {
        available: access.state === "open" && this.examOpenFor(u, ch.id),   // §26: открывает преподаватель расписанием
        passed: ex?.result ? ex.result.passed : null, scorePct: ex?.result?.scorePct ?? null,
        examAttemptId: ex?.id ?? null, actId: (fp ?? ex)?.actId ?? null, access,
        inProgress: this.st.examAttempts.find((e) => e.userId === u.id && e.chapterId === ch.id && !e.finishedAt)?.id ?? null,
      },
    };
  }

  async chapters(): Promise<{ chapters: ChapterCard[] }> {
    const u = this.sessionUser();
    await this.settle([u.id]);
    await this.fitUserRuns(u);   // §28: «Продолжить» и карточки — уже «из 100»
    const cards = this.bank.chapters.map((c) => this.card(u, c));
    for (const p of this.bank.plan) {
      // глава 2 открывается после допуска по главе 1 (в демо — по любой предыдущей главе банка)
      const prevPassed = cards.some((c) => c.no === p.no - 1 && c.completedAt);
      cards.push({ id: `plan-${p.no}`, no: p.no, title: p.title, room: p.room ?? "", state: p.state === "locked" && prevPassed ? "soon" : p.state,
        progressPct: 0, completedAt: null, attestation: { available: false, passed: null, scorePct: null } });
    }
    cards.sort((a, z) => a.no - z.no);
    return { chapters: cards };
  }

  async chapter(chapterId: string): Promise<{ chapter: ChapterDetail }> {
    const u = this.sessionUser();
    await this.settle([u.id]);
    await this.fitUserRuns(u);
    const c = this.chapterOf(chapterId);
    await this.variant(u, c.id);
    const detail: ChapterDetail = {
      ...this.card(u, c), pk: c.pk, variant: u.variants[c.id],
      hasEndless: !!c.endless?.tasks.length, hasAttestation: !!c.attestation?.tasks.length,
      sections: c.sections.map((s) => ({ id: s.id, no: s.no, title: s.title, lecture: s.lecture, workOrders: s.workOrders.filter((w) => c.workOrders.some((x) => x.id === w)).map((w) => this.woCard(u, c, w)) })),
    };
    return { chapter: detail };
  }

  // ================= прохождение =================
  runState(r: Run): RunState {
    const solved = r.items.filter((i) => i.solved);
    const base = this.regularItems(r);   // правка 30.12: без обязательных
    const ft = base.filter((i) => i.solved && i.firstTry === true).length;
    const ms = this.mandatorySummary(r);
    const slots = this.slots(r);
    // в аттестации до «Сдать» результат не виден (§11.6): correct = 0, returns = 0
    const correct = r.mode === "exam" ? 0 : solved.length;
    return {
      id: r.id, mode: r.mode, workOrderId: r.workOrderId, chapterId: r.chapterId, status: r.status,
      position: r.mode === "exam" ? slots.filter((x) => x.status === "answered").length : solved.length, total: r.items.length, correct,
      returns: r.mode === "exam" ? 0 : r.items.filter((i) => i.returns > 0 && !i.solved).length,
      firstTryPct: r.mode === "exam" || !solved.length ? null : Math.round((100 * ft) / base.length),
      variant: r.items[0]?.variant ?? 0, slots, timer: this.timerJson(r), pass: r.pass ?? 1,
      ...(ms ? { mandatory: ms } : {}),
    };
  }
  private runAttempts(r: Run, idx: number): Attempt[] { return this.st.attempts.filter((a) => a.runId === r.id && a.itemIdx === idx); }
  /** §13.1: как slots_json сервера */
  slots(r: Run): Slot[] {
    // одна выборка попыток прогона вместо поиска по всему хранилищу для каждого номера (сид и тесты были квадратичными)
    const by = new Map<number, Attempt[]>();
    for (const a of this.st.attempts) if (a.runId === r.id) { const l = by.get(a.itemIdx); if (l) l.push(a); else by.set(a.itemIdx, [a]); }
    return r.items.map((it, i): Slot => {
      const lst = by.get(i) ?? [];
      // §28: текстовый вопрос (выбор / ввод) — без ответа (хоть какого-то) работу не закончить
      const text = !isInteractive(this.bank.tasks[it.taskKey]?.engine) ? { text: true as const } : {};
      if (r.mode === "exam") return { no: i + 1, status: lst.some((a) => a.draft != null || a.answeredAt) ? "answered" : "todo", ...text };
      const status: Slot["status"] = it.solved ? "solved" : lst.some((a) => a.answeredAt) ? "retry" : lst.some((a) => !a.answeredAt && a.draft != null) ? "draft" : "todo";
      // правка 30.12: обязательный вопрос и решён ли с первой попытки
      return r.mode === "train" && this.isMandatory(it.taskKey) ? { no: i + 1, status, ...text, mandatory: true, firstOk: it.firstTry } : { no: i + 1, status, ...text };
    });
  }

  // ================= §13.2 время на выполнение =================
  private limitKind(r: Run): ["wo" | "exam", string] | null {
    if (r.mode === "train" && r.workOrderId) return ["wo", r.workOrderId];
    if (r.mode === "exam") return ["exam", r.chapterId];
    return null;
  }
  defaultLimit(kind: "wo" | "exam", target: string): number | null {
    const v = this.st.limits.filter((l) => l.groupId == null && l.kind === kind && l.target === target).map((l) => l.minutes);
    return v.length ? Math.min(...v) : null;
  }
  groupLimit(groupId: number, kind: "wo" | "exam", target: string): number | null {
    return this.st.limits.find((l) => l.groupId === groupId && l.kind === kind && l.target === target)?.minutes ?? null;
  }
  resolveLimit(groupId: number | null, kind: "wo" | "exam", target: string): number | null {
    if (groupId == null) return null;
    return this.groupLimit(groupId, kind, target) ?? this.defaultLimit(kind, target);
  }
  deadline(r: Run): Date | null {
    let dl = r.limitMin && r.timerStartedAt ? new Date(new Date(r.timerStartedAt).getTime() + r.limitMin * 60_000) : null;
    if (r.mode === "exam") {
      // §26: «закрыть в …» из расписания (живое — преподаватель может продлить); нет — окно сессии
      const ea = this.st.examAttempts.find((e) => e.runId === r.id);
      const st = this.access(this.st.users.find((x) => x.id === r.userId), "exam", r.chapterId);
      const cl = (st.state === "open" || st.state === "closed") && st.closesAt ? st.closesAt : st.state === "open" ? null : ea?.closesAt || null;
      if (cl) { const c = new Date(cl); if (!dl || c < dl) dl = c; }
    }
    return dl;
  }
  syncTimer(r: Run): void {
    if (r.status !== "in_progress" || r.archived) return;
    const k = this.limitKind(r);
    if (!k) return;
    const u = this.st.users.find((x) => x.id === r.userId);
    const minutes = this.resolveLimit(u?.groupId ?? null, k[0], k[1]);
    if (minutes != null && !r.timerStartedAt) r.timerStartedAt = this.iso();
    r.limitMin = minutes;
    const dl = this.deadline(r);
    if (dl && !r.timeUpAt && this.now() >= dl) r.timeUpAt = dl.toISOString();
  }
  /** Таймер; аттестация после срока сдаётся автоматически (как _live_run сервера). */
  async live(r: Run): Promise<Run> {
    this.ctxRun = r;
    this.syncTimer(r);
    if (r.mode === "exam" && r.status === "in_progress") {
      const ea = this.st.examAttempts.find((e) => e.runId === r.id);
      const dl = this.deadline(r);
      if (ea && !ea.finishedAt && dl && this.now() >= dl) await this.finishExam(ea, true);
      else if (ea && !ea.finishedAt) {
        // §14.3: аттестацию закрыли расписанием во время сдачи — сдаётся сама с имеющимися ответами
        const st = this.access(this.st.users.find((x) => x.id === r.userId), "exam", r.chapterId);
        if (st.state !== "open") {
          const since = st.state === "closed" && st.closesAt ? new Date(st.closesAt) : this.now();
          const start = new Date(ea.startedAt);
          await this.finishExam(ea, true, (since > start ? since : start).toISOString());
        }
      }
    }
    return r;
  }
  isLate(r: Run): boolean { const dl = this.deadline(r); return !!dl && this.now() >= dl; }
  timerJson(r: Run): Timer | null {
    const dl = this.deadline(r);
    if (!dl) return null;
    const t = this.now();
    const end = r.status === "closed" && r.closedAt ? new Date(r.closedAt) : null;
    const ref = end ?? t;
    return { limitMin: r.limitMin ?? null, startedAt: r.timerStartedAt ?? r.startedAt, deadline: dl.toISOString(), serverNow: t.toISOString(),
      leftSec: end ? null : Math.max(0, Math.floor((dl.getTime() - t.getTime()) / 1000)), over: ref >= dl, overMin: overMin(ref, dl),
      finishedAt: end ? r.closedAt : null };
  }
  workTime(r: Run | undefined, finishedAt?: string | null): WorkTime | null {
    if (!r) return null;
    const start = r.timerStartedAt ?? r.startedAt;
    const fin = finishedAt ?? (r.status === "closed" ? r.closedAt : null);
    const end = fin ? new Date(fin) : this.now();
    const dl = r.limitMin && r.timerStartedAt ? new Date(new Date(r.timerStartedAt).getTime() + r.limitMin * 60_000) : null;
    return { startedAt: start, finishedAt: fin, spentMin: Math.max(0, Math.round((end.getTime() - new Date(start).getTime()) / 60_000)),
      limitMin: r.limitMin ?? null, overMin: dl ? overMin(end, dl) : 0, timeUp: !!r.timeUpAt || (!!dl && end >= dl) };
  }
  /** Истёкшие аттестации сдаются при любом запросе (кабинет, профиль, главы). */
  async settle(userIds: number[]): Promise<void> {
    for (const r of this.st.runs.filter((x) => userIds.includes(x.userId) && x.mode === "exam" && x.status === "in_progress" && !x.archived)) await this.live(r);
  }
  private limitTargets(ch: BankChapter): { kind: "wo" | "exam"; target: string; no: string; title: string }[] {
    const rows: { kind: "wo" | "exam"; target: string; no: string; title: string }[] = this.woWithTasks(ch).map((w) => ({ kind: "wo" as const, target: w.id, no: w.no, title: w.title }));
    if (ch.attestation?.tasks.length) rows.push({ kind: "exam", target: ch.id, no: "А", title: `Аттестация главы ${ch.no}` });
    return rows;
  }
  private limitsPayload(t: User, groupId: number | null, ch: BankChapter): TimeLimits {
    const g = groupId != null ? this.st.groups.find((x) => x.id === groupId) : undefined;
    const rows = this.limitTargets(ch).map((x) => {
      if (groupId == null) {
        const own = this.st.limits.find((l) => l.groupId == null && l.teacherId === t.id && l.kind === x.kind && l.target === x.target)?.minutes ?? null;
        return { ...x, minutes: own, defaultMinutes: null, effective: own, source: own != null ? "default" as const : null };
      }
      const own = this.groupLimit(groupId, x.kind, x.target), d = this.defaultLimit(x.kind, x.target);
      return { ...x, minutes: own, defaultMinutes: d, effective: own ?? d, source: own != null ? "group" as const : d != null ? "default" as const : null };
    });
    return { group: g ? { id: g.id, name: g.name } : null, chapter: { id: ch.id, no: ch.no, title: ch.title }, rows, maxMinutes: 600 };
  }
  private limitGroup(group: number | "all" | null | undefined): number | null {
    if (group == null || group === "all") return null;
    if (!this.st.groups.some((g) => g.id === group)) throw err(403, "forbidden", "Это не ваша группа");
    return group;
  }
  tTimeLimits(group: number | "all", chapterId: string): { limits: TimeLimits } {
    const t = this.teacher();
    return { limits: this.limitsPayload(t, this.limitGroup(group), this.chapterOf(chapterId)) };
  }
  tSetTimeLimits(group: number | "all", chapterId: string, limits: { kind: "wo" | "exam"; target: string; minutes: number | null }[]): { limits: TimeLimits; changed: number } {
    const t = this.teacher();
    const gid = this.limitGroup(group);
    const ch = this.chapterOf(chapterId);
    if (!Array.isArray(limits) || !limits.length || limits.length > 50) throw err(400, "bad_request", "limits — список 1..50", { field: "limits" });
    const allowed = new Set(this.limitTargets(ch).map((x) => `${x.kind}|${x.target}`));
    let changed = 0;
    for (const it of limits) {
      if (!allowed.has(`${it.kind}|${it.target}`)) throw err(400, "bad_request", "Нет такой работы или аттестации в главе", { field: "limits" });
      const m = it.minutes;
      if (m !== null && (typeof m !== "number" || !Number.isInteger(m) || m < 1 || m > 600)) throw err(400, "bad_request", "Минуты — целое от 1 до 600 или пусто (без ограничения)", { field: "minutes", target: it.target, kind: it.kind });
      const same = (l: LimitRow) => l.kind === it.kind && l.target === it.target && (gid == null ? l.groupId == null && l.teacherId === t.id : l.groupId === gid);
      const old = this.st.limits.find(same)?.minutes ?? null;
      if (old === m) continue;
      this.st.limits = this.st.limits.filter((l) => !same(l));
      if (m !== null) this.st.limits.push({ groupId: gid, teacherId: gid == null ? t.id : null, kind: it.kind, target: it.target, minutes: m, by: t.id, at: this.iso() });
      changed++;
    }
    if (changed) this.st.audit.push({ at: this.iso(), who: t.id, what: "time_limits_set", n: changed });
    return { limits: this.limitsPayload(t, gid, ch), changed };
  }
  // ================= §14.3 расписание в кабинете =================
  private scheduleTargets(ch: BankChapter) { return this.limitTargets(ch); }
  private schedulePayload(t: User, groupId: number | null, ch: BankChapter): Schedule {
    const g = groupId != null ? this.st.groups.find((x) => x.id === groupId) : undefined;
    const pub = (r: (ScheduleRule & { setAt?: string }) | null): ScheduleRule | null => r ? { state: r.state, opensAt: r.opensAt, closesAt: r.closesAt } : null;
    const rows = this.scheduleTargets(ch).map((x) => {
      if (groupId == null) {
        const own = this.ruleOf(this.st.schedule.find((r) => r.groupId == null && r.teacherId === t.id && r.kind === x.kind && r.target === x.target));
        return { ...x, rule: pub(own), inherited: null, source: own ? "default" as const : null, effective: this.statusOf(own, this.now(), x.kind) };
      }
      const own = this.groupRule(groupId, x.kind, x.target), inh = this.defaultRule(x.kind, x.target);
      return { ...x, rule: pub(own), inherited: pub(inh), source: own ? "group" as const : inh ? "default" as const : null, effective: this.statusOf(own ?? inh, this.now(), x.kind) };
    });
    const ownRt = groupId == null ? this.st.retakes.find((x) => x.groupId == null && x.teacherId === t.id)?.value ?? null
      : this.st.retakes.find((x) => x.groupId === groupId)?.value ?? null;
    const dflt = groupId == null ? RETAKES_DEFAULT : (() => { const d = this.st.retakes.filter((x) => x.groupId == null).map((x) => x.value); return d.length ? Math.min(...d) : RETAKES_DEFAULT; })();
    return { group: g ? { id: g.id, name: g.name } : null, chapter: { id: ch.id, no: ch.no, title: ch.title }, serverNow: isoS(this.now()),
      timeZone: "Europe/Moscow", rows, retakes: { value: ownRt, default: dflt, effective: ownRt ?? dflt, max: RETAKES_MAX } };
  }
  tSchedule(group: number | "all", chapterId: string): { schedule: Schedule } {
    const t = this.teacher();
    return { schedule: this.schedulePayload(t, this.limitGroup(group), this.chapterOf(chapterId)) };
  }
  tSetSchedule(group: number | "all", chapterId: string, rows: ScheduleChange[], retakes?: number | null): { schedule: Schedule; changed: number } {
    const t = this.teacher();
    const gid = this.limitGroup(group);
    const ch = this.chapterOf(chapterId);
    if (!Array.isArray(rows) || rows.length > 50 || (!rows.length && retakes === undefined)) throw err(400, "bad_request", "rows — список до 50", { field: "rows" });
    const allowed = new Set(this.scheduleTargets(ch).map((x) => `${x.kind}|${x.target}`));
    const tNow = isoS(this.now());
    const norm = (v: string | null | undefined, field: string, target: string): string | null => {
      if (v == null || v === "") return null;
      const d = new Date(v);
      if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/.test(v) || Number.isNaN(d.getTime())) throw err(400, "bad_request", "Дата и время — в формате ISO 8601 UTC", { field, target });
      return isoS(new Date(Math.floor(d.getTime() / 1000) * 1000));
    };
    const same = (x: ScheduleRow, kind: string, target: string) => x.kind === kind && x.target === target && (gid == null ? x.groupId == null && x.teacherId === t.id : x.groupId === gid);
    let changed = 0;
    for (const it of rows) {
      if (!allowed.has(`${it.kind}|${it.target}`)) throw err(400, "bad_request", "Нет такой работы или аттестации в главе", { field: "rows" });
      const old = this.st.schedule.find((x) => same(x, it.kind, it.target));
      let next: ScheduleRule | null = null;
      if (it.state != null) {
        if (!["open", "date", "closed"].includes(it.state)) throw err(400, "bad_request", "state — open | date | closed | null", { field: "state", target: it.target });
        let opens = norm(it.opensAt, "opensAt", it.target), closes = norm(it.closesAt, "closesAt", it.target);
        if (it.state === "date" && !opens) throw err(400, "bad_request", "Укажи, когда открыть: ДД.ММ.ГГГГ ЧЧ:ММ", { field: "opensAt", target: it.target });
        if (it.state !== "date") opens = null;
        if (it.state === "closed") closes = old?.state === "closed" ? old.closesAt : tNow;
        if (opens && closes && closes <= opens) throw err(400, "bad_request", "Закрыть можно только позже, чем открыть", { field: "closesAt", target: it.target });
        next = { state: it.state, opensAt: opens, closesAt: closes };
      }
      const was = old ? { state: old.state, opensAt: old.opensAt, closesAt: old.closesAt } : null;
      if (JSON.stringify(was) === JSON.stringify(next)) continue;
      this.st.schedule = this.st.schedule.filter((x) => !same(x, it.kind, it.target));
      // §26: поменяли только «когда закрыть» — та же сессия аттестации (начало = время правила «открыта сразу»)
      const sameStart = !!old && !!next && old.state === next.state && next.state !== "closed" && old.opensAt === next.opensAt;
      if (next) this.st.schedule.push({ groupId: gid, teacherId: gid == null ? t.id : null, kind: it.kind, target: it.target, ...next, by: t.id, at: sameStart ? old!.at : tNow });
      changed++;
    }
    if (retakes !== undefined) {
      if (retakes !== null && (!Number.isInteger(retakes) || retakes < 0 || retakes > RETAKES_MAX)) throw err(400, "bad_request", `«Пройти заново» — целое от 0 до ${RETAKES_MAX} или пусто (по умолчанию)`, { field: "retakes" });
      const sameRt = (x: RetakeRow) => gid == null ? x.groupId == null && x.teacherId === t.id : x.groupId === gid;
      const old = this.st.retakes.find(sameRt)?.value ?? null;
      if (old !== retakes) {
        this.st.retakes = this.st.retakes.filter((x) => !sameRt(x));
        if (retakes !== null) this.st.retakes.push({ groupId: gid, teacherId: gid == null ? t.id : null, value: retakes, by: t.id, at: tNow });
        changed++;
      }
    }
    if (changed) this.st.audit.push({ at: this.iso(), who: t.id, what: "schedule_set", n: changed });
    return { schedule: this.schedulePayload(t, gid, ch), changed };
  }
  ownRun(runId: number): Run {
    const u = this.sessionUser();
    const r = this.st.runs.find((x) => x.id === runId && x.userId === u.id);
    if (!r) throw err(404, "not_found", "Нет такого прохождения");
    if (r.archived) throw this.taskGone(`run ${runId} (в архиве)`, r);   // §24: открыта вкладка с прохождением прежнего банка
    this.ctxRun = r;
    return r;
  }
  private newRun(u: User, mode: Mode, chapterId: string, woId: string | null, keys: string[], v: number, round = 0, pass = 1): Run {
    const r: Run = {
      id: this.id(), userId: u.id, mode, chapterId, workOrderId: woId, status: "in_progress", pass,
      items: keys.map((k) => ({ taskKey: k, variant: v, shown: [], fails: 0, solved: false, firstTry: null, returns: 0 })),
      queue: keys.map((_, i) => i), current: null, startedAt: this.iso(), closedAt: null, archived: false, round,
    };
    this.st.runs.push(r);
    return r;
  }

  /** §27: сколько заданий выдаётся за прохождение (bank.json → tasksPerRun, по умолчанию 100; не больше базы) */
  perRun(w: BankWorkOrder): number { return w.perRun ?? w.tasks.length; }
  /** §27: задания нового прохождения (core/pick.ts = server/pick.py): все обязательные, ≥ 70 % интерактивных, по участкам
   *  лекции; сначала невиденные студентом задания, затем с невиденными фото. В работе ≤ perRun — все. */
  private async runKeys(u: User, w: BankWorkOrder, pass: number, reopens: number, keep?: string[]): Promise<string[]> {
    const keys = w.tasks.filter((k) => this.bank.tasks[k]);
    const n = this.perRun(w);
    if (keys.length <= n) return keys;
    const seen = new Set(this.st.attempts.filter((a) => a.userId === u.id).map((a) => a.taskKey));
    const pseen = new Set(this.st.photoSeen.filter((x) => x.userId === u.id).map((x) => x.photoId));
    const stale = new Set<string>();
    for (const k of keys) {
      const pics = this.bank.tasks[k]!.instances.map((i) => this.photosOf(i)).filter((ps) => ps.length);
      if (pics.length && !pics.some((ps) => ps.every((p) => !pseen.has(p)))) stale.add(k);
    }
    const seed = `pick|${u.id}|${w.id}|${pass}|${reopens}`, meta = (k: string) => this.bank.tasks[k]!;
    const info: Partial<BucketInfo> = {};
    const chosen = await pickTasks({ keys, meta, n, seed, seen, stale, keep, buckets: w.buckets ?? null, info, kinds: w.bucketKinds ?? null });
    if (Object.keys(info.short ?? {}).length || Object.keys(info.borrowed ?? {}).length)   // §29: нехватка в корзине
      this.st.audit.push({ at: this.iso(), who: u.id, what: "pick_short", n: Object.values(info.borrowed ?? {}).reduce((a, v) => a + v, 0) });
    // §28: порядок прохождения — вперемешку (пачки интерактивных и текстовых по 1–3), уже отвеченные — первыми
    return mixOrder(chosen, meta, seed, keep);
  }
  /** §28/§29 = server/play.py _touched_keys: задания прохождения с ответом или черновиком — по времени первой попытки */
  private touchedKeys(r: Run): string[] {
    const out: string[] = [];
    for (const a of this.st.attempts.filter((x) => x.runId === r.id).sort((a, z) => a.id - z.id))
      if ((a.answeredAt || a.draft != null) && !out.includes(a.taskKey)) out.push(a.taskKey);
    return out;
  }
  /** §29 = server/play.py off_plan: заданий больше perRun (до §27) или выдано не по корзинам работы (до §29) */
  offPlan(w: BankWorkOrder, r: Run): boolean {
    const rk = r.items.map((it) => it.taskKey);
    if (rk.length > this.perRun(w)) return true;
    if (!w.buckets) return false;
    const keys = w.tasks.filter((k) => this.bank.tasks[k]);
    return offBuckets(rk, keys, (k) => this.bank.tasks[k], this.perRun(w), w.buckets, new Set(this.touchedKeys(r)));
  }
  /** §28: идущие прохождения работ со старым числом заданий — на perRun уже при показе глав (баннер «Продолжить»
   *  и карточки — «из 100», а не «из 281»): не начатое — в архив (новое выдастся при входе), начатое — fitRun. */
  async fitUserRuns(u: User): Promise<void> {
    if (u.role !== "student") return;
    for (const r of this.liveRuns(u).filter((x) => x.mode === "train" && x.status === "in_progress" && x.workOrderId)) {
      const w = this.bank.chapters.flatMap((c) => c.workOrders).find((x) => x.id === r.workOrderId);
      if (!w || !this.offPlan(w, r)) continue;   // §28/§29
      if (this.untouched(r)) {
        r.archived = true;
        this.st.audit.push({ at: this.iso(), who: u.id, what: "run_repick", n: r.items.length });
      } else await this.fitRun(u, w, r);
    }
  }
  /** §28: прохождение на 100, выданное до перемешивания (в порядке базы) — пока не начато, его можно выдать заново */
  private baseOrder(w: BankWorkOrder, keys: string[]): boolean {
    const pos = new Map(w.tasks.map((k, i) => [k, i] as const));
    if (keys.length < 20 || w.tasks.length <= keys.length || !keys.every((k) => pos.has(k))) return false;
    return keys.every((k, i) => i === 0 || pos.get(keys[i - 1]!)! < pos.get(k)!);
  }
  /** §28 = server/play.py fit_run: начатое прохождение со старым числом заданий (281, 340, 169) → perRun. Отвеченные
   *  (и с черновиком) остаются первыми в прежнем порядке со своими попытками, черновиками, флагами; больше perRun —
   *  первые perRun по времени, остальные — в архивное прохождение. Остальное добирается выборкой и перемешивается. */
  async fitRun(u: User, w: BankWorkOrder, r: Run): Promise<{ was: number; now: number; kept: number; trimmed: number } | null> {
    const n = this.perRun(w);
    if (r.status !== "in_progress" || r.mode !== "train" || !this.offPlan(w, r)) return null;
    const mineA = this.st.attempts.filter((a) => a.runId === r.id).sort((a, z) => a.id - z.id);
    const touched = this.touchedKeys(r);
    const keepSet = new Set(touched.slice(0, n));
    const old = r.items.map((it) => it.taskKey);
    const keep = old.filter((k) => keepSet.has(k));
    const k = (this.st.reopens ?? []).filter((x) => x.userId === u.id && x.woId === w.id).length;
    const ch = this.bank.chapters.find((c) => c.workOrders.some((x) => x.id === w.id))!;
    const v0 = await this.variant(u, ch.id);
    const v = k ? 1 + ((v0 - 1 + 37 * k) % 100) : v0;
    const keys = (await this.runKeys(u, w, r.pass ?? 1, k, keep)).slice(0, n);
    const kept = new Set(keys);
    const byKey = new Map(r.items.map((it, i) => [it.taskKey, i] as const));
    const items: Item[] = keys.map((key) => { const i = byKey.get(key); return i != null ? r.items[i]! : { taskKey: key, variant: v, shown: [], fails: 0, solved: false, firstTry: null, returns: 0 }; });
    const map = new Map<number, number>();
    keys.forEach((key, ni) => { const i = byKey.get(key); if (i != null) map.set(i, ni); });
    const droppedIdx = r.items.map((it, i) => (kept.has(it.taskKey) ? -1 : i)).filter((i) => i >= 0);
    const moveIdx = droppedIdx.filter((i) => mineA.some((a) => a.itemIdx === i));
    const shadowMap = new Map<number, number>();
    let shadow: Run | null = null;
    if (moveIdx.length) {
      shadow = { ...r, id: this.id(), archived: true, items: moveIdx.map((i) => r.items[i]!), queue: [], current: null };
      moveIdx.forEach((i, si) => shadowMap.set(i, si));
      this.st.runs.push(shadow);
    }
    const oldKeyOfNo = (no: number | null | undefined) => (no != null ? r.items[no - 1]?.taskKey : undefined);
    for (const f of this.st.flags) {
      if (f.runId !== r.id) continue;
      const key = oldKeyOfNo(f.no);
      if (key == null) continue;
      const i = byKey.get(key)!;
      if (map.has(i)) f.no = map.get(i)! + 1;
      else if (shadow && shadowMap.has(i)) { f.runId = shadow.id; f.no = shadowMap.get(i)! + 1; }
    }
    for (const a of mineA) {
      if (map.has(a.itemIdx)) a.itemIdx = map.get(a.itemIdx)!;
      else if (shadow && shadowMap.has(a.itemIdx)) { a.runId = shadow.id; a.itemIdx = shadowMap.get(a.itemIdx)!; }
    }
    if (r.current != null) {
      const ca = this.st.attempts.find((a) => a.id === r.current);
      if (!ca || ca.runId !== r.id) r.current = null;
    }
    const q = r.queue.filter((i) => map.has(i)).map((i) => map.get(i)!);
    const inQ = new Set(q);
    items.forEach((it, i) => { if (!it.solved && !inQ.has(i) && !byKey.has(it.taskKey)) q.push(i); });
    r.items = items; r.queue = q;
    const info = { was: old.length, now: keys.length, kept: keep.length, trimmed: touched.filter((x) => !kept.has(x)).length };
    this.st.audit.push({ at: this.iso(), who: u.id, what: "run_fit", n: old.length });
    return info;
  }
  /** §27: в прохождении ничего не начато (ни ответа, ни черновика, ни осмотра) */
  private untouched(r: Run): boolean {
    return !this.st.attempts.some((a) => a.runId === r.id && (a.answeredAt || a.draft != null || a.inspected.length));
  }

  async startWorkOrder(woId: string): Promise<{ run: RunState }> {
    const u = this.sessionUser();
    const ch = this.bank.chapters.find((c) => c.workOrders.some((w) => w.id === woId));
    if (!ch) throw err(404, "not_found", "Нет такой работы");
    const w = ch.workOrders.find((x) => x.id === woId)!;
    if (!w.tasks.length) throw err(409, "conflict", "Работа ещё готовится");
    this.requireOpen(u, ch);
    this.requireAccess(u, "wo", woId, w.no);   // §14.3
    const mine = this.liveRuns(u).filter((r) => r.mode === "train" && r.workOrderId === woId).sort((a, z) => a.id - z.id);
    let open = mine.find((r) => r.status === "in_progress");
    let pass = 1;
    const off = !!open && this.offPlan(w, open);   // §29: больше perRun или не по корзинам работы
    if (open && (off || this.baseOrder(w, open.items.map((it) => it.taskKey))) && this.untouched(open)) {
      // §27/§28: прохождение со старым числом заданий (281, 340…) или на 100 в порядке базы, в котором ничего не начато, —
      // в архив (ничего не удаляется), новое — на perRun заданий вперемешку
      open.archived = true; pass = open.pass ?? 1;
      this.st.audit.push({ at: this.iso(), who: u.id, what: "run_repick", n: open.items.length });
      open = undefined;
    } else if (open && off) {
      await this.fitRun(u, w, open);   // §28/§29: начатое — на 100 по правилам работы: отвеченные остаются, остальное добирается
    }
    if (open) { await this.refreshUnanswered(open); return { run: this.runState(await this.live(open)) }; }  // §14.1а
    // §14.2: закрытую работу — итог; новое прохождение — только «Пройти заново»
    const last = mine.filter((r) => r.status === "closed").pop();
    if (last) return { run: this.runState(last) };
    const v0 = await this.variant(u, ch.id);
    const k = (this.st.reopens ?? []).filter((x) => x.userId === u.id && x.woId === woId).length;
    const v = k ? 1 + ((v0 - 1 + 37 * k) % 100) : v0;   // §17: после «Открыть снова» — другой вариант (как возврат §6.5)
    return { run: this.runState(await this.live(this.newRun(u, "train", ch.id, woId, await this.runKeys(u, w, pass, k), v, 0, pass))) };
  }

  /** §14.2: POST /work-orders/{id}/retake */
  async retakeWorkOrder(woId: string): Promise<{ run: RunState }> {
    const u = this.sessionUser();
    const ch = this.bank.chapters.find((c) => c.workOrders.some((w) => w.id === woId));
    if (!ch) throw err(404, "not_found", "Нет такой работы");
    const w = ch.workOrders.find((x) => x.id === woId)!;
    this.requireOpen(u, ch);
    this.requireAccess(u, "wo", woId, w.no);
    const runs = this.liveRuns(u).filter((r) => r.mode === "train" && r.workOrderId === woId).sort((a, z) => a.id - z.id);
    if (!runs.some((r) => r.status === "closed")) throw err(409, "conflict", "Сначала закрой работу — пройти заново можно закрытую работу");
    const going = runs.filter((r) => r.status === "in_progress").pop();
    if (going) return { run: this.runState(await this.live(going)) };
    const lock = this.lockState(u, woId, runs);
    if (lock.locked) throw err(403, "locked_by_score", `Работа зачтена (${lock.scorePct} % с первой попытки, нужно ${LOCKS.pct} %). Итог виден, пройти заново нельзя. Открыть снова может преподаватель.`, { lock });
    const rt = this.retakeInfo(u, runs, lock);
    if (rt.used >= rt.limit) throw err(409, "conflict", `Пройти заново можно ${rt.limit} ${[2, 3, 4].includes(rt.limit % 10) && ![12, 13, 14].includes(rt.limit % 100) ? "раза" : "раз"} — попытки закончились`, { retake: rt });
    const v = await this.variant(u, ch.id);
    const pass = Math.max(...runs.map((r) => r.pass ?? 1)) + 1;
    const k = (this.st.reopens ?? []).filter((x) => x.userId === u.id && x.woId === woId).length;
    const r = this.newRun(u, "train", ch.id, woId, await this.runKeys(u, w, pass, k), v, 0, pass);
    this.st.audit.push({ at: this.iso(), who: u.id, what: "wo_retake", n: pass });
    return { run: this.runState(await this.live(r)) };
  }

  async startEndless(chapterId: string): Promise<{ run: RunState }> {
    const u = this.sessionUser();
    const ch = this.chapterOf(chapterId);
    this.requireOpen(u, ch);
    const open = this.liveRuns(u).find((r) => r.mode === "endless" && r.chapterId === chapterId && r.status === "in_progress");
    if (open) { await this.refreshUnanswered(open); return { run: this.runState(open) }; }  // §14.1а
    const pool = (ch.endless?.tasks ?? []).filter((k) => this.bank.tasks[k]);
    if (!pool.length) throw err(409, "conflict", "Пул бесконечного теста пуст");
    const v = await this.variant(u, ch.id);
    const round = this.liveRuns(u).filter((r) => r.mode === "endless" && r.chapterId === chapterId).length + 1;
    const scored = await Promise.all(pool.map(async (k) => [k, await H(`endless|${k}|${v}|${round}`)] as const));
    scored.sort((a, z) => a[1] - z[1]);
    const keys = scored.slice(0, Math.min(ch.endless?.roundSize ?? 10, pool.length)).map((x) => x[0]);
    return { run: this.runState(this.newRun(u, "endless", ch.id, null, keys, v, round)) };
  }

  async run(runId: number): Promise<{ run: RunState }> { return { run: this.runState(await this.live(this.ownRun(runId))) }; }

  /** §14.1: новая попытка — экземпляр с невиденным фото (core/photos.ts = server/photos.py); same — повтор того же экземпляра. */
  private async makeAttempt(r: Run, idx: number, attemptNo: number, hint: 0 | 1 | 2 | 3, same?: Attempt): Promise<Attempt> {
    this.ctxRun = r;
    const it = r.items[idx]!;
    const t = this.task(it.taskKey);
    let inst: number, variant = it.variant, repeat = false;
    if (same) inst = same.instance, variant = same.variant;
    else ({ instance: inst, variant, repeat } = await this.pickPhoto(r.userId, it.taskKey, it.variant));
    if (!it.shown.includes(inst)) it.shown.push(inst);
    const a: Attempt = {
      id: this.id(), runId: r.id, userId: r.userId, itemIdx: idx, taskKey: it.taskKey, instance: inst, variant, photoRepeat: repeat,
      isReturn: it.returns > 0, attemptNo, hintLevel: hint, shownAt: this.iso(), answeredAt: null, response: null, result: null,
      errorCode: null, score: 0, actions: [], inspected: [], stored: null, mode: r.mode,
    };
    this.st.attempts.push(a);
    r.current = a.id;
    return a;
  }

  /** §14.1/§14.1а: случайный экземпляр с невиденным фото и отметка «видел» сразу при выдаче (как photos.choose + mark_seen). */
  private async pickPhoto(userId: number, taskKey: string, variant: number): Promise<{ instance: number; variant: number; repeat: boolean }> {
    const t = this.task(taskKey);
    const seen = new Map(this.st.photoSeen.filter((x) => x.userId === userId).map((x) => [x.photoId, x.lastAt] as const));
    const pick = await choosePhoto({ key: taskKey, variant, variantMap: t.variantMap, instances: t.instances.map((_, i) => i),
      photoOf: (i) => t.instances[i]?.photo ?? null, photosOf: (i) => this.photosOf(t.instances[i]),
      leadOf: (i) => this.leadPhoto(t.instances[i]), seen });
    for (const pid of this.photosOf(t.instances[pick.instance])) this.markSeen(userId, pid);
    return pick;
  }

  /** §14.1а: повторный вход в работу — выданное, но не тронутое задание с фото (без ответа, черновика, осмотра и без прежнего
   *  ответа на этот номер) получает новый случайный экземпляр с невиденным фото. Как play.refresh_unanswered сервера. */
  private async refreshUnanswered(r: Run): Promise<number> {
    if (r.status !== "in_progress" || r.mode === "exam" || r.archived) return 0;
    this.ctxRun = r;
    let n = 0;
    for (const a of this.st.attempts.filter((x) => x.runId === r.id && !x.answeredAt && x.draft == null && !x.inspected.length)) {
      if (this.runAttempts(r, a.itemIdx).some((x) => x.answeredAt)) continue;
      const t = this.task(a.taskKey);
      if (!this.photosOf(t.instances[a.instance]).length) continue;
      const it = r.items[a.itemIdx]!;
      const pick = await this.pickPhoto(r.userId, a.taskKey, it.variant);
      a.instance = pick.instance; a.variant = pick.variant; a.photoRepeat = pick.repeat; a.shownAt = this.iso();
      if (!it.shown.includes(pick.instance)) it.shown.push(pick.instance);
      n++;
    }
    return n;
  }

  /** Фото, которое студент видит первым: у серии — фото первого шага, иначе первое фото экземпляра. */
  private leadPhoto(inst: BankInstance | undefined): string | null {
    const ps = this.photosOf(inst);
    const steps = (inst?.payload as { steps?: { photo?: number }[] } | undefined)?.steps;
    const k = steps?.[0]?.photo;
    return (typeof k === "number" ? ps[k] : undefined) ?? ps[0] ?? null;
  }

  /** Все фото экземпляра (серия, сравни, порядок — список photos; иначе одно фото). Как Bank.photos_of сервера. */
  private photosOf(inst: BankInstance | undefined): string[] {
    if (!inst) return [];
    if (inst.photos?.length) return [...inst.photos];
    return inst.photo ? [inst.photo] : [];
  }
  private photoView(id: string): PhotoView | null {
    const ph = this.bank.photos[id];
    return ph ? { id: ph.id, src: ph.src, width: ph.width, height: ph.height, caption: ph.caption, credit: ph.credit } : null;
  }

  private markSeen(userId: number, photoId: string | null): void {
    if (!photoId) return;
    const t = this.iso();
    const x = this.st.photoSeen.find((s) => s.userId === userId && s.photoId === photoId);
    if (x) { x.lastAt = t; x.times++; } else this.st.photoSeen.push({ userId, photoId, firstAt: t, lastAt: t, times: 1 });
  }
  photoStats(u: User): PhotoStats {
    const rep = this.st.attempts.filter((a) => a.userId === u.id && a.photoRepeat).sort((a, z) => (a.shownAt < z.shownAt ? -1 : 1));
    return { seen: this.st.photoSeen.filter((x) => x.userId === u.id).length, repeats: rep.length, lastRepeatAt: rep[rep.length - 1]?.shownAt ?? null,
      repeatTasks: [...new Set(rep.map((a) => a.taskKey))].sort() };
  }

  attemptView(a: Attempt): AttemptView {
    const r = this.st.runs.find((x) => x.id === a.runId)!;
    const t = this.task(a.taskKey);
    const inst = t.instances[a.instance] ?? t.instances[0]!;
    const ph = inst.photo ? this.bank.photos[inst.photo] ?? null : null;
    return {
      id: a.id, runId: a.runId, mode: a.mode, isReturn: a.isReturn,
      task: { key: t.key, no: a.itemIdx + 1, of: r.items.length, type: t.type, engine: t.engine, level: t.level, pk: t.pk,
        title: inst.title ?? t.title, sub: inst.sub ?? t.sub, draft: !!t.draft,
        ...(t.mandatory ? { mandatory: true, block: t.block ?? "Обязательные вопросы" } : {}) },
      variant: a.variant, bankVersion: this.bank.bankVersion, hintLevel: a.hintLevel,
      photo: ph ? { id: ph.id, src: ph.src, width: ph.width, height: ph.height, caption: ph.caption, credit: ph.credit } : null,
      payload: shufflePayload(t.engine, inst.payload, a.userId, a.taskKey, a.instance) as AttemptView["payload"],
      ...(inst.photos?.length ? { photos: inst.photos.map((p) => this.photoView(p)).filter((x): x is PhotoView => !!x) } : {}),
    };
  }

  /** §13.1: задание + черновик + последняя подсказка + осмотренные точки (как attempt_bundle сервера). */
  bundle(a: Attempt): TaskBundle {
    const r = this.st.runs.find((x) => x.id === a.runId)!;
    let prev: TaskBundle["prev"] = null;
    if (r.mode !== "exam") {
      const p = this.runAttempts(r, a.itemIdx).filter((x) => x.answeredAt && x.stored && "result" in x.stored).sort((x, z) => z.id - x.id)[0];
      if (p) { const st = p.stored as AnswerResult; prev = { result: st.result, feedback: st.feedback, requeued: st.requeued }; }
    }
    const t = this.task(a.taskKey);
    const inst = t.instances[a.instance]!;
    const pts = (inst.payload.points ?? []) as { id: string; label: string }[];
    const faults = (this.answerKey(a).faultZones ?? []) as { id: string; label?: string; poly?: [number, number][] }[];
    const inspected: Fact[] = a.inspected.map((pid) => {
      const p = pts.find((x) => x.id === pid);
      if (p) return this.factView(a, p);
      const z = faults.find((f) => `@${f.id}` === pid);
      return z ? locatedView(z) : null;
    }).filter((x): x is Fact => !!x);
    return { attempt: this.attemptView(a), draft: (a.draft ?? null) as TaskBundle["draft"], prev, inspected, run: this.runState(r) };
  }
  /** Незакрытая попытка номера idx (созданная раньше) или новая — с вариантом и ступенью подсказки номера. */
  private async attemptFor(r: Run, idx: number): Promise<Attempt> {
    const open = this.runAttempts(r, idx).filter((a) => !a.answeredAt).sort((a, z) => z.id - a.id)[0];
    r.queue = r.queue.filter((x) => x !== idx);
    if (open) { r.current = open.id; return open; }
    return this.makeAttempt(r, idx, this.runAttempts(r, idx).length + 1, r.mode === "train" ? (Math.min(2, r.items[idx]!.fails) as 0 | 1 | 2) : 0);
  }

  async next(runId: number): Promise<TaskBundle | RunDone> {
    const r = await this.live(this.ownRun(runId));
    if (r.status === "closed") return { done: true, run: this.runState(r) };
    this.requireRunAccess(this.sessionUser(), r);
    if (r.mode === "exam") {
      const idx = this.slots(r).findIndex((x) => x.status === "todo");
      if (idx < 0) return { done: true, run: this.runState(r) };  // аттестацию закрывает только «Сдать» (или срок)
      return this.bundle(await this.attemptFor(r, idx));
    }
    if (r.current != null) {
      const a = this.st.attempts.find((x) => x.id === r.current);
      if (a && !a.answeredAt) return this.bundle(a);
      r.current = null;
    }
    const idx = r.queue.find((i) => !r.items[i]!.solved) ?? r.items.findIndex((it) => !it.solved);
    if (idx === undefined || idx < 0) {
      r.status = "closed"; r.closedAt = this.iso();
      return { done: true, run: this.runState(r) };
    }
    return this.bundle(await this.attemptFor(r, idx));
  }

  /** §13.1: POST /runs/{id}/open {no} */
  async openTask(runId: number, no: number): Promise<TaskBundle | SolvedSlot | RunDone> {
    const r = await this.live(this.ownRun(runId));
    if (r.status === "closed") return { done: true, run: this.runState(r) };
    this.requireRunAccess(this.sessionUser(), r);
    if (!Number.isInteger(no) || no < 1 || no > r.items.length) throw err(400, "bad_request", `no — номер задания 1..${r.items.length}`, { field: "no" });
    const idx = no - 1;
    const it = r.items[idx]!;
    if (r.mode !== "exam" && it.solved) {
      const lst = this.runAttempts(r, idx).filter((a) => a.answeredAt).sort((a, z) => a.id - z.id);
      const ok = lst.find((a) => a.result === "correct");
      const t = this.task(it.taskKey);
      const st = ok?.stored as AnswerResult | undefined;
      return { solved: { no, of: r.items.length, key: it.taskKey, title: (ok ? t.instances[ok.instance]?.title : null) ?? t.title,
        text: st?.feedback?.text ?? "Верно.", answeredAt: ok?.answeredAt ?? null, attempts: lst.length }, run: this.runState(r) };
    }
    return this.bundle(await this.attemptFor(r, idx));
  }

  /** §13.1: PUT /attempts/{id}/draft {response|null} */
  async saveDraft(attemptId: number, response: Record<string, any> | null): Promise<{ ok: true; savedAt: string | null; run: RunState }> {
    const u = this.sessionUser();
    const a = this.st.attempts.find((x) => x.id === attemptId && x.userId === u.id);
    if (!a) throw err(404, "not_found", "Нет такого задания");
    const r = this.st.runs.find((x) => x.id === a.runId)!;
    if (r.archived) throw err(409, "conflict", "Прохождение сброшено преподавателем — начни заново");
    await this.live(r);
    if (r.status !== "closed") this.requireRunAccess(u, r);
    if (r.status === "closed") throw err(409, "conflict", r.mode === "exam" ? "Время аттестации вышло — ответы сданы" : "Прохождение уже закрыто");
    if (a.answeredAt) throw err(409, "conflict", "Ответ на это задание уже проверен");
    const newer = this.runAttempts(r, a.itemIdx).some((x) => x.id > a.id);
    if (newer || (r.mode !== "exam" && r.items[a.itemIdx]!.solved)) throw err(409, "conflict", "Это задание уже пройдено — открой его заново");
    if (response != null && (typeof response !== "object" || Array.isArray(response))) throw err(400, "bad_request", "response — объект", { field: "response" });
    a.draft = response;
    return { ok: true, savedAt: response != null ? this.iso() : null, run: this.runState(r) };
  }

  ctxFor(a: Attempt): { zones: Zone[]; width: number; height: number; photos?: Record<string, PhotoCtx> } {
    const t = this.task(a.taskKey);
    const inst = t.instances[a.instance]!;
    const ph = inst.photo ? this.bank.photos[inst.photo] : undefined;
    const out: { zones: Zone[]; width: number; height: number; photos?: Record<string, PhotoCtx> } =
      { zones: (inst.photo ? this.bank.zones[inst.photo] : undefined) ?? [], width: ph?.width ?? 1, height: ph?.height ?? 1 };
    if (inst.photos?.length) {
      out.photos = {};
      for (const pid of inst.photos) {
        const p = this.bank.photos[pid];
        out.photos[pid] = { zones: this.bank.zones[pid] ?? [], width: p?.width ?? 1, height: p?.height ?? 1 };
      }
    }
    return out;
  }
  /** Факт осмотра: старый вид (text) и табличный (tool · expect · actual · why). Как fact_view сервера. */
  private factView(a: Attempt, p: { id: string; label: string }): Fact {
    const f = this.answerKey(a).facts?.[p.id] ?? { text: "Ничего необычного.", norm: true };
    const out: Fact = { pointId: p.id, label: p.label, text: f.text || f.why || "", norm: !!f.norm, extra: f.extra ?? null };
    let parts: Partial<Fact> = {};
    for (const k of ["tool", "expect", "actual", "why"] as const) if (f[k]) parts[k] = f[k];
    if (!Object.keys(parts).length) parts = splitFact(f.text ?? "");
    return { ...out, ...parts };
  }
  answerKey(a: Attempt): Record<string, any> {
    return this.bank.answers[a.taskKey]?.[a.instance] ?? {};
  }
  lectureFor(key: string): LectureRef | null {
    const t = this.task(key);
    if (t.lecture) return t.lecture;
    const loc = locateTask(this.bank, key);
    if (loc?.wo) return loc.chapter.sections.find((s) => s.id === loc.wo!.section)?.lecture ?? null;
    return null;
  }

  async answer(attemptId: number, response: Record<string, any>, actions: Action[]): Promise<AnswerResult | ExamAccepted> {
    const u = this.sessionUser();
    const a = this.st.attempts.find((x) => x.id === attemptId && x.userId === u.id);
    if (!a) throw err(404, "not_found", "Нет такой попытки");
    const r = this.st.runs.find((x) => x.id === a.runId)!;
    // повтор: сохранённый результат + состояние прохождения сейчас (как сервер; run в хранилище не держим — правка 30.12, объём localStorage)
    if (a.answeredAt && a.stored && a.mode !== "exam") return { ...a.stored, run: this.runState(r), replayed: true as const } as AnswerResult;
    if (r.archived) throw err(409, "conflict", "Прохождение сброшено преподавателем — начни заново");
    await this.live(r);
    if (r.status === "closed") throw err(409, "conflict", r.mode === "exam" ? "Время аттестации вышло — ответы сданы" : "Прохождение уже закрыто");
    this.requireRunAccess(u, r);
    if (a.answeredAt || this.runAttempts(r, a.itemIdx).some((x) => x.id > a.id) || (r.mode !== "exam" && r.items[a.itemIdx]!.solved)) throw err(409, "conflict", "Это задание уже закрыто");
    if (r.mode === "exam") {
      // §13.1: в аттестации ответ — черновик до «Сдать аттестацию», проверка при сдаче
      a.draft = response;
      return { accepted: true, run: this.runState(r) };
    }
    const late = this.isLate(r);
    const t = this.task(a.taskKey);
    const inst = t.instances[a.instance]!;
    const key = this.answerKey(a);
    const ctx = { ...this.ctxFor(a), inspected: a.inspected };
    const res = check(t.engine, inst.payload, key, response, ctx);
    a.response = response; a.actions = (actions ?? []).slice(0, 500); a.answeredAt = this.iso();
    a.result = res.result; a.errorCode = res.errorCode; a.score = res.score; a.late = late; a.draft = null;
    // правка 30.12: обязательные (у всех одинаковые) — без «совпадений» и «слишком быстро»
    const mand = this.isMandatory(a.taskKey);
    if (res.result !== "correct" && !mand) { a.sig = answerSig(t.engine, response, res.marks ?? null); this.flagSameErrors(a); }
    const it = r.items[a.itemIdx]!;
    r.current = null;
    if (!mand) this.speedFlag(u, a);

    const zoneName = (id: string) => ctx.zones.find((z) => z.id === id)?.name ?? (id === "background" ? "текстолит, здесь ничего нет" : id);
    const marks = t.engine === "series" ? this.seriesMarks(inst, key, ctx, res.marks ?? [])
      : res.marks?.map((m) => ({ index: m.index, verdict: (key.targets ?? []).includes(m.zoneId) ? "hit" as const : "miss" as const, zoneName: zoneName(m.zoneId), zoneId: m.zoneId }));
    let out: AnswerResult;
    if (res.result === "correct") {
      it.solved = true;
      if (it.firstTry === null) it.firstTry = a.attemptNo === 1 && !a.isReturn;
      const okText = t.engine === "pinout" ? [res.pinout?.text, key.okText].filter(Boolean).join(" ") || "Верно." : key.okText ?? "Верно.";
      const { wrong: _w, ...pinOk } = res.pinout ?? {};
      out = { result: "correct", score: 1, errorCode: null, feedback: { level: 0, text: okText, ...(marks ? { marks: marks.map(({ zoneId: _z, ...m }) => m) } : {}), ...(t.engine === "pinout" ? { pinout: pinOk } : {}), ...(t.engine in ENGINES12 ? { info: okInfo12(t.engine, res as Result12) } : {}) }, retry: null, requeued: false, run: this.runState(r) };
    } else {
      it.firstTry = false;
      let lecture = this.lectureFor(a.taskKey);
      const level: 1 | 2 | 3 = r.mode === "endless" ? 1 : (Math.min(3, it.fails + 1) as 1 | 2 | 3);
      const ec = res.errorCode ? this.bank.errorCodes?.[res.errorCode] : undefined;
      const ecObj = ec && typeof ec === "object" ? ec : undefined;
      const missZone = marks?.find((m) => m.verdict === "miss")?.zoneId;
      // §8 SCHEMA: ступень 1 — takt1 экземпляра (find), иначе takt.1 кода; 2 — takt.2; 3 — takt.3 + лекция кода; иначе общие фразы
      // E-HEX-BIN: перевод числа студента пишется всегда (как на сервере), тексты МЕТОДИСТА — со 2-й ступени
      const hexBin = (res.errorCode === "E-HEX-BIN" || t.engine === "series") && level < 3;
      // серия: «мимо в вопросах …» всегда, текст МЕТОДИСТА — дополнением (как на сервере)
      const own = () => t.engine === "series" ? taktText({ engine: "series", level: 1, result: res.result as "wrong" | "partial", errorCode: res.errorCode, payload: inst.payload, answer: key, response, marks, lecture }) : hexBinText(String(response.value ?? ""));
      const fromBank = hexBin ? (ecObj?.takt?.[String(level)] && (t.engine === "series" || level === 2) ? `${own()} ${ecObj.takt[String(level)]}` : own())
        : level === 1 && missZone && key.takt1?.[missZone] ? key.takt1[missZone] : ecObj?.takt?.[String(level)];
      const pin = t.engine === "pinout" ? pinoutFeedback(res.pinout ?? {}, level, ecObj?.takt?.["1"], key)
        : t.engine in ENGINES12 ? (({ text, view }) => ({ text, view: undefined, info: view }))(feedback12(t.engine, res as Result12, level, ecObj?.takt?.["1"], key, inst.payload)) : null;
      let text = pin ? pin.text : fromBank ?? taktText({ engine: t.engine, level, result: res.result as "wrong" | "partial", errorCode: res.errorCode, payload: inst.payload, answer: key, response, marks, lecture });
      if (pin && level >= 2) text += ecObj?.takt?.[String(level)] ? ` ${ecObj.takt[String(level)]}` : level === 2 && lecture ? ` Подсказка: ${lecture.label}.` : "";
      if (pin && level === 3) text += ecObj?.takt?.["3"] ? "" : ` Задание вернётся позже в другом варианте.${lecture ? ` Повтори: ${lecture.label}.` : ""}`;
      if (level === 3 && ecObj?.lecture) lecture = ecObj.lecture;
      const fb: AnswerResult["feedback"] = { level, text, ...(marks ? { marks: marks.map(({ zoneId: _z, ...m }) => m) } : {}), ...(pin?.view ? { pinout: pin.view } : {}), ...(pin && "info" in pin ? { info: pin.info } : {}) };
      if (level === 2 && key.focus) fb.focus = key.focus;
      if (level === 3 && lecture) fb.lecture = lecture;
      let retry: AnswerResult["retry"] = null;
      let requeued = false;
      if (r.mode === "train" && level < 3) {
        it.fails = level;
        const na = await this.makeAttempt(r, a.itemIdx, a.attemptNo + 1, level, a);
        na.draft = response;  // §13.1: прежний ответ — черновик новой попытки (можно поправить после Назад/Вперёд)
        na.inspected = [...a.inspected];
        retry = { attemptId: na.id, hintLevel: level as 1 | 2 };
      } else {
        it.fails = 0; it.returns++;
        it.variant = pickReturn(it.variant, t.variantMap, new Set(it.shown));
        r.queue.push(a.itemIdx);
        requeued = true;
        if (r.mode === "endless" && lecture) fb.lecture = lecture;
      }
      out = { result: res.result, score: res.score, errorCode: res.errorCode, feedback: fb, retry, requeued, run: this.runState(r) };
    }
    if (r.items.every((i) => i.solved)) {
      r.status = "closed"; r.closedAt = this.iso(); r.queue = []; out.run = this.runState(r);
    }
    // правка 30.12: без run (в работе 1.1 теперь 63 задания — копия состояния в каждой попытке переполняла localStorage)
    const { run: _run, ...keep } = out;
    a.stored = keep as AnswerResult;
    return { ...out, late };
  }

  /** Серия: вердикт и имя отмеченной зоны по фото каждого шага (как _feedback сервера). */
  private seriesMarks(inst: BankInstance, key: Record<string, any>, ctx: ReturnType<DemoServer["ctxFor"]>, marks: { index: number; zoneId: string }[]) {
    const steps = (inst.payload.steps ?? []) as { photo: number }[];
    const photos = (inst.payload.photos ?? []) as string[];
    return marks.map((m) => {
      const st = key.steps?.[m.index - 1] ?? { targets: [] };
      const pid = photos[steps[m.index - 1]?.photo ?? 0] ?? "";
      const zones = ctx.photos?.[pid]?.zones ?? [];
      const name = m.zoneId ? zones.find((z) => z.id === m.zoneId)?.name ?? (m.zoneId === "background" ? "фон, здесь ничего нет" : m.zoneId) : "нет отметки";
      return { index: m.index, verdict: (st.targets as string[]).includes(m.zoneId) ? "hit" as const : "miss" as const, zoneName: name, zoneId: m.zoneId };
    });
  }

  /** §17: тот же экземпляр и тот же неверный ответ у одногруппника за LOCKS.windowMin минут → флаг same_errors обоим. */
  flagSameErrors(a: Attempt): void {
    const u = this.st.users.find((x) => x.id === a.userId);
    if (!u || u.groupId == null || !a.sig || !a.answeredAt) return;
    const t0 = new Date(a.answeredAt).getTime();
    const hits = this.st.attempts.filter((x) => x.id !== a.id && x.userId !== a.userId && x.taskKey === a.taskKey && x.instance === a.instance
      && x.sig === a.sig && x.result !== "correct" && x.answeredAt && Math.abs(new Date(x.answeredAt).getTime() - t0) <= LOCKS.windowMin * 60_000
      && ((v) => !!v && !v.deletedAt && v.groupId === u.groupId)(this.st.users.find((v) => v.id === x.userId)));
    if (!hits.length) return;
    const others = [...new Set(hits.map((x) => x.userId))];
    this.st.flags.push({ userId: a.userId, kind: "same_errors", at: a.answeredAt, count: 1, attemptId: a.id, with: others });
    for (const x of hits) if (!this.st.flags.some((f) => f.attemptId === x.id && f.kind === "same_errors"))
      this.st.flags.push({ userId: x.userId, kind: "same_errors", at: a.answeredAt, count: 1, attemptId: x.id, with: [a.userId] });
  }

  /** М09: 6 ответов подряд быстрее 3 с → флаг преподавателю (без санкций). */
  private speedFlag(u: User, a: Attempt) {
    const mine = this.st.attempts.filter((x) => x.userId === u.id && x.answeredAt).slice(-6);
    if (mine.length < 6) return;
    const fast = mine.every((x) => new Date(x.answeredAt!).getTime() - new Date(x.shownAt).getTime() < 3000);
    if (!fast) return;
    const last = this.st.flags.filter((f) => f.userId === u.id && f.kind === "too_fast").pop();
    if (last && this.now().getTime() - new Date(last.at).getTime() < 60_000) { last.count++; return; }
    this.st.flags.push({ userId: u.id, kind: "too_fast", at: this.iso(), count: 6, attemptId: a.id });
  }

  inspect(attemptId: number, pointId: string): { fact: Fact } {
    const u = this.sessionUser();
    const a = this.st.attempts.find((x) => x.id === attemptId && x.userId === u.id);
    if (!a) throw err(404, "not_found", "Нет такой попытки");
    const t = this.task(a.taskKey);
    if (t.engine !== "diag") throw err(400, "bad_request", "Осмотр есть только в диагностике");
    const run0 = this.st.runs.find((x) => x.id === a.runId);
    if (run0) this.requireRunAccess(u, run0);
    const inst = t.instances[a.instance]!;
    const p = (inst.payload.points as { id: string; label: string }[]).find((x) => x.id === pointId);
    if (!p) throw err(404, "not_found", "Нет такой точки");
    const f = this.answerKey(a).facts?.[pointId] ?? { text: "Отклонений не видно.", norm: true };
    if (!a.inspected.includes(pointId)) a.inspected.push(pointId);
    // осмотр переносится на повторную попытку того же экземпляра
    const r = this.st.runs.find((x) => x.id === a.runId);
    if (r?.current && r.current !== a.id) {
      const cur = this.st.attempts.find((x) => x.id === r.current);
      if (cur && cur.instance === a.instance && !cur.inspected.includes(pointId)) cur.inspected.push(pointId);
    }
    void f;
    return { fact: this.factView(a, p) };
  }

  /** Стенд: клик по фото → место неисправности (запоминается как "@зона") или «Здесь ошибки нет». Как locate сервера. */
  locate(attemptId: number, x: number, y: number): { hit: boolean; text: string; fact?: Fact } {
    const u = this.sessionUser();
    const a = this.st.attempts.find((q) => q.id === attemptId && q.userId === u.id);
    if (!a) throw err(404, "not_found", "Нет такой попытки");
    if (a.answeredAt) throw err(409, "conflict", "Ответ уже принят");
    const t = this.task(a.taskKey);
    if (t.engine !== "diag") throw err(400, "bad_request", "Поиск места неисправности есть только в заданиях «Нет связи»");
    if (!(x >= 0 && x <= 1 && y >= 0 && y <= 1)) throw err(400, "bad_request", "x, y — доли 0..1");
    const c = this.ctxFor(a);
    const z = locate(this.answerKey(a), x, y, c.width, c.height);
    if (!z) return { hit: false, text: "Здесь ошибки нет" };
    const k = `@${z.id}`;
    if (!a.inspected.includes(k)) a.inspected.push(k);
    return { hit: true, text: "Неисправность здесь", fact: locatedView(z) };
  }

  /** §25: как POST /runs/{id}/events сервера — у события место (попытка этого прохождения или номер задания), признак
   *  скриншота только из списка; лимиты: FLAG_LIMITS (на студента за окно — 429, на прохождение — молча не пишем). */
  events(runId: number, events: BehaviorEvent[]): { ok: true; stored: number } {
    const r = this.ownRun(runId);
    if (!Array.isArray(events) || events.length > 200) throw err(400, "bad_request", "events — список до 200", { field: "events" });
    for (const e of events) {
      if (!e || typeof e !== "object" || !CLIENT_KINDS.includes(e.kind)) throw err(400, "bad_request", `событие: kind ${CLIENT_KINDS.join("|")}`, { field: "events" });
      for (const f of ["attemptId", "no"] as const) {
        const v = e[f];
        if (v != null && (typeof v !== "number" || !Number.isInteger(v) || v < 1)) throw err(400, "bad_request", `событие: ${f} — целое число`, { field: "events" });
      }
      if (e.kind === "screenshot" && !SHOT_VIA.includes(e.data?.via as ShotVia)) throw err(400, "bad_request", `событие screenshot: data.via — ${SHOT_VIA.join("|")}`, { field: "events" });
    }
    const clean = events.filter((e) => e.kind !== "tab_visible");
    if (!clean.length) return { ok: true, stored: 0 };
    const t = this.now().getTime();
    const recent = this.st.flags.filter((f) => f.userId === r.userId && f.runId != null && t - new Date(f.at).getTime() < FLAG_LIMITS.windowMin * 60_000).length;
    if (recent + clean.length > FLAG_LIMITS.perUserWindow) throw err(429, "rate_limited", "Слишком много событий — подожди немного.", { retryAfterSec: 60 });
    let have = this.st.flags.filter((f) => f.runId === r.id).length;
    let stored = 0;
    for (const e of clean) {
      if (have >= FLAG_LIMITS.perRun) break;
      const started = new Date(r.startedAt).getTime();
      const et = typeof e.at === "string" ? new Date(e.at).getTime() : NaN;
      const at = Number.isFinite(et) && et >= started - 60_000 && et <= t + 60_000 ? new Date(Math.floor(et / 1000) * 1000).toISOString().replace(".000Z", "Z") : isoS(this.now());
      let a = e.attemptId != null ? this.st.attempts.find((x) => x.id === e.attemptId && x.runId === r.id) : undefined;
      let no: number | null = a ? a.itemIdx + 1 : null;
      if (!a && e.no != null && e.no >= 1 && e.no <= r.items.length) {   // решённое задание — номер без попытки
        no = e.no;
        a = this.st.attempts.filter((x) => x.runId === r.id && x.itemIdx === no! - 1).pop();
      }
      if (!a && no == null && r.current != null) { a = this.st.attempts.find((x) => x.id === r.current && !x.answeredAt); no = a ? a.itemIdx + 1 : null; }
      const kind = e.kind as FlagRow["kind"];
      if (kind === "screenshot") {
        const prev = this.st.flags.filter((f) => f.runId === r.id && f.kind === "screenshot").pop();
        if (prev && Math.abs(new Date(at).getTime() - new Date(prev.at).getTime()) < FLAG_LIMITS.shotDedupMs) continue;
      }
      this.st.flags.push({ userId: r.userId, kind, at, count: 1, attemptId: a?.id ?? null, runId: r.id, no,
        ...(kind === "screenshot" ? { via: e.data!.via } : {}) });
      have++; stored++;
    }
    return { ok: true, stored };
  }

  /** §25: место флага (= server/flags.py place_json). У флагов до 31.12 — по попытке, иначе «место неизвестно». */
  private flagPlace(f: Flag): FlagPlace {
    const att = f.attemptId != null ? this.st.attempts.find((x) => x.id === f.attemptId) : undefined;
    const runId = f.runId ?? att?.runId ?? null;
    const r = runId != null ? this.st.runs.find((x) => x.id === runId) : undefined;
    if (!r) return { known: false, label: f.kind === "two_devices" ? "при входе" : "место неизвестно", mode: null, woId: null, wo: null, chapterId: null, no: null, runId: null, attemptId: null, pass: 1 };
    const no = f.no ?? (att && att.runId === r.id ? att.itemIdx + 1 : null);
    const link = att?.id ?? (no != null ? this.st.attempts.filter((x) => x.runId === r.id && x.itemIdx === no - 1).pop()?.id ?? null : null);
    const wo = this.woNoOf(r.workOrderId);
    const pass = r.pass ?? 1;
    return { known: no != null, label: placeLabel(r.mode, wo, this.chNoOf(r.chapterId), no, pass), mode: r.mode, woId: r.workOrderId, wo,
      chapterId: r.chapterId, no, runId: r.id, attemptId: link, pass };
  }
  private woNoOf(woId: string | null): string | null {
    if (!woId) return null;
    for (const ch of this.bank.chapters) { const w = ch.workOrders.find((x) => x.id === woId); if (w) return String(w.no); }
    return null;
  }
  private chNoOf(chId: string): string { return String(this.bank.chapters.find((c) => c.id === chId)?.no ?? (chId.replace(/\D/g, "") || "?")); }
  /** §25: счётчик по видам — всего и по работам (= server/flags.py counts) */
  private flagCountsOf(u: User): FlagCounts {
    const all: FlagCounts["all"] = {};
    const works = new Map<string, FlagCounts["works"][number] & { o: string }>();
    for (const f of this.st.flags) {
      if (f.userId !== u.id) continue;
      const k = this.flagKindOf(f);
      all[k] = (all[k] ?? 0) + f.count;
      const p = this.flagPlace(f);
      const [key, label, o] = p.mode == null ? (f.kind === "two_devices" ? ["login", "При входе", "8"] : ["unknown", "Место неизвестно", "9"])
        : p.mode === "exam" || p.mode === "endless" ? [`${p.mode}:${p.chapterId}`, whereLabel(p.mode, null, this.chNoOf(p.chapterId!)), `${p.mode === "exam" ? 2 : 3}${p.chapterId}`]
        : [`wo:${p.woId}`, p.wo ? `Работа ${p.wo}` : "Работа ?", `1${(p.wo ?? "").split(".").map((x) => x.padStart(4, "0")).join(".")}`];
      const w = works.get(key) ?? { key, label, kinds: {}, total: 0, o };
      w.kinds[k] = (w.kinds[k] ?? 0) + f.count;
      w.total += f.count;
      works.set(key, w);
    }
    return { all, works: [...works.values()].sort((a, b) => (a.o < b.o ? -1 : a.o > b.o ? 1 : 0)).map(({ o: _o, ...w }) => w) };
  }
  /** §25: флаги работы для примечания ведомости (= server/flags.py journal_flags; too_fast на распиновке — как too_fast) */
  private journalFlags(u: User, woId: string): JournalFlag[] {
    const acc = new Map<string, { n: number; nos: Set<number> }>();
    for (const f of this.st.flags) {
      if (f.userId !== u.id) continue;
      const p = this.flagPlace(f);
      if (p.woId !== woId || p.mode === "exam" || p.mode === "endless") continue;
      const e = acc.get(f.kind) ?? { n: 0, nos: new Set<number>() };
      e.n += f.count;
      if (p.no != null) e.nos.add(p.no);
      acc.set(f.kind, e);
    }
    return FLAG_VIEW_ORDER.filter((k) => acc.has(k)).map((k) => ({ kind: k, n: acc.get(k)!.n, nos: [...acc.get(k)!.nos].sort((a, b) => a - b) }));
  }

  // ================= аттестация =================
  /** §26: кода нет — аттестацию открывает преподаватель расписанием (как play.attestation_join сервера). */
  async attestationJoin(chapterId: string): Promise<{ exam: ExamAttemptState }> {
    const u = this.sessionUser();
    if (typeof chapterId !== "string" || !chapterId) throw err(400, "bad_request", "chapterId — глава", { field: "chapterId" });
    const ch = this.chapterOf(chapterId);
    if (u.role !== "student" || u.groupId == null) throw err(403, "forbidden", "Аттестацию проходят студенты группы");
    this.requireOpen(u, ch);
    await this.settle([u.id]);
    this.requireAccess(u, "exam", ch.id, `главы ${ch.no}`);   // §14.3/§26
    const open = this.st.examAttempts.find((e) => e.userId === u.id && e.chapterId === ch.id && !e.finishedAt);
    if (open) return { exam: this.examState(open) };
    const w = this.examWindow(u, ch.id)!;
    if (this.st.examAttempts.some((e) => e.userId === u.id && e.chapterId === ch.id && e.windowAt === w.opensAt))
      throw err(409, "conflict", "Аттестация в этот раз уже сдана. Пересдачу откроет преподаватель.");
    const pool = (ch.attestation?.tasks ?? []).filter((k) => this.bank.tasks[k]);
    if (!pool.length) throw err(409, "conflict", "Пул аттестации пуст");
    const v0 = await this.variant(u, ch.id);
    // пересдача — другим вариантом (шаг возврата 37)
    const tries = this.st.examAttempts.filter((e) => e.userId === u.id && e.chapterId === ch.id).length;
    const v = 1 + ((v0 - 1 + 37 * tries) % 100);
    const scored = await Promise.all(pool.map(async (k) => [k, await H(`exam|${k}|${v}`)] as const));
    scored.sort((a, z) => a[1] - z[1]);
    const keys = scored.slice(0, Math.min(ch.attestation?.size ?? 20, pool.length)).map((x) => x[0]);
    const r = this.newRun(u, "exam", ch.id, null, keys, v);
    const ea: ExamAttempt = {
      id: this.id(), userId: u.id, runId: r.id, chapterId: ch.id, examId: 0, startedAt: this.iso(), closesAt: w.closesAt ?? "",
      finishedAt: null, result: null, oralOk: null, oralComment: null, actId: null, windowAt: w.opensAt,
    };
    r.examAttemptId = ea.id;
    this.st.examAttempts.push(ea);
    await this.live(r);
    return { exam: this.examState(ea) };
  }
  examState(ea: ExamAttempt): ExamAttemptState {
    const r = this.st.runs.find((x) => x.id === ea.runId)!;
    const slots = this.slots(r);
    const dl = this.deadline(r);
    return { id: ea.id, runId: r.id, chapterId: ea.chapterId, total: r.items.length, answered: slots.filter((x) => x.status === "answered").length,
      startedAt: ea.startedAt, closesAt: dl ? dl.toISOString() : (ea.closesAt || null), timePerTaskSec: null, timer: this.timerJson(r), slots };
  }
  private ownExam(id: number): ExamAttempt {
    const u = this.sessionUser();
    const ea = this.st.examAttempts.find((e) => e.id === id && (e.userId === u.id || u.role !== "student"));
    if (!ea) throw err(404, "not_found", "Нет такой аттестации");
    return ea;
  }
  async attestationFinish(id: number): Promise<{ result: ExamResult }> {
    const ea = this.ownExam(id);
    if (ea.result) return { result: ea.result };
    const r0 = this.st.runs.find((x) => x.id === ea.runId)!;
    await this.live(r0);  // срок вышел — сдаётся автоматически с датой = срок
    return { result: ea.result ?? await this.finishExam(ea, false) };
  }
  /** §13.1: сдача — все черновики проверяются; без ответа — неверно. auto — по истечении времени, дата сдачи = срок. */
  async finishExam(ea: ExamAttempt, auto: boolean, at?: string): Promise<ExamResult> {
    if (ea.result) return ea.result;
    const r = this.st.runs.find((x) => x.id === ea.runId)!;
    const dl = this.deadline(r);
    const fin = at && new Date(at) < this.now() ? at : auto && dl && this.now() > dl ? dl.toISOString() : this.iso();
    r.items.forEach((it, idx) => {
      const a = this.runAttempts(r, idx).sort((x, z) => z.id - x.id)[0];
      it.result = undefined;
      if (!a || a.draft == null) return;
      const t = this.task(a.taskKey);
      const inst = t.instances[a.instance]!;
      let res: ReturnType<typeof check>;
      try { res = check(t.engine, inst.payload, this.answerKey(a), a.draft, { ...this.ctxFor(a), inspected: a.inspected }); }
      catch { res = { result: "wrong", score: 0, errorCode: null } as ReturnType<typeof check>; }
      a.response = a.draft; a.draft = null; a.answeredAt = fin; a.result = res.result; a.errorCode = res.errorCode; a.score = res.score;
      a.stored = { accepted: true } as ExamAccepted;
      it.result = res.result; it.solved = true;
    });
    ea.autoFinished = auto;
    const ch = this.chapterOf(ea.chapterId);
    const passPct = ch.attestation?.passPct ?? 80;
    const correct = r.items.filter((i) => i.result === "correct").length;
    const scorePct = r.items.length ? Math.round((100 * correct) / r.items.length) : 0;
    const wrong = r.items.map((it, i) => ({ it, no: i + 1 })).filter((x) => x.it.result !== "correct").map((x) => ({ no: x.no, lecture: this.lectureFor(x.it.taskKey) }));
    r.status = "closed"; r.closedAt = fin; r.current = null;
    ea.finishedAt = fin;
    const result: ExamResult = { scorePct, correct, total: r.items.length, passPct, passed: scorePct >= passPct, wrong, actId: null, finishedAt: ea.finishedAt, at: ea.finishedAt, examAttemptId: ea.id };
    if (result.passed) {
      const u = this.st.users.find((x) => x.id === ea.userId)!;
      const g = this.st.groups.find((x) => x.id === u.groupId);
      const date = ea.finishedAt.slice(0, 10);
      const code = await actCode(DEMO_ACT_KEY, actCanon({ login: u.login, group: g?.name ?? "", chapterId: ch.id, variant: r.items[0]?.variant ?? 0, scorePct, date }));
      const act: ActRow = { id: this.id(), examAttemptId: ea.id, code, date };
      this.st.acts.push(act);
      ea.actId = act.id; result.actId = act.id;
    }
    ea.result = result;
    return result;
  }
  async attestation(id: number): Promise<{ exam: ExamAttemptState; result: ExamResult | null }> {
    const ea = this.ownExam(id);
    if (!ea.finishedAt) await this.live(this.st.runs.find((x) => x.id === ea.runId)!);
    return { exam: this.examState(ea), result: ea.result };
  }

  actView(act: ActRow): Act {
    const ea = this.st.examAttempts.find((e) => e.id === act.examAttemptId)!;
    const u = this.st.users.find((x) => x.id === ea.userId)!;
    const g = this.st.groups.find((x) => x.id === u.groupId);
    const ch = this.chapterOf(ea.chapterId);
    const r = this.st.runs.find((x) => x.id === ea.runId)!;
    const wos = this.woWithTasks(ch).map((w) => this.woCard(u, ch, w.id));
    return {
      id: act.id, code: act.code, student: u.name, group: g?.name ?? "", chapter: `${ch.no} · ${ch.title}`, date: act.date,
      variant: r.items[0]?.variant ?? 0, scorePct: ea.result?.scorePct ?? 0,
      workOrders: wos.map((w) => ({ no: w.no, title: w.title, firstTryPct: w.firstTryPct })),
      oral: (() => {   // §26: устный ответ — из третьей оценки главы
        const o = (this.st.orals ?? []).find((x) => x.userId === u.id && x.chapterId === ch.id);
        const q = this.oralQuestions(u, ch, r.items[0]?.variant ?? 0);
        if (!o && ea.oralOk != null) return { questions: q, ok: ea.oralOk, comment: ea.oralComment, status: "legacy" as const, enteredPoints: null };
        return { questions: q, ok: o ? !o.noAnswer : null, comment: o?.comment ?? null, status: !o ? "none" as const : o.noAnswer ? "no_answer" as const : "graded" as const, enteredPoints: o?.enteredPoints ?? null };
      })(),
    };
  }
  /** Устные вопросы по варианту: из банка (chapter.oral), иначе — по работам студента. Детерминированно. */
  oralQuestions(u: User, ch: BankChapter, v: number): string[] {
    const bo = this.bank.oral?.[ch.id];
    if (bo?.questions?.length) {
      // §8 SCHEMA: pick вопросов по заданиям, которые студент решал; сначала с ошибками; ≤ 1 на задание; детерминированно по варианту
      const mine = this.st.attempts.filter((a) => a.userId === u.id && a.answeredAt && this.st.runs.find((r) => r.id === a.runId)?.chapterId === ch.id);
      const tasks = [...new Set(mine.map((a) => a.taskKey))];
      const hasErr = (k: string) => mine.some((a) => a.taskKey === k && a.result !== "correct");
      tasks.sort((a, b) => Number(hasErr(b)) - Number(hasErr(a)));
      const out: string[] = [];
      for (const k of tasks) {
        const qs = bo.questions.filter((q) => q.task === k);
        if (!qs.length) continue;
        const q = qs[v % qs.length]!;
        const at = mine.filter((a) => a.taskKey === k).pop();
        const t = this.bank.tasks[k];
        const instTitle = (at && t ? t.instances[at.instance]?.title ?? t.title : t?.title) ?? "";
        out.push(q.text.replaceAll("{variant}", String(v).padStart(3, "0")).replaceAll("{instance}", instTitle));
        if (out.length >= (bo.pick ?? 3)) break;
      }
      if (out.length) return out;
    }
    const pool = (ch.oral ?? []).map((q) => (typeof q === "string" ? q : q.text)).filter(Boolean);
    if (pool.length) {
      const out: string[] = [];
      for (let k = 0; out.length < Math.min(4, pool.length); k++) {
        const q = pool[(v * 7 + k * 11) % pool.length]!;
        if (!out.includes(q)) out.push(q);
        if (k > pool.length * 3) break;
      }
      return out;
    }
    const wos = this.woWithTasks(ch).slice(0, 4);
    return wos.map((w) => `Работа ${w.no} «${w.title}» (вариант ${String(v).padStart(3, "0")}): покажи на своём задании, как ты нашёл ответ, и объясни почему.`);
  }
  act(actId: number): { act: Act } {
    const u = this.sessionUser();
    const act = this.st.acts.find((x) => x.id === actId);
    const ea = act && this.st.examAttempts.find((e) => e.id === act.examAttemptId);
    if (!act || !ea || (u.role === "student" && ea.userId !== u.id)) throw err(404, "not_found", "Нет такого акта");
    return { act: this.actView(act) };
  }

  // ================= преподаватель =================
  /** §11.7: область проверки — та же проверка параметров и те же правила, что в server/teacher.py `_scope`. */
  scopeOf(raw: Scope | string): { ch: BankChapter; wo: string | null; task: string | null; from: string | null; to: string | null; lo: number | null; hi: number | null; level: ScopeLevel } {
    const sc = toScope(raw);
    const ch = this.chapterOf(sc.chapter);
    let wo = sc.wo || null;
    const task = sc.task || null;
    if (wo && !ch.workOrders.some((w) => w.id === wo)) throw err(400, "bad_request", "wo — работа выбранной главы", { field: "wo" });
    if (task) {
      const owner = ch.workOrders.find((w) => w.tasks.includes(task));
      if (!owner || (wo && owner.id !== wo)) throw err(400, "bad_request", "task — задание выбранной работы", { field: "task" });
      wo = owner.id;
    }
    const day = (v: string, field: string, plus = 0) => {
      const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
      const utc = m ? Date.UTC(+m[1]!, +m[2]! - 1, +m[3]!) : NaN;
      if (!m || Number.isNaN(utc) || new Date(utc).toISOString().slice(0, 10) !== v) throw err(400, "bad_request", `${field} — дата ГГГГ-ММ-ДД`, { field });
      return utc + plus * 86400_000 - 3 * 3600_000; // полночь по Москве (UTC+3)
    };
    const lo = sc.from ? day(sc.from, "from") : null;
    const hi = sc.to ? day(sc.to, "to", 1) : null;
    if (lo != null && hi != null && lo >= hi) throw err(400, "bad_request", "Период: «с» позже «по»", { field: "from" });
    return { ch, wo, task, from: sc.from || null, to: sc.to || null, lo, hi, level: task ? "task" : wo ? "wo" : "chapter" };
  }
  private inScope(sc: ReturnType<DemoServer["scopeOf"]>): (a: Attempt) => boolean {
    const runs = new Map(this.st.runs.map((r) => [r.id, r]));
    return (a) => {
      const r = runs.get(a.runId);
      if (!r || !a.answeredAt || r.chapterId !== sc.ch.id) return false;
      if (sc.wo && (r.mode !== "train" || r.archived || r.workOrderId !== sc.wo)) return false;
      if (sc.task && a.taskKey !== sc.task) return false;
      const t = new Date(a.answeredAt).getTime();
      return (sc.lo == null || t >= sc.lo) && (sc.hi == null || t < sc.hi);
    };
  }
  private pubScope(sc: ReturnType<DemoServer["scopeOf"]>) { return { chapter: sc.ch.id, wo: sc.wo, task: sc.task, from: sc.from, to: sc.to, level: sc.level }; }
  /** Что ответил студент — словами, без верного ответа (как server/teacher.py answer_text). */
  answerText(a: Attempt): string {
    const r = a.response;
    if (!r) return "";
    const t = this.task(a.taskKey);
    const p = t.instances[a.instance]!.payload;
    const opt = (lst: { id: string; text: string }[] | undefined, id: string) => lst?.find((o) => o.id === id)?.text ?? id;
    switch (t.engine) {
      case "find": {
        const marks = (r.marks ?? []) as { x: number; y: number }[];
        if (!marks.length) return "нет отметок";
        const ctx = this.ctxFor(a), key = this.answerKey(a);
        return marks.map((m) => { const id = zoneAt(m.x, m.y, ctx.zones, ctx.width, ctx.height, key.tol ?? DEFAULT_TOL, key.targets ?? []); return ctx.zones.find((z) => z.id === id)?.name ?? (id === "background" ? "фон" : id); }).join("; ");
      }
      case "label": return `подписано ${Object.keys(r.assign ?? {}).length} из ${(p.zones ?? []).length}`;
      case "choice": return (r.selected ?? []).map((x: string) => opt(p.options, x)).join("; ") || "ничего не выбрано";
      case "match": return Object.entries(r.pairs ?? {}).map(([l, x]) => `${opt(p.left, l)} → ${opt(p.right, x as string)}`).join("; ");
      case "input": case "uart": return String(r.value ?? "");
      case "wire": case "slider": case "logic": case "scope": case "place": case "pinpick": return answerText12(t.engine, p, r);
      case "diag": return `${opt(p.causes, r.cause)} / ${opt(p.actions, r.action)}`;
      case "pinout": {
        if (p.mode === "short") return r.pins?.length ? `замкнул контакты ${(r.pins as number[]).join(" и ")}` : "ничего не выбрано";
        const a = (r.assign ?? {}) as Record<string, string>;
        const n = ((p.connector?.pins ?? []) as { given?: string }[]).filter((q) => q.given === undefined).length;
        return `подписано ${Object.keys(a).length} из ${n}: ` + Object.entries(a).sort((x, y) => Number(x[0]) - Number(y[0])).map(([k, v]) => `${k} → ${opt(p.labels, v)}`).join("; ");
      }
    }
    return "";
  }
  tOutline(): Outline {
    this.teacher();
    const have = new Set(this.bank.chapters.map((c) => c.no));
    return {
      chapters: this.bank.chapters.map((c) => ({ id: c.id, no: c.no, title: c.title, available: true,
        workOrders: c.workOrders.map((w) => ({ id: w.id, no: w.no, title: w.title,
          tasks: w.tasks.filter((k) => this.bank.tasks[k]).map((k) => { const t = this.task(k); return { key: k, no: t.no, title: t.title, type: t.type, engine: t.engine }; }) })) })),
      soon: (this.bank.plan ?? []).filter((p) => !have.has(p.no)).map((p) => ({ no: p.no, title: p.title })),
    };
  }

  students(groupId: number | "all"): User[] {
    return this.st.users.filter((x) => x.role === "student" && !x.deletedAt && (groupId === "all" || x.groupId === groupId));
  }
  tGroups() {
    this.teacher();
    const dayAgo = this.now().getTime() - 15 * 60_000;
    return { groups: this.st.groups.slice().sort((a, z) => a.name.localeCompare(z.name)).map((g) => {
      const ss = this.students(g.id);
      return { id: g.id, name: g.name, specialty: g.specialty, students: ss.length, online: ss.filter((s) => s.lastLoginAt && new Date(s.lastLoginAt).getTime() > dayAgo).length, blocked: ss.filter((s) => s.blocked).length,
        deleted: this.st.users.filter((x) => x.role === "student" && x.groupId === g.id && x.deletedAt).length };
    }) };
  }
  studentRef(u: User, chapterId?: string): StudentRef {
    const g = this.st.groups.find((x) => x.id === u.groupId);
    return { id: u.id, login: u.login, name: u.name, variant: chapterId ? (u.variants[chapterId] ?? 0) : 0,
      group: g ? { id: g.id, name: g.name } : null, blocked: u.blocked, lastLoginAt: u.lastLoginAt };
  }
  private flagCount(u: User): number { return this.st.flags.filter((f) => f.userId === u.id).length; }
  /** раунд C: вид флага для кабинета (too_fast на распиновке — too_fast_pin), как flag_kind на сервере */
  private flagKindOf(f: Flag): FlagRow["kind"] {
    if (f.kind !== "too_fast" || f.attemptId == null) return f.kind;
    const a = this.st.attempts.find((x) => x.id === f.attemptId);
    return a && this.bank.tasks[a.taskKey]?.engine === "pinout" ? "too_fast_pin" : f.kind;
  }
  private flagKinds(u: User): Partial<Record<FlagRow["kind"], number>> {
    const out: Partial<Record<FlagRow["kind"], number>> = {};
    for (const f of this.st.flags) if (f.userId === u.id) { const k = this.flagKindOf(f); out[k] = (out[k] ?? 0) + f.count; }
    return out;
  }

  async tGroupTable(groupId: number | "all", scope: Scope | string): Promise<GroupTable> {
    this.teacher();
    await this.settle(this.students(groupId).map((u) => u.id));
    const sc = this.scopeOf(scope);
    const ch = sc.ch;
    const wos = this.woWithTasks(ch);
    const columns: GroupTable["columns"] = [...wos.map((w) => ({ id: w.id, no: w.no, title: w.title, kind: "wo" as const })), { id: "attestation", no: "А", title: "Аттестация", kind: "attestation" as const }];
    const rows: GroupTable["rows"] = [];
    for (const u of this.students(groupId)) {
      await this.variant(u, ch.id);
      const cells: Record<string, Cell> = {};
      let closed = 0;
      for (const w of wos) {
        const c = this.woCard(u, ch, w.id);
        if (c.status === "closed") closed++;
        cells[w.id] = { status: c.status, firstTryPct: c.firstTryPct, correct: c.correct, total: c.total, flags: 0, closedAt: c.closedAt ?? null,
          time: this.workTime(this.baseRun(u, w.id)),
          lock: c.status === "closed" && c.lock && (c.lock.locked || c.lock.reopens || c.lock.mandatory) ? { locked: c.lock.locked, scorePct: c.lock.scorePct, reopens: c.lock.reopens,
            // правка 30.12: «обяз. 5/6» и «≥ 80 %, но обязательные с ошибкой»
            ...(c.lock.mandatory ? { mandatory: { total: c.lock.mandatory.total, firstOk: c.lock.mandatory.firstOk, failed: c.lock.mandatory.failed }, needMandatory: !!c.lock.needMandatory } : {}) } : null };
      }
      const ex = this.lastExam(u, ch.id);
      const fp = this.firstPassed(u, ch.id);
      cells.attestation = { status: ex?.result ? (ex.result.passed ? "passed" : "failed") : ex ? "in_progress" : "not_started", firstTryPct: null,
        correct: ex?.result?.correct ?? 0, total: ex?.result?.total ?? 0, flags: 0, closedAt: ex?.finishedAt ?? null, scorePct: ex?.result?.scorePct ?? null,
        time: ex ? this.workTime(this.st.runs.find((x) => x.id === ex.runId), ex.finishedAt) : null };
      const act = fp ?? (ex?.result?.passed ? ex : undefined);
      const gg = this.st.groups.find((x) => x.id === u.groupId);
      rows.push({ student: this.studentRef(u, ch.id), cells, flags: this.flagCount(u), flagKinds: this.flagKinds(u),
        group: gg ? { id: gg.id, name: gg.name } : { id: 0, name: "" }, blocked: u.blocked, lastLoginAt: u.lastLoginAt,
        progressPct: wos.length ? Math.round((100 * closed) / wos.length) : 0, completedAt: fp?.finishedAt ?? null,
        actState: !act ? "none" : act.oralOk === true ? "defended" : act.oralOk === false ? "failed" : "ready",
        final: this.finalFor(u, ch) });   // §26
    }
    let outRows = rows, outCols = columns;
    if (sc.level !== "chapter" || sc.lo != null || sc.hi != null) {
      const ok = this.inScope(sc);
      const by = new Map<number, Map<string, Attempt[]>>();
      for (const a of this.st.attempts.filter(ok).sort((x, z) => x.id - z.id)) {
        const m = by.get(a.userId) ?? new Map<string, Attempt[]>();
        m.set(a.taskKey, [...(m.get(a.taskKey) ?? []), a]);
        by.set(a.userId, m);
      }
      if (sc.lo != null || sc.hi != null) outRows = outRows.filter((r) => by.has(r.student.id));
      const cellOf = (lst: Attempt[]): Cell => {
        if (!lst.length) return { status: "not_started", firstTryPct: null, correct: 0, total: 0, flags: 0, closedAt: null, attempts: 0, lastAt: null };
        const good = lst.filter((a) => a.result === "correct");
        return { status: good.length ? "closed" : "in_progress", firstTryPct: lst[0]!.result === "correct" ? 100 : 0, correct: good.length, total: lst.length, flags: 0,
          closedAt: good[0]?.answeredAt ?? null, attempts: lst.length, lastAt: lst[lst.length - 1]!.answeredAt };
      };
      const statOf = (lst: Attempt[]): TaskStat => {
        if (!lst.length) return { attempts: 0, firstTry: null, correct: 0, lastResult: null, lastAnswer: null, lastAt: null, lastAttemptId: null, solvedAt: null, hintMax: 0 };
        const last = lst[lst.length - 1]!, good = lst.filter((a) => a.result === "correct");
        return { attempts: lst.length, firstTry: lst[0]!.result === "correct", correct: good.length, lastResult: last.result, lastAnswer: this.answerText(last),
          lastAt: last.answeredAt, lastAttemptId: last.id, solvedAt: good[0]?.answeredAt ?? null, hintMax: Math.max(...lst.map((a) => a.hintLevel)) };
      };
      if (sc.wo) {
        const keys = sc.task ? [sc.task] : ch.workOrders.find((w) => w.id === sc.wo)!.tasks;
        outCols = keys.map((k) => { const t = this.task(k); return { id: k, no: String(t.no), title: t.title, kind: "task" as const, type: t.type }; });
        outRows = outRows.map((r) => {
          const mine = by.get(r.student.id);
          const cells: Record<string, Cell> = { wo: r.cells[sc.wo!] ?? { status: "not_started", firstTryPct: null, correct: 0, total: 0, flags: 0, closedAt: null } };
          for (const k of keys) cells[k] = cellOf(mine?.get(k) ?? []);
          const solved = keys.filter((k) => cells[k]!.status === "closed").length;
          const den = sc.task ? keys.length : (cells.wo!.total || keys.length);   // §27: от выданных, а не от всей базы
          return { ...r, cells, progressPct: den ? Math.min(100, Math.round((100 * solved) / den)) : 0, ...(sc.task ? { task: statOf(mine?.get(sc.task) ?? []) } : {}) };
        });
      }
    }
    return { columns: outCols, rows: outRows, groups: this.st.groups.map((g) => ({ id: g.id, name: g.name })), total: outRows.length, level: sc.level, scope: this.pubScope(sc) };
  }

  private attemptRow(a: Attempt): AttemptRow {
    // правка 30.12: попытка по заданию, которого в банке больше нет (работы слиты) — по карте переноса, иначе без номера
    const k = this.movedKey(a.taskKey);
    const t = k ? this.bank.tasks[k]! : null;
    const loc = k ? locateTask(this.bank, k) : null;
    const where = a.mode === "exam" ? `аттестация · ${a.itemIdx + 1}` : a.mode === "endless" ? `тест · ${a.itemIdx + 1}` : !t ? "задание убрано из банка" : loc?.wo ? `${loc.wo.no} · задание ${t.no}` : `задание ${t.no}`;
    return { id: a.id, taskKey: a.taskKey, label: t ? `${where} · ${t.type}` : where, mode: a.mode, attemptNo: a.attemptNo, isReturn: a.isReturn,
      result: a.result ?? "wrong", errorCode: a.errorCode, hintLevel: a.hintLevel, shownAt: a.shownAt, answeredAt: a.answeredAt ?? a.shownAt,
      durationMs: a.answeredAt ? new Date(a.answeredAt).getTime() - new Date(a.shownAt).getTime() : 0, variant: a.variant, late: !!a.late,
      pass: this.st.runs.find((r) => r.id === a.runId)?.pass ?? 1, photoRepeat: !!a.photoRepeat };
  }
  private studentOf(userId: number): User {
    this.teacher();
    const u = this.st.users.find((x) => x.id === userId && x.role === "student" && !x.deletedAt);
    if (!u) throw err(404, "not_found", "Нет такого студента");
    return u;
  }
  async tStudent(userId: number, scope: Scope | string) {
    const u = this.studentOf(userId);
    await this.settle([u.id]);
    const sc = this.scopeOf(scope);
    const ch = sc.ch;
    await this.variant(u, ch.id);
    const ok = this.inScope(sc);
    const attempts = this.st.attempts.filter((a) => a.userId === u.id && ok(a)).sort((a, z) => (a.answeredAt! < z.answeredAt! ? 1 : -1)).map((a) => this.attemptRow(a));
    const flags: FlagRow[] = this.st.flags.filter((f) => f.userId === u.id).sort((a, z) => (a.at < z.at ? 1 : a.at > z.at ? -1 : 0)).slice(0, 500)
      .map((f) => ({ kind: this.flagKindOf(f), at: f.at, count: f.count, attemptId: f.attemptId, place: this.flagPlace(f), ...(f.via ? { via: f.via } : {}) }));
    const exams: ExamResult[] = this.st.examAttempts.filter((e) => e.userId === u.id && e.chapterId === ch.id && e.result)
      .map((e) => ({ ...e.result!, examAttemptId: e.id, oral: { questions: [], ok: e.oralOk, comment: e.oralComment } }));
    const g = this.st.groups.find((x) => x.id === u.groupId);
    return { student: this.studentRef(u, ch.id), account: this.account(u), workOrders: this.woWithTasks(ch).map((w) => this.woCard(u, ch, w.id)), attempts, flags, exams,
      flagCounts: this.flagCountsOf(u),
      group: g ? { id: g.id, name: g.name } : undefined, blocked: u.blocked, lastLoginAt: u.lastLoginAt, completedAt: this.firstPassed(u, ch.id)?.finishedAt ?? null,
      scope: this.pubScope(sc), times: this.timesOf(u, ch), photos: this.photoStats(u) };
  }
  private timesOf(u: User, ch: BankChapter): Record<string, WorkTime | null> {
    const out: Record<string, WorkTime | null> = {};
    for (const w of this.woWithTasks(ch)) out[w.id] = this.workTime(this.baseRun(u, w.id));
    const ex = this.lastExam(u, ch.id);
    out.attestation = ex ? this.workTime(this.st.runs.find((x) => x.id === ex.runId), ex.finishedAt) : null;
    return out;
  }

  tAttempt(attemptId: number): { attempt: AttemptDetail } {
    this.teacher();
    const a = this.st.attempts.find((x) => x.id === attemptId);   // §25: по ссылке с флага — и неотвеченная
    if (!a) throw err(404, "not_found", "Нет такой попытки");
    this.studentOf(a.userId);
    const t = this.task(a.taskKey);
    const inst = t.instances[a.instance]!;
    const key = this.answerKey(a);
    const ctx = this.ctxFor(a);
    const view = this.attemptView(a);
    let zones: AttemptDetail["zones"] = [];
    if (t.engine === "find") zones = ctx.zones.filter((z) => z.poly).map((z) => ({ id: z.id, name: z.name, poly: z.poly!, target: (key.targets ?? []).includes(z.id) }));
    if (t.engine === "label") zones = (inst.payload.zones as { id: string; poly: [number, number][] }[]).map((z) => ({ id: z.id, name: key.zoneNames?.[z.id] ?? z.id, poly: z.poly, target: true }));
    const tol = key.tol ?? DEFAULT_TOL;
    const actions = a.actions.map((ac) => ({ ...ac, zoneName: ac.kind === "click" && ac.x != null && ac.y != null && t.engine === "find"
      ? (() => { const id = zoneAt(ac.x!, ac.y!, ctx.zones, ctx.width, ctx.height, tol, key.targets ?? []); return ctx.zones.find((z) => z.id === id)?.name ?? "текстолит"; })()
      : null }));
    const same = this.st.attempts.filter((x) => x.userId === a.userId && x.answeredAt).sort((x, z) => (x.answeredAt! < z.answeredAt! ? -1 : 1));
    const i = same.findIndex((x) => x.id === a.id);
    const r = this.st.runs.find((x) => x.id === a.runId);
    const place = r ? placeLabel(r.mode, this.woNoOf(r.workOrderId), this.chNoOf(r.chapterId), a.itemIdx + 1, r.pass ?? 1) : undefined;
    const nb = i >= 0 ? { prevId: same[i - 1]?.id ?? null, nextId: same[i + 1]?.id ?? null } : { prevId: same[same.length - 1]?.id ?? null, nextId: null };
    return { attempt: { ...this.attemptRow(a), task: view.task, photo: view.photo, zones, payload: view.payload, response: (a.response ?? null) as AttemptDetail["response"],
      answer: key, actions, neighbors: nb, place, answered: !!a.answeredAt } };
  }

  tFrequentErrors(groupId: number | "all", scope: Scope | string): { rows: FrequentError[]; scope: Scope } {
    this.teacher();
    const sc = this.scopeOf(scope);
    const ch = sc.ch;
    const users = this.students(groupId);
    const uid = new Set(users.map((u) => u.id));
    const keys = sc.task ? [sc.task] : sc.wo ? ch.workOrders.find((w) => w.id === sc.wo)!.tasks : [...new Set(ch.workOrders.flatMap((w) => w.tasks))];
    const ok = this.inScope(sc);
    const rows: FrequentError[] = [];
    for (const k of keys) {
      const tried = this.st.attempts.filter((a) => a.taskKey === k && uid.has(a.userId) && ok(a));
      const bad = tried.filter((a) => a.result !== "correct");
      if (!bad.length) continue;
      const t = this.task(k);
      const loc = locateTask(this.bank, k);
      const counts = new Map<string, number>();
      for (const a of bad) {
        let label = errorLabel(this.bank, a.errorCode) ?? a.errorCode ?? "ошибка";
        if (t.engine === "find" && a.response?.marks?.length) {
          const ctx = this.ctxFor(a);
          const key = this.answerKey(a);
          const m = (a.response.marks as { x: number; y: number }[]).map((p) => zoneAt(p.x, p.y, ctx.zones, ctx.width, ctx.height, key.tol ?? DEFAULT_TOL, key.targets ?? []))
            .find((z) => !(key.targets ?? []).includes(z));
          if (m) label = ctx.zones.find((z) => z.id === m)?.name ?? label;
        }
        counts.set(label, (counts.get(label) ?? 0) + 1);
      }
      rows.push({ taskKey: k, label: `${loc?.wo?.no ?? ""} · №${t.no} · ${t.title.length > 60 ? t.title.slice(0, 57) + "…" : t.title}`, wrongStudents: new Set(bad.map((a) => a.userId)).size,
        totalStudents: new Set(tried.map((a) => a.userId)).size,
        top: [...counts.entries()].sort((a, z) => z[1] - a[1]).slice(0, sc.task ? 8 : 3).map(([label, count]) => ({ label, count })) });
    }
    rows.sort((a, z) => z.wrongStudents - a.wrongStudents || z.totalStudents - a.totalStudents || a.taskKey.localeCompare(z.taskKey));
    return { rows: sc.level === "chapter" ? rows.slice(0, 10) : rows, scope: this.pubScope(sc) };
  }

  /** Раунд C: модель ведомости Excel (как journal.build_model на сервере): по всем главам из соответствия bank.journal. */
  async exportJournal(groupId: number | "all", ids?: number[]): Promise<JournalModel> {
    this.teacher();
    const mp = withGrading(loadMap((this.bank as DemoBank & { journal?: JournalMap }).journal), loadGrading(this.bank.grading));   // §26
    const chapters = this.bank.chapters.map((ch) => ({ id: ch.id, no: ch.no, title: ch.title, workOrders: this.woWithTasks(ch).map((w) => ({ id: w.id, no: w.no, title: w.title })) }));
    const rm = resolveMap(mp, chapters);
    const users = this.students(groupId).filter((u) => !ids?.length || ids.includes(u.id));
    await this.settle(users.map((u) => u.id));
    const blank = !!mp.blankNotStarted;
    const groups = new Map<string, JStudent[]>();
    for (const u of users) {
      const fio = `${u.name.last} ${u.name.first} ${u.name.middle ?? ""}`.trim();
      const out: JStudent = { name: fio, pr: {}, lab: {} };
      for (const kind of ["pr", "lab"] as const) {
        rm[kind].forEach((slot, k) => {
          if (!slot) return;
          const ch = this.bank.chapters.find((c) => c.id === slot.chapter)!;
          const c = this.woCard(u, ch, slot.woId);
          const runs = this.st.runs.filter((r) => r.userId === u.id && r.workOrderId === slot.woId);
          const att = this.st.attempts.filter((a) => a.userId === u.id && a.answeredAt && runs.some((r) => r.id === a.runId));
          const last = att.reduce<string | null>((m, a) => (!m || a.answeredAt! > m ? a.answeredAt : m), null);
          const passes = new Set(att.map((a) => a.runId)).size;
          const st = c.status ?? "not_started";
          const info: JInfo = { score: st === "closed" ? (c.firstTryPct != null ? Math.round(c.firstTryPct) : 0) : blank && st === "not_started" ? null : 0,
            status: st, closedAt: st === "closed" ? c.closedAt ?? null : null, answers: att.length, passes, lastAt: last,
            firstTryPct: c.firstTryPct != null ? Math.round(c.firstTryPct) : null, locked: !!c.lock?.locked, solved: c.correct ?? 0, total: c.total ?? 0 };
          const jf = this.journalFlags(u, slot.woId);   // §25
          if (jf.length) info.flags = jf;
          out[kind][String(k + 1)] = info;
        });
      }
      const parts = rm.final.map((cid) => {
        const ch = this.bank.chapters.find((c) => c.id === cid)!;
        const done = this.st.examAttempts.filter((e) => e.userId === u.id && e.chapterId === cid && e.finishedAt && e.result);
        const best = done.length ? Math.max(...done.map((e) => Math.round(e.result!.scorePct))) : null;
        const passed = done.some((e) => e.result!.passed);
        const at = done.find((e) => e.result!.passed)?.finishedAt ?? done[done.length - 1]?.finishedAt ?? null;
        return { chapter: cid, no: ch.no, title: `Глава ${ch.no}. ${ch.title}`, scorePct: best, passed, at: best != null ? at : null, attempts: done.length };
      });
      const took = parts.filter((p) => p.scorePct != null).map((p) => p.scorePct!);
      const fscore = took.length ? Math.round(took.reduce((a, b) => a + b, 0) / took.length) : blank || !parts.length ? null : 0;
      out.final = parts.length ? { score: fscore, parts } : { score: null, parts: [] };
      out.oral = oralModel(rm.final.map((cid) => { const ch = this.chapterOf(cid); return { cid, no: ch.no, title: ch.title, fin: this.finalFor(u, ch) }; }));
      const g = this.st.groups.find((x) => x.id === u.groupId)?.name ?? "";
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g)!.push(out);
    }
    const key = (s: string) => s.toLowerCase().replace(/ё/g, "е");
    return { title: "Оценочная ведомость — Мастерская КСиК", generatedAt: this.iso(), tzMin: 180, prCols: mp.prCols, labCols: mp.labCols,
      weights: mp.weights, grade: mp.grade, gradeElse: mp.gradeElse, oralMax: mp.oralMax, oralToPct: mp.oralToPct, pr: rm.pr, lab: rm.lab, finalNos: rm.finalNos,
      groups: [...groups.entries()].sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0))
        .map(([name, st]) => ({ name, students: st.sort((a, b) => (key(a.name) < key(b.name) ? -1 : key(a.name) > key(b.name) ? 1 : 0)) })) };
  }

  async exportRows(groupId: number | "all", scope: Scope | string, kind: "grades" | "attempts", ids?: number[]): Promise<unknown[][]> {
    const t = await this.tGroupTable(groupId, scope);
    const fmt = (s: string | null | undefined) => (s ? s.replace("T", " ").slice(0, 16) : "");
    const rows = t.rows.filter((r) => !ids?.length || ids.includes(r.student.id));
    const fio = (r: GroupTable["rows"][number]) => `${r.student.name.last} ${r.student.name.first} ${r.student.name.middle ?? ""}`.trim();
    const yn = (v: boolean | null | undefined) => (v == null ? "" : v ? "да" : "нет");
    if (kind === "grades" && t.level === "wo") {
      const ks = t.columns;
      const wo = this.bank.chapters.flatMap((c) => c.workOrders).find((w) => w.id === t.scope?.wo);
      const head = ["ФИО", "Группа", "Логин", "Вариант", ...ks.flatMap((c) => [`№${c.no}: попыток`, `№${c.no}: верно с 1-й`, `№${c.no}: решено`]), `Работа ${wo?.no ?? ""}: статус`, `Работа ${wo?.no ?? ""}: закрыта`, "Решено заданий, %"];
      const st: Record<string, string> = { not_started: "не начата", in_progress: "в работе", closed: "закрыта" };
      return [head, ...rows.map((r) => [fio(r), r.group?.name ?? "", r.student.login, r.student.variant,
        ...ks.flatMap((c) => { const x = r.cells[c.id]!; return [x.attempts ?? 0, x.firstTryPct == null ? "" : x.firstTryPct === 100 ? "да" : "нет", fmt(x.closedAt)]; }),
        st[r.cells.wo?.status ?? "not_started"] ?? "", fmt(r.cells.wo?.closedAt), r.progressPct ?? 0])];
    }
    if (kind === "grades" && t.level === "task") {
      const res: Record<string, string> = { correct: "верно", wrong: "неверно", partial: "частично" };
      return [["ФИО", "Группа", "Логин", "Вариант", "Попыток", "Верно с первой", "Последний результат", "Последний ответ", "Дата последнего ответа", "Решено", "Подсказка ТАКТ (макс.)"],
        ...rows.map((r) => { const x = r.task!; return [fio(r), r.group?.name ?? "", r.student.login, r.student.variant, x.attempts, yn(x.firstTry), x.lastResult ? res[x.lastResult] : "", x.lastAnswer ?? "", fmt(x.lastAt), fmt(x.solvedAt), x.hintMax]; })];
    }
    if (kind === "grades") {
      const wos = t.columns.filter((c) => c.kind === "wo");
      const head = ["ФИО", "Группа", "Логин", "Вариант", ...wos.flatMap((c) => [`Работа ${c.no}, % с 1-й`, `Работа ${c.no}, закрыта`]), "Глава, %", "Аттестация, %", "Дата аттестации", "Устно", "Итог", "Пройдено (допуск)", "Последний вход", "Заблокирован"];
      return [head, ...rows.map((r) => [
        `${r.student.name.last} ${r.student.name.first} ${r.student.name.middle ?? ""}`.trim(), r.student.group?.name ?? "", r.student.login, r.student.variant,
        ...wos.flatMap((c) => { const cell = r.cells[c.id]!; return [cell.status === "closed" ? (cell.firstTryPct ?? "") : "", fmt(cell.closedAt)]; }),
        r.progressPct ?? 0, r.cells.attestation?.scorePct ?? "", fmt(r.cells.attestation?.closedAt),
        r.final ? oralText(r.final) : "", r.final ? totalText(r.final) : "", fmt(r.completedAt), fmt(r.student.lastLoginAt), r.student.blocked ? "да" : "нет",
      ])];
    }
    const head = ["ФИО", "Группа", "Задание", "Режим", "Попытка", "Возврат", "Результат", "Код ошибки", "Подсказка", "Показ", "Ответ", "Длительность, с", "Вариант"];
    const out: unknown[][] = [head];
    for (const r of rows) {
      const s = await this.tStudent(r.student.id, scope);
      for (const a of s.attempts) out.push([`${r.student.name.last} ${r.student.name.first}`, r.student.group?.name ?? "", a.label, a.mode, a.attemptNo, a.isReturn ? "да" : "", a.result, a.errorCode ?? "", a.hintLevel, fmt(a.shownAt), fmt(a.answeredAt), (a.durationMs / 1000).toFixed(1), a.variant]);
    }
    return out;
  }

  /** старый путь — с §22 то же, что ссылка сброса */
  async tResetPassword(userId: number): Promise<ResetLinkT> { return this.tResetLink(userId); }
  tActCheck(code: string): { valid: boolean; act?: Act } {
    this.teacher();
    const norm = code.toUpperCase().replace(/[^0-9A-Z]/g, "");
    const act = this.st.acts.find((a) => a.code.replace("-", "") === norm);
    return act ? { valid: true, act: this.actView(act) } : { valid: false };
  }
  /** §26: устный ответ по главе — третья оценка (как teacher.set_oral сервера). */
  async tSetOral(userId: number, chapterId: string, body: { points: number | null; noAnswer?: boolean; comment?: string }): Promise<{ final: ChapterFinal; hint: string | null }> {
    const t = this.teacher();
    const u = this.studentOf(userId);
    const ch = this.chapterOf(chapterId);
    const noAnswer = body?.noAnswer ?? false, points = body?.points ?? null;
    const top = loadGrading(this.bank.grading).oral.max;
    if (body && "pct" in (body as object)) throw err(400, "bad_request", "Устная оценка теперь балл от 0 до 5 (поле points)", { field: "points" });
    if (typeof noAnswer !== "boolean") throw err(400, "bad_request", "noAnswer — true или false", { field: "noAnswer" });
    if (points !== null && (typeof points !== "number" || !Number.isInteger(points) || points < 0 || points > top))
      throw err(400, "bad_request", `Устная оценка — целый балл от 0 до ${top}`, { field: "points" });
    const comment = typeof body?.comment === "string" && body.comment.trim() ? body.comment.trim().slice(0, 500) : null;
    await this.settle([u.id]);
    const orals = (this.st.orals ??= []);
    const old = orals.find((o) => o.userId === u.id && o.chapterId === ch.id) ?? null;
    this.st.orals = orals.filter((o) => !(o.userId === u.id && o.chapterId === ch.id));
    const next = noAnswer ? { enteredPoints: null, noAnswer: true } : points !== null ? { enteredPoints: points, noAnswer: false } : null;
    if (next) this.st.orals.push({ userId: u.id, chapterId: ch.id, ...next, comment, by: t.id, at: this.iso() });
    const fin = this.finalFor(u, ch);
    this.st.history.push({ userId: u.id, at: this.iso(), action: "oral_set", by: t.id, text: oralHistText(ch.no, next ? { points: next.enteredPoints, noAnswer: next.noAnswer } : null, fin.oral.countedPoints, top) });
    void old;
    return { final: fin, hint: capHint(fin) };
  }
  /** §26: итог главы — лабы (работы главы), аттестация (лучший %), устно (как profile.chapter_final сервера). */
  finalFor(u: User, ch: BankChapter): ChapterFinal {
    const wos = this.woWithTasks(ch).map((w) => this.woCard(u, ch, w.id));
    const lab = labPct(wos.map((w) => ({ status: w.status, firstTryPct: w.firstTryPct })));
    const done = this.st.examAttempts.filter((e) => e.userId === u.id && e.chapterId === ch.id && e.result);
    const exam = done.length ? Math.max(...done.map((e) => Math.round(e.result!.scorePct))) : null;
    const o = (this.st.orals ?? []).find((x) => x.userId === u.id && x.chapterId === ch.id);
    return finalOf(lab, exam, o ? { enteredPoints: o.enteredPoints, noAnswer: o.noAnswer, at: o.at, by: this.fio(o.by)?.split(" ").slice(0, 2).join(" ") ?? null, comment: o.comment } : null,
      loadGrading(this.bank.grading));
  }
  tResetRun(runId: number): { ok: true } {
    this.teacher();
    const r = this.st.runs.find((x) => x.id === runId);
    if (!r) throw err(404, "not_found", "Нет такого прохождения");
    r.archived = true;
    this.audit(`reset-run ${runId}`, 1);
    return { ok: true };
  }
  /** §17: «Открыть снова» (как reopen_wo сервера) */
  tReopen(woId: string, target: ({ ids: number[] } | { groupId: number }) & { reason?: string }): { reopened: number; skipped: number; ids: number[] } {
    const t = this.teacher();
    if (!this.bank.chapters.some((c) => c.workOrders.some((w) => w.id === woId))) throw err(404, "not_found", "Нет такой работы");
    const ids = "groupId" in target ? this.students(target.groupId).map((u) => u.id) : target.ids;
    const done: number[] = [];
    let skipped = 0;
    for (const id of ids) {
      const u = this.st.users.find((x) => x.id === id && x.role === "student" && !x.deletedAt);
      if (!u) throw err(403, "forbidden", "В списке есть студенты не из ваших групп — ничего не изменено");
      const runs = this.liveRuns(u).filter((r) => r.mode === "train" && r.workOrderId === woId).sort((a, z) => a.id - z.id);
      const st = this.lockState(u, woId, runs);
      if (!st.locked) { skipped++; continue; }
      (this.st.reopens ??= []).push({ userId: id, woId, teacherId: t.id, at: this.iso(), scorePct: st.scorePct, lastRunId: Math.max(0, ...runs.map((r) => r.id)), reason: target.reason?.trim() || null });
      for (const r of runs) r.archived = true;   // прохождения — в архив; в зачёт пойдёт следующее
      this.st.history.push({ userId: id, at: this.iso(), action: "wo_reopen", by: t.id });
      done.push(id);
    }
    if (done.length) this.audit(`wo_reopen ${woId}`, done.length);
    return { reopened: done.length, skipped, ids: done };
  }
  tReopenLog(group: number | "all", chapterId: string): { rows: ReopenRow[]; lockPct: number } {
    this.teacher();
    const ch = this.chapterOf(chapterId);
    const mine = new Set(this.students(group).map((u) => u.id));
    const rows = (this.st.reopens ?? []).filter((r) => mine.has(r.userId) && ch.workOrders.some((w) => w.id === r.woId)).slice().sort((x, z) => (x.at < z.at ? 1 : -1)).map((r) => {
      const u = this.st.users.find((x) => x.id === r.userId)!;
      const w = ch.workOrders.find((x) => x.id === r.woId)!;
      const by = this.st.users.find((x) => x.id === r.teacherId);
      return { at: r.at, student: { id: u.id, login: u.login, name: u.name }, group: this.st.groups.find((g) => g.id === u.groupId)?.name ?? "",
        wo: { id: w.id, no: w.no, title: w.title }, scorePct: r.scorePct, by: by ? `${by.name.last} ${by.name.first.slice(0, 1)}.` : null, reason: r.reason ?? null };
    });
    return { rows, lockPct: LOCKS.pct };
  }
  /** §17: совпадения неверных ответов (как coincidences сервера) */
  tCoincidences(group: number | "all", chapterId: string): { rows: Coincidence[]; pairs: CoincidencePair[]; windowMin: number; chainMin: number } {
    this.teacher();
    const ch = this.chapterOf(chapterId);
    const mine = new Set(this.students(group).map((u) => u.id));
    const by = new Map<string, Coincidence>();
    const waves = new Map<string, [number, string]>();
    const flagged = this.st.flags.filter((x) => x.kind === "same_errors" && mine.has(x.userId) && x.attemptId != null)
      .map((f) => this.st.attempts.find((x) => x.id === f.attemptId)).filter((a): a is Attempt => !!a?.answeredAt)
      .sort((x, z) => (x.answeredAt! < z.answeredAt! ? -1 : 1));
    for (const a of flagged) {
      if (!a.answeredAt) continue;
      const r = this.st.runs.find((x) => x.id === a.runId);
      if (!r || r.chapterId !== ch.id || this.isMandatory(a.taskKey)) continue;   // правка 30.12: обязательные — не в «Совпадениях»
      // то же задание и ответ в разные дни — разные строки (новая «волна», если пауза больше окна)
      const base = `${a.taskKey}|${a.instance}|${a.sig}`;
      const cl = waves.get(base);
      const gap = cl ? new Date(a.answeredAt).getTime() - new Date(cl[1]).getTime() > LOCKS.windowMin * 60_000 : false;
      const wave: [number, string] = cl ? [cl[0] + (gap ? 1 : 0), a.answeredAt] : [0, a.answeredAt];
      waves.set(base, wave);
      const k = `${base}|${wave[0]}`;
      const u = this.st.users.find((x) => x.id === a.userId)!;
      const t = this.task(a.taskKey);
      const w = ch.workOrders.find((x) => x.id === a.taskKey.split("/")[1]);
      const g = by.get(k) ?? { taskKey: a.taskKey, label: `${w ? `Работа ${w.no} · ` : ""}№${t.no} ${t.title.replace(/\*\*|_/g, "")}`, group: this.st.groups.find((x) => x.id === u.groupId)?.name ?? "",
        answer: this.answerText(a), mode: r.mode, first: a.answeredAt, last: a.answeredAt, count: 0, students: [] };
      if (!g.students.some((x) => x.id === u.id)) g.students.push({ id: u.id, login: u.login, name: u.name, at: a.answeredAt, attemptId: a.id,
        place: placeLabel(r.mode, this.woNoOf(r.workOrderId), this.chNoOf(r.chapterId), a.itemIdx + 1, r.pass ?? 1) });
      if (a.answeredAt < g.first) g.first = a.answeredAt;
      if (a.answeredAt > g.last) g.last = a.answeredAt;
      g.count = g.students.length;
      by.set(k, g);
    }
    const rows = [...by.values()].filter((g) => g.count >= 2).sort((x, z) => (x.last < z.last ? 1 : -1));
    rows.forEach((g) => g.students.sort((x, z) => (x.at < z.at ? -1 : 1)));
    const pm = new Map<string, CoincidencePair>();
    for (const g of rows) for (let i = 0; i < g.students.length; i++) for (let j = i + 1; j < g.students.length; j++) {
      const [a, b] = [g.students[i]!, g.students[j]!].sort((x, z) => x.id - z.id) as [Coincidence["students"][number], Coincidence["students"][number]];
      const k = `${a.id}|${b.id}`;
      const p = pm.get(k) ?? { a: { id: a.id, login: a.login, name: a.name }, b: { id: b.id, login: b.login, name: b.name }, count: 0, tasks: [], high: false };
      p.count++; p.tasks.push(g.label); p.high = p.count >= LOCKS.chainMin;
      pm.set(k, p);
    }
    return { rows, pairs: [...pm.values()].sort((x, z) => z.count - x.count), windowMin: LOCKS.windowMin, chainMin: LOCKS.chainMin };
  }
  tSetVariant(userId: number, chapterId: string, variant: number): { ok: true } {
    const u = this.studentOf(userId);
    if (!(variant >= 1 && variant <= 100)) throw err(400, "bad_request", "Вариант 1–100");
    u.variants[chapterId] = Math.round(variant);
    return { ok: true };
  }
  async tAddStudents(groupId: number, students: { last: string; first: string; middle?: string }[]) {
    this.teacher();
    const g = this.st.groups.find((x) => x.id === groupId);
    if (!g) throw err(404, "not_found", "Нет такой группы");
    const created: { id: number; login: string; tempPassword: string }[] = [];
    for (const [i, s0] of students.entries()) {
      const s = { last: namePart(s0.last, `students.${i}.last`, "Фамилия")!, first: namePart(s0.first, `students.${i}.first`, "Имя")!,
        middle: namePart(s0.middle ?? null, `students.${i}.middle`, "Отчество", false) ?? undefined };
      const base = translit(`${s.last}.${(s.first[0] ?? "")}${(s.middle?.[0] ?? "")}`).toLowerCase() || "student";
      let login = base, k = 1;
      while (this.byLogin(login)) login = `${base}${++k}`; // §12.1: логин уникален для всех
      const temp = tempPassword(Math.random, login, [s.last, s.first, s.middle ?? ""]);
      const me = this.st.session ?? 0;
      const u: User = { id: this.id(), login, role: "student", name: { last: s.last, first: s.first, middle: s.middle ?? null }, groupId: g.id, pw: await pwHash(temp),
        blocked: false, createdAt: this.iso(), lastLoginAt: null, failed: 0, lockedUntil: null, variants: {}, mustChange: false,
        teacherPwAt: this.iso(), teacherPwBy: me };   // §22: первичный пароль — только в ответе, один раз
      this.st.users.push(u);
      this.history(u.id, "student_created", me);
      created.push({ id: u.id, login, tempPassword: temp });
    }
    this.audit("add-students", created.length);
    return { created };
  }
  tCreateGroup(name: string): { group: { id: number; name: string } } {
    this.teacher();
    if (!isGroup(name)) throw err(400, "bad_request", "Номер группы — 4 цифры, например 52-55", { field: "group" });
    if (this.groupByName(name)) throw err(409, "conflict", `Группа ${name} уже есть`);
    const g = this.ensureGroup(name);
    this.audit("create-group", 1);
    return { group: { id: g.id, name: g.name } };
  }
  /** правка 30.12: МЯГКОЕ удаление в корзину (как teacher.delete_students сервера): вход запрещён, в списках не виден, данные целы. */
  tDeleteStudents(ids: number[]): { deleted: number; trash: true; keepDays: number } {
    const t = this.teacher();
    const us = this.trashTargets(ids, false);
    for (const u of us) { u.deletedAt = this.iso(); u.deletedBy = t.id; this.history(u.id, "student_deleted", t.id); }
    if (us.some((u) => u.id === this.st.session)) this.st.session = null;
    this.audit("students_delete", us.length);
    return { deleted: us.length, trash: true, keepDays: TRASH.keepDays };
  }
  /** Студенты из списка: все должны быть студентами (в корзине — если deleted), иначе ничего не меняется (403, как сервер). */
  private trashTargets(ids: number[], deleted: boolean): User[] {
    if (!Array.isArray(ids) || !ids.length) throw err(400, "bad_request", "ids — непустой список");
    const us = ids.map((id) => this.st.users.find((u) => u.id === id && u.role === "student" && !!u.deletedAt === deleted));
    if (us.some((u) => !u)) throw err(403, "forbidden", deleted ? "В корзине нет таких студентов из ваших групп — ничего не изменено" : "В списке есть студенты не из ваших групп — ничего не изменено");
    return us as User[];
  }
  private purgeUsers(ids: number[]): number {
    const set = new Set(ids);
    const runIds = new Set(this.st.runs.filter((r) => set.has(r.userId)).map((r) => r.id));
    const eaIds = new Set(this.st.examAttempts.filter((e) => set.has(e.userId)).map((e) => e.id));
    const n = this.st.users.filter((u) => set.has(u.id)).length;
    this.st.users = this.st.users.filter((u) => !set.has(u.id));
    this.st.runs = this.st.runs.filter((r) => !runIds.has(r.id));
    this.st.attempts = this.st.attempts.filter((a) => !set.has(a.userId));
    this.st.examAttempts = this.st.examAttempts.filter((e) => !eaIds.has(e.id));
    this.st.acts = this.st.acts.filter((a) => !eaIds.has(a.examAttemptId));
    this.st.flags = this.st.flags.filter((f) => !set.has(f.userId));
    this.st.reopens = (this.st.reopens ?? []).filter((r) => !set.has(r.userId));
    this.st.grades = this.st.grades.filter((g) => !set.has(g.userId));
    this.st.history = this.st.history.filter((h) => !set.has(h.userId));
    this.st.photoSeen = this.st.photoSeen.filter((x) => !set.has(x.userId));
    return n;
  }
  private purgeAt(at: string): string { return new Date(new Date(at).getTime() + TRASH.keepDays * 86_400_000).toISOString(); }
  /** Корзина «Удалённые студенты» (как GET /t/groups/{g}/deleted-students). */
  tDeletedStudents(group: number | "all"): DeletedStudents {
    this.teacher();
    if (TRASH.autoPurge) {
      const old = this.st.users.filter((u) => u.role === "student" && u.deletedAt && this.purgeAt(u.deletedAt) < this.iso()).map((u) => u.id);
      if (old.length) { this.purgeUsers(old); this.audit("students_purge_auto", old.length); }
    }
    const rows = this.st.users.filter((u) => u.role === "student" && u.deletedAt && (group === "all" || u.groupId === group))
      .sort((a, z) => (a.deletedAt! < z.deletedAt! ? 1 : a.deletedAt! > z.deletedAt! ? -1 : a.name.last.localeCompare(z.name.last)))
      .map((u): DeletedStudent => {
        const g = this.st.groups.find((x) => x.id === u.groupId);
        const by = this.st.users.find((x) => x.id === u.deletedBy);
        const runs = this.st.runs.filter((r) => r.userId === u.id && !r.archived);
        return { id: u.id, login: u.login, name: u.name, group: g ? { id: g.id, name: g.name } : null, deletedAt: u.deletedAt!, purgeAt: this.purgeAt(u.deletedAt!),
          deletedBy: by ? `${by.name.last} ${by.name.first.slice(0, 1)}.` : null, runs: runs.length,
          closed: new Set(runs.filter((r) => r.mode === "train" && r.status === "closed").map((r) => r.workOrderId)).size };
      });
    return { rows, keepDays: TRASH.keepDays, autoPurge: TRASH.autoPurge, purgeWord: TRASH.word };
  }
  tRestoreStudents(ids: number[]): { restored: number } {
    const t = this.teacher();
    const us = this.trashTargets(ids, true);
    for (const u of us) { u.deletedAt = null; u.deletedBy = null; this.history(u.id, "student_restored", t.id); }
    this.audit("students_restore", us.length);
    return { restored: us.length };
  }
  tPurgeStudents(ids: number[], confirm: string): { purged: number } {
    this.teacher();
    if (typeof confirm !== "string" || confirm.trim().toLocaleUpperCase("ru") !== TRASH.word) throw err(400, "bad_request", `Для окончательного удаления введите слово ${TRASH.word}`, { field: "confirm" });
    const us = this.trashTargets(ids, true);
    const n = this.purgeUsers(us.map((u) => u.id));
    this.audit("students_purge", n);
    return { purged: n };
  }
  tBlockStudents(ids: number[], blocked: boolean): { updated: number; sessionsClosed: number } {
    this.teacher();
    let n = 0;
    for (const u of this.st.users) if (ids.includes(u.id) && u.role === "student" && !u.deletedAt && u.blocked !== blocked) { u.blocked = blocked; n++; }
    // активные сессии заблокированных закрываются: в демо сессия одна — она у преподавателя
    this.audit(blocked ? "block" : "unblock", n);
    return { updated: n, sessionsClosed: 0 };
  }
  private audit(what: string, n: number) { this.st.audit.push({ at: this.iso(), who: this.st.session ?? 0, what, n }); }
  history(userId: number, action: string, by: number, fields?: string[]) {
    this.st.history.push({ userId, at: this.iso(), action, by, ...(fields ? { fields } : {}) });
  }
  private fio(id: number | null): string | null {
    const u = id == null ? undefined : this.st.users.find((x) => x.id === id);
    return u ? [u.name.last, u.name.first, u.name.middle].filter(Boolean).join(" ") : null;
  }

  // ================= §12.2 карточка студента =================
  account(u: User): StudentAccount {
    const g = this.st.groups.find((x) => x.id === u.groupId);
    const hist = this.st.history.filter((h) => h.userId === u.id).slice().reverse().slice(0, 30)
      .map((h) => ({ at: h.at, action: h.action, text: h.text ?? HISTORY_TEXT[h.action] ?? h.action, by: h.by !== u.id ? this.fio(h.by) : null, fields: h.fields ?? null }));
    return {
      id: u.id, login: u.login, name: u.name, group: g ? { id: g.id, name: g.name } : null,
      blocked: u.blocked, blockedAt: null, createdAt: u.createdAt, lastLoginAt: u.lastLoginAt,
      password: { source: u.teacherPwAt != null ? "teacher" : "student",
        setAt: u.teacherPwAt ?? null, setBy: u.teacherPwAt != null ? this.fio(u.teacherPwBy) : null, resetLink: this.resetState(u.id) },
      history: hist,
    };
  }
  /** §22: пароль, который ввёл преподаватель (хранится только хеш, в ответе пароля нет) */
  async tSetPassword(userId: number, password: string): Promise<{ login: string; account: StudentAccount }> {
    const t = this.teacher();
    const u = this.studentOf(userId);
    if (typeof password !== "string" || !password) throw err(400, "bad_request", "Введите пароль или выдайте ссылку сброса", { field: "password" });
    checkNewPassword(password, "password", u.login, [u.name.last, u.name.first, u.name.middle]);   // §24
    u.pw = await pwHash(password); u.mustChange = false; u.failed = 0; u.lockedUntil = null; u.failStreak = 0;
    u.teacherPwAt = this.iso(); u.teacherPwBy = t.id;
    this.st.resets = (this.st.resets ?? []).filter((r) => r.userId !== u.id);
    this.history(u.id, "set_password", t.id);
    return { login: u.login, account: this.account(u) };
  }
  // ================= §22: одноразовая ссылка сброса, журнал подозрительных входов =================
  private resetState(userId: number): { createdAt: string; expiresAt: string } | null {
    const now = this.iso();
    const r = (this.st.resets ?? []).filter((x) => x.userId === userId && !x.usedAt && x.expiresAt > now).at(-1);
    return r ? { createdAt: r.createdAt, expiresAt: r.expiresAt } : null;
  }
  private recent(kind: SecurityEventKind, minutes: number, f: (e: SecurityEvent) => boolean): number {
    const since = new Date(this.now().getTime() - minutes * 60_000).toISOString();
    return (this.st.security ?? []).filter((e) => e.kind === kind && e.at >= since && f(e)).length;
  }
  async tResetLink(userId: number): Promise<ResetLinkT> {
    const t = this.teacher();
    const u = this.studentOf(userId);
    const by = (e: SecurityEvent) => (e.details as { by?: number }).by === t.id;
    const of = (e: SecurityEvent) => (e.details as { userId?: number }).userId === u.id;
    if (this.recent("reset_link_issued", 60, by) >= 60) throw err(429, "rate_limited", "Слишком много ссылок сброса за час. Подождите.", { retryAfterSec: 3600 });
    if (this.recent("reset_link_issued", 60, of) >= 5) throw err(429, "rate_limited", "Для этого студента уже выдано 5 ссылок за час. Подождите.", { retryAfterSec: 3600 });
    const token = resetToken();
    const at = this.iso();
    const exp = new Date(this.now().getTime() + RESET_TTL_MIN * 60_000).toISOString();
    this.st.resets = [...(this.st.resets ?? []).filter((r) => r.userId !== u.id), { sha: await sha256hex(token), userId: u.id, by: t.id, createdAt: at, expiresAt: exp, usedAt: null }];
    this.secEvent("reset_link_issued", u.id, { by: t.id, ttlMin: RESET_TTL_MIN });
    this.history(u.id, "reset_link_issued", t.id);
    return { login: u.login, token, expiresAt: exp, ttlMin: RESET_TTL_MIN, account: this.account(u) };
  }
  private async resetRow(token: string): Promise<{ r: ResetRow; u: User }> {
    if (this.recent("reset_link_bad", 10, () => true) >= 30) throw err(429, "rate_limited", "Слишком много попыток. Подожди и попробуй снова.", { retryAfterSec: 600 });
    const sha = typeof token === "string" && token.length >= 20 && token.length <= 100 ? await sha256hex(token) : "";
    const now = this.iso();
    const r = (this.st.resets ?? []).find((x) => x.sha === sha && !x.usedAt && x.expiresAt > now);
    const u = r ? this.st.users.find((x) => x.id === r.userId) : undefined;
    if (!r || !u || u.deletedAt || u.blocked) {
      this.secEvent("reset_link_bad", u?.id ?? null);
      throw err(400, "reset_invalid", "Ссылка недействительна: она уже использована, устарела или набрана с ошибкой. Попроси у преподавателя новую.");
    }
    return { r, u };
  }
  async resetInfo(token: string): Promise<{ login: string; firstName: string; expiresAt: string }> {
    const { r, u } = await this.resetRow(token);
    return { login: u.login, firstName: u.name.first, expiresAt: r.expiresAt };
  }
  async resetPassword(token: string, newPassword: string): Promise<{ user: Me }> {
    if (typeof newPassword !== "string") checkNewPassword(newPassword, "newPassword");
    const { r, u } = await this.resetRow(token);
    checkNewPassword(newPassword, "newPassword", u.login, [u.name.last, u.name.first, u.name.middle]);   // §24
    r.usedAt = this.iso();
    this.st.resets = (this.st.resets ?? []).filter((x) => x === r);
    u.pw = await pwHash(newPassword); u.mustChange = false; u.failed = 0; u.lockedUntil = null; u.failStreak = 0;
    u.teacherPwAt = null; u.teacherPwBy = null;
    this.secEvent("reset_link_used", u.id);
    this.history(u.id, "reset_link_used", u.id);
    u.lastLoginAt = this.iso();
    this.st.session = u.id;
    return { user: this.me(u) };
  }
  tSecurityLog(group: number | "all", days = 7): SecurityLog {
    this.teacher();
    const since = new Date(this.now().getTime() - Math.min(90, Math.max(1, days)) * 86400_000).toISOString();
    const out: SecurityEvent[] = [];
    for (const e of (this.st.security ?? []).slice().reverse()) {
      if (e.at < since) continue;
      const uid = (e.details as { userId?: number | null }).userId ?? null;
      const u = uid != null ? this.st.users.find((x) => x.id === uid) : undefined;
      if (uid != null && (!u || u.role !== "student" || (group !== "all" && u.groupId !== group))) continue;
      if (uid == null && !["ip_many_logins", "rate_limited", "login_unknown", "reset_link_bad"].includes(e.kind)) continue;
      const g = u ? this.st.groups.find((x) => x.id === u.groupId) : undefined;
      const { userId: _u, by: _b, ...rest } = e.details as Record<string, unknown>;
      out.push({ ...e, text: SEC_TEXT[e.kind], details: rest,
        student: u ? { id: u.id, login: u.login, name: u.name, group: g ? { id: g.id, name: g.name } : null } : null });
      if (out.length >= 500) break;
    }
    return { events: out, kinds: { ...SEC_TEXT }, days };
  }
  async tUpdateStudent(userId: number, patch: StudentPatch & { name?: Partial<Name> }): Promise<{ account: StudentAccount; changed: string[] }> {
    const t = this.teacher();
    const u = this.studentOf(userId);
    const p: StudentPatch = { ...patch, ...(patch.name ?? {}) };
    const changed: string[] = [];
    const next = { ...u.name };
    for (const k of ["last", "first"] as const) {
      if (p[k] === undefined) continue;
      const v = namePart(String(p[k] ?? ""), `name.${k}`, k === "last" ? "Фамилия" : "Имя")!;   // §24
      if (v !== u.name[k]) { next[k] = v; changed.push(k); }
    }
    if (p.middle !== undefined) {
      const v = namePart(p.middle ?? "", "name.middle", "Отчество", false);   // §24
      if (v !== u.name.middle) { next.middle = v; changed.push("middle"); }
    }
    let login = u.login;
    if (p.login !== undefined) {
      const lg = String(p.login ?? "").trim();
      if (!LOGIN_RX.test(lg)) throw err(400, "bad_request", "Логин: 3–40 символов, латиница, цифры, точка, дефис, подчёркивание", { field: "login" });
      if (lg !== u.login) {
        const other = this.byLogin(lg);
        if (other && other.id !== u.id) throw err(409, "conflict", `Логин «${lg}» уже занят — придумай другой`, { field: "login" });
        login = lg; changed.push("login");
      }
    }
    let groupId = u.groupId;
    if (p.group !== undefined) {
      if (!isGroup(String(p.group))) throw err(400, "bad_request", "Группа — две пары цифр через дефис, например 52-55", { field: "group" });
      const g = this.groupByName(String(p.group));
      if (!g) throw err(404, "not_found", `Группы ${p.group} нет. Создайте её в кабинете`);
      if (g.id !== u.groupId) { groupId = g.id; changed.push("group"); }
    }
    let blocked = u.blocked;
    if (p.blocked !== undefined) {
      if (typeof p.blocked !== "boolean") throw err(400, "bad_request", "blocked — true или false", { field: "blocked" });
      if (p.blocked !== u.blocked) { blocked = p.blocked; changed.push("blocked"); }
    }
    if (login !== u.login) for (const c of this.bank.chapters) await this.variant(u, c.id); // вариант считается от логина — закрепить
    u.name = next; u.login = login; u.groupId = groupId; u.blocked = blocked;
    if (changed.length) this.history(u.id, "student_update", t.id, changed);
    return { account: this.account(u), changed };
  }

  // ================= §12.3 профиль с оценками =================
  private baseRun(u: User, woId: string): Run | undefined {
    const runs = this.liveRuns(u).filter((r) => r.mode === "train" && r.workOrderId === woId).sort((a, z) => a.id - z.id);
    return runs.find((r) => r.status === "closed") ?? runs[runs.length - 1];
  }
  private woProfile(u: User, w: BankChapter["workOrders"][number]): WorkOrderProfile {
    const run = this.baseRun(u, w.id);
    const st = run ? this.runState(run) : null;
    // §27: задания этого прохождения с номерами, как их видел студент; не начата — пусто
    const keys = run ? [...new Set(run.items.map((it) => it.taskKey))].filter((k) => this.bank.tasks[k]) : [];
    const tasks = keys.map((key, i) => {
      const t = this.task(key);
      const atts = run ? this.st.attempts.filter((a) => a.runId === run.id && a.taskKey === key && a.answeredAt).sort((a, z) => a.id - z.id) : [];
      const ok = atts.filter((a) => a.result === "correct");
      const first = atts.length ? atts[0]!.result === "correct" : null;
      const pct = first == null ? null : first ? 100 : 0;
      return { key, no: i + 1, title: t.title, type: t.type, status: (ok.length ? "closed" : atts.length ? "in_progress" : "not_started") as WorkOrderCard["status"],
        attempts: atts.length, firstTry: first, firstTryPct: pct, passed: ok.length > 0, grade: ok.length ? gradeFor(pct) : null,
        closedAt: ok[0]?.answeredAt ?? null, ...(t.mandatory ? { mandatory: true } : {}) };
    });
    const closed = run?.status === "closed";
    const ftp = st?.firstTryPct ?? null;
    return { id: w.id, no: w.no, title: w.title, status: closed ? "closed" : run ? "in_progress" : "not_started",
      solved: tasks.filter((x) => x.passed).length, total: tasks.length || this.perRun(w), returns: st?.returns ?? 0, firstTryPct: ftp,
      passed: closed, grade: closed ? gradeFor(ftp) : null, closedAt: closed ? run!.closedAt : null, lectureId: w.lectureId ?? null, tasks,
      time: this.workTime(run) };
  }
  private chapterProfile(u: User, ch: BankChapter): ChapterProfile {
    const wos = this.woWithTasks(ch).map((w) => this.woProfile(u, w));
    const exams = this.st.examAttempts.filter((e) => e.userId === u.id && e.chapterId === ch.id && e.result);
    const passPct = DEMO_RULES.admitPct;
    let attestation: ChapterProfile["attestation"] = { attempts: 0, scorePct: null, grade: null, admitted: null, passPct, finishedAt: null, examAttemptId: null, actId: null, oral: null, time: null };
    if (exams.length) {
      const best = exams.slice().sort((a, z) => (z.result!.scorePct - a.result!.scorePct) || (a.id - z.id))[0]!;
      const pct = best.result!.scorePct;
      attestation = { attempts: exams.length, scorePct: pct, grade: gradeFor(pct), admitted: pct >= passPct, passPct, finishedAt: best.finishedAt,
        examAttemptId: best.id, actId: best.actId, oral: best.oralOk == null ? null : { ok: best.oralOk, comment: best.oralComment },
        time: this.workTime(this.st.runs.find((x) => x.id === best.runId), best.finishedAt) };
    }
    const passed = wos.length > 0 && wos.every((w) => w.passed) && attestation.admitted === true;
    const fin = this.finalFor(u, ch);   // §26: итог 20/30/50
    const auto = fin.status === "ready" && /^\d$/.test(fin.grade ?? "") ? Number(fin.grade) as Grade : null;
    const m = this.st.grades.find((g) => g.userId === u.id && g.chapterId === ch.id);
    const manual = m ? { grade: m.grade, comment: m.comment, at: m.at, by: this.fio(m.by), label: "выставлено преподавателем" } : null;
    const endless = this.liveRuns(u).filter((r) => r.mode === "endless" && r.chapterId === ch.id);
    const closedE = endless.filter((r) => r.status === "closed").map((r) => r.closedAt!).sort();
    return { id: ch.id, no: ch.no, title: ch.title, workOrders: wos,
      endless: { rounds: endless.length, closedRounds: closedE.length, lastClosedAt: closedE[closedE.length - 1] ?? null },
      attestation, final: fin,
      total: { workOrdersPassed: wos.filter((w) => w.passed).length, workOrdersTotal: wos.length, passed,
        completedAt: this.firstPassed(u, ch.id)?.finishedAt ?? null, autoGrade: auto, manual, status: fin.status,
        grade: fin.status === "annulled" ? null : manual ? manual.grade : auto,
        source: fin.status === "annulled" ? "annulled" : manual ? "teacher" : auto ? "auto" : null } };
  }
  profile(u: User): StudentProfile {
    const g = this.st.groups.find((x) => x.id === u.groupId);
    return { student: { id: u.id, login: u.login, name: u.name, group: g ? { id: g.id, name: g.name } : null },
      rules: DEMO_RULES, chapters: this.bank.chapters.map((c) => this.chapterProfile(u, c)) };
  }
  async myProfile(): Promise<{ profile: StudentProfile }> { const u = this.sessionUser(); await this.settle([u.id]); return { profile: this.profile(u) }; }
  async tStudentProfile(userId: number): Promise<{ profile: StudentProfile }> { const u = this.studentOf(userId); await this.settle([u.id]); return { profile: this.profile(u) }; }
  tSetGrade(userId: number, chapterId: string, grade: Grade | null, comment?: string): { profile: StudentProfile } {
    const t = this.teacher();
    const u = this.studentOf(userId);
    const ch = this.chapterOf(chapterId);
    if (grade !== null && ![2, 3, 4, 5].includes(grade as number)) throw err(400, "bad_request", "Оценка — 2, 3, 4 или 5 (null — снять)", { field: "grade" });
    this.st.grades = this.st.grades.filter((g) => !(g.userId === u.id && g.chapterId === ch.id));
    if (grade !== null) this.st.grades.push({ userId: u.id, chapterId: ch.id, grade, comment: comment?.trim() || null, by: t.id, at: this.iso() });
    this.history(u.id, "grade_set", t.id);
    return { profile: this.profile(u) };
  }

  // ================= §12.4 лекции =================
  lectures(): { chapters: LectureChapter[] } {
    this.sessionUser();
    return { chapters: this.bank.lectureChapters ?? [] };
  }
  lecture(id: string): { lecture: Lecture } {
    this.sessionUser();
    const l = this.bank.lectures?.[id];
    if (!l) throw err(404, "not_found", "Нет такой лекции");
    return { lecture: l };
  }
}

const TR: Record<string, string> = { а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "kh", ц: "ts", ч: "ch", ш: "sh", щ: "shch", ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya" };
export function translit(s: string): string {
  return [...s.toLowerCase()].map((c) => TR[c] ?? c).join("").replace(/[^a-z0-9.]/g, "");
}

/** Распиновка: текст ступени ТАКТ и что показать (зеркало server/play.py pinout_feedback). Верная распиновка не раскрывается;
 *  какие контакты неверны — со 2-й ступени. */
type PinKey = { pinRows?: Record<string, number>; pinCols?: Record<string, number>; connRows?: number; connCols?: number };
export function pinoutFeedback(d: PinoutDetail, level: number, takt1?: string, key?: PinKey): { text: string; view: PinoutDetail & { row?: number; span?: [number, number] } } {
  if (d.result) return { text: (d.text || "Неверно.") + (takt1 ? ` ${takt1}` : ""), view: { result: d.result, text: d.text ?? "", pins: d.pins ?? [] } };
  let text = `Неверно ${(d.total ?? 0) - (d.right ?? 0)} из ${d.total ?? 0} контактов.` + (takt1 ? ` ${takt1}` : "");
  const view: PinoutDetail & { row?: number; span?: [number, number] } = { right: d.right ?? 0, total: d.total ?? 0 };
  const w0 = d.wrong?.[0];
  const rows = key?.pinRows ?? {}, col = key?.pinCols?.[String(w0)], n = key?.connCols ?? 0;
  if (level >= 2 && w0 != null && String(w0) in rows) {
    view.row = rows[String(w0)];
    if (key?.connRows === 1 && col != null && n >= 4) {   // однорядный: ряд один — подсказка «половина»
      const half = Math.floor(n / 2), left = col < half;   // столбцы с 0
      view.span = left ? [0, half - 1] : [half, n - 1];
      text += ` Первая ошибка — в ${left ? "левой" : "правой"} половине разъёма (подсвечена).`;
    } else text += ` Первая ошибка — в ${view.row! + 1}-м ряду сверху (подсвечен).`;
  }
  return { text, view };
}

/** §26: строка истории устного ответа (= teacher.oral_hist_text сервера). */
export function oralHistText(chNo: number, to: { points: number | null; noAnswer: boolean } | null, counted: number | null, max = 5): string {
  const where = ` (глава ${chNo})`;
  if (!to) return `Устный ответ${where}: отметка снята — ждёт устного ответа`;
  if (to.noAnswer) return `Устный ответ${where}: не ответил — результаты главы аннулированы`;
  let t = `Устный ответ${where}: ${to.points} из ${max}`;
  if (counted != null && to.points != null && counted < to.points) t += `, учтено ${counted} (не выше лаб и аттестации)`;
  return t;
}
/** §26.4: устные оценки хранилища демо до перехода на баллы (enteredPct 0..100) → балл по порогам (как миграция v10 сервера).
 *  Прежний процент остаётся в legacyPct; история не переписывается (в ней прежние «90 %» — так и было). */
export function migrateOralPoints(st: Store, bank: DemoBank): void {
  const g = loadGrading(bank.grading);
  for (const o of st.orals ?? []) {
    if (o.enteredPct === undefined) continue;
    o.legacyPct = o.enteredPct;
    o.enteredPoints = o.noAnswer ? null : pctToPoints(g, o.enteredPct);
    delete o.enteredPct;
  }
}
/** §26: «Устно» ведомости по главам из final (= journal.oral_model сервера). */
export function oralModel(parts0: { cid: string; no: number; title: string; fin: ChapterFinal }[]): JOral {
  const parts = parts0.map(({ cid, no, title, fin }) => ({ chapter: cid, no, title: `Глава ${no}. ${title}`, status: fin.oral.status,
    enteredPoints: fin.oral.enteredPoints, countedPoints: fin.oral.countedPoints, capped: fin.oral.capped, labPct: fin.labPct, examPct: fin.examPct,
    labPoints: fin.oral.labPoints, examPoints: fin.oral.examPoints, at: fin.oral.at, by: fin.oral.by }));
  if (parts.some((p) => p.status === "no_answer")) return { score: null, text: NO_ORAL, parts };
  if (!parts.length || parts.some((p) => p.status !== "graded")) return { score: null, text: null, parts };
  const v = parts.map((p) => p.countedPoints!);
  return { score: v.reduce((a, b) => a + b, 0) / v.length, text: null, parts };
}

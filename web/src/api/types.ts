// Типы JSON API — зеркало CONTRACT.md §4. Меняется только вместе с контрактом.
// Экраны знают только интерфейс Api; режим (демо/колледж) — внутри mock.ts / http.ts.

export type Role = "student" | "teacher" | "admin";
export type Name = { last: string; first: string; middle: string | null };
export type Me = { id: number; login: string; role: Role; name: Name; group: { id: number; name: string } | null; mustChangePassword: boolean };

export type TaskType = "T01" | "T02" | "T03" | "T04" | "T05" | "T06" | "T08" | "T11" | "T17" | "Q";
export type Engine = "find" | "label" | "diag" | "choice" | "match" | "input" | "uart";
export type LectureRef = { label: string; url: string | null };
export type Mode = "train" | "endless" | "exam";
export type WoStatus = "not_started" | "in_progress" | "closed";

export type ChapterCard = {
  id: string; no: number; title: string; room: string;
  state: "open" | "locked" | "soon"; progressPct: number;
  /** §11.3: дата «допуск получен» (аттестация ≥ passPct) или null */
  completedAt?: string | null;
  attestation: { available: boolean; passed: boolean | null; scorePct: number | null;
    /** последняя попытка аттестации и её акт (для «История актов» и перехода к итогу) */
    examAttemptId?: number | null; actId?: number | null };
};
export type WorkOrderCard = {
  id: string; no: string; title: string; client: string; request: string; types: string[];
  taskCount: number; status: WoStatus; correct: number; total: number; returns: number; firstTryPct: number | null;
  /** §11.3: дата и время закрытия наряда */
  closedAt?: string | null;
  /** текущий (не архивный) run наряда — для «Сбросить наряд» в кабинете */
  runId?: number | null;
};
export type ChapterDetail = ChapterCard & {
  pk: string[];
  /** вариант студента по главе (1..100) */
  variant?: number;
  sections: { id: string; no: string; title: string; lecture: LectureRef | null; workOrders: WorkOrderCard[] }[];
};
export type RunState = {
  id: number; mode: Mode; workOrderId: string | null; chapterId: string; status: "in_progress" | "closed";
  position: number; total: number; correct: number; returns: number; firstTryPct: number | null; variant: number;
};
export type Credit = { title: string; author: string; license: string; licenseUrl: string; sourceUrl: string };
export type PhotoView = { id: string; src: string; width: number; height: number; caption: string; credit: Credit };
export type Pt = { x: number; y: number };
export type Option = { id: string; text: string };

// payload по движкам (§4.5) — без ответов
export type PayloadFind = { mode: "single" | "all" };
export type PayloadLabel = { zones: { id: string; poly: [number, number][] }[]; labels: Option[] };
export type PayloadDiag = {
  client: { name: string; request: string; specs?: string };
  points: { id: string; label: string; at?: Pt }[]; causes: Option[]; actions: Option[];
};
export type PayloadChoice = { options: Option[]; multiple: boolean };
export type PayloadMatch = { left: Option[]; right: Option[] };
export type PayloadInput = { kind: "number" | "text" | "hex"; unit: string | null };
export type PayloadUart = { format: "8N1"; bits: (0 | 1)[]; ask: "hex" };
export type Payload = PayloadFind | PayloadLabel | PayloadDiag | PayloadChoice | PayloadMatch | PayloadInput | PayloadUart;

export type Response =
  | { marks: Pt[] } | { assign: Record<string, string> } | { cause: string; action: string }
  | { selected: string[] } | { pairs: Record<string, string> } | { value: string };

export type AttemptView = {
  id: number; runId: number; mode: Mode; isReturn: boolean;
  task: { key: string; no: number; of: number; type: TaskType; engine: Engine; level: string; pk: string[]; title: string; sub: string | null };
  variant: number; bankVersion: string; hintLevel: 0 | 1 | 2 | 3; photo: PhotoView | null; payload: Payload;
};
export type ActionKind = "click" | "unmark" | "assign" | "select" | "input" | "zoom" | "inspect";
export type Action = { seq: number; kind: ActionKind; tMs: number; x?: number; y?: number; zoom?: number; data?: object };
export type AnswerResult = {
  result: "correct" | "wrong" | "partial"; score: number; errorCode: string | null;
  feedback: {
    level: 0 | 1 | 2 | 3; text: string;
    marks?: { index: number; verdict: "hit" | "miss"; zoneName: string }[];
    focus?: { x: number; y: number; w: number; h: number };
    lecture?: LectureRef;
  };
  retry: { attemptId: number; hintLevel: 1 | 2 } | null;
  requeued: boolean; run: RunState; replayed?: true;
};
export type ExamAccepted = { accepted: true; run: RunState };
export type Fact = { pointId: string; label: string; text: string; norm: boolean; extra: string | null };
export type EventKind = "tab_hidden" | "tab_visible" | "copy" | "paste";

export type ExamAttemptState = { id: number; runId: number; chapterId: string; total: number; answered: number; startedAt: string; closesAt: string; timePerTaskSec: number | null };
export type ExamResult = { scorePct: number; correct: number; total: number; passPct: number; passed: boolean; wrong: { no: number; lecture: LectureRef | null }[]; actId: number | null;
  /** §11.6: дата аттестации и id попытки (для устной защиты) */
  finishedAt?: string | null; examAttemptId?: number;
  /** (демо) старое имя даты; читать finishedAt ?? at */
  at?: string; oral?: Act["oral"] };
export type Act = {
  id: number; code: string; student: Name; group: string; chapter: string; date: string; variant: number; scorePct: number;
  workOrders: { no: string; title: string; firstTryPct: number | null }[];
  oral: { questions: string[]; ok: boolean | null; comment: string | null };
};

// преподаватель (§4.4)
export type StudentRef = { id: number; login: string; name: Name; variant: number;
  /** §11: группа, блокировка, последний вход */
  group?: { id: number; name: string } | null; blocked?: boolean; lastLoginAt?: string | null };
export type Cell = { status: WoStatus | "passed" | "failed"; firstTryPct: number | null; correct: number; total: number; flags: number;
  /** §11.3: дата закрытия наряда / сдачи аттестации */
  closedAt?: string | null; scorePct?: number | null;
  /** §11.7: ячейка задания — число попыток и последняя дата */
  attempts?: number; lastAt?: string | null };
/** §11.7: область проверки единого кабинета (глава → наряд → задание, период по Москве ГГГГ-ММ-ДД). */
export type Scope = { chapter: string; wo?: string | null; task?: string | null; from?: string | null; to?: string | null };
export type ScopeLevel = "chapter" | "wo" | "task";
export type TaskStat = { attempts: number; firstTry: boolean | null; correct: number; lastResult: AnswerResult["result"] | null;
  lastAnswer: string | null; lastAt: string | null; lastAttemptId: number | null; solvedAt: string | null; hintMax: number };
export type Outline = {
  chapters: { id: string; no: number; title: string; available: boolean;
    workOrders: { id: string; no: string; title: string; tasks: { key: string; no: number; title: string; type: TaskType; engine: Engine }[] }[] }[];
  soon: { no: number; title: string }[];
};
export type GroupTable = {
  columns: { id: string; no: string; title: string; kind: "wo" | "attestation" | "task"; type?: TaskType }[];
  /** §11.7 */
  level?: ScopeLevel; scope?: Scope & { level: ScopeLevel };
  /** §11.6: мои группы для фильтра и число строк */
  groups?: { id: number; name: string }[]; total?: number;
  rows: { student: StudentRef; cells: Record<string, Cell>; flags: number;
    /** §11.6: группа, блокировка, последний вход — на уровне строки; % главы, «Пройдено» (допуск) */
    group?: { id: number; name: string }; blocked?: boolean; lastLoginAt?: string | null;
    progressPct?: number; completedAt?: string | null; actState?: "none" | "ready" | "defended" | "failed";
    /** §11.7: уровень «задание» */
    task?: TaskStat }[];
};
export type AttemptRow = {
  id: number; taskKey: string; label: string; mode: Mode; attemptNo: number; isReturn: boolean;
  result: AnswerResult["result"]; errorCode: string | null; hintLevel: number;
  shownAt: string; answeredAt: string; durationMs: number; variant: number;
};
export type FlagRow = { kind: "tab_hidden" | "copy" | "paste" | "too_fast" | "spray" | "same_errors" | "two_devices"; at: string; count: number; attemptId: number | null };
export type AttemptDetail = AttemptRow & {
  task: AttemptView["task"]; photo: PhotoView | null;
  zones: { id: string; name: string; poly: [number, number][]; target: boolean }[];
  payload: Payload; response: Response; answer: object;
  actions: (Action & { zoneName: string | null })[];
  neighbors: { prevId: number | null; nextId: number | null };
};
export type RegisterBody = { group: string; last: string; first: string; middle: string | null; login: string; password: string };
export type FrequentError = { taskKey: string; label: string; wrongStudents: number; totalStudents: number; top: { label: string; count: number }[] };

/** Строка главы → область; пустые поля области не передаются. */
export function toScope(s: Scope | string): Scope { return typeof s === "string" ? { chapter: s } : s; }
export function scopeQuery(s: Scope | string): Record<string, string> {
  const sc = toScope(s);
  const q: Record<string, string> = { chapter: sc.chapter };
  if (sc.task) q.task = sc.task; else if (sc.wo) q.wo = sc.wo;
  if (sc.from) q.from = sc.from;
  if (sc.to) q.to = sc.to;
  return q;
}

export type ErrorCode =
  | "bad_request" | "unauthorized" | "bad_credentials" | "forbidden" | "csrf" | "must_change_password"
  | "not_found" | "conflict" | "locked" | "code_invalid" | "not_implemented" | "internal" | "network" | "blocked";

export class ApiError extends Error {
  readonly status: number;
  readonly code: ErrorCode;
  readonly extra: Record<string, unknown>;
  constructor(status: number, code: ErrorCode, message: string, extra: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.extra = extra;
  }
}

/** Единый интерфейс к «серверу». HttpApi — настоящий сервер колледжа, MockApi — сервер в браузере (демо). */
export interface Api {
  readonly mode: "demo" | "college";
  // 4.1
  /** §11.1: group = "52-55" для студента, null — вход преподавателя */
  login(group: string | null, login: string, password: string): Promise<{ user: Me }>;
  register(body: RegisterBody): Promise<{ user: Me }>;
  logout(): Promise<{ ok: true }>;
  me(): Promise<{ user: Me } | null>;
  changePassword(oldPassword: string, newPassword: string): Promise<{ ok: true }>;
  // 4.2
  chapters(): Promise<{ chapters: ChapterCard[] }>;
  chapter(chapterId: string): Promise<{ chapter: ChapterDetail }>;
  startWorkOrder(woId: string): Promise<{ run: RunState }>;
  startEndless(chapterId: string): Promise<{ run: RunState }>;
  run(runId: number): Promise<{ run: RunState }>;
  next(runId: number): Promise<{ attempt: AttemptView } | { done: true; run: RunState }>;
  answer(attemptId: number, response: Response, actions: Action[]): Promise<AnswerResult | ExamAccepted>;
  inspect(attemptId: number, pointId: string): Promise<{ fact: Fact }>;
  events(runId: number, events: { kind: EventKind; at: string; data?: object }[]): Promise<{ ok: true }>;
  // 4.3
  attestationJoin(code: string): Promise<{ exam: ExamAttemptState }>;
  attestationFinish(examAttemptId: number): Promise<{ result: ExamResult }>;
  attestation(examAttemptId: number): Promise<{ exam: ExamAttemptState; result: ExamResult | null }>;
  act(actId: number): Promise<{ act: Act }>;
  // 4.4
  tGroups(): Promise<{ groups: { id: number; name: string; specialty: string; students: number; online: number; blocked?: number }[] }>;
  /** §11.6: создать группу «NN-NN» и привязать к себе */
  tCreateGroup(name: string): Promise<{ group: { id: number; name: string } }>;
  /** groupId = "all" — все группы преподавателя (§11.2) */
  tGroupTable(groupId: number | "all", scope: Scope | string): Promise<GroupTable>;
  /** §11.7: дерево глав/нарядов/заданий для панели области */
  tOutline(): Promise<Outline>;
  tStudent(userId: number, scope: Scope | string): Promise<{ student: StudentRef; workOrders: WorkOrderCard[]; attempts: AttemptRow[]; flags: FlagRow[]; exams: ExamResult[];
    group?: { id: number; name: string }; blocked?: boolean; lastLoginAt?: string | null; completedAt?: string | null; scope?: Scope }>;
  tAttempt(attemptId: number): Promise<{ attempt: AttemptDetail }>;
  tFrequentErrors(groupId: number | "all", scope: Scope | string): Promise<{ rows: FrequentError[]; scope?: Scope }>;
  tExportUrl(groupId: number | "all", scope: Scope | string, kind: "grades" | "attempts", ids?: number[]): string;
  /** §11.4–11.5 */
  tDeleteStudents(ids: number[]): Promise<{ deleted: number }>;
  /** Только демо: CSV собирается в браузере вместо ссылки tExportUrl. */
  tExportFile?(groupId: number | "all", scope: Scope | string, kind: "grades" | "attempts", ids?: number[]): Promise<Blob>;
  /** Только демо: стереть прогресс этого браузера. */
  resetDemo?(): Promise<void>;
  tBlockStudents(ids: number[], blocked: boolean): Promise<{ updated: number; sessionsClosed?: number }>;
  tResetPassword(userId: number): Promise<{ login: string; tempPassword: string }>;
  tAttestationCode(body: { groupId: number; chapterId: string; minutes?: number; maxAttempts?: number }): Promise<{ examId: number; code: string; closesAt: string }>;
  tActCheck(code: string): Promise<{ valid: boolean; act?: Act }>;
  tOral(examAttemptId: number, ok: boolean, comment?: string): Promise<{ ok: true }>;
  tResetRun(runId: number): Promise<{ ok: true }>;
  tSetVariant(userId: number, chapterId: string, variant: number): Promise<{ ok: true }>;
  tAddStudents(groupId: number, students: { last: string; first: string; middle?: string }[]): Promise<{ created: { id: number; login: string; tempPassword: string }[] }>;
}

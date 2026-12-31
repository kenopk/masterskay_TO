// Типы JSON API — зеркало CONTRACT.md §4, §11, §12. Меняется только вместе с контрактом.
// Экраны знают только интерфейс Api; режим (демо/колледж) — внутри mock.ts / http.ts.

export type Role = "student" | "teacher" | "admin";
export type Name = { last: string; first: string; middle: string | null };
export type Me = { id: number; login: string; role: Role; name: Name; group: { id: number; name: string } | null; mustChangePassword: boolean;
  /** §12.2: вошёл паролем, который задал преподаватель — предложить (не требовать) сменить */
  passwordFromTeacher?: boolean };

export type TaskType = "T01" | "T02" | "T03" | "T04" | "T05" | "T06" | "T08" | "T11" | "T17" | "T20" | "T21" | "T22" | "T23" | "T24" | "T25" | "T26" | "T27" | "T28" | "T29" | "T30" | "T31" | "T32" | "T33" | "T34" | "T35" | "Q";
export type Engine = "find" | "label" | "diag" | "choice" | "match" | "input" | "uart" | "series" | "order" | "uartbuild" | "pinout"
  | "wire" | "slider" | "logic" | "scope" | "place" | "pinpick";   // раунд B 30.12 — §20
/** §12.4: lectureId/anchor — открыть лекцию на нужном пункте (GET /lectures/{lectureId}, раздел с id = anchor) */
export type LectureRef = { label: string; url: string | null; lectureId?: string | null; anchor?: string | null };
export type Mode = "train" | "endless" | "exam";
export type WoStatus = "not_started" | "in_progress" | "closed";

/** правка 30.12: вырезка предмета для цифры главы: где стоит (доли размера цифр) и подпись с лицензией */
export type HeaderPhoto = {
  src: string;
  fit: { x: number; y: number; h: number; rotate: number; band?: [number, number, number, number] };
  credit: { title?: string; author: string; license: string; licenseUrl?: string; sourceUrl?: string };
};
/** правка 30.12: работы главы слиты — карта переноса (миграция прогресса, CONTRACT §23.1) */
export type ChapterMerge = { id: string; workOrders: Record<string, string>; tasks: Record<string, string>; old?: Record<string, { no?: string; title?: string }> };
export type ChapterCard = {
  id: string; no: number; title: string; room: string;
  state: "open" | "locked" | "soon"; progressPct: number;
  /** §12.6: глава — черновик на проверку заказчика (текст пометки) / открыта без допуска */
  draft?: string | null; preview?: boolean;
  /** правка 30.12: предмет в крупной цифре шапки главы (null — общий модуль DDR4), CONTRACT §23.3 */
  headerPhoto?: HeaderPhoto | null;
  /** §11.3: дата «допуск получен» (аттестация ≥ passPct) или null */
  completedAt?: string | null;
  attestation: { available: boolean; passed: boolean | null; scorePct: number | null;
    /** последняя попытка аттестации и её акт (для «История актов» и перехода к итогу) */
    examAttemptId?: number | null; actId?: number | null;
    /** §14.3/§26: расписание аттестации для этой группы (по времени сервера); без правила — locked без даты («откроет преподаватель») */
    access?: Access;
    /** §26: id начатой и не сданной аттестации (продолжить) */
    inProgress?: number | null };
};
/** §14.3: доступ к работе сейчас по расписанию преподавателя: open — открыта; locked — откроется opensAt; closed — закрыта
 *  (closesAt — с какого момента). Время ISO UTC, людям — ДД.ММ.ГГГГ ЧЧ:ММ по Москве (core/msk.ts). */
export type Access = { state: "open" | "locked" | "closed"; opensAt: string | null; closesAt: string | null };
/** §14.2: «Пройти работу заново»: использовано, лимит (по умолчанию 3, меняет преподаватель), осталось, можно ли сейчас. */
export type Retake = { used: number; limit: number; left: number; available: boolean };
/** §17: работа закрыта — с первой попытки решено ≥ lockPct %; открыть снова может только преподаватель (reopens — сколько раз). */
export type WoLock = { locked: boolean; scorePct: number | null; lockedAt: string | null; lockPct: number; reopens: number;
  reopenedAt: string | null; reopenedBy: string | null;
  /** правка 30.12: обязательные вопросы последнего закрытого прохождения; needMandatory — ≥ lockPct % по обычным,
   *  но обязательные не все с первой попытки (работа не зачтена, «Пройти заново») */
  mandatory?: MandatorySummary; needMandatory?: boolean };
/** правка 30.12: студент в корзине «Удалённые студенты»; purgeAt — «хранится до» (срок config.TRASH_KEEP_DAYS) */
export type DeletedStudent = { id: number; login: string; name: Name; group: { id: number; name: string } | null; deletedAt: string; purgeAt: string;
  deletedBy: string | null; runs: number; closed: number };
export type DeletedStudents = { rows: DeletedStudent[]; keepDays: number; autoPurge: boolean; purgeWord: string };
/** правка 30.12: обязательные вопросы прохождения (номера — номера заданий в работе); ok — все с первой попытки */
export type MandatorySummary = { total: number; firstOk: number; solved: number; failed: number[]; todo: number[]; ok: boolean; nos: number[] };
/** §17: журнал «Открыть снова» */
export type ReopenRow = { at: string; student: StudentRef | { id: number; login: string; name: Name }; group: string; wo: { id: string; no: string; title: string };
  scorePct: number | null; by: string | null; reason?: string | null };
/** §17: пара студентов и сколько раз их неверные ответы совпали; high — «цепочка» (≥ chainMin) */
export type CoincidencePair = { a: { id: number; login: string; name: Name }; b: { id: number; login: string; name: Name }; count: number; tasks: string[]; high: boolean };
/** §17: одинаковые неверные ответы одногруппников на одно задание за короткое время */
export type Coincidence = { taskKey: string; label: string; group: string; answer: string; mode: "train" | "endless" | "exam";
  first: string; last: string; count: number; students: { id: number; login: string; name: Name; at: string; attemptId: number; /** §25 */ place?: string }[] };
export type WoPass = { no: number; status: "in_progress" | "closed"; startedAt: string; closedAt: string | null; firstTryPct: number | null };
export type WorkOrderCard = {
  id: string; no: string; title: string; client: string; request: string; types: string[];
  /** §27: taskCount — заданий за прохождение (perRun, обычно 100); bankCount — заданий в базе работы */
  taskCount: number; bankCount?: number; status: WoStatus; correct: number; total: number; returns: number; firstTryPct: number | null;
  /** правка 30.12: сколько в работе обязательных вопросов */
  mandatoryCount?: number;
  /** §11.3: дата и время закрытия работы */
  closedAt?: string | null;
  /** текущий (не архивный) run работы — для «Сбросить работу» в кабинете */
  runId?: number | null;
  /** §12.4: лекция работы (работа 1.3 ↔ лекция 1.3) или null — кнопка «Лекция» */
  lectureId?: string | null;
  /** §12.6: в работе есть задания-черновики */
  draft?: boolean;
  /** §14.3: открыт / откроется / закрыт */
  access?: Access;
  /** §14.2: номер текущего (последнего) прохождения: 0 — не начат, 1 — первое, 2.. — «Пройти заново»; все прохождения */
  pass?: number; retake?: Retake; passes?: WoPass[];
  /** §17: закрыта на 80 % */
  lock?: WoLock;
};
export type ChapterDetail = ChapterCard & {
  pk: string[];
  /** вариант студента по главе (1..100) */
  variant?: number;
  /** §12.6: есть ли тренировка и аттестация (у черновых глав пока нет) */
  hasEndless?: boolean; hasAttestation?: boolean;
  sections: { id: string; no: string; title: string; lecture: LectureRef | null; workOrders: WorkOrderCard[] }[];
};
export type RunState = {
  id: number; mode: Mode; workOrderId: string | null; chapterId: string; status: "in_progress" | "closed";
  position: number; total: number; correct: number; returns: number; firstTryPct: number | null; variant: number;
  /** §13.1: состояние каждого номера задания (навигация Назад/Вперёд) */
  slots?: Slot[];
  /** §13.2: таймер (остаток по времени сервера) или null — без ограничения */
  timer?: Timer | null;
  /** §14.2: номер прохождения работы (1 — первое, 2.. — «Пройти заново») */
  pass?: number;
  /** правка 30.12: обязательные вопросы (нет — в работе их нет) */
  mandatory?: MandatorySummary;
};
/** §13.1: solved — решено верно (закрыто); retry — была ошибка, ответить заново; draft — ответ выбран, не проверен;
 *  answered — (аттестация) ответ есть; todo — без ответа. В аттестации верно/неверно до сдачи не раскрывается. */
export type SlotStatus = "todo" | "draft" | "retry" | "solved" | "answered";
export type Slot = { no: number; status: SlotStatus;
  /** правка 30.12: обязательный вопрос; firstOk — решён с первой попытки (null — ещё не отвечен) */
  mandatory?: boolean; firstOk?: boolean | null;
  /** §28: текстовый вопрос (выбор ответа / ввод) — пока на него нет ответа (хоть неверного), работу не закончить */
  text?: boolean };
/** §13.2: leftSec — остаток на момент ответа сервера (клиент досчитывает по performance.now(), часы браузера не важны). */
export type Timer = { limitMin: number | null; startedAt: string; deadline: string; serverNow: string; leftSec: number | null;
  over: boolean; overMin: number; finishedAt: string | null };
/** §13.2: время выполнения для преподавателя и профиля. */
export type WorkTime = { startedAt: string | null; finishedAt: string | null; spentMin: number | null; limitMin: number | null; overMin: number; timeUp: boolean };
export type TimeLimitRow = { kind: "wo" | "exam"; target: string; no: string; title: string; minutes: number | null;
  defaultMinutes: number | null; effective: number | null; source: "group" | "default" | null };
export type TimeLimits = { group: { id: number; name: string } | null; chapter: { id: string; no: number; title: string }; rows: TimeLimitRow[]; maxMinutes: number };
export type Credit = { title: string; author: string; license: string; licenseUrl: string; sourceUrl: string };
export type PhotoView = { id: string; src: string; width: number; height: number; caption: string; credit: Credit };
export type Pt = { x: number; y: number };
export type Option = { id: string; text: string };

// payload по движкам (§4.5) — без ответов
export type PayloadFind = { mode: "single" | "all" };
/** pins — «подпиши» (T22): булавки в центрах зон, подписи перетаскиваются */
export type PayloadLabel = { zones: { id: string; poly: [number, number][] }[]; labels: Option[]; pins?: boolean };
export type PayloadDiag = {
  client: { name: string; request: string; specs?: string };
  points: { id: string; label: string; at?: Pt }[]; causes: Option[]; actions: Option[];
};
/** highlight — «что это» (T21): подсвеченная зона на фото; photos — «сравни» (T23): вариант i = фото i */
/** wave — кадр UART на диаграмме для вопроса выбора/ввода (биты в порядке линии, D0 первым) */
export type UartWave = { format: "8N1"; bits: (0 | 1)[] };
export type PayloadChoice = { options: Option[]; multiple: boolean; highlight?: [number, number][]; photos?: string[]; wave?: UartWave };
export type PayloadMatch = { left: Option[]; right: Option[] };
export type PayloadInput = { kind: "number" | "text" | "hex"; unit: string | null; wave?: UartWave };
export type PayloadUart = { format: "8N1"; bits: (0 | 1)[]; ask: "hex" | "bin" };
/** T26: дан байт (value в виде show), студент строит кадр */
export type PayloadUartBuild = { format: "8N1"; show: "hex" | "bin" | "char"; value: string; mode?: undefined }
  /** раунд B «линия данных» (mode line) и SPI (mode spi): bytes — как показать (двоично по тетрадам или HEX), n — байт,
   *  order — порядок бит на линии; у spi — cpol/cpha. Ответ {bits: 8·n бит по времени}. */
  | { mode: "line" | "spi"; show: "bin" | "hex"; bytes: string[]; n: number; order: "msb" | "lsb"; cpol?: 0 | 1; cpha?: 0 | 1; format?: undefined; value?: undefined };
/** T20: серия — фото (id, по порядку AttemptView.photos) и шаги «найди X на фото N» */
export type PayloadSeries = { photos: string[]; steps: { photo: number; title: string }[] };
/** T25: порядок — шаги (photo — номер в AttemptView.photos) */
export type PayloadOrder = { items: { id: string; text: string; photo?: number }[] };
/** §16 распиновка: вид разъёма со стороны контактов (сетка rows × cols, row 0 — верх, col 0 — лево). given — контакт уже подписан. */
export type PinoutPin = { no: number; row: number; col: number; shape: "square" | "rounded" | "round"; color?: string; given?: string;
  /** подпись контакта вместо номера (S1–S4 у 12V-2x6, P1–P15 у SATA) */
  label?: string };
export type PinoutConnector = { name: string; view: string; rows: number; cols: number; latch: "top" | "bottom" | "left" | "right" | null;
  chamfer: ("tl" | "tr" | "bl" | "br")[]; pins: PinoutPin[]; blocked: [number, number][]; note?: string };
export type PayloadPinout = { mode: "assign" | "short"; connector: PinoutConnector; labels?: Option[]; source: { title: string; url?: string; note?: string } };
/** отклик распиновки: short — что случилось; assign — сколько верно (wrong — со 2-й ступени ТАКТ) */
export type PinoutFeedback = { result?: "start" | "nothing" | "short"; text?: string; pins?: number[]; right?: number; total?: number;
  /** assign, со 2-й ступени: ряд разъёма (0 — верхний) с первой ошибкой; номера неверных контактов студенту не приходят */
  row?: number; span?: [number, number] };
// ===== §20 движки работы 1.2 (ПРОГРАММИСТ-2) =====
/** T29 провода: устройства (col 0 — слева, 1 — середина, 2 — справа), выводы id; резисторы kind "res" с value */
export type WireDevice = { id: string; name: string; kind: "mcu" | "sensor" | "res" | "conn" | "chip"; sub?: string; value?: string; col?: number;
  pins: { id: string; name: string }[] };
export type PayloadWire = { devices: WireDevice[]; bus?: string; note?: string };
/** T30 ползунок: values — все положения; params — данные модели (формулы core/models12.ts) */
export type PayloadSlider = { model: "i2c-pullup" | "crystal" | "adc"; params: Record<string, any>; values: number[]; unit: string; label: string;
  start: number; modeName?: string };
/** T31 анализатор I²C: bits — SDA в каждом такте SCL после START (7 адрес, R/W, ACK, по 9 на байт) */
export type PayloadLogic = { bits: (0 | 1)[]; nbytes: number; ask: ("addr" | "rw" | "acks" | "data")[]; labels: boolean; rate?: string };
/** T32 осциллограмма: каналы рисуются из данных */
export type ScopeTrace = { name: string; vmax?: number; bits?: (0 | 1)[]; idle?: 0 | 1; edge?: "sharp" | "slow" | "ringing" | "rc"; noise?: number;
  level?: number; points?: [number, number][]; color?: string };
export type PayloadScope = { traces: ScopeTrace[]; causes: Option[]; tools?: Option[]; tdiv?: string; vdiv?: string; note?: string };
/** T33 согласование: блоки (kind — значок) перетаскиваются на места между устройствами */
export type PlaceItem = { id: string; text: string; kind?: "divider" | "mosfet" | "transceiver" | "wire" | "buffer" | "chip" };
export type PayloadPlace = { left: { name?: string; volt?: string }; right: { name?: string; volt?: string };
  slots: { id: string; line: string; dir: "r" | "l" | "both" }[]; items: PlaceItem[]; note?: string };
/** T34 выводы модуля: стороны l/r/t/b, сверху вниз / слева направо */
export type PayloadPinpick = { chip: { name: string; sub?: string | null; sides: Record<"l" | "r" | "t" | "b", { id: string; name: string }[]> };
  source?: { title: string; url?: string; note?: string }; note?: string };
/** отклик движков 1.2: сколько верно; со 2-й ступени — где первая ошибка (цепь, поле, место) */
export type Info12View = { right?: number; total?: number; net?: string; field?: string; slot?: string; found?: number; extra?: number };
export type Payload = PayloadWire | PayloadSlider | PayloadLogic | PayloadScope | PayloadPlace | PayloadPinpick | PayloadFind | PayloadLabel | PayloadDiag | PayloadChoice | PayloadMatch | PayloadInput | PayloadUart
  | PayloadUartBuild | PayloadSeries | PayloadOrder | PayloadPinout;

export type Response =
  | { marks: Pt[] } | { assign: Record<string, string> } | { cause: string; action: string }
  | { selected: string[] } | { pairs: Record<string, string> } | { value: string }
  | { marks: (Pt | null)[] } | { order: string[] } | { bits: (0 | 1)[] } | { pins: number[] }
  | { wires: [string, string][] } | { value: number } | { addr?: string; rw?: "R" | "W"; acks?: ("A" | "N")[]; data?: string[] }
  | { cause?: string; tool?: string } | { place: Record<string, string> } | { pins: string[] };

export type AttemptView = {
  id: number; runId: number; mode: Mode; isReturn: boolean;
  task: { key: string; no: number; of: number; type: TaskType; engine: Engine; level: string; pk: string[]; title: string; sub: string | null;
    /** §12.6: задание — черновик на проверку заказчика */
    draft?: boolean;
    /** правка 30.12: обязательный вопрос (одинаковый у всех; без него работа не зачтена) и подпись блока */
    mandatory?: boolean; block?: string };
  variant: number; bankVersion: string; hintLevel: 0 | 1 | 2 | 3; photo: PhotoView | null; payload: Payload;
  /** серия / сравни / порядок: все фото экземпляра */
  photos?: PhotoView[];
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
    pinout?: PinoutFeedback;
    /** §20 движки работы 1.2 */
    info?: Info12View;
  };
  retry: { attemptId: number; hintLevel: 1 | 2 } | null;
  requeued: boolean; run: RunState; replayed?: true;
  /** §13.2: ответ дан после срока */
  late?: boolean;
};
export type ExamAccepted = { accepted: true; run: RunState };
/** §13.1: задание + сохранённый черновик + последняя подсказка ТАКТ + осмотренные точки (diag). */
export type TaskBundle = { attempt: AttemptView; draft: Response | null; run: RunState;
  prev: { result: AnswerResult["result"]; feedback: AnswerResult["feedback"] | null; requeued: boolean } | null; inspected: Fact[] };
export type SolvedSlot = { solved: { no: number; of: number; key: string; title: string; text: string; answeredAt: string | null; attempts: number }; run: RunState };
export type RunDone = { done: true; run: RunState };
/** Факт осмотра (стенд). Новый табличный вид — tool · expect · actual · why; located — найденное на фото место неисправности. */
export type Fact = { pointId: string; label: string; text: string; norm: boolean; extra: string | null;
  tool?: string; expect?: string; actual?: string; why?: string; located?: boolean; at?: Pt | null };
export type EventKind = "tab_hidden" | "tab_visible" | "copy" | "paste" | "screenshot";
/** §25: косвенный признак снимка экрана (флаг «возможный скриншот») — = server/flags.py SHOT_VIA */
export type ShotVia = "printscreen" | "win_shift_s" | "mac_shift_3" | "mac_shift_4" | "mac_shift_5" | "meta_shift_blur";
/** §25: событие поведения с местом: attemptId — попытка на экране; no — номер задания (решённое задание без попытки) */
export type BehaviorEvent = { kind: EventKind; at: string; attemptId?: number; no?: number; data?: { via: ShotVia } };

export type ExamAttemptState = { id: number; runId: number; chapterId: string; total: number; answered: number; startedAt: string; /** §26: null — без даты закрытия */ closesAt: string | null; timePerTaskSec: number | null;
  /** §13.2 */ timer?: Timer | null; /** §13.1 */ slots?: Slot[] };
export type ExamResult = { scorePct: number; correct: number; total: number; passPct: number; passed: boolean; wrong: { no: number; lecture: LectureRef | null }[]; actId: number | null;
  /** §11.6: дата аттестации и id попытки (для устной защиты) */
  finishedAt?: string | null; examAttemptId?: number;
  /** (демо) старое имя даты; читать finishedAt ?? at */
  at?: string; oral?: Act["oral"] };
export type Act = {
  id: number; code: string; student: Name; group: string; chapter: string; date: string; variant: number; scorePct: number;
  workOrders: { no: string; title: string; firstTryPct: number | null }[];
  /** §26: устный ответ — из третьей оценки (status none|graded|no_answer; legacy — отметка «защита» до 31.12) */
  oral: { questions: string[]; ok: boolean | null; comment: string | null; status?: "none" | "graded" | "no_answer" | "legacy"; enteredPoints?: number | null };
};
/** §26: итог главы — 20 % лабы + 30 % аттестация + 50 % устно (веса — server/grading.json). */
/** Устная оценка — балл 0..max (5), учтённый — не выше меньшей из оценок за лабы и аттестацию в баллах; countedPct — что идёт в итог (oral.toPct). */
export type OralGrade = { status: "none" | "graded" | "no_answer"; enteredPoints: number | null; countedPoints: number | null;
  /** не выше меньшей из лаб и аттестации, в баллах */ capPoints: number; labPoints: number; examPoints: number; max: number;
  countedPct: number | null; capped: boolean; at: string | null; by: string | null; comment: string | null };
export type ChapterFinal = { weights: { lab: number; exam: number; oral: number }; labPct: number | null; examPct: number | null; oral: OralGrade;
  status: "waiting_oral" | "annulled" | "ready"; totalPct: number | null; grade: string | null;
  /** §26.4: пороги оценки и перевод устного балла (server/grading.json) — для «Как считается итог» */
  rules?: { grade: [number, string][]; gradeElse: string; oral: { max: number; toPct: [number, number][] } } };

// преподаватель (§4.4)
export type StudentRef = { id: number; login: string; name: Name; variant: number;
  /** §11: группа, блокировка, последний вход */
  group?: { id: number; name: string } | null; blocked?: boolean; lastLoginAt?: string | null };
export type Cell = { status: WoStatus | "passed" | "failed"; firstTryPct: number | null; correct: number; total: number; flags: number;
  /** §11.3: дата закрытия работы / сдачи аттестации */
  closedAt?: string | null; scorePct?: number | null;
  /** §17: работа закрыта на 80 % (null — не закрыта и не открывалась) */
  lock?: { locked: boolean; scorePct: number | null; reopens: number;
    /** правка 30.12: «обяз. 5/6» */
    mandatory?: { total: number; firstOk: number; failed: number[] }; needMandatory?: boolean } | null;
  /** §11.7: ячейка задания — число попыток и последняя дата */
  attempts?: number; lastAt?: string | null;
  /** §13.2: время выполнения работы / аттестации */
  time?: WorkTime | null };
/** §11.7: область проверки единого кабинета (глава → работа → задание, период по Москве ГГГГ-ММ-ДД). */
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
    /** раунд C: флаги по видам {вид: сколько} */
    flagKinds?: Partial<Record<FlagKind, number>>;
    /** §11.6: группа, блокировка, последний вход — на уровне строки; % главы, «Пройдено» (допуск) */
    group?: { id: number; name: string }; blocked?: boolean; lastLoginAt?: string | null;
    progressPct?: number; completedAt?: string | null; actState?: "none" | "ready" | "defended" | "failed";
    /** §26: итог главы (лабы, аттестация, устно) — на уровне «глава» */
    final?: ChapterFinal;
    /** §11.7: уровень «задание» */
    task?: TaskStat }[];
};
export type AttemptRow = {
  id: number; taskKey: string; label: string; mode: Mode; attemptNo: number; isReturn: boolean;
  result: AnswerResult["result"]; errorCode: string | null; hintLevel: number;
  shownAt: string; answeredAt: string; durationMs: number; variant: number;
  /** §13.2: ответ после срока */
  late?: boolean;
  /** §14.2: номер прохождения работы; §14.1: выдано уже виденное фото (невиденных в пуле не осталось) */
  pass?: number; photoRepeat?: boolean;
};
/** §14.1: фото студента — сколько разных видел, сколько раз выдано уже виденное (повтор), когда последний раз, в каких заданиях. */
export type PhotoStats = { seen: number; repeats: number; lastRepeatAt: string | null; repeatTasks: string[] };
/** §14.3: правило расписания (state open — открыт сразу, date — откроется opensAt, closed — закрыт; closesAt — дата закрытия). */
export type ScheduleRule = { state: "open" | "date" | "closed"; opensAt: string | null; closesAt: string | null };
export type ScheduleRow = { kind: "wo" | "exam"; target: string; no: string; title: string;
  /** правило на этом уровне (группа или «все мои группы»); inherited — «для всех моих групп» (у группы) */
  rule: ScheduleRule | null; inherited: ScheduleRule | null; source: "group" | "default" | null; effective: Access };
export type Schedule = { group: { id: number; name: string } | null; chapter: { id: string; no: number; title: string };
  serverNow: string; timeZone: "Europe/Moscow"; rows: ScheduleRow[];
  retakes: { value: number | null; default: number; effective: number; max: number } };
export type ScheduleChange = { kind: "wo" | "exam"; target: string; state: ScheduleRule["state"] | null; opensAt?: string | null; closesAt?: string | null };
/** Вид флага поведения. too_fast_pin — «слишком быстро» на распиновке (раунд C: свой цвет в кабинете; в БД это too_fast). */
export type FlagKind = "tab_hidden" | "copy" | "paste" | "too_fast" | "too_fast_pin" | "spray" | "same_errors" | "two_devices" | "screenshot";
/** §25: где был флаг. label — «1.1 · задание 15» / «Аттестация гл. 1 · вопрос 7» / «место неизвестно» / «при входе»;
 *  attemptId — попытка для ссылки «открыть задание» (null — открывать нечего); no — номер задания, как видел студент. */
export type FlagPlace = { known: boolean; label: string; mode: Mode | null; woId: string | null; wo: string | null; chapterId: string | null;
  no: number | null; runId: number | null; attemptId: number | null; pass: number };
export type FlagRow = { kind: FlagKind; at: string; count: number; attemptId: number | null;
  /** §25 (нет у очень старых ответов демо) */ place?: FlagPlace; /** §25: признак скриншота */ via?: ShotVia };
/** §25: счётчик флагов по видам — всего и по работам (key: "wo:<id>" | "exam:<ch>" | "endless:<ch>" | "login" | "unknown") */
export type FlagCounts = { all: Partial<Record<FlagKind, number>>; works: { key: string; label: string; kinds: Partial<Record<FlagKind, number>>; total: number }[] };
export type AttemptDetail = AttemptRow & {
  /** §25: «1.1 · задание 15» и есть ли ответ (по ссылке с флага открывается и неотвеченная попытка) */
  place?: string; answered?: boolean;
  task: AttemptView["task"]; photo: PhotoView | null;
  zones: { id: string; name: string; poly: [number, number][]; target: boolean }[];
  payload: Payload; response: Response | null; answer: object;
  actions: (Action & { zoneName: string | null })[];
  neighbors: { prevId: number | null; nextId: number | null };
};
// ---------- §22: безопасность — ссылка сброса, журнал подозрительных входов ----------
export type ResetLink = { login: string; token: string; expiresAt: string; ttlMin: number; account: StudentAccount };
export type SecurityEventKind = "login_failed" | "login_locked" | "login_after_fails" | "login_new_place" | "login_blocked"
  | "login_deleted" | "login_unknown" | "ip_many_logins" | "rate_limited" | "reset_link_issued" | "reset_link_used"
  | "reset_link_bad" | "exam_code_bad" | "captcha_shown" | "captcha_failed";
export type SecurityEvent = { id: number; at: string; kind: SecurityEventKind; text: string;
  student: { id: number; login: string; name: Name; group: { id: number; name: string } | null } | null;
  ip: string | null; device: string | null; details: Record<string, unknown> };
export type SecurityLog = { events: SecurityEvent[]; kinds: Record<string, string>; days: number };
// ---------- §12: карточка студента, профиль с оценками, лекции ----------
/** §12.2/§22: всё о студенте для преподавателя. Самого пароля нет: на сервере только scrypt-хеш (раунд «безопасность»
 *  30.12). source — кто задал пароль; resetLink — действующая одноразовая ссылка сброса (когда выдана и до какого времени). */
export type StudentAccount = {
  id: number; login: string; name: Name; group: { id: number; name: string } | null;
  blocked: boolean; blockedAt: string | null; createdAt: string; lastLoginAt: string | null;
  password: { source: "teacher" | "student"; setAt: string | null; setBy: string | null;
    resetLink: { createdAt: string; expiresAt: string } | null };
  history: { at: string; action: string; text: string; by: string | null; fields?: string[] | null }[];
};
export type StudentPatch = { last?: string; first?: string; middle?: string | null; group?: string; login?: string; blocked?: boolean };
export type Grade = 2 | 3 | 4 | 5;
export type GradeRules = { thresholds: { minPct: number; grade: Grade }[]; minGrade: number; woPass: string; admitPct: number; chapterGrade: string;
  /** §26: веса итога, пороги и перевод устного балла (server/grading.json) */ final?: { weights: { lab: number; exam: number; oral: number }; grade: [number, string][]; gradeElse: string;
    oral?: { max: number; toPct: [number, number][] } } };
export type TaskProfile = { key: string; no: number; title: string; type: TaskType; status: WoStatus; attempts: number;
  firstTry: boolean | null; firstTryPct: number | null; passed: boolean; grade: Grade | null; closedAt: string | null;
  /** правка 30.12: обязательный вопрос */
  mandatory?: boolean };
export type WorkOrderProfile = { id: string; no: string; title: string; status: WoStatus; solved: number; total: number; returns: number;
  firstTryPct: number | null; /** зачёт */ passed: boolean; grade: Grade | null; closedAt: string | null; lectureId: string | null; tasks: TaskProfile[];
  /** §13.2 */ time?: WorkTime | null };
export type ChapterProfile = {
  id: string; no: number; title: string; workOrders: WorkOrderProfile[];
  endless: { rounds: number; closedRounds: number; lastClosedAt: string | null };
  attestation: { attempts: number; scorePct: number | null; grade: Grade | null; /** допуск */ admitted: boolean | null; passPct: number;
    finishedAt: string | null; examAttemptId: number | null; actId: number | null; oral: { ok: boolean; comment: string | null } | null;
    /** §13.2 */ time?: WorkTime | null };
  total: { workOrdersPassed: number; workOrdersTotal: number; /** глава зачтена: все работы + допуск */ passed: boolean; completedAt: string | null;
    autoGrade: Grade | null; manual: { grade: Grade; comment: string | null; at: string; by: string | null; label: string } | null;
    /** итог: ручная оценка, иначе автоматическая; «аннулировано» — null */ grade: Grade | null; source: "teacher" | "auto" | "annulled" | null;
    /** §26 */ status?: ChapterFinal["status"] };
  /** §26: итог главы — лабы, аттестация, устно */
  final?: ChapterFinal;
};
export type StudentProfile = { student: { id: number; login: string; name: Name; group: { id: number; name: string } | null };
  rules: GradeRules; chapters: ChapterProfile[] };
/** Лекция JSON-блоками (CONTRACT §12.4, content/SCHEMA.md §9). Рисовать textContent, без innerHTML. */
export type Inline = string | { b: string } | { i: string } | { code: string };
export type LectureBlock =
  | { t: "p"; text: Inline[] } | { t: "note"; text: Inline[] }
  | { t: "h3"; id: string | null; no: string | null; text: Inline[] }
  | { t: "ul" | "ol"; items: Inline[][] }
  | { t: "table"; head: Inline[][]; rows: Inline[][][] }
  | { t: "code"; text: string };
export type LectureCard = { id: string; no: string; title: string; status: string | null; workOrderId: string | null;
  /** номер работы для показа (позиция в главе, 24.12.2026: лекция 1.1 → работа 1.3) */ workOrderNo?: string | null;
  sections: { id: string; no: string | null; title: string }[]; questionCount: number };
export type Lecture = { id: string; chapterId: string; no: string; title: string; status: string | null; workOrderId: string | null;
  workOrderNo?: string | null;
  intro: LectureBlock[]; sections: { id: string; no: string | null; title: string; blocks: LectureBlock[] }[]; questions: Inline[][] };
/** Факт из лекции для колонки «Из лекций» на экране «Главы» (content/chapter-N/facts.json, SCHEMA.md §9.1).
 *  avoid — работы, где факт подсказал бы ответ: клиент не показывает его, пока студент в этой работе. */
export type LectureFact = { id: string; text: string; lectureId: string; anchor: string; label: string; section: string; draft: boolean; avoid: string[] };
export type LectureChapter = { id: string; no: number; title: string; state: "open" | "locked" | "soon"; lectures: LectureCard[]; lectureFacts?: LectureFact[] };

export type RegisterBody = { group: string; last: string; first: string; middle: string | null; login: string; password: string;
  /** §26 капча */ proof?: CaptchaProof };
/** §26 капча без внешних сервисов: одноразовый вызов (доказательство работы) и вопрос по фото при подозрении. */
export type CaptchaQuestion = { kind: "photo" | "text"; ask: string; photo: { src: string; width: number; height: number } | null;
  /** для экранного диктора: пример словами */ alt: { ask: string }; tier?: string | null };
export type Challenge = { id: string; bits: number; expiresAt: string; ttlSec: number; question: CaptchaQuestion | null };
export type CaptchaProof = { id: string; nonce: string; answer?: { x: number; y: number } | { text: string } };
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
  | "not_found" | "conflict" | "locked" | "code_invalid" | "not_implemented" | "internal" | "network" | "blocked" | "deleted"
  /** §14.3: работа закрыта расписанием (extra: kind, target, state, opensAt, closesAt) */
  /** §22: лимит запросов (extra: retryAfterSec), недействительная ссылка сброса, слишком большой запрос */
  | "rate_limited" | "reset_invalid" | "too_large"
  | "closed"
  /** §17: работа зачтена на 80 % и заперта (extra: lock) */
  | "locked_by_score"
  /** §24: задание прохождения убрано из банка (демо: прогресс на прежнем банке) — extra.restart: адрес «Начать заново» */
  | "task_gone"
  /** §26 капча: нет/неверное доказательство работы; нужен ответ на вопрос; ответ неверный (extra.challenge — новый вызов) */
  | "captcha_failed" | "captcha_required" | "captcha_wrong";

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
  /** §12.1: вход = логин + пароль (логин уникален для всех), группа — только при регистрации */
  login(login: string, password: string, proof?: CaptchaProof): Promise<{ user: Me }>;
  /** §26: вызов капчи (доказательство работы; вопрос по фото — при подозрении) */
  authChallenge(purpose: "login" | "register", login?: string): Promise<{ challenge: Challenge }>;
  /** @deprecated §12.1: старая форма (группа игнорируется) — до переделки экрана входа */
  login(group: string | null, login: string, password: string): Promise<{ user: Me }>;
  register(body: RegisterBody): Promise<{ user: Me }>;
  logout(): Promise<{ ok: true }>;
  me(): Promise<{ user: Me } | null>;
  changePassword(oldPassword: string, newPassword: string): Promise<{ ok: true }>;
  /** §22: одноразовая ссылка сброса — проверить (без входа) и задать новый пароль (сразу входит) */
  resetInfo(token: string): Promise<{ login: string; firstName: string; expiresAt: string }>;
  resetPassword(token: string, newPassword: string): Promise<{ user: Me }>;
  // §12.3–12.4
  myProfile(): Promise<{ profile: StudentProfile }>;
  lectures(): Promise<{ chapters: LectureChapter[] }>;
  lecture(lectureId: string): Promise<{ lecture: Lecture }>;
  // 4.2
  chapters(): Promise<{ chapters: ChapterCard[] }>;
  chapter(chapterId: string): Promise<{ chapter: ChapterDetail }>;
  startWorkOrder(woId: string): Promise<{ run: RunState }>;
  /** §14.2: «Пройти работу заново» — новое прохождение закрытой работы (повтор запроса — то же начатое) */
  retakeWorkOrder(woId: string): Promise<{ run: RunState }>;
  startEndless(chapterId: string): Promise<{ run: RunState }>;
  run(runId: number): Promise<{ run: RunState }>;
  next(runId: number): Promise<TaskBundle | RunDone>;
  /** §13.1: открыть задание по номеру (Назад/Вперёд, клик по сегменту) */
  openTask(runId: number, no: number): Promise<TaskBundle | SolvedSlot | RunDone>;
  /** §13.1: черновик ответа (null — стереть); в аттестации — это и есть ответ до «Сдать» */
  saveDraft(attemptId: number, response: Response | null): Promise<{ ok: true; savedAt: string | null; run: RunState }>;
  answer(attemptId: number, response: Response, actions: Action[]): Promise<AnswerResult | ExamAccepted>;
  inspect(attemptId: number, pointId: string): Promise<{ fact: Fact }>;
  /** стенд: клик по фото — попал в место неисправности или «Здесь ошибки нет» */
  locate(attemptId: number, x: number, y: number): Promise<{ hit: boolean; text: string; fact?: Fact }>;
  events(runId: number, events: BehaviorEvent[]): Promise<{ ok: true; stored?: number }>;
  // 4.3
  /** §26: кода нет — аттестацию открывает преподаватель расписанием; начатая продолжается */
  attestationJoin(chapterId: string): Promise<{ exam: ExamAttemptState }>;
  attestationFinish(examAttemptId: number): Promise<{ result: ExamResult }>;
  attestation(examAttemptId: number): Promise<{ exam: ExamAttemptState; result: ExamResult | null }>;
  act(actId: number): Promise<{ act: Act }>;
  // 4.4
  tGroups(): Promise<{ groups: { id: number; name: string; specialty: string; students: number; online: number; blocked?: number;
    /** правка 30.12: в корзине */ deleted?: number }[] }>;
  /** §11.6: создать группу «NN-NN» и привязать к себе */
  tCreateGroup(name: string): Promise<{ group: { id: number; name: string } }>;
  /** groupId = "all" — все группы преподавателя (§11.2) */
  tGroupTable(groupId: number | "all", scope: Scope | string): Promise<GroupTable>;
  /** §11.7: дерево глав/работ/заданий для панели области */
  tOutline(): Promise<Outline>;
  tStudent(userId: number, scope: Scope | string): Promise<{ student: StudentRef; workOrders: WorkOrderCard[]; attempts: AttemptRow[]; flags: FlagRow[]; exams: ExamResult[];
    /** §25 */ flagCounts?: FlagCounts;
    group?: { id: number; name: string }; blocked?: boolean; lastLoginAt?: string | null; completedAt?: string | null; scope?: Scope;
    /** §12.2: карточка (ФИО, группа, логин, пароль от преподавателя, история) */
    account?: StudentAccount;
    /** §13.2: время по работам главы и аттестации (ключ — id работы или "attestation") */
    times?: Record<string, WorkTime | null>;
    /** §14.1: счётчик «повтор фото» */
    photos?: PhotoStats }>;
  /** §14.3: расписание (открыть/закрыть работы и аттестацию) и «Пройти заново» — сколько раз; group "all" — для всех моих групп */
  tSchedule(group: number | "all", chapterId: string): Promise<{ schedule: Schedule }>;
  tSetSchedule(group: number | "all", chapterId: string, rows: ScheduleChange[], retakes?: number | null): Promise<{ schedule: Schedule; changed: number }>;
  /** §13.2: лимиты времени (group "all" — по умолчанию для всех моих групп) */
  tTimeLimits(group: number | "all", chapterId: string): Promise<{ limits: TimeLimits }>;
  tSetTimeLimits(group: number | "all", chapterId: string, limits: { kind: "wo" | "exam"; target: string; minutes: number | null }[]): Promise<{ limits: TimeLimits; changed: number }>;
  /** §12.2: PATCH /t/students/{u} — ФИО, группа (из моих), логин (уникальный), блокировка */
  tUpdateStudent(userId: number, patch: StudentPatch): Promise<{ account: StudentAccount; changed: string[] }>;
  /** §12.2/§22: пароль, который ввёл преподаватель (8–1024). Хранится только хеш, в ответе пароля нет. */
  tSetPassword(userId: number, password: string): Promise<{ login: string; account: StudentAccount }>;
  /** §22: одноразовая ссылка сброса пароля (32 байта, 30 мин, гасит прежние). token показывается ОДИН раз. */
  tResetLink(userId: number): Promise<ResetLink>;
  /** §22: журнал подозрительных входов студентов моих групп */
  tSecurityLog(group: number | "all", days?: number): Promise<SecurityLog>;
  /** §12.3: профиль студента с оценками (тот же, что видит студент) */
  tStudentProfile(userId: number): Promise<{ profile: StudentProfile }>;
  /** §12.3: итоговая оценка главы вручную (после устной защиты); null — снять */
  tSetGrade(userId: number, chapterId: string, grade: Grade | null, comment?: string): Promise<{ profile: StudentProfile }>;
  tAttempt(attemptId: number): Promise<{ attempt: AttemptDetail }>;
  tFrequentErrors(groupId: number | "all", scope: Scope | string): Promise<{ rows: FrequentError[]; scope?: Scope }>;
  /** kind "xlsx" — ведомость Excel по образцу заказчика (раунд C, /export.xlsx; область — все главы из соответствия). */
  tExportUrl(groupId: number | "all", scope: Scope | string, kind: "grades" | "attempts" | "xlsx", ids?: number[]): string;
  /** §11.4–11.5 */
  tDeleteStudents(ids: number[]): Promise<{ deleted: number; trash?: boolean; keepDays?: number }>;
  /** правка 30.12: корзина «Удалённые студенты» */
  tDeletedStudents(group: number | "all"): Promise<DeletedStudents>;
  tRestoreStudents(ids: number[]): Promise<{ restored: number }>;
  tPurgeStudents(ids: number[], confirm: string): Promise<{ purged: number }>;
  /** Только демо: CSV собирается в браузере вместо ссылки tExportUrl. */
  tExportFile?(groupId: number | "all", scope: Scope | string, kind: "grades" | "attempts" | "xlsx", ids?: number[]): Promise<Blob>;
  /** Только демо: вход демо-учёткой (пароли на экране не показываются). */
  demoLogin?(role: "student" | "teacher"): Promise<{ user: Me }>;
  /** Только демо: стереть прогресс этого браузера. */
  resetDemo?(): Promise<void>;
  tBlockStudents(ids: number[], blocked: boolean): Promise<{ updated: number; sessionsClosed?: number }>;
  /** старый путь — с §22 то же, что tResetLink (временного пароля больше нет) */
  tResetPassword(userId: number): Promise<ResetLink>;
  tActCheck(code: string): Promise<{ valid: boolean; act?: Act }>;
  /** §26: устный ответ по главе — pct 0..100, noAnswer (аннулирует результаты главы), pct null без noAnswer — снять */
  tSetOral(userId: number, chapterId: string, body: { points: number | null; noAnswer?: boolean; comment?: string }): Promise<{ final: ChapterFinal; hint: string | null }>;
  tResetRun(runId: number): Promise<{ ok: true }>;
  /** §17: «Открыть снова» закрытую (≥ 80 %) работу — студентам по id или всей группе */
  tReopen(woId: string, target: ({ ids: number[] } | { groupId: number }) & { reason?: string }): Promise<{ reopened: number; skipped: number; ids: number[] }>;
  tReopenLog(group: number | "all", chapterId: string): Promise<{ rows: ReopenRow[]; lockPct: number }>;
  tCoincidences(group: number | "all", chapterId: string): Promise<{ rows: Coincidence[]; pairs: CoincidencePair[]; windowMin: number; chainMin: number }>;
  tSetVariant(userId: number, chapterId: string, variant: number): Promise<{ ok: true }>;
  tAddStudents(groupId: number, students: { last: string; first: string; middle?: string }[]): Promise<{ created: { id: number; login: string; tempPassword: string }[] }>;
}

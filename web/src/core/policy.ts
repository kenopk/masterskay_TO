// Правила ФИО и паролей (правка заказчика 31.12, CONTRACT.md §24) — зеркало server/policy.py: те же коды, тексты
// и алгоритм; общие случаи — tests/fixtures/policy-cases.json (проверяются и в Python, и в Node).
// Браузер проверяет для подсказки в реальном времени, сервер (и демо-сервер) — окончательно.

// ---------------------------------------------------------------- ФИО
const LETTER = "A-Za-z\u0410-\u044F\u0401\u0451";
const NAME_RX = new RegExp(`^[${LETTER}]+(?:[ '\\-][${LETTER}]+)*$`);
const NAME_BAD_CHAR = new RegExp(`[^${LETTER} '\\-]`);
export const NAME_MAX = 60;
export const NAME_HINT = "ФИО может содержать только буквы, пробел, дефис и апостроф";
const APOS: Record<string, string> = { "\u2019": "'", "\u02BC": "'", "\u2018": "'", "`": "'", "\u00B4": "'",
  "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u00A0": " " };

export function normalizeName(v: string): string {
  let s = [...v].map((c) => APOS[c] ?? c).join("");
  s = s.replace(/\s+/g, " ").trim();
  s = s.replace(/ ?- ?/g, "-").replace(/ ?' ?/g, "'");
  return s;
}

/** Недопустимые символы (для подсказки при вводе: цифры, знаки и т. п.). */
export function nameHasBadChar(v: string): boolean { return NAME_BAD_CHAR.test(normalizeName(v)); }

/** null — подходит; иначе текст ошибки для человека (как server/policy.py name_problem). */
export function nameProblem(v: string, label = "ФИО", required = true): string | null {
  const s = normalizeName(v);
  if (!s) return required ? `${label}: заполни поле` : null;
  if ([...s].length > NAME_MAX) return `${label}: не длиннее ${NAME_MAX} символов`;
  if (NAME_BAD_CHAR.test(s)) return `${label}: только буквы, пробел, дефис и апостроф (без цифр и других знаков)`;
  if (!NAME_RX.test(s)) return `${label}: буква в начале и в конце, между частями — один пробел, дефис или апостроф`;
  return null;
}

// ---------------------------------------------------------------- пароль
export const MIN_PASSWORD = 8;
export const MAX_PASSWORD = 1024;
export type PwCode = "length" | "lower" | "upper" | "digit" | "special" | "edges" | "common" | "sequence" | "repeat" | "personal" | "long";
const SEQS = ["abcdefghijklmnopqrstuvwxyz", "абвгдежзийклмнопрстуфхцчшщъыьэюя", "01234567890",
  "qwertyuiop", "asdfghjkl", "zxcvbnm", "йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю"];
const TR: Record<string, string> = Object.fromEntries([..."абвгдезийклмнопрстуфыэ"].map((c, i) => [c, "abvgdeziyklmnoprstufye"[i]!]));
Object.assign(TR, { ж: "zh", х: "kh", ц: "ts", ч: "ch", ш: "sh", щ: "sch", ъ: "", ь: "", ю: "yu", я: "ya" });

// ---- список распространённых паролей (server/data/common-passwords.txt → dist/*/public/data/common-passwords.txt)
let COMMON: Set<string> = new Set();
let commonP: Promise<void> | null = null;
export function parseCommon(text: string): Set<string> {
  return new Set(text.split(/\r?\n/).map((x) => x.trim()).filter((x) => x && !x.startsWith("#")).map((x) => x.toLowerCase().replace(/ё/g, "е")));
}
export function setCommonPasswords(list: Iterable<string> | string): void {
  COMMON = typeof list === "string" ? parseCommon(list) : new Set([...list].map((x) => x.toLowerCase().replace(/ё/g, "е")));
}
/** Загрузить список один раз (браузер). Не загрузился — работают остальные правила (сервер проверит сам). */
export function ensureCommonPasswords(url = "public/data/common-passwords.txt"): Promise<void> {
  if (COMMON.size) return Promise.resolve();
  commonP ??= (typeof fetch === "function" ? fetch(url).then((r) => (r.ok ? r.text() : "")).then((t) => { if (t) setCommonPasswords(t); }) : Promise.resolve())
    .catch(() => { commonP = null; });
  return commonP;
}
export function commonPasswordsLoaded(): boolean { return COMMON.size > 0; }

const cased = (c: string) => c.toLowerCase() !== c.toUpperCase();
const isDigit = (c: string) => c >= "0" && c <= "9";
const alnum = (s: string) => [...s].filter((c) => (c >= "a" && c <= "z") || isDigit(c) || (c >= "а" && c <= "я")).join("");
const norm = (pw: string) => pw.toLowerCase().replace(/ё/g, "е");

function runLen(s: string[], i: number): number {
  let best = 1, j = i;
  while (j + 1 < s.length && s[j + 1] === s[i]) j++;
  best = Math.max(best, j - i + 1);
  for (const seq of SEQS) {
    const p = seq.indexOf(s[i]!);
    if (p < 0) continue;
    for (const d of [1, -1]) {
      let n = 1;
      while (i + n < s.length) {
        const q = p + d * n;
        if (q < 0 || q >= seq.length || seq[q] !== s[i + n]) break;
        n++;
      }
      best = Math.max(best, n);
    }
  }
  return best;
}
/** Буквы и цифры пароля целиком собраны из серий длиной ≥ 3: qwerty123, abc12345, йцукен111. */
export function isSequence(al: string): boolean {
  const s = [...al];
  if (s.length < 3) return false;
  for (let i = 0; i < s.length;) {
    const n = runLen(s, i);
    if (n < 3) return false;
    i += n;
  }
  return true;
}
function repeats(n: string): boolean {
  if (/(.)\1{3,}/su.test(n)) return true;
  const s = [...n];
  for (let k = 1; k <= Math.floor(s.length / 2); k++) {
    if (s.length % k) continue;
    const block = s.slice(0, k).join("");
    if (block.repeat(s.length / k) === n) return true;
  }
  return false;
}
const translit = (s: string) => [...s].map((c) => TR[c] ?? c).join("");

/** Коды невыполненных правил (как server/policy.py password_problems). Пустой массив — пароль подходит. */
export function passwordProblems(pw: string, login?: string | null, names: (string | null | undefined)[] = []): PwCode[] {
  const out: PwCode[] = [];
  const cs = [...pw];
  if (cs.length < MIN_PASSWORD) out.push("length");
  if (!cs.some((c) => cased(c) && c === c.toLowerCase())) out.push("lower");
  if (!cs.some((c) => cased(c) && c === c.toUpperCase())) out.push("upper");
  if (!cs.some(isDigit)) out.push("digit");
  if (!cs.some((c) => !cased(c) && !isDigit(c) && !/\s/u.test(c))) out.push("special");
  if (pw !== pw.trim()) out.push("edges");
  const n = norm(pw), al = alnum(n), core = al.replace(/^[0-9]+|[0-9]+$/g, "");
  if (COMMON.has(n) || COMMON.has(al) || ([...core].length >= 4 && COMMON.has(core))) out.push("common");
  if (isSequence(al) || ([...core].length >= 4 && isSequence(core))) out.push("sequence");
  if (repeats(n)) out.push("repeat");
  const toks = new Set<string>();
  for (const t0 of [login ?? "", ...names.map((x) => x ?? "")]) {
    const t = alnum(norm(t0));
    for (const v of [t, translit(t)]) if ([...v].length >= 3) toks.add(v);
  }
  if ([...toks].some((t) => al.includes(t))) out.push("personal");
  if (cs.length > MAX_PASSWORD) out.push("long");
  return out;
}

const MISSING: Partial<Record<PwCode, string>> = { lower: "строчной буквы", upper: "заглавной буквы", digit: "цифры", special: "спецсимвола (например ! ? # _ -)" };
/** Текст ошибки по кодам (= server/policy.py password_message). */
export function passwordMessage(p: PwCode[]): string {
  if (!p.length) return "";
  if (p.includes("long")) return "Пароль — не длиннее 1024 символов.";
  const miss = p.map((c) => MISSING[c]).filter((x): x is string => !!x);
  if (p.includes("length")) return "Пароль — не короче 8 символов" + (miss.length ? `; не хватает: ${miss.join(", ")}` : "") + ".";
  if (miss.length) return `В пароле не хватает: ${miss.join(", ")}.`;
  if (p.includes("edges")) return "Пароль не должен начинаться или заканчиваться пробелом.";
  if (p.includes("personal")) return "Пароль не должен содержать логин, фамилию или имя — придумай другой.";
  if (p.includes("common")) return "Это распространённый пароль — его подбирают первым. Придумай другой.";
  if (p.includes("sequence")) return "Пароль из простых последовательностей (qwerty, 12345678, йцукен) — придумай сложнее.";
  return "В пароле повторяется один символ или кусок — придумай сложнее.";
}

/** Пункты подсказки (список с галочками): id, текст, какие коды его нарушают. */
export const PW_RULES: { id: string; text: string; codes: PwCode[] }[] = [
  { id: "length", text: "Не короче 8 символов", codes: ["length", "long"] },
  { id: "lower", text: "Строчная буква", codes: ["lower"] },
  { id: "upper", text: "Заглавная буква", codes: ["upper"] },
  { id: "digit", text: "Цифра", codes: ["digit"] },
  { id: "special", text: "Спецсимвол, например ! ? # _ -", codes: ["special"] },
  { id: "strong", text: "Не распространённый и не простой: без qwerty, 12345678, йцукен, повторов, логина и ФИО", codes: ["common", "sequence", "repeat", "personal", "edges"] },
];

// Первичный пароль учёток, созданных преподавателем списком (демо; сервер — server/policy.py temp_password).
export const TEMP_SETS = ["abcdefghjkmnpqrstuvwxyz", "ABCDEFGHJKMNPQRSTUVWXYZ", "23456789", "!#%+-=?@_"] as const;
export function tempPassword(rand: () => number = Math.random, login?: string, names: string[] = []): string {
  const all = TEMP_SETS.join("");
  const pick = (s: string) => s[Math.floor(rand() * s.length)]!;
  for (;;) {
    const cs = [...TEMP_SETS.map(pick), ...Array.from({ length: 6 }, () => pick(all))];
    for (let i = cs.length - 1; i > 0; i--) { const j = Math.floor(rand() * (i + 1)); [cs[i], cs[j]] = [cs[j]!, cs[i]!]; }
    const pw = cs.join("");
    if (!passwordProblems(pw, login, names).length) return pw;
  }
}

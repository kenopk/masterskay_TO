// §22 (раунд «безопасность» 30.12) в демо (MockApi — зеркало сервера) и в клиенте: только хеши паролей, одноразовая
// ссылка сброса (32 байта, в хранилище — SHA-256, 30 мин, один раз, лимит 5/ч → 429), журнал подозрительных входов,
// CSV без формул, в клиенте нет опасных приёмников HTML (innerHTML и т. п.), CSP с Trusted Types, кабинет — ленивый модуль.
import { test, before } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { MockApi, MemoryKV, DEMO_TEACHER, SEED_PASSWORD } from "../../web/src/api/mock.ts";
import { pwCheck, pwHash, resetToken, sha256hex } from "../../web/src/api/mock-server.ts";
import type { DemoBank } from "../../web/src/api/bank.ts";
import { ApiError } from "../../web/src/api/types.ts";
import { csvCell } from "../../web/src/core/csv.ts";

const ROOT = new URL("../..", import.meta.url).pathname;
let bank: DemoBank;
before(() => {
  const out = mkdtempSync(join(tmpdir(), "ksik-bank-"));
  try {
    execFileSync("python3", ["-I", "tools/build_bank.py", "--content", "tests/fixtures/content", "--out", out], { cwd: ROOT, stdio: "pipe" });
    bank = JSON.parse(readFileSync(join(out, "bank.demo.json"), "utf8"));
  } finally { rmSync(out, { recursive: true, force: true }); }
});
const isErr = (code: string) => (e: unknown) => e instanceof ApiError && e.code === code;

test("демо: пароли — PBKDF2 с солью; старый SHA-256 из хранилища браузера ещё принимается", async () => {
  const a = await pwHash("Гайка-Шпиль-7"), b = await pwHash("Гайка-Шпиль-7");
  assert.match(a, /^pbkdf2\$\d+\$[0-9a-f]{32}\$[0-9a-f]{64}$/);
  assert.notEqual(a, b, "соль своя у каждого хеша");
  assert.ok(await pwCheck("Гайка-Шпиль-7", a));
  assert.ok(!(await pwCheck("Гайка-Шпиль-8", a)));
  assert.ok(await pwCheck("старый", await sha256hex("старый")));
  assert.match(resetToken(), /^[A-Za-z0-9_-]{43}$/);
});

test("§22 ссылка сброса: один раз, только хеш в хранилище, срок 30 мин, гасит прежние, лимит 5/ч → 429", async () => {
  let now = new Date("2026-12-30T10:00:00Z");
  const kv = new MemoryKV();
  const api = new MockApi({ bank, kv, seed: true, now: () => now });
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const st = (await api.tGroupTable("all", bank.chapters[0]!.id)).rows.find((r) => !r.student.blocked && r.student.login !== "student")!.student;
  const r1 = await api.tResetLink(st.id);
  assert.match(r1.token, /^[A-Za-z0-9_-]{43}$/);
  assert.equal(r1.ttlMin, 30);
  assert.ok(r1.account.password.resetLink);
  const dump = kv.getItem("ksik-demo-v1") ?? "";
  assert.ok(dump.length > 1000, "хранилище демо записано");
  assert.ok(!dump.includes(r1.token), "токена нет в хранилище — только SHA-256");
  const r2 = await api.tResetLink(st.id);
  await assert.rejects(api.resetInfo(r1.token), isErr("reset_invalid"));   // прежняя погасла
  assert.equal((await api.resetInfo(r2.token)).login, st.login);
  await api.logout();
  await assert.rejects(api.resetPassword(r2.token, "123"), isErr("bad_request"));
  const me = await api.resetPassword(r2.token, "Новый-Пароль-1");
  assert.equal(me.user.login, st.login);
  assert.equal(me.user.passwordFromTeacher, false);
  await assert.rejects(api.resetPassword(r2.token, "ещё-пароль-1"), isErr("reset_invalid"));   // одноразовая
  await api.logout();
  await api.login(st.login, "Новый-Пароль-1");
  await assert.rejects(api.tResetLink(st.id), isErr("forbidden"));   // студент ссылки не выдаёт
  await api.logout();
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const r3 = await api.tResetLink(st.id);
  now = new Date(now.getTime() + 31 * 60_000);
  await assert.rejects(api.resetInfo(r3.token), isErr("reset_invalid"));   // просрочена
  // за этот час уже выдано 3 (r1, r2, r3); 4-я и 5-я — можно, 6-я — 429 (через 31 мин окно часа ещё не прошло)
  for (let i = 0; i < 2; i++) await api.tResetLink(st.id);
  await assert.rejects(api.tResetLink(st.id), (e: unknown) => isErr("rate_limited")(e) && ((e as ApiError).extra.retryAfterSec as number) > 0);
});

test("§22 журнал подозрительных входов: промахи, блокировка, вход после промахов; студенту недоступен", async () => {
  const api = new MockApi({ bank, kv: new MemoryKV(), seed: true });
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const seeded = await api.tSecurityLog("all", 7);
  assert.ok(seeded.events.length >= 5, "в демо есть пример журнала");
  const st = (await api.tGroupTable("all", bank.chapters[0]!.id)).rows.find((r) => !r.student.blocked && r.student.login !== "student")!.student;
  await api.logout();
  for (let i = 0; i < 3; i++) await assert.rejects(api.login(st.login, "мимо-мимо"), isErr("bad_credentials"));
  await api.login(st.login, SEED_PASSWORD);
  await assert.rejects(api.tSecurityLog("all"), isErr("forbidden"));
  await api.logout();
  await assert.rejects(api.login("нет-такого", "мимо"), isErr("bad_credentials"));
  await api.login(DEMO_TEACHER.login, DEMO_TEACHER.password);
  const log = await api.tSecurityLog("all", 1);
  const mine = log.events.filter((e) => e.student?.id === st.id).map((e) => e.kind);
  assert.equal(mine.filter((k) => k === "login_failed").length, 3);
  assert.ok(mine.includes("login_after_fails"));
  assert.ok(log.events.some((e) => e.kind === "login_unknown" && e.student === null));
  assert.ok(!JSON.stringify(log).includes("мимо-мимо"), "паролей в журнале нет");
  assert.ok(!JSON.stringify(log).includes("нет-такого"), "введённого логина неизвестной учётки нет");
});

test("§22 CSV без формул (CSV injection), как server/teacher.py _cell", () => {
  assert.equal(csvCell("=HYPERLINK(\"x\")"), "\"'=HYPERLINK(\"\"x\"\")\"");
  assert.equal(csvCell("+7"), "'+7");
  assert.equal(csvCell("-1"), "'-1");
  assert.equal(csvCell("@SUM(A1)"), "'@SUM(A1)");
  assert.equal(csvCell("Иванов"), "Иванов");
});

const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));

test("§22 XSS: в клиенте нет опасных приёмников HTML и кода; CSP с Trusted Types, без unsafe-inline", () => {
  const SINKS = [/\.innerHTML\s*=/, /\.outerHTML\s*=/, /insertAdjacentHTML\s*\(/, /document\.write/, /\beval\s*\(/, /new Function\s*\(/,
    /setAttribute\(\s*["']on/, /\.srcdoc\s*=/, /setTimeout\(\s*["'`]/, /setInterval\(\s*["'`]/, /createContextualFragment/, /DOMParser/];
  const hits: string[] = [];
  for (const f of walk(join(ROOT, "web", "src")).filter((x) => x.endsWith(".ts"))) {
    const src = readFileSync(f, "utf8").split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
    for (const rx of SINKS) if (rx.test(src)) hits.push(`${f.slice(ROOT.length)}: ${rx}`);
  }
  assert.deepEqual(hits, []);
  // h(): атрибуты on* — только функции-обработчики (addEventListener), не строки
  const dom = readFileSync(join(ROOT, "web", "src", "ui", "dom.ts"), "utf8");
  assert.match(dom, /addEventListener/);
  const html = readFileSync(join(ROOT, "web", "index.html"), "utf8");
  const csp = /http-equiv="Content-Security-Policy" content="([^"]+)"/.exec(html)![1]!;
  for (const d of ["default-src 'self'", "script-src 'self'", "style-src 'self'", "object-src 'none'", "base-uri 'none'", "require-trusted-types-for 'script'"])
    assert.ok(csp.includes(d), d);
  assert.ok(!csp.includes("unsafe-inline") && !csp.includes("unsafe-eval"));
  assert.ok(!/<script(?![^>]*\bsrc=)/.test(html), "встроенных скриптов нет");
  assert.ok(!/\sstyle="/.test(html), "встроенных стилей нет");
});

test("§22 кабинет преподавателя: модуль грузится лениво (import()), статических импортов teacher.ts из общего кода нет", () => {
  const main = readFileSync(join(ROOT, "web", "src", "main.ts"), "utf8");
  assert.match(main, /import\("\.\/screens\/teacher\.ts"\)/);
  assert.ok(!/^import \{[^}]*\} from "\.\/screens\/teacher\.ts"/m.test(main), "нет статического импорта кабинета");
  for (const f of walk(join(ROOT, "web", "src")).filter((x) => x.endsWith(".ts") && !/screens[\\/]teacher/.test(x))) {
    const src = readFileSync(f, "utf8");
    assert.ok(!/^import (?!type)[^;]*from "[^"]*screens\/teacher[^"]*"/m.test(src) && !/^import (?!type)[^;]*from "\.\/teacher[^"]*"/m.test(src), f);
  }
});

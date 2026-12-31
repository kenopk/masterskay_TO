// Сборка клиента: build/js (выход tsc) + index.html + стили + шрифты → dist/demo | dist/college.
// Запуск: node tools/build_web.mjs demo|college  (сначала `tsc -p tsconfig.json` и tools/build_bank.py).
// Только встроенные модули Node.js (node:fs, node:path) — https://nodejs.org/api/fs.html
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const mode = process.argv[2];
if (mode !== "demo" && mode !== "college") {
  console.error("использование: node tools/build_web.mjs demo|college");
  process.exit(2);
}
const out = join(ROOT, "dist", mode);
const need = (p, hint) => { if (!existsSync(p)) { console.error(`нет ${p} — ${hint}`); process.exit(1); } };
need(join(ROOT, "build", "js", `entry-${mode}.js`), "сначала npm run compile");
need(join(ROOT, "dist", "bank", "bank.public.json"), "сначала npm run build:bank");

rmSync(out, { recursive: true, force: true });
mkdirSync(out, { recursive: true });
// §28: версия сборки — хеш кода, стилей и банка. Pages и сервер колледжа отдают js/css с кэшем (10 мин / 1 ч), имена файлов
// постоянные — поэтому ко входу, стилям, банку демо и к каждому относительному импорту модулей добавляется ?v=<версия>:
// после выкладки браузер берёт новые файлы, а не смесь старых и новых модулей.
const listAll = (d) => readdirSync(d).sort().flatMap((f) => (statSync(join(d, f)).isDirectory() ? listAll(join(d, f)) : [join(d, f)]));
const hsh = createHash("sha256");
for (const f of [...listAll(join(ROOT, "build", "js")), ...listAll(join(ROOT, "web", "styles")), join(ROOT, "web", "index.html"),
  join(ROOT, "dist", "bank", mode === "demo" ? "bank.demo.json" : "bank.public.json")]) hsh.update(f.slice(ROOT.length)).update(readFileSync(f));
const BUILD = hsh.digest("hex").slice(0, 10);
const html = readFileSync(join(ROOT, "web", "index.html"), "utf8").replace("__ENTRY__", `entry-${mode}`)
  .replace(/(<script type="module" src="js\/[^"?]+\.js)"/, `$1?v=${BUILD}"`)
  .replace(/(<link rel="stylesheet" href="styles\/[^"?]+\.css)"/g, `$1?v=${BUILD}"`)
  .replace("<title>", `<meta name="ksik-build" content="${BUILD}">\n  <title>`);
writeFileSync(join(out, "index.html"), html);
// §22: в каждую сборку — только её код. Колледж: без демо-сервера (mock*, demo-учётки, ответы); демо: без HttpApi.
const OTHER = mode === "college" ? /[\\/](entry-demo|api[\\/]mock[^\\/]*|api[\\/]bank)\.js$/ : /[\\/](entry-college|api[\\/]http)\.js$/;
cpSync(join(ROOT, "build", "js"), join(out, "js"), { recursive: true, filter: (s) => !OTHER.test(s) && !s.endsWith(".map") });
// §28: относительные импорты модулей — с той же версией (import … from "./x.js", import("./x.js"), export … from "./x.js")
const SPEC = /(\b(?:from|import)\s*\(?\s*)(["'])(\.{1,2}\/[^"'?]+\.js)\2/g;
for (const f of listAll(join(out, "js")).filter((f) => f.endsWith(".js"))) {
  const t = readFileSync(f, "utf8");
  const u = t.replace(SPEC, (_m, pre, q, spec) => `${pre}${q}${spec}?v=${BUILD}${q}`);
  if (u !== t) writeFileSync(f, u);
}
cpSync(join(ROOT, "web", "styles"), join(out, "styles"), { recursive: true, filter: (s) => !s.endsWith(".source.json") });
cpSync(join(ROOT, "web", "public"), join(out, "public"), { recursive: true });
// §24: список распространённых паролей — для подсказки в браузере (источник — server/data, им же проверяет сервер)
mkdirSync(join(out, "public", "data"), { recursive: true });
cpSync(join(ROOT, "server", "data", "common-passwords.txt"), join(out, "public", "data", "common-passwords.txt"));
// значок вкладки и в корне (браузер сам запрашивает /favicon.ico)
cpSync(join(ROOT, "web", "public", "icons", "favicon.ico"), join(out, "favicon.ico"));
cpSync(join(ROOT, "dist", "bank", "media"), join(out, "media"), { recursive: true });
if (mode === "demo") {
  mkdirSync(join(out, "content"), { recursive: true });
  cpSync(join(ROOT, "dist", "bank", "bank.demo.json"), join(out, "content", "bank.demo.json"));
}

// Страховка режима колледжа: ни одного файла с ключами ответов в статике.
const walk = (d) => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
const files = walk(out);
if (mode === "college") {
  const leak = files.filter((f) => /bank\.(demo|answers)\.json$/.test(f) || (f.endsWith(".json") && readFileSync(f, "utf8").includes('"answers"')));
  if (leak.length) { console.error("УТЕЧКА ОТВЕТОВ в сборке колледжа:", leak); process.exit(1); }
}
// §22: страховка «нет секретов в коде»: ключи, токены, приватные ключи, пароли в явном виде (как gitleaks)
const SECRET_RX = [/-----BEGIN [A-Z ]*PRIVATE KEY/, /\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/, /\bgh[pousr]_[A-Za-z0-9]{36}\b/, /\bgithub_pat_[A-Za-z0-9_]{60,}/,
  /\bxox[abposr]-[A-Za-z0-9-]{10,}/, /\bAIza[0-9A-Za-z_-]{35}\b/, /\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}/, /KSIK_(?:SECRET|ACT_KEY|SALT)\s*=\s*\S/];
const secretHits = files.filter((f) => /\.(js|html|css|json|txt|svg)$/.test(f)).flatMap((f) => {
  const t = readFileSync(f, "utf8");
  return SECRET_RX.filter((rx) => rx.test(t)).map((rx) => `${f.slice(out.length + 1)}: ${rx}`);
});
if (secretHits.length) { console.error("ПОХОЖЕ НА СЕКРЕТ в сборке:", secretHits); process.exit(1); }
if (mode === "college" && files.some((f) => /[\\/]api[\\/]mock/.test(f))) { console.error("демо-сервер попал в сборку колледжа"); process.exit(1); }
const size = files.reduce((s, f) => s + statSync(f).size, 0);
console.log(`dist/${mode}: файлов ${files.length}, ${(size / 1024).toFixed(0)} КБ, версия ${BUILD}`);

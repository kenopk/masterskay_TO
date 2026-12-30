// Сборка клиента: build/js (выход tsc) + index.html + стили + шрифты → dist/demo | dist/college.
// Запуск: node tools/build_web.mjs demo|college  (сначала `tsc -p tsconfig.json` и tools/build_bank.py).
// Только встроенные модули Node.js (node:fs, node:path) — https://nodejs.org/api/fs.html
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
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
const html = readFileSync(join(ROOT, "web", "index.html"), "utf8").replace("__ENTRY__", `entry-${mode}`);
writeFileSync(join(out, "index.html"), html);
cpSync(join(ROOT, "build", "js"), join(out, "js"), { recursive: true });
cpSync(join(ROOT, "web", "styles"), join(out, "styles"), { recursive: true, filter: (s) => !s.endsWith(".source.json") });
cpSync(join(ROOT, "web", "public"), join(out, "public"), { recursive: true });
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
const size = files.reduce((s, f) => s + statSync(f).size, 0);
console.log(`dist/${mode}: файлов ${files.length}, ${(size / 1024).toFixed(0)} КБ`);

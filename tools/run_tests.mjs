// npm test: typecheck → test:web → test:server (CONTRACT §29.5).
// Раньше было `npm run typecheck && npm run test:web && npm run test:server`. Папка проекта лежит на сетевом диске
// (rclone FUSE, /mnt/project-files → /mnt/attach/project-files): за долгий test:web запись каталога в кэше диска может
// обновиться, и унаследованный рабочий каталог процесса «пропадает» — следующий `npm run` падал на старте с
// ENOENT uv_cwd, до тестов дело не доходило. Здесь каждый шаг запускается с cwd = абсолютный путь проекта
// (каталог открывается заново по пути), а не с унаследованным рабочим каталогом; без вложенного npm.
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const STEPS = [
  // tsc — как у npm: поиск по PATH с node_modules/.bin впереди (на сетевом диске у файлов нет права запуска,
  // тогда берётся установленный в системе tsc — так же делал npm run typecheck)
  ["typecheck", "tsc", ["-p", "tsconfig.tests.json"]],
  ["test:web", process.execPath, ["--test", "tests/web/*.test.ts"]],
  ["test:server", "python3", ["-m", "unittest", "discover", "-s", "tests/server", "-t", ".", "-v"]],
];

const PATH = [join(ROOT, "node_modules/.bin"), process.env.PATH ?? ""].join(":");
const sleep = (ms) => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
for (const [name, cmd, args] of STEPS) {
  console.log(`\n> ${name}`);
  let r;
  for (let i = 0; i < 3; i++) {   // не удалось даже запустить (каталог временно недоступен) — ещё раз
    r = spawnSync(cmd, args, { cwd: ROOT, stdio: "inherit", env: { ...process.env, INIT_CWD: ROOT, PATH: PATH } });
    if (!r.error) break;
    console.error(`${name}: не запустился (${r.error.code ?? r.error.message}), повтор через 2 с`);
    sleep(2000);
  }
  if (r.error || r.status !== 0) {
    console.error(`\n${name}: ${r.error ? `не запустился — ${r.error.message}` : `код ${r.status ?? r.signal}`}`);
    process.exit(r.status || 1);
  }
}
console.log("\nnpm test: typecheck, test:web, test:server — OK");

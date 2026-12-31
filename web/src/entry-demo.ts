// Точка входа ДЕМО (GitHub Pages /play/): сервер в браузере, банк с ответами.
import { MockApi } from "./api/mock.ts";
import { start } from "./main.ts";

// §28: версия сборки (meta ksik-build, ставит tools/build_web.mjs) — новый банк не берётся из кэша браузера
const build = document.querySelector<HTMLMetaElement>('meta[name="ksik-build"]')?.content;
void start(new MockApi({ bankUrl: `content/bank.demo.json${build ? `?v=${encodeURIComponent(build)}` : ""}` }));

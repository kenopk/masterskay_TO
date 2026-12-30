// Точка входа ДЕМО (GitHub Pages /play/): сервер в браузере, банк с ответами.
import { MockApi } from "./api/mock.ts";
import { start } from "./main.ts";

void start(new MockApi({ bankUrl: "content/bank.demo.json" }));

// Точка входа КОЛЛЕДЖА: настоящий сервер, ответы проверяются только на сервере.
import { HttpApi } from "./api/http.ts";
import { start } from "./main.ts";

void start(new HttpApi("/api"));

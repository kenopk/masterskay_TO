# КОНТРАКТ «Мастерская КСиК» v1 (Глава 1 + сервер)
ПРОГРАММИСТ · 22.12.2026 · ред. 2 (ПРОГРАММИСТ-СЕРВЕР: §11 внесён в API — §11.6). **Единственный источник правды** для программиста сервера, программиста клиента, методиста и искателя. Меняем только через запись на доске `team/BOARD.md` («КОНТРАКТ: изменение …») + правку этого файла.
Основа: `research/programmer/architecture.md` (ред. 2), `teacher-data-spec.md`. Где контракт расходится с ними — прав контракт (расхождения перечислены в §9).

---

## 1. Структура (папка `app/` = корень репозитория kenopk/masterskay_TO рядом с `site/ docs/ design/`)
```
CONTRACT.md            этот файл
package.json           скрипты сборки и тестов (dev-зависимости: typescript 7.1.2, @types/node 22.20.8 — для типов тестов)
tsconfig.json          web/src → build/js;  tsconfig.tests.json — проверка типов web/ + tests/web/
.github/workflows/deploy.yml   демо → Pages: site/ в корень, игра в /play/
content/               БАНК ЗАДАНИЙ (методист, искатель) — формат: content/SCHEMA.md
  schema/*.schema.json JSON Schema 2020-12
  bank.json            версия банка и список глав
  media/               фото (jpg) + photos.json (атрибуция + зоны-полигоны)
  chapter-1/           chapter.json, wo-*.json (+ wo-*.answers.json), endless*.json, attestation*.json
tools/
  build_bank.py        content/ → dist/bank/ (проверка ссылок, 100 вариантов, непрозрачные id, разделение ответов)
  build_web.mjs        tsc-выход + html/css/шрифты → dist/demo/ или dist/college/
  tokens_to_css.py     web/styles/tokens.source.json (копия design/color/tokens.json) → web/styles/tokens.css
web/
  index.html           одна страница, режим подставляет build_web.mjs
  src/main.ts          роутер по hash, экраны
  src/entry-demo.ts    точка входа демо (MockApi)
  src/entry-college.ts точка входа колледжа (HttpApi)
  src/api/types.ts     типы JSON из §4 (зеркало контракта)
  src/api/http.ts      HttpApi — fetch к /api
  src/api/mock.ts      MockApi — сервер в браузере, данные в localStorage
  src/core/*.ts        чистая логика (геометрия, проверка) — общая для mock и тестов
  styles/              tokens.css (генерат), app.css
  public/fonts/        Golos Text, JetBrains Mono (OFL), Evolventa (LPPL/GPLv2) + лицензии
server/
  app.py               WSGI-приложение: маршруты §4 + §11.6, CSRF, транзакции; `python3 -m server.app --port 8080` (разработка)
  wsgi.py              точка входа для gunicorn / uWSGI / mod_wsgi (README_SERVER.md)
  core.py · bank.py    запрос/ошибки/время · банк в памяти и варианты §6
  auth.py              вход, регистрация, сессии, роли, блокировка
  play.py              главы, наряды, лестница ТАКТ, бесконечный тест, аттестация, акт
  teacher.py           кабинет: таблица/поиск/сортировка, разбор, частые ошибки, CSV, удаление, блокировка
  static.py            отдача dist/college тем же процессом
  db.py                схема SQLite (WAL), подключение
  checks.py            проверка ответов (зеркало web/src/core/check.ts)
  security.py          scrypt-пароли, токены сессий, первичные пароли
  manage.py            CLI: init-db, load-bank, create-teacher, set-password, create-group, assign-group, backup
tests/
  fixtures/check-cases.json   ОБЩИЕ случаи проверки ответов: гоняются и в Python, и в Node
  server/test_*.py     python -m unittest
  web/*.test.ts        node --test
dist/                  (в .gitignore) bank/, demo/, college/
```

## 2. Стек и версии (проверено 22.12.2026)
| Что | Версия | Почему |
|---|---|---|
| Node.js (сборка, тесты) | ≥ 22.18 (локально 22.24), 22 в Actions | `node --test`, снятие типов .ts без флагов (`process.features.typescript = "strip"`) |
| TypeScript | **7.1.2** (`npm i -D typescript@7.1.2`, latest на npmjs.com) | `tsc` и проверяет типы, и выпускает ES-модули. **Сборщика нет** (esbuild не нужен): браузер грузит нативные модули, две точки входа вместо флагов сборки |
| Флаги TS | `strict`, `target ES2024`, `module esnext`, `moduleResolution bundler`, `allowImportingTsExtensions` + `rewriteRelativeImportExtensions`, `erasableSyntaxOnly`, `verbatimModuleSyntax` | импорты пишем с `.ts` → tsc переписывает в `.js`; те же файлы запускает Node в тестах. Без `enum`/`namespace` |
| Клиент | без фреймворка; DOM + нативные модули; маршруты `location.hash` | architecture.md §1.2 |
| Python | 3.13+ (документация 3.15), **только стандартная библиотека** | WSGI (PEP 3333), `sqlite3`, `hashlib.scrypt`, `secrets`, `hmac`, `json`, `csv` |
| БД | SQLite 3, `journal_mode=WAL`, `foreign_keys=ON` | architecture.md §5.1 |
| WSGI-сервер в колледже | один проверенный (mod_wsgi или процесс за nginx) — выбор с админом | `wsgiref` — только разработка и `wsgiref.validate` в тестах |

## 3. Две сборки одного клиента
| | `npm run build:demo` → `dist/demo/` (GitHub Pages, `/play/`) | `npm run build:college` → `dist/college/` + `server/` |
|---|---|---|
| Точка входа | `entry-demo.ts` → `MockApi` | `entry-college.ts` → `HttpApi` |
| Данные | `content/bank.demo.json` (публичная часть **+ ответы**, флаг `demo:true`) грузится fetch-ем; прогресс — `localStorage` (ключ `ksik-demo-v1`) | банк в SQLite на сервере; ответы в браузер **никогда** не уходят |
| Проверка ответа | в браузере, `web/src/core/check.ts` | на сервере, `server/checks.py` |
| Баннер | всегда: «Демо: прогресс хранится в этом браузере. Ответы можно подсмотреть — это не аттестация.» | нет |
| Вход | логин `student` или `teacher` (любой пароль) — локальные демо-учётки | свои логины, scrypt, cookie-сессия |
| Аттестация | код `DEMO-0000` | одноразовый код преподавателя |

Правило: экраны знают только интерфейс `Api` (`web/src/api/types.ts`). Любая разница режимов — внутри `http.ts`/`mock.ts`. Демо и сервер дают **одинаковый JSON** на одинаковые запросы (кроме времени и id).

## 4. API (JSON по HTTPS, префикс `/api`)
Общее:
- Запрос/ответ `application/json; charset=utf-8`. Ошибка: HTTP-код + `{"error":{"code":"…","message":"текст для человека"}}`.
- Коды: `bad_request` 400 · `unauthorized` 401 · `bad_credentials` 401 · `forbidden` 403 · `csrf` 403 · `must_change_password` 403 · `blocked` 403 (§11.6) · `not_found` 404 · `conflict` 409 · `locked` 423 (+`retryAfterSec`) · `code_invalid` 400 · `not_implemented` 501 (заглушки каркаса).
- Все изменяющие запросы (POST/PUT/DELETE): заголовок `X-KSIK: 1` и `Origin` = свой хост, иначе `csrf`.
- Сессия: cookie `__Host-sid` (Secure; HttpOnly; SameSite=Lax; Path=/), в БД — SHA-256 токена. Разработка по http://localhost: `KSIK_DEV=1` → имя `ksik_sid` без Secure.
- Пока `mustChangePassword` — всё, кроме `auth/me`, `auth/logout`, `auth/change-password`, отвечает `must_change_password`.
- Время — ISO 8601 UTC строкой. Координаты на фото — доли 0..1 **исходного** снимка (x вправо, y вниз).

### 4.1 Вход
| Метод, путь | Запрос | Ответ 200 |
|---|---|---|
| `POST /auth/login` | `{group, login, password}` — §11.6 | `{user: Me}`; ставит cookie. Промах — `bad_credentials` (одно сообщение на любой промах); 5 промахов → `locked` 5 мин |
| `POST /auth/logout` | — | `{ok:true}` |
| `GET /auth/me` | — | `{user: Me}` или 401 |
| `POST /auth/change-password` | `{oldPassword, newPassword}` (8–1024 символа) | `{ok:true}` |

```ts
Me = { id: number, login: string, role: "student"|"teacher"|"admin",
       name: { last: string, first: string, middle: string|null },
       group: { id: number, name: string } | null, mustChangePassword: boolean }
```

### 4.2 Студент
| Метод, путь | Запрос | Ответ 200 |
|---|---|---|
| `GET /chapters` | — | `{chapters: ChapterCard[]}` — главы банка + карточки `plan` из bank.json (id `plan-N`, state `locked`/`soon`), по `no` |
| `GET /chapters/{chapterId}` | — | `{chapter: ChapterDetail}` |
| `POST /work-orders/{woId}/run` | — | `{run: RunState}` — продолжить незакрытый или начать новый (режим `train`) |
| `POST /chapters/{chapterId}/endless` | — | `{run: RunState}` — бесконечный тест главы (режим `endless`) |
| `GET /runs/{runId}` | — | `{run: RunState}` |
| `POST /runs/{runId}/next` | — | `{attempt: AttemptView}` или `{done: true, run: RunState}`. **= «task/:id/start» из ТЗ**: задание и вариант выбирает сервер (клиент не может «перебирать» варианты) |
| `POST /attempts/{attemptId}/answer` | `{response: Response, actions: Action[]}` | `AnswerResult` (тренировка/бесконечный) или `{accepted:true, run}` (аттестация) |
| `POST /attempts/{attemptId}/inspect` | `{pointId}` | `{fact: Fact}` — только движок `diag`; факт открывается после действия и пишется в `action` |
| `POST /runs/{runId}/events` | `{events: {kind:"tab_hidden"|"tab_visible"|"copy"|"paste", at, data?}[]}` | `{ok:true}` (флаги М09, без санкций) |

```ts
ChapterCard = { id: string, no: number, title: string, room: string,
  state: "open"|"locked"|"soon", progressPct: number,        // % закрытых нарядов
  attestation: { available: boolean, passed: boolean|null, scorePct: number|null } }
ChapterDetail = ChapterCard & { pk: string[], sections: { id: string, no: string, title: string,
  lecture: LectureRef|null, workOrders: WorkOrderCard[] }[] }
WorkOrderCard = { id: string, no: string, title: string, client: string, request: string,
  types: string[], taskCount: number, status: "not_started"|"in_progress"|"closed",
  correct: number, total: number, returns: number, firstTryPct: number|null }
LectureRef = { label: string, url: string|null }
RunState = { id: number, mode: "train"|"endless"|"exam", workOrderId: string|null, chapterId: string,
  status: "in_progress"|"closed", position: number, total: number, correct: number,
  returns: number, firstTryPct: number|null, variant: number }
AttemptView = { id: number, runId: number, mode: RunState["mode"], isReturn: boolean,
  task: { key: string, no: number, of: number, type: TaskType, engine: Engine,
          level: string, pk: string[], title: string, sub: string|null },
  variant: number, bankVersion: string, hintLevel: 0|1|2|3,
  photo: PhotoView|null, payload: Payload }          // payload — §4.5, БЕЗ ответов
PhotoView = { id: string, src: string, width: number, height: number, caption: string,
  credit: { title: string, author: string, license: string, licenseUrl: string, sourceUrl: string } }
Action = { seq: number, kind: "click"|"unmark"|"assign"|"select"|"input"|"zoom"|"inspect",
  tMs: number, x?: number, y?: number, zoom?: number, data?: object }   // tMs — от показа задания
AnswerResult = { result: "correct"|"wrong"|"partial", score: number, errorCode: string|null,
  feedback: { level: 0|1|2|3, text: string,
              marks?: { index: number, verdict: "hit"|"miss", zoneName: string }[], // find: по каждой отметке
              focus?: { x: number, y: number, w: number, h: number },              // level 2: зона поиска
              lecture?: LectureRef },                                               // level 3
  retry: { attemptId: number, hintLevel: 1|2 } | null,  // тот же экземпляр, новая попытка
  requeued: boolean,                                    // level 3: вернётся в другом варианте
  run: RunState, replayed?: true }                      // replayed: повторная отправка (идемпотентно)
Fact = { pointId: string, label: string, text: string, norm: boolean, extra: string|null }
```
**Лестница ТАКТ (сервер).** Ошибка 1 → `level 1` (что отмечено: «Ты отметил разъёмы SATA…»); ошибка 2 → `level 2` + `focus` (¼ кадра из ключа); ошибка 3 → `level 3` + `lecture`, `requeued:true`, экземпляр уходит в очередь и вернётся **другим вариантом** (§6). Верный ответ **не раскрывается** никогда во время наряда. Верно → `level 0`, короткий факт из ключа (`answer.okText`).
**Закрытие наряда:** все задания имеют верный ответ (возвраты тоже) → `status:"closed"`, «НАРЯД ЗАКРЫТ». `firstTryPct` = доля заданий, решённых первой попыткой.
**Бесконечный тест:** раунд = `roundSize` (10) вопросов из пула главы, выбор детерминирован (вариант студента, номер раунда); ошибка → вопрос вернётся другим вариантом; раунд закрыт при 100 %.

### 4.3 Аттестация и акт
| Метод, путь | Запрос | Ответ 200 |
|---|---|---|
| `POST /attestation/join` | `{code}` | `{exam: ExamAttemptState}` (создаёт run режима `exam`; 20 заданий из пула по варианту студента) или `code_invalid` |
| `POST /runs/{runId}/next`, `POST /attempts/{id}/answer` | как в 4.2 | ответ без отклика: `{accepted:true, run}` |
| `POST /attestation/{examAttemptId}/finish` | — | `{result: ExamResult}` |
| `GET /attestation/{examAttemptId}` | — | `{exam: ExamAttemptState, result: ExamResult|null}` |
| `GET /acts/{actId}` | — | `{act: Act}` (свой акт; преподавателю — акты своих групп) |

```ts
ExamAttemptState = { id: number, runId: number, chapterId: string, total: number, answered: number,
  startedAt: string, closesAt: string, timePerTaskSec: number|null }
ExamResult = { scorePct: number, correct: number, total: number, passPct: 80, passed: boolean,
  wrong: { no: number, lecture: LectureRef|null }[],     // номера вопросов + пункт лекции, без ответов
  actId: number|null }
Act = { id: number, code: string /* XXXXX-XXXXX */, student: Me["name"], group: string, chapter: string,
  date: string, variant: number, scorePct: number, workOrders: { no: string, title: string, firstTryPct: number|null }[],
  oral: { questions: string[], ok: boolean|null, comment: string|null } }
```
Код акта: `HMAC-SHA-256(ключ сервера, канон. строка акта)` → 50 бит → 10 символов Crockford Base32 (architecture.md §4.3). Ключ — только на сервере (в демо — `demo`, с пометкой).

### 4.4 Преподаватель (префикс `/api/t`, роль teacher|admin, только свои группы)
| Метод, путь | Запрос | Ответ 200 |
|---|---|---|
| `GET /t/groups` | — | `{groups: {id, name, specialty, students, online}[]}` |
| `GET /t/groups/{g}/table?chapter=ch1` | — | `{columns: {id, no, title, kind:"wo"|"attestation"}[], rows: {student: StudentRef, cells: Record<colId, Cell>, flags: number}[]}` |
| `GET /t/students/{u}?chapter=ch1` | — | `{student: StudentRef, workOrders: WorkOrderCard[], attempts: AttemptRow[], flags: FlagRow[], exams: ExamResult[]}` |
| `GET /t/attempts/{a}` | — | `{attempt: AttemptDetail}` — с верным ответом и кликами |
| `GET /t/groups/{g}/frequent-errors?chapter=ch1` | — | `{rows: {taskKey, label, wrongStudents, totalStudents, top: {label, count}[]}[]}` |
| `GET /t/groups/{g}/export.csv?chapter=ch1&kind=grades|attempts` | — | `text/csv; charset=utf-8`, UTF-8 с BOM, разделитель `;` |
| `POST /t/students/{u}/reset-password` | — | `{login, tempPassword}` (одноразовый, `mustChangePassword`) |
| `POST /t/attestation-codes` | `{groupId, chapterId, minutes?: 90, maxAttempts?: 1}` | `{examId, code, closesAt}` (код 8 символов, в БД — SHA-256) |
| `GET /t/acts/check/{code}` | — | `{valid, act?: Act}` |
| `POST /t/exam-attempts/{id}/oral` | `{ok: boolean, comment?}` | `{ok:true}` |
| `POST /t/runs/{runId}/reset` | — | `{ok:true}` (старый run → `archived`, не удаляется) |
| `PUT /t/students/{u}/variant` | `{chapterId, variant: 1..100}` | `{ok:true}` |
| `POST /t/groups/{g}/students` | `{students: {last, first, middle?}[]}` | `{created: {id, login, tempPassword}[]}` |

```ts
StudentRef = { id: number, login: string, name: Me["name"], variant: number }
Cell = { status: WorkOrderCard["status"]|"passed"|"failed", firstTryPct: number|null,
         correct: number, total: number, flags: number }
AttemptRow = { id: number, taskKey: string, label: string, mode: RunState["mode"], attemptNo: number,
  isReturn: boolean, result: AnswerResult["result"], errorCode: string|null, hintLevel: number,
  shownAt: string, answeredAt: string, durationMs: number, variant: number }
AttemptDetail = AttemptRow & { task: AttemptView["task"], photo: PhotoView|null,
  zones: { id: string, name: string, poly: [number, number][], target: boolean }[],  // для разбора К4
  payload: Payload, response: Response, answer: object /* ключ — только преподавателю */,
  actions: (Action & { zoneName: string|null })[], neighbors: { prevId: number|null, nextId: number|null } }
FlagRow = { kind: "tab_hidden"|"copy"|"paste"|"too_fast"|"spray"|"same_errors"|"two_devices",
            at: string, count: number, attemptId: number|null }
```
Служебное: `GET /api/health` → `{ok:true, version, bankVersion|null, db:"ok"}`. Админ (`/api/admin/*`) — этап 2, пока через `server/manage.py`.

### 4.5 Payload / Response по движкам (публичная часть и ответ студента)
| Движок | Типы | `payload` (в браузер) | `response` (от студента) |
|---|---|---|---|
| `find` | T01, T02 | `{mode:"single"|"all"}` — **зон нет** (имя зоны = подсказка ответа) | `{marks: {x,y}[]}` |
| `label` | T03 | `{zones: {id, poly}[]` (id непрозрачные, без имён), `labels: {id,text}[]}` (с лишними) | `{assign: Record<zoneId, labelId>}` |
| `diag` | T08 | `{client:{name,request,specs}, points:{id,label,at?:{x,y}}[], causes:{id,text}[], actions:{id,text}[]}` | `{cause, action}` (осмотренные точки сервер берёт из `inspect`) |
| `choice` | Q, T04 | `{options:{id,text}[], multiple:boolean}` | `{selected: string[]}` |
| `match` | Q, T05 | `{left:{id,text}[], right:{id,text}[]}` | `{pairs: Record<leftId, rightId>}` |
| `input` | Q, T11, T17 | `{kind:"number"|"text"|"hex", unit:string|null}` | `{value: string}` (как ввёл: «4,7», «0x41») |
| `uart` | T06 | `{format:"8N1", bits: (0|1)[], ask:"hex"}` (биты данных после старт-бита, как на линии) | `{value: string}` |
`TaskType = "T01"|"T02"|"T03"|"T04"|"T05"|"T06"|"T08"|"T11"|"T17"|"Q"` — коды каталога ИССЛЕДОВАТЕЛЯ (Q — вопрос теста). Ключи ответов — content/SCHEMA.md §4.

## 5. Модель данных (сокращённо; полная — architecture.md §5.3, SQL — `server/db.py`)
- Контент (из `dist/bank/`, версия неизменяема): `bank_version` · `photo` · `zone` · `task` (key `ch1/wo-1.3/t4`, chapter, work_order, type, engine) · `item` (bank_version, task_key, instance_no, `public_json`, `answer_json`) · `variant_map` (bank_version, task_key, variant 1..100 → instance_no).
- Люди: `user` (scrypt-хеш, must_change_pw, failed_logins, locked_until) · `study_group` · `enrollment` · `teacher_group` · `session` (token_sha256) · `variant_assignment`.
- Прохождение: `run` (mode train|endless|exam, archived) · `queue` (что вернётся и каким вариантом) · `attempt` (неизменяема) · `action` (клики, назначения, осмотры) · `flag` · `exam` (code_sha256, окно) · `exam_attempt` (score, passed, act_code, oral_ok) · `progress` (сводка для К2) · `audit_log` (только добавление).

## 6. Варианты (детерминированно)
1. `H(s) = int(SHA-256(UTF-8 s)[0:4 байта], big-endian)` — одинаково в Python (`hashlib`) и браузере (`crypto.subtle.digest`). Строки `s` — ровно как ниже, через `|`.
2. **Вариант студента** по главе: `v = 1 + H("variant|" + соль_курса + "|" + login + "|" + chapterId) mod 100`; преподаватель может переназначить (`PUT /t/students/{u}/variant`). Демо: соль `demo`.
3. **Экземпляр задания** для варианта: `instance = H("instance|" + taskKey + "|" + v) mod n` (n — число экземпляров). Таблицу `variant_map` строит `tools/build_bank.py` (100 строк на задание) — сервер и демо только читают её. **Совпали (версия банка, taskKey, v) → совпал экземпляр → совпал верный ответ.**
4. Генераторы (`uart-byte` и др.) разворачиваются в экземпляры **при сборке банка** (Python), в рантайме генераторов нет.
5. **Возврат «другим вариантом»**: `v_k = 1 + (v − 1 + 37·k) mod 100`, k = 1, 2, … — первый v_k, у которого экземпляр отличается от уже показанных в этом run (если экземпляр всего один — тот же).
6. **Цель — 100 вариантов**: для заданий на фото нужно ≥ 25 разных фото на тип (STS(25): 100 троек, любые две делят ≤ 1 фото — research/finder/README.md §4). В v1 экземпляров мало (1–3) — это допустимо, сборка печатает предупреждение «мало экземпляров: n < 25».
7. Порядок вариантов ответа (choice/labels/causes) перемешивается **при сборке** детерминированно; все id в `payload` — непрозрачные (`o7f3a`), чтобы id не подсказывал ответ.

## 7. Проверка ответов (сервер — истина; демо — та же логика)
- `find`: отметка попала в зону, если точка внутри полигона или ближе `tol` (доля длинной стороны, по умолчанию 0.006) к его границе. `single`: одна отметка в цели. `all`: каждая цель ≥ 1 отметка и нет отметок вне целей; иначе `partial` (есть верные) / `wrong`. Имя зоны для `feedback.marks` — из реестра зон (фон: «текстолит, здесь ничего нет» — зона `background`).
- `label`: все зоны подписаны и каждая подпись ∈ `accept[zone]`. `choice`: множество выбранных = множеству верных. `match`: все пары совпали. `input`: число — `|x − value| ≤ tol` (запятая = точка, единица из `unit`); hex — `int(value,16)`; текст — после trim+casefold ∈ `accept`. `uart`: hex-значение = `byte`; значение с обратным порядком бит → `errorCode` `E-UART-MSB`. `diag`: верные `cause` **и** `action` **и** осмотрены все `mustInspect`.
- Код ошибки: `answer.errors[<id зоны|варианта>]` → иначе `answer.defaultError` → иначе `E-<ENGINE>-WRONG`. Словарь кодов ведёт МЕТОДИСТ: `content/chapter-N/errors.json` (тексты ступеней ТАКТ, SCHEMA.md §8); вопросы устной защиты — `oral.json`.
- Обе реализации (`server/checks.py`, `web/src/core/check.ts`) обязаны проходить **общие случаи** `tests/fixtures/check-cases.json`. Новый движок = новые случаи в этом файле.

## 8. Сборка, тесты, выкладка
- `npm ci` · `npm run build:bank` · `npm run build:demo` · `npm run build:college` · `npm test` (= typecheck + `node --test` + `python3 -m unittest`).
- `.github/workflows/deploy.yml`: на push в main — `npm ci`, `npm test`, `build:demo`, сборка артефакта: `site/*` → корень, `dist/demo/*` → `play/` → Pages. Адреса: витрина https://kenopk.github.io/masterskay_TO/ , демо https://kenopk.github.io/masterskay_TO/play/ (путь регистрозависимый).
- Сервер локально: `KSIK_DEV=1 python3 -m server.app` (wsgiref, порт 8080, только разработка).

## 9. Расхождения с architecture.md (решено здесь)
1. Зоны для `find` в браузер **не отдаются** (было: «все зоны с именами»). Имя зоны раскрывает ответ при открытой консоли. Имя зоны, куда кликнул студент, сервер возвращает в `feedback.marks`.
2. `item` хранится по экземплярам + `variant_map` (было: UNIQUE(bank, task, variant)) — меньше дублирования, смысл тот же.
3. Пути API упрощены: `runs/{run}/next` вместо `task/:id/start` (сервер выбирает задание), `t/attestation-codes` вместо `t/exams`. Монитор аттестации (К7), К6 тепловая карта, XLSX, `/api/admin/*` — этап 2.
4. Коды «T04/T05 выбор/соответствие» из ТЗ координатора в каталоге ИССЛЕДОВАТЕЛЯ означают «Собери схему»/«Подключи модуль». Поэтому введено поле `engine` (`choice`, `match`…) отдельно от `type`: вопрос теста — `type:"Q"`, а T04/T05 в v1 реализуются движком `match`.

## 10. Состояние каркаса (22.12.2026)
Готово и проверено (`npm test`: 34 теста Node + 16 Python — зелёные; `build:demo`, `build:college` собираются; артефакт Pages собран локально с site/ из клона): контракт, схемы и примеры банка, `build_bank.py`, `check.ts` = `checks.py` (27 общих случаев), варианты (H совпадает с Python), схема БД + загрузка банка, WSGI-роутер со всеми маршрутами (501), CSRF, scrypt, HttpApi полностью, MockApi: вход + главы, экраны-заглушки, роутер.
Дальше: **сервер** — auth, runs/next/answer с лестницей ТАКТ и очередью возвратов (§4.2, §6.5), кабинет; **клиент** — поля заданий по движкам по макетам 04–07, 17, 10–11, MockApi остальное (та же логика, что на сервере); **контент** — полигоны по оригиналам, ≥ 25 экземпляров, коды ошибок.
В браузере сборка не открывалась (в среде нет браузера) — проверены HTTP 200 всех файлов демо через локальный сервер.

## 11. Требования заказчика от 22.12.2026 23:51 (обязательные, внести в API, БД, клиент)
1. **Группа при входе и регистрации.** Поле «Группа» из двух ячеек по 2 цифры, дефис между ними ставится автоматически и не вводится (пример: 52-55). Ввод только цифр, автопереход между ячейками, Backspace возвращает в первую ячейку, вставка «52-55» или «5255» раскладывается сама. На сервере формат проверяется регуляркой `^\d{2}-\d{2}$`. Вход = группа + логин + пароль (логин уникален внутри группы). Регистрация студента: ФИО (фамилия, имя, отчество — отдельные поля), группа, логин, пароль (дважды). Преподаватель может создавать студентов и сам.
2. **Кабинет преподавателя: поиск и сортировка.** Фильтр/сортировка по группе (список групп из БД + «все группы»), поиск по фамилии или имени (без учёта регистра, ё=е, частичное совпадение), сортировка по ФИО, группе, прогрессу, дате.
3. **Даты прохождения.** Хранить и показывать: дату и время закрытия каждого наряда, дату аттестации и её результат, дату завершения главы (допуск получен), дату последнего входа. В таблице группы — колонка «Пройдено» (дата завершения главы или «—»), в разборе студента — даты по нарядам. В выгрузке CSV — тоже.
4. **Удаление профилей.** Одиночное и массовое (чекбоксы в таблице + «выбрать всех на странице» + действие «Удалить»), с окном подтверждения, где названо число и ФИО (до 10 имён, остальное «и ещё N»). Удаление необратимо: стираются студент и все его попытки (каскад); в audit_log пишется кто, когда, сколько. Перед удалением кабинет предлагает «Выгрузить CSV выбранных».
5. **Блокировка пользователя.** Одиночно и массово. Заблокированный не может войти (сообщение «Учётная запись заблокирована. Обратитесь к преподавателю.»), его активные сессии сразу закрываются; данные сохраняются; разблокировка обратима. В таблице — значок и фильтр «заблокированные». Всё в audit_log.

### 11.6. API по §11 (ПРОГРАММИСТ-СЕРВЕР, 22.12.2026 — реализовано в server/, тесты tests/server/test_api.py)
Всё, что ниже, **добавляет** поля к §4 (старые поля не убраны). Клиенту: обновить `web/src/api/types.ts`, `http.ts`, `mock.ts`.

**Группа.** Имя группы — строка `NN-NN` (`^\d{2}-\d{2}$`, пример `52-55`). Неверный формат → `bad_request` с `field:"group"`.
**Вход** `POST /auth/login {group, login, password}`:
- студент: `group` обязателен; логин уникален **внутри группы** (без учёта регистра);
- преподаватель/админ: `group` пустой (`""` или `null`) — вход по логину сотрудника; в форме входа — ссылка «Я преподаватель» (поле группы скрыть);
- промах — `bad_credentials` (одно сообщение); 5 промахов → `locked` 5 мин;
- заблокирован (верный пароль) → **403 `blocked`**, `message: "Учётная запись заблокирована. Обратитесь к преподавателю."`.
**Регистрация студента** `POST /auth/register` → `{user: Me}` + cookie (как вход), `mustChangePassword:false`:
```ts
{ name: { last: string, first: string, middle?: string|null }, group: "NN-NN", login: string, password: string, password2: string }
```
Логин `^[A-Za-z0-9][A-Za-z0-9._-]{2,39}$`; пароль 8–1024, `password2` совпадает (если передан). Принимаются и плоские поля `{group, last, first, middle, login, password}` (форма из предложения клиента 21:10). Ошибки: `bad_request` (+`field`: `name.last|name.first|group|login|password|password2`), группа не создана → `not_found` («Группы 52-55 нет. Попроси преподавателя её создать»), логин занят в группе → `conflict`. Сервер можно запустить без самостоятельной регистрации (`KSIK_REGISTRATION=0` → `forbidden`).
**Даты** (ISO 8601 UTC или `null`): `ChapterCard.completedAt` — допуск получен (первая сданная аттестация); `WorkOrderCard.closedAt` — первое закрытие наряда; `ExamResult` + `examAttemptId: number, finishedAt: string|null`; `Cell.closedAt` (наряд — закрытие, колонка аттестации — дата аттестации); в строках таблицы `completedAt` (= «Пройдено»: дата первой сданной аттестации главы, допуск получен), `lastLoginAt`.

**Кабинет: группы** — `POST /t/groups {name:"NN-NN"}` → `{group:{id,name}}` (создаёт и привязывает к преподавателю; имя занято → `conflict`, привязать чужую группу — админ через `manage.py assign-group`). В `GET /t/groups` у группы добавлено `blocked: number`.

**Кабинет: таблица с поиском и сортировкой** — `GET /t/groups/{g}/table?chapter=ch1&q=&sort=&dir=&filter=`; `{g}` — id группы **или `all`** (все мои группы):
- `q` — часть фамилии/имени/отчества или логина: без учёта регистра, **ё = е**;
- `sort`: `name` (по умолчанию) · `group` · `progress` · `date` (completedAt, «—» в конце) · `lastLogin`; `dir`: `asc`|`desc`;
- `filter`: `all` (по умолчанию) · `blocked` · `active`.
```ts
GroupTable = { columns: …как в 4.4, groups: {id, name}[] /* мои группы для фильтра */, total: number,
  rows: { student: StudentRef, group: {id, name}, blocked: boolean, progressPct: number,
          completedAt: string|null, lastLoginAt: string|null, cells: Record<colId, Cell>, flags: number }[] }
Cell = { …как в 4.4, closedAt: string|null }   // в колонке attestation ещё scorePct: number|null
```
`GET /t/students/{u}` — к ответу добавлены `group:{id,name}`, `blocked`, `lastLoginAt`, `completedAt`; у `workOrders[]` — `closedAt`.
**CSV**: `GET /t/groups/{g|all}/export.csv?chapter=ch1&kind=grades|attempts[&ids=1,2,3]` — `ids` = «Выгрузить CSV выбранных». UTF-8 с BOM, `;`, CRLF, даты `ДД.ММ.ГГГГ ЧЧ:ММ` по Москве (UTC+3). grades: ФИО, группа, логин, вариант, по каждому наряду «статус» и «закрыт», прогресс %, аттестация %, допуск, дата аттестации, устная защита, «Пройдено», последний вход, заблокирован. Ячейки, начинающиеся с `= + - @`, экранируются `'`.

**Удаление** (необратимо) — `POST /t/students/delete {ids: number[]}` (1…500 id; одиночное = один id) → `{deleted: number}`. Все id должны быть студентами моих групп, иначе `forbidden` и ничего не удалено. Стираются: пользователь, сессии, вариант, прогресс, прохождения, попытки, действия, флаги, попытки аттестации. В `audit_log`: кто, когда, сколько (+ id), без ФИО. Окно подтверждения и «Выгрузить CSV выбранных» — на клиенте (данные из таблицы, CSV — `export.csv?ids=`).
**Блокировка** — `POST /t/students/block {ids: number[], blocked: boolean}` → `{updated: number, sessionsClosed: number}`. Блокировка закрывает все сессии сразу; данные сохраняются; разблокировка — `blocked:false`. Всё в `audit_log`.
**Создание студентов** `POST /t/groups/{g}/students {students: {last, first, middle?, login?}[]}` — `login` необязателен: без него сервер делает `ivanov.ii` (транслитерация, уникально в группе: `ivanov.ii2`…). Ответ прежний: `{created: {id, login, tempPassword}[]}`.

**Прочие уточнения сервера** (не меняют форму JSON): банк не загружен → 503 `bank_missing`; в режиме `exam` до `finish` в `RunState` `correct = 0`, `returns = 0`, `firstTryPct = null` (иначе виден результат). `AttemptDetail` для неотвеченной попытки: `result`, `answeredAt`, `response` = `null`. Отметка устной защиты — по `examAttemptId` из `ExamResult`. Код аттестации — 8 символов Crockford Base32 (без `I L O U`), ввод без учёта регистра, пробелы и дефисы игнорируются.

### 11.7. Единый кабинет преподавателя: область проверки (ПРОГРАММИСТ-КЛИЕНТ, 22.12.2026 — реализовано в server/teacher.py, tests/server/test_scope.py, mock-server.ts)
Требование заказчика: «кабинет преподавателя должен быть 1 на весь сайт, то есть у него выбор какие задания проверить, а не у каждого задания свой кабинет преподавателя». Клиент: в шапке один пункт «Кабинет» (`#/t`); вверху каждой вкладки кабинета — панель области: **Группа · Глава · Наряд · Задание · Период**; выбор хранится в hash-параметрах (`g, ch, wo, task, from, to`) и в `localStorage["ksik-t-scope-v1"]`. Ссылок «кабинет» из нарядов/заданий нет.

**Новые необязательные query-параметры** (все — к `GET /t/groups/{g|all}/table`, `/frequent-errors`, `/export.csv`, `GET /t/students/{u}`; без них ответы прежние):
- `wo` — id наряда выбранной главы (иначе 400 `field:"wo"`); `task` — ключ задания этого наряда (`ch1/wo-1.3/t4`; иначе 400 `field:"task"`), наряд при этом выводится из задания;
- `from`, `to` — даты `ГГГГ-ММ-ДД` **по Москве, включительно**, по времени ответа (`attempt.answered_at`); `from > to` → 400.

**Какие попытки входят в область:** глава — все режимы главы; наряд/задание — тренировка этого наряда (`run.mode='train'`, `run.archived=0`, `run.work_order_id=wo`). Период **сужает список студентов** до тех, у кого есть ответы области в эти даты (без периода — все студенты групп).

**Таблица** — новые поля ответа `level: "chapter"|"wo"|"task"`, `scope: {chapter, wo, task, from, to, level}`:
- `chapter` — как в §11.6 (колонки нарядов + аттестация);
- `wo` — `columns` = задания наряда `{id: taskKey, no, title, kind:"task", type}`; `cells[taskKey]` = `Cell` по попыткам задания: `status` (`closed` — решено, `in_progress` — пробовал, `not_started`), `firstTryPct` 100|0|null (первая попытка в области верна), `correct` (верных попыток), `total` = `attempts` (попыток), `closedAt` (первая верная), `lastAt`; `cells.wo` — ячейка самого наряда (как в §11.6); `progressPct` = % решённых заданий наряда;
- `task` — то же для одного задания + в строке `task: {attempts, firstTry: boolean|null, correct, lastResult, lastAnswer: string|null /* что ответил, словами: зоны отметок, выбранные варианты, введённое значение; без верного ответа */, lastAt, lastAttemptId /* → GET /t/attempts/{id}, разбор с кликами */, solvedAt, hintMax}`; `progressPct` 100|0.
**Частые ошибки** — по области (при наряде/задании — все строки, при задании `top` до 8); в ответе `scope`. **Разбор студента** — `attempts` по области; в ответе `scope`.
**CSV** `grades`: глава — как в §11.6; наряд — `ФИО;Группа;Логин;Вариант;№N: попыток;№N: верно с 1-й;№N: решено;…;Наряд X: статус;Наряд X: закрыт;Решено заданий, %`; задание — `…;Попыток;Верно с первой;Последний результат;Последний ответ;Дата последнего ответа;Решено;Подсказка ТАКТ (макс.)`. `attempts` — попытки области. Имя файла: `ksik-{группа|all}-{ch1|wo-1.3|wo-1.3-t4}[-{from}_{to}]-{kind}.csv`.
**Дерево для панели** — `GET /t/outline` → `{chapters: {id, no, title, available:true, workOrders: {id, no, title, tasks: {key, no, title, type, engine}[]}[]}[], soon: {no, title}[]}` (`soon` — будущие главы из плана банка, в панели видны как «скоро», выбрать нельзя).

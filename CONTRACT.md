# КОНТРАКТ «Мастерская КСиК» v1 (Глава 1 + сервер)
ПРОГРАММИСТ · 22.12.2026 · ред. 4 (ПРОГРАММИСТ-СЕРВЕР: §11 внесён в API — §11.6; 23.12.2026 — §12 правки заказчика: вход без группы, карточка студента, профиль с оценками, лекции; §13 навигация и время; §14 без повторов фото, «Пройти заново», расписание). **Единственный источник правды** для программиста сервера, программиста клиента, методиста и искателя. Меняем только через запись на доске `team/BOARD.md` («КОНТРАКТ: изменение …») + правку этого файла.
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
  teacher.py           кабинет: таблица/поиск/сортировка, разбор, частые ошибки, CSV, удаление, блокировка, карточка (§12.2)
  profile.py · config.py   профиль студента с оценками (§12.3) · правила оценивания (меняет преподаватель)
  lectures.py          лекции (§12.4)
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
| `POST /auth/login` | `{login, password}` — §12.1 (поле `group` старых клиентов игнорируется) | `{user: Me}`; ставит cookie. Промах — `bad_credentials` (одно сообщение на любой промах); 5 промахов → `locked` 5 мин |
| `POST /auth/logout` | — | `{ok:true}` |
| `GET /auth/me` | — | `{user: Me}` или 401 |
| `POST /auth/change-password` | `{oldPassword, newPassword}` (8–1024 символа) | `{ok:true}` |

```ts
Me = { id: number, login: string, role: "student"|"teacher"|"admin",
       name: { last: string, first: string, middle: string|null },
       group: { id: number, name: string } | null, mustChangePassword: boolean,
       passwordFromTeacher: boolean }   // §12.2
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
| `POST /t/students/{u}/reset-password` | — | `{login, tempPassword}` — = §12.2 `password` без тела (пароль от преподавателя, виден в карточке) |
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
   *Правка 23.12:* одно поле «Поиск по ФИО или группе». Первый непробельный символ — цифра → поиск по группе: префикс номера по цифрам (дефис и прочее отбрасываются: «5», «52», «52-», «52-5», «52-55», «525», «5255» находят 52-55). Иначе → часть фамилии/имени/отчества или логина (без регистра, ё = е). Пустой ввод — без фильтра. Клиент: `matchStudent` в web/src/core/text.ts (фильтрует загруженную таблицу и в демо, и с сервером); сервер: `teacher._sort_filter` — та же логика для `q`.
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
- `q` — если первый непробельный символ цифра: префикс номера группы по цифрам («52-5» и «525» → 52-55); иначе часть фамилии/имени/отчества или логина: без учёта регистра, **ё = е** (§11.2, правка 23.12). Логин, начинающийся с цифры, ищется только по группе. Мок `q` не принимает: клиент не передаёт его и фильтрует сам той же функцией `matchStudent`;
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


## 12. Правки заказчика от 23.12.2026 (ПРОГРАММИСТ-СЕРВЕР — реализовано в server/, web/src/api/mock-server.ts; тесты tests/server/test_v2.py, tests/web/api.test.ts)
Заменяет в §11.1 и §11.6 всё про группу при входе. Остальное §11 действует.

### 12.1. Вход без группы, логин уникален для всех
- `POST /auth/login {login, password}` — и для студентов, и для преподавателей (ссылка «Я преподаватель» больше не нужна). Поле `group`, если пришло, игнорируется.
- Группа `NN-NN` — **только при регистрации** (`POST /auth/register`, §11.6 без изменений).
- Логин уникален **глобально** (студенты и сотрудники вместе), без учёта регистра: занят → 409 `conflict`, `field:"login"` (регистрация, создание студентов, правка карточки). Автологины `ivanov.ii`, `ivanov.ii2`… — уникальны глобально.
- БД: миграция v1→v2 (`PRAGMA user_version` = 2). Если в старой БД есть одинаковые логины в разных группах — миграция не применяется целиком, лог называет логины; решение: `manage.py set-login ID НОВЫЙ` или `fix-logins` (README_SERVER.md §2).
- Клиент (типы): `Api.login(login, password)`; старая форма `login(group, login, password)` пока принимается (группа игнорируется) — убрать вместе с полем группы на экране входа.

### 12.2. Карточка студента: полный доступ преподавателя
**Решение по паролям** (координатор, объяснить заказчику): пароль, который задал преподаватель, хранится дополнительно открытым текстом (`user.teacher_pw`) и **виден преподавателю в карточке, пока студент не сменит пароль сам**. Студенту при входе с таким паролем `Me.passwordFromTeacher = true` → клиент **предлагает** (не требует) сменить. После смены студентом поле стирается; пароль студента — только scrypt-хеш, его не видит никто. Забыл — преподаватель задаёт новый и видит его. В `audit_log` — кто и когда задал пароль / правил данные (без самого пароля). `mustChangePassword` у студентов больше не ставится (остался для сотрудников).
| Метод, путь | Запрос | Ответ 200 |
|---|---|---|
| `GET /t/students/{u}?chapter=…` | как §4.4/§11.7 | + `account: StudentAccount` |
| `PATCH /t/students/{u}` | любые из `{last, first, middle, group:"NN-NN", login, blocked}` (или `{name:{last,first,middle}, …}`) | `{account: StudentAccount, changed: string[]}` |
| `POST /t/students/{u}/password` | `{password?}` — свой (8–1024, без пробелов по краям) или без поля — сгенерированный | `{login, password, account}`; сессии студента закрываются |
Проверки PATCH: ФИО 1–60 символов (`field:"name.last"`…); логин — формат §11.6 и уникальность (409); группа — формат (400 `field:"group"`), нет такой (404), не моя (403); `blocked:true` закрывает сессии. При смене логина вариант студента закрепляется (он считается от логина, §6.2). Перевод в группу пишется в `enrollment`. Чужой студент — 404.
```ts
StudentAccount = { id, login, name: Name, group: {id, name}|null, blocked: boolean, blockedAt: string|null,
  createdAt: string, lastLoginAt: string|null,
  password: { source: "teacher"|"student", teacherPassword: string|null, setAt: string|null, setBy: string|null /* ФИО */ },
  history: { at, action, text /* «Пароль задан преподавателем», «Сменил пароль сам», «Данные изменены преподавателем», … */,
             by: string|null, fields?: string[]|null }[] }   // последние 30, новые сверху
```

### 12.3. Профиль студента с оценками
`GET /me/profile` (студент — свой) и `GET /t/students/{u}/profile` (преподаватель — тот же JSON) → `{profile: StudentProfile}`. `PATCH /t/students/{u}/grades {chapterId, grade: 2|3|4|5|null, comment?}` — итоговая оценка главы вручную после устной защиты (null — снять) → `{profile}`.
**Правила по умолчанию** (`server/config.py`, меняет преподаватель/админ сервера; демо — `DEMO_RULES` в mock-server.ts): наряд **«зачёт»** — закрыт на 100 % (все задания решены, возвраты без ограничения); оценка — по доле заданий, решённых **с первой попытки**: ≥ 90 % → 5, ≥ 75 % → 4, ≥ 60 % → 3, иначе 2. Задание: «зачёт» — решено, оценка 5/2 по первой попытке. Аттестация — лучшая попытка, оценка по тому же правилу, **допуск** при ≥ 80 %. Итог главы (авто) — когда все наряды «зачёт» и есть допуск: среднее оценок нарядов и аттестации, 4,5 → 5. Ручная оценка главнее, у неё `label: "выставлено преподавателем"`.
```ts
StudentProfile = { student: {id, login, name, group}, rules: GradeRules, chapters: ChapterProfile[] }
GradeRules = { thresholds: {minPct, grade}[], minGrade: 2, woPass: "closed", admitPct: 80, chapterGrade: "mean"|"attestation" }
ChapterProfile = { id, no, title,
  workOrders: { id, no, title, status, solved, total, returns, firstTryPct, passed /*зачёт*/, grade: 2..5|null, closedAt, lectureId,
                tasks: { key, no, title, type, status, attempts, firstTry: boolean|null, firstTryPct: 100|0|null, passed, grade, closedAt }[] }[],
  endless: { rounds, closedRounds, lastClosedAt },
  attestation: { attempts, scorePct, grade, admitted /*допуск*/, passPct, finishedAt, examAttemptId, actId, oral: {ok, comment}|null },
  total: { workOrdersPassed, workOrdersTotal, passed /*глава зачтена*/, completedAt, autoGrade, grade /*итог*/, source: "teacher"|"auto"|null,
           manual: { grade, comment, at, by, label: "выставлено преподавателем" } | null } }
```
Оценки не хранятся — считаются при запросе (новое правило сразу действует). Хранится только ручная (`grade_override`, удаляется вместе с профилем).

### 12.4. Лекции
Источник — `content/chapter-N/lectures/N.M.md` (МЕТОДИСТЫ), формат — content/SCHEMA.md §9; `build_bank.py` разбирает Markdown в JSON-блоки (и для сервера, и для демо).
| Метод, путь | Ответ 200 |
|---|---|
| `GET /lectures` | `{chapters: LectureChapter[]}` — главы с лекциями по `no`, в т. ч. будущие (`state` из плана); у главы может быть `lectureFacts: LectureFact[]` (факты из лекций для экрана «Главы», content/SCHEMA.md §9.1, изменение 23.12 — сервер отдаёт как есть из банка) |
| `GET /lectures/{id}` (`1.3`) | `{lecture: Lecture}` или 404 |
```ts
LectureChapter = { id: "ch1", no, title, state: "open"|"locked"|"soon", lectures: LectureCard[], lectureFacts?: LectureFact[] }
LectureFact = { id, text, lectureId: "1.3", anchor: "1.3-p9", label: "Лекция 1.3, п. 9", section, draft: boolean, avoid: ["wo-1.3"] }
LectureCard = { id: "1.3", no: "1.3", title, status: string|null, workOrderId: "wo-1.3"|null, sections: {id, no, title}[], questionCount }
Lecture = { id, chapterId, no, title, status, workOrderId, intro: Block[], sections: { id: "1.3-p4", no: "4"|null, title, blocks: Block[] }[],
            questions: Inline[][] }
Block = {t:"p"|"note", text: Inline[]} | {t:"h3", id: "1.3-p4-1"|null, no: "4.1"|null, text: Inline[]} | {t:"ul"|"ol", items: Inline[][]}
      | {t:"table", head: Inline[][], rows: Inline[][][]} | {t:"code", text: string}
Inline = string | {b: string} | {i: string} | {code: string}      // рисовать textContent, без innerHTML
```
**Связи:** `WorkOrderCard.lectureId` (наряд N.M ↔ лекция N.M) — кнопка «Лекция» в наряде; `LectureRef` везде (участок, задание, ТАКТ ступень 3, ошибки аттестации) получил `lectureId: string|null` и `anchor: string|null` (id пункта) — открыть лекцию на нужном месте.

### 12.5. Атлас
В API и моке атласа нет (был только на клиенте: `web/src/screens/atlas-store.ts`, localStorage `ksik-atlas-v1`) — экран убирает ПРОГРАММИСТ-КЛИЕНТ. Демо: формат хранилища `ksik-demo-v1` → версия 3 (старые данные браузера пересоздаются).

### 12.6. Черновые главы и упрощённый клиент (ПРОГРАММИСТ-КЛИЕНТ, 23.12.2026 — server/play.py, mock-server.ts, tests/server/test_preview.py, tests/web/api.test.ts)
- **content/chapter-N/chapter.json**: необязательные `"draft": "текст пометки"` и `"preview": true` (внесены в `chapter.schema.json`). `build_bank.py` пробрасывает их в карточку главы банка (`draft: string|null`, `preview: boolean`); у наряда банка — `draft: boolean` (есть задания-черновики). Главы 2–3 включены в `bank.json → chapters`, из `plan` убраны.
- **Допуск к главе** (сервер и демо одинаково): первая глава банка открыта; следующая — `state:"locked"`, пока нет допуска (аттестация ≥ passPct) по предыдущей; `preview:true` — открыта без допуска. Старт наряда/тренировки закрытой главы студентом → 403 `forbidden`.
- `ChapterCard` + `draft: string|null`, `preview: boolean`; `ChapterDetail` + `hasEndless`, `hasAttestation` (у черновых глав их нет); `WorkOrderCard` + `draft: boolean`; `AttemptView.task` + `draft: boolean` → клиент показывает плашку «Черновик на проверку» у главы и у задания.
- Клиент: вход только логин + пароль (`Api.login(login, password)`), демо-вход — `Api.demoLogin?(role)` (пароли на экране не печатаются). Маршруты: `#/chapters` (синонимы `#/map`, `#/welcome`), `#/chapter/:id` (`/orders` — синоним), `#/lecture/:id?p=<якорь>`, `#/profile` (`#/atlas` → профиль). Атлас удалён. Ссылки `LectureRef` с `lectureId/anchor` ведут в читалку на пункт.

## 13. Назад/Вперёд и время на выполнение (правки заказчика 23.12.2026; ПРОГРАММИСТ-СЕРВЕР + ПРОГРАММИСТ-КЛИЕНТ — server/play.py, server/timing.py, server/limits.py, mock-server.ts; тесты tests/server/test_nav_timer.py, tests/web/navtimer.test.ts)
БД v3 (`PRAGMA user_version` = 3, миграция `migrate_v3`): `answer_draft(attempt_id, response_json, saved_at)`, `time_limit(group_id | teacher_id, kind 'wo'|'exam', target, minutes 1..600)`, `run.timer_started_at / limit_min / time_up_at`, `attempt.after_deadline`, `exam_attempt.auto_finished`. Демо: хранилище `ksik-demo-v1` → версия 4.

### 13.1. Навигация и черновики
- Номер задания = номер в прохождении (`AttemptView.task.no/of`); возврат другим вариантом — **тот же номер**. `RunState.slots: {no, status}[]`: `solved` (верно, закрыто) · `retry` (была ошибка, ответить заново) · `draft` (ответ выбран, не проверен) · `todo`; в аттестации только `answered` / `todo` (верно/неверно до сдачи не раскрывается).
- `POST /runs/{runId}/open {no}` → `TaskBundle {attempt, draft, prev, inspected, run}` | `{solved:{no, of, key, title, text, answeredAt, attempts}, run}` | `{done:true, run}`. `prev` — результат и подсказка ТАКТ последней проверки этого номера; `inspected` — уже осмотренные точки diag. `POST /runs/{id}/next` отдаёт тот же `TaskBundle`.
- `PUT /attempts/{id}/draft {response | null}` → `{ok, savedAt, run}`; черновик может быть неполным (diag без действия, match не все пары). 409 — попытка уже проверена, номер решён, run закрыт (аттестация сдана/время вышло).
- **Наряд/тренировка:** до «Проверить» ответ — черновик (на сервере: переживает перезагрузку и смену устройства), уходить на любой номер можно. «Проверить» — попытка: верно — номер закрыт; неверно — лестница ТАКТ как была (тот же экземпляр → затем другой вариант под тем же номером), прежний ответ становится черновиком новой попытки. Попытки и «с первой попытки» не меняются.
- **Аттестация — классический тест:** ответы — черновики, навигация свободная, менять сколько угодно; `POST /attestation/{id}/finish` проверяет все черновики на сервере, без ответа = неверно; после сдачи изменить нельзя. `POST /attempts/{id}/answer` в аттестации = сохранить черновик (`{accepted, run}`), `next` без неотвеченных отдаёт `{done}` без закрытия.

### 13.2. Время на выполнение
- `GET /t/time-limits?group=<id|all>&chapter=ch1` → `{limits: TimeLimits}`; `PUT /t/time-limits {group, chapter, limits:[{kind:"wo"|"exam", target, minutes: 1..600 | null}]}` → `{limits, changed}`. `TimeLimits = {group|null, chapter, rows:[{kind, target, no, title, minutes, defaultMinutes, effective, source:"group"|"default"|null}], maxMinutes:600}`. `group:"all"` — «для всех моих групп» (значение по умолчанию преподавателя); значение группы главнее; у группы с несколькими преподавателями из значений по умолчанию берётся меньшее, значение админа — для всех групп. Задаёт только преподаватель своей группы (чужая — 403, студент — 403); каждое изменение — `audit_log` `time_limits_set` (что было → что стало).
- Отсчёт: при первом открытии наряда/аттестации студентом, когда лимит есть (`timer_started_at` — время сервера). Пока run открыт, лимит перечитывается при каждом запросе (преподаватель может добавить время), после закрытия заморожен. У аттестации срок = раньшее из `started + лимит` и окна кода (`exam.closes_at`). Фоновых потоков нет: истечение проверяется при любом запросе (студент: run/open/next/draft/answer/attestation/chapters/profile; кабинет: таблица, карточка, профиль студента).
- `RunState.timer` / `ExamAttemptState.timer = {limitMin, startedAt, deadline, serverNow, leftSec, over, overMin, finishedAt} | null`. Клиент показывает остаток по `deadline − serverNow` и `performance.now()` (часы браузера не участвуют): мм:сс, последняя минута — цветом без мигания, диктору — раз в минуту и в начале последней минуты.
- **Правило по истечении.** Аттестация сдаётся автоматически с теми ответами, что есть (без ответа — неверно), `finishedAt` = срок, `auto_finished = 1`. Наряд **не блокируется** (это тренировка, закрыть на 100 % всё равно нужно): фиксируется `time_up_at`, ответы после срока помечаются (`AnswerResult.late`, `AttemptRow.late`), превышение в минутах — вверх (10 с сверх срока = 1 мин).
- Время для людей: `WorkTime = {startedAt, finishedAt, spentMin, limitMin, overMin, timeUp}` — в ячейках таблицы кабинета (`Cell.time`: наряды и аттестация), в карточке (`tStudent.times`), в профиле (`WorkOrderProfile.time`, `attestation.time`).
- Демо-сид: группе 53-55 — наряд 1.3 15 мин, аттестация главы 1 20 мин; двое из 53-55 закрыли 1.3 позже срока; у демо-студента отсчёт 1.3 начинается при первом открытии.

## 14. Без повторов фото, «Пройти наряд заново», расписание работ (правки заказчика 23.12.2026, 22:05; ПРОГРАММИСТ — server/photos.py, server/schedule.py, server/play.py, mock-server.ts, web/src/core/photos.ts, web/src/core/msk.ts; тесты tests/server/test_photos_schedule.py, tests/web/schedule.test.ts)
БД v4 (`PRAGMA user_version` = 4, миграция `migrate_v4`): `photo_seen(user_id, photo_id, first_at, last_at, times)` (заполняется из прежних попыток), `attempt.photo_repeat`, `run.pass_no`, `schedule(group_id | teacher_id, kind 'wo'|'exam', target, state 'open'|'date'|'closed', opens_at, closes_at)`, `retake_limit(group_id | teacher_id, value 0..10)`. Демо: хранилище `ksik-demo-v1` → версия 5.

### 14.1. Без повторов фото
- Сервер помнит каждое фото, которое студенту показывалось (любое задание, наряд, перепрохождение, возврат после 3 ошибок, тренировка, аттестация). Повтор той же попытки после 1–2 ошибок — тот же экземпляр (не новый показ).
- ~~Выбор экземпляра детерминированно по варианту~~ — заменено §14.1а (24.12.2026). Задания без фото — по-прежнему экземпляр варианта (§6.3).
- Преподавателю: `GET /t/students/{u}` + `photos: {seen, repeats, lastRepeatAt, repeatTasks}`; `AttemptRow` + `photoRepeat: boolean`, `pass: number`. Карточка: блок «Фото и перепрохождения».
- Сколько фото нужно: `python3 -I tools/photo_coverage.py [--passes 4] [--returns 0.3] [--db var/ksik.db]` — раздел «Без повторов фото» (по заданиям, нарядам, базам; на задание за P прохождений нужно P × (1 + R) фото).

### 14.1а. Случайное фото при каждом открытии работы (правка заказчика 24.12.2026)
- **Выбор экземпляра с фото — случайный**: сервер `secrets.SystemRandom`, демо `crypto.getRandomValues`; не зависит от студента, варианта и задания. Кандидаты — все экземпляры задания (в т. ч. вне вариантов 1..100), у которых ни одно фото не видено (серия/сравни — все фото экземпляра). Невиденных нет — экземпляр с наименьшим числом виденных фото → у которого первое показываемое фото (у серии — фото первого шага) не видено → наименее давно показанное (`last_at`) → случайно; `attempt.photo_repeat = 1`. Вариант в попытке — запрошенный, если он и есть этот экземпляр, иначе первый вариант с этим экземпляром. Зеркала: `server/photos.py.choose` = `web/src/core/photos.ts.choosePhoto`.
- Фото отмечается «видел» **сразу при выдаче** (создание или замена попытки), не при ответе.
- **Повторный вход в работу** (`POST /work-orders/{id}/run` по начатому прохождению, `POST /chapters/{id}/endless` по начатому раунду; `server/play.py.refresh_unanswered` = `MockServer.refreshUnanswered`): каждое выданное, но **не тронутое** задание с фото получает новый случайный экземпляр с невиденным фото (та же попытка: `instance_no`, `variant`, `photo_repeat`, `shown_at` обновляются). Не тронутое = нет ответа, нет черновика (`answer_draft`), нет осмотренных точек/места (`inspected_json`) и нет прежнего ответа на этот номер. Если студент начал отвечать (черновик, осмотр, серия с отметками) или это повтор после ошибки — экземпляр **сохраняется**, чтобы не потерять ответ. Прохождение и прогресс не меняются. `GET /runs/{id}` (перезагрузка страницы, опрос) экземпляры не меняет. «Пройти заново» — новое прохождение, все экземпляры выбираются заново. Аттестация не обновляется (выданное остаётся до сдачи).
- Тесты: `tests/server/test_photos_schedule.py::test_reentry_gives_new_random_photo_until_pool_exhausted` (10 входов → 10 разных первых фото, черновик держит фото, затем повтор самого давнего), `tests/web/labs.test.ts` «§14.1а демо: 10 входов подряд в Лабу 1, Лабу 2 и 1.1».

### 14.2. «Пройти наряд заново»
- `POST /work-orders/{woId}/run` по закрытому наряду **не** начинает новое прохождение — отдаёт закрытое (клиент показывает итог). Новое — `POST /work-orders/{woId}/retake` → `{run}` (повтор запроса — то же начатое). 409: наряд не закрыт / лимит исчерпан (`retake: Retake`). 403 `closed` — наряд закрыт расписанием.
- Лимит — число перепрохождений (по умолчанию `config.RETAKES_DEFAULT = 3`, т. е. 4 прохождения всего); преподаватель меняет в «Расписании» (группа главнее «для всех групп», 0..10).
- В журнал (progress, таблица, профиль, CSV) идёт первая сдача; перепрохождения — отдельные run с `pass_no` 2.., их попытки помечены `pass`.
- `RunState.pass`; `WorkOrderCard` + `pass` (0 — не начат), `retake: {used, limit, left, available}`, `passes: {no, status, startedAt, closedAt, firstTryPct}[]`.

### 14.3. Расписание: открыть и закрыть работы
- `GET /t/schedule?group=<id|all>&chapter=ch1` → `{schedule: Schedule}`; `PUT /t/schedule {group, chapter, rows: [{kind, target, state: "open"|"date"|"closed"|null, opensAt?, closesAt?}], retakes?: 0..10|null}` → `{schedule, changed}`. `state:null` — убрать правило; `date` требует `opensAt`; `closesAt` > `opensAt`; у `closed` дата закрытия = момент сохранения (повторное «закрыть» ничего не меняет). Время — ISO 8601 UTC (принимается и с миллисекундами). Права — только преподаватель своей группы (админ — любой), `audit_log` `schedule_set`.
- `Schedule = {group|null, chapter, serverNow, timeZone:"Europe/Moscow", rows: [{kind, target, no, title, rule, inherited, source:"group"|"default"|null, effective: Access}], retakes: {value, default, effective, max}}`.
- Доступ студента сейчас (по серверному времени): `Access = {state: "open"|"locked"|"closed", opensAt, closesAt}` — в `WorkOrderCard.access`, `ChapterCard.attestation.access`. Нет правила — открыт. «Для всех моих групп» — по умолчанию, правило группы главнее; из правил по умолчанию нескольких преподавателей — самое строгое.
- Закрыт/ещё не открыт → **403 `closed`** (`{kind, target, state, opensAt, closesAt}`, сообщение с датой по Москве) на `run`, `retake`, `runs/{id}/next|open`, `attempts/{id}/draft|answer|inspect`, `attestation/join`. Незаконченный прогресс сохраняется, после открытия — с того же места. Идущая аттестация при закрытии сдаётся автоматически при первом же запросе (студент, кабинет, профиль): дата сдачи = момент закрытия, `auto_finished = 1`. Тренировка (endless) расписанием не закрывается.
- Клиент: время людям — `ДД.ММ.ГГГГ ЧЧ:ММ` по Москве независимо от часового пояса и языка браузера (`web/src/core/msk.ts`); ввод дат в кабинете — текстом `ДД.ММ.ГГГГ ЧЧ:ММ`. Кабинет → «Ещё» → «Расписание: открыть и закрыть работы…»: режим по каждому наряду и аттестации, «Открыть сейчас» / «Закрыть сейчас» (сохраняют строку сразу), «Открывать по одному наряду: с наряда X, первый — дата, каждые N дн.» (заполняет, сохраняет «Сохранить»), «Пройти наряд заново — до N раз».
- Демо-сид: у 53-55 наряды 1.5–1.8 откроются по одному в 2 дня с завтрашнего дня 09:00 МСК; Смирнов К. (52-55) прошёл 1.1 заново 3 раза (2 повтора фото), 1.2 — 1 раз.

## 15. Лабы и интерактив (правки заказчика 23.12.2026 вечер; ПРОГРАММИСТ-1 — server/checks.py, server/play.py, server/bank.py, server/photos.py, tools/build_bank.py, tools/series.py, tools/pool.py, tools/add_lab_tasks.py, web/src/core/check.ts, web/src/api/mock-server.ts, web/src/screens/engines*.ts, web/src/ui/result-toast.ts; тесты tests/server/test_labs.py, tests/web/labs.test.ts, tests/fixtures/check-cases.json)
Вид механик — `design/lead/labs-spec.md`, формат контента — `content/SCHEMA.md §12`. Старые ответы и задания работают без изменений.
### 15.1. Новые движки (публичная часть → ответ студента → ключ)
| Тип · движок | payload | response | ключ |
|---|---|---|---|
| T20 · `series` | `{photos:[id], steps:[{photo:i, title}]}`; в AttemptView — `photos: [PhotoView]` в том же порядке | `{marks: [{x,y} \| null] }` — по одной отметке на шаг (черновик может иметь null; «Проверить» — все шаги) | `steps:[{targets:[зоны], errors?, defaultError?}]` — шаг засчитан, если клик в любой зоне `targets` |
| T25 · `order` | `{items:[{id, text, photo?:i}]}` (+ `photos`) | `{order:[id…]}` — все шаги по одному разу | `order:[id…]`; половина на местах — partial |
| T26 · `uartbuild` | `{format:"8N1", show:"hex"\|"bin"\|"char", value}` | `{bits:[старт, d0…d7, стоп]}` — 10 значений 0/1 | `byte` |
| T21 · `choice` «что это» | + `highlight: poly` (подсвеченная зона) | как choice | как choice |
| T23 · `choice` «сравни» | + `photos:[idA, idB]`, вариант i = фото i (не перемешиваются) | как choice | как choice |
| T22 · `label` «подпиши» | + `pins: true` (булавки в центрах зон, подписи перетаскиваются) | как label | как label |
| T24 · `find` «неисправность» | как find (база `defect`) | как find | как find |
| T06 · `uart` | `ask: "hex"` (как было) или `"bin"` — ответ 8 цифр 0/1, старший слева | как было | как было |
Проверка: `check(engine, payload, answer, response, ctx)`; для серии `ctx.photos = {photoId: {zones, width, height}}`. Отклик серии — `feedback.marks[{index: номер шага, verdict, zoneName}]` (где отметка; верное место не раскрывается).
### 15.2. Стенд «Нет связи»: место неисправности
- `POST /api/attempts/{id}/locate {x, y}` (доли 0..1) → `{hit:false, text:"Здесь ошибки нет"}` или `{hit:true, text:"Неисправность здесь", fact:{pointId:"@зона", label, located:true, at:{x,y}}}`. Где неисправность — ключ сценария `faultZones:[{id, label, poly}]`; в браузер полигоны не уходят. Клик пишется в журнал действий (`click`, `data.locate`). Найденное место хранится в `attempt.inspected_json` как `"@зона"`, переносится на повторную попытку и приходит в `bundle.inspected` (`located: true`).
- Если у сценария есть `faultZones`, без найденного места ответ — `wrong`, код `E-DIAG-NOLOCATE` (проверка после `E-DIAG-NOINSPECT`). Нет `faultZones` (ошибка в программе) — клик всегда «Здесь ошибки нет», ответ засчитывается без места.
- Факт осмотра: `Fact` + необязательные `tool` (Чем), `expect` (Должно быть), `actual` (Есть), `why` (Вывод). Если в ключе только `text` вида «Чем: … · Должно быть: … · Есть: … · Почему: …», сервер и демо сами раскладывают его по полям.
### 15.3. Коды и тексты ТАКТ
`E-HEX-BIN` (в поле HEX введена верная ДВОИЧНАЯ запись; текст 1-й ступени пишет сервер: «00101101 — это двоичная запись … 0010 = 2, 1101 = D, ответ 0x2D»), `E-UART-LINE` (биты записаны в порядке линии), `E-UART-NEEDBIN`, `E-UART-START`, `E-UART-STOP`, `E-SERIES-MISS` (серия: «мимо в вопросах …» + текст errors.json), `E-DIAG-NOLOCATE`. Тексты 2–3 ступени — из errors.json, как раньше.
### 15.4. Прочее
- Без повтора фото (§14.1) для экземпляров с несколькими фото: экземпляр «свежий», только если не видено ни одно его фото; при выдаче отмечаются все (`Bank.photos_of`).
- Разметка в title/sub заданий и шагов: `**жирный**`, `_курсив_` (курсив только от границы слова: `CPU_FAN` не трогается). Клиент рисует strong/em (`rich()`), в таблицах преподавателя и подписях сервер/клиент убирают разметку (`plain_rich` / `plainRich`).
- ~~Подпись наряда `no`: строка («Лаба 1») — как есть~~ → §15.5.
- Уведомление итога в заданиях с фото — поверх фото вверху справа, ~10 с (`RESULT_TOAST_MS`), на экранах ≤ 1100 px — вверху окна.

### 15.5. Нумерация нарядов по порядку (правка заказчика 24.12.2026)
- `WorkOrder.no` в банке = **позиция наряда в главе** (`"{глава}.{N}"` по массиву `workOrders` chapter.json): ch1 — wo-1.9 (была «Лаба 1») = **1.1**, wo-1.10 («Лаба 2») = **1.2**, wo-1.1 = 1.3, wo-1.2 = 1.4 … wo-1.8 = 1.10; ch2 — wo-2.8 = 2.1 … wo-2.15 = 2.7; ch3 — wo-3.1 = 3.1. Считает `tools/build_bank.py`; поле `no` в content/*.json больше не показывается. **id нарядов не менялись** (прогресс, расписание, лимиты, журнал — по id).
- Все места показа берут `no` из банка: список нарядов, полоса наряда и крупный номер, итог, «Продолжить наряд», профиль, кабинет (таблица, CSV), расписание, время на выполнение, сообщение 403 `closed`.
- Лекция наряда — лекция его участка: `lectureId` = `sections[].lecture.lectureId` (у лаб нет). В списке нарядов — «<клиент> · Лекция 1.1», в полосе наряда — кнопка «Лекция 1.1»; у лекции `workOrderNo` («К наряду 1.3»). Лекции сохранили свои номера.
- Заголовки заданий и участков лаб без «Лаба N.» («Системный блок изнутри: найди узлы…»).
- Демо-сид: демо-студенту закрыты wo-1.1 и wo-1.2 (теперь наряды 1.3 и 1.4), лабы 1.1–1.2 не начаты; расписание «откроются по одному» — по-прежнему wo-1.5…wo-1.8 (теперь наряды 1.7–1.10).

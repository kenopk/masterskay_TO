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
| Аттестация | ~~код `DEMO-0000`~~ §26: открыта у 53-55, по расписанию у 54-55, закрыта у 52-55 | ~~одноразовый код преподавателя~~ §26: открывает преподаватель (сейчас или по расписанию) |

Правило: экраны знают только интерфейс `Api` (`web/src/api/types.ts`). Любая разница режимов — внутри `http.ts`/`mock.ts`. Демо и сервер дают **одинаковый JSON** на одинаковые запросы (кроме времени и id).

## 4. API (JSON по HTTPS, префикс `/api`)
Общее:
- Запрос/ответ `application/json; charset=utf-8`. Ошибка: HTTP-код + `{"error":{"code":"…","message":"текст для человека"}}`.
- Коды: `bad_request` 400 · `unauthorized` 401 · `bad_credentials` 401 · `forbidden` 403 · `csrf` 403 · `must_change_password` 403 · `blocked` 403 (§11.6) · `not_found` 404 · `conflict` 409 · `locked` 423 (+`retryAfterSec`) · ~~`code_invalid` 400~~ (§26: кода нет) · `captcha_failed` 400 / `captcha_required` 403 / `captcha_wrong` 400 (§26, `challenge` — новый вызов) · `not_implemented` 501 (заглушки каркаса).
- Все изменяющие запросы (POST/PUT/DELETE): заголовок `X-KSIK: 1` и `Origin` = свой хост, иначе `csrf`.
- Сессия: cookie `__Host-sid` (Secure; HttpOnly; SameSite=Strict — §22; Path=/), в БД — SHA-256 токена; в cookie нет роли и логина. Разработка по http://localhost: `KSIK_DEV=1` → имя `ksik_sid` без Secure.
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
| `POST /runs/{runId}/events` | `{events: {kind:"tab_hidden"|"tab_visible"|"copy"|"paste"|"screenshot", at, attemptId?, no?, data?:{via}}[]}` | `{ok:true, stored}` (флаги М09, без санкций; §25 — место, «возможный скриншот», лимиты) |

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
| `POST /attestation/join` | ~~`{code}`~~ `{chapterId}` (§26) | `{exam: ExamAttemptState}` (создаёт run режима `exam`; 20 заданий из пула по варианту студента; начатая — продолжается) или 403 `closed` / 409 `conflict` (в это открытие уже сдана) |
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
| ~~`POST /t/attestation-codes`~~ | — | §26: удалён (404). Аттестацию открывает `PUT /t/schedule` строкой `{kind:"exam", …}` |
| `GET /t/acts/check/{code}` | — | `{valid, act?: Act}` |
| ~~`POST /t/exam-attempts/{id}/oral`~~ | — | §26: удалён; устный ответ — `PUT /t/students/{u}/oral` |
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
**⚠ Заменено §22 (заказчик 30.12): открытого пароля больше нет, только хеши; вместо показа — одноразовая ссылка сброса.** ~~**Решение по паролям** (координатор, объяснить заказчику): пароль, который задал преподаватель, хранится дополнительно открытым текстом (`user.teacher_pw`) и **виден преподавателю в карточке, пока студент не сменит пароль сам**. Студенту при входе с таким паролем `Me.passwordFromTeacher = true` → клиент **предлагает** (не требует) сменить. После смены студентом поле стирается; пароль студента — только scrypt-хеш, его не видит никто. Забыл — преподаватель задаёт новый и видит его.~~ В `audit_log` — кто и когда задал пароль / правил данные (без самого пароля). `mustChangePassword` у студентов больше не ставится (остался для сотрудников).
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
- Отсчёт: при первом открытии наряда/аттестации студентом, когда лимит есть (`timer_started_at` — время сервера). Пока run открыт, лимит перечитывается при каждом запросе (преподаватель может добавить время), после закрытия заморожен. У аттестации срок = раньшее из `started + лимит` и ~~окна кода (`exam.closes_at`)~~ «закрыть в …» расписания (§26, читается живым). Фоновых потоков нет: истечение проверяется при любом запросе (студент: run/open/next/draft/answer/attestation/chapters/profile; кабинет: таблица, карточка, профиль студента).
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
- ~~`WorkOrder.no` = позиция в главе~~ — заменено §27.4 (31.12.2026): номер работы = номер её лекции.
- `WorkOrder.no` в банке = **позиция наряда в главе** (`"{глава}.{N}"` по массиву `workOrders` chapter.json): ch1 — wo-1.9 (была «Лаба 1») = **1.1**, wo-1.10 («Лаба 2») = **1.2**, wo-1.1 = 1.3, wo-1.2 = 1.4 … wo-1.8 = 1.10; ch2 — wo-2.8 = 2.1 … wo-2.15 = 2.7; ch3 — wo-3.1 = 3.1. Считает `tools/build_bank.py`; поле `no` в content/*.json больше не показывается. **id нарядов не менялись** (прогресс, расписание, лимиты, журнал — по id).
- Все места показа берут `no` из банка: список нарядов, полоса наряда и крупный номер, итог, «Продолжить наряд», профиль, кабинет (таблица, CSV), расписание, время на выполнение, сообщение 403 `closed`.
- Лекция наряда — лекция его участка: `lectureId` = `sections[].lecture.lectureId` (у лаб нет). В списке нарядов — «<клиент> · Лекция 1.1», в полосе наряда — кнопка «Лекция 1.1»; у лекции `workOrderNo` («К наряду 1.3»). Лекции сохранили свои номера.
- Заголовки заданий и участков лаб без «Лаба N.» («Системный блок изнутри: найди узлы…»).
- Демо-сид: демо-студенту закрыты wo-1.1 и wo-1.2 (теперь наряды 1.3 и 1.4), лабы 1.1–1.2 не начаты; расписание «откроются по одному» — по-прежнему wo-1.5…wo-1.8 (теперь наряды 1.7–1.10).

## 16. Движок «распиновка» (правки 29.12.2026; ПРОГРАММИСТ — tools/pinouts.py, tools/build_bank.py, server/checks.py, server/play.py, server/teacher.py, web/src/core/check.ts, web/src/api/mock-server.ts, web/src/screens/engine-pinout.ts; тесты tests/server/test_lock.py (Pinout, PinoutHint), tests/fixtures/check-cases.json (+10), tests/fixtures/pinouts-mini.json)
Данные разъёмов — `content/pinouts.json` (МЕТОДИСТ; формат принят на доске 29.12 23:55): `connectors.{id}: {name, view, note?, source:{title, url?, note?}, grid:{rows 1..8, cols 1..40}, latch?, chamfer?, signals:{sig:{text, kind: power|ground|pson|standby|signal|nc|data|sense}}, pins:[{no, row, col (с 0), signal, accept?:[sig], shape: square|rounded|round, color?, blocked?, label?}], extra?:[sig], short?:[правила]}`. Проверка файла — `pinouts.check_file()` (ошибки → сборка банка с ошибкой).
| Тип · движок | экземпляр в content | payload | response | ключ (только answers/bank.answers.json) |
|---|---|---|---|---|
| T27 · `pinout`, `mode:"assign"` «Распиновка» | `{id, pinout, mode:"assign", ask?:[no], showColors?(false), extra?}` | `{mode, connector:{name, view, rows, cols, latch, chamfer, pins:[{no,row,col,shape,color?,given?,label?}], blocked, note?}, source, labels:[{id:"o…", text}]}` — подписи перемешаны, id непрозрачные | `{assign:{"no": labelId}}` (только спрошенные контакты, ≤ 40 символов) | `accept{no:[labelId]}` (эквиваленты из `accept`), `pinNames`, `pinRows`, `pinCols`, `connRows`, `connCols`, `labelNames`, `errors?` |
| T28 · `pinout`, `mode:"short"` «Проверка БП скрепкой» | `{id, pinout, mode:"short", showColors?(true)}` | как выше без labels | `{pins:[a, b]}` — два разных контакта разъёма | `signals{no:sig}`, `kinds`, `names`, `rules` → исход `start` / `nothing` / `short` |
- Проверка: assign — по контактам, часть верно → `partial`, код ошибки по первому неверному (`E-…` из errors ключа); short — `start` = correct, иначе `E-PINOUT-SHORT` / `E-PINOUT-NOTHING`, не два контакта → `E-PINOUT-PICK2`. Результат несёт `pinout`: short `{result, text, pins}`, assign `{right, total, wrong}` (wrong в браузер не уходит).
- ТАКТ (защита от обмена ответами): 1-я ступень — «Неверно N из M контактов.» без номеров; со 2-й — ряд первой ошибки (`feedback.pinout.row`), у однорядного разъёма — его половина (`span:[c0,c1]`, «в левой/правой половине разъёма»). Верная распиновка не раскрывается никогда; на верный ответ — текст исхода + okText.
- Клиент: SVG из данных (оболочка, защёлка, срезы, формы гнёзд, цвет провода), источник под разъёмом; assign — перетаскивание мышью и пальцем (Pointer Events), «нажми гнездо → подпись», список `select` у каждого контакта («Списком (клавиатура)»); short — два гнезда, третий клик заменяет первый, «скрепка» дугой. Слишком быстрый ответ (< 1 с на контакт) — флаг `too_fast`.
- Работа только из заданий pinout может не иметь `*.answers.json`.

## 17. Работа зачтена на 80 % и защита от обмена ответами (правки 29.12.2026; по research/metodist/lock-and-anti-share.md; server/locks.py, server/play.py, server/teacher.py, server/db.py (миграция 5), mock-server.ts, web/src/core/shuffle.ts, screens/play.ts, student.ts, teacher.ts; тесты tests/server/test_lock.py, tests/web/lock.test.ts)
- **Закрытие.** Работа зачтена и заперта, если закрытое неархивное прохождение после последнего «Открыть снова» имеет «с первой попытки» ≥ `LOCK_PCT` (80, `server/config.py`; в демо `LOCKS.pct`), считается по сырой доле, без округления. `WorkOrderCard.lock` / `Cell.lock` = `{locked, scorePct, lockedAt, lockPct, reopens, reopenedAt, reopenedBy}`. Студент видит итог («Работа зачтена», штамп «РАБОТА ЗАЧТЕНА», «🔒 Зачтена · N %»), «Пройти заново» нет; `POST /api/work-orders/{id}/retake` → 403 `locked_by_score` (+ lock).
- **Открыть снова** (только преподаватель): `POST /api/t/work-orders/{woId}/reopen {ids:[studentId…] | groupId, reason?}` → прохождения студента по работе уходят в архив (не удаляются), прогресс пересчитан, запись `wo_reopen(user_id, wo_id, teacher_id, at, score_pct, last_run_id, reason)`, аудит `wo_reopen` («Работа открыта снова» в истории). Новое прохождение — другой вариант (сдвиг на 37 × число открытий) и другие фото. Журнал: `GET /api/t/groups/{g}/reopen-log?chapter=` (кто, когда, кого, было %, причина). Кабинет: меню строки «Открыть снова: работа X», «Ещё → Открыть работу снова (зачтённые на 80 %)…» (группа, работа со счётчиком зачтённых, причина), «Журнал: кто открыл работы снова», в карточке студента — тот же пункт.
- **Свой порядок у студента.** Варианты choice (кроме «сравни»), подписи label/pinout, столбцы match, причины/действия diag, шаги order перемешиваются детерминированно от `user|task|instance` (`locks.shuffle_payload`, зеркало `core/shuffle.ts`); id вариантов прежние, проверка не меняется. Для сравнения экземпляров в тестах — `samePayload`.
- **Совпадения неверных ответов.** У неверного ответа хранится подпись `attempt.answer_sig` (нормализованный ответ). Тот же task+экземпляр+подпись у другого студента той же группы в пределах ±`SAME_WINDOW_MIN` (10 мин) → флаг `same_errors` обоим. `GET /api/t/groups/{g}/coincidences?chapter=` → `rows` (задание, неверный ответ словами, студенты с временем, группа; одна строка = одна «волна»: то же задание и ответ с паузой больше окна — отдельная строка) и `pairs` (пары студентов, `count`, `high` при ≥ `SAME_CHAIN_MIN` = 3, «цепочка»). Верный ответ не показывается; студенту отметки не видны.
- **Сервер — единственная проверка**; в банк клиента ответы не попадают (как раньше), журнал времени ответа — `attempt.shown_at`, `first_action_ms`, `answered_at`, слишком быстрые ответы — флаг `too_fast`.
- БД: миграция **5** (`PRAGMA user_version = 5`): таблица `wo_reopen` + индекс, колонка `attempt.answer_sig` + индекс.

## 18. Прочие правки 29.12.2026
- **«Работа» вместо «наряд»** во всём, что видит пользователь (UI, кабинет, итоги, профиль, ТАКТ, лекции, справочник, витрина, тексты content). `woName(no, lower)` → «Работа 1.3» / «работа 1.3» / «работу 1.3» (`"acc"`); согласование женского рода (Закрыта, Не начата, CSV «Работа X: закрыта»). id `wo-…` и API-пути не менялись; в этом документе слово «наряд» осталось как внутреннее.
- **Значок сайта** из логотипа колледжа (без генерации): `web/public/icons/` и `design/site/img/icons/` — favicon.svg, favicon.ico (16/32/48), favicon-16/32/48.png, apple-touch-icon.png (180), icon-192/512.png; скрипт `tools/favicon_from_logo.py`; ссылки в `web/index.html` и витрине; `favicon.ico` копируется в корень сборки; `static.py` отдаёт .png/.ico.
- **Большое фото с увеличением** в заданиях choice/input/match/uart с фото и в pinout: `questionStage()` (PhotoStage: − / + / вписать / на весь экран, перетаскивание, клавиатура), вопрос и поля — справа.
- **Ретро-фото не в Лабе 1**: `attrs.era` фото + `skipEra` у задания/серии (`tools/pool.py era_skipped`); для wo-1.9 по умолчанию `["retro"]` (`SKIP_ERA_BY_WO` в build_bank.py). Реестр фото не меняется.

## 19. Раунд A 30.12.2026: обязательные вопросы, корзина «Удалённые студенты», серии «N фото = N плат» (ПРОГРАММИСТ — tools/build_bank.py, tools/series.py, server/locks.py, server/play.py, server/teacher.py, server/auth.py, server/db.py (миграция 6), server/config.py, server/manage.py, server/profile.py, mock-server.ts, mock-seed.ts, screens/play.ts, task.ts, student.ts, teacher.ts, ui/tasknav.ts, engine-pinout.ts; тесты tests/server/test_mandatory.py, test_trash.py, test_pool.py, test_bank.py, tests/web/trash.test.ts, labs.test.ts)
### 19.1. Обязательные вопросы (правило — research/metodist/mandatory.md)
- content: у задания `"mandatory": true` (+ `"block"`, подпись блока). Только `choice`/`input`, **ровно один экземпляр**, без фото, pool, series, generator — иначе ошибка сборки. Банк: `TaskMeta.mandatory/block`, `variantMap` = все 0 (одинаково у всех), у работы `mandatory: [taskKey…]`. Сервер: `Bank.mandatory` (множество ключей). Варианты ответа перемешиваются у каждого студента (§17).
- **Зачёт** (замок §17) = прохождение закрыто ∧ «с первой попытки» ≥ `LOCK_PCT` **по обычным заданиям** (обязательные не входят ни в числитель, ни в знаменатель; если обычных нет — по всем) ∧ **все обязательные решены с первой попытки** в том же прохождении. `firstTryPct` прохождения/работы теперь тоже без обязательных.
- Ответы: `RunState.mandatory` и `WoLock.mandatory` = `MandatorySummary {total, firstOk, solved, failed:[№], todo:[№], ok, nos}` (номера — номера заданий в работе); `WoLock.needMandatory` — ≥ 80 % по обычным, но обязательные с ошибкой (не зачтена; «Пройти заново» по прежним правилам лимита; исчерпан — «Открыть снова» у преподавателя). `Slot.mandatory`, `Slot.firstOk` (null — не отвечен); `AttemptView.task.mandatory/block`; `WorkOrderCard.mandatoryCount`; `TaskProfile.mandatory`; `Cell.lock.mandatory {total, firstOk, failed}` + `needMandatory`.
- Обязательные **не участвуют** в «Совпадениях неверных ответов» (подпись `answer_sig` не пишется, флаг `same_errors` не ставится, в `/coincidences` отфильтрованы) и в флаге `too_fast`.
- Клиент: метка «Обязательный вопрос» над вопросом; в полосе работы — уголок над сегментом (красный — ошибка с первой попытки) и строка «Обязательные — № 31–50: без них работа не зачтена. С первой попытки N из M, с ошибкой № …»; итог — штамп «НЕ ЗАЧТЕНА: ОБЯЗАТЕЛЬНЫЕ» (лист «bad») или «РАБОТА ЗАЧТЕНА», плитка «Обязательные N из M»; список работ — «Не зачтена: обязательные», «· обязательных N»; кабинет — «о 19/20» в ячейке (красным при ошибке), блок «Обязательные вопросы» в карточке студента.
- Не сделано: «Пересдать обязательные» мини-прохождением (сейчас — «Пройти заново» всю работу; запасной вариант из mandatory.md п. 4); в аттестацию обязательные не берутся (п. 5).
### 19.2. Корзина «Удалённые студенты» (мягкое удаление)
- БД **v6** (`migrate_v6`): `user.deleted_at`, `user.deleted_by`, индекс `user_deleted`. Данные студента не трогаются.
- `POST /api/t/students/delete {ids}` → **в корзину**: `{deleted, trash:true, keepDays}`; сессии закрываются; audit `students_delete` (`soft:true`) + `student_deleted` по каждому (история карточки «Удалён в корзину»).
- `GET /api/t/groups/{g|all}/deleted-students` → `{rows:[{id, login, name, group, deletedAt, purgeAt, deletedBy, runs, closed}], keepDays, autoPurge, purgeWord}` (только мои группы, 403 — чужая группа).
- `POST /api/t/students/restore {ids}` → `{restored}` (только из корзины, иначе 403 ничего не меняя) — вместе с прогрессом, оценками, попытками, закрытиями 80 %, журналами; audit `students_restore` + `student_restored`.
- `POST /api/t/students/purge {ids, confirm}` → `{purged}`: окончательно (прежний каскад `purge_users`), только из корзины, `confirm` = `config.PURGE_WORD` («УДАЛИТЬ», без учёта регистра), иначе 400; audit `students_purge`.
- Удалённый: вход → 403 `deleted` (после верного пароля, текст «…профиль можно восстановить»); сессия по cookie не действует; не виден в таблице, счётчиках групп (`groups[].deleted` — сколько в корзине), частых ошибках, журнале «Открыть снова», совпадениях, карточке (404), блокировке/открытии работ. Регистрация с его логином → 409 с подсказкой «попроси преподавателя восстановить».
- Срок: `config.TRASH_KEEP_DAYS = 180` (≈ учебный год, показывается «хранится до»); автоочистка `config.TRASH_AUTOPURGE = False` по умолчанию; при `True` — просроченные удаляются при открытии корзины и командой `python3 -m server.manage purge-trash` (audit `students_purge_auto`).
- Клиент: «Удалить профиль» (строка, массово, карточка) — «в корзину» без ввода фамилии; Кабинет → Ещё → «Удалённые студенты · N…»: таблица (ФИО, группа, удалён, кто удалил, хранится до, сделано), «Восстановить» у строки и «Восстановить выбранных», «Навсегда…»/«Удалить навсегда · N» с вводом слова. Демо: `TRASH` в mock-server.ts, в сиде один профиль уже в корзине.
### 19.3. Серии: N фото = N разных плат
- Причина «всего 2 платы»: фото в экземпляре были разными, но одной модели (в базе mcu 11 Uno-подобных, 11 Nano), а в части экземпляров lab2 вопросы шли только по 3–4 фото из 5.
- `tools/series.py`: `model_key(pid, ph)` = `attrs.family` → `attrs.model` → id фото (аналитик заполнил family/model у всех 69 mcu и у повторов pc/mb); в экземпляре нет двух фото с одним ключом; шаги распределяются так, что каждое фото получает вопрос (`used[i]` в `order_steps`). build_bank: ошибка, если в серии повтор фото, две фото одной платы или фото без вопроса; не набирается N разных плат — ошибка сборки.
### 19.4. Прочее
- Распиновка: подпись в гнезде без «…» — `core/text.ts pinLines()` (главное до скобок, перенос по словам и «_» до 3 строк, мельче для длинных), полный текст — в подсказке и списке.
- Демо: `Attempt.stored` хранится без `run` (при повторе run считается заново, как на сервере) — хранилище демо 12,5 → 4 млн символов (работа 1.1 стала 63 задания); ограничители циклов в сиде и тестах — 600.

## 20. Движки работы 1.2 (раунд B 30.12.2026; ПРОГРАММИСТ-2 — tools/engines12.py, server/checks12.py, web/src/core/check12.ts, web/src/core/models12.ts, web/src/screens/engine-{wire,slider,logic,scope,place,pinpick}.ts, engine12-common.ts, web/styles/engines12.css; крючки в build_bank.py, checks.py, check.ts, play.py, locks.py, teacher.py, mock-server.ts, shuffle.ts, solve.ts, engines.ts, types.ts, index.html; тесты tests/server/test_engines12.py, tests/web/engines12.test.ts, tests/fixtures/check-cases.json (+53 «12: …», генератор tests/fixtures/make_cases12.py), tests/fixtures/models12.json, демо-задания tests/fixtures/engines12/)
Поля экземпляра пишутся прямо в экземпляре или в его `payload` (как у других движков). Ответы — только в `*.answers.json` → bank.answers.json. Проверка: сервер `checks12` ↔ демо `check12` (общие случаи). Отклик: `AnswerResult.feedback.info` (+ `result.info` у проверки) — «сколько верно» и со 2-й ступени ТАКТ «где ошибка»; верный ответ не раскрывается. Тексты 1-й ступени: `takt.1` методиста из errors.json главнее текстов по умолчанию (`checks12.CODE_TEXT`); 2–3 ступени — как у всех (takt.2/3, лекция).
| Тип · движок | экземпляр (content) | payload (в браузер) | response | ключ (answers) |
|---|---|---|---|---|
| T29 · `wire` «Проведи провода» | `{scenario:{bus: i2c\|spi\|uart\|onewire, count 1..5, mcu?, sensors?[], pullup?("4,7 кОм"), spare?, five?(true)}}` или вручную `{devices:[…]}` | `{devices:[{id, name, kind: mcu\|sensor\|res\|conn\|chip, sub?, value?, col?: 0\|1\|2, pins:[{id, name}]}], bus?, note?}` | `{wires:[["dev.pin","dev.pin"]…]}` ≤ 80, сервер нормализует (порядок не важен) | scenario → строит сборка; вручную `{nets:[{name, kind?: power\|ground, pins:[…], oneOf?:[…]}], bridges:[{a, b, count, value?, label?, missCode?, manyCode?, valueCode?}], mistakes?:[{pins:[p,q], code}]}` |
| T30 · `slider` «Подбери номинал» | `{model: i2c-pullup\|crystal\|adc, params, start?}` | `{model, params, values[], unit, label, start, modeName?}` | `{value}` — одно из values | `{accept:[значения], lowCode, highCode}` (считает сборка по формулам) |
| T31 · `logic` «Анализатор I²C» | `{ask:[addr\|rw\|acks\|data], labels?(true), rate?}` | `{bits[] (SDA в тактах SCL после START), nbytes, ask, labels, rate?}` | `{addr?, rw?: R\|W, acks?: [A\|N], data?: [hex]}` | `{addr: 0..0x7F, rw, data:[байты], acks?}` (acks по умолчанию: запись — все A, чтение — последний N) |
| T32 · `scope` «Осциллограмма» | `{traces:[{name, vmax?, bits?, idle?, edge?: sharp\|slow\|rc\|ringing, noise?, level?, points?, color?}], causes:[{id,text}], tools?:[{id,text}], tdiv?, vdiv?, note?}` | то же, id причин/приборов непрозрачные, порядок свой у студента | `{cause, tool?}` | `{cause, tool?, errors?}` |
| T33 · `place` «Согласование уровней» | `{left:{name, volt}, right:{name, volt}, slots:[{id, line, dir: r\|l\|both}], items:[{id, text, kind: divider\|mosfet\|transceiver\|wire\|buffer\|chip}]}` | то же, id мест и блоков непрозрачные, блоки многоразовые | `{place:{slot: item}}` | `{accept:{slot:[item…]}, errors?:{item: код}}` |
| T34 · `pinpick` «Выводы модуля» | `{chip:{name, sub?, left[], right[], top?, bottom?}, source?:{title, url?}}` | `{chip:{name, sub, sides:{l,r,t,b:[{id,name}]}}, source?}` | `{pins:[id…]}` | `{correct:[…], errors?:{pin: код}}` |
| T35 · `find` «Найди в даташите» | обычный find/pool на базе `ds` (страницы даташитов — «фото» АНАЛИТИКА) | как find | как find | как find |
- **wire, проверка:** провода → связные группы (union-find). Каждая цепь ключа = ровно одна группа: все обязательные выводы + ровно один вывод из `oneOf` (CS SPI — любой свободный GPIO, у каждого свой) и больше ничего (выводы резисторов не считаются). Резистор — «мост»: его концы в двух цепях `{a, b}` засчитываются правилу `bridges` (count — ровно столько; value — номинал). Неиспользованный резистор (оба конца свободны) — норма. Коды по важности: E-WIRE-SHORT-POWER → `mistakes` ключа (E-WIRE-5V, E-WIRE-UART-SAME, E-WIRE-I2C-SWAP, E-WIRE-SPI-SWAP, E-WIRE-SPI-CS, свои) → E-WIRE-SHORT → E-WIRE-OPEN → E-WIRE-EXTRA → E-WIRE-RES-BAD / E-WIRE-RES-VALUE → E-WIRE-PULL-NONE / E-WIRE-PULL-MANY. `info = {right, total (цепи + мосты), bad:[имена по порядку ключа]}`; студенту: 1-я ступень `{right, total}`, со 2-й + `net` (имя первой ошибочной цепи/подтяжки). Эквиваленты: шина цепочкой через датчик, подтяжка к VCC датчика (та же цепь), любой свободный GPIO для CS, порядок проводов и концов.
- **scenario:** МК слева (3V3, 5V-ловушка, GND, линии шины), датчики справа (`s1…sN`), резисторы `r1…` посередине; I²C — 2 + spare (по умолчанию 2·N−2, мин. 1) резистора, подтяжки «одна пара на шину»; 1-Wire — 1 + spare (N−1) на линию DQ; SPI — пул CS `GPIO3…GPIO10` (без strapping ESP32-C3); UART — порты `TXk/RXk` (N > 2 → STM32F446RE), крест TX→RX.
- **slider, формулы** (tools/engines12.py = core/models12.ts, сверка tests/fixtures/models12.json): i2c-pullup — E24 100 Ом…100 кОм, tr = 0,8473·Rp·Cb, VOL = VDD·Rd/(Rp+Rd), ток = VDD/(Rp+Rd); верно, если tr ≤ 1000/300/120 нс (standard/fast/fastplus), VOL ≤ 0,4 В (VDD > 2 В, иначе 0,2·VDD), ток ≤ 3/3/20 мА (UM10204); crystal — E12 1…100 пФ, CL = C/2 + Cs, верно ближайшие и все в пределах tolPf; adc — values 0…vmax шагом step, N = min(2ⁿ−1, floor(U·2ⁿ/Vref)), цель `code ± tol` или `saturation` (первое значение с N = 2ⁿ−1). Нет ни одного верного значения — ошибка сборки. LOW/HIGH — значение левее/правее допустимых.
- **logic:** E-I2C-ADDR-8BIT (ввёл байт адреса с R/W или addr<<1), E-I2C-ADDR, E-I2C-RW, E-I2C-ACK, E-I2C-DATA (первое неверное поле в порядке ask); 1-я ступень — «неверно N из M», со 2-й — `field`. **scope:** частично — верна причина или прибор; `info {right, total}`. **place:** как label, со 2-й ступени `slot`. **pinpick:** `info {found, total, extra}`, частично при ≥ 1 верном.
- Сервер: `validate` (400 на чужие выводы, значения вне ползунка, неверные id), черновик может быть неполным; перемешивание у студента (§17) — scope causes/tools, place items; кабинет — ответ словами (`answer_text`). Слишком быстрый ответ для новых движков не помечается.
- Клиент: все поля рисуются кодом из данных (SVG), раскладка «схема слева, ответ справа» (`layout photo`); мышь и палец (Pointer Events), клавиатура (выводы/поля — кнопки с Enter, списки «Списком (клавиатура)», ползунок — стрелки и −/+), на телефоне провода — один столбец устройств, дуги справа. Для вопроса choice/input можно рисовать осциллограмму тем же кодом (`scopeFigure`, поле `payload.scope` — пока не подключено к ChoiceEngine).

## 21. Раунд C (кабинет) и линия данных / деление кристаллов (раунд B) — 30.12.2026, ПРОГРАММИСТ-1 (server/journal.py, server/journal_map.json, server/config.py, server/teacher.py (flag_kind, flagKinds), server/checks.py (check_dataline), server/play.py (validate), server/app.py; tools/dataline.py, tools/split_dies.py, tools/pool.py (types/skipTypes), tools/build_bank.py, tools/add_lab_tasks.py; web/src/core/xlsx.ts, core/check.ts, core/solve.ts, core/takt.ts, api/mock-server.ts (exportJournal, compactStore/expandStore), api/mock.ts, api/mock-seed.ts, api/http.ts, api/types.ts, ui/password.ts, ui/help.ts, ui/flags.ts, ui/dom.ts (field, значки eyeoff/help), screens/teacher.ts, teacher-help.ts, auth.ts, engine-dataline.ts, engines.ts; тесты tests/server/test_journal.py, test_dataline.py, tests/web/journal.test.ts, roundc.test.ts, tests/fixtures/journal-golden.json (+ make_journal_golden.py), check-cases.json (+8 «линия данных: …»))
### 21.1. Ведомость Excel по образцу заказчика
- `GET /api/t/groups/{g|all}/export.xlsx?ids=1,2` (staff, только свои группы; область — все главы из соответствия, параметр chapter не нужен) → `.xlsx` (`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`), audit `export_xlsx`. Демо: `Api.tExportFile(g, sc, "xlsx", ids)` собирает тот же файл в браузере (`core/xlsx.ts`; части книги побайтно = `journal.render_parts`, проверка — golden-фикстура в обоих наборах тестов).
- Книга: **лист на каждую группу** (имя листа = группа) + «Подробно» (каждая работа каждого студента: оценка, статус, закрыта, ответов, прохождений, последняя попытка, % с первой, зачтена 80 %) + «Соответствие» (столбец ↔ работа игры, формулы словами). Лист группы повторяет образец без посещаемости: A № (`=ROW(A1)`), B ФИО, C Итого, D Предварительная оценка, E Билет и F ОЦЕНКА (скрыты, пустые, как в образце), G Финал, H итого ПР, I… ПР №1…№prCols, итого ЛР, Лаб №1…№labCols, ВЕС ОЦЕНОК (ИТОГО, Лаб, Практ, Финал; значения в строке 3). Шапка 2 строки с объединениями, закрепление C2, автофильтр в строке 2, условное форматирование ≥ 100 (зелёный), печать по ширине листа.
- Формулы в ячейках (с готовыми значениями; `fullCalcOnLoad`): Итого `=IF($ИТОГО$3=0,0,(H·$Практ$3 + итогоЛР·$Лаб$3 + G·$Финал$3)/$ИТОГО$3)`, ИТОГО = Лаб+Практ+Финал (30+25+20 = 75 → доли 40 % / 33,3 % / 26,7 %); Предварительная оценка `IF(C>=85,"5",IF(C>=75,"4",IF(C>=50,"3","2")))` (пороги образца); итого ПР/ЛР `=IFERROR(AVERAGE(диапазон),0)` — по столбцам, где стоит работа игры.
- Значение ячейки работы: закрыта → % с первой попытки (округлённый), иначе 0 («не сдано», как в образце; `blankNotStarted: true` — пусто у не начатых). Финал — среднее % аттестаций глав из `final`.
- **Примечание (comment, xl/commentsN.xml + vmlDrawingN.vml)** к ячейке оценки: «Работа 1.x «…»», «Закрыта: ДД.ММ.ГГГГ ЧЧ:ММ» (МСК) или «Не закрыта: решено a из b», «Попыток (ответов): n; прохождений: k», «Последняя попытка: …», «С первой попытки: N % · зачтена (80 %)». У Финала — по главам. Не начатая работа без ответов — без примечания. Скрытые столбцы не используются (вместо них лист «Подробно»).
- Соответствие — `server/journal_map.json` (`config.JOURNAL_MAP_FILE`, env `KSIK_JOURNAL_MAP`; читается при каждой выгрузке, ошибка в файле → значения по умолчанию): `{prCols, labCols, weights{lab,pr,final}, grade[[порог,"оценка"]…], gradeElse, lab:[wo…|null], pr:[wo…|null] | null (= работы глав final по порядку без Лаб), final:[chapterId], blankNotStarted}`. По умолчанию: Лаб №1 = wo-1.9 (1.1), Лаб №2 = wo-1.10 (1.2), ПР №1…№8 = wo-1.1 … wo-1.8 (1.3 … 1.10), Финал = аттестация главы 1. В демо файл попадает в `bank.demo.json` → `journal`.
- Макросы образца (Worksheet_BeforeDoubleClick — сортировка двойным щелчком по «Итого»; Worksheet_SelectionChange — подсветка активной строки через имя АктивнаяСтрока; Module1) в .xlsx не переносятся; сортировка — автофильтром.
### 21.2. Флаги поведения по видам, значки «?»
- `GroupTable.rows[].flagKinds {вид: сумма count}`; вид `too_fast_pin` = too_fast на задании движка pinout (`teacher.flag_kind`, зеркало `flagKindOf` в демо; в БД вид прежний). То же в `tStudent().flags[].kind`.
- Клиент `ui/flags.ts FLAG_META`: К копировал #C2410C (оранжевый), В уходил со вкладки #7A4B22 (коричневый), П вставлял #A5277A, Б слишком быстро #4E5AA2, Р быстро на распиновке #00699F, С одинаковые ошибки #2E7F7E, Н наугад #545565, 2 два устройства #242538; белая буква ≥ 4,5:1, число раз на плашке, `title` + `aria-label` (различимо без цвета). Легенда — в «?».
- `ui/help.ts helpTip(title, body)` — кнопка «?» (`aria-expanded`, `aria-controls`, Esc/клик мимо закрывают, не закрывая диалог под ней; не вылезает за правый край). В кабинете: флаги, значки таблицы, ~~код аттестации~~ §26: «Аттестация: открыть и закрыть», «Устный ответ и итог», совпадения, «Открыть снова», «о N/M», корзина, выгрузка.
### 21.3. Пароль скрыт + глазок
- `ui/password.ts`: `passwordInput` (вход, регистрация, смена, «Задать новый пароль» — теперь type=password) и `passwordOutput` (пароль от преподавателя в карточке — точки по умолчанию); кнопка `.pw-eye` `aria-label` «Показать пароль»/«Скрыть пароль», `aria-pressed`, значок eye/eyeoff. `field()` подписывает поле внутри обёртки.
### 21.4. «Линия данных» и SPI (режимы uartbuild)
- payload `{mode:"line"|"spi", show:"bin"|"hex", bytes:["1001 0101"|"0x95"…], n, order:"msb"|"lsb", cpol?, cpha?}`; ответ `{bits:[0|1…8·n]}` по времени; ключ `{bits, okText}`. Проверка `check_dataline`: верно; байты задом наперёд → E-LINE-ORDER; инверсия → E-LINE-INV; больше половины на месте → partial E-LINE-BITS, иначе wrong. Позиции ошибок не раскрываются. Генератор content `{"kind":"data-line", mode, order, bytes 1..4, show, count, seed, spi:[[cpol,cpha]…]}` (tools/dataline.py). Клиент `engine-dataline.ts`: линия везде 0, клик по клетке — импульс 1; тетрады/байты, номера D7…D0; в SPI — CS, SCK (CPOL, CPHA), метки ▼ фронта выборки; кнопки битов с клавиатуры. Демо-задания wo-1.10: linebits, linebits2, spibits.
### 21.5. Деление «Что на кристалле»
- `tools/split_dies.py` (после add_lab_tasks и генераторов методиста): задания wo-1.1 с базой die → `cpu-<id>` в wo-1.9 (`types:["cpu"]`) и `chip-<id>` в wo-1.10 (`skipTypes:["cpu"]`), перед блоком обязательных; «сравни» (compare) — только chip. Ссылки attestation/oral/endless → `wo-1.10/chip-…`. Фильтр `types`/`skipTypes` по `attrs.type` — в pool, series и ручных экземплярах pool.
### 21.6. Демо-хранилище
- `compactStore`/`expandStore`: в localStorage не пишутся поля по умолчанию попыток и пунктов прохождения; у попыток закрытых/сброшенных прохождений из сохранённого результата — только итог и текст. Повтор «Пройти заново» в демо-группе — на двух самых коротких работах. Хранилище демо 6,66 → 3,9 млн символов (тест: < 4,6 млн; иначе localStorage не сохраняет и каждый запрос заново строит демо-группы).

## 22. Раунд «безопасность» 30.12.2026 (ПРОГРАММИСТ-1 — server/settings.py, server/guard.py (новые), server/security.py, server/auth.py, server/teacher.py, server/play.py, server/app.py, server/static.py, server/db.py (миграция 7), server/bank.py, server/manage.py (backup), server/wsgi.py; web/src/main.ts (ленивый кабинет, data-enter), screens/auth.ts (resetScreen), screens/teacher.ts (пароль, securityDialog), screens/student.ts, api/types.ts, api/http.ts, api/mock.ts, api/mock-server.ts, api/mock-seed.ts, core/csv.ts, ui/dom.ts (значок shield), web/index.html (CSP + Trusted Types), web/styles/app.css (анимации), tools/build_web.mjs (раздельные бандлы, проверка секретов), tools/stress_memory.py; тесты tests/server/test_security.py, tests/web/security.test.ts; отчёт research/programmer/security-audit-2026-12-30.md)
### 22.1. Пароли — только хеши
- В БД только scrypt (n=2¹⁷, r=8, p=1, соль 16 байт, `maxmem` 256 МиБ); хеши со старыми параметрами пересчитываются при входе. Столбец `user.teacher_pw` стёрт и удалён (миграция v7, затем `wal_checkpoint(TRUNCATE)` + `VACUUM`; `secure_delete=ON` всегда). `teacher_pw_by/at` остались (кто и когда задал).
- `Me.passwordFromTeacher` = `teacher_pw_at IS NOT NULL`. `StudentAccount.password = {source, setAt, setBy, resetLink: {createdAt, expiresAt}|null}` — поля `teacherPassword` больше нет.
- `POST /t/students/{u}/password {password}` — только введённый преподавателем пароль (8–1024), ответ `{login, account}` без пароля; без пароля → 400 `field:"password"`. Сгенерированного пароля в карточке нет.
- `POST /t/groups/{g}/students` — первичный пароль (8 символов) по-прежнему в ответе **один раз** (`tempPassword`), хранится только хеш.
### 22.2. Одноразовая ссылка сброса
| Метод, путь | Запрос | Ответ 200 |
|---|---|---|
| `POST /t/students/{u}/reset-link` (staff, свои группы) | — | `{login, token, expiresAt, ttlMin, account}`; `token` = `secrets.token_urlsafe(32)` показывается один раз, в БД `password_reset.token_sha256`; прежние ссылки студента гаснут; сессии не трогаются. 429 `rate_limited`: 60/ч на преподавателя, 5/ч на студента |
| `POST /t/students/{u}/reset-password` (старый путь) | — | то же, что reset-link |
| `POST /auth/reset/info` | `{token}` | `{login, firstName, expiresAt}`; иначе 400 `reset_invalid` |
| `POST /auth/reset` | `{token, newPassword}` (8–1024) | `{user: Me}` + cookie; ссылка помечается использованной, остальные ссылки и **все сессии** студента удаляются |
- Клиент: адрес `…#/reset/<token>` (фрагмент не уходит на сервер и в Referer); экран «Новый пароль» (`resetScreen`), после успеха адрес заменяется (`history.replaceState`). Срок — `KSIK_RESET_TTL_MIN` (30). Неверные токены: 30/10 мин с адреса → 429.
### 22.3. Лимиты (429 `rate_limited` + `retryAfterSec` + заголовок `Retry-After`)
- `server/settings.py LIMITS` (счётчики `rate_counter`, фиксированное окно, общие для процессов): login_ip 600/10 мин, login_fail_ip 100/10 мин, login_fail_user 20/ч, register_ip 80/ч, reset_ip 30/10 мин, reset_issue_teacher 60/ч, reset_issue_user 5/ч, ~~exam_code_user 10/10 мин, exam_code_ip 100/10 мин~~ (§26: кода нет; вместо них challenge_ip 2000/10 мин, captcha_fail_ip 60/10 мин), change_pw_user 10/10 мин. Блокировка 5 промахов → 423 на 5 мин — как раньше. Демо — те же ответы для ссылок сброса.
- Адрес клиента: `REMOTE_ADDR`; при `KSIK_TRUST_PROXY=1` — `X-Real-IP` или последний `X-Forwarded-For`.
### 22.4. Подозрительные входы
- `audit_log.action` ∈ `login_failed`, `login_locked`, `login_after_fails` (≥ 3 промахов подряд, затем вход; `user.fails_streak`), `login_new_place` (новая пара HMAC(адрес)+отпечаток UA в `login_seen`, если входы уже были), `login_blocked`, `login_deleted`, `login_unknown` (без введённого логина; ≤ 10 на адрес за окно), `ip_many_logins` (≥ 5 разных логинов с промахом с адреса за 10 мин), `rate_limited`, `reset_link_issued/used/bad`, `exam_code_bad` (до 31.12), `captcha_shown`, `captcha_failed` (§26); `details_json`: `ip`, `device` («Chrome · Windows»), без паролей и токенов.
- `GET /t/security-log?group=<id|all>&days=1..90` (staff) → `SecurityLog = {events: SecurityEvent[], kinds, days}`; `SecurityEvent = {id, at, kind, text, student: {id, login, name, group}|null, ip, device, details}` — только студенты своих групп + события без учётки. Клиент: Кабинет → Ещё → «Подозрительные входы…».
### 22.5. Прочее
- Cookie `SameSite=Strict`; не больше 10 сессий на учётку; уборка просроченных сессий, ссылок и окон лимитов — раз в 10 мин при входе.
- Код кабинета: `main.ts` грузит `screens/teacher.ts` через `import()` только для staff; `server/static.py` отдаёт `js/screens/teacher*.js` только по сессии teacher/admin (иначе 404, `Cache-Control: private, no-store`). nginx — проксировать этот путь в сервер (README_SERVER.md §4).
- Сборки раздельные: `dist/college` без `api/mock*.js`, `api/bank.js`, `entry-demo.js`; `dist/demo` без `api/http.js`, `entry-college.js`; сборка падает при похожем на секрет (ключи, токены, приватные ключи) в файлах.
- Заголовки API: CSP `default-src 'none'; frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`, CORP/COOP `same-origin`, `Permissions-Policy`, `X-Robots-Tag`, HSTS по HTTPS. Статика: CSP + `require-trusted-types-for 'script'; trusted-types 'none'` (и в meta демо), `frame-ancestors 'none'`, `/robots.txt` — Disallow.
- Тело запроса ≤ 256 КБ → 413 `too_large` до разбора маршрута; `Transfer-Encoding: chunked` без длины → 411. Загрузок файлов нет.
- БД: файл 600, папка 700; `settings.check_production()` в `wsgi.py`: без `KSIK_SECRET` (≥ 32) или с БД внутри статики — сервер не стартует. Ключ актов и соль: env → записанные в БД → HMAC(`KSIK_SECRET`) (не пишется в БД). `manage.py backup [папка] [--keep N]`: integrity_check, права 600, ротация.
- Демо: пароли PBKDF2-SHA-256 (20 000 итераций, соль 16 байт; старые SHA-256 из localStorage принимаются и пересчитываются при входе), `teacherPw` стирается при загрузке хранилища; CSV демо экранирует `= + - @` (как сервер).
- Анимации (B): `main[data-enter]` (ставит роутер только при смене экрана) — появление 220 мс, по очереди до 8 блоков, окна/подсказки/меню/уведомления, рост полос прогресса; только opacity/transform; выключаются «Анимация: выкл» и `prefers-reduced-motion`.

## 23. Раунд «структура главы» 30.12.2026 — глава 1 из двух работ, лекции выше работ, предмет в цифре шапки (ПРОГРАММИСТ-1 — tools/build_bank.py (header_photo, merge_map), content/schema/chapter.schema.json (headerPhoto), server/merge.py (новый), server/manage.py (_merges), server/play.py (chapter_card.headerPhoto), server/teacher.py (wo_merge, merge_text), server/journal_map.json; web/src/api/types.ts (HeaderPhoto, ChapterMerge), api/bank.ts, api/mock-server.ts (applyMerges, mergeText, movedKey, attemptRow), api/mock.ts, api/mock-seed.ts, ui/poster.ts (posterDigits fit, chapterHeader, DEFAULT_HEADER), screens/student.ts (порядок блоков, шапка, источники фото), web/styles/app.css (.cut-hp, .hp-band); тесты tests/server/test_merge.py, tests/web/structure.test.ts, tests/fixtures/make_merged_content.py)
### 23.1. Слияние работ и миграция прогресса
- Глава 1: **wo-1.9 = работа 1.1 «Архитектура ПК и МК»**, **wo-1.10 = работа 1.2 «Архитектура интерфейсов»** (id прежние → расписание, лимиты, «Открыть снова», журнал по id не ломаются). Задания wo-1.1…wo-1.8 перенесены МЕТОДИСТОМ (новые id `w<N>-<старый id>`), ничего не удалено.
- content: `chapter-N/moved.json` = `{id?, workOrders{старая: новая}, tasks{"wo-a/id": "wo-b/id"}, old?{wo: {no, title}}}`. build_bank → `BankChapter.merge = {id, workOrders, tasks (полные ключи ch1/…), old?}`; ошибки сборки: цель не в главе, перенесённая работа всё ещё в главе, задание-цель не существует; предупреждение: файл старой работы ещё лежит, а часть его заданий без строки в карте. Без `id` — `ch1-merge-<sha256(workOrders)[:10]>` (стабилен, пока не меняется список работ).
- **Сервер** (`server/merge.py apply_merges`, вызывается из `manage load-bank` — и для нового, и для уже загруженного банка): один раз на `merge.id` (отметка `setting merge:<id>` + audit `merge_apply`) прохождения `train` затронутых работ (перенесённых и целевых), начатые на прежних банках, → `run.archived = 1` (как «Открыть снова»: попытки, флаги, время, акты не удаляются). По каждому студенту audit `wo_merge` (target `user:{id}`, details `{merge, chapter, works:[{workOrder, no, title, to, status, closedAt, firstTryPct, locked, lockPct, runs, answers}]}`) — в истории карточки студента строка «Работы главы объединены — прежние прохождения в архиве (1.3 закрыта 92 %, зачтена 80 %; …)» (`teacher.merge_text`). `progress` пересчитывается: строк перенесённых работ нет, новые 1.1/1.2 — «не начата».
- **Пересчёт (решение):** новые работы считаются **заново** — зачёт 80 % и закрытия прежних работ на новые не переносятся (в новых работах другой состав, ≥ 70 % интерактивных, и сдача по старому составу исказила бы «с первой попытки»). Прежние результаты остаются в архиве и в истории карточки; попытки видны в карточке студента (на сервере — по банку своей версии; в демо — по карте `merge.tasks` на новом месте задания). Аттестации и тренировка не трогаются (прохождения на старом банке доживают как раньше). Вход, кабинет, профиль и Excel от старых `work_order_id` в БД не зависят — их просто не показывают.
- **Демо** (`mock-server.ts applyMerges`, вызывается в `MockApi.exec` после загрузки/сида): то же над localStorage; «прежний банк» = работы нет в банке или набор заданий прохождения ≠ заданиям работы; `Store.merges[]` — применённые id; история — `HistoryRow.text`. `DemoServer.task()`/`attemptRow` находят старые ключи по `merge.tasks`; попытка по заданию без строки в карте — «задание убрано из банка» (кабинет не падает). `STORE_VERSION` не менялся — учётки и сессии демо сохраняются.
- Демо-сид: демо-студент — 1.1 закрыта без ошибок (зачтена), 1.2 начата (5 ответов); лимит 54-55 — на работу 1.1 (≈30 с на задание + 5 мин; двое сдали позже срока; демо-студента из 53-55 не касается); «заново» — только самая короткая работа (первый — дважды); у 54-55 работа 1.2 откроется завтра в 9:00 МСК; пример «Совпадений» — задания прежней wo-1.2 t5/t7/t8 по карте переноса.
- Журнал Excel (`server/journal_map.json`, в демо — `bank.demo.json → journal`): **Лаб №1 = wo-1.9 (1.1), Лаб №2 = wo-1.10 (1.2), `pr: []`** — столбцы ПР пусты до новых тем (можно заполнить вручную; пока ПР нет, вес ПР в строке 3 можно поставить 0, иначе «Итого» считает итого ПР = 0).
### 23.2. Экран главы
- Порядок: шапка → **Лекции** (карточки-строки, как раньше) → **Работы** (работы, тренировка, аттестация). На телефоне тот же порядок (DOM, без `order` в CSS). Секции `.ch-lec`, `.ch-wo`.
### 23.3. Предмет в крупной цифре шапки (`headerPhoto`)
- content `chapter.json` (необязательно): `{photo?: id|null, src: "content/media/…png" | "…png" (вырезка RGBA в content/media), fit?: {x, y, h (= scale), rotate, band?}, caption?, title?, author?, license?, licenseUrl? (https), sourceUrl? (https), note?}`. Кредит = `photos.json[photo].credit` + поля; без автора и лицензии — ошибка сборки; путь без `..`; файл копируется в `dist/bank/media/…`.
- Банк/API: `BankChapter.headerPhoto`, `ChapterCard.headerPhoto` (и в `ChapterDetail`) = `{src: "media/…", fit: {x, y, h, rotate, band?}, credit: {title?, author, license, licenseUrl?, sourceUrl?}} | null`.
- `fit` (доли размера цифр «01»; по умолчанию как DDR4): `x` — левый край (0,30), `y` — низ относительно низа цифр (−0,10), `h` — высота (1,20), `rotate` — градусы, `band` — `[верх, право, низ, лево]` % — полоса копии цифр поверх предмета (по умолчанию `30 0 46 48`). Клиент: `ui/poster.ts chapterHeader()` → `posterDigits(img.fit)` ставит `--hp-x/-y/-h/-rot/-b1..4` через CSSOM (CSP без `style=""`), класс `.cut-hp`, `.hp-band`. Нет `headerPhoto` — прежняя вырезка DDR4 (`DEFAULT_HEADER`, класс `.cut-dimm`). Кредит — строкой под шапкой (`creditLine`) и на экране «Источники фото».
- Выбор предмета — за заказчиком: варианты аналитика — research/analyst/header-variants.json, предпросмотр — team/screens/headers/. Пока не выбрано, в chapter.json поля нет (DDR4).
### 23.4. Прочее
- Полоса работы (`ui/tasknav.ts`): при > 60 заданиях класс `.nav-segs.lots` — сегменты 10 px рядами (до ~5 рядов, дальше прокрутка): в работах по 280–340 заданий полоса в одну строку растягивала страницу до 3800 px.
- Тесты: `tests/web/legacy.ts legacyBank()` — живой банк, разложенный по карте переноса обратно в прежние работы (wo-1.9, wo-1.10, wo-1.1…wo-1.8); на нём `navtimer.test.ts` и `schedule.test.ts` проверяют механику §13–14 (навигация, таймер, расписание, «Пройти заново», фото без повторов) на живых заданиях. Сид с прежними работами — прежний (лимит 53-55 на wo-1.3 15 мин, расписание wo-1.5…1.8).
- Скриншоты: `research/programmer/tools/structure_shots.py structure|headers` (демо-хранилище с сидом готовит `seed_store.ts` в Node и кладёт в localStorage до загрузки; варианты шапок подставляются в bank.demo.json на лету).

## 24. Раунд «регистрация и пароли» + «Нет задания…» 31.12.2026 (ПРОГРАММИСТ-1 — server/policy.py (новый), server/data/common-passwords.txt (новый), server/auth.py (check_new_password, name_part, person_name, user_names), server/teacher.py (set_password, update_student, add_students), server/security.py (temp_password), server/manage.py (ask_password); web/src/core/policy.ts (новый), web/src/ui/policy-ui.ts (новый), web/src/api/mock-server.ts (checkNewPassword, namePart, reconcileRuns, taskGone, TASK_GONE_TEXT, ownRun), web/src/api/mock.ts (reconcileRuns в exec, список паролей, demoLogin), web/src/api/mock-seed.ts (демо-пароли), web/src/api/types.ts (task_gone), web/src/screens/auth.ts, student.ts, teacher.ts, ctx.ts (taskGoneBox), web/src/ui/dom.ts (значок dot), web/styles/app.css, tools/build_web.mjs; тесты tests/server/test_policy.py, tests/web/policy.test.ts, tests/web/taskgone.test.ts, tests/fixtures/policy-cases.json; скриншоты research/programmer/tools/reg_shots.py + legacy_store.ts → team/screens/round-reg/)
### 24.1. ФИО
- Фамилия, имя, отчество: только буквы (кириллица с ё, латиница), пробел, дефис, апостроф; буква в начале и в конце, разделители по одному; ≤ 60. Нормализация до проверки: пробелы схлопываются и обрезаются, пробелы вокруг «-» и «'» убираются, ’ ʼ ‘ ` ´ → ', ‐ ‑ ‒ – — → -. В БД — нормализованное значение.
- Где: регистрация (`POST /auth/register`), создание студентов списком (`POST /t/groups/{g}/students`), правка карточки (`PATCH /t/students/{u}`); демо — то же. Ошибка: 400 `bad_request`, `field` = `name.last|name.first|name.middle` (`students.N.…`), текст «Фамилия: только буквы, пробел, дефис и апостроф (без цифр и других знаков)».
- SQL: ФИО уходит в sqlite3 только параметром «?» (регрессия — test_security `test_sql_built_only_from_placeholders`); вывод — textContent. Полезные нагрузки SQLi/XSS/CSV-формулы в ФИО теперь отклоняются на входе (test_policy, test_security, policy.test.ts); старые записи с такими строками читаются и выгружаются как данные (CSV экранирует `= + - @`).
- Клиент: под строкой «Фамилия · Имя · Отчество» при вводе цифры или знака сразу появляется «ФИО может содержать только буквы, пробел, дефис и апостроф» (`ui/policy-ui.ts nameHint`, aria-live, поля aria-invalid + aria-describedby); при уходе с поля значение нормализуется.
### 24.2. Пароль (одно правило: регистрация, смена, ссылка сброса, пароль от преподавателя, manage.py create-teacher/set-password)
- 8–1024 символа; строчная, заглавная буква, цифра, спецсимвол (не буква, не цифра, не пробел); без пробела по краям; не распространённый: `lower(pw)`, его буквы+цифры или они же без цифр по краям (≥ 4) не в списке `server/data/common-passwords.txt` (10 062 строки: SecLists 10k-most-common, MIT + русские и раскладка); не простая последовательность (буквы+цифры целиком из серий ≥ 3 по алфавиту, цифрам, рядам qwerty/йцукен или повтора; так же без цифр по краям); без повтора символа 4+ подряд или куска целиком (Aa1!Aa1!); без логина, фамилии, имени, отчества (≥ 3 символа, и их латиницы).
- Ответ: 400 `bad_request`, `field` (`password` | `newPassword`), `problems: ["length"|"lower"|"upper"|"digit"|"special"|"edges"|"common"|"sequence"|"repeat"|"personal"|"long"]`, текст для человека без кодов («В пароле не хватает: заглавной буквы, цифры.», «Это распространённый пароль — его подбирают первым. Придумай другой.»). `POST /auth/reset`: сначала проверяется ссылка, потом пароль — ошибка в пароле ссылку не сжигает.
- Зеркало: `server/policy.py` ↔ `web/src/core/policy.ts` (одни коды, тексты, алгоритм; общие случаи `tests/fixtures/policy-cases.json` проверяются в обоих). Список паролей: сборка копирует в `dist/*/public/data/common-passwords.txt`, браузер грузит его один раз (`ensureCommonPasswords`); не загрузился — работают остальные правила, сервер проверит сам.
- Подсказка (`passwordRules`): список из 6 пунктов с галочками (✓ выполнено / ✕ нет / • поле пусто) под полем «Пароль» — регистрация, «Новый пароль» (ссылка сброса), профиль → «Сменить пароль», кабинет → «Задать пароль вручную». Диктор: поле → aria-describedby списка, у пунктов скрытое «выполнено: / не выполнено:», итог «Выполнено N из 6» в вежливой живой области через 0,9 с.
- Первичный пароль учёток, созданных преподавателем списком (`tempPassword`): 10 символов, все классы, без похожих (0 O o 1 l I i), спецсимволы `! # % + - = ? @ _`; проходит правило.
- Демо-пароли (на экране не показываются, вход кнопками): преподаватель `Ksik-Master-26`, студент `Ksik-Ucheba-26`, сиды `Demo-Ksik-2026`. Старое хранилище браузера с прежним паролем (`ksik-demo` / `student`): кнопка демо-входа принимает его один раз и заменяет хеш новым (`LEGACY_DEMO_PASSWORDS`).
### 24.3. «Не получилось. Нет задания ch1/wo-1.1/t1» (живой сайт, 45ff904)
- Причина: в localStorage браузера осталось начатое прохождение работы wo-1.1 с более раннего выкладывания (до 2e1b159 — история сжата), где в работе было задание t1. На 45ff904 t1 из wo-1.1 уже перенесён split_dies, а `STORE_VERSION` не менялся — хранилище с прохождением сохранилось. «Начать работу 1.1» → `startWorkOrder` находит открытое прохождение → `refreshUnanswered` → `task("ch1/wo-1.1/t1")` → 404 с id в тексте → экран ошибки роутера. Слияния (`applyMerges`) на 45ff904 ещё не было.
- В текущем коде wo-1.1 перенесена в wo-1.9 (applyMerges архивирует её прохождения один раз), но после применённого слияния любой следующий перенос/удаление задания снова дал бы ту же ошибку. Исправлено в общем виде (демо):
  - `reconcileRuns(st, bank)` — при каждой загрузке хранилища (после applyMerges): задание «на месте», если ключ в банке или переносится картой `merge.tasks` и выданные экземпляры (номера фото) существуют; работа прежней структуры (её id нет в банке) — не на месте. Иначе: работа/тренировка — прохождение тихо в архив (ничего не удаляется; в истории карточки «Задания работы N обновились — прежнее прохождение в архиве, работа начнётся заново», audit `task_gone`); аттестация в процессе — исчезнувшие задания убираются из прохождения, попытки по ним отвязываются (`runId = −id`). Ключи в хранилище не переписываются — перенесённые находит `task()` по карте.
  - Если задание всё же не найдено во время запроса: `task()` → 409 `task_gone`, текст «Задание обновилось — начнём эту работу заново», `extra.restart` = `#/work-order/<работа или её цель по merge.workOrders>` | `#/endless/<глава>` | `#/chapter/<глава>`; прохождение студента — в архив; id — только в `console.warn`. Открытая вкладка с прохождением в архиве (`#/run/N`) — тот же ответ вместо «Нет такого прохождения».
  - Клиент: `errorBox` для `task_gone` — `taskGoneBox`: сообщение и одна кнопка «Начать заново» (ведёт на `extra.restart`; на том же адресе — перерисовка).
- Других сообщений с внутренними id пользователю не нашлось (сервер: «Нет такого задания/прохождения/работы» без id; сервер прохождения не ломает — банк закреплён версией за прохождением).

## 25. Раунд «флаги: где и сколько» 31.12.2026 — место флага, ссылка на задание, счётчики, «возможный скриншот» (ПРОГРАММИСТ-1 — server/flags.py (новый), server/db.py (миграция v8), server/play.py (events), server/locks.py, server/teacher.py (student, attempt, coincidences), server/journal.py (FLAG_NAMES, flag_lines), server/settings.py (events_user); web/src/core/shot.ts (новый), web/src/core/flags.ts (новый), web/src/core/xlsx.ts, web/src/api/types.ts, api/mock-server.ts (events, flagPlace, flagCountsOf, journalFlags, tAttempt), api/mock-seed.ts, api/mock.ts, api/http.ts, web/src/screens/play.ts (watch), screens/teacher.ts (flagsPanel, coincidencesDialog, renderAttempt), web/src/ui/flags.ts, web/styles/app.css; тесты tests/server/test_flags.py, tests/web/flags.test.ts, tests/fixtures/journal-golden.json (+ флаги в make_journal_golden.py); скриншоты team/screens/round-flags/)
- **Место флага.** `flag.task_key` + `flag.task_no` — номер задания **как у студента** (номер в прохождении, возврат другим вариантом — тот же номер, как `play.slot_keys`), плюс прежние `run_id`, `attempt_id`, `at`. Номер считает сервер (`flags.insert` — единственная точка записи; клиенту не верим). Подпись `flags.place_label` / `core/flags.ts placeLabel`: «1.1 · задание 15», «Аттестация гл. 1 · вопрос 7», «Тренировка гл. 1 · вопрос 3», «· прохождение 2» у повтора; без номера — «1.1 · место неизвестно»; без прохождения — «место неизвестно» (флаги до v8) или «при входе» (`two_devices`).
- **Событие** `POST /runs/{id}/events`: `attemptId` — попытка этого прохождения (чужая — игнорируется), `no` — номер задания (решённое задание без попытки), иначе — последняя неотвеченная попытка (как раньше). `at` — только в пределах прохождения (±1 мин; `toISOString()` с мс принимается), иначе время сервера. `data` не хранится, кроме `screenshot` → `details_json = {"via": …}`, `via` ∈ `printscreen | win_shift_s | mac_shift_3 | mac_shift_4 | mac_shift_5 | meta_shift_blur` (иначе 400). Неизвестный `kind`, нецелые `attemptId/no` → 400. **Лимиты:** `settings.LIMITS["events_user"] = (300, 600)` — событий на студента за 10 мин, сверх → 429 `rate_limited` (+ запись в журнал безопасности раз в окно); `flags.FLAGS_PER_RUN_MAX = 3000` на прохождение — сверх молча не пишется (`stored` в ответе); два сигнала скриншота ближе 2 с в одном прохождении — один флаг. SQL — только параметры `?`.
- **Миграция v8** (`PRAGMA user_version` 8): таблица `flag` пересобрана (CHECK вида + `screenshot`, столбцы `task_key`, `task_no`, индекс `flag_run`), id и данные сохранены; у старых флагов с попыткой место восстановлено (задание попытки и его номер в том прохождении), без попытки — «место неизвестно». Повторный запуск — ничего.
- **Кабинет.** `GET /t/students/{u}` → `flags[]`: `{kind, at, count, attemptId, place: {known, label, mode, woId, wo, chapterId, no, runId, attemptId, pass}, via?}` (`place.attemptId` — попытка для ссылки; у флага без попытки — последняя попытка этого задания в прохождении, нет — `null`) и `flagCounts: {all: {вид: n}, works: [{key: "wo:<id>"|"exam:<ch>"|"endless:<ch>"|"login"|"unknown", label, kinds, total}]}`. Карточка студента, вкладка «Ошибки»: строка-счётчик «Скопировал: 2 · Ушёл со вкладки: 5 · Возможный скриншот: 2» (+ плашки), то же по каждой работе, список флагов (первые 40, «Показать все»): плашка, вид, дата; место и время по МСК «1.1 · задание 15 · 14:32» — ссылка `#/t/student/{u}/a/{attemptId}` (разбор попытки справа, только преподавателю; ответ студента и верный ответ — как в К4). `GET /t/attempts/{id}` открывает и **неотвеченную** попытку (`response: null`, `answered: false`, «ответа ещё нет»), добавлены `place` и `answered`; `task.no` — номер как у студента. «Совпадения»: у каждого студента `place` и ссылка «1.1 · задание 15 · 14:32» на его попытку. Студенту флаги не видны и ничего не показывается.
- **Ведомость Excel:** в примечании к оценке работы — строки «Флаг «Копировал»: 3 — 1.1, задания 4, 15, 22» (до 8 номеров, дальше «…»; без места — «место неизвестно»); `journal.flag_lines` ↔ `core/flags.ts flagLines`, побайтно по golden.
- **«Возможный скриншот»** (вид `screenshot`, буква **Э**, оливковый #4D6B12, белая буква 6,1:1, единственный зелёный тон среди флагов; класс `.flag-screenshot`). Детектор `core/shot.ts ShotDetector` (слушает `keydown/keyup` на window с `capture, passive` и `blur`, ничего не блокирует): Windows/Linux — keyup PrintScreen, keydown Win+Shift+S (`code KeyS`), потеря фокуса окна ≤ 1 с после одновременных Shift+Win; Mac — Cmd+Shift+3/4/5 (`code Digit3..5`, с Ctrl тоже), потеря фокуса на Mac не считается (Cmd+Shift+Tab и т. п.). Не срабатывает: обычный ввод, Shift+буквы, Ctrl+C/V, Alt+Tab, одна клавиша Win, Win+Shift+←, Cmd+Shift+S на Mac, сочетания с Alt. Один флаг на сочетание (2 с). В «?»: «браузер не умеет надёжно видеть снимки экрана… Снимки телефоном и сторонними программами не видны. Флаг — повод поговорить, не доказательство».
- Демо: `Flag.runId`, `Flag.no`, `Flag.via` (старые флаги без них — «место неизвестно»), те же проверки и лимиты (`FLAG_LIMITS`), сид — флаги с местом у части студентов (копирование, уход со вкладки, скриншот) и один «старый» без места.

## 26. Раунд «устный ответ, расписание аттестации, капча» 31.12.2026 (ПРОГРАММИСТ-1 — server/grading.py, server/grading.json, server/captcha.py (новые), server/db.py (миграция v9 + `fk_off`), server/schedule.py (аттестация без правила закрыта, `exam_window`, та же сессия при продлении), server/play.py (`attestation_join {chapterId}`, `_exam_session`, `inProgress`, `_act_oral`), server/timing.py (`_exam_closes` из расписания), server/teacher.py (`set_oral`, итог в таблице, CSV «Устно/Итог», история `oral_set`, удалены `attestation_code`, `oral`), server/profile.py (`final`, `chapter_final`), server/journal.py (столбец «Устно», `with_grading`, `oral_model`), server/auth.py (капча при входе и регистрации), server/guard.py, server/settings.py (POW, SUSPECT_*, лимиты), server/bank.py + manage.py (`captcha:{bid}`), server/app.py, tools/build_bank.py (`captcha_pool`, `grading` в демо); web/src/core/grading.ts, core/pow.ts, api/mock-captcha.ts, ui/captcha.ts (новые), core/msk.ts (`examAccessText`, `fmtMskUntil`), core/xlsx.ts, api/types.ts, api/http.ts, api/mock.ts, api/mock-server.ts, api/mock-seed.ts, api/bank.ts, screens/auth.ts, play.ts (`attestationScreen`), student.ts, teacher.ts (`attestDialog`, `oralDialog`, `finalBox`, столбцы «Устно»/«Итог»), teacher-help.ts, ui/works.ts, styles/app.css; тесты tests/server/test_round_oral.py, tests/web/oral.test.ts, tests/web/exam-open.ts, tests/fixtures/grading-cases.json, journal-golden.json; скриншоты research/programmer/tools/oral_shots.py → team/screens/round-oral/)

### 26.1. Аттестация по расписанию — кода нет
- Код аттестации убран отовсюду: `POST /t/attestation-codes` и экран «Код с доски» удалены, столбец `exam.code_sha256` удалён миграцией v9 (пересборка `exam` с `foreign_keys = OFF` и `foreign_key_check`, id сохраняются, `exam_attempt` не трогается), лимиты `exam_code_*` убраны, `DEMO-0000` удалён.
- Открывает преподаватель расписанием (§14.3), строка `kind:"exam"`: «Открыть сейчас» (`state:"open"`, можно с `closesAt`), «Закрыть сейчас» (`closed`), «по расписанию» (`date` + `opensAt` + `closesAt`, ввод ДД.ММ.ГГГГ ЧЧ:ММ по Москве, закрытие позже открытия — иначе 400 `field:"closesAt"`). Время — только серверное. **Без правила аттестация закрыта** (`Access = {state:"locked", opensAt:null, closesAt:null}`, сообщение «Её откроет преподаватель на паре»); у работ без правила — по-прежнему открыты.
- Сессия = группа × глава × начало окна (`opensAt` правила «по дате» или время сохранения правила «открыта сразу»; строка `exam(group_id, chapter_id, opens_at, closes_at NULL?)` создаётся при первом входе). **Одна попытка на сессию**; повторное «Открыть сейчас» после закрытия — новая сессия (пересдача). Поменяли только «когда закрыть» — та же сессия (сервер сохраняет `set_at`), срок начатых попыток сдвигается (срок читается из расписания живым).
- `POST /attestation/join {chapterId}` → `{exam}`; начатая и не сданная — продолжается; 403 `closed` (с датой «Откроется 09.09.2027 в 15:00 (МСК)»), 409 «в этот раз уже сдана». `ChapterCard.attestation` + `inProgress: id|null`; `available` = открыта и попытка в сессии не использована. `ExamAttemptState.closesAt` может быть `null`.
- Закрытие (кнопкой или по времени) сдаёт начатую аттестацию автоматически с имеющимися ответами, `finishedAt` = момент закрытия, `auto_finished = 1` (как §13.2/§14.3).
- Клиент: студент — «Откроется 09.09.2027 в 15:00 (МСК)» / «Идёт до 16:00» / «Закрыта» / «Откроет преподаватель» (`core/msk.ts examAccessText`), кнопки «Начать/Продолжить аттестацию», «Проверить снова». Кабинет — кнопка «Аттестация: открыть / закрыть» (диалог: группа, глава, состояние, «Открыть сейчас», «Закрыть сейчас», «По расписанию (МСК)»), то же — вкладка «Аттестация» и «Ещё → Расписание» (строка «Аттестация», без правила — «Не открыта (откроете сами)»).

### 26.2. Устный ответ — третья оценка, итог 20/30/50
- **Шкала устной оценки заменена на балл 0–5 — см. §26.4** (проценты `pct`, `enteredPct`, `capPct` ниже — прежняя версия).
- Веса и пороги — один файл `server/grading.json` (`KSIK_GRADING`; читается при каждом расчёте; демо — копия `bank.demo.json → grading`): `{weights:{lab:20, exam:30, oral:50}, grade:[[85,"5"],[75,"4"],[50,"3"]], gradeElse:"2"}`. Прежние веса ведомости 30/25/20 из `journal_map.json` убраны.
- БД v9: `oral_grade(user_id, chapter_id, entered_pct 0..100|NULL, no_answer 0|1, comment, set_by, set_at)`.
- `PUT /t/students/{u}/oral {chapterId, pct: 0..100 | null, noAnswer?: bool, comment?}` (staff, свои группы; чужой — 404, студент — 403): `pct` — оценка; `noAnswer:true` — «не ответил»; `pct:null` без `noAnswer` — снять. Ответ `{final: ChapterFinal, hint: string|null}`; audit `oral_set` (было → стало, учтено, предел) → строка истории карточки.
- `ChapterFinal = {weights, labPct, examPct, oral: {status:"none"|"graded"|"no_answer", enteredPct, countedPct, capPct, capped, at, by, comment}, status:"waiting_oral"|"annulled"|"ready", totalPct, grade}`. Лабы — среднее оценок работ главы (закрыта → % с первой попытки, иначе 0); аттестация — лучший %. **Устно учитывается не выше меньшей из лаб и аттестации** (может быть ниже): `countedPct = min(entered, labPct, examPct)` (нет аттестации — 0), введённое хранится и видно рядом; `hint` — «Устная оценка не может быть выше меньшей из оценок за лабы (72 %) и аттестацию (85 %): введено 90 %, учтено 72 %.» Итог = (лабы·20 + аттестация·30 + учтённое·50)/100, округление до десятых «как в школе» (`r1`), оценка — по порогам. Нет устного — `waiting_oral` («ждёт устного ответа»). `no_answer` — `annulled` («аннулировано»): данные не удаляются, снять отметку можно.
- Где: `GroupTable.rows[].final` (уровень «глава»), `ChapterProfile.final` и `total.status`/`source:"annulled"` (профиль студента «Мои работы» и карточка), `Act.oral.{status, enteredPct}`, CSV «grades» — столбцы «Устно» и «Итог». `total.autoGrade` = оценка итога (а не прежнее «среднее работ и аттестации»); при `annulled` `total.grade = null` (ручная оценка не действует, пока не снята отметка).
- Кабинет: в таблице главы столбцы «Устно» (кнопка, «72 % из 90» при ограничении, «не ответил») и «Итог» (сортировка); диалог «Устный ответ» (подсказка о пределе сразу при вводе, «Сохранить оценку», «Не ответил», «Снять отметку»); в карточке — блок «Итог главы N» и строка «Устный ответ» в таблице работ (меню «Устный ответ…»). Студент: строка «Устный ответ» и строка-формула «Итог = 20 % лабы (…) + 30 % аттестация (…) + 50 % устно (…) = … → 4».
- Ведомость Excel: столбец **H «Устно»** (учтённое; «не ответил» текстом), всё правее сдвинуто на 1 (итого ПР — I, ПР с J), веса справа — ИТОГО, Лаб, Практ (0), Финал (30), Устно (50). Итого: `IF(H="не ответил","аннулировано",IF(H="","ждёт устного ответа",IF(ИТОГО=0,0,(I·Практ+ЛР·Лаб+G·Финал+MIN(H,ЛР,N(G))·Устно)/ИТОГО)))`, оценка — `IF(ISNUMBER(C),…,"")`. Примечание к «Устно»: введено/учтено, предел, когда и кто. «Подробно» — строки «Устно»; «Соответствие» — строка H. Golden-фикстура пересобрана (`make_journal_golden.py`, студенты: с ограничением, «не ответил», «ждёт»), совпадение demo ↔ сервер побайтно.
- Прежняя отметка «защита акта» (`exam_attempt.oral_ok`) не переносится в оценку (нет процента): в акте показывается как `status:"legacy"`, если устной оценки ещё нет.

### 26.3. Капча без внешних сервисов
- `POST /auth/challenge {purpose:"login"|"register", login?}` → `{challenge: {id, bits, expiresAt, ttlSec, question}}`; в БД — SHA-256 токена (`challenge`, v9), срок `KSIK_POW_TTL_SEC` (300 с), одноразовый. Доказательство работы: `SHA-256("{id}:{nonce}")` с `bits` нулевыми битами в начале (`KSIK_POW_BITS`, по умолчанию 15 ≈ 33 тыс. хешей; 0 — выключено). Браузер считает в фоне, пока человек вводит логин (Web Crypto `crypto.subtle.digest`, пачками по 512 в основном потоке — Worker из строки адреса запретили бы Trusted Types).
- `POST /auth/login` и `/auth/register` требуют `proof: {id, nonce, answer?}`. Ошибки несут новый вызов `challenge`: 400 `captcha_failed` (нет/просрочено/чужое назначение/неверное доказательство — клиент молча повторяет один раз), 403 `captcha_required` (подозрение, а вопроса не было), 400 `captcha_wrong` (ответ неверный). Неудачи — лимит `captcha_fail_ip` 60/10 мин → 429; события `captcha_shown`, `captcha_failed` — в «Подозрительные входы».
- Подозрение (`settings.SUSPECT_*`, пороги не задевают класс за одним NAT): ≥ 20 неудачных входов с адреса за 10 мин; ≥ 3 неверных пароля подряд в учётку; блокировка учётки за последний час; событие «с одного адреса много логинов» за 10 мин; ≥ 40 регистраций с адреса за час.
- Вопрос `{kind:"photo", ask:"Отметь на фото: процессорный сокет", photo:{src,width,height}, alt:{ask:"Сколько будет семь плюс пять? Напиши ответ цифрами."}, tier}` — пара «фото × деталь» из `bank.captcha` (build_bank `captcha_pool`: фото банка, 14 понятных видов зон, зоны **verified; пока verified нет ни одной — checked**, `tier` это показывает; верна любая зона этого вида; без подписи фото). Ответ `answer: {x, y}` (доли кадра) или `{text}` — текстовая альтернатива для экранного диктора. Зоны в браузер не уходят.
- Демо: то же через `api/mock-captcha.ts` (вызовы в памяти вкладки; в Node-тестах по умолчанию выключено — `new MockApi({captcha: true})`; подозрение — 3 неверных пароля подряд или недавняя блокировка учётки).
- Честно (в «?» на входе, в кабинете «Подозрительные входы» и в README_SERVER): капча замедляет скрипты-переборщики, но **не останавливает ИИ-агента в настоящем браузере**; главная защита — устный ответ и аттестация на паре.

### 26.4. Устный ответ — балл 0–5 (правка заказчика 31.12.2026, 13:45: «устный ответ от 0 до 5, а не 100»; ПРОГРАММИСТ-1 — server/grading.json (`oral`), server/grading.py (`points_of`, `oral_pct`, `pct_to_points`, `cap_line`, `scale_text`, `how_total`, `rules` в ChapterFinal), server/db.py (миграция v10), server/teacher.py (`set_oral`, `oral_hist_text`), server/play.py (`_act_oral`), server/journal.py (`pts_of`, `pts_f`, `oral_scale`, `oral_to_pct`); web/src/core/grading.ts (`pointsOf`, `oralPct`, `pctToPoints`, `capLine`, `capParts`, `scaleText`, `howTotal`, `gradingOf`), core/xlsx.ts, api/types.ts, http.ts, mock.ts (`migrateOralPoints`), mock-server.ts, mock-seed.ts, bank.ts, screens/teacher.ts (`oralDialog`, столбец «Устно», `finalBox`), teacher-help.ts (`oralHelp(f)`), play.ts (акт), ui/works.ts; тесты tests/server/test_round_oral.py (+ `test_migration_v10_oral_pct_to_points`), test_journal.py, test_api.py, test_v2.py, tests/web/oral.test.ts (+ миграция хранилища), journal.test.ts, tests/fixtures/grading-cases.json (пересчитана вручную), journal-golden.json (`make_journal_golden.py`, + «Студент 4»); скриншоты team/screens/round-oral/11–13)
- **Шкала.** Устная оценка — **целый балл от 0 до 5** (`grading.json → oral.max`, по умолчанию 5; дробей нет). «Не ответил» — как было (итог «аннулировано»).
- **Предел — в той же 5-балльной шкале.** Проценты лаб и аттестации переводятся в балл **по тем же порогам оценки** `grade`/`gradeElse` (85 % и выше → 5, 75 % → 4, 50 % → 3, ниже → 2; нет работ / не сдавал аттестацию — как 0 % → 2). `capPoints = min(балл лаб, балл аттестации)`; `countedPoints = min(введено, capPoints)` (может быть ниже предела). Хранится введённый балл (`oral_grade.entered_points`), учтённый считается при каждом запросе (лабы и аттестация могут измениться) и пишется в историю (`audit oral_set: {to:{points}, counted, cap, max}`).
- **Перевод балла в итог — одно место: `server/grading.json → oral.toPct`** = `[[5,100],[4,80],[3,60],[2,40],[1,20],[0,0]]` (линейно: балл × 20 %; выбрано явно — обратной шкалы в grading.json не было). Итог = (лабы·20 + аттестация·30 + `oral_pct(countedPoints)`·50)/100, вес 50 % сохранён; оценка итога — по тем же порогам. Неверная таблица в файле → значения по умолчанию.
- **Пример (фикстура):** лабы 78 % (4), аттестация 91 % (5), введено 5 → учтено 4 → 80 %; итог = 15,6 + 27,3 + 40 = 82,9 % → 4. Подсказка: «Не выше 4 — меньшая из оценок: лабы 4 (78 %), аттестация 5 (91 %).»; при вводе выше — «Устная оценка не может быть выше меньшей из оценок за лабы и аттестацию (лабы 4 (78 %), аттестация 5 (91 %)): введено 5, учтено 4.»
- **API.** `PUT /t/students/{u}/oral {chapterId, points: 0..5 | null, noAnswer?, comment?}`; `pct` больше не принимается (400 `field:"points"`, «Устная оценка теперь балл от 0 до 5»); `points` не целое / вне 0..max / строка / bool → 400 `field:"points"`.
- **ChapterFinal.oral** = `{status, enteredPoints, countedPoints, capPoints, labPoints, examPoints, max, countedPct (что идёт в итог), capped, at, by, comment}` (поля `enteredPct`, `capPct` убраны). Новое `ChapterFinal.rules = {grade, gradeElse, oral:{max, toPct}}` — чтобы «Как считается итог» в кабинете показывал те же числа, что в grading.json. `Act.oral.enteredPoints` вместо `enteredPct`. `GradeRules.final` профиля несёт и `oral`.
- **«Как считается итог»** (кнопка «?» в окне «Устный ответ», в заголовке столбца «Устно» и в блоке «Итог главы» карточки) — один текст `how_total` / `howTotal` из настроек: «Итог = 20 % лабы + 30 % аттестация + 50 % устно.» / «Устная оценка — балл от 0 до 5, целый. В итог балл идёт так: 5 → 100 %, 4 → 80 %, 3 → 60 %, 2 → 40 %, 1 → 20 %, 0 → 0 %.» / «Устный балл не может быть выше меньшей из оценок за лабы и аттестацию, но может быть ниже. Проценты лаб и аттестации переводятся в балл по порогам оценки: 85 % и выше → 5, 75 % → 4, 50 % → 3, ниже → 2.» / «Оценка итога — по тем же порогам.»
- **Где видно.** Окно «Устный ответ»: поле «Устная оценка, балл», подсказка «от 0 до 5», строка предела в баллах (ввод не 0–5 — красная строка сразу); кнопки «Не ответил», «Снять отметку» как были. Таблица главы: столбец «Устно» — балл («2 (введено 5)» при ограничении). Карточка: «Устно · 50 %: 4 из 5 → 80 %». Профиль студента «Мои работы»: строка «Устный ответ» — «4 из 5», формула «… + 50 % устно (4 из 5 → 80 %) = 82,9 % → 4». Акт — «Устный ответ: 4 из 5». CSV «grades» — «Устно» = «4» / «2 (введено 5)» / «не ответил».
- **Ведомость Excel.** H «Устно» — учтённый балл (среднее по главам из `final`); примечание «введено 5 из 5, учтено 3 (не выше меньшей из оценок: лабы 3 (63,3 %), аттестация 3 (72 %))». Итого: `…+LOOKUP(MAX(0,MIN(H,балл(итого ЛР),балл(N(G)))),{0,1,2,3,4,5},{0,20,40,60,80,100})*Устно…`, где балл(x) = `IF(x>=85,5,IF(x>=75,4,IF(x>=50,3,2)))` из `grade`; массивы — из `oral.toPct` (строка 0 → 0 % добавляется, если её нет). «Подробно» — значение балл, статус «балл учтён (введено 5)». «Соответствие» — пояснение про балл и перевод. Golden пересобран; пересчёт формул проверен в LibreOffice (headless, значения совпали с записанными).
- **Миграция.** Сервер: v10 пересобирает `oral_grade` (`entered_points` 0..100 CHECK — верх по `oral.max` проверяет API; `legacy_pct` — прежний %, только для истории), прежние % → балл по тем же порогам (90 → 5, 78 → 4, 60 → 3, 30 → 2, 0 → 2), «не ответил» без балла. Демо: `migrateOralPoints` при каждом открытии хранилища (`enteredPct` → `enteredPoints`, прежний % в `legacyPct`). Старые строки истории («90 %») не переписываются — так было.

## 27. Раунд «100 заданий, компактный верх, один номер у лекции и работы» 31.12.2026 (ПРОГРАММИСТ-1 — server/pick.py (новый), server/play.py (`per_run`, `run_keys`, `_untouched`, `wo_card.taskCount/bankCount/total`), server/profile.py (`_wo_profile` — задания прохождения), server/teacher.py (ячейка `total`, % на уровне работы); tools/build_bank.py (`per_run_setting`, `per_run`, `number_by_lecture`), content/bank.json (`tasksPerRun`), content/schema/bank.schema.json, work-order.schema.json; web/src/core/pick.ts (новый), api/mock-server.ts (`perRun`, `runKeys`, `untouched`, startWorkOrder/retakeWorkOrder, woCard, woProfile, кабинет), api/mock.ts (новое хранилище — слияния применены), api/mock-seed.ts («Совпадения» по выданным обоим), api/bank.ts, api/types.ts (`bankCount`), ui/tasknav.ts (одна строка, `centerCurrent`), screens/student.ts (баннер без полоски), web/styles/app.css; тесты tests/server/test_pick.py, tests/web/pick.test.ts, tests/fixtures/pick-cases.json (+ make_pick_cases.py); скриншоты research/programmer/tools/round100_shots.py → team/screens/round-100/)
Слова заказчика: «слишком большая верхняя часть, уменьши её, чтобы было как раньше, так же давай ограничимся 100 заданиями а не 281… сделаем стандартом 100 заданий, чтобы везде оно было»; «в шапке тоже всё съехало из-за 281, давай уберём в целом полоску заданий там»; «у лекций и работ должен быть один и тот же номер».

### 27.1. 100 заданий за прохождение (база не урезается)
- **Настройка одна:** `content/bank.json → tasksPerRun` (по умолчанию 100); у работы можно задать своё `perRun` в её JSON. В банке у работы `perRun = min(настройка, заданий в базе)`. В работе ≤ perRun заданий (главы 2–3, по 11–12) — выдаются все, как раньше.
- **Выбор при старте прохождения** (`POST /work-orders/{id}/run` нового, `…/retake`; `server/pick.py.pick` = `web/src/core/pick.ts.pickTasks`, общие случаи `tests/fixtures/pick-cases.json`):
  1. все обязательные вопросы;
  2. интерактивные (все движки, кроме choice / input / uart / scope — как `count_interactive.py` МЕТОДИСТА) — ⌈70 % × perRun⌉ минус интерактивные среди обязательных, если хватает места и заданий; текстовые — остаток; не хватило текстовых — добор интерактивными;
  3. внутри каждого класса — жадно: сначала задания, которых студент **не видел** (нет попытки ни в одном прохождении любой работы/режима), затем задания с невиденным фото (у задания есть экземпляр, все фото которого не видены — §14.1а), потом остальные; в пределах уровня — из участка лекции (`task.lecture.label`, без лекции — тип), откуда взято меньше всего (счёт участков общий для интерактивных и текстовых), затем по `H(seed|ключ)`; `seed = pick|{userId}|{woId}|{номер прохождения}|{число «Открыть снова»}` — у каждого студента и прохождения своя выборка, повтор запроса — та же;
  4. выданные — в порядке базы (по участкам); обязательные в базе в конце → в конце и в прохождении.
- Очередь прохождения (`queue`) хранит выданные ключи — номер задания = позиция в прохождении (1..100), как и раньше; миграции БД нет.
- **Счёт:** «с первой попытки», 80 % для зачёта, «Решено N из M», «Задание N из M» — от выданных (обязательные — отдельно, как §19.1). `WorkOrderCard.taskCount` = perRun (не начата — «100 заданий»), `bankCount` = заданий в базе, `total` = выдано в прохождении (не начата — perRun). Профиль «Мои работы»: задания прохождения с номерами 1..N, как их видел студент (не начата — пусто, `total` = perRun). Кабинет: ячейка работы `total` = выдано; на уровне «работа» столбцы — все задания базы, `progressPct` — от выданных студенту. Excel/CSV — без изменений (берут % и номер работы).
- **Доля интерактивных на живом банке (perRun 100):** 1.2 — 70 из 100, 1.3 — 70 из 100; **1.1 — 64 из 100**: обязательных 36 (все текстовые), остальные 64 места — все интерактивные (100 % без обязательных). Чтобы в 1.1 было ≥ 70 % с обязательными, обязательных должно быть ≤ 30 (решение МЕТОДИСТА/заказчика).
- **Прохождения со старым числом заданий** (начаты до §27, 281 / 340 / 169): если в нём ещё ничего не начато (нет ответа, черновика, осмотра) — при следующем входе в работу уходит в архив (ничего не удаляется, аудит `run_repick`) и выдаётся новое на perRun с тем же номером прохождения; если начато — доводится как есть (номера, флаги, «с первой попытки» не меняются). Закрытые — как были; «Пройти заново» — уже по 100.
- Демо: новое хранилище считает слияния текущего банка применёнными (`st.merges`) — выданные по 100 прохождения сида не принимаются за «прежний банк» (§23.1).

### 27.2. Верх экрана задания — одна строка, как раньше
- `TaskNav`: «← Назад · Задание 15 из 100 · Вперёд →» и полоса квадратиков **в одну строку** рядом (сетка `.run-prog.nav` как до раунда 30.12). Больше 60 заданий — квадратики фиксированной ширины 8 px прокручиваются **внутри своей полосы** (`overflow-x: auto`, текущий — по центру, `centerCurrent`), а не переносятся рядами; страница не прокручивается вбок (390 px проверено). Строка «Обязательные — № …» — одна линия с «…», полный текст во всплывающей подсказке.

### 27.3. Баннер «Продолжить»
- На главной/главах полоски квадратиков нет: «Задание N из M» и кнопка «Продолжить»; ничего не заходит под крупную цифру главы.

### 27.4. Один номер у лекции и её работы
- `WorkOrder.no` = номер лекции работы (`lectureId` — лекция участка работы), `tools/build_bank.py.number_by_lecture`; работа без лекции — номер по позиции (сборка проверяет, что номера в главе не повторяются). **id работ не менялись** (прогресс, расписание, лимиты, журнал, флаги — по id), меняется только показываемый номер; все места показа берут `no` из банка (главы, «Продолжить», полоса работы, итог, профиль, кабинет, CSV, Excel «Работа N», флаги «2.8 · задание 3», история, 403 `closed`, время на выполнение, расписание).
- Лекция знает свою работу по той же связи (`lecture.workOrderId/workOrderNo`; раньше — по имени файла `wo-<лекция>`, у главы 1 после слияния кнопка «К работе» пропадала).
- Таблица: гл. 1 — wo-1.9 = 1.1 (лекция 1.1), wo-1.10 = 1.2, wo-1.11 = 1.3; гл. 2 — wo-2.8 = **2.8** (было 2.1), wo-2.10 = 2.10 (2.2), wo-2.11 = 2.11 (2.3), wo-2.12 = 2.12 (2.4), wo-2.13 = 2.13 (2.5), wo-2.14 = 2.14 (2.6), wo-2.15 = 2.15 (2.7); гл. 3 — wo-3.1 = 3.1.


## 28. Раунд «100 вперемешку: 70 интерактивных + 30 вопросов, обязательный ответ на вопросы, перевод начатых на 100, Delete в проводах» 31.12.2026 (ПРОГРАММИСТ-1 — server/pick.py (`pick(keep=…)`, `mix`, `longest_run`), server/play.py (`run_keys(keep)`, `fit_run`, `_touched_keys`, `_base_order`, `text_todo`, `text_todo_text`, `GONE_FROM_RUN`, слот `text`, `_close_run`); web/src/core/pick.ts (`pickTasks({keep})`, `mixOrder`, `longestRun`), api/mock-server.ts (`runKeys(keep)`, `fitRun`, `baseOrder`, слот `text`), api/types.ts (`Slot.text`), ui/tasknav.ts (`textLeft`, `leftText`, кнопка «Осталось ответить на N вопросов →», `NavOpts.textRule`), screens/play.ts, screens/engine-wire.ts, web/styles/app.css (`.nav-left`), web/styles/engines12.css, web/src/entry-demo.ts, tools/build_web.mjs (версия сборки); тесты tests/server/test_pick.py (+PickMix 4, TextTodo 1, PickRun +4), tests/web/pick.test.ts (+5), tests/web/markers.test.ts (+1), tests/web/roundc.test.ts, tests/web/schedule.test.ts (под новый состав), tests/fixtures/mix-cases.json (+ make_mix_cases.py); скриншоты research/programmer/tools/mix_shots.py + mix_store.ts → team/screens/round-mix/)
Слова заказчика: «все так же 281, уменьши до 100 — 70 интерактив 30 вопросов и все вперемешку, что бы не скучно было отвечать, сделай так все текстовые вопросы они обязательны и без них нельзя закончить ответ, надо ответить хоть как хоть неправильно хоть правильно… у кого-то 1 интерактив 1 вопрос и так далее, а у кого-то 2 интерактива 1 вопрос, а потом 2 вопроса 1 интерактив… на 3 фото при удалении линий данных сделай возможно при нажатии на del и выделяй слева в списке какую линию я выделил».

### 28.1. Почему у заказчика оставалось «из 281»
- Прохождение 1.1 в демо было начато до §27 (на всю базу) и в нём уже были ответы/черновики/флаги; §27 такие прохождения доводил «как есть». Теперь начатые тоже переводятся на 100 (§28.3). Закрытые не трогаются.
- Кэш: GitHub Pages отдаёт js/css с `max-age=600`, сервер колледжа — `max-age=3600`, имена файлов постоянные. `tools/build_web.mjs` считает версию сборки (SHA-256 кода, стилей, index.html и банка, 10 знаков) и добавляет `?v=<версия>` ко входу, стилям, каждому относительному импорту модулей (`from "./x.js"`, `import("./x.js")`) и к банку демо (`<meta name="ksik-build">` → `entry-demo.ts`). После выкладки браузер берёт новую сборку целиком; index.html на Pages сам кэшируется до 10 мин (на сервере колледжа — `no-cache`).

### 28.2. 100 = 70 интерактивных + 30 текстовых, вперемешку
- Текстовые = choice / input / uart / scope (как `count_interactive.py` МЕТОДИСТА), остальное — интерактивные. Счёт `pick` §27 не менялся: все обязательные; интерактивных до ⌈70 % × perRun⌉ (с учётом обязательных), текстовых — остаток; не хватило одного вида — добор другим. Если обязательных текстовых больше 30 (1.1 до раскладки МЕТОДИСТА — 36), берутся все обязательные, интерактивных тогда меньше 70.
- Порядок — `pick.mix(chosen, meta, seed, head)` = `mixOrder` (общие случаи `tests/fixtures/mix-cases.json`): интерактивные и текстовые чередуются **пачками по 1–3** (одного вида подряд не больше 3; если одного вида намного больше, чем позволяет 3 — пачки этого вида длиннее, но чередование остаётся). Сколько пачек и какой длины, каким видом начать — от `H(seed|runs)`, `H(seed|part|i|j)`, `H(seed|first)`; внутри вида — по `H(seed|mix|ключ)`. Обязательные — внутри, не в конце. `seed` — тот же, что у выборки (`pick|{userId}|{woId}|{прохождение}|{«Открыть снова»}`): у каждого студента и прохождения свой порядок; порядок хранится в очереди прохождения — повторный вход тот же.
- При 70/30 математически получается в основном «2–3 интерактива — 1 вопрос», местами «1–2 вопроса подряд». Работа ≤ perRun (главы 2–3) — все задания в порядке базы, как раньше.
- Не начатое прохождение на 100 в порядке базы (выдано до §28, ≥ 20 заданий, работа больше прохождения) при входе тихо в архив и выдаётся заново вперемешку (`_base_order` / `baseOrder`, аудит `run_repick`).

### 28.3. Начатое прохождение со старым числом (281 / 340 / 169) → 100
- При входе в работу (`POST /work-orders/{id}/run`, демо — `startWorkOrder`) и уже при показе глав (`GET /chapters`, `/chapters/{id}` — `fit_user_runs` / `fitUserRuns`, чтобы баннер «Продолжить» был «из 100»; не начатое старое там же уходит в архив): задания, где есть ответ или черновик, остаются **первыми, в прежнем порядке** (номера 1..K), со своими попытками, черновиками, возвратами и флагами; остальное добирается `pick(keep=…)` до 100 с учётом оставленных в долях 70/30 и перемешивается `mix(head=keep)`. Отвеченных больше 100 — остаются первые 100 по времени ответа.
- Сервер (попытки с ответом неизменяемы — триггер `attempt_answered_frozen`): строки очереди оставленных не трогаются (номер = порядок строк), строки остальных удаляются, добранные — новые строки после оставленных; неотвеченные попытки добранных заданий переводятся на новую строку; `flag.task_no` — новый номер (задание ушло — NULL). Попытки ушедших из 100 заданий остаются в журнале прохождения (из номеров ушли), аудит `run_fit {was, now, kept, trimmed, trimmedKeys}`. Старая вкладка с ушедшим заданием — 409 «В работе теперь 100 заданий — этого задания в твоём прохождении больше нет…» (`GONE_FROM_RUN`).
- Демо: то же, ушедшие задания с попытками — в архивное прохождение (ничего не удаляется), флаги — на новые номера.
- Ограничение сервера (как и раньше): прохождение на прежней версии банка (`run.bank_version_id`) не продолжается — при новой версии банка начинается новое; перевод касается прохождений текущей версии.

### 28.4. Вопросы — обязательно ответить (хоть неверно)
- Слот прохождения: `text: true` у текстового вопроса (сервер `slots_json`, демо `slots`).
- Экран работы: в строке под полосой — кнопка «Осталось ответить на N вопросов →» (к первому неотвеченному, не текущему) и номера; «ответ» — проверенный (верный или нет), черновик не считается. Пропадает, когда ответы есть на все. Тренировка и аттестация этой строки не показывают (у аттестации своё «Сдать» со списком без ответа).
- Закрытие: работа и раньше закрывалась только когда решено всё; дополнительно `_close_run` не закрывает работу, пока есть текстовый вопрос без ответа (`text_todo`). Прежний набор обязательных (одинаковые у всех, для зачёта нужен верный с первой попытки) — без изменений.

### 28.5. Провода (T29): Delete и подсветка
- Выбранная линия (клик по проводу или по строке в списке) — толще, пунктир, поверх остальных, остальные бледнее; оба её вывода — жёлтая точка, подпись вывода жирная на жёлтом фоне (`.w12-wsel-bg`), `aria-label` «…, конец выбранной линии»; строка в списке «Проведённые провода» выделена (`role=listbox/option`, `aria-selected`), прокручивается в видимую часть; статус «Выбрана линия: … Delete — удалить, Esc — снять выбор».
- Delete / Backspace удаляют выбранную линию, где бы ни был фокус (слушатель на документе, снимается в `destroy`), кроме полей ввода и открытого окна; кнопка «Удалить линию» (видна при выбранной линии) — для мыши и тача; Esc — снять выбор. Работает во всех заданиях T29, в т. ч. «Подключи провода передней панели» и питание.


## 29. Раунд «корзины 1.1: 30 устно + 30 кристаллы ЦП/видеокарты + 20 кристаллы МК + 20 фото МК» 01.01.2027 (ПРОГРАММИСТ-1 — server/pick.py (`pick(buckets, info, kinds)`, `_pick_buckets`, `bucket_of`, `bucket_kinds`, `bucket_caps`, `off_buckets`), server/play.py (`run_keys` — корзины и аудит `pick_short`, `off_plan`, `fit_run`, `fit_user_runs`, `start_work_order`), server/manage.py (`bucket` в meta задания); web/src/core/pick.ts (`pickTasks({buckets, info, kinds})`, `pickBuckets`, `bucketOf`, `bucketKinds`, `bucketCaps`, `offBuckets`, `BucketInfo`), web/src/api/mock-server.ts (`runKeys`, `touchedKeys`, `offPlan`, `fitRun`, `fitUserRuns`, `startWorkOrder`), web/src/api/bank.ts (`BankTask.bucket`, `BankWorkOrder.buckets/bucketTitles/bucketKinds`); tools/build_bank.py (`buckets_setting`, `bucket` в задании, `buckets`/`bucketTitles`/`bucketKinds` в карточке работы), content/schema/work-order.schema.json, task.schema.json; tools/run_tests.mjs (новый), package.json (`test`); тесты tests/server/test_buckets.py, tests/web/buckets.test.ts, tests/fixtures/bucket-cases.json (+ make_bucket_cases.py), tests/fixtures/make_bucket_content.py; скриншоты research/programmer/tools/bucket_shots.py → team/screens/round-buckets/)
Слова заказчика: «давай так в 1.1 30 заданий устно 30 заданий с кристаллами процессора и видеокарты 20 заданий с кристаллами чипа микроконтроллера 20 заданий с фото микроконтроллера (найти на снимке или в даташите)».

### 29.1. Корзины в контенте
- Работа (`content/chapter-N/wo-*.json`, верхний уровень): `buckets` — id корзины → сколько выдать за прохождение; сумма = perRun (иначе build_bank — ошибка, если база больше perRun). Необязательно: `bucketTitles` (id → название, для отчётов) и `bucketKinds` (id → `"text"` / `"interactive"` — тип корзины для добора; без него — по большинству её заданий).
- Задание: `bucket` — id из buckets своей работы. В работе с buckets задание без `bucket` или с чужим id — ошибка сборки (иначе оно никогда бы не выдавалось); `bucket` в работе без buckets — ошибка; корзина меньше своего числа — предупреждение.
- Банк: `bucket` — в задании (`bank.public.json`, у сервера — `task.meta_json`), `buckets`/`bucketTitles`/`bucketKinds` — в карточке работы. id корзин 1.1 (формат согласован с МЕТОДИСТОМ на доске 18:00/18:10/18:55 01.01): `oral` 30 (text), `die-cpu-gpu` 30, `die-mcu` 20, `mcu-photo` 20 (interactive).
- Работы без buckets (1.2, 1.3, главы 2–3) — как §28: 70 интерактивных + 30 текстовых.

### 29.2. Выборка по корзинам (`server/pick.py._pick_buckets` = `web/src/core/pick.ts.pickBuckets`, общие случаи `tests/fixtures/bucket-cases.json`)
1. Обязательные и оставленные (перевод начатого, §29.3) берутся всегда и идут в счёт **своей** корзины.
2. Из каждой корзины (в порядке `buckets`) — её число минус уже взятые из неё; внутри — как §27 (`_spread`): сначала невиденные студентом задания, затем с невиденным фото (§14.1а), затем участок лекции, откуда взято меньше всего (счёт общий на все корзины), затем `H(seed|ключ)`. Seed тот же (`pick|{userId}|{woId}|{прохождение}|{«Открыть снова»}`).
3. **Нехватка:** в корзине заданий меньше её числа — выдаётся вся корзина, недостающее добирается из остатка других корзин того же типа (тип — `bucketKinds` или большинство), не хватило и их — любого типа. В журнал аудита — `pick_short` (сервер: `{workOrder, buckets: {id: выдано}, outside, short: {id: не хватило}, borrowed: {id: добрано}}`; демо — строка `pick_short`).
4. Оставленных/обязательных в корзине больше её числа — лишние места снимаются: сначала не добирается нехватка, потом по одному с корзины, где осталось добрать больше всего (при равенстве — с последней).
5. Порядок прохождения — `mix` §28 без изменений (пачки интерактивных и текстовых по 1–3 по движку, свой у каждого студента); вид задания («текстовое» = choice/input/uart/scope) определяется движком, не корзиной — на все текстовые нужно ответить (§28.4), «соедини»/«по порядку» в `oral` — интерактивные.
- Для 1.1 доля 70/30 не применяется: состав задаёт заказчик корзинами (30 + 30 + 20 + 20; интерактивных фактически — сколько «соедини»/«по порядку» в устных и сколько заданий с фото по движку).

### 29.3. Начатые прохождения 1.1 → по корзинам (как §28.3)
- `off_plan` (`offPlan`): прохождение «не по правилам», если заданий больше perRun (§28) **или** `off_buckets`: в какой-то корзине (задания вне корзин — корзина с числом 0) заданий больше, чем допускают правила (`bucket_caps`: число корзины, не больше её заданий, плюс возможный добор при нехватке в других, не меньше её обязательных), и это не объясняется уже начатыми (ответ или черновик) и обязательными.
- Не начатое — в архив и новое по корзинам (`run_repick`), начатое — `fit_run`/`fitRun` §28.3: ответы, черновики, флаги, возвраты остаются, отвеченные — первыми в прежнем порядке, остальное добирается `pick(keep=…, buckets)` и перемешивается; аудит `run_fit`. Проверяется при входе в работу и уже на списке глав (`fit_user_runs`).
- Задание, которого больше нет в банке, в `off_buckets` не считается — его обрабатывает task_gone / reconcile (§24); ушедшее в другую работу — «вне корзин».
- Переведённое повторно не переводится: оставленные в нём объясняют превышение (тест: «отвечены q1, q2 при числе 2 — не трогается»; «повторный вход — `run_fit` один»).

### 29.4. Счёт
- Проценты, «Задание N из M», 80 % — от выданных (100), как §27; кабинет и профиль без изменений.

### 29.5. `npm test` без вложенного npm
- `npm test` = `node tools/run_tests.mjs`: typecheck → test:web → test:server по очереди, каждый шаг с `cwd` = абсолютный путь проекта, без вложенных `npm run`. Причина ENOENT uv_cwd: папка проекта на сетевом диске (rclone FUSE `/mnt/attach/project-files`), за долгий test:web запись каталога в кэше диска обновляется, унаследованный рабочий каталог у процесса `sh`/`npm` «пропадает», и следующий `npm run test:server` падал на старте до тестов. Шаг, который не удалось даже запустить, повторяется (3 раза через 2 с); `tsc` ищется по PATH с `node_modules/.bin` впереди, как у npm (у файлов на этом диске нет права запуска — берётся системный tsc, как и раньше). Отдельные `npm run typecheck / test:web / test:server` остались.

### 29.6. Тесты и проверка на живом банке
- Общие фикстуры: `tests/fixtures/bucket-cases.json` (7 случаев: хватает; второе прохождение с виденными; нехватка кристаллов МК 12/20 → добор интерактивными; нехватка устных без текстовых в других корзинах → добор любым; перевод с 40 отвеченными устными; обязательные в корзине; `bucketKinds` oral=text при большинстве «соедини»), проверяются выборка, `info`, `mix`, `bucket_caps`, `off_buckets` — сервер (`tests/server/test_buckets.py`, 13) и демо (`tests/web/buckets.test.ts`, 4). API: мини-банк `make_bucket_content.py` — новое прохождение по корзинам и «Пройти заново», не начатое по 70/30 → заново, начатое → перевод с сохранением ответа и без повторного перевода, отвеченных больше числа — не трогается; build_bank — ошибки и предупреждение.
- Под выдачу по корзинам поправлены свои тесты: `labs.test.ts` §14.1а (в 1.1 берётся первое задание прохождения с ≥ 4 экземплярами с разными фото, а не № 1), «плавающий» `test_round_oral.Captcha` (nonce «x» при 4 битах подходил с вероятностью 1/16 — теперь заведомо неверный).
- Живой банк (после `rebuild_all.sh` МЕТОДИСТА, 1.1 = 197 заданий: oral 102, die-cpu-gpu 32, die-mcu 26, mcu-photo 37): у 5 студентов ровно 30/30/20/20, нехватки нет, вопросов (choice/input) 33–43 из 100, одного вида подряд ≤ 3; 1.2 и 1.3 — по-прежнему 70/30. Прохождение 1.1 по 70/30 (в демо давало oral 73, mcu-photo 19, die-mcu 6, die-cpu-gpu 2) при входе переводится в 30/30/20/20, три отвеченных — первыми (team/screens/round-buckets/notes.txt).

# Сервер «Мастерской КСиК» — запуск и развёртывание

Сервер — одно WSGI-приложение (PEP 3333) на **стандартной библиотеке Python 3.11+** (проверено на 3.13): SQLite в режиме WAL, пароли `hashlib.scrypt`, сессии в cookie, проверка ответов только на сервере. Сторонняя программа нужна одна — боевой WSGI-сервер (gunicorn, uWSGI или Apache mod_wsgi): встроенный `wsgiref` — «reference implementation and is not recommended for production» (docs.python.org/3/library/wsgiref.html). API и данные — `CONTRACT.md` §4, §11.6.

## 1. Разработка на своём компьютере (5 минут)
```bash
cd app
npm ci && npm run build:college          # банк заданий (dist/bank) + клиент (dist/college)
python3 -m server.manage init-db         # БД: app/var/ksik.db (или путь в KSIK_DB)
python3 -m server.manage load-bank       # загрузить dist/bank как текущую версию
python3 -m server.manage create-teacher petrov Петров Пётр Петрович   # пароль спросит дважды
python3 -m server.manage create-group 52-55 --teacher petrov
python3 -m server.app --port 8080        # http://localhost:8080 — игра и API (/api/health)
```
`server.app` сам включает `KSIK_DEV=1`: cookie сессии называется `ksik_sid` и идёт без `Secure`, иначе браузер не сохранит её по `http://localhost`. В колледже `KSIK_DEV` **не ставить**: cookie будет `__Host-sid; Secure; HttpOnly; SameSite=Strict; Path=/` (MDN «Set-Cookie»: префикс `__Host-` — только HTTPS, без Domain, Path=/).

Тесты: `npm test` (типы TS + `node --test` + `python3 -m unittest`), только сервер — `npm run test:server`.

## 2. Команды `server/manage.py`
| Команда | Что делает |
|---|---|
| `init-db` | создать/обновить схему (версия — `PRAGMA user_version`) |
| `load-bank [dist/bank]` | загрузить банк; та же версия с другим содержимым — отказ (поднять `bankVersion`) |
| `create-teacher LOGIN ФАМИЛИЯ ИМЯ [ОТЧЕСТВО] [--admin]` | преподаватель/админ. Пароль — из `KSIK_TEACHER_PASSWORD` или `getpass` дважды; в коде и истории команд не хранится |
| `set-password LOGIN` | новый пароль сотруднику, все его сессии закрываются |
| `create-group NN-NN [--teacher LOGIN]` | группа (строго `52-55`) и привязка |
| `assign-group NN-NN LOGIN` | привязать существующую группу ко второму преподавателю |
| `set-login ID NEW_LOGIN` | переименовать пользователя (логин уникален для всех; вариант студента не меняется) |
| `fix-logins` | перед миграцией v2: к повторяющимся логинам студентов добавить номер группы (`ivanov` → `ivanov-5355`) и напечатать, кого переименовали |
| `backup [ПАПКА]` | онлайн-копия БД (`sqlite3.Connection.backup` — «works even if the database is being accessed by other clients», docs.python.org) + файл `.sha256` |

Студенты: регистрируются сами (группа + ФИО + логин + пароль; выключить — `KSIK_REGISTRATION=0`) или их создаёт преподаватель в кабинете (логин `ivanov.ii`, первичный пароль 8 символов — показывается один раз в ответе, хранится хеш). **Вход — логин + пароль** (группа только при регистрации), логин уникален для всех.

**Миграция БД v1 → v2** (23.12.2026) применяется сама при первом запуске (`PRAGMA user_version`). Если в старой БД один логин встречается в разных группах, миграция не применяется целиком и пишет в лог, какие логины совпали: переименуйте `set-login` или `fix-logins`, затем `init-db`. Перед миграцией — `backup`.

**Пароли студентов (§22, заказчик 30.12: «храни не пароли, а хеши»).** Любой пароль хранится только как scrypt-хеш
(`user.pw_hash`), открытого текста в БД нет ни у кого; посмотреть пароль не может никто — ни преподаватель, ни
администратор. Прежнее поле `teacher_pw` (решение 23.12) стёрто миграцией v7 и удалено вместе со столбцом; файл БД
пересобран (`VACUUM`, `secure_delete`), чтобы старые пароли не остались в свободных страницах. **Забыл пароль** —
преподаватель в карточке студента нажимает «Выдать ссылку сброса»: одноразовая ссылка `…/#/reset/<токен>`
(32 случайных байта, в БД — только SHA-256 токена, срок `KSIK_RESET_TTL_MIN` = 30 мин, работает один раз, новая гасит
прежнюю; при использовании закрываются все сессии студента). Ссылка показывается преподавателю один раз — передать
лично или в личном сообщении. Можно и «Задать пароль вручную» (преподаватель вводит пароль сам и сам его сообщает;
хранится хеш). Студенты, созданные списком (`POST /t/groups/{g}/students`), получают первичный пароль **один раз в
ответе** создания (не хранится); студенту предлагают сменить его. Кто и когда выдал ссылку или задал пароль — в `audit_log`
(без пароля и без токена).

**Оценки** считаются при каждом запросе по правилам из `server/config.py` (пороги 90/75/60 % → 5/4/3, допуск по аттестации 80 %, итог главы — среднее). Поменять: отредактировать файл и перезапустить службу. Ручная итоговая оценка преподавателя хранится отдельно (`grade_override`) и правилом не пересчитывается.

## 3. Настройки (переменные окружения или файл `app/var/ksik.env`, строки `КЛЮЧ=значение`, права 600)
Секретов в коде и в git нет — только здесь. Полный список и проверка при старте — `server/settings.py`.
**В бою (без `KSIK_DEV=1`) сервер не стартует** (`server/wsgi.py` → `settings.check_production()`), если не задан
`KSIK_SECRET` (≥ 32 символов) или файл БД лежит внутри папки статики; предупреждает, если права БД или `ksik.env` шире 600.

| Переменная | По умолчанию | Зачем |
|---|---|---|
| `KSIK_SECRET` | — **обязательна в бою** | общий секрет (`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`): из него выводятся ключ актов и соль вариантов (если они не заданы и ещё не записаны в БД — тогда копия БД не позволяет подделать акт), HMAC адресов в таблице «где входил». Хранить отдельно от копий БД; при смене — старые коды актов перестанут проверяться (если ключ не был записан в БД) |
| `KSIK_DB` | `app/var/ksik.db` | файл БД **вне** папки статики, например `/var/lib/ksik/ksik.db`; создаётся с правами 600 (папка 700) |
| `KSIK_STATIC` | `app/dist/college` | сборка клиента, если статику отдаёт сам сервер |
| `KSIK_TRUST_PROXY` | `0` | `1` — сервер за своим nginx: адрес клиента из `X-Real-IP` (или последнего `X-Forwarded-For`), HTTPS — из `X-Forwarded-Proto`. Без прокси не включать (заголовки можно подделать) |
| `KSIK_RESET_TTL_MIN` | `30` | срок одноразовой ссылки сброса пароля, минут (5–1440) |
| `KSIK_ACT_KEY` | из `KSIK_SECRET` (в старой БД — записанный в `setting`) | ключ HMAC кодов актов, если нужен отдельный |
| `KSIK_SALT` | из `KSIK_SECRET` (в старой БД — записанная в `setting`) | соль вариантов студентов |
| `KSIK_REGISTRATION` | `1` | `0` — регистрация закрыта, логины выдаёт преподаватель |
| `KSIK_TZ_OFFSET_MIN` | `180` | часовой пояс дат в CSV (Москва, UTC+3). API отдаёт время в UTC |
| `KSIK_JOURNAL_MAP` | `server/journal_map.json` | соответствие столбцов ведомости Excel |
| `KSIK_ENV_FILE` | `app/var/ksik.env` | где искать файл настроек |
| `KSIK_DEV` | — | `1` только для разработки по `http://localhost` (cookie без `Secure`). **В колледже не ставить** |
| `KSIK_TEACHER_PASSWORD` | — | только для `manage.py create-teacher/set-password` (иначе `getpass`); в окружение службы не класть |
| `KSIK_POW_BITS` | `15` | сложность невидимой проверки браузера при входе и регистрации (капча, CONTRACT §26): 15 ≈ 0,2–1,5 с на слабом ПК; 0 — выключить; больше 18 не ставить (телефоны) |
| `KSIK_POW_TTL_SEC` | `300` | сколько секунд живёт одноразовый вызов капчи |
| `KSIK_GRADING` | `server/grading.json` | веса итога (20 % лабы / 30 % аттестация / 50 % устно), пороги оценки и перевод устного балла 0–5 в итог (`oral.toPct`: 5 → 100 %, 4 → 80 % …) — **единственное место**, правится без перезапуска |

Лимиты (ответ **429** + `Retry-After`, счётчики в БД — общие для всех процессов) — `server/settings.py LIMITS`: входы с
адреса 600/10 мин, неудачные с адреса 100/10 мин, неудачные в одну учётку 20/ч (плюс блокировка 5 промахов → 5 мин),
регистрации с адреса 80/ч, попытки ссылкой сброса с адреса 30/10 мин, выдача ссылок — 60/ч на преподавателя и 5/ч на
студента, неверный старый пароль 10/10 мин; §26: выдача вызовов капчи 2000/10 мин и неудачные проверки капчи 60/10 мин с адреса
(кода аттестации больше нет — аттестацию открывает преподаватель по расписанию).
Щедрые лимиты по адресу — потому что вся группа сидит за одним адресом NAT колледжа.

## 4. В колледже: nginx + gunicorn (рекомендуется)
Схема: nginx принимает **HTTPS**, отдаёт статику (`dist/college`) и проксирует `/api/` в gunicorn через unix-сокет.
Код кабинета преподавателя (`/js/screens/teacher*.js`) nginx **не отдаёт сам**, а проксирует в сервер: тот проверяет
сессию и студенту/гостю отвечает 404 (студент не может даже скачать код кабинета).

**HTTPS по шагам.** (1) Поддомен `ksik.<домен колледжа>` → IP ВМ. (2) Сертификат: колледжный (ИТ выдаёт `.crt` + `.key`)
или бесплатный Let's Encrypt, если ВМ видна из интернета по 80-му порту: `apt install certbot python3-certbot-nginx`,
`certbot --nginx -d ksik.<домен>` (сертификат продлевается сам, таймер `certbot.timer`). Внутри закрытой сети без
выхода наружу — только колледжный сертификат (или DNS-проверка Let's Encrypt, если ИТ даст доступ к DNS). (3) Порт 80
только перенаправляет на 443 (ниже). (4) HSTS: сервер сам ставит `Strict-Transport-Security: max-age=31536000;
includeSubDomains` на ответы по HTTPS (видит HTTPS по `X-Forwarded-Proto` при `KSIK_TRUST_PROXY=1`); для статики —
`add_header` в nginx (ниже). Включать HSTS только когда HTTPS точно работает: браузер запомнит его на год.
(5) Проверка: `curl -I https://ksik.<домен>/api/health` — есть `Strict-Transport-Security`, cookie `__Host-sid; Secure`.
```bash
python3 -m venv /opt/ksik/venv && /opt/ksik/venv/bin/pip install gunicorn
cd /opt/ksik/app && /opt/ksik/venv/bin/gunicorn --workers 2 --bind unix:/run/ksik/ksik.sock server.wsgi:application
```
Фрагмент nginx (строки заголовков — из документации gunicorn «Deploying Gunicorn», раздел Nginx Configuration: gunicorn.org/deploy/):
```nginx
upstream ksik_app { server unix:/run/ksik/ksik.sock fail_timeout=0; }
server {
    listen 443 ssl;  server_name ksik.<домен колледжа>;
    # ssl_certificate / ssl_certificate_key — сертификат колледжа
    root /opt/ksik/app/dist/college;
    ssl_protocols TLSv1.2 TLSv1.3;
    server_tokens off;
    client_max_body_size 300k;                 # JSON API ≤ 256 КБ, загрузок файлов нет
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;
    add_header Referrer-Policy same-origin always;
    add_header Cross-Origin-Opener-Policy same-origin always;
    add_header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=(), usb=()" always;
    add_header X-Robots-Tag "noindex, nofollow" always;
    add_header Content-Security-Policy "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'self'; object-src 'none'; frame-ancestors 'none'; require-trusted-types-for 'script'; trusted-types 'none'" always;
    location /api/ {
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Host $http_host;      # обязательно: сервер сверяет Origin с Host (защита от CSRF)
        proxy_redirect off;
        proxy_pass http://ksik_app;
    }
    location ~ ^/js/screens/teacher[A-Za-z0-9_-]*\.js$ {   # код кабинета — только по сессии преподавателя (решает сервер)
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header Host $http_host;
        proxy_pass http://ksik_app;
    }
    location = /robots.txt { return 200 "User-agent: *\nDisallow: /\n"; }
    location ~ /\. { deny all; }
    location / { try_files $uri $uri/ /index.html; }
}
server { listen 80; server_name ksik.<домен колледжа>; return 301 https://$host$request_uri; }
```
Служба systemd (по примеру из той же документации gunicorn): `Type=notify`, `ExecStart=/opt/ksik/venv/bin/gunicorn … server.wsgi:application`, `WorkingDirectory=/opt/ksik/app`, `User=ksik` (отдельный пользователь без входа), `EnvironmentFile=/etc/ksik/ksik.env` (права 600, владелец root; внутри `KSIK_SECRET=…`, `KSIK_DB=/var/lib/ksik/ksik.db`, `KSIK_TRUST_PROXY=1`), `UMask=0077`, `Restart=on-failure`; по желанию `ProtectSystem=strict`, `ReadWritePaths=/var/lib/ksik`, `NoNewPrivileges=yes`, `PrivateTmp=yes`. Если gunicorn слушает не сокет, а порт, — только `127.0.0.1`, чтобы никто не ходил к нему мимо nginx (gunicorn предупреждает о подделке `X-Forwarded-*` при прямом доступе).
uWSGI — тот же объект `server.wsgi:application`; конфигурацию брать из документации uWSGI под версию, которая стоит у ИТ.

## 5. Вариант: Apache + mod_wsgi
По «Quick Configuration Guide» mod_wsgi (modwsgi.readthedocs.io): режим демона, точка входа должна называться `application`.
```apache
<VirtualHost *:443>
    ServerName ksik.<домен колледжа>
    # SSLEngine on, SSLCertificateFile … — сертификат колледжа
    WSGIDaemonProcess ksik processes=2 threads=15 display-name=%{GROUP} user=ksik group=ksik
    WSGIProcessGroup ksik
    WSGIScriptAlias /api /opt/ksik/app/server/wsgi.py      # сервер собирает путь из SCRIPT_NAME + PATH_INFO
    <Directory /opt/ksik/app/server> <Files wsgi.py> Require all granted </Files> </Directory>
    DocumentRoot /opt/ksik/app/dist/college
    <Directory /opt/ksik/app/dist/college> Require all granted </Directory>
</VirtualHost>
```
Проще и надёжнее — `WSGIScriptAlias / /opt/ksik/app/server/wsgi.py`: тогда статику отдаёт сам сервер (папка `KSIK_STATIC`). Настройки — в `app/var/ksik.env` (SetEnv Apache попадает в окружение запроса, а не в `os.environ`). Проверить на пилоте, какой вариант примет ИТ.

## 6. Что попросить у ИТ колледжа
1. **ВМ Linux** в сети колледжа: 1–2 vCPU, 2 ГБ ОЗУ, 20 ГБ диска (оценка программиста: ~90 студентов, пик 1–2 запроса/с; фото и копии БД — сотни МБ).
2. **Python 3.11+** (лучше 3.13) с модулями `sqlite3` и `hashlib.scrypt` (OpenSSL) и SQLite ≥ 3.35 (DROP COLUMN в миграции v7); проверка: `python3 -c "import sqlite3, hashlib; print(sqlite3.sqlite_version); hashlib.scrypt(b'x', salt=b'y'*16, n=2**17, r=8, p=1, maxmem=256*1024*1024)"`.
3. **Поддомен** (например `ksik.<домен колледжа>`) и **HTTPS-сертификат** — без HTTPS не работают Secure-cookie.
4. **Какой веб-сервер у них уже стоит** (nginx или Apache) → п. 4 или п. 5; служба с автоперезапуском от отдельного пользователя.
5. **Резервные копии**: каждую ночь `python3 -m server.manage backup /путь/на/другом/диске --keep 30` (cron/systemd timer, см. §7а), копировать на сетевое хранилище; раз в месяц пробное восстановление. Копию делать и перед загрузкой нового банка/обновлением программы.
6. Доступ для обновлений (git pull + `npm run build:college` + `load-bank` + перезапуск службы).

## 7а. Резервное копирование
`python3 -m server.manage backup [ПАПКА] [--keep N]` — онлайн-копия (`sqlite3 Connection.backup`, работает при
открытой БД), проверка `PRAGMA integrity_check`, файл `.sha256` рядом, права 600 (папка 700), хранятся N последних
(по умолчанию 30). Пример cron пользователя `ksik` (каждую ночь в 02:30):
```cron
30 2 * * * cd /opt/ksik/app && set -a && . /etc/ksik/ksik.env && set +a && /usr/bin/python3 -m server.manage backup /mnt/backup/ksik --keep 30 >> /var/log/ksik-backup.log 2>&1
```
Восстановление: остановить службу → скопировать `ksik-ГГГГ-ММ-ДД-ЧЧММСС.db` на место `KSIK_DB` (права 600) → проверить
`sha256sum -c` → запустить. Копия содержит личные данные студентов и хеши паролей — хранить так же закрыто, как саму БД.
`KSIK_SECRET` в копии нет — хранить отдельно (без него нельзя проверить коды актов, если ключ выводился из секрета).

## 7. Персональные данные — только отметка
В БД хранятся ФИО, логин, группа, ответы, время, флаги поведения; e-mail, телефон и дату рождения не храним. IP-адрес
и грубая подпись устройства («Chrome · Windows») пишутся только в журнал событий входа (`audit_log`: неверный пароль,
блокировка, вход с нового места, лимиты, ссылки сброса) — их видит преподаватель своих групп в «Подозрительных входах»;
в таблице «где входил» адрес хранится как HMAC (не сам адрес). Это обработка персональных данных студентов: **нужно согласование с администрацией колледжа** (кто оператор, основания и согласия, где стоит сервер, срок хранения, удаление выпускников). Юридических выводов программист не делает. Технически есть: доступ преподавателя только к своим группам, необратимое удаление профилей (одиночно и массово, с записью в журнал без ФИО), блокировка, выгрузка CSV.

## 8. Безопасность, коротко
- Ключи ответов (`answer_json`) и имена целевых зон в ответы студенту не уходят никогда — это проверяют тесты (`tests/server/test_api.py`).
- Изменяющие запросы: заголовок `X-KSIK: 1` + `Origin` своего хоста + cookie `SameSite=Strict`.
- Пароли: **только** scrypt-хеши (n=2¹⁷, r=8, p=1 — 128 МиБ на проверку, минимум OWASP; соль 16 байт; старые хеши
  n=2¹⁴ пересчитываются при входе), 5 неверных → пауза 5 мин, одно сообщение на любой промах, лимиты 429. Сессия 8 ч,
  бездействие 2 ч, не больше 10 сессий на учётку; в БД — только SHA-256 токена; в cookie — только случайный id
  (`__Host-sid; Secure; HttpOnly; SameSite=Strict`), ни роли, ни логина. Если вход на паре заметно медленный (2 ГБ ОЗУ,
  30 входов разом) — уменьшить `security.SCRYPT_N` до 2¹⁶ (старые хеши проверяются по своим параметрам).
- Подозрительные входы (неверные пароли подряд, блокировка, вход с нового адреса/устройства, много логинов с одного
  адреса, лимиты, ссылки сброса, показанный вопрос капчи) — в `audit_log`, видны преподавателю: Кабинет → Ещё → «Подозрительные входы».
- **Капча (§26) — без внешних сервисов и без передачи данных третьим лицам.** При входе и регистрации браузер решает
  невидимую задачу (доказательство работы: SHA-256, `KSIK_POW_BITS`); при подозрении (много неудачных входов с адреса,
  3 неверных пароля подряд в учётку, недавняя блокировка, много регистраций с адреса) — вопрос «Отметь на фото: …» по
  нашим фото с проверенной разметкой, с текстовой альтернативой для экранного диктора. **Честно:** это замедляет скрипты,
  которые подбирают пароли или создают учётки тысячами, но не останавливает ИИ-агента в настоящем браузере (он решит и
  задачу, и вопрос). Главная защита от «нейросеть прошла за студента» — устный ответ (третья оценка, без него итога нет;
  «не ответил» — результаты главы аннулируются) и аттестация на паре по расписанию преподавателя.
- Роль проверяется на каждом запросе к `/api/t/…` (тест перебирает все маршруты); код кабинета студенту не отдаётся.
- Заголовки: CSP без `unsafe-inline` + Trusted Types, `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`,
  CORP/COOP `same-origin`, `Permissions-Policy`, `Referrer-Policy`, HSTS по HTTPS, `X-Robots-Tag: noindex`.
- Размер тела запроса ≤ 256 КБ (413), без `Content-Length` — 411; загрузки файлов в системе нет.
- SQL — только плейсхолдеры `?` (тест сверяет все f-строки с SQL с белым списком подстановок).
- Попытки и действия неизменяемы (триггеры SQLite); исключение — удаление профиля преподавателем. Журнал `audit_log` — только добавление.
- Технический лог (stderr службы) — без ответов и паролей.

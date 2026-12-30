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
`server.app` сам включает `KSIK_DEV=1`: cookie сессии называется `ksik_sid` и идёт без `Secure`, иначе браузер не сохранит её по `http://localhost`. В колледже `KSIK_DEV` **не ставить**: cookie будет `__Host-sid; Secure; HttpOnly; SameSite=Lax; Path=/` (MDN «Set-Cookie»: префикс `__Host-` — только HTTPS, без Domain, Path=/).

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

Студенты: регистрируются сами (группа + ФИО + логин + пароль; выключить — `KSIK_REGISTRATION=0`) или их создаёт преподаватель в кабинете (логин `ivanov.ii`, пароль 8 символов). **Вход — логин + пароль** (группа только при регистрации), логин уникален для всех.

**Миграция БД v1 → v2** (23.12.2026) применяется сама при первом запуске (`PRAGMA user_version`). Если в старой БД один логин встречается в разных группах, миграция не применяется целиком и пишет в лог, какие логины совпали: переименуйте `set-login` или `fix-logins`, затем `init-db`. Перед миграцией — `backup`.

**Пароли студентов (решение по правке заказчика «препод может видеть пароль»).** Пароль, который задал преподаватель (при создании студента или «Задать пароль» в карточке — свой или сгенерированный, 8 символов без похожих букв), хранится ещё и открытым текстом в поле `user.teacher_pw` и показывается преподавателю в карточке студента — чтобы напомнить, если студент забыл. Студенту при входе с таким паролем предлагают сменить его (не обязательно). Как только студент сменил пароль сам, `teacher_pw` стирается, а пароль студента хранится только как scrypt-хеш и не виден никому, в том числе преподавателю и администратору; если забыл — преподаватель задаёт новый и видит его. Кто и когда задал пароль или правил данные студента — в `audit_log` (сам пароль в журнал не пишется). Следствие: файл БД и её копии содержат ещё не сменённые пароли от преподавателя — хранить копии так же закрыто, как саму БД.

**Оценки** считаются при каждом запросе по правилам из `server/config.py` (пороги 90/75/60 % → 5/4/3, допуск по аттестации 80 %, итог главы — среднее). Поменять: отредактировать файл и перезапустить службу. Ручная итоговая оценка преподавателя хранится отдельно (`grade_override`) и правилом не пересчитывается.

## 3. Настройки (переменные окружения или файл `app/var/ksik.env`, строки `КЛЮЧ=значение`)
| Переменная | По умолчанию | Зачем |
|---|---|---|
| `KSIK_DB` | `app/var/ksik.db` | файл БД (папка должна быть доступна на запись пользователю службы) |
| `KSIK_STATIC` | `app/dist/college` | сборка клиента, если статику отдаёт сам сервер |
| `KSIK_ACT_KEY` | случайный, хранится в БД (`setting`) | ключ HMAC кодов актов. Задать явно и хранить отдельно от копий БД — тогда копия БД не позволяет подделать акт |
| `KSIK_SALT` | случайная, в БД | соль вариантов студентов (вариант запоминается при первом входе в главу) |
| `KSIK_REGISTRATION` | `1` | `0` — регистрация закрыта, логины выдаёт преподаватель |
| `KSIK_TZ_OFFSET_MIN` | `180` | часовой пояс дат в CSV (Москва, UTC+3). API отдаёт время в UTC |

## 4. В колледже: nginx + gunicorn (рекомендуется)
Схема: nginx принимает HTTPS, отдаёт статику (`dist/college`) и проксирует `/api/` в gunicorn через unix-сокет.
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
    location /api/ {
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Host $http_host;      # обязательно: сервер сверяет Origin с Host (защита от CSRF)
        proxy_redirect off;
        proxy_pass http://ksik_app;
        client_max_body_size 300k;
    }
    location / { try_files $uri $uri/ /index.html; }
}
server { listen 80; server_name ksik.<домен колледжа>; return 301 https://$host$request_uri; }
```
Служба systemd (по примеру из той же документации gunicorn): `Type=notify`, `ExecStart=/opt/ksik/venv/bin/gunicorn … server.wsgi:application`, `WorkingDirectory=/opt/ksik/app`, `User=ksik` (отдельный пользователь без входа), `Environment=KSIK_DB=/var/lib/ksik/ksik.db`, `Restart=on-failure`. Если gunicorn слушает не сокет, а порт, — только `127.0.0.1`, чтобы никто не ходил к нему мимо nginx (gunicorn предупреждает о подделке `X-Forwarded-*` при прямом доступе).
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
2. **Python 3.11+** (лучше 3.13) с модулями `sqlite3` и `hashlib.scrypt` (OpenSSL); проверка: `python3 -c "import sqlite3, hashlib; hashlib.scrypt(b'x', salt=b'y'*16, n=2**14, r=8, p=1)"`.
3. **Поддомен** (например `ksik.<домен колледжа>`) и **HTTPS-сертификат** — без HTTPS не работают Secure-cookie.
4. **Какой веб-сервер у них уже стоит** (nginx или Apache) → п. 4 или п. 5; служба с автоперезапуском от отдельного пользователя.
5. **Резервные копии**: каждую ночь `python3 -m server.manage backup /путь/на/другом/диске` (cron/systemd timer), хранить 14 ежедневных + 8 еженедельных + конец семестра, копировать на сетевое хранилище; раз в месяц пробное восстановление. Копию делать и перед загрузкой нового банка/обновлением программы.
6. Доступ для обновлений (git pull + `npm run build:college` + `load-bank` + перезапуск службы).

## 7. Персональные данные — только отметка
В БД хранятся ФИО, логин, группа, ответы, время, флаги поведения; e-mail, телефон и дату рождения не храним, IP — нет (только в логах веб-сервера). Это обработка персональных данных студентов: **нужно согласование с администрацией колледжа** (кто оператор, основания и согласия, где стоит сервер, срок хранения, удаление выпускников). Юридических выводов программист не делает. Технически есть: доступ преподавателя только к своим группам, необратимое удаление профилей (одиночно и массово, с записью в журнал без ФИО), блокировка, выгрузка CSV.

## 8. Безопасность, коротко
- Ключи ответов (`answer_json`) и имена целевых зон в ответы студенту не уходят никогда — это проверяют тесты (`tests/server/test_api.py`).
- Изменяющие запросы: заголовок `X-KSIK: 1` + `Origin` своего хоста + cookie `SameSite=Lax`.
- Пароли: scrypt (n=2¹⁴, r=8, p=1, соль 16 байт), 5 неверных → пауза 5 мин, одно сообщение на любой промах. Исключение по решению заказчика — несменённый пароль от преподавателя (`teacher_pw`, см. §2). Сессия 8 ч, бездействие 2 ч; в БД — только SHA-256 токена.
- Попытки и действия неизменяемы (триггеры SQLite); исключение — удаление профиля преподавателем. Журнал `audit_log` — только добавление.
- Технический лог (stderr службы) — без ответов и паролей.

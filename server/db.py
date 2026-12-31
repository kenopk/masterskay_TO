"""SQLite: схема и подключение (CONTRACT.md §5, architecture.md §5.3).

Правила (docs.python.org/3/library/sqlite3.html, sqlite.org/wal.html):
- одно соединение на запрос/поток; только плейсхолдеры `?`/`:name` — никакой подстановки строк;
- journal_mode=WAL (читатели не ждут писателя), foreign_keys=ON, busy_timeout 5 с;
- attempt и action не изменяются и не удаляются; сброс = run.archived = 1.
Версия схемы — PRAGMA user_version; миграции добавляются в MIGRATIONS (SQL-строка или функция).
v1 правилась на месте до первого развёртывания (22.12.2026, §11 заказчика); v2 — первая настоящая миграция
(23.12.2026, §12: логин уникален глобально, пароль от преподавателя, ручная оценка главы);
v3 — черновики ответов и время на выполнение (23.12.2026, §13);
v4 — без повторов фото, «Пройти работу заново», расписание открытия работ (23.12.2026, §14);
v5 — закрытие работы на 80 %, совпадения неверных ответов (29.12.2026, §17);
v6 — мягкое удаление студента, корзина и восстановление (30.12.2026, §19);
v7 — раунд «безопасность» (30.12.2026, §22): открытый пароль от преподавателя стёрт и столбец удалён (только scrypt-хеш),
одноразовые ссылки сброса (в БД — SHA-256 токена), счётчики лимитов, «где входил» (HMAC адреса);
v8 — место флага (task_key, task_no — номер задания как у студента) и вид «возможный скриншот» (31.12.2026, §25).
Файл БД создаётся с правами 600 (папка — 700), secure_delete=ON: удалённые данные затираются нулями.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.environ.get("KSIK_DB", Path(__file__).resolve().parent.parent / "var" / "ksik.db"))

SCHEMA_V1 = r"""
-- ---------- контент (загружается из dist/bank, версия неизменяема) ----------
CREATE TABLE bank_version (
  id INTEGER PRIMARY KEY, label TEXT NOT NULL UNIQUE, loaded_at TEXT NOT NULL, sha256 TEXT NOT NULL,
  is_current INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE photo (
  bank_version_id INTEGER NOT NULL REFERENCES bank_version(id), id TEXT NOT NULL,
  public_json TEXT NOT NULL,            -- PhotoView без зон
  zones_json TEXT NOT NULL,             -- зоны с именами — только сервер/преподаватель
  PRIMARY KEY (bank_version_id, id)
);
CREATE TABLE task (
  bank_version_id INTEGER NOT NULL REFERENCES bank_version(id), key TEXT NOT NULL,  -- ch1/wo-1.3/t2
  chapter_id TEXT NOT NULL, work_order_id TEXT, type TEXT NOT NULL, engine TEXT NOT NULL,
  meta_json TEXT NOT NULL,              -- no, level, pk, title, sub, lecture
  PRIMARY KEY (bank_version_id, key)
);
CREATE TABLE item (                     -- экземпляр задания
  bank_version_id INTEGER NOT NULL, task_key TEXT NOT NULL, instance_no INTEGER NOT NULL,
  photo_id TEXT, public_json TEXT NOT NULL, answer_json TEXT NOT NULL,   -- answer_json НИКОГДА не уходит студенту
  PRIMARY KEY (bank_version_id, task_key, instance_no),
  FOREIGN KEY (bank_version_id, task_key) REFERENCES task(bank_version_id, key)
);
CREATE TABLE variant_map (
  bank_version_id INTEGER NOT NULL, task_key TEXT NOT NULL,
  variant INTEGER NOT NULL CHECK (variant BETWEEN 1 AND 100), instance_no INTEGER NOT NULL,
  PRIMARY KEY (bank_version_id, task_key, variant)
);
CREATE TABLE structure (                -- главы, участки, работы, пулы из bank.public.json
  bank_version_id INTEGER PRIMARY KEY REFERENCES bank_version(id), chapters_json TEXT NOT NULL
);

-- ---------- люди и доступ ----------
CREATE TABLE study_group (               -- имя NN-NN (CONTRACT §11.1)
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, specialty TEXT NOT NULL DEFAULT '09.02.01', start_year INTEGER,
  created_at TEXT
);
CREATE TABLE user (
  id INTEGER PRIMARY KEY, login TEXT NOT NULL COLLATE NOCASE,
  role TEXT NOT NULL CHECK (role IN ('student','teacher','admin')),
  group_id INTEGER REFERENCES study_group(id),   -- текущая группа студента; NULL у преподавателя/админа
  last_name TEXT NOT NULL, first_name TEXT NOT NULL, middle_name TEXT,
  pw_hash TEXT NOT NULL,                -- scrypt$n$r$p$salt_b64$hash_b64
  must_change_pw INTEGER NOT NULL DEFAULT 1,
  failed_logins INTEGER NOT NULL DEFAULT 0, locked_until TEXT,
  created_at TEXT NOT NULL, archived_at TEXT, last_login_at TEXT,
  blocked_at TEXT, blocked_by INTEGER,  -- §11.5: заблокирован (вход запрещён, данные целы)
  CHECK ((role = 'student') = (group_id IS NOT NULL))
);
-- логин уникален внутри группы (у сотрудников — среди сотрудников), без учёта регистра (COLLATE NOCASE столбца)
CREATE UNIQUE INDEX user_login_scope ON user(ifnull(group_id, 0), login);
CREATE INDEX user_group ON user(group_id);
CREATE TABLE setting (key TEXT PRIMARY KEY, value TEXT NOT NULL);   -- соль курса, ключ актов
CREATE TABLE purge_user (user_id INTEGER PRIMARY KEY);              -- живёт только внутри транзакции удаления
CREATE TABLE enrollment (
  user_id INTEGER NOT NULL REFERENCES user(id), group_id INTEGER NOT NULL REFERENCES study_group(id),
  from_date TEXT NOT NULL, to_date TEXT, PRIMARY KEY (user_id, group_id, from_date)
);
CREATE TABLE teacher_group (
  teacher_id INTEGER NOT NULL REFERENCES user(id), group_id INTEGER NOT NULL REFERENCES study_group(id),
  chapters TEXT NOT NULL DEFAULT '*',   -- '*' или 'ch1,ch2'
  PRIMARY KEY (teacher_id, group_id)
);
CREATE TABLE session (
  token_sha256 TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES user(id),
  created_at TEXT NOT NULL, last_seen TEXT NOT NULL, expires_at TEXT NOT NULL, device_hint TEXT
);
CREATE TABLE variant_assignment (
  user_id INTEGER NOT NULL REFERENCES user(id), chapter_id TEXT NOT NULL,
  variant INTEGER NOT NULL CHECK (variant BETWEEN 1 AND 100), assigned_by INTEGER REFERENCES user(id), at TEXT NOT NULL,
  PRIMARY KEY (user_id, chapter_id)
);

-- ---------- прохождение и ответы ----------
CREATE TABLE run (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES user(id),
  bank_version_id INTEGER NOT NULL REFERENCES bank_version(id),
  mode TEXT NOT NULL CHECK (mode IN ('train','endless','exam')),
  chapter_id TEXT NOT NULL, work_order_id TEXT, round_no INTEGER NOT NULL DEFAULT 1,
  variant INTEGER NOT NULL, started_at TEXT NOT NULL, closed_at TEXT,
  status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress','closed')),
  first_try_pct REAL, archived INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE queue (                    -- очередь заданий run: порядок, возвраты другим вариантом
  run_id INTEGER NOT NULL REFERENCES run(id), pos INTEGER NOT NULL,
  task_key TEXT NOT NULL, variant INTEGER NOT NULL, is_return INTEGER NOT NULL DEFAULT 0,
  done INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (run_id, pos)
);
CREATE TABLE attempt (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES run(id), user_id INTEGER NOT NULL REFERENCES user(id),
  queue_pos INTEGER NOT NULL, task_key TEXT NOT NULL, instance_no INTEGER NOT NULL, variant INTEGER NOT NULL,
  attempt_no INTEGER NOT NULL, is_return INTEGER NOT NULL DEFAULT 0, hint_level INTEGER NOT NULL DEFAULT 0,
  shown_at TEXT NOT NULL, first_action_ms INTEGER, answered_at TEXT,
  response_json TEXT, result TEXT CHECK (result IN ('correct','wrong','partial')), score REAL,
  error_code TEXT, feedback_json TEXT,  -- feedback_json: сохранённый AnswerResult (без run) для идемпотентного повтора
  inspected_json TEXT,                  -- diag: осмотренные точки (по POST inspect)
  marks_json TEXT                       -- find: зона каждой отметки ответа [{index, x, y, zoneId}]
);
CREATE TABLE action (
  attempt_id INTEGER NOT NULL REFERENCES attempt(id), seq INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('click','unmark','assign','select','input','zoom','inspect')),
  t_ms INTEGER NOT NULL, x REAL, y REAL, zoom REAL, zone_id TEXT, data_json TEXT,
  PRIMARY KEY (attempt_id, seq)
);
CREATE TABLE flag (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES user(id), run_id INTEGER REFERENCES run(id),
  attempt_id INTEGER REFERENCES attempt(id),
  kind TEXT NOT NULL CHECK (kind IN ('tab_hidden','copy','paste','too_fast','spray','same_errors','two_devices')),
  at TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 1, details_json TEXT
);
CREATE TABLE exam (
  id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES study_group(id), chapter_id TEXT NOT NULL,
  teacher_id INTEGER NOT NULL REFERENCES user(id), code_sha256 TEXT NOT NULL UNIQUE,
  opens_at TEXT NOT NULL, closes_at TEXT NOT NULL, max_attempts INTEGER NOT NULL DEFAULT 1,
  time_factor REAL NOT NULL DEFAULT 1.0
);
CREATE TABLE exam_attempt (
  id INTEGER PRIMARY KEY, exam_id INTEGER NOT NULL REFERENCES exam(id), user_id INTEGER NOT NULL REFERENCES user(id),
  run_id INTEGER NOT NULL REFERENCES run(id), started_at TEXT NOT NULL, finished_at TEXT,
  score_pct REAL, passed INTEGER, act_code TEXT UNIQUE, oral_ok INTEGER, oral_by INTEGER REFERENCES user(id),
  oral_comment TEXT
);
CREATE TABLE progress (                 -- сводка для таблицы группы (К2), пересчитывается при ответе
  user_id INTEGER NOT NULL REFERENCES user(id), work_order_id TEXT NOT NULL,
  status TEXT NOT NULL, correct INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL DEFAULT 0,
  first_try_pct REAL, closed_at TEXT, returns INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL, PRIMARY KEY (user_id, work_order_id)
);
CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor_id INTEGER, action TEXT NOT NULL, target TEXT, details_json TEXT
);

CREATE INDEX attempt_user_time ON attempt(user_id, answered_at);
CREATE INDEX attempt_task ON attempt(task_key);
CREATE INDEX attempt_run ON attempt(run_id, queue_pos);
CREATE INDEX run_user ON run(user_id, mode, archived);
CREATE INDEX progress_wo ON progress(work_order_id);
CREATE INDEX flag_user ON flag(user_id, at);
CREATE INDEX session_user ON session(user_id);
CREATE INDEX exam_attempt_user ON exam_attempt(user_id, exam_id);
CREATE INDEX queue_run ON queue(run_id, done, pos);

-- запрет правки/удаления ответов (журнал неизменяем). Единственное исключение — удаление профиля
-- преподавателем (§11.4): id студента кладётся в purge_user внутри той же транзакции.
CREATE TRIGGER attempt_no_delete BEFORE DELETE ON attempt
  WHEN OLD.user_id NOT IN (SELECT user_id FROM purge_user)
  BEGIN SELECT RAISE(ABORT, 'attempt is append-only'); END;
CREATE TRIGGER attempt_answered_frozen BEFORE UPDATE ON attempt WHEN OLD.answered_at IS NOT NULL
  BEGIN SELECT RAISE(ABORT, 'answered attempt is immutable'); END;
CREATE TRIGGER action_no_update BEFORE UPDATE ON action BEGIN SELECT RAISE(ABORT, 'action is append-only'); END;
CREATE TRIGGER action_no_delete BEFORE DELETE ON action
  WHEN NOT EXISTS (SELECT 1 FROM attempt a JOIN purge_user p ON p.user_id = a.user_id WHERE a.id = OLD.attempt_id)
  BEGIN SELECT RAISE(ABORT, 'action is append-only'); END;
CREATE TRIGGER audit_no_change BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""

class MigrationConflict(RuntimeError):
    """Миграцию нельзя применить без решения человека (например, одинаковые логины в разных группах)."""


# ---------- v2 (23.12.2026, CONTRACT §12): вход без группы, пароль от преподавателя, ручная оценка ----------
SCHEMA_V2 = r"""
DROP INDEX user_login_scope;
-- логин уникален глобально (студенты и сотрудники), без учёта регистра: столбец login объявлен COLLATE NOCASE
CREATE UNIQUE INDEX user_login ON user(login);
-- пароль, заданный преподавателем: виден преподавателю, пока студент не сменит пароль сам (тогда NULL).
-- Пароль, выбранный студентом, хранится только как scrypt-хеш в pw_hash.
ALTER TABLE user ADD COLUMN teacher_pw TEXT;
ALTER TABLE user ADD COLUMN teacher_pw_by INTEGER;
ALTER TABLE user ADD COLUMN teacher_pw_at TEXT;
-- итоговая оценка главы, выставленная преподавателем вручную (после устной защиты)
CREATE TABLE grade_override (
  user_id INTEGER NOT NULL REFERENCES user(id), chapter_id TEXT NOT NULL,
  grade INTEGER NOT NULL CHECK (grade BETWEEN 2 AND 5), comment TEXT,
  set_by INTEGER, set_at TEXT NOT NULL, PRIMARY KEY (user_id, chapter_id)
);
"""


def login_conflicts(con: sqlite3.Connection) -> list[tuple[str, list[tuple[int, str]]]]:
    """Логины, которые совпадают без учёта регистра у разных людей: [(логин, [(id, группа|«сотрудник»)])]."""
    rows = con.execute("SELECT u.id, u.login, g.name AS gname FROM user u LEFT JOIN study_group g ON g.id = u.group_id "
                       "WHERE lower(u.login) IN (SELECT lower(login) FROM user GROUP BY lower(login) HAVING COUNT(*) > 1) "
                       "ORDER BY lower(u.login), u.id").fetchall()
    out: dict[str, list] = {}
    for r in rows:
        out.setdefault(r["login"].lower(), []).append((r["id"], r["gname"] or "сотрудник"))
    return list(out.items())


def migrate_v2(con: sqlite3.Connection) -> None:
    conflicts = login_conflicts(con)
    if conflicts:
        lines = "; ".join(f"«{lg}»: " + ", ".join(f"id {i} ({g})" for i, g in who) for lg, who in conflicts)
        raise MigrationConflict(
            "Миграция БД v1→v2 не применена: логин теперь уникален для всех, а эти логины повторяются — "
            f"{lines}. Переименуйте: python3 -m server.manage set-login <id> <новый_логин> "
            "(или fix-logins — добавит к повторам номер группы), затем запустите снова.")
    for stmt in [x.strip() for x in SCHEMA_V2.split(";")]:
        body = "\n".join(ln for ln in stmt.splitlines() if not ln.strip().startswith("--")).strip()
        if body:
            con.execute(body)


# ---------- v3 (23.12.2026, CONTRACT §13): черновики ответов, навигация Назад/Вперёд, время на выполнение ----------
SCHEMA_V3 = r"""
-- черновик ответа: выбран, но ещё не проверен (работа) / не сдан (аттестация). Один на попытку, после ответа удаляется.
CREATE TABLE answer_draft (
  attempt_id INTEGER PRIMARY KEY REFERENCES attempt(id),
  response_json TEXT NOT NULL, saved_at TEXT NOT NULL
);
-- лимит времени: на работу (kind 'wo', target = id работы) или на аттестацию главы (kind 'exam', target = id главы).
-- group_id — для группы, group_id NULL + teacher_id — «для всех моих групп» (по умолчанию, групповое значение главнее).
CREATE TABLE time_limit (
  id INTEGER PRIMARY KEY,
  group_id INTEGER REFERENCES study_group(id),
  teacher_id INTEGER REFERENCES user(id),
  kind TEXT NOT NULL CHECK (kind IN ('wo','exam')),
  target TEXT NOT NULL,
  minutes INTEGER NOT NULL CHECK (minutes BETWEEN 1 AND 600),
  set_by INTEGER, set_at TEXT NOT NULL,
  CHECK ((group_id IS NULL) = (teacher_id IS NOT NULL))
);
CREATE UNIQUE INDEX time_limit_key ON time_limit(ifnull(group_id, 0), ifnull(teacher_id, 0), kind, target);
-- отсчёт времени прохождения: начат при первом открытии под лимитом, limit_min обновляется, пока run открыт,
-- и замораживается при закрытии, time_up_at — когда сервер впервые увидел, что время вышло
ALTER TABLE run ADD COLUMN timer_started_at TEXT;
ALTER TABLE run ADD COLUMN limit_min INTEGER;
ALTER TABLE run ADD COLUMN time_up_at TEXT;
-- ответ дан после срока (работа не блокируется, ответ помечается)
ALTER TABLE attempt ADD COLUMN after_deadline INTEGER NOT NULL DEFAULT 0;
-- аттестация сдана сервером автоматически по истечении времени
ALTER TABLE exam_attempt ADD COLUMN auto_finished INTEGER NOT NULL DEFAULT 0;
"""


def migrate_v3(con: sqlite3.Connection) -> None:
    _exec_script(con, SCHEMA_V3)


def _exec_script(con: sqlite3.Connection, script: str) -> None:
    for stmt in [x.strip() for x in script.split(";")]:
        body = "\n".join(ln for ln in stmt.splitlines() if not ln.strip().startswith("--")).strip()
        if body:
            con.execute(body)


# ---------- v4 (23.12.2026, CONTRACT §14): без повторов фото, перепрохождение работы, расписание открытия работ ----------
SCHEMA_V4 = r"""
-- какие фото студент уже видел (любое задание, любое прохождение, возвраты, аттестация), last_at — последний показ
CREATE TABLE photo_seen (
  user_id INTEGER NOT NULL REFERENCES user(id), photo_id TEXT NOT NULL,
  first_at TEXT NOT NULL, last_at TEXT NOT NULL, times INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (user_id, photo_id)
);
CREATE INDEX photo_seen_last ON photo_seen(user_id, last_at);
-- 1 — невиденных фото в пуле задания не осталось, выдано наименее давно показанное (отчёт преподавателю)
ALTER TABLE attempt ADD COLUMN photo_repeat INTEGER NOT NULL DEFAULT 0;
-- номер прохождения работы: 1 — первое (идёт в журнал), 2.. — «Пройти заново»
ALTER TABLE run ADD COLUMN pass_no INTEGER NOT NULL DEFAULT 1;
-- расписание: работа (kind 'wo', target = id работы) или аттестация главы (kind 'exam', target = id главы).
-- state: open — открыт сразу, date — откроется opens_at, closed — закрыт, closes_at — необязательная дата закрытия.
-- group_id — для группы, group_id NULL + teacher_id — «для всех моих групп» (групповое главнее).
CREATE TABLE schedule (
  id INTEGER PRIMARY KEY,
  group_id INTEGER REFERENCES study_group(id),
  teacher_id INTEGER REFERENCES user(id),
  kind TEXT NOT NULL CHECK (kind IN ('wo','exam')),
  target TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('open','date','closed')),
  opens_at TEXT, closes_at TEXT,
  set_by INTEGER, set_at TEXT NOT NULL,
  CHECK ((group_id IS NULL) = (teacher_id IS NOT NULL)),
  CHECK (state <> 'date' OR opens_at IS NOT NULL)
);
CREATE UNIQUE INDEX schedule_key ON schedule(ifnull(group_id, 0), ifnull(teacher_id, 0), kind, target);
-- сколько раз можно «Пройти работу заново» (по умолчанию config.RETAKES_DEFAULT)
CREATE TABLE retake_limit (
  id INTEGER PRIMARY KEY,
  group_id INTEGER REFERENCES study_group(id),
  teacher_id INTEGER REFERENCES user(id),
  value INTEGER NOT NULL CHECK (value BETWEEN 0 AND 10),
  set_by INTEGER, set_at TEXT NOT NULL,
  CHECK ((group_id IS NULL) = (teacher_id IS NOT NULL))
);
CREATE UNIQUE INDEX retake_limit_key ON retake_limit(ifnull(group_id, 0), ifnull(teacher_id, 0));
"""


def migrate_v4(con: sqlite3.Connection) -> None:
    _exec_script(con, SCHEMA_V4)
    # уже показанные фото — из прежних попыток (экземпляр → фото по таблице item той версии банка)
    con.execute("INSERT INTO photo_seen(user_id, photo_id, first_at, last_at, times) "
                "SELECT a.user_id, i.photo_id, MIN(a.shown_at), MAX(a.shown_at), COUNT(DISTINCT a.run_id || ':' || a.queue_pos) "
                "FROM attempt a JOIN run r ON r.id = a.run_id JOIN item i ON i.bank_version_id = r.bank_version_id "
                "AND i.task_key = a.task_key AND i.instance_no = a.instance_no WHERE i.photo_id IS NOT NULL "
                "GROUP BY a.user_id, i.photo_id")


# ---------- v5 (29.12.2026, CONTRACT §17): закрытие работы на 80 %, журнал открытий, совпадения неверных ответов ----------
SCHEMA_V5 = r"""
-- преподаватель снова открыл закрытую (≥ 80 %) работу студенту: даёт ещё одно прохождение, журнал только добавляется
CREATE TABLE wo_reopen (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES user(id),
  wo_id TEXT NOT NULL,
  teacher_id INTEGER REFERENCES user(id),
  at TEXT NOT NULL,
  score_pct INTEGER,
  last_run_id INTEGER,    -- последнее прохождение на момент открытия: закрывают снова только прохождения после него
  reason TEXT             -- необязательная причина («пересдача по просьбе», «подозрение на списывание»)
);
CREATE INDEX wo_reopen_user ON wo_reopen(user_id, wo_id);
-- подпись ответа (одинаковый ответ = одинаковая подпись, без верного ответа) — для поиска совпадений неверных ответов
ALTER TABLE attempt ADD COLUMN answer_sig TEXT;
CREATE INDEX attempt_sig ON attempt(task_key, instance_no, answer_sig);
"""


def migrate_v5(con: sqlite3.Connection) -> None:
    _exec_script(con, SCHEMA_V5)


# ---------- v6 (30.12.2026, CONTRACT §19): мягкое удаление студента (корзина «Удалённые студенты») ----------
SCHEMA_V6 = r"""
-- удалён преподавателем: вход запрещён, в списках и статистике не виден, все данные целы (NULL — не удалён).
-- «Восстановить» обнуляет оба поля, «Удалить навсегда» — прежнее каскадное удаление (purge_user).
ALTER TABLE user ADD COLUMN deleted_at TEXT;
ALTER TABLE user ADD COLUMN deleted_by INTEGER;
CREATE INDEX user_deleted ON user(deleted_at);
"""


def migrate_v6(con: sqlite3.Connection) -> None:
    _exec_script(con, SCHEMA_V6)


# ---------- v7 (30.12.2026, CONTRACT §22): только хеши паролей, ссылки сброса, лимиты, «где входил» ----------
SCHEMA_V7 = r"""
-- неудачные входы подряд (до успешного): для события «вход после нескольких неверных паролей»
ALTER TABLE user ADD COLUMN fails_streak INTEGER NOT NULL DEFAULT 0;
-- одноразовая ссылка сброса пароля: в БД только SHA-256 токена (сам токен показан преподавателю один раз)
CREATE TABLE password_reset (
  token_sha256 TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES user(id),
  created_by INTEGER REFERENCES user(id), created_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
CREATE INDEX password_reset_user ON password_reset(user_id);
-- счётчики лимитов (фиксированное окно), общие для всех процессов сервера
CREATE TABLE rate_counter (
  key TEXT NOT NULL, window_start INTEGER NOT NULL, count INTEGER NOT NULL, PRIMARY KEY (key, window_start)
) WITHOUT ROWID;
CREATE INDEX rate_counter_window ON rate_counter(window_start);
-- где входил: HMAC адреса + отпечаток User-Agent (не сам адрес) — для события «вход с нового места»
CREATE TABLE login_seen (
  user_id INTEGER NOT NULL REFERENCES user(id), place TEXT NOT NULL, device TEXT NOT NULL,
  first_at TEXT NOT NULL, last_at TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (user_id, place, device)
);
CREATE INDEX audit_action_at ON audit_log(action, at);
CREATE INDEX audit_target ON audit_log(target);
CREATE INDEX session_expires ON session(expires_at);
"""


def migrate_v7(con: sqlite3.Connection) -> None:
    """Пароль от преподавателя хранился открыто (§12.2, решение 23.12) — теперь только хеш: pw_hash уже содержит
    scrypt-хеш того же пароля (create_student/_set_teacher_password хешировали его), поэтому открытый текст просто
    стирается и столбец удаляется. Кто и когда задал пароль (teacher_pw_by/at) остаётся — это не секрет."""
    con.execute("PRAGMA secure_delete = ON")
    cols = [r[1] for r in con.execute("PRAGMA table_info(user)")]
    if "teacher_pw" in cols:
        n = con.execute("SELECT COUNT(*) FROM user WHERE teacher_pw IS NOT NULL").fetchone()[0]
        con.execute("UPDATE user SET teacher_pw = NULL")
        con.execute("ALTER TABLE user DROP COLUMN teacher_pw")   # SQLite ≥ 3.35 (sqlite.org/lang_altertable.html)
        if n:
            con.execute("INSERT INTO audit_log(at, actor_id, action, target, details_json) VALUES "
                        "(strftime('%Y-%m-%dT%H:%M:%SZ','now'), NULL, 'migrate_v7_plain_pw_erased', NULL, ?)",
                        (f'{{"count":{int(n)}}}',))
    _exec_script(con, SCHEMA_V7)


# ---------- v8 (31.12.2026, CONTRACT §25): место флага (номер задания как у студента), вид «возможный скриншот» ----------
SCHEMA_V8 = r"""
-- CHECK вида в SQLite не меняется на месте — таблица пересобирается (sqlite.org/lang_altertable.html, «other kinds of
-- table schema changes»), данные и id переносятся как есть.
CREATE TABLE flag_v8 (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES user(id), run_id INTEGER REFERENCES run(id),
  attempt_id INTEGER REFERENCES attempt(id),
  kind TEXT NOT NULL CHECK (kind IN ('tab_hidden','copy','paste','too_fast','spray','same_errors','two_devices','screenshot')),
  at TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 1, details_json TEXT,
  task_key TEXT,                                                       -- задание (ch1/wo-1.9/t15), NULL — неизвестно
  task_no INTEGER CHECK (task_no IS NULL OR task_no BETWEEN 1 AND 100000)  -- номер задания в прохождении, как у студента
);
INSERT INTO flag_v8(id, user_id, run_id, attempt_id, kind, at, count, details_json)
  SELECT id, user_id, run_id, attempt_id, kind, at, count, details_json FROM flag;
DROP TABLE flag;
ALTER TABLE flag_v8 RENAME TO flag;
CREATE INDEX flag_user ON flag(user_id, at);
CREATE INDEX flag_run ON flag(run_id, kind, at);
"""


def migrate_v8(con: sqlite3.Connection) -> None:
    """Пересборка flag + место у старых флагов, где оно однозначно: у флага есть попытка → её задание и номер в том
    прохождении (как play.slot_keys). Флаги без попытки остаются «место неизвестно»."""
    _exec_script(con, SCHEMA_V8)
    cache: dict = {}
    rows = con.execute("SELECT f.id, a.run_id, a.task_key FROM flag f JOIN attempt a ON a.id = f.attempt_id").fetchall()
    for r in rows:
        keys = cache.get(r["run_id"])
        if keys is None:
            q = con.execute("SELECT task_key, is_return FROM queue WHERE run_id = ? ORDER BY pos", (r["run_id"],)).fetchall()
            keys = cache[r["run_id"]] = list(dict.fromkeys(x["task_key"] for x in q if not x["is_return"]))
        no = keys.index(r["task_key"]) + 1 if r["task_key"] in keys else None
        con.execute("UPDATE flag SET task_key = ?, task_no = ?, run_id = COALESCE(run_id, ?) WHERE id = ?",
                    (r["task_key"], no, r["run_id"], r["id"]))


# ---------- v9 (31.12.2026, CONTRACT §26): аттестация по расписанию без кода, устная оценка, капча ----------
SCHEMA_V9 = r"""
-- exam больше не хранит код: окно аттестации задаёт преподаватель расписанием (schedule, kind 'exam'). Строка exam —
-- «сессия»: группа × глава × момент открытия (opens_at), одна попытка студента на сессию. closes_at — необязательный.
CREATE TABLE exam_v9 (
  id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES study_group(id), chapter_id TEXT NOT NULL,
  teacher_id INTEGER REFERENCES user(id), opens_at TEXT NOT NULL, closes_at TEXT,
  max_attempts INTEGER NOT NULL DEFAULT 1, time_factor REAL NOT NULL DEFAULT 1.0
);
INSERT INTO exam_v9(id, group_id, chapter_id, teacher_id, opens_at, closes_at, max_attempts, time_factor)
  SELECT id, group_id, chapter_id, teacher_id, opens_at, closes_at, max_attempts, time_factor FROM exam;
DROP TABLE exam;
ALTER TABLE exam_v9 RENAME TO exam;
CREATE INDEX exam_window ON exam(group_id, chapter_id, opens_at);

-- устный ответ по главе — третья оценка (лабы, аттестация, устно). entered_pct — что ввёл преподаватель (0..100),
-- учитывается не выше меньшей из оценок за лабы и аттестацию (считается при каждом запросе, server/grading.py)
-- no_answer = 1 — «не ответил»: все результаты по главе аннулируются (данные не удаляются, снять — удалить строку).
CREATE TABLE oral_grade (
  user_id INTEGER NOT NULL REFERENCES user(id), chapter_id TEXT NOT NULL,
  entered_pct INTEGER CHECK (entered_pct IS NULL OR entered_pct BETWEEN 0 AND 100),
  no_answer INTEGER NOT NULL DEFAULT 0 CHECK (no_answer IN (0, 1)),
  comment TEXT, set_by INTEGER REFERENCES user(id), set_at TEXT NOT NULL,
  PRIMARY KEY (user_id, chapter_id),
  CHECK (no_answer = 1 OR entered_pct IS NOT NULL)
);

-- капча без внешних сервисов: одноразовые вызовы (доказательство работы + вопрос по фото при подозрении).
-- id — SHA-256 токена (сам токен только у браузера), answer_json — зоны/ответ вопроса (никогда не уходит в браузер).
CREATE TABLE challenge (
  id TEXT PRIMARY KEY, purpose TEXT NOT NULL CHECK (purpose IN ('login','register')),
  bits INTEGER NOT NULL, question_json TEXT, answer_json TEXT, solved INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
);
CREATE INDEX challenge_expires ON challenge(expires_at)
"""


def migrate_v9(con: sqlite3.Connection) -> None:
    """Код аттестации удаляется вместе со столбцом (пересборка exam; хеши кодов больше не нужны). Внешние ключи на exam
    (exam_attempt.exam_id) сохраняются: id переносятся как есть; миграция идёт с foreign_keys = OFF (sqlite.org/lang_altertable.html,
    «12 шагов»), после неё — foreign_key_check."""
    _exec_script(con, SCHEMA_V9)


migrate_v9.fk_off = True   # type: ignore[attr-defined]


# ---------- v10 (31.12.2026, CONTRACT §26.4): устная оценка — балл 0..5 вместо 0..100 % ----------
SCHEMA_V10 = r"""
-- entered_points — балл, который ввёл преподаватель (0..5, целый; верх — oral.max в server/grading.json, проверяет API);
-- учитывается не выше меньшей из оценок за лабы и аттестацию в баллах (считается при каждом запросе, server/grading.py).
-- legacy_pct — прежняя оценка 0..100 % до перевода в балл (только для истории; в расчёте не участвует).
CREATE TABLE oral_grade_v10 (
  user_id INTEGER NOT NULL REFERENCES user(id), chapter_id TEXT NOT NULL,
  entered_points INTEGER CHECK (entered_points IS NULL OR entered_points BETWEEN 0 AND 100),
  legacy_pct INTEGER CHECK (legacy_pct IS NULL OR legacy_pct BETWEEN 0 AND 100),
  no_answer INTEGER NOT NULL DEFAULT 0 CHECK (no_answer IN (0, 1)),
  comment TEXT, set_by INTEGER REFERENCES user(id), set_at TEXT NOT NULL,
  PRIMARY KEY (user_id, chapter_id),
  CHECK (no_answer = 1 OR entered_points IS NOT NULL)
)
"""


def migrate_v10(con: sqlite3.Connection) -> None:
    """Прежние устные оценки 0..100 % → балл по тем же порогам оценки, что в server/grading.json (85 → 5, 75 → 4,
    50 → 3, иначе 2); прежний процент сохраняется в legacy_pct. На oral_grade никто не ссылается — внешние ключи не трогаем."""
    from . import grading
    g = grading.load()
    con.execute(SCHEMA_V10)
    for r in con.execute("SELECT * FROM oral_grade").fetchall():
        con.execute("INSERT INTO oral_grade_v10(user_id, chapter_id, entered_points, legacy_pct, no_answer, comment, set_by, set_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (r["user_id"], r["chapter_id"], None if r["no_answer"] else grading.pct_to_points(g, r["entered_pct"]),
                     r["entered_pct"], r["no_answer"], r["comment"], r["set_by"], r["set_at"]))
    con.execute("DROP TABLE oral_grade")
    con.execute("ALTER TABLE oral_grade_v10 RENAME TO oral_grade")


MIGRATIONS = [SCHEMA_V1, migrate_v2, migrate_v3, migrate_v4, migrate_v5, migrate_v6, migrate_v7, migrate_v8, migrate_v9, migrate_v10]  # индекс + 1 = user_version после применения; строка — SQL, функция — код


def _private_file(p: Path) -> None:
    """Папка БД — 700, файл — 600 (создаём сами до sqlite3: -wal и -shm SQLite создаёт с правами файла БД)."""
    if not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            os.chmod(p.parent, 0o700)
    if not p.exists():
        os.close(os.open(p, os.O_CREAT | os.O_WRONLY, 0o600))
    elif os.name == "posix" and p.stat().st_mode & 0o077 and os.access(p, os.W_OK):
        try:
            os.chmod(p, 0o600)
        except PermissionError:   # файл чужой (например, root) — предупредит settings.check_production
            pass


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    p = Path(path) if path else DB_PATH
    if str(p) != ":memory:":
        _private_file(p)
    con = sqlite3.connect(p, timeout=5.0, isolation_level="DEFERRED")
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 5000")
    con.execute("PRAGMA secure_delete = ON")   # удалённые строки (сессии, ссылки сброса) затираются нулями
    if str(p) != ":memory:":
        con.execute("PRAGMA journal_mode = WAL")
    return con


def migrate(con: sqlite3.Connection) -> int:
    """Применяет недостающие миграции, возвращает версию схемы."""
    ver = con.execute("PRAGMA user_version").fetchone()[0]
    for i in range(ver, len(MIGRATIONS)):
        m = MIGRATIONS[i]
        if callable(m):  # миграция-функция — в одной транзакции вместе с user_version (sqlite.org/pragma.html#pragma_user_version)
            con.commit()
            fk_off = bool(getattr(m, "fk_off", False))
            if fk_off:   # пересборка таблицы, на которую ссылаются: PRAGMA foreign_keys меняется только вне транзакции
                con.execute("PRAGMA foreign_keys = OFF")
            con.execute("BEGIN IMMEDIATE")
            try:
                m(con)
                if fk_off and con.execute("PRAGMA foreign_key_check").fetchall():
                    raise RuntimeError(f"миграция {i + 1}: нарушены внешние ключи")
                con.execute(f"PRAGMA user_version = {i + 1}")  # целое из счётчика, не ввод пользователя
                con.commit()
            except BaseException:
                con.rollback()
                raise
            finally:
                if fk_off:
                    con.execute("PRAGMA foreign_keys = ON")
            continue
        con.executescript(m)
        con.execute(f"PRAGMA user_version = {i + 1}")
        con.commit()
    if ver < 7 <= len(MIGRATIONS):
        # после стирания открытых паролей: перенести WAL в файл и пересобрать его, чтобы старые страницы не остались
        con.commit()
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute("VACUUM")
    return con.execute("PRAGMA user_version").fetchone()[0]


def current_bank(con: sqlite3.Connection) -> str | None:
    row = con.execute("SELECT label FROM bank_version WHERE is_current = 1").fetchone()
    return row["label"] if row else None

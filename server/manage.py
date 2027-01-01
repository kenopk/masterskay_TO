"""Служебные команды сервера (запуск из папки app/: python3 -m server.manage …).

  init-db                                   создать/обновить схему (var/ksik.db или $KSIK_DB)
  load-bank [dist/bank]                     загрузить собранный банк как текущую версию
  create-teacher LOGIN LAST FIRST [MIDDLE] [--admin]
                                            преподаватель (или админ); пароль — из $KSIK_TEACHER_PASSWORD
                                            или спрашивается дважды (getpass), в коде и истории команд не хранится
  set-password LOGIN                        новый пароль сотруднику (так же: переменная или getpass)
  create-group NN-NN [--teacher LOGIN]      группа (имя строго NN-NN) и привязка к преподавателю
  assign-group NN-NN LOGIN                  привязать существующую группу к преподавателю
  backup [ПАПКА] [--keep N]                 онлайн-копия БД (sqlite3 Connection.backup) + SHA-256 рядом;
                                            права 600 (папка 700), проверка integrity_check копии, хранится
                                            N последних копий (по умолчанию 30). Для cron — README_SERVER.md §7
  set-login ID NEW_LOGIN                    переименовать пользователя (логин уникален для всех, §12)
  fix-logins                                перед миграцией v2: к повторяющимся логинам студентов добавить
                                            номер группы (ivanov → ivanov-5255); печатает, кого переименовал
  purge-trash                               корзина «Удалённые студенты»: удалить навсегда записи старше
                                            config.TRASH_KEEP_DAYS (только если config.TRASH_AUTOPURGE = True)
"""
from __future__ import annotations

import getpass
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import db, security
from .core import GROUP_RX, LOGIN_RX

ROOT = Path(__file__).resolve().parent.parent


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_db(con) -> None:
    print("схема БД, версия", db.migrate(con), "·", db.DB_PATH)


def load_bank(con, folder: Path) -> str:
    pub_raw = (folder / "bank.public.json").read_bytes()
    ans_raw = (folder / "bank.answers.json").read_bytes()
    pub, ans = json.loads(pub_raw), json.loads(ans_raw)
    label = pub["bankVersion"]
    sha = hashlib.sha256(pub_raw + ans_raw).hexdigest()
    old = con.execute("SELECT id, sha256 FROM bank_version WHERE label = ?", (label,)).fetchone()
    if old:
        if old["sha256"] != sha:
            raise SystemExit(f"версия банка {label} уже загружена с другим содержимым — подними bankVersion")
        con.execute("UPDATE bank_version SET is_current = (id = ?)", (old["id"],))
        con.commit()
        print(f"банк {label} уже загружен (сделан текущим)")
        _merges(con, old["id"])
        return label
    with con:
        cur = con.execute("INSERT INTO bank_version(label, loaded_at, sha256) VALUES (?, ?, ?)", (label, now(), sha))
        bid = cur.lastrowid
        for pid, ph in pub["photos"].items():
            con.execute("INSERT INTO photo VALUES (?, ?, ?, ?)",
                        (bid, pid, json.dumps(ph, ensure_ascii=False), json.dumps(ans["zones"].get(pid, []), ensure_ascii=False)))
        wo_of = {k: wo["id"] for ch in pub["chapters"] for wo in ch["workOrders"] for k in wo["tasks"]}
        for key, t in pub["tasks"].items():
            meta = {k: t[k] for k in ("no", "level", "pk", "title", "sub", "lecture", "draft")}
            meta.update({k: t[k] for k in ("mandatory", "block", "bucket") if t.get(k)})   # 30.12: обязательный; §29: корзина
            con.execute("INSERT INTO task VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (bid, key, key.split("/")[0], wo_of.get(key), t["type"], t["engine"], json.dumps(meta, ensure_ascii=False)))
            for i, inst in enumerate(t["instances"]):
                con.execute("INSERT INTO item VALUES (?, ?, ?, ?, ?, ?)",
                            (bid, key, i, inst.get("photo"), json.dumps(inst, ensure_ascii=False),
                             json.dumps(ans["answers"][key][i], ensure_ascii=False)))
            con.executemany("INSERT INTO variant_map VALUES (?, ?, ?, ?)",
                            [(bid, key, v + 1, n) for v, n in enumerate(t["variantMap"])])
        con.execute("INSERT INTO structure VALUES (?, ?)", (bid, json.dumps(pub["chapters"], ensure_ascii=False)))
        for k, v in ((f"plan:{bid}", pub.get("plan", [])), (f"errors:{bid}", ans.get("errorCodes", {})),
                     (f"oral:{bid}", ans.get("oral", {})), (f"captcha:{bid}", ans.get("captcha", {})),
                     (f"lectures:{bid}", {"chapters": pub.get("lectureChapters", []), "items": pub.get("lectures", {})})):
            con.execute("INSERT OR REPLACE INTO setting(key, value) VALUES (?, ?)", (k, json.dumps(v, ensure_ascii=False)))
        con.execute("UPDATE bank_version SET is_current = (id = ?)", (bid,))
        con.execute("INSERT INTO audit_log(at, action, target) VALUES (?, 'load_bank', ?)", (now(), label))
    print(f"банк {label} загружен: заданий {len(pub['tasks'])}")
    _merges(con, bid)
    return label


def _merges(con, bid: int) -> None:
    """Правка 30.12 (CONTRACT §23.1): работы главы слиты — один раз архивировать прежние прохождения затронутых работ."""
    from . import bank as bankmod, merge
    with con:
        for m in merge.apply_merges(con, bankmod.by_id(con, bid)):
            print(f"слияние работ {m['id']}: студентов {m['users']}, прохождений в архив {m['runs']}")


def ask_password(env: str = "KSIK_TEACHER_PASSWORD") -> str:
    pw = os.environ.get(env)
    if pw is None:
        pw = getpass.getpass("Пароль (от 8 символов: строчная, заглавная, цифра, спецсимвол): ")
        if getpass.getpass("Ещё раз: ") != pw:
            raise SystemExit("пароли не совпадают")
    from .policy import password_message, password_problems   # §24: то же правило, что у студентов
    problems = password_problems(pw)
    if problems:
        raise SystemExit(password_message(problems))
    return pw


def create_teacher(con, login: str, last: str, first: str, middle: str | None, admin: bool, password: str) -> int:
    if not LOGIN_RX.fullmatch(login):
        raise SystemExit("логин: 3–40 символов, латиница, цифры, . _ -")
    if con.execute("SELECT 1 FROM user WHERE login = ?", (login,)).fetchone():
        raise SystemExit(f"логин {login} уже занят (смена пароля сотрудника: set-password)")
    with con:
        cur = con.execute("INSERT INTO user(login, role, group_id, last_name, first_name, middle_name, pw_hash, "
                          "must_change_pw, created_at) VALUES (?, ?, NULL, ?, ?, ?, ?, 0, ?)",
                          (login, "admin" if admin else "teacher", last, first, middle,
                           security.hash_password(password), now()))
        con.execute("INSERT INTO audit_log(at, action, target) VALUES (?, 'create_teacher', ?)",
                    (now(), f"user:{cur.lastrowid}"))
    print(f"{'админ' if admin else 'преподаватель'} {login} создан (id {cur.lastrowid})")
    return cur.lastrowid


def _staff(con, login: str):
    u = con.execute("SELECT * FROM user WHERE group_id IS NULL AND login = ?", (login,)).fetchone()
    if not u:
        raise SystemExit(f"нет сотрудника {login}")
    return u


def create_group(con, name: str, teacher: str | None) -> int:
    if not GROUP_RX.fullmatch(name):
        raise SystemExit("имя группы — NN-NN, например 52-55")
    with con:
        row = con.execute("SELECT id FROM study_group WHERE name = ?", (name,)).fetchone()
        gid = row["id"] if row else con.execute("INSERT INTO study_group(name, created_at) VALUES (?, ?)",
                                                (name, now())).lastrowid
        if teacher:
            t = _staff(con, teacher)
            con.execute("INSERT OR IGNORE INTO teacher_group(teacher_id, group_id) VALUES (?, ?)", (t["id"], gid))
        con.execute("INSERT INTO audit_log(at, action, target) VALUES (?, 'create_group', ?)", (now(), f"group:{gid}"))
    print(f"группа {name} (id {gid})" + (f" привязана к {teacher}" if teacher else ""))
    return gid


def set_login(con, uid: int, new: str) -> None:
    if not LOGIN_RX.fullmatch(new):
        raise SystemExit("логин: 3–40 символов, латиница, цифры, . _ -")
    u = con.execute("SELECT id, login FROM user WHERE id = ?", (uid,)).fetchone()
    if not u:
        raise SystemExit(f"нет пользователя id {uid}")
    if con.execute("SELECT 1 FROM user WHERE lower(login) = lower(?) AND id <> ?", (new, uid)).fetchone():
        raise SystemExit(f"логин {new} уже занят")
    _freeze_variants(con, uid)
    with con:
        con.execute("UPDATE user SET login = ? WHERE id = ?", (new, uid))
        con.execute("INSERT INTO audit_log(at, action, target, details_json) VALUES (?, 'set_login', ?, ?)",
                    (now(), f"user:{uid}", json.dumps({"from": u["login"], "to": new}, ensure_ascii=False)))
    print(f"id {uid}: {u['login']} → {new}")


def _freeze_variants(con, uid: int) -> None:
    """Вариант студента считается от логина (§6.2): перед сменой логина закрепляем текущие варианты всех глав."""
    from . import bank as bankmod
    u = con.execute("SELECT * FROM user WHERE id = ?", (uid,)).fetchone()
    if u["role"] != "student" or not db.current_bank(con):
        return
    with con:
        for ch in bankmod.current(con).chapters:
            bankmod.student_variant(con, u, ch["id"])


def fix_logins(con) -> int:
    n = 0
    for lg, who in db.login_conflicts(con):
        for uid, gname in who[1:]:  # первый (самый ранний) сохраняет логин
            row = con.execute("SELECT login FROM user WHERE id = ?", (uid,)).fetchone()
            base = f"{row['login']}-{gname.replace('-', '')}" if gname != "сотрудник" else f"{row['login']}-staff"
            cand, k = base[:40], 1
            while con.execute("SELECT 1 FROM user WHERE lower(login) = lower(?)", (cand,)).fetchone():
                k += 1
                cand = f"{base[:37]}{k}"
            set_login(con, uid, cand)
            n += 1
    print(f"переименовано: {n}")
    return n


def backup(con, folder: Path, keep: int = 30) -> Path:
    """Онлайн-копия: «Works even if the database is being accessed by other clients» (docs.python.org, sqlite3).
    §22: копия — такие же личные данные, как сама БД: папка 700, файл 600, проверка целостности, ротация."""
    import sqlite3
    folder.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(folder, 0o700)
    stamp = datetime.now().strftime('%Y-%m-%d-%H%M%S')
    out, n = folder / f"ksik-{stamp}.db", 1
    while out.exists():
        n += 1
        out = folder / f"ksik-{stamp}-{n}.db"
    os.close(os.open(out, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600))
    dst = sqlite3.connect(out)
    with dst:
        con.backup(dst)
    ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
    dst.close()
    if ok != "ok":
        raise SystemExit(f"копия {out} повреждена: {ok}")
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    side = out.parent / (out.name + ".sha256")
    side.write_text(f"{digest}  {out.name}\n", encoding="ascii")
    if os.name == "posix":
        os.chmod(side, 0o600)
    old = sorted(folder.glob("ksik-*.db"))[:-keep] if keep > 0 else []
    for f in old:
        f.unlink(missing_ok=True)
        (f.parent / (f.name + ".sha256")).unlink(missing_ok=True)
    print(f"копия: {out} · sha256 {digest} · integrity ok · удалено старых: {len(old)}")
    return out


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    con = db.connect()
    try:
        cmd, args = argv[0], argv[1:]
        if cmd not in ("init-db", "set-login", "fix-logins"):  # переименование работает и до миграции v2
            db.migrate(con)
        if cmd == "init-db":
            init_db(con)
        elif cmd == "load-bank":
            load_bank(con, Path(args[0]) if args else ROOT / "dist" / "bank")
        elif cmd == "create-teacher":
            admin = "--admin" in args
            pos = [a for a in args if a != "--admin"]
            if len(pos) not in (3, 4):
                raise SystemExit("create-teacher LOGIN LAST FIRST [MIDDLE] [--admin]")
            create_teacher(con, pos[0], pos[1], pos[2], pos[3] if len(pos) == 4 else None, admin, ask_password())
        elif cmd == "set-password":
            if len(args) != 1:
                raise SystemExit("set-password LOGIN")
            u = _staff(con, args[0])
            with con:
                con.execute("UPDATE user SET pw_hash = ?, failed_logins = 0, locked_until = NULL WHERE id = ?",
                            (security.hash_password(ask_password()), u["id"]))
                con.execute("DELETE FROM session WHERE user_id = ?", (u["id"],))
                con.execute("INSERT INTO audit_log(at, action, target) VALUES (?, 'set_password', ?)", (now(), f"user:{u['id']}"))
            print(f"пароль {args[0]} обновлён, сессии закрыты")
        elif cmd == "create-group":
            teacher = None
            if "--teacher" in args:
                i = args.index("--teacher")
                teacher = args[i + 1] if i + 1 < len(args) else None
                args = args[:i] + args[i + 2:]
            if len(args) != 1:
                raise SystemExit("create-group NN-NN [--teacher LOGIN]")
            create_group(con, args[0], teacher)
        elif cmd == "assign-group":
            if len(args) != 2:
                raise SystemExit("assign-group NN-NN LOGIN")
            create_group(con, args[0], args[1])
        elif cmd == "set-login":
            if len(args) != 2 or not args[0].isdigit():
                raise SystemExit("set-login ID NEW_LOGIN")
            set_login(con, int(args[0]), args[1])
        elif cmd == "fix-logins":
            fix_logins(con)
        elif cmd == "backup":
            keep = 30
            if "--keep" in args:
                i = args.index("--keep")
                keep = int(args[i + 1])
                args = args[:i] + args[i + 2:]
            backup(con, Path(args[0]) if args else ROOT / "var" / "backup", keep)
        elif cmd == "purge-trash":   # правка 30.12: автоочистка корзины (работает, только если config.TRASH_AUTOPURGE = True)
            from . import config
            from .teacher import purge_expired
            if not config.TRASH_AUTOPURGE:
                print(f"автоочистка выключена (server/config.py TRASH_AUTOPURGE = False); срок хранения {config.TRASH_KEEP_DAYS} дн.")
            else:
                with con:
                    n = purge_expired(con)
                print(f"удалено навсегда из корзины: {n} (старше {config.TRASH_KEEP_DAYS} дн.)")
        else:
            print(__doc__)
            return 2
    except db.MigrationConflict as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

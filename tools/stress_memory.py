"""Стресс-тест на утечки памяти и соединений (раунд «безопасность», 30.12.2026, п. 6).

python3 -I tools/stress_memory.py [N=10000]
Во временной БД: 10 000 запросов через WSGI в том же процессе (как под gunicorn-воркером) — вход (удачный и
неудачный, с разных адресов), /auth/me, /chapters, /health, неверные ссылки сброса, статика, 404. Каждые 1000 запросов:
RSS процесса (VmRSS), число открытых файлов (/proc/self/fd — незакрытые соединения SQLite видны здесь), строк в
rate_counter / session / audit_log. Печатает таблицу; код возврата 1, если RSS вырос больше чем на 40 МБ после
прогрева или растёт число открытых файлов.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from wsgiref.util import setup_testing_defaults

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def rss_mb() -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return float("nan")


def nfds() -> int:
    try:
        return len(os.listdir("/proc/self/fd"))
    except OSError:
        return -1


def main(argv: list[str]) -> int:
    n = int(argv[0]) if argv else 10000
    tmp = tempfile.TemporaryDirectory(prefix="ksik-stress-")
    os.environ["KSIK_DEV"] = "1"
    os.environ["KSIK_TRUST_PROXY"] = "1"
    os.environ["KSIK_DB"] = str(Path(tmp.name) / "stress.db")
    from server import app as appmod, db, guard, security, settings, static
    from server.manage import create_group, create_teacher, load_bank
    from tools.build_bank import main as build_main
    security.SCRYPT_N = 2 ** 12          # хеши быстрые: меряем сервер, а не scrypt
    db.DB_PATH = Path(os.environ["KSIK_DB"])
    settings.LIMITS["login_ip"] = (10 ** 9, 600)   # лимиты не мешают нагрузке (их рост — отдельная колонка)
    settings.LIMITS["login_fail_ip"] = (10 ** 9, 600)
    settings.LIMITS["login_fail_user"] = (10 ** 9, 3600)
    settings.LIMITS["reset_ip"] = (10 ** 9, 600)
    sroot = Path(tmp.name) / "static"
    (sroot / "js").mkdir(parents=True)
    (sroot / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    (sroot / "js" / "main.js").write_text("export {};", encoding="utf-8")
    static.ROOT = sroot.resolve()
    con = db.connect()
    db.migrate(con)
    with contextlib.redirect_stdout(io.StringIO()):
        bank = Path(tmp.name) / "bank"
        build_main(["--content", str(ROOT / "tests" / "fixtures" / "content"), "--out", str(bank)])
        load_bank(con, bank)
        create_teacher(con, "petrov", "Петров", "Пётр", None, False, "пароль-123456")
        gid = create_group(con, "52-55", "petrov")
    con.commit()
    con.close()

    jar: dict[str, str] = {}

    def call(method: str, path: str, body=None, ip="10.0.0.1", keep=True):
        env: dict = {}
        setup_testing_defaults(env)
        data = b"" if body is None else json.dumps(body).encode("utf-8")
        env.update({"REQUEST_METHOD": method, "PATH_INFO": path, "CONTENT_LENGTH": str(len(data)),
                    "wsgi.input": io.BytesIO(data), "HTTP_HOST": "localhost", "HTTP_X_REAL_IP": ip,
                    "HTTP_USER_AGENT": "stress"})
        if method != "GET":
            env.update({"HTTP_X_KSIK": "1", "HTTP_ORIGIN": "http://localhost"})
        if keep and jar:
            env["HTTP_COOKIE"] = "; ".join(f"{k}={v}" for k, v in jar.items())
        st = {}

        def sr(status, headers, exc=None):
            st["s"] = int(status.split()[0])
            for k, v in headers:
                if k.lower() == "set-cookie" and keep:
                    name, val = v.split(";", 1)[0].split("=", 1)
                    if val:
                        jar[name] = val
        out = b"".join(appmod.application(env, sr))
        return st["s"], out

    s, _ = call("POST", "/api/auth/login", {"login": "petrov", "password": "пароль-123456"})
    assert s == 200, s
    call("POST", "/api/auth/change-password", {"oldPassword": "пароль-123456", "newPassword": "пароль-123456-x"})
    s, out = call("POST", f"/api/t/groups/{gid}/students", {"students": [{"last": f"Студент{i}", "first": "Тест"} for i in range(30)]})
    created = json.loads(out)["created"]
    rows = []
    t0 = time.time()
    base_rss = None
    base_fd = None
    for i in range(1, n + 1):
        k = i % 10
        if k == 0:
            call("POST", "/api/auth/login", {"login": f"nobody{i}", "password": "x"}, ip=f"10.1.{i % 250}.{i % 200}", keep=False)
        elif k == 1:
            c = created[i % len(created)]
            call("POST", "/api/auth/login", {"login": c["login"], "password": c["tempPassword"]}, ip=f"10.2.0.{i % 250}", keep=False)
        elif k == 2:
            call("POST", "/api/auth/reset", {"token": "x" * 43, "newPassword": "пароль-пароль"}, ip=f"10.3.0.{i % 250}", keep=False)
        elif k == 3:
            call("GET", "/", keep=False)
        elif k == 4:
            call("GET", "/js/main.js", keep=False)
        elif k == 5:
            call("GET", "/api/nope", keep=False)
        elif k == 6:
            call("GET", "/api/t/security-log")
        elif k == 7:
            call("GET", "/api/chapters")
        else:
            call("GET", "/api/auth/me" if k == 8 else "/api/health")
        if i % 1000 == 0:
            c2 = db.connect()
            cnt = {t: c2.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("rate_counter", "session", "audit_log")}
            c2.close()
            r, f = rss_mb(), nfds()
            if i == 2000:
                base_rss, base_fd = r, f
            rows.append((i, r, f, cnt))
    dt = time.time() - t0
    print(f"{n} запросов за {dt:.1f} с ({n / dt:.0f} в секунду), один процесс, wsgiref-вызов без сети")
    print(f"{'запросов':>9} {'RSS, МБ':>8} {'файлов':>7} {'rate_counter':>13} {'session':>8} {'audit_log':>10}")
    for i, r, f, cnt in rows:
        print(f"{i:>9} {r:>8.1f} {f:>7} {cnt['rate_counter']:>13} {cnt['session']:>8} {cnt['audit_log']:>10}")
    # уборка: просроченные окна лимитов и сессии удаляются housekeeping (раз в 10 мин; здесь — принудительно)
    c2 = db.connect()
    guard.housekeeping(c2, force=True)
    c2.commit()
    c2.close()
    grow = rows[-1][1] - (base_rss or rows[0][1])
    fd_grow = rows[-1][2] - (base_fd or rows[0][2])
    print(f"рост RSS после прогрева (с 2000-го запроса): {grow:+.1f} МБ; рост открытых файлов: {fd_grow:+d}")
    tmp.cleanup()
    return 1 if grow > 40 or fd_grow > 2 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

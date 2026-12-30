"""Точка входа WSGI для боевого сервера (README_SERVER.md).

gunicorn (из папки app/):   gunicorn --workers 2 --bind unix:/run/ksik/ksik.sock server.wsgi:application
Apache mod_wsgi:            WSGIScriptAlias / /opt/ksik/app/server/wsgi.py  — mod_wsgi ищет объект `application`
                            (modwsgi.readthedocs.io, Quick Configuration Guide).
Настройки (KSIK_SECRET — обязательно, KSIK_DB, KSIK_STATIC, KSIK_TRUST_PROXY, KSIK_RESET_TTL_MIN, KSIK_REGISTRATION;
полный список — server/settings.py): переменные окружения службы
(systemd Environment=) или файл app/var/ksik.env строками КЛЮЧ=значение — он читается здесь, если переменная
не задана (удобно для mod_wsgi: SetEnv Apache попадает в WSGI environ запроса, а не в os.environ).
"""
import os
import sys
from pathlib import Path

_APP = Path(__file__).resolve().parent.parent
if str(_APP) not in sys.path:
    sys.path.insert(0, str(_APP))

_ENV = Path(os.environ.get("KSIK_ENV_FILE", _APP / "var" / "ksik.env"))
if _ENV.is_file():
    for _line in _ENV.read_text(encoding="utf-8").splitlines():
        _k, _sep, _v = _line.strip().partition("=")
        if _sep and _k and not _k.startswith("#"):
            os.environ.setdefault(_k.strip(), _v.strip())

from server import settings  # noqa: E402

# §22: в бою (без KSIK_DEV=1) сервер не стартует без KSIK_SECRET и с БД внутри папки статики
for _w in settings.check_production():
    print("ВНИМАНИЕ:", _w, file=sys.stderr)

from server.app import application  # noqa: E402,F401

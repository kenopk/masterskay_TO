"""Расписание работ (CONTRACT §14.3): преподаватель открывает и закрывает работы и аттестацию для группы по датам,
чтобы студент не прошёл всё за один день; там же — сколько раз можно «Пройти работу заново» (§14.2).

Правила:
- правило задаётся на работу (kind 'wo', target = id работы) или на аттестацию главы (kind 'exam', target = id главы):
  state open — открыт сразу, date — откроется opens_at, closed — закрыт; closes_at — необязательная дата закрытия;
- «для всех моих групп» (group_id NULL + teacher_id) — по умолчанию; правило группы главнее; у группы с несколькими
  преподавателями из правил по умолчанию берётся самое строгое; правило админа — для всех групп;
- нет правила — работа открыта (как было до расписания); аттестация без правила ЗАКРЫТА: её открывает только
  преподаватель — «Открыть сейчас» или дата и время открытия и закрытия (CONTRACT §26, код аттестации убран);
- время — только серверное (core.now), в БД и API — ISO 8601 UTC; людям — ДД.ММ.ГГГГ ЧЧ:ММ по Москве (core.local_str);
- закрытую работу: сервер отвечает 403 `closed` на старт, «Пройти заново», открытие задания, черновик, ответ, осмотр;
  незаконченный прогресс сохраняется и продолжается после следующего открытия; идущая аттестация при закрытии
  сдаётся автоматически с теми ответами, что есть (как при истечении времени, play._live_run);
- менять — только преподаватель своей группы (админ — любой); каждое изменение — в audit_log (`schedule_set`).
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import bank as bankmod
from . import config
from .auth import audit, require_group, require_staff
from .core import ApiError, Request, bad, iso, local_str, now, now_dt, parse_iso

STATES = ("open", "date", "closed")
KIND_WORD = {"wo": "Работа", "exam": "Аттестация"}


def parse_time(v) -> datetime | None:
    """ISO 8601 UTC: «2026-12-25T06:00:00Z» или с миллисекундами («…00.000Z», как Date.toISOString())."""
    if not isinstance(v, str) or len(v) > 40:
        return None
    d = parse_iso(v)
    if d:
        return d
    try:
        d = datetime.strptime(v, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return d.replace(microsecond=0)


def _rule(r) -> dict | None:
    return {"state": r["state"], "opensAt": r["opens_at"], "closesAt": r["closes_at"], "setAt": r["set_at"]} if r else None


def _strictness(rule: dict) -> tuple:
    """Чем строже, тем больше: закрыт > откроется позже > открыт."""
    return ({"open": 0, "date": 1, "closed": 2}[rule["state"]], rule.get("opensAt") or "")


def default_rule(con, group_id: int, kind: str, target: str) -> dict | None:
    rows = [_rule(r) for r in con.execute(
        "SELECT s.* FROM schedule s JOIN user u ON u.id = s.teacher_id WHERE s.group_id IS NULL AND s.kind = ? "
        "AND s.target = ? AND (u.role = 'admin' OR s.teacher_id IN (SELECT teacher_id FROM teacher_group WHERE group_id = ?)) "
        "ORDER BY s.id", (kind, target, group_id))]
    if not rows:
        return None
    best = dict(max(rows, key=_strictness))
    closes = [r["closesAt"] for r in rows if r["closesAt"] and r["state"] != "closed"]
    if best["state"] != "closed" and closes:
        best["closesAt"] = min(closes)
    return best


def own_default(con, teacher_id: int, kind: str, target: str) -> dict | None:
    return _rule(con.execute("SELECT * FROM schedule WHERE group_id IS NULL AND teacher_id = ? AND kind = ? AND target = ?",
                             (teacher_id, kind, target)).fetchone())


def group_rule(con, group_id: int, kind: str, target: str) -> dict | None:
    return _rule(con.execute("SELECT * FROM schedule WHERE group_id = ? AND kind = ? AND target = ?",
                             (group_id, kind, target)).fetchone())


def resolve(con, group_id: int | None, kind: str, target: str) -> tuple[dict | None, str | None]:
    """(правило, источник «group»|«default») для группы; без группы (преподаватель) — (None, None)."""
    if group_id is None:
        return None, None
    g = group_rule(con, group_id, kind, target)
    if g:
        return g, "group"
    d = default_rule(con, group_id, kind, target)
    return (d, "default") if d else (None, None)


def status(rule: dict | None, t: datetime | None = None, kind: str = "wo") -> dict:
    """{state: open|locked|closed, opensAt, closesAt}: locked — откроется opensAt (у аттестации без правила opensAt
    = None: «откроет преподаватель»); closed — закрыт преподавателем (closesAt — с какого момента, если известно)."""
    t = t or now_dt()
    if not rule:
        if kind == "exam":   # §26: аттестацию открывает только преподаватель
            return {"state": "locked", "opensAt": None, "closesAt": None}
        return {"state": "open", "opensAt": None, "closesAt": None}
    closes = parse_time(rule.get("closesAt"))
    if rule["state"] == "closed":
        return {"state": "closed", "opensAt": None, "closesAt": rule.get("closesAt") or rule.get("setAt")}
    if rule["state"] == "date":
        opens = parse_time(rule.get("opensAt"))
        if opens and t < opens:
            return {"state": "locked", "opensAt": rule["opensAt"], "closesAt": rule.get("closesAt")}
    if closes and t >= closes:
        return {"state": "closed", "opensAt": None, "closesAt": rule["closesAt"]}
    return {"state": "open", "opensAt": rule.get("opensAt") if rule["state"] == "date" else None, "closesAt": rule.get("closesAt")}


def access(con, user, kind: str, target: str) -> dict:
    """Доступ студента к работе сейчас. Преподаватель/админ — всегда открыт (группы нет)."""
    if user is None or user["role"] != "student":
        return status(None)
    rule, _src = resolve(con, user["group_id"], kind, target)
    return status(rule, kind=kind)


def closed_message(kind: str, label: str, st: dict) -> str:
    what = f"{KIND_WORD[kind]} {label}".strip()
    if st["state"] == "locked" and st["opensAt"]:
        return f"{what} ещё закрыта. Откроется {local_str(st['opensAt']).replace(' ', ' в ')} (МСК)."
    if st["state"] == "locked" and kind == "exam":
        return f"{what} ещё не открыта. Её откроет преподаватель на паре."
    return f"{what} закрыта преподавателем. Незаконченное сохранено — продолжишь, когда откроют."


def require_open(con, user, kind: str, target: str, label: str) -> None:
    st = access(con, user, kind, target)
    if st["state"] != "open":
        raise ApiError(403, "closed", closed_message(kind, label, st), kind=kind, target=target, state=st["state"],
                       opensAt=st["opensAt"], closesAt=st["closesAt"])


def closed_since(con, user, kind: str, target: str) -> datetime | None:
    """Если работа сейчас закрыта (не «ещё не открыта») — с какого момента. Для автосдачи аттестации."""
    st = access(con, user, kind, target)
    if st["state"] == "closed":
        return parse_time(st["closesAt"]) or now_dt()
    if st["state"] == "locked":   # правило поменяли на «откроется позже» во время аттестации — тоже закрыта сейчас
        return now_dt()
    return None


# ---------- «Пройти работу заново» ----------
def retake_default(con, group_id: int) -> int:
    r = con.execute("SELECT MIN(rl.value) FROM retake_limit rl JOIN user u ON u.id = rl.teacher_id WHERE rl.group_id IS NULL "
                    "AND (u.role = 'admin' OR rl.teacher_id IN (SELECT teacher_id FROM teacher_group WHERE group_id = ?))",
                    (group_id,)).fetchone()
    return r[0] if r and r[0] is not None else config.RETAKES_DEFAULT


def retake_limit(con, group_id: int | None) -> int:
    if group_id is None:
        return config.RETAKES_DEFAULT
    r = con.execute("SELECT value FROM retake_limit WHERE group_id = ?", (group_id,)).fetchone()
    return r[0] if r else retake_default(con, group_id)


# ---------- кабинет ----------
def _scope(req: Request, raw) -> int | None:
    if raw in (None, "", "all"):
        return None
    try:
        gid = int(raw)
    except (TypeError, ValueError):
        raise bad("group — id группы или all", field="group") from None
    require_group(req, gid)
    return gid


def targets(ch: dict) -> list[dict]:
    rows = [{"kind": "wo", "target": w["id"], "no": w["no"], "title": w["title"]} for w in ch["workOrders"] if w["tasks"]]
    if (ch.get("attestation") or {}).get("tasks"):
        rows.append({"kind": "exam", "target": ch["id"], "no": "А", "title": f"Аттестация главы {ch['no']}"})
    return rows


def _public(rule: dict | None) -> dict | None:
    return {k: rule.get(k) for k in ("state", "opensAt", "closesAt")} if rule else None


def payload(req: Request, gid: int | None, ch: dict) -> dict:
    con = req.con
    u = req.user
    t = now_dt()
    rows = []
    for x in targets(ch):
        if gid is None:
            own = own_default(con, u["id"], x["kind"], x["target"])
            inh, src, eff = None, ("default" if own else None), own
        else:
            own = group_rule(con, gid, x["kind"], x["target"])
            inh = default_rule(con, gid, x["kind"], x["target"])
            eff = own or inh
            src = "group" if own else ("default" if inh else None)
        rows.append({**x, "rule": _public(own), "inherited": _public(inh), "source": src,
                     "effective": status(eff, t, x["kind"])})
    g = con.execute("SELECT id, name FROM study_group WHERE id = ?", (gid,)).fetchone() if gid else None
    if gid is None:
        r = con.execute("SELECT value FROM retake_limit WHERE group_id IS NULL AND teacher_id = ?", (u["id"],)).fetchone()
        own_rt, dflt = (r[0] if r else None), config.RETAKES_DEFAULT
    else:
        r = con.execute("SELECT value FROM retake_limit WHERE group_id = ?", (gid,)).fetchone()
        own_rt, dflt = (r[0] if r else None), retake_default(con, gid)
    return {"group": {"id": g["id"], "name": g["name"]} if g else None,
            "chapter": {"id": ch["id"], "no": ch["no"], "title": ch["title"]},
            "serverNow": iso(t), "timeZone": "Europe/Moscow", "rows": rows,
            "retakes": {"value": own_rt, "default": dflt, "effective": own_rt if own_rt is not None else dflt,
                        "max": config.RETAKES_MAX}}


def get_schedule(req: Request):
    """GET /t/schedule?group=<id|all>&chapter=ch1"""
    require_staff(req)
    b = bankmod.current(req.con)
    ch = b.chapter(req.query.get("chapter") or b.chapters[0]["id"])
    return 200, {"schedule": payload(req, _scope(req, req.query.get("group")), ch)}


def _norm_item(it, allowed: set, t_now: str) -> tuple[str, str, dict | None]:
    if not isinstance(it, dict):
        raise bad("rows: {kind, target, state, opensAt, closesAt}", field="rows")
    kind, target, state = it.get("kind"), it.get("target"), it.get("state")
    if (kind, target) not in allowed:
        raise bad("Нет такой работы или аттестации в главе", field="rows")
    if state is None:
        return kind, target, None
    if state not in STATES:
        raise bad("state — open | date | closed | null", field="state", target=target)
    opens_raw, closes_raw = it.get("opensAt"), it.get("closesAt")
    opens = parse_time(opens_raw) if opens_raw not in (None, "") else None
    closes = parse_time(closes_raw) if closes_raw not in (None, "") else None
    if opens_raw not in (None, "") and opens is None or closes_raw not in (None, "") and closes is None:
        raise bad("Дата и время — в формате ISO 8601 UTC", field="opensAt" if opens is None else "closesAt", target=target)
    if state == "date" and opens is None:
        raise bad("Укажи, когда открыть: ДД.ММ.ГГГГ ЧЧ:ММ", field="opensAt", target=target)
    if state != "date":
        opens = None
    if state == "closed":
        closes = None     # «закрыт» — с момента сохранения (заполняется ниже)
    if opens and closes and closes <= opens:
        raise bad("Закрыть можно только позже, чем открыть", field="closesAt", target=target)
    return kind, target, {"state": state, "opensAt": iso(opens) if opens else None, "closesAt": iso(closes) if closes else None}


def put_schedule(req: Request):
    """PUT /t/schedule {group: id|"all", chapter, rows: [{kind, target, state: open|date|closed|null, opensAt?, closesAt?}],
    retakes?: 0..10|null} → {schedule, changed}. state null — убрать правило (как «для всех групп» / открыт)."""
    u = require_staff(req)
    con = req.con
    body = req.json()
    b = bankmod.current(con)
    ch = b.chapter(body.get("chapter") if isinstance(body.get("chapter"), str) else "")
    gid = _scope(req, body.get("group"))
    items = body.get("rows", [])
    if not isinstance(items, list) or len(items) > 50 or (not items and "retakes" not in body):
        raise bad("rows — список до 50", field="rows")
    allowed = {(x["kind"], x["target"]) for x in targets(ch)}
    t_now = now()
    where, args = ("group_id IS NULL AND teacher_id = ?", [u["id"]]) if gid is None else ("group_id = ? AND teacher_id IS NULL", [gid])
    changes = []
    for it in items:
        kind, target, new = _norm_item(it, allowed, t_now)
        old = _rule(con.execute(f"SELECT * FROM schedule WHERE {where} AND kind = ? AND target = ?",
                                args + [kind, target]).fetchone())
        if new and new["state"] == "closed":
            new["closesAt"] = old["closesAt"] if old and old["state"] == "closed" else t_now
        if _public(old) == new:
            continue
        con.execute(f"DELETE FROM schedule WHERE {where} AND kind = ? AND target = ?", args + [kind, target])
        if new:
            # §26: поменяли только «когда закрыть» — та же сессия аттестации (начало сессии = set_at правила «открыта сразу»)
            same_start = bool(old and old["state"] == new["state"] != "closed" and old["opensAt"] == new["opensAt"])
            con.execute("INSERT INTO schedule(group_id, teacher_id, kind, target, state, opens_at, closes_at, set_by, set_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (gid, None if gid else u["id"], kind, target, new["state"], new["opensAt"], new["closesAt"],
                         u["id"], old["setAt"] if same_start else t_now))
        changes.append({"kind": kind, "target": target, "from": _public(old), "to": new})
    if "retakes" in body:
        v = body.get("retakes")
        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= config.RETAKES_MAX):
            raise bad(f"«Пройти заново» — целое от 0 до {config.RETAKES_MAX} или пусто (по умолчанию)", field="retakes")
        old = con.execute(f"SELECT value FROM retake_limit WHERE {where}", args).fetchone()
        old_v = old[0] if old else None
        if old_v != v:
            con.execute(f"DELETE FROM retake_limit WHERE {where}", args)
            if v is not None:
                con.execute("INSERT INTO retake_limit(group_id, teacher_id, value, set_by, set_at) VALUES (?, ?, ?, ?, ?)",
                            (gid, None if gid else u["id"], v, u["id"], t_now))
            changes.append({"kind": "retakes", "target": None, "from": old_v, "to": v})
    if changes:
        audit(con, u["id"], "schedule_set", f"group:{gid}" if gid else f"teacher_default:{u['id']}",
              {"chapter": ch["id"], "changes": changes})
    return 200, {"schedule": payload(req, gid, ch), "changed": len(changes)}


# ---------- §26: окно аттестации (вместо кода) ----------
def exam_window(con, user, chapter_id: str) -> dict | None:
    """Действующее окно аттестации для студента: {opensAt (начало сессии), closesAt|None, teacherId} или None (закрыта).
    Начало сессии — дата открытия правила «по дате» или момент сохранения правила «открыта сразу»: повторное «Открыть
    сейчас» после закрытия — новая сессия (новая попытка), продление «закрыть в …» — та же сессия."""
    if user is None or user["role"] != "student" or user["group_id"] is None:
        return None
    rule, src = resolve(con, user["group_id"], "exam", chapter_id)
    st = status(rule, kind="exam")
    if st["state"] != "open" or not rule:
        return None
    start = rule["opensAt"] if rule["state"] == "date" and rule.get("opensAt") else rule["setAt"]
    row = (con.execute("SELECT set_by FROM schedule WHERE group_id = ? AND kind = 'exam' AND target = ?",
                       (user["group_id"], chapter_id)).fetchone() if src == "group" else None)
    return {"opensAt": start, "closesAt": rule.get("closesAt"), "teacherId": row["set_by"] if row else None}

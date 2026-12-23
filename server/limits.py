"""Кабинет: «Время на выполнение» (CONTRACT §13.2). Лимиты на наряды и аттестацию главы, для группы или
«для всех моих групп» (по умолчанию). Задаёт только преподаватель своей группы (админ — любой); каждое изменение
пишется в audit_log (кто, когда, что было → что стало).
"""
from __future__ import annotations

from . import bank as bankmod
from . import timing
from .auth import audit, require_group, require_staff
from .core import Request, bad, now


def _scope(req: Request, raw) -> int | None:
    """group: число (моя группа) или "all" — значения по умолчанию для всех моих групп (None)."""
    if raw in (None, "", "all"):
        return None
    try:
        gid = int(raw)
    except (TypeError, ValueError):
        raise bad("group — id группы или all", field="group") from None
    require_group(req, gid)
    return gid


def _targets(ch: dict) -> list[dict]:
    rows = [{"kind": "wo", "target": w["id"], "no": w["no"], "title": w["title"]} for w in ch["workOrders"] if w["tasks"]]
    if (ch.get("attestation") or {}).get("tasks"):
        rows.append({"kind": "exam", "target": ch["id"], "no": "А", "title": f"Аттестация главы {ch['no']}"})
    return rows


def _payload(req: Request, gid: int | None, ch: dict) -> dict:
    con = req.con
    u = req.user
    out = []
    for t in _targets(ch):
        if gid is None:
            r = con.execute("SELECT minutes FROM time_limit WHERE group_id IS NULL AND teacher_id = ? AND kind = ? "
                            "AND target = ?", (u["id"], t["kind"], t["target"])).fetchone()
            own = r[0] if r else None
            out.append({**t, "minutes": own, "defaultMinutes": None, "effective": own, "source": "default" if own else None})
        else:
            own = timing.group_limit(con, gid, t["kind"], t["target"])
            d = timing.default_limit(con, gid, t["kind"], t["target"])
            eff = own if own is not None else d
            out.append({**t, "minutes": own, "defaultMinutes": d, "effective": eff,
                        "source": "group" if own is not None else ("default" if d is not None else None)})
    g = con.execute("SELECT id, name FROM study_group WHERE id = ?", (gid,)).fetchone() if gid else None
    return {"group": {"id": g["id"], "name": g["name"]} if g else None,
            "chapter": {"id": ch["id"], "no": ch["no"], "title": ch["title"]}, "rows": out, "maxMinutes": timing.MAX_MIN}


def get_limits(req: Request):
    """GET /t/time-limits?group=<id|all>&chapter=ch1"""
    require_staff(req)
    b = bankmod.current(req.con)
    ch = b.chapter(req.query.get("chapter") or b.chapters[0]["id"])
    gid = _scope(req, req.query.get("group"))
    return 200, {"limits": _payload(req, gid, ch)}


def put_limits(req: Request):
    """PUT /t/time-limits {group: id|"all", chapter, limits: [{kind, target, minutes: 1..600|null}]} → {limits}"""
    u = require_staff(req)
    con = req.con
    body = req.json()
    b = bankmod.current(con)
    ch = b.chapter(body.get("chapter") if isinstance(body.get("chapter"), str) else "")
    gid = _scope(req, body.get("group"))
    items = body.get("limits")
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise bad("limits — список 1..50", field="limits")
    allowed = {(t["kind"], t["target"]) for t in _targets(ch)}
    changes = []
    t_now = now()
    for it in items:
        if not isinstance(it, dict):
            raise bad("limits: {kind, target, minutes}", field="limits")
        kind, target, minutes = it.get("kind"), it.get("target"), it.get("minutes")
        if (kind, target) not in allowed:
            raise bad("Нет такого наряда или аттестации в главе", field="limits")
        if minutes is not None and (not isinstance(minutes, int) or isinstance(minutes, bool)
                                    or not 1 <= minutes <= timing.MAX_MIN):
            raise bad(f"Минуты — целое от 1 до {timing.MAX_MIN} или пусто (без ограничения)", field="minutes",
                      target=target, kind=kind)
        if gid is None:
            where, args = "group_id IS NULL AND teacher_id = ?", [u["id"]]
        else:
            where, args = "group_id = ? AND teacher_id IS NULL", [gid]
        old = con.execute(f"SELECT minutes FROM time_limit WHERE {where} AND kind = ? AND target = ?",
                          args + [kind, target]).fetchone()
        old_v = old[0] if old else None
        if old_v == minutes:
            continue
        con.execute(f"DELETE FROM time_limit WHERE {where} AND kind = ? AND target = ?", args + [kind, target])
        if minutes is not None:
            con.execute("INSERT INTO time_limit(group_id, teacher_id, kind, target, minutes, set_by, set_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (gid, None if gid else u["id"], kind, target, minutes, u["id"], t_now))
        changes.append({"kind": kind, "target": target, "from": old_v, "to": minutes})
    if changes:
        audit(con, u["id"], "time_limits_set", f"group:{gid}" if gid else f"teacher_default:{u['id']}",
              {"chapter": ch["id"], "changes": changes})
    return 200, {"limits": _payload(req, gid, ch), "changed": len(changes)}

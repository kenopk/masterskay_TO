"""Слияние работ главы (правка 30.12, structure-round п. 1; CONTRACT.md §23.1).

В главе 1 было 10 работ (wo-1.9, wo-1.10, wo-1.1 … wo-1.8), стало две: wo-1.9 = 1.1 и wo-1.10 = 1.2.
Карта переноса — chapter.merge в банке (content/chapter-N/moved.json МЕТОДИСТА): {id, workOrders{старая: новая}, tasks}.

Что делает apply_merges (один раз на каждый merge.id, отметка в setting `merge:<id>`):
- прохождения train затронутых работ (и перенесённых, и целевых), начатые на прежних банках, уходят в архив
  (run.archived = 1 — как «Открыть снова», ничего не удаляется: попытки, флаги, время, акты остаются);
- по каждому студенту в audit_log пишется `wo_merge` (target user:{id}): какие работы были закрыты, % с первой
  попытки, была ли зачтена на 80 %, дата закрытия, сколько ответов — это видно в истории карточки студента;
- сводка progress пересчитывается: у перенесённых работ строки исчезают, новые работы 1.1 и 1.2 считаются заново
  (не начаты), зачёт 80 % по прежним работам на новые не переносится;
- аттестации и бесконечный тест не трогаются (их прохождения на старом банке доживают как раньше).
Вход студента и кабинет от этого не зависят: старые work_order_id в БД просто больше не показываются.
"""
from __future__ import annotations

import json

from . import bank as bankmod
from . import locks
from .core import dumps, now


def _setting(con, key: str):
    row = con.execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def applied(con, merge_id: str) -> dict | None:
    return _setting(con, f"merge:{merge_id}")


def apply_merges(con, b=None) -> list[dict]:
    """Применить ещё не применённые слияния текущего банка. Возвращает сводки [{id, users, runs}] (для вывода manage)."""
    from .play import recompute_progress   # play импортирует много модулей; здесь — без цикла при импорте
    b = b or bankmod.current(con)
    out = []
    for ch in b.chapters:
        m = ch.get("merge")
        if not m or applied(con, m["id"]):
            continue
        wos = m.get("workOrders") or {}
        affected = sorted(set(wos) | set(wos.values()))
        if not affected:
            continue
        ph = ",".join("?" * len(affected))
        runs = con.execute(f"SELECT * FROM run WHERE mode = 'train' AND archived = 0 AND work_order_id IN ({ph}) "
                           f"AND bank_version_id != ? ORDER BY user_id, work_order_id, id", (*affected, b.id)).fetchall()
        by_user: dict[int, dict[str, list]] = {}
        for r in runs:
            by_user.setdefault(r["user_id"], {}).setdefault(r["work_order_id"], []).append(r)
        for uid, per_wo in by_user.items():
            works = []
            for wo_id, rs in per_wo.items():
                # состояние работы до слияния: по всем её неархивным прохождениям (и на текущем банке, если были)
                all_rs = con.execute("SELECT * FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train' "
                                     "AND archived = 0 ORDER BY id", (uid, wo_id)).fetchall()
                lk = locks.lock_state(con, uid, wo_id, all_rs)
                closed = [r for r in rs if r["status"] == "closed"]
                ob = bankmod.by_id(con, rs[-1]["bank_version_id"])
                owo = ob.wo.get(wo_id) or {}
                answers = sum(con.execute("SELECT COUNT(*) FROM attempt WHERE answered_at IS NOT NULL AND run_id = ?",
                                          (r["id"],)).fetchone()[0] for r in rs)
                works.append({"workOrder": wo_id, "no": owo.get("no"), "title": owo.get("title"), "to": wos.get(wo_id, wo_id),
                              "status": "closed" if closed else "in_progress",
                              "closedAt": min(r["closed_at"] for r in closed) if closed else None,
                              "firstTryPct": round(closed[0]["first_try_pct"]) if closed and closed[0]["first_try_pct"] is not None else None,
                              "locked": bool(lk.get("locked")), "lockPct": lk.get("scorePct"),
                              "runs": [r["id"] for r in rs], "answers": answers})
            con.execute("INSERT INTO audit_log(at, actor_id, action, target, details_json) VALUES (?, NULL, 'wo_merge', ?, ?)",
                        (now(), f"user:{uid}", dumps({"merge": m["id"], "chapter": ch["id"], "works": works})))
        if runs:
            con.executemany("UPDATE run SET archived = 1 WHERE id = ?", [(r["id"],) for r in runs])
        # сводки: и у тех, у кого прохождения ушли в архив, и висячие строки progress перенесённых работ
        users = {r[0] for r in con.execute(f"SELECT DISTINCT user_id FROM progress WHERE work_order_id IN ({ph})", affected)}
        users |= set(by_user)
        for uid in users:
            for wo_id in affected:
                recompute_progress(con, uid, wo_id)
        info = {"at": now(), "bank": b.label, "chapter": ch["id"],
                "users": len(by_user), "runs": len(runs), "workOrders": wos}
        con.execute("INSERT OR REPLACE INTO setting(key, value) VALUES (?, ?)", (f"merge:{m['id']}", dumps(info)))
        con.execute("INSERT INTO audit_log(at, action, target, details_json) VALUES (?, 'merge_apply', ?, ?)",
                    (now(), m["id"], dumps(info)))
        out.append({"id": m["id"], "users": len(by_user), "runs": len(runs)})
    return out

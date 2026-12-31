"""Профиль студента с оценками (CONTRACT.md §12.3): GET /api/me/profile и GET /api/t/students/{id}/profile,
ручная итоговая оценка главы — PATCH /api/t/students/{id}/grades. Правила оценивания — server/config.py.

Оценки не хранятся: считаются из прохождений при каждом запросе (поменяли правило в config.py — профиль
пересчитался). Хранится только ручная оценка преподавателя (grade_override) — она главнее автоматической.
"""
from __future__ import annotations

from collections import defaultdict

from . import bank as bankmod
from . import config, grading, timing
from .auth import audit, require_staff, require_student_of_mine, require_user
from .core import Request, bad, now, opt_str
from .play import exam_result, exam_summary, run_stats, settle_exams


def _fio(u) -> str:
    return " ".join(x for x in (u["last_name"], u["first_name"], u["middle_name"]) if x)


def _base_run(con, user_id: int, wo_id: str):
    """То же прохождение, что в сводке progress: первое закрывшее работу, иначе последнее (неархивные train)."""
    runs = con.execute("SELECT * FROM run WHERE user_id = ? AND work_order_id = ? AND mode = 'train' AND archived = 0 "
                       "ORDER BY id", (user_id, wo_id)).fetchall()
    closed = [r for r in runs if r["status"] == "closed"]
    return closed[0] if closed else (runs[-1] if runs else None)


def _wo_profile(con, b, user_id: int, wo: dict) -> dict:
    run = _base_run(con, user_id, wo["id"])
    per_task: dict[str, list] = defaultdict(list)
    st = None
    if run:
        st = run_stats(con, run)
        for a in con.execute("SELECT task_key, result, answered_at FROM attempt WHERE run_id = ? "
                             "AND answered_at IS NOT NULL ORDER BY id", (run["id"],)):
            per_task[a["task_key"]].append(a)
    tasks = []
    # §27: задания этого прохождения (perRun из базы) с номерами, как их видел студент; не начата — пусто
    keys = [k for k in st["tasks"] if k in b.tasks] if st else []
    for i, key in enumerate(keys):
        t = b.task(key)
        lst = per_task.get(key, [])
        ok = [a for a in lst if a["result"] == "correct"]
        first = (lst[0]["result"] == "correct") if lst else None
        pct = None if first is None else (100 if first else 0)
        solved = bool(ok)
        tasks.append({"key": key, "no": i + 1, "title": bankmod.plain_rich(t["title"]), "type": t["type"],
                      "status": "closed" if solved else ("in_progress" if lst else "not_started"),
                      "attempts": len(lst), "firstTry": first, "firstTryPct": pct,
                      "passed": solved, "grade": config.grade_for(pct) if solved else None,
                      "closedAt": ok[0]["answered_at"] if ok else None,
                      **({"mandatory": True} if t.get("mandatory") else {})})   # правка 30.12
    closed = bool(run and run["status"] == "closed")
    ftp = None
    if run:
        ftp = run["first_try_pct"] if closed and run["first_try_pct"] is not None else st["firstTryPct"]
        ftp = round(ftp) if ftp is not None else None
    passed = closed  # config.WO_PASS_RULE == "closed": зачёт = работа закрыта на 100 %
    return {"id": wo["id"], "no": wo["no"], "title": wo["title"],
            "status": "closed" if closed else ("in_progress" if run else "not_started"),
            "solved": sum(1 for x in tasks if x["passed"]), "total": len(tasks) or int(wo.get("perRun") or len(wo["tasks"])),
            "returns": st["returns"] if st else 0, "firstTryPct": ftp,
            "passed": passed, "grade": config.grade_for(ftp) if passed else None,
            "closedAt": run["closed_at"] if closed else None, "lectureId": wo.get("lectureId"), "tasks": tasks,
            "time": timing.work_time(con, run)}   # §13.2: начал, закончил, сколько ушло, превышение


def _attestation(con, b, user_id: int, ch: dict) -> dict:
    ex = exam_summary(con, user_id, ch["id"])
    rows = ex["rows"]
    pass_pct = config.admit_pct((ch.get("attestation") or {}).get("passPct"))
    if not rows:
        return {"attempts": 0, "scorePct": None, "grade": None, "admitted": None, "passPct": pass_pct,
                "finishedAt": None, "examAttemptId": None, "actId": None, "oral": None, "time": None}
    best = max(rows, key=lambda r: (r["score_pct"] or 0, -r["id"]))
    pct = round(best["score_pct"] or 0)
    res = exam_result(con, best)
    oral = None
    if best["oral_ok"] is not None:
        oral = {"ok": bool(best["oral_ok"]), "comment": best["oral_comment"]}
    return {"attempts": len(rows), "scorePct": pct, "grade": config.grade_for(pct), "admitted": pct >= pass_pct,
            "passPct": pass_pct, "finishedAt": best["finished_at"], "examAttemptId": best["id"],
            "actId": res["actId"] if res else None, "oral": oral,
            "time": timing.work_time(con, con.execute("SELECT * FROM run WHERE id = ?", (best["run_id"],)).fetchone(),
                                     best["finished_at"])}


def _endless(con, user_id: int, chapter_id: str) -> dict:
    r = con.execute("SELECT COUNT(*) AS n, SUM(status = 'closed') AS c, MAX(closed_at) AS last FROM run "
                    "WHERE user_id = ? AND chapter_id = ? AND mode = 'endless' AND archived = 0",
                    (user_id, chapter_id)).fetchone()
    return {"rounds": r["n"] or 0, "closedRounds": r["c"] or 0, "lastClosedAt": r["last"]}


def chapter_profile(con, b, s, ch: dict) -> dict:
    wos = [_wo_profile(con, b, s["id"], w) for w in ch["workOrders"] if w["tasks"]]
    att = _attestation(con, b, s["id"], ch)
    all_wo = all(w["passed"] for w in wos) if wos else False
    chapter_passed = bool(all_wo and att["admitted"])
    # §26: итог = 20 % лабы + 30 % аттестация + 50 % устно (server/grading.json); без устного — «ждёт устного ответа»,
    # «не ответил» — «аннулировано» (данные не удаляются)
    fin = chapter_final(con, s["id"], ch, wos, att["scorePct"])
    auto = int(fin["grade"]) if fin["status"] == "ready" and str(fin["grade"]).isdigit() else None
    m = con.execute("SELECT g.*, u.last_name, u.first_name, u.middle_name FROM grade_override g "
                    "LEFT JOIN user u ON u.id = g.set_by WHERE g.user_id = ? AND g.chapter_id = ?",
                    (s["id"], ch["id"])).fetchone()
    manual = None
    if m:
        manual = {"grade": m["grade"], "comment": m["comment"], "at": m["set_at"],
                  "by": _fio(m) if m["last_name"] else None, "label": "выставлено преподавателем"}
    completed = exam_summary(con, s["id"], ch["id"])["completedAt"]
    return {"id": ch["id"], "no": ch["no"], "title": ch["title"], "workOrders": wos,
            "endless": _endless(con, s["id"], ch["id"]), "attestation": att,
            "final": fin,
            "total": {"workOrdersPassed": sum(1 for w in wos if w["passed"]), "workOrdersTotal": len(wos),
                      "passed": chapter_passed, "completedAt": completed, "autoGrade": auto, "manual": manual,
                      "status": fin["status"],
                      "grade": None if fin["status"] == "annulled" else (manual["grade"] if manual else auto),
                      "source": "annulled" if fin["status"] == "annulled" else ("teacher" if manual else ("auto" if auto else None))}}


def chapter_final(con, user_id: int, ch: dict, wos: list[dict] | None = None, exam_pct=None) -> dict:
    """§26: итог главы (лабы, аттестация, устно). wos — [{status, firstTryPct}] работ главы с заданиями."""
    if wos is None:
        b = bankmod.current(con)
        wos = [_wo_profile(con, b, user_id, w) for w in ch["workOrders"] if w["tasks"]]
        exam_pct = exam_summary(con, user_id, ch["id"])["scorePct"]
    lab = grading.lab_pct([{"status": w["status"], "firstTryPct": w["firstTryPct"]} for w in wos])
    return grading.final(lab, exam_pct, grading.oral_row(con, user_id, ch["id"]))


def profile_json(con, s) -> dict:
    b = bankmod.current(con)
    g = con.execute("SELECT id, name FROM study_group WHERE id = ?", (s["group_id"],)).fetchone() if s["group_id"] else None
    return {"student": {"id": s["id"], "login": s["login"],
                        "name": {"last": s["last_name"], "first": s["first_name"], "middle": s["middle_name"]},
                        "group": {"id": g["id"], "name": g["name"]} if g else None},
            "rules": {**config.rules_json(), "final": {k: v for k, v in grading.load().items() if k != "about"}},
            "chapters": [chapter_profile(con, b, s, ch) for ch in b.chapters]}


# ---------- обработчики ----------
def me_profile(req: Request):
    u = require_user(req)
    settle_exams(req.con, [u["id"]])
    return 200, {"profile": profile_json(req.con, u)}


def t_profile(req: Request):
    require_staff(req)
    s = require_student_of_mine(req, req.int_param("userId"))
    settle_exams(req.con, [s["id"]])
    return 200, {"profile": profile_json(req.con, s)}


def t_set_grade(req: Request):
    """{chapterId, grade: 2..5 | null, comment?} — null снимает ручную оценку (вернётся автоматическая)."""
    t = require_staff(req)
    con = req.con
    s = require_student_of_mine(req, req.int_param("userId"))
    body = req.json()
    b = bankmod.current(con)
    cid = body.get("chapterId")
    ch = b.chapter(cid if isinstance(cid, str) else "")
    grade = body.get("grade")
    if grade is not None and (not isinstance(grade, int) or isinstance(grade, bool) or not 2 <= grade <= 5):
        raise bad("Оценка — 2, 3, 4 или 5 (null — снять)", field="grade")
    comment = opt_str(body, "comment", max_len=500, label="Комментарий")
    if grade is None:
        con.execute("DELETE FROM grade_override WHERE user_id = ? AND chapter_id = ?", (s["id"], ch["id"]))
    else:
        con.execute("INSERT INTO grade_override(user_id, chapter_id, grade, comment, set_by, set_at) VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(user_id, chapter_id) DO UPDATE SET grade = excluded.grade, comment = excluded.comment, "
                    "set_by = excluded.set_by, set_at = excluded.set_at", (s["id"], ch["id"], grade, comment, t["id"], now()))
    audit(con, t["id"], "grade_set", f"user:{s['id']}", {"chapter": ch["id"], "grade": grade})
    return 200, {"profile": profile_json(con, s)}

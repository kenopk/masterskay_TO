"""Итоговая оценка по главе (CONTRACT §26, правка заказчика 31.12.2026): лабы + аттестация + устный ответ.

Правила (веса и пороги — server/grading.json, единственное место; демо — копия в bank.demo.json → grading):
- итог = (лабы·w.lab + аттестация·w.exam + устно·w.oral) / (w.lab + w.exam + w.oral), по умолчанию 20 / 30 / 50 %;
- лабы — среднее оценок работ главы (работа закрыта → % с первой попытки, иначе 0 — как «не сдано» в ведомости);
  аттестация — лучший % аттестации главы (не сдавал — 0);
- устная оценка учитывается не выше меньшей из оценок за лабы и аттестацию (может быть ниже): введено 90 %, лабы 72 %,
  аттестация 85 % → учтено 72 %; введённое значение хранится и показывается рядом;
- пока устной оценки нет — итог «ждёт устного ответа»; «не ответил» — итог «аннулировано» (данные не удаляются,
  преподаватель может снять отметку).
Зеркало — web/src/core/grading.ts (совпадение проверяет tests/fixtures/grading-cases.json в обоих наборах тестов).
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

GRADING_FILE = os.environ.get("KSIK_GRADING", str(Path(__file__).with_name("grading.json")))
DEFAULT = {"weights": {"lab": 20, "exam": 30, "oral": 50}, "grade": [[85, "5"], [75, "4"], [50, "3"]], "gradeElse": "2"}


def load(path: str | None = None) -> dict:
    """Настройки итога; ошибка в файле → значения по умолчанию (кабинет не падает)."""
    g = json.loads(json.dumps(DEFAULT))
    try:
        raw = json.loads(Path(path or GRADING_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return g
    if isinstance(raw, dict):
        w = raw.get("weights")
        if isinstance(w, dict) and all(isinstance(w.get(k), (int, float)) and not isinstance(w.get(k), bool)
                                       and w.get(k) >= 0 for k in ("lab", "exam", "oral")):
            g["weights"] = {k: w[k] for k in ("lab", "exam", "oral")}
        if isinstance(raw.get("grade"), list) and all(isinstance(x, list) and len(x) == 2 for x in raw["grade"]):
            g["grade"] = raw["grade"]
        if isinstance(raw.get("gradeElse"), (str, int)):
            g["gradeElse"] = str(raw["gradeElse"])
    return g


def r1(x: float) -> float:
    """Округление до десятых «как в школе» (0,05 → 0,1), одинаково в Python и JS (core/grading.ts)."""
    v = math.floor(x * 10 + 0.5) / 10
    return float(int(v)) if v == int(v) else v


def lab_pct(works: list[dict]) -> float | None:
    """works: [{status, firstTryPct}] — работы главы с заданиями. None — работ нет."""
    if not works:
        return None
    vals = [(round(w["firstTryPct"]) if w.get("firstTryPct") is not None else 0) if w.get("status") == "closed" else 0
            for w in works]
    return r1(sum(vals) / len(vals))


def grade_of(g: dict, pct: float) -> str:
    for th, gr in g["grade"]:
        if pct >= th:
            return str(gr)
    return str(g["gradeElse"])


def final(lab: float | None, exam: float | None, oral: dict | None, g: dict | None = None) -> dict:
    """oral: {enteredPct: int|None, noAnswer: bool, at?, by?, comment?} | None. Возвращает ChapterFinal (CONTRACT §26)."""
    g = g or load()
    w = g["weights"]
    lab_v = lab if lab is not None else 0
    exam_v = exam if exam is not None else 0
    cap = r1(min(lab_v, exam_v))
    o = {"status": "none", "enteredPct": None, "countedPct": None, "capPct": cap, "capped": False,
         "at": None, "by": None, "comment": None}
    if oral:
        o.update({"at": oral.get("at"), "by": oral.get("by"), "comment": oral.get("comment")})
        if oral.get("noAnswer"):
            o["status"] = "no_answer"
        elif oral.get("enteredPct") is not None:
            e = int(oral["enteredPct"])
            o.update({"status": "graded", "enteredPct": e, "countedPct": r1(min(e, cap)), "capped": e > cap})
    out = {"weights": dict(w), "labPct": lab, "examPct": exam, "oral": o, "status": "waiting_oral",
           "totalPct": None, "grade": None}
    if o["status"] == "no_answer":
        out["status"] = "annulled"
    elif o["status"] == "graded":
        s = w["lab"] + w["exam"] + w["oral"]
        total = 0 if s == 0 else (lab_v * w["lab"] + exam_v * w["exam"] + o["countedPct"] * w["oral"]) / s
        out.update({"status": "ready", "totalPct": r1(total), "grade": grade_of(g, r1(total))})
    return out


def pct_text(x: float | None) -> str:
    if x is None:
        return "—"
    return (str(int(x)) if float(x).is_integer() else str(x).replace(".", ",")) + " %"


def cap_hint(f: dict) -> str | None:
    """Подсказка, когда введённая устная оценка выше допустимой (зеркало capHint в core/grading.ts)."""
    o = f["oral"]
    if o["status"] != "graded" or not o["capped"]:
        return None
    return (f"Устная оценка не может быть выше меньшей из оценок за лабы ({pct_text(f['labPct'])}) и аттестацию "
            f"({pct_text(f['examPct'])}): введено {pct_text(o['enteredPct'])}, учтено {pct_text(o['countedPct'])}.")


def oral_row(con, user_id: int, chapter_id: str) -> dict | None:
    r = con.execute("SELECT o.*, u.last_name, u.first_name, u.middle_name FROM oral_grade o LEFT JOIN user u ON u.id = o.set_by "
                    "WHERE o.user_id = ? AND o.chapter_id = ?", (user_id, chapter_id)).fetchone()
    return oral_json(r)


def oral_json(r) -> dict | None:
    if not r:
        return None
    by = " ".join(x for x in (r["last_name"], r["first_name"]) if x) if "last_name" in r.keys() and r["last_name"] else None
    return {"enteredPct": r["entered_pct"], "noAnswer": bool(r["no_answer"]), "at": r["set_at"], "by": by,
            "comment": r["comment"]}


def oral_map(con, user_ids: list[int], chapter_id: str) -> dict[int, dict]:
    if not user_ids:
        return {}
    ph = ",".join("?" * len(user_ids))
    rows = con.execute(f"SELECT o.*, u.last_name, u.first_name, u.middle_name FROM oral_grade o LEFT JOIN user u ON u.id = o.set_by "
                       f"WHERE o.chapter_id = ? AND o.user_id IN ({ph})", [chapter_id] + list(user_ids)).fetchall()
    return {r["user_id"]: oral_json(r) for r in rows}


def oral_text(f: dict) -> str:
    """«72 %» / «72 % (введено 90 %)» / «не ответил» / «» — для CSV и примечаний (зеркало oralText в core/grading.ts)."""
    o = f["oral"]
    if o["status"] == "no_answer":
        return "не ответил"
    if o["status"] != "graded":
        return ""
    return pct_text(o["countedPct"]) + (f" (введено {pct_text(o['enteredPct'])})" if o["capped"] else "")


def total_text(f: dict) -> str:
    """«75,9 % · 4» / «ждёт устного ответа» / «аннулировано» (зеркало totalText в core/grading.ts)."""
    if f["status"] == "annulled":
        return "аннулировано"
    if f["status"] != "ready":
        return "ждёт устного ответа"
    return f"{pct_text(f['totalPct'])} · {f['grade']}"

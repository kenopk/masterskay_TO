"""Итоговая оценка по главе (CONTRACT §26, правки заказчика 31.12.2026): лабы + аттестация + устный ответ.

Правила (веса, пороги и перевод балла — server/grading.json, единственное место; демо — копия в bank.demo.json → grading):
- итог = (лабы·w.lab + аттестация·w.exam + устно·w.oral) / (w.lab + w.exam + w.oral), по умолчанию 20 / 30 / 50 %;
- лабы — среднее оценок работ главы (работа закрыта → % с первой попытки, иначе 0 — как «не сдано» в ведомости);
  аттестация — лучший % аттестации главы (не сдавал — 0);
- устная оценка — балл 0..oral.max (5), целый («устный ответ от 0 до 5, а не 100»);
- балл учитывается не выше меньшей из оценок за лабы и аттестацию, переведённых в балл по порогам grade
  (лабы 78 % → 4, аттестация 91 % → 5 → не выше 4); может быть ниже; введённый балл хранится и показывается рядом;
- в итог учтённый балл идёт процентом по таблице oral.toPct (5 → 100 %, 4 → 80 %, …, 0 → 0 %);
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
DEFAULT = {"weights": {"lab": 20, "exam": 30, "oral": 50}, "grade": [[85, "5"], [75, "4"], [50, "3"]], "gradeElse": "2",
           "oral": {"max": 5, "toPct": [[5, 100], [4, 80], [3, 60], [2, 40], [1, 20], [0, 0]]}}


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def load(path: str | None = None) -> dict:
    """Настройки итога; ошибка в файле → значения по умолчанию (кабинет не падает)."""
    g = json.loads(json.dumps(DEFAULT))
    try:
        raw = json.loads(Path(path or GRADING_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return g
    if isinstance(raw, dict):
        w = raw.get("weights")
        if isinstance(w, dict) and all(_num(w.get(k)) and w.get(k) >= 0 for k in ("lab", "exam", "oral")):
            g["weights"] = {k: w[k] for k in ("lab", "exam", "oral")}
        if isinstance(raw.get("grade"), list) and all(isinstance(x, list) and len(x) == 2 for x in raw["grade"]):
            g["grade"] = raw["grade"]
        if isinstance(raw.get("gradeElse"), (str, int)):
            g["gradeElse"] = str(raw["gradeElse"])
        o = raw.get("oral")
        if isinstance(o, dict):
            if isinstance(o.get("max"), int) and not isinstance(o.get("max"), bool) and 1 <= o["max"] <= 100:
                g["oral"]["max"] = o["max"]
            t = o.get("toPct")
            if (isinstance(t, list) and t and all(isinstance(x, list) and len(x) == 2 and _num(x[0]) and _num(x[1]) for x in t)):
                g["oral"]["toPct"] = sorted(([int(a), b] for a, b in t), key=lambda x: -x[0])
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


def points_of(g: dict, pct: float | None) -> int:
    """Процент лаб или аттестации → балл по тем же порогам оценки (85 → 5, 75 → 4, 50 → 3, иначе 2); нет — как 0 %.
    Оценка не числом (в файле настроек) → 0."""
    try:
        return int(grade_of(g, pct if pct is not None else 0))
    except ValueError:
        return 0


def oral_pct(g: dict, points: float | None) -> float | None:
    """Устный балл → процент для итога по oral.toPct (5 → 100 %, 4 → 80 %, …); ниже всех строк — 0."""
    if points is None:
        return None
    for p, pct in g["oral"]["toPct"]:
        if points >= p:
            return pct
    return 0


def pct_to_points(g: dict, pct: int | None) -> int | None:
    """Миграция прежней устной оценки 0..100 % → балл по тем же порогам оценки (90 → 5, 78 → 4, 60 → 3, 30 → 2)."""
    if pct is None:
        return None
    return max(0, min(g["oral"]["max"], points_of(g, pct)))


def final(lab: float | None, exam: float | None, oral: dict | None, g: dict | None = None) -> dict:
    """oral: {enteredPoints: int|None, noAnswer: bool, at?, by?, comment?} | None. Возвращает ChapterFinal (CONTRACT §26)."""
    g = g or load()
    w = g["weights"]
    lab_v = lab if lab is not None else 0
    exam_v = exam if exam is not None else 0
    lab_p, exam_p = points_of(g, lab), points_of(g, exam)
    cap = max(0, min(lab_p, exam_p, g["oral"]["max"]))
    o = {"status": "none", "enteredPoints": None, "countedPoints": None, "capPoints": cap, "labPoints": lab_p,
         "examPoints": exam_p, "max": g["oral"]["max"], "countedPct": None, "capped": False,
         "at": None, "by": None, "comment": None}
    if oral:
        o.update({"at": oral.get("at"), "by": oral.get("by"), "comment": oral.get("comment")})
        if oral.get("noAnswer"):
            o["status"] = "no_answer"
        elif oral.get("enteredPoints") is not None:
            e = int(oral["enteredPoints"])
            c = min(e, cap)
            o.update({"status": "graded", "enteredPoints": e, "countedPoints": c, "countedPct": oral_pct(g, c),
                      "capped": e > cap})
    out = {"weights": dict(w), "labPct": lab, "examPct": exam, "oral": o, "status": "waiting_oral",
           "totalPct": None, "grade": None,
           # пороги и перевод балла — чтобы «Как считается итог» в кабинете показал те же числа, что в server/grading.json
           "rules": {"grade": [list(x) for x in g["grade"]], "gradeElse": g["gradeElse"],
                     "oral": {"max": g["oral"]["max"], "toPct": [list(x) for x in g["oral"]["toPct"]]}}}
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


def pts_text(x: float | None) -> str:
    """Балл: «4», «3,5» (среднее по главам в ведомости), «—»."""
    if x is None:
        return "—"
    return str(int(x)) if float(x).is_integer() else str(r1(x)).replace(".", ",")


def cap_parts(f: dict) -> str:
    """«лабы 4 (78 %), аттестация 5 (91 %)» — откуда предел (зеркало capParts в core/grading.ts)."""
    o = f["oral"]
    return f"лабы {o['labPoints']} ({pct_text(f['labPct'])}), аттестация {o['examPoints']} ({pct_text(f['examPct'])})"


def cap_line(f: dict) -> str:
    """«Не выше 4 — меньшая из оценок: лабы 4 (78 %), аттестация 5 (91 %).»"""
    return f"Не выше {f['oral']['capPoints']} — меньшая из оценок: {cap_parts(f)}."


def scale_text(g: dict) -> str:
    """«5 → 100 %, 4 → 80 %, 3 → 60 %, 2 → 40 %, 1 → 20 %, 0 → 0 %» — перевод устного балла в итог (зеркало scaleText)."""
    return ", ".join(f"{p} → {pct_text(v)}" for p, v in g["oral"]["toPct"])


def thresholds_text(g: dict) -> str:
    """«85 % и выше → 5, 75 % → 4, 50 % → 3, ниже → 2» (зеркало thresholdsText)."""
    parts = [f"{th} %{' и выше' if i == 0 else ''} → {gr}" for i, (th, gr) in enumerate(g["grade"])]
    return ", ".join(parts + [f"ниже → {g['gradeElse']}"])


def how_total(g: dict) -> list[str]:
    """Текст «Как считается итог» (тот же, что в окне «Устный ответ» — howTotal в core/grading.ts)."""
    w = g["weights"]
    return [
        f"Итог = {w['lab']} % лабы + {w['exam']} % аттестация + {w['oral']} % устно.",
        f"Устная оценка — балл от 0 до {g['oral']['max']}, целый. В итог балл идёт так: {scale_text(g)}.",
        f"Устный балл не может быть выше меньшей из оценок за лабы и аттестацию, но может быть ниже. Проценты лаб и "
        f"аттестации переводятся в балл по порогам оценки: {thresholds_text(g)}.",
        "Оценка итога — по тем же порогам.",
    ]


def cap_hint(f: dict) -> str | None:
    """Подсказка, когда введённый устный балл выше допустимого (зеркало capHint в core/grading.ts)."""
    o = f["oral"]
    if o["status"] != "graded" or not o["capped"]:
        return None
    return (f"Устная оценка не может быть выше меньшей из оценок за лабы и аттестацию ({cap_parts(f)}): "
            f"введено {o['enteredPoints']}, учтено {o['countedPoints']}.")


def oral_row(con, user_id: int, chapter_id: str) -> dict | None:
    r = con.execute("SELECT o.*, u.last_name, u.first_name, u.middle_name FROM oral_grade o LEFT JOIN user u ON u.id = o.set_by "
                    "WHERE o.user_id = ? AND o.chapter_id = ?", (user_id, chapter_id)).fetchone()
    return oral_json(r)


def oral_json(r) -> dict | None:
    if not r:
        return None
    by = " ".join(x for x in (r["last_name"], r["first_name"]) if x) if "last_name" in r.keys() and r["last_name"] else None
    return {"enteredPoints": r["entered_points"], "noAnswer": bool(r["no_answer"]), "at": r["set_at"], "by": by,
            "comment": r["comment"]}


def oral_map(con, user_ids: list[int], chapter_id: str) -> dict[int, dict]:
    if not user_ids:
        return {}
    ph = ",".join("?" * len(user_ids))
    rows = con.execute(f"SELECT o.*, u.last_name, u.first_name, u.middle_name FROM oral_grade o LEFT JOIN user u ON u.id = o.set_by "
                       f"WHERE o.chapter_id = ? AND o.user_id IN ({ph})", [chapter_id] + list(user_ids)).fetchall()
    return {r["user_id"]: oral_json(r) for r in rows}


def oral_text(f: dict) -> str:
    """«4» / «4 (введено 5)» / «не ответил» / «» — для CSV и примечаний (зеркало oralText в core/grading.ts)."""
    o = f["oral"]
    if o["status"] == "no_answer":
        return "не ответил"
    if o["status"] != "graded":
        return ""
    return str(o["countedPoints"]) + (f" (введено {o['enteredPoints']})" if o["capped"] else "")


def total_text(f: dict) -> str:
    """«75,9 % · 4» / «ждёт устного ответа» / «аннулировано» (зеркало totalText в core/grading.ts)."""
    if f["status"] == "annulled":
        return "аннулировано"
    if f["status"] != "ready":
        return "ждёт устного ответа"
    return f"{pct_text(f['totalPct'])} · {f['grade']}"

"""Правила оценивания «Мастерской КСиК» (CONTRACT.md §12.3). Меняет преподаватель/администратор сервера.

Как поменять: отредактировать числа ниже и перезапустить процесс сервера (gunicorn/mod_wsgi перечитает модуль).
Оценки в профиле студента не хранятся, а считаются при каждом запросе — новое правило сразу действует на всех.
Оценка, выставленная преподавателем вручную (PATCH /api/t/students/{id}/grades), правилом не пересчитывается.
"""
from __future__ import annotations

# Оценка по доле верных ответов с первой попытки (%, включительно): ≥ 90 → 5, ≥ 75 → 4, ≥ 60 → 3, иначе 2.
GRADE_THRESHOLDS: list[tuple[int, int]] = [(90, 5), (75, 4), (60, 3)]
GRADE_MIN = 2

# Наряд «зачёт»: наряд закрыт на 100 % — все задания решены (ошибочные возвращаются другим вариантом,
# число возвратов не ограничено, т. е. наряд проходится «до конца» в бесконечном режиме).
# Оценка наряда — по доле заданий, решённых с первой попытки (firstTryPct прохождения, которое закрыло наряд).
WO_PASS_RULE = "closed"

# Аттестация: оценка по тому же правилу (доля верных); «допуск» — при результате ≥ ADMIT_PCT %.
# None — брать порог из банка заданий (attestation.passPct главы, по умолчанию 80).
ADMIT_PCT: int | None = 80

# Итог по главе (автоматический), когда глава зачтена (все наряды «зачёт» и допуск по аттестации):
#   "mean"        — среднее арифметическое оценок нарядов и аттестации, округление 4,5 → 5;
#   "attestation" — оценка аттестации.
# Пока глава не зачтена, автоматической итоговой оценки нет (null).
CHAPTER_GRADE_MODE = "mean"

# «Пройти наряд заново» (CONTRACT §14.2): сколько раз можно перепройти закрытый наряд, если преподаватель не задал
# своё число в кабинете (Ещё → Расписание). Результат первого закрытия остаётся в журнале, перепрохождения — отдельно.
RETAKES_DEFAULT = 3
RETAKES_MAX = 10


def grade_for(pct: float | int | None) -> int | None:
    """Оценка 2–5 по проценту или None, если процента нет."""
    if pct is None:
        return None
    for threshold, grade in GRADE_THRESHOLDS:
        if pct >= threshold:
            return grade
    return GRADE_MIN


def admit_pct(bank_pass_pct: int | None) -> int:
    if ADMIT_PCT is not None:
        return int(ADMIT_PCT)
    return int(bank_pass_pct if bank_pass_pct is not None else 80)


def chapter_grade(wo_grades: list[int | None], attestation_grade: int | None) -> int | None:
    if attestation_grade is None or any(g is None for g in wo_grades):
        return None
    if CHAPTER_GRADE_MODE == "attestation":
        return attestation_grade
    vals = [g for g in wo_grades if g is not None] + [attestation_grade]
    mean = sum(vals) / len(vals)
    return int(mean + 0.5)  # 4,5 → 5 (не банковское округление round())


def rules_json() -> dict:
    """Правила — в ответ профиля, чтобы клиент мог показать пороги."""
    return {"thresholds": [{"minPct": t, "grade": g} for t, g in GRADE_THRESHOLDS], "minGrade": GRADE_MIN,
            "woPass": WO_PASS_RULE, "admitPct": ADMIT_PCT if ADMIT_PCT is not None else 80,
            "chapterGrade": CHAPTER_GRADE_MODE}

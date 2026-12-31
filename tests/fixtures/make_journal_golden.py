"""Пересобрать tests/fixtures/journal-golden.json (раунд C): модель-фикстура → части книги по server/journal.py.
Тот же файл проверяет tests/web/journal.test.ts (web/src/core/xlsx.ts) — так демо и сервер дают одну и ту же ведомость.
Запуск из app/: python3 -I tests/fixtures/make_journal_golden.py. Имена — вымышленные («Студент 1…»)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from server import journal  # noqa: E402

def info(score, status, closed=None, answers=0, passes=0, last=None, ftp=None, locked=False, solved=0, total=0, flags=None):
    out = {"score": score, "status": status, "closedAt": closed, "answers": answers, "passes": passes, "lastAt": last,
           "firstTryPct": ftp, "locked": locked, "solved": solved, "total": total}
    if flags:   # §25: флаги с номерами заданий (как у студента) — строки в примечании
        out["flags"] = flags
    return out


FLAGS = [{"kind": "copy", "n": 3, "nos": [4, 15, 22]}, {"kind": "screenshot", "n": 1, "nos": [15]},
         {"kind": "tab_hidden", "n": 11, "nos": [1, 2, 3, 5, 8, 9, 10, 12, 14]}, {"kind": "paste", "n": 2, "nos": []}]

MODEL = {
    "title": "Оценочная ведомость — Мастерская КСиК", "generatedAt": "2026-12-30T06:30:00Z", "tzMin": 180,
    "prCols": 5, "labCols": 4, "weights": {"lab": 20, "pr": 0, "final": 30, "oral": 50},
    "grade": [[85, "5"], [75, "4"], [50, "3"]], "gradeElse": "2",
    "pr": [{"woId": "wo-1.2", "no": "1.2", "title": "Нет связи", "chapter": "ch1", "chapterTitle": "Глава 1. Архитектура"},
           None,
           {"woId": "wo-1.3", "no": "1.5", "title": "Плата: что куда & <разъёмы>", "chapter": "ch1", "chapterTitle": "Глава 1. Архитектура"}],
    # правка 31.12: в главе 1 три работы — Лаб №3 = 1.3 (wo-1.11); четвёртый столбец пуст (итого ЛР — среднее по заполненным)
    "lab": [{"woId": "wo-1.9", "no": "1.1", "title": "Системный блок изнутри", "chapter": "ch1", "chapterTitle": "Глава 1. Архитектура"},
            {"woId": "wo-1.10", "no": "1.2", "title": "Платы микроконтроллеров", "chapter": "ch1", "chapterTitle": "Глава 1. Архитектура"},
            {"woId": "wo-1.11", "no": "1.3", "title": "Интерфейсы, слоты и разъёмы материнской платы", "chapter": "ch1",
             "chapterTitle": "Глава 1. Архитектура"}],
    "finalNos": [1],
    "groups": [
        {"name": "52-55", "students": [
            {"name": "Студент 1", "pr": {"1": info(87, "closed", "2026-12-29T11:05:00Z", 31, 1, "2026-12-29T11:05:00Z", 87, True, 26, 26),
                                         "3": info(0, "in_progress", None, 12, 2, "2026-12-30T08:59:30Z", None, False, 7, 50, FLAGS)},
             "lab": {"1": info(100, "closed", "2026-12-28T09:00:00Z", 63, 1, "2026-12-28T09:00:00Z", 100, True, 63, 63),
                     "2": info(90, "closed", "2026-12-29T15:40:00Z", 340, 1, "2026-12-29T15:40:00Z", 90, True, 340, 340),
                     "3": info(0, "in_progress", None, 20, 1, "2026-12-30T09:10:00Z", None, False, 18, 169)},
             "final": {"score": 72, "parts": [{"chapter": "ch1", "no": 1, "title": "Глава 1. Архитектура", "scorePct": 72, "passed": True,
                                               "at": "2026-12-30T07:15:00Z", "attempts": 1}]},
             # §26: устный ответ выше лаб и аттестации — учтено не выше меньшей (72), в примечании введено/учтено
             "oral": {"score": 72, "text": None, "parts": [{"chapter": "ch1", "no": 1, "title": "Глава 1. Архитектура",
                      "status": "graded", "enteredPct": 90, "countedPct": 72, "capped": True, "labPct": 100, "examPct": 72,
                      "at": "2026-12-30T08:00:00Z", "by": "Петров Пётр"}]}},
            {"name": "Студент 2", "pr": {"1": info(0, "not_started"), "3": info(0, "not_started")},
             "lab": {"1": info(33, "closed", "2026-12-27T21:30:00Z", 80, 3, "2026-12-27T21:30:00Z", 33),
                     "2": info(0, "not_started"), "3": info(0, "not_started")},
             "final": {"score": 0, "parts": [{"chapter": "ch1", "no": 1, "title": "Глава 1. Архитектура", "scorePct": None,
                                              "passed": False, "at": None, "attempts": 0}]},
             "oral": {"score": None, "text": "не ответил", "parts": [{"chapter": "ch1", "no": 1, "title": "Глава 1. Архитектура",
                      "status": "no_answer", "enteredPct": None, "countedPct": None, "capped": False, "labPct": 33,
                      "examPct": None, "at": "2026-12-30T08:10:00Z", "by": None}]}},
            {"name": "Студент 3", "pr": {}, "lab": {"1": info(80, "closed", "2026-12-28T10:00:00Z", 30, 1, "2026-12-28T10:00:00Z", 80),
                                                     "3": info(70, "closed", "2026-12-29T12:00:00Z", 190, 1, "2026-12-29T12:00:00Z", 70, False, 169, 169)},
             "final": {"score": 90, "parts": [{"chapter": "ch1", "no": 1, "title": "Глава 1. Архитектура", "scorePct": 90,
                                               "passed": True, "at": "2026-12-30T07:20:00Z", "attempts": 1}]},
             "oral": {"score": None, "text": None, "parts": [{"chapter": "ch1", "no": 1, "title": "Глава 1. Архитектура",
                      "status": "none", "enteredPct": None, "countedPct": None, "capped": False, "labPct": 80, "examPct": 90,
                      "at": None, "by": None}]}}]},
        {"name": "53-55", "students": []},
    ],
}

if __name__ == "__main__":
    parts = journal.render_parts(MODEL)
    out = ROOT / "tests" / "fixtures" / "journal-golden.json"
    out.write_text(json.dumps({"model": MODEL, "parts": parts}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(out, len(parts), "частей")

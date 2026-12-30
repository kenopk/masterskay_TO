"""Без повторов фото и случайный выбор (CONTRACT §14.1, §14.1а): студент не видит одно и то же фото дважды — ни в
другом задании, ни при повторном входе в работу, ни при «Пройти работу заново», ни при возврате после ошибки, ни в
аттестации; при каждом открытии работы экземпляры с фото выбираются случайно.

Правила:
- photo_seen — какие фото студенту уже показывались (запись сразу при выдаче экземпляра задания; повтор той же
  попытки после ошибки — тот же экземпляр, это не новый показ);
- выбор экземпляра с фото — СЛУЧАЙНЫЙ (secrets.SystemRandom, без зависимости от студента, варианта и задания) среди
  экземпляров, у которых ни одно фото ещё не видено;
- невиденных не осталось — экземпляр с наименьшим числом виденных фото, при равенстве — у которого первое
  показываемое фото не видено, затем наименее давно показанное (last_at), затем случайно; attempt.photo_repeat = 1:
  счётчик «повтор фото» в карточке студента у преподавателя;
- задание без фото — экземпляр варианта студента, как раньше (§6.3).
"""
from __future__ import annotations

import secrets

_rng = secrets.SystemRandom()


def seen_map(con, user_id: int) -> dict[str, str]:
    return {r["photo_id"]: r["last_at"] for r in con.execute(
        "SELECT photo_id, last_at FROM photo_seen WHERE user_id = ?", (user_id,))}


def lead_photo(b, item: dict) -> str | None:
    """Фото, которое студент видит первым: у серии — фото первого шага, иначе первое фото экземпляра."""
    ps = b.photos_of(item)
    if not ps:
        return None
    steps = (item["public"].get("payload") or {}).get("steps") or []
    try:
        return ps[int(steps[0]["photo"])] if steps else ps[0]
    except (KeyError, IndexError, TypeError, ValueError):
        return ps[0]


def choose(b, key: str, variant: int, seen: dict[str, str], rng=None) -> tuple[int, int, bool]:
    """(экземпляр, вариант, повтор фото)."""
    rng = rng or _rng
    vmap = b.vmap[key]
    nominal = vmap[variant - 1]
    all_inst = b.instances.get(key, [nominal])
    pics = {i: b.photos_of(b.items[(key, i)]) for i in all_inst}
    with_photo = [i for i in all_inst if pics[i]]
    if not with_photo:
        return nominal, variant, False

    def rank(i: int) -> tuple:
        ps = pics[i]
        n = sum(1 for p in ps if p in seen)
        return (n, lead_photo(b, b.items[(key, i)]) in seen, max((seen.get(p, "") for p in ps), default=""))

    ranks = {i: rank(i) for i in with_photo}
    best = min(ranks.values())
    inst = rng.choice(sorted(i for i in with_photo if ranks[i] == best))
    # вариант для подписи: запрошенный, если он и есть этот экземпляр, иначе первый вариант с этим экземпляром
    back = variant if vmap[variant - 1] == inst else (vmap.index(inst) + 1 if inst in vmap else variant)
    return inst, back, best[0] > 0


def mark_seen(con, user_id: int, photo_id: str | None, t: str) -> None:
    if not photo_id:
        return
    con.execute("INSERT INTO photo_seen(user_id, photo_id, first_at, last_at, times) VALUES (?, ?, ?, ?, 1) "
                "ON CONFLICT(user_id, photo_id) DO UPDATE SET last_at = excluded.last_at, times = times + 1",
                (user_id, photo_id, t, t))


def stats(con, user_id: int) -> dict:
    """Для карточки студента: сколько разных фото видел, сколько раз выдано уже виденное (и когда последний раз)."""
    seen = con.execute("SELECT COUNT(*) FROM photo_seen WHERE user_id = ?", (user_id,)).fetchone()[0]
    r = con.execute("SELECT COUNT(*) AS n, MAX(shown_at) AS last FROM attempt WHERE user_id = ? AND photo_repeat = 1",
                    (user_id,)).fetchone()
    tasks = [x[0] for x in con.execute("SELECT DISTINCT task_key FROM attempt WHERE user_id = ? AND photo_repeat = 1 "
                                       "ORDER BY task_key", (user_id,))]
    return {"seen": seen, "repeats": r["n"], "lastRepeatAt": r["last"], "repeatTasks": tasks}

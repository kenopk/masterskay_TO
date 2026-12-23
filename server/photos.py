"""Без повторов фото (CONTRACT §14.1): студент не видит одно и то же фото дважды — ни в другом задании,
ни при «Пройти наряд заново», ни при возврате после ошибки, ни в аттестации.

Правила:
- photo_seen — какие фото студенту уже показывались (запись при выдаче нового экземпляра задания; повтор той же
  попытки после ошибки — тот же экземпляр, это не новый показ);
- выбор экземпляра детерминирован: сначала экземпляр варианта студента (§6.3); если его фото уже видено — первый
  вариант по шагу возврата v_k (§6.5) с невиденным фото; затем любой экземпляр с невиденным фото по хешу
  H("fresh|задание|вариант|экземпляр");
- невиденных фото в пуле задания не осталось — наименее давно показанное (last_at), attempt.photo_repeat = 1:
  счётчик «повтор фото» в карточке студента у преподавателя.
"""
from __future__ import annotations

from . import bank as bankmod


def seen_map(con, user_id: int) -> dict[str, str]:
    return {r["photo_id"]: r["last_at"] for r in con.execute(
        "SELECT photo_id, last_at FROM photo_seen WHERE user_id = ?", (user_id,))}


def choose(b, key: str, variant: int, seen: dict[str, str]) -> tuple[int, int, bool]:
    """(экземпляр, вариант, повтор фото). Задание без фото — экземпляр варианта, как раньше."""
    vmap = b.vmap[key]
    pics = lambda i: b.photos_of(b.items[(key, i)])  # noqa: E731  серия — несколько фото: свежий, если не видено ни одно
    unseen = lambda i: not any(p in seen for p in pics(i))  # noqa: E731
    last = lambda i: max((seen.get(p, "") for p in pics(i)), default="")  # noqa: E731
    nominal = vmap[variant - 1]
    all_inst = b.instances.get(key, [nominal])
    if not any(pics(i) for i in all_inst):
        return nominal, variant, False
    if unseen(nominal):
        return nominal, variant, False
    for k in range(1, bankmod.VARIANTS):
        vk = bankmod.return_variant(variant, k)
        i = vmap[vk - 1]
        if unseen(i):
            return i, vk, False
    fresh = [i for i in all_inst if unseen(i)]
    if fresh:
        return min(fresh, key=lambda i: (bankmod.H(f"fresh|{key}|{variant}|{i}"), i)), variant, False
    # все фото пула уже видены — наименее давно показанное
    best = min(all_inst, key=lambda i: (last(i), bankmod.H(f"fresh|{key}|{variant}|{i}"), i))
    back = next((v for v in range(1, bankmod.VARIANTS + 1) if vmap[v - 1] == best), variant)
    return best, back, True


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

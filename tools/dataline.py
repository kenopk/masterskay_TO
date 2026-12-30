"""«Линия данных» (раунд B, 30.12.2026) — расширение движка uartbuild («Построй кадр UART»): генератор экземпляров.

Режимы payload.mode:
* "line" — дан двоичный код (или HEX) из 1–4 байт; линия везде 0; студент кликом поднимает импульс (бит = 1) там, где
  нужно. Порядок бит на линии — order: "msb" (старший первым) | "lsb" (младший первым).
* "spi"  — то же на линии MOSI под тактами SCK; режим SPI задаётся cpol/cpha (0/1): выборка по переднему фронту SCK
  при CPHA = 0, по заднему — при CPHA = 1; простой SCK — CPOL. Порядок обычно msb (как у большинства датчиков).
Ответ студента: {bits: [0|1 …]} — 8·n бит в порядке по времени (слева направо). Ключ: {bits, okText}.
Генератор content: {"kind": "data-line", "mode": "line"|"spi", "order": "msb"|"lsb", "bytes": 1..4, "show": "bin"|"hex",
"count": 1..200, "seed": "строка", "spi": [[cpol, cpha], …]}. Детерминированно (sha256 от seed и номера).
"""
from __future__ import annotations

import hashlib

MODES = ("line", "spi")


def shown(b: int, show: str) -> str:
    return f"0x{b:02X}" if show == "hex" else f"{b >> 4:04b} {b & 15:04b}"


def line_bits(data: list[int], order: str) -> list[int]:
    out: list[int] = []
    for b in data:
        out += [(b >> (7 - k)) & 1 for k in range(8)] if order == "msb" else [(b >> k) & 1 for k in range(8)]
    return out


def expand(gen: dict, err) -> tuple[list[dict], list[dict]]:
    mode, order, show = gen.get("mode", "line"), gen.get("order", "msb"), gen.get("show", "bin")
    n, count = gen.get("bytes", 1), gen.get("count", 100)
    if mode not in MODES or order not in ("msb", "lsb") or show not in ("bin", "hex"):
        err("data-line: mode = line | spi, order = msb | lsb, show = bin | hex")
        return [], []
    if not isinstance(n, int) or not 1 <= n <= 4 or not isinstance(count, int) or not 1 <= count <= 200:
        err("data-line: bytes 1..4, count 1..200")
        return [], []
    spi = gen.get("spi") or [[0, 0]]
    if mode == "spi" and not all(isinstance(m, list) and len(m) == 2 and all(x in (0, 1) for x in m) for m in spi):
        err("data-line: spi — список пар [cpol, cpha] из 0/1")
        return [], []
    seed = str(gen.get("seed", "line"))
    insts, answers, seen = [], [], set()
    i = 0
    while len(insts) < count and i < count * 20:
        h = hashlib.sha256(f"{seed}:{i}".encode()).digest()
        i += 1
        data = [x for x in h[:n]]
        if any(x in (0x00, 0xFF) for x in data) or tuple(data) in seen:
            continue
        seen.add(tuple(data))
        bits = line_bits(data, order)
        cpol, cpha = spi[len(insts) % len(spi)] if mode == "spi" else (None, None)
        tag = "".join(f"{x:02x}" for x in data)
        payload = {"mode": mode, "show": show, "bytes": [shown(x, show) for x in data], "n": n, "order": order}
        if mode == "spi":
            payload.update({"cpol": cpol, "cpha": cpha})
        insts.append({"id": f"{mode[0]}{tag}" + (f"m{cpol * 2 + cpha}" if mode == "spi" else ""), "payload": payload})
        first = "старший" if order == "msb" else "младший"
        edge = ""
        if mode == "spi":
            edge = (f" Режим SPI {cpol * 2 + cpha} (CPOL = {cpol}, CPHA = {cpha}): ведомый читает MOSI по "
                    f"{'переднему' if cpha == 0 else 'заднему'} фронту SCK.")
        answers.append({"bits": bits, "okText": f"Верно. {' · '.join(payload['bytes'])} — на линии {first} бит первым: "
                                                f"{''.join(map(str, bits))}.{edge}"})
    if len(insts) < count:
        err(f"data-line: набралось {len(insts)} разных экземпляров из {count}")
    return insts, answers


def check_key(payload: dict, ans: dict) -> str | None:
    """Ошибка сборки или None: ключ согласован с payload (8·n бит)."""
    bits = ans.get("bits")
    n = payload.get("n")
    if not isinstance(n, int) or not isinstance(bits, list) or len(bits) != 8 * n or any(b not in (0, 1) for b in bits):
        return "uartbuild/line: в ключе bits — 8·n значений 0/1"
    if payload.get("mode") == "spi" and (payload.get("cpol") not in (0, 1) or payload.get("cpha") not in (0, 1)):
        return "uartbuild/spi: cpol и cpha — 0 или 1"
    return None

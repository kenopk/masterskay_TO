#!/usr/bin/env python3
"""Демо-задания новых механик раунда «Лабы и интерактив» (23.12.2026, ПРОГРАММИСТ-1) + места неисправности на стенде.

Идемпотентно: задание с тем же id заменяется, остальное в работе не трогается. После перезапуска генераторов МЕТОДИСТА
(они перезаписывают работы) — снова `python3 -I tools/add_lab_tasks.py`. Куда ставить задания — список PLACE (меняет МЕТОДИСТ).
Только стандартная библиотека.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.lab_content import ERROR_CODES, PLACE_MORE, TASKS_MORE  # noqa: E402  (контент раунда 3, МЕТОДИСТ)

# работа → задания (id задания уникален в работе; номер — следующий после последнего). Задание из TASKS, которого
# нет в PLACE у работы, из этой работы убирается (перенос между работами).
PLACE = {
    "chapter-1/wo-1.9": ["lab1"],
    "chapter-1/wo-1.10": ["lab2", "whatis", "tagmcu", "linebits", "linebits2", "spibits"],   # раунд B: линия данных → работа 1.2
    "chapter-1/wo-1.2": ["uartbin", "uartbuild"],
    # порядок сборки без фото шагов — не в Лабу 1 (заказчик: «порядок сборки по фото»), а в работу «Сборка» главы 2
    "chapter-2/wo-2.15": ["order"],
}
# раунд 3 (tools/lab_content.py): дописать задания; в работах Лаб — порядок показа ниже (фото и текст чередуются)
for _wo, _ids in PLACE_MORE.items():
    PLACE.setdefault(_wo, [])
    PLACE[_wo] += [i for i in _ids if i not in PLACE[_wo]]
LAB_ORDER = {
    "chapter-1/wo-1.9": ["lab1", "l1whatis", "q-bus", "lab1case", "l1cool", "q-air", "l1all", "lab1board", "l1slot", "q-slot", "l1count",
                         "lab1power", "l1power", "q-psu", "q-fanhdr", "lab1front", "l1drive", "q-drive", "l1tag", "l1compare", "l1defect", "q-form",
                         "q-cmos", "q-to"],
    "chapter-1/wo-1.10": ["lab2", "whatis", "q-usbuart", "lab2pwr", "l2usb", "q-usbtype", "q-ldo", "l2chip", "lab2core", "q-clk", "l2conn",
                          "q-dbg", "tagmcu", "lab2io", "l2btn", "q-boot", "l2all", "q-led", "l2count", "l2compare",
                          "linebits", "linebits2", "spibits"],
}
for _wo, _ids in LAB_ORDER.items():
    assert sorted(_ids) == sorted(PLACE[_wo]), (_wo, set(_ids) ^ set(PLACE[_wo]))
    PLACE[_wo] = list(_ids)

# новые работы Лаб (order-v3 МЕТОДИСТА §6): создаются, если файла нет; ставятся ПЕРВЫМИ в chapter.json
# (и их участки — первыми в sections: экран главы показывает работы по участкам)
NEW_WO = {
    "chapter-1/wo-1.9": {"id": "wo-1.9", "section": "1.9", "no": "Лаба 1", "title": "Системный блок изнутри",
                         "client": "Учебная мастерская 105",
                         "request": "Разбираем системные блоки перед ремонтом. Покажите каждый узел: блок питания, плату, память, видеокарту, охлаждение, разъёмы и колодки."},
    "chapter-1/wo-1.10": {"id": "wo-1.10", "section": "1.10", "no": "Лаба 2", "title": "Плата МК до винтика",
                          "client": "Кружок робототехники",
                          "request": "Получили разные платы микроконтроллеров. Найдите на каждой МК, USB, кнопки, стабилизатор, преобразователь интерфейсов, разъёмы отладки и выводы."},
}
NEW_SECTIONS = [{"id": "1.9", "title": "Системный блок изнутри", "lecture": None},
                {"id": "1.10", "title": "Плата МК до винтика", "lecture": None}]

PC_FANS = ["fan_front", "fan_rear", "fan_top", "fan_bottom", "fan_side", "fan_case"]

TASKS: dict[str, tuple[dict, dict | None]] = {
    # ---------- Лаба 1 «Системный блок изнутри» (база pc; пока она пустая — и материнские платы mb) ----------
    "lab1": ({
        "id": "lab1", "type": "T20", "engine": "series", "level": "Б", "pk": ["ПК 3.1"],
        "title": "Системный блок изнутри: найди узлы на четырёх фото.",
        "sub": "Вопросы идут вперемешку по разным фото. Кликни по узлу, потом «Дальше». Проверка — в конце серии.",
        "draft": "серия: база pc наполняется, пока вопросы и по фото материнских плат",
        "series": {"base": ["pc", "mb"], "photos": 4, "steps": 12, "instances": 60, "minStatus": "checked", "asks": [
            {"id": "psu", "title": "Найди блок питания.", "accept": ["psu"]},
            {"id": "gpu", "title": "Найди видеокарту.", "accept": ["gpu"]},
            {"id": "cooler", "title": "Найди кулер процессора.", "accept": ["cpu_cooler", "cooler"]},
            {"id": "casefan", "title": "Найди вентилятор охлаждения корпуса (любой).", "accept": PC_FANS,
             "errors": {"cpu_cooler": "E-PC-COOLER"}},
            {"id": "ram", "title": "Найди оперативную память (модуль или слот DIMM).", "accept": ["ram", "dimm"]},
            {"id": "socket", "title": "Найди процессорный сокет.", "accept": ["socket"]},
            {"id": "atx24", "title": "Найди основной разъём питания платы ATX 24-pin.", "accept": ["atx24"]},
            {"id": "eps", "title": "Найди разъём питания процессора (EPS 4/8-pin).", "accept": ["eps"]},
            {"id": "pcie16", "title": "Найди слот PCIe x16.", "accept": ["pcie16"]},
            {"id": "pcie1", "title": "Найди слот PCIe x1.", "accept": ["pcie1"]},
            {"id": "pci", "title": "Найди слот PCI (старый, белый, длинный).", "accept": ["pci"]},
            {"id": "sata", "title": "Найди разъёмы SATA на плате.", "accept": ["sata"]},
            {"id": "vrm", "title": "Найди VRM — питание процессора (или его радиатор).", "accept": ["vrm"]},
            {"id": "cmos", "title": "Найди батарейку CMOS.", "accept": ["cmos"]},
            {"id": "chipset", "title": "Найди чипсет / южный мост (или его радиатор).", "accept": ["chipset", "sb"]},
            {"id": "nb", "title": "Найди северный мост (или его радиатор).", "accept": ["nb"]},
            {"id": "m2", "title": "Найди слот M.2.", "accept": ["m2", "m2_ssd"]},
            {"id": "cpufan", "title": "Найди колодку CPU_FAN.", "accept": ["cpu_fan"]},
            {"id": "fpanel", "title": "Найди колодку передней панели F_PANEL.", "accept": ["f_panel"]},
            {"id": "usb3h", "title": "Найди колодку USB 3.x.", "accept": ["usb3_hdr"]},
            {"id": "cage", "title": "Найди корзину (салазки) для дисков.", "accept": ["drive_cage", "drive_sled"]},
            {"id": "io", "title": "Найди блок разъёмов задней панели (I/O).", "accept": ["io", "io_shield"]},
        ]},
    }, None),
    # ---------- Лаба 2 «Плата МК до винтика» ----------
    "lab2": ({
        "id": "lab2", "type": "T20", "engine": "series", "level": "Б", "pk": ["ПК 3.1"],
        "title": "Плата МК до винтика: найди узлы на четырёх разных платах.",
        "sub": "Вопросы идут вперемешку по разным платам. «Type-C» — только разъём Type-C, «micro-USB» — только micro-USB.",
        "series": {"base": "mcu", "photos": 4, "steps": 12, "instances": 60, "minStatus": "checked", "asks": [
            {"id": "mcu", "title": "Найди микроконтроллер (или модуль с ним).", "accept": ["mcu", "module"]},
            {"id": "usb", "title": "Найди разъём USB.", "accept": ["usb", "usbc", "usb_micro", "usb_mini", "usb_b"]},
            {"id": "usbc", "title": "Найди разъём USB **Type-C**.", "accept": ["usbc"]},
            {"id": "usbmicro", "title": "Найди разъём **micro-USB**.", "accept": ["usb_micro"]},
            {"id": "reset", "title": "Найди кнопку сброса (RESET / EN).", "accept": ["btn_reset"]},
            {"id": "boot", "title": "Найди кнопку BOOT.", "accept": ["btn_boot"]},
            {"id": "user", "title": "Найди пользовательскую кнопку.", "accept": ["btn_user"]},
            {"id": "uart", "title": "Найди преобразователь интерфейсов USB-UART.", "accept": ["uart"]},
            {"id": "ldo", "title": "Найди стабилизатор напряжения (например, 5 → 3,3 В).", "accept": ["ldo", "ldo_33", "ldo_5"]},
            {"id": "crystal", "title": "Найди кварцевый резонатор микроконтроллера.", "accept": ["crystal"]},
            {"id": "icsp", "title": "Найди разъём ICSP.", "accept": ["icsp"]},
            {"id": "swd", "title": "Найди разъём отладки SWD / JTAG.", "accept": ["swd", "jtag"]},
            {"id": "led", "title": "Найди светодиоды индикации.", "accept": ["leds", "led_user", "led_misc", "led_power", "rgb_led"]},
            {"id": "antenna", "title": "Найди антенну.", "accept": ["antenna"]},
            {"id": "dc", "title": "Найди гнездо внешнего питания.", "accept": ["dc_jack"]},
            {"id": "gpio", "title": "Найди выводы GPIO (гребёнку или гнёзда).", "accept": ["pins", "hdr_digital", "hdr_analog", "gpio", "arduino", "morpho"]},
            {"id": "power", "title": "Найди разъём POWER (5V, 3.3V, GND).", "accept": ["hdr_power"]},
        ]},
    }, None),
    # ---------- что это / подпиши (платы МК) ----------
    "whatis": ({
        "id": "whatis", "type": "T21", "engine": "choice", "level": "Б", "pk": ["ПК 3.1"],
        "title": "Что это за узел на плате? Он подсвечен на фото.",
        "pool": {"base": "mcu", "whatis": True, "minStatus": "checked", "k": 4, "perPhoto": 3,
                 "title": "Что это за узел на плате? Он подсвечен на фото.",
                 "labels": {"mcu": "микроконтроллер", "uart": "преобразователь USB-UART", "ldo": "стабилизатор напряжения",
                            "crystal": "кварцевый резонатор", "btn_reset": "кнопка сброса", "icsp": "разъём ICSP",
                            "dc_jack": "гнездо внешнего питания", "antenna": "антенна", "usb": "разъём USB",
                            "btn_boot": "кнопка BOOT", "module": "модуль ESP32 под экраном", "hdr_power": "разъём POWER"}},
    }, None),
    "tagmcu": ({
        "id": "tagmcu", "type": "T22", "engine": "label", "level": "Б", "pk": ["ПК 3.1"],
        "title": "Подпиши узлы платы: перетащи названия на номера.",
        "sub": "На телефоне: нажми на номер, потом на название. В списке есть лишние.",
        "pool": {"base": "mcu", "minStatus": "checked", "pins": True, "perPhoto": 2,
                 "labels": {"mcu": ["mcu", "микроконтроллер"], "uart": ["uart", "преобразователь USB-UART"],
                            "ldo": ["ldo", "стабилизатор напряжения"], "crystal": ["crystal", "кварцевый резонатор"],
                            "btn_reset": ["reset", "кнопка сброса"], "usb": ["usb", "разъём USB"]},
                 "ignore": ["pins", "marking", "hdr_digital", "hdr_analog", "hdr_power", "leds", "led_misc", "icsp", "dc_jack",
                            "antenna", "module", "btn_boot", "btn_other", "rgb_led", "arduino", "loose_header", "battery", "uext",
                            "swd", "morpho", "stlink_mcu", "jp_stlink", "crystal_stlink", "boot_jp", "btn_user"],
                 "extra": [["eth", "микросхема Ethernet PHY", "E-LABEL-WRONG"], ["flash", "внешняя flash-память", "E-LABEL-WRONG"],
                           ["jtag", "разъём JTAG", "E-LABEL-WRONG"], ["eeprom", "EEPROM", "E-LABEL-WRONG"]]},
    }, None),
    # ---------- сравни (материнские платы) ----------
    "compare": ({
        "id": "compare", "type": "T23", "engine": "choice", "level": "Б", "pk": ["ПК 3.1"],
        "title": "Сравни две платы: на каком фото есть нужный узел?",
        "draft": "сравни: «нет узла» = нет зоны на полностью размеченном фото",
        "pool": {"base": "mb", "compare": True, "minStatus": "checked", "asks": [
            {"id": "m2", "needZones": ["m2"], "title": "На каком фото есть слот M.2?"},
            {"id": "ide", "needZones": ["ide"], "title": "На какой плате есть разъём IDE (PATA)?"},
            {"id": "pci", "needZones": ["pci"], "title": "На какой плате есть слот PCI?"},
            {"id": "nb", "needZones": ["nb"], "title": "На какой плате есть отдельный северный мост?"},
        ]},
    }, None),
}

TASKS.update(TASKS_MORE)   # раунд 3: lab1, lab2, whatis, compare переопределены там же

ORDER_STEPS = [
    ("s1", "Установить стойки и заглушку задней панели в корпус"),
    ("s2", "Поднять рычаг сокета и установить процессор по ключу"),
    ("s3", "Нанести термопасту и установить кулер процессора"),
    ("s4", "Установить модули памяти в слоты DIMM"),
    ("s5", "Закрепить материнскую плату в корпусе"),
    ("s6", "Подключить ATX 24-pin и EPS к плате"),
]
TASKS["order"] = ({
    "id": "order", "type": "T25", "engine": "order", "level": "Б", "pk": ["ПК 3.1"],
    "title": "Порядок сборки: расставь шаги по порядку.",
    "sub": "Перетащи карточки или нажимай стрелки ↑ ↓.",
    "draft": "порядок: нужны фото шагов сборки (своя съёмка)",
    "instances": [
        {"id": "atx", "photos": ["sock-am4", "mb-b450-tuf"], "payload": {"items": [
            {"id": s, "text": t, **({"photo": "sock-am4"} if s == "s2" else {"photo": "mb-b450-tuf"} if s == "s5" else {})}
            for s, t in ORDER_STEPS]}},
        {"id": "short", "payload": {"items": [{"id": s, "text": t} for s, t in ORDER_STEPS[1:5]]}},
    ],
}, {"atx": {"order": [s for s, _ in ORDER_STEPS], "okText": "Верно. Процессор, кулер и память удобнее ставить до установки платы в корпус."},
    "short": {"order": [s for s, _ in ORDER_STEPS[1:5]], "okText": "Верно. Сначала процессор, затем кулер и память, потом плата в корпус."}})

# ---------- UART: чтение с ответом в двоичном виде и построение кадра ----------
TASKS["uartbin"] = ({
    "id": "uartbin", "type": "T06", "engine": "uart", "level": "Б", "pk": ["ПК 3.1"],
    "title": "Кадр UART 8N1. Запиши переданный байт в **двоичном** виде.",
    "sub": "По линии биты идут младшим вперёд, а число записываем старшим битом слева: прочитай клетки 8 → 1.",
    "generator": {"kind": "uart-byte", "ask": "bin", "chars": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"},
}, None)
TASKS["uartbuild"] = ({
    "id": "uartbuild", "type": "T26", "engine": "uartbuild", "level": "Б", "pk": ["ПК 3.1"],
    "title": "Построй кадр UART 8N1.",
    "generator": {"kind": "uart-build", "show": "hex", "chars": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ!#%*+-?@",
                  "title": "Построй кадр UART 8N1 для байта **{hex}** (**_HEX_** — шестнадцатеричная система счисления).",
                  "sub": "Кликни по клетке — она переключится между 0 и 1. Не забудь старт-бит и стоп-бит."},
}, None)

# ---------- раунд B: «линия данных» и SPI — режимы uartbuild (tools/dataline.py, CONTRACT.md §21) ----------
L12_LINE = {"label": "Лекция 1.2 «Архитектура интерфейсов»", "url": None}
TASKS["linebits"] = ({
    "id": "linebits", "type": "T26", "engine": "uartbuild", "level": "Б", "pk": ["ПК 3.1"],
    "title": "Линия данных: поставь биты байта на линию.",
    "sub": "Линия везде 0. Кликни по клетке — поднимется прямоугольный импульс (бит 1); повторный клик опустит его. Первым идёт старший бит.",
    "generator": {"kind": "data-line", "mode": "line", "order": "msb", "bytes": 1, "show": "bin", "count": 100, "seed": "linebits"},
}, None)
TASKS["linebits2"] = ({
    "id": "linebits2", "type": "T26", "engine": "uartbuild", "level": "О", "pk": ["ПК 3.1"],
    "title": "Линия данных: два байта, младший бит первым (как в UART).",
    "sub": "Байты даны в HEX. Переведи каждый в двоичный вид по тетрадам и поставь биты младшим вперёд.",
    "generator": {"kind": "data-line", "mode": "line", "order": "lsb", "bytes": 2, "show": "hex", "count": 100, "seed": "linebits2"},
}, None)
TASKS["spibits"] = ({
    "id": "spibits", "type": "T26", "engine": "uartbuild", "level": "О", "pk": ["ПК 3.1"],
    "title": "SPI: поставь биты на линии MOSI под тактами SCK.",
    "sub": "Ведомый читает MOSI по фронту SCK, отмеченному ▼ (режим SPI — в задании). Старший бит первым, CS активен низким уровнем.",
    "generator": {"kind": "data-line", "mode": "spi", "order": "msb", "bytes": 1, "show": "bin", "count": 100, "seed": "spibits",
                  "spi": [[0, 0], [0, 1], [1, 0], [1, 1]]},
}, None)
LINE_CODES = {
    "E-LINE-BITS": {"section": "1.2", "what": "Часть битов на линии стоит неверно", "lecture": L12_LINE,
                    "takt": {"1": "Часть битов на линии стоит неверно.",
                             "2": "Разбей запись на тетрады по 4 бита и сверь каждую клетку: импульс вверх — 1, низкий уровень — 0. Проверь порядок: какой бит идёт первым.",
                             "3": "Повтори: Лекция 1.2 — как биты идут по линии (UART, SPI). Задание вернётся в другом варианте."}},
    "E-LINE-ORDER": {"section": "1.2", "what": "Порядок бит на линии перевёрнут (MSB ↔ LSB)", "lecture": L12_LINE,
                     "takt": {"1": "Биты стоят в обратном порядке.",
                              "2": "Посмотри в условии, какой бит идёт первым: старший (MSB first, как в SPI и I²C) или младший (LSB first, как в UART).",
                              "3": "Повтори: Лекция 1.2 — порядок бит в UART (младший первым) и SPI/I²C (старший первым)."}},
    "E-LINE-INV": {"section": "1.2", "what": "Перепутаны уровни 0 и 1", "lecture": L12_LINE,
                   "takt": {"1": "Уровни перепутаны.",
                            "2": "Высокий уровень (импульс вверх) — логическая 1, низкий — 0.",
                            "3": "Повтори: Лекция 1.2 — логические уровни."}},
}

# заголовок чтения кадра в HEX: слово HEX выделено и расшифровано (замечание заказчика 23.12)
HEX_TITLE = ("chapter-1/wo-1.2", "t2",
             "Кадр UART 8N1. Какой байт передан? Ответ в **_HEX_** — шестнадцатеричной системе счисления.",
             "Биты показаны в том порядке, как идут по линии: первым — младший. Пример ответа: 0x41.")

# ---------- стенд «Нет связи»: где на фото неисправность (полигоны в долях кадра stand-uart, 1200×1144) ----------
_DATA = [[0.49, 0.27], [0.74, 0.27], [0.74, 0.385], [0.49, 0.385]]          # провода данных у разъёма DIGITAL (D0/D1)
_MOD_DATA = [[0.80, 0.19], [0.94, 0.19], [0.94, 0.27], [0.80, 0.27]]        # выводы модуля
_GND = [[0.48, 0.835], [0.555, 0.835], [0.555, 0.91], [0.48, 0.91]]         # GND на разъёме POWER
_PWR = [[0.40, 0.835], [0.49, 0.835], [0.49, 0.91], [0.40, 0.91]]          # 3.3V / 5V на разъёме POWER
_MOD_PWR = [[0.86, 0.40], [0.95, 0.40], [0.95, 0.45], [0.86, 0.45]]         # колодка питания модуля
FAULTS = {
    "rxrx": [{"id": "data", "label": "провода RX/TX у разъёма платы", "poly": _DATA},
             {"id": "moddata", "label": "выводы RX/TX модуля", "poly": _MOD_DATA}],
    "esp-rxrx": [{"id": "data", "label": "провода RX/TX у разъёма платы", "poly": _DATA},
                 {"id": "moddata", "label": "выводы RX/TX модуля", "poly": _MOD_DATA}],
    "nognd": [{"id": "gnd", "label": "провод GND у платы", "poly": _GND},
              {"id": "modgnd", "label": "вывод GND модуля", "poly": _MOD_PWR}],
    "esp-nognd": [{"id": "gnd", "label": "провод GND у платы", "poly": _GND},
                  {"id": "modgnd", "label": "вывод GND модуля", "poly": _MOD_PWR}],
    "v33": [{"id": "pwr", "label": "провод питания на выводе 3.3V", "poly": _PWR},
            {"id": "modpwr", "label": "вывод VCC модуля", "poly": _MOD_PWR}],
    # baud, esp-baud, esp-pins — ошибка в программе: на фото её нет, любой клик → «Здесь ошибки нет»
}


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def save(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def ensure_lab_work_orders() -> None:
    """Создать работы Лаб (если нет) и поставить их и их участки первыми в chapter-1/chapter.json."""
    for rel, card in NEW_WO.items():
        pub_p, ans_p = CONTENT / f"{rel}.json", CONTENT / f"{rel}.answers.json"
        if not pub_p.exists():
            save(pub_p, {"$schema": "../schema/work-order.schema.json", **card, "tasks": []})
        if not ans_p.exists():
            save(ans_p, {"$schema": "../schema/answers.schema.json", "for": card["id"], "answers": {}})
    ch_p = CONTENT / "chapter-1" / "chapter.json"
    ch = load(ch_p)
    files = [Path(rel).name + ".json" for rel in NEW_WO]
    ch["workOrders"] = files + [f for f in ch["workOrders"] if f not in files]
    ids = [x["id"] for x in NEW_SECTIONS]
    ch["sections"] = [dict(x) for x in NEW_SECTIONS] + [x for x in ch["sections"] if x["id"] not in ids]
    save(ch_p, ch)


def merge_error_codes() -> None:
    """Коды ТАКТ раунда 3 — в chapter-1/errors.json (генератор МЕТОДИСТА его перезаписывает, поэтому дописываем здесь)."""
    p = CONTENT / "chapter-1" / "errors.json"
    d = load(p)
    for code, e in {**ERROR_CODES, **LINE_CODES}.items():
        d.setdefault("codes", {})[code] = e
    save(p, d)


def main() -> int:
    ensure_lab_work_orders()
    merge_error_codes()
    changed = []
    # перенос: убрать наши задания из работ главы 1, где их нет в PLACE
    for wo_p in sorted((CONTENT / "chapter-1").glob("wo-*.json")):
        if wo_p.name.endswith(".answers.json"):
            continue
        rel = f"chapter-1/{wo_p.stem}"
        keep = set(PLACE.get(rel, []))
        pub = load(wo_p)
        drop = [t["id"] for t in pub["tasks"] if t["id"] in TASKS and t["id"] not in keep]
        if drop:
            pub["tasks"] = [t for t in pub["tasks"] if t["id"] not in drop]
            save(wo_p, pub)
            ans_p = wo_p.with_name(wo_p.stem + ".answers.json")
            if ans_p.exists():
                ans = load(ans_p)
                for d in drop:
                    ans.get("answers", {}).pop(d, None)
                save(ans_p, ans)
            changed.append(f"убрано из {rel}: {', '.join(drop)}")
    for wo, ids in PLACE.items():
        pub_p, ans_p = CONTENT / f"{wo}.json", CONTENT / f"{wo}.answers.json"
        pub, ans = load(pub_p), load(ans_p)
        tasks = pub["tasks"]
        for tid in ids:
            task, key = TASKS[tid]
            task = json.loads(json.dumps(task))
            old = next((t for t in tasks if t["id"] == tid), None)
            task["no"] = old["no"] if old else max((t["no"] for t in tasks), default=0) + 1
            if old:
                tasks[tasks.index(old)] = task
            else:
                tasks.append(task)
            if key is not None:
                ans.setdefault("answers", {})[tid] = key
            else:
                ans.get("answers", {}).pop(tid, None)
            changed.append(f"{wo}/{tid}")
        if wo in LAB_ORDER:      # работы Лаб целиком наши: порядок и номера — по LAB_ORDER
            pos = {tid: n for n, tid in enumerate(LAB_ORDER[wo])}
            tasks.sort(key=lambda t: pos.get(t["id"], len(pos)))
            for n, t in enumerate(tasks, 1):
                t["no"] = n
        if wo == HEX_TITLE[0]:
            t = next((t for t in tasks if t["id"] == HEX_TITLE[1]), None)
            if t is not None:
                t["title"], t["sub"] = HEX_TITLE[2], HEX_TITLE[3]
        if wo == "chapter-1/wo-1.2":
            for iid, zones in FAULTS.items():
                k = ans.get("answers", {}).get("t1", {}).get(iid)
                if k is not None:
                    k["faultZones"] = zones
            for iid in ("baud", "esp-baud", "esp-pins"):
                k = ans.get("answers", {}).get("t1", {}).get(iid)
                if k is not None:
                    k.pop("faultZones", None)
        save(pub_p, pub)
        save(ans_p, ans)
    print("добавлено/обновлено:", ", ".join(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())

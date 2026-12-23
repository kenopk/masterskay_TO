#!/usr/bin/env python3
"""Перевод заданий с фото на общие базы (поле pool) и отсев ручных экземпляров, у которых есть эквивалент.

  python3 -I tools/migrate_pool.py --init      записать pool в 14 заданий (из таблиц ниже), если pool ещё нет
  python3 -I tools/migrate_pool.py             только отсеять дубли и показать отчёт (повторяемо)
  python3 -I tools/migrate_pool.py --restore   вернуть pool из content/pools.snapshot.json в задания, где его нет
                                               (например, после перезапуска генератора МЕТОДИСТА gen_ch1.py)
  --dry                                        ничего не писать

Отсев: ручной экземпляр удаляется (вместе с ключом в *.answers.json), только если pool даёт экземпляр
с тем же смыслом и не хуже (pool.equivalent: то же фото и ответ, те же тексты, ошибки ⊇ ручных).
Остальные ручные остаются: сборка ставит их первыми, а сгенерированный с тем же смыслом отбрасывает.
Формулировки и коды ошибок перенесены из генераторов МЕТОДИСТОВ (research/metodist/tools/gen_ch1.py,
research/metodist2/tools/gen_ch23.py), чтобы старые экземпляры совпали дословно.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import pool as poolmod  # noqa: E402

# ---------------------------------------------------------------- материнские платы (Б-МП)
# kind → (найди …, отметь все …, верно: …, код)   — как MB_NAME в gen_ch1.py
MB = {
    "dimm": ("слот памяти DIMM (любой)", "все слоты памяти DIMM", "Это слот памяти DIMM.", "E-MB-DIMM"),
    "pcie16": ("слот PCIe длиной x16 (любой, если их несколько)", "все слоты PCIe длиной x16", "Это слот PCIe x16.", "E-MB-PCIE"),
    "pcie1": ("короткий слот PCIe x1 (любой)", "все короткие слоты PCIe x1", "Это слот PCIe x1.", "E-MB-PCIE"),
    "pci": ("слот шины PCI (не PCIe, любой)", "все слоты шины PCI (не PCIe)", "Это слот PCI.", "E-MB-PCI"),
    "agp": ("слот AGP для видеокарты", None, "Это слот AGP.", "E-MB-AGP"),
    "isa": ("слот шины ISA (любой)", "все слоты шины ISA", "Это слот ISA.", "E-MB-PCI"),
    "eps": ("разъём питания процессора ATX12V/EPS12V", "все разъёмы питания процессора ATX12V/EPS12V", "Это разъём питания процессора.", "E-MB-EPS"),
    "sata": ("разъёмы SATA", "все разъёмы SATA (все группы)", "Это разъёмы SATA.", "E-MB-SATA"),
    "ide": ("разъём IDE (40 контактов, любой)", "все разъёмы IDE", "Это разъём IDE.", "E-MB-IDE"),
    "fdd": ("разъём дисковода FDD", None, "Это разъём FDD.", "E-MB-IDE"),
    "cmos": ("батарейку CMOS (CR2032)", None, "Это батарейка CMOS.", "E-MB-CMOS"),
    "chipset": ("чипсет (или его радиатор)", None, "Это чипсет.", "E-CHIPSET"),
    "nb": ("северный мост (или его радиатор)", None, "Это северный мост.", "E-MB-BRIDGE"),
    "sb": ("южный мост (или его радиатор)", None, "Это южный мост.", "E-MB-BRIDGE"),
    "vrm": ("преобразователь питания процессора VRM (или его радиатор)", "все радиаторы VRM", "Это VRM.", "E-MB-VRM"),
    "bios": ("микросхему BIOS", "все микросхемы BIOS", "Это микросхема BIOS.", "E-MB-BIOS"),
    "sio": ("микросхему Super I/O", None, "Это Super I/O.", "E-CHIPSET"),
    "usb_hdr": ("колодку USB 2.0 для передней панели (9 контактов)", None, "Это колодка USB 2.0.", "E-MB-HDR"),
    "usb3_hdr": ("колодку USB 3.x для передней панели (19 контактов)", None, "Это колодка USB 3.x.", "E-MB-HDR"),
    "f_panel": ("колодку передней панели F_PANEL", None, "Это F_PANEL.", "E-MB-HDR"),
    "cpu_fan": ("колодку вентилятора процессора CPU_FAN", None, "Это CPU_FAN.", "E-MB-HDR"),
    "audio_hdr": ("колодку передней аудиопанели HD Audio", None, "Это колодка HD Audio.", "E-MB-HDR"),
    "m2": ("слот M.2 (или его радиатор)", "все слоты M.2 (они могут быть под радиаторами)", "Это слот M.2.", "E-MB-M2"),
    "io": ("блок разъёмов задней панели (I/O)", None, "Это задняя панель.", "E-MB-IO"),
    "post_led": ("индикатор POST-кодов", None, "Это индикатор POST-кодов.", "E-FIND-WRONG"),
    "btn_pwr": ("кнопку включения на плате", None, "Это кнопка включения.", "E-FIND-WRONG"),
}
ATX = ["atx24", "atx20"]
MB_CONFUSE = {  # kind цели → {kind промаха: код}   — MB_CONFUSE из gen_ch1.py («atx» = atx24 и atx20)
    "atx": {"eps": "E-MB-ATX", "usb3_hdr": "E-MB-ATX", "ide": "E-MB-ATX"},
    "eps": {"atx24": "E-MB-EPS", "atx20": "E-MB-EPS", "cpu_fan": "E-MB-EPS"},
    "pcie16": {"pcie1": "E-MB-PCIE", "pci": "E-MB-PCI", "agp": "E-MB-AGP", "m2": "E-MB-PCIE-M2", "sata": "E-MB-PCIE-SATA"},
    "pcie1": {"pcie16": "E-MB-PCIE", "pci": "E-MB-PCI"},
    "pci": {"pcie16": "E-MB-PCI", "pcie1": "E-MB-PCI", "agp": "E-MB-AGP", "isa": "E-MB-PCI"},
    "agp": {"pci": "E-MB-AGP", "pcie16": "E-MB-AGP"},
    "isa": {"pci": "E-MB-PCI"},
    "sata": {"ide": "E-MB-IDE", "m2": "E-MB-M2-SATA", "usb3_hdr": "E-MB-SATA"},
    "ide": {"fdd": "E-MB-IDE", "sata": "E-MB-IDE", "atx24": "E-MB-IDE", "atx20": "E-MB-IDE"},
    "fdd": {"ide": "E-MB-IDE"},
    "m2": {"sata": "E-MB-M2-SATA", "pcie16": "E-MB-M2-PCIE", "chipset": "E-MB-M2"},
    "chipset": {"m2": "E-CHIPSET", "sio": "E-CHIPSET", "vrm": "E-CHIPSET"},
    "nb": {"sb": "E-MB-BRIDGE", "vrm": "E-MB-BRIDGE"},
    "sb": {"nb": "E-MB-BRIDGE", "bios": "E-MB-BRIDGE"},
    "bios": {"sio": "E-MB-BIOS", "sb": "E-MB-BIOS", "cmos": "E-MB-BIOS"},
    "usb_hdr": {"usb3_hdr": "E-MB-HDR", "f_panel": "E-MB-HDR", "audio_hdr": "E-MB-HDR"},
    "usb3_hdr": {"usb_hdr": "E-MB-HDR", "atx24": "E-MB-HDR", "atx20": "E-MB-HDR", "sata": "E-MB-HDR"},
    "f_panel": {"usb_hdr": "E-MB-HDR", "usb3_hdr": "E-MB-HDR", "audio_hdr": "E-MB-HDR"},
    "audio_hdr": {"usb_hdr": "E-MB-HDR", "f_panel": "E-MB-HDR"},
    "cpu_fan": {"eps": "E-MB-HDR", "usb_hdr": "E-MB-HDR"},
    "vrm": {"chipset": "E-MB-VRM", "nb": "E-MB-VRM"},
    "socket": {"nb": "E-MB-SOCKET", "chipset": "E-MB-SOCKET"},
}
SLOT_UNKNOWN = ["slot_unknown"]   # на плате есть слот неясного типа → про PCIe x1, PCI, ISA не спрашиваем
SKIP_SLOTS = ["mb-dsbv-d"]        # серверная плата: все слоты под вопросом (gen_ch1.py mb_types)


def mb_single() -> dict:
    asks = []
    for k, (single, _a, okt, code) in MB.items():
        a = {"id": k, "needZones": [k], "title": f"Найди на плате {single}.", "okText": f"Верно. {okt}",
             "errors": MB_CONFUSE.get(k, {}), "defaultError": code}
        if k in ("pcie1", "pci", "isa"):
            a["notZones"] = SLOT_UNKNOWN
        if k in ("pcie16", "pcie1", "pci", "agp", "isa"):
            a["skipPhotos"] = SKIP_SLOTS
        if k == "sata":
            a["skipPhotos"] = ["mb-p5n32-e"]
        if k == "bios":
            a["skipPhotos"] = ["mb-sniper-m5"]   # там отдельный ручной экземпляр про резервную B_BIOS
        asks.append(a)
    for k, n in (("atx24", "24 контакта"), ("atx20", "20 контактов")):
        asks.append({"id": k, "idFormat": "{short}-atx", "needZones": [k],
                     "title": f"Найди на плате основной разъём питания платы ATX ({n}).",
                     "okText": "Верно. Это основной разъём питания ATX.", "errors": MB_CONFUSE["atx"], "defaultError": "E-MB-ATX"})
    return {"base": "mb", "minStatus": "checked", "mode": "single", "asks": asks}


def mb_all() -> dict:
    asks = []
    for k, (_s, alln, _o, _c) in MB.items():
        if not alln:
            continue
        a = {"id": k, "idFormat": "{short}-{id}-all", "needZones": [k], "minCount": 2, "title": f"Отметь на плате {alln}.",
             "okText": "Верно. Отмечено всё: {count} шт.", "errors": MB_CONFUSE.get(k, {}), "defaultError": "E-MB-ALL"}
        if k in ("pcie1", "pci", "isa"):
            a["notZones"] = SLOT_UNKNOWN
        if k in ("pcie16", "pcie1", "pci", "isa"):
            a["skipPhotos"] = SKIP_SLOTS
        if k == "sata":
            a["skipPhotos"] = ["mb-p5n32-e"]
        if k == "m2":   # одна зона M.2 тоже годится: проверяем лишние отметки (только платы, где M.2 размечены все)
            a.update(minCount=1, photos=["board-atx", "mb-z490-i", "mb-b450-tuf", "mb-ab350m"])
        asks.append(a)
    return {"base": "mb", "minStatus": "checked", "mode": "all", "skipFlags": ["not-att"], "asks": asks}


def mb_count() -> dict:
    names = {"dimm": "слотов памяти DIMM", "pcie16": "слотов PCIe длиной x16", "pci": "слотов шины PCI (не PCIe)",
             "pcie1": "коротких слотов PCIe x1"}
    asks = []
    for k, nm in names.items():
        a = {"id": k, "needZones": [k], "minCount": 2, "title": f"Сколько {nm} на этой плате? Введи число.",
             "okText": "Верно. На этой плате {count}.", "defaultError": "E-MB-COUNT"}
        if k in ("pcie1", "pci"):
            a["notZones"] = SLOT_UNKNOWN
        if k != "dimm":
            a["skipPhotos"] = SKIP_SLOTS + ["board-atx"]   # на Z690-A размечены не все слоты
        asks.append(a)
    return {"base": "mb", "minStatus": "checked", "skipFlags": ["not-att"], "asks": asks}


# ---------------------------------------------------------------- сокеты (Б-СОК + сокет на платах)
SOCK = {  # сокет: (тип контактов, процессоры) — SOCK из gen_ch1.py
    "Socket 7": ("PGA", "Intel Pentium (P54C, MMX), AMD K5 и K6"), "Socket A": ("PGA", "AMD Athlon, Athlon XP, Duron"),
    "Socket 370": ("PGA", "Intel Pentium III и Celeron (Coppermine, Tualatin)"),
    "Socket 478": ("PGA", "Intel Pentium 4 и Celeron (Northwood, Prescott)"),
    "LGA775": ("LGA", "Intel Pentium 4, Pentium D, Core 2 Duo и Core 2 Quad"), "LGA771": ("LGA", "Intel Xeon 5000, 5100, 5300 и 5400"),
    "LGA1156": ("LGA", "Intel Core i3, i5, i7 первого поколения (Lynnfield, Clarkdale)"),
    "LGA1150": ("LGA", "Intel Core 4-го и 5-го поколения (Haswell, Broadwell)"),
    "AM2": ("PGA", "AMD Athlon 64, Athlon 64 X2, Sempron"), "AM3": ("PGA", "AMD Phenom II и Athlon II"), "AM3+": ("PGA", "AMD FX"),
    "FM1": ("PGA", "AMD A4, A6, A8 первого поколения (Llano)"), "AM4": ("PGA", "AMD Ryzen 1000–5000"),
    "LGA1200": ("LGA", "Intel Core 10 и 11 поколения"), "LGA1700": ("LGA", "Intel Core 12, 13 и 14 поколения"),
    "LGA1851": ("LGA", "Intel Core Ultra 200S"), "AM5": ("LGA", "AMD Ryzen 7000, 8000 и 9000"),
}
CPU = {s: c for s, (_t, c) in SOCK.items()}
CONTACTS = {s: t for s, (t, _c) in SOCK.items()}
LGA_T, PGA_T = "подпружиненные контакты в сокете, у процессора плоские площадки", "ножки у процессора, в сокете отверстия"
TYPE_TXT = {s: (LGA_T if t == "LGA" else PGA_T) for s, t in CONTACTS.items()}
MEM = {"AM4": "DDR4", "AM5": "только DDR5", "LGA1200": "DDR4", "LGA1700": "DDR4 или DDR5, в зависимости от модели платы",
       "LGA1851": "только DDR5"}
MEMS = ["DDR4", "только DDR5", "DDR4 или DDR5, в зависимости от модели платы", "DDR3"]
WR4 = [LGA_T, PGA_T, "процессор припаян к плате шариками", "контакты на краю процессора, как у слота"]


def socket_choice() -> dict:
    return {"minStatus": "checked", "asks": [
        {"id": "cpu", "base": "socket", "attr": "socket", "table": CPU, "title": "На фото сокет {socket}. Какие процессоры в него ставят?",
         "okText": "Верно. {socket}: {right}.", "wrongError": "E-SOCK-GEN",
         "errorsIf": [{"when": {"socket": "LGA1700"}, "text": "Ultra", "code": "E-SOCK-ARL"}]},
        {"id": "mem", "base": "socket", "attr": "socket", "table": MEM, "wrong": MEMS,
         "title": "На фото сокет {socket}. Какую память поддерживает эта платформа?", "okText": "Верно. {socket}: {right}.",
         "wrongError": "E-SOCK-MEM"},
        {"id": "type", "base": "socket", "attr": "socket", "table": TYPE_TXT, "wrong": WR4, "vars": {"contacts": CONTACTS},
         "title": "На фото сокет {socket}. Где у этой платформы контакты?", "okText": "Верно. {socket}: сокет {contacts}.",
         "errorsByText": {LGA_T: "E-SOCK-TYPE", PGA_T: "E-SOCK-TYPE"}},
        {"id": "mb-cpu", "idFormat": "{short}-cpu", "base": "mb", "attr": "socket", "table": CPU,
         "title": "На этой плате сокет {socket}. Какие процессоры в него ставят?", "okText": "Верно. {socket}: {right}.",
         "wrongError": "E-SOCK-GEN"},
        {"id": "mb-type", "idFormat": "{short}-type", "base": "mb", "attr": "socket", "table": TYPE_TXT, "wrong": WR4[:3], "k": 3,
         "needZones": ["socket"], "vars": {"contacts": CONTACTS},
         "title": "На этой плате сокет {socket}. Где у этой платформы контакты?", "okText": "Верно. {socket}: сокет {contacts}.",
         "errorsByText": {LGA_T: "E-SOCK-TYPE", PGA_T: "E-SOCK-TYPE"}},
    ]}


SOCK_PART = {  # kind: (найди …, верно)
    "contacts": ("контактное поле сокета (подпружиненные контакты LGA)", "Это контактное поле LGA."),
    "holes": ("поле гнёзд под ножки процессора (PGA)", "Это поле гнёзд PGA: ножки у процессора."),
    "lever": ("рычаг фиксации процессора", "Это рычаг."), "frame": ("прижимную рамку сокета", "Это прижимная рамка."),
    "load_plate": ("прижимную пластину (она поднята)", "Это прижимная пластина."),
    "cavity": ("центральную нишу сокета с SMD-конденсаторами", "Это центральная ниша."),
    "label": ("надпись с названием сокета", "Это надпись с названием сокета."),
    "silk": ("надпись с названием сокета на плате", "Это надпись с названием сокета."),
    "housing": ("пластиковый корпус сокета", "Это корпус сокета."),
}


def socket_find() -> dict:
    asks = [{"id": k, "base": "socket", "needZones": [k], "title": f"Сокет {{socket}}. Найди {single}.", "okText": f"Верно. {okt}",
             "errorsOther": "E-SOCK-PART", "defaultError": "E-SOCK-PART"} for k, (single, okt) in SOCK_PART.items()]
    asks += [
        {"id": "socket", "base": "mb", "needZones": ["socket"], "title": "Найди на плате процессорный сокет.",
         "okText": "Верно. Это процессорный сокет.", "errors": MB_CONFUSE["socket"], "defaultError": "E-MB-SOCKET"},
        {"id": "cooler", "base": "mb", "needZones": ["cooler"], "title": "Найди на плате место установки процессора (сокет закрыт кулером).",
         "okText": "Верно. Процессор и сокет под этим кулером.", "errors": MB_CONFUSE["socket"], "defaultError": "E-MB-SOCKET"},
    ]
    return {"minStatus": "checked", "mode": "single", "asks": asks}


# ---------------------------------------------------------------- задние панели (Б-IO)
USB = ["usb2", "usb3", "usb"]
AUDIO = ["a_lineout", "a_mic", "a_linein", "a_csub", "a_rear", "a_side", "audio"]
PS2 = ["ps2", "ps2_ms", "ps2_kb"]
IO_GROUP = {"ps2": PS2, "usb": USB, "usbc": ["usbc"], "rj45": ["rj45"], "vga": ["vga"], "dvi": ["dvi"], "hdmi": ["hdmi"],
            "dp": ["dp"], "com": ["com"], "lpt": ["lpt"], "game": ["game"], "audio": AUDIO}
IO_CONFUSE = {"ps2": ("ps2",), "usb": ("usb", "usbc", "rj45"), "usbc": ("usb",), "rj45": ("usb",),
              "vga": ("dvi", "hdmi", "dp", "com", "game"), "dvi": ("vga", "hdmi", "dp"), "hdmi": ("dp", "dvi", "vga"),
              "dp": ("hdmi", "dvi"), "com": ("vga", "lpt", "game"), "lpt": ("com", "game"), "game": ("com", "vga", "lpt"),
              "audio": ("audio",)}
# id формулировки (= хвост id экземпляра в gen_ch1.py), группа для путаницы, отбор, найди …, верно, код
IO_SINGLE = [
    ("ps2-ms", "ps2", {"needZones": ["ps2_ms"]}, "порт PS/2 для мыши", "Зелёный PS/2: мышь.", "E-IO-PS2"),
    ("ps2-kb", "ps2", {"needZones": ["ps2_kb"]}, "порт PS/2 для клавиатуры", "Фиолетовый PS/2: клавиатура.", "E-IO-PS2"),
    ("ps2", "ps2", {"needZones": ["ps2"], "notZones": ["ps2_ms", "ps2_kb"]}, "порт PS/2", "Это порт PS/2.", "E-IO-PS2"),
    ("usb-any", "usb", {"anyOf": USB}, "порт USB Type-A (любой)", "Это порт USB Type-A.", "E-IO-USB"),
    ("usb-usb3", "usb", {"needZones": ["usb3", "usb2"], "targets": ["usb3"], "notZones": ["usb"]}, "порт USB 3.x Type-A (любой)", "Это порт USB 3.x.", "E-IO-USB"),
    ("usb-usb2", "usb", {"needZones": ["usb2", "usb3"], "targets": ["usb2"], "notZones": ["usb"]}, "порт USB 2.0 (любой)", "Это порт USB 2.0.", "E-IO-USB"),
    ("usbc", "usbc", {"needZones": ["usbc"]}, "порт USB Type-C (любой)", "Это порт USB Type-C.", "E-IO-USB"),
    ("rj45", "rj45", {"needZones": ["rj45"]}, "сетевой порт RJ-45 (любой)", "Это сетевой порт RJ-45.", "E-IO-NET"),
    ("vga", "vga", {"needZones": ["vga"]}, "видеовыход VGA (D-Sub)", "Это VGA.", "E-IO-VIDEO"),
    ("dvi", "dvi", {"needZones": ["dvi"]}, "видеовыход DVI", "Это DVI.", "E-IO-VIDEO"),
    ("hdmi", "hdmi", {"needZones": ["hdmi"]}, "видеовыход HDMI", "Это HDMI.", "E-IO-VIDEO"),
    ("dp", "dp", {"needZones": ["dp"]}, "видеовыход DisplayPort", "Это DisplayPort.", "E-IO-VIDEO"),
    ("com", "com", {"needZones": ["com"]}, "последовательный порт COM (RS-232, любой)", "Это порт COM (RS-232).", "E-IO-DSUB"),
    ("lpt", "lpt", {"needZones": ["lpt"]}, "параллельный порт LPT (принтерный)", "Это LPT.", "E-IO-DSUB"),
    ("game", "game", {"needZones": ["game"]}, "игровой порт / MIDI", "Это игровой порт.", "E-IO-DSUB"),
    ("firewire", None, {"needZones": ["firewire"]}, "порт FireWire (IEEE 1394)", "Это FireWire.", "E-IO-OTHER"),
    ("antenna", None, {"needZones": ["antenna"]}, "разъём антенны Wi-Fi (любой)", "Это разъём антенны.", "E-IO-OTHER"),
    ("dc_in", None, {"needZones": ["dc_in"]}, "гнездо питания DC-In", "Это гнездо питания.", "E-IO-OTHER"),
    ("audio-lineout", "audio", {"needZones": ["a_lineout"]}, "аудиогнездо линейного выхода (колонки, наушники)", "Это линейный выход.", "E-IO-AUDIO"),
    ("audio-mic", "audio", {"needZones": ["a_mic"]}, "аудиогнездо микрофона", "Это вход микрофона.", "E-IO-AUDIO"),
    ("audio-linein", "audio", {"needZones": ["a_linein"]}, "аудиогнездо линейного входа", "Это линейный вход.", "E-IO-AUDIO"),
    ("audio-csub", "audio", {"needZones": ["a_csub"]}, "аудиогнездо центра и сабвуфера", "Это выход центр/сабвуфер.", "E-IO-AUDIO"),
    ("audio-rear", "audio", {"needZones": ["a_rear"]}, "аудиогнездо тыловых колонок", "Это выход тыловых колонок.", "E-IO-AUDIO"),
    ("spdif-spdif", None, {"needZones": ["spdif_opt"]}, "оптический выход S/PDIF", "Это оптический S/PDIF.", "E-IO-OTHER"),
    ("spdif-coax", None, {"needZones": ["spdif_coax"]}, "коаксиальный выход S/PDIF", "Это коаксиальный S/PDIF.", "E-IO-OTHER"),
    ("btn-btn_cmos", None, {"needZones": ["btn_cmos"]}, "кнопку Clear CMOS", "Это кнопка сброса настроек BIOS.", "E-IO-OTHER"),
    ("btn-btn_flash", None, {"needZones": ["btn_flash"]}, "кнопку прошивки BIOS (Flash BIOS)", "Это кнопка Flash BIOS.", "E-IO-OTHER"),
    ("btn-btn_flashback", None, {"needZones": ["btn_flashback"]}, "кнопку BIOS FlashBack", "Это кнопка BIOS FlashBack.", "E-IO-OTHER"),
]


def io_single() -> dict:
    asks = []
    for aid, grp, sel, single, okt, code in IO_SINGLE:
        errs = {}
        for g2 in IO_CONFUSE.get(grp, ()) if grp else ():
            for k in IO_GROUP[g2]:
                errs[k] = code
        a = {"id": aid, **sel, "title": f"Найди на задней панели {single}.", "okText": f"Верно. {okt}", "errors": errs,
             "defaultError": code, "skipFlags": ["digits"] + (["no-color"] if grp in ("audio", "ps2") else [])}
        asks.append(a)
    return {"base": "io", "minStatus": "checked", "mode": "single", "asks": asks}


def io_all() -> dict:
    groups = [("usb", USB + ["usbc"], "все порты USB (любые: Type-A и Type-C)"), ("audio", AUDIO, "все аудиогнёзда"),
              ("ps2", PS2, "все порты PS/2"), ("video", ["vga", "dvi", "hdmi", "dp"], "все видеовыходы (VGA, DVI, HDMI, DisplayPort)"),
              ("rj45", ["rj45"], "все сетевые порты RJ-45"), ("com", ["com"], "все последовательные порты COM"),
              ("antenna", ["antenna"], "все разъёмы антенн Wi-Fi")]
    asks = []
    for g, kinds, alln in groups:
        a = {"id": g, "idFormat": "{short}-{id}-all", "anyOf": kinds, "minCount": 2, "title": f"Отметь на задней панели {alln}.",
             "okText": "Верно. Отмечено всё: {count}.", "errorsOther": "E-IO-ALL", "defaultError": "E-IO-ALL"}
        if g == "usb":
            a["sub"] = "Пара портов, стоящих вплотную, на этом фото считается одним объектом: одна отметка на пару."
        asks.append(a)
    return {"base": "io", "minStatus": "checked", "mode": "all", "skipFlags": ["digits"], "asks": asks}


# ---------------------------------------------------------------- платы МК (Б-МК)
MCU = {  # kind: (найди …, верно, код) — MCU_NAME из gen_ch1.py
    "mcu": ("микроконтроллер", "Это микроконтроллер.", "E-MCU-PART"),
    "stlink_mcu": ("микроконтроллер встроенного программатора ST-LINK", "Это МК программатора ST-LINK (STM32F103).", "E-MCU-PART"),
    "module": ("модуль с микроконтроллером под металлическим экраном", "Это модуль: под экраном МК и флеш-память.", "E-MCU-PART"),
    "antenna": ("антенну Wi-Fi/Bluetooth", "Это антенна на плате модуля.", "E-MCU-PART"),
    "uart": ("мост USB-UART (микросхему преобразователя USB в UART)", "Это мост USB-UART.", "E-MCU-UART"),
    "ldo": ("стабилизатор напряжения (LDO)", "Это линейный стабилизатор.", "E-MCU-PART"),
    "crystal": ("резонатор, который задаёт тактовую частоту МК", "Это резонатор.", "E-MCU-PART"),
    "usb": ("разъём USB", "Это разъём USB: через него питание и прошивка.", "E-MCU-PART"),
    "btn_boot": ("кнопку BOOT (вход в режим прошивки)", "BOOT: удерживают при сбросе, чтобы войти в загрузчик.", "E-MCU-BTN"),
    "btn_reset": ("кнопку сброса (RESET, EN или RST)", "Это кнопка сброса.", "E-MCU-BTN"),
    "btn_user": ("пользовательскую кнопку USER (B1)", "USER: кнопка для своей программы.", "E-MCU-BTN"),
    "swd": ("разъём программирования и отладки SWD", "Это разъём SWD.", "E-MCU-PROG"),
    "icsp": ("разъём внутрисхемного программирования ICSP", "Это разъём ICSP.", "E-MCU-PROG"),
    "boot_jp": ("перемычки BOOT0/BOOT1", "Перемычки BOOT0/BOOT1 выбирают, откуда загружаться.", "E-MCU-BTN"),
    "jp_stlink": ("перемычки ST-LINK/NUCLEO (CN2)", "Перемычки CN2 подключают ST-LINK к целевому МК.", "E-MCU-PROG"),
    "dc_jack": ("гнездо внешнего питания (DC-jack)", "Это гнездо питания.", "E-MCU-PART"),
    "uext": ("разъём UEXT (10 выводов)", "UEXT: UART, I²C и SPI на одном разъёме Olimex.", "E-MCU-PROG"),
    "battery": ("разъём для Li-Po аккумулятора", "Это разъём аккумулятора.", "E-MCU-PART"),
    "leds": ("светодиоды индикации (RX, TX, L, питание)", "Это светодиоды индикации.", "E-MCU-PART"),
    "rgb_led": ("адресуемый RGB-светодиод", "Это RGB-светодиод.", "E-MCU-PART"),
    "hdr_digital": ("разъёмы цифровых выводов DIGITAL (D0–D13)", "Это разъёмы DIGITAL.", "E-MCU-PROG"),
    "hdr_analog": ("разъёмы аналоговых входов ANALOG IN (A0–A5)", "Это разъёмы ANALOG IN.", "E-MCU-PROG"),
    "hdr_power": ("разъёмы питания POWER (3,3 В, 5 В, GND, Vin)", "Это разъёмы POWER.", "E-MCU-PROG"),
    "arduino": ("гнёзда, совместимые с Arduino Uno (любые)", "Это гнёзда Arduino.", "E-MCU-PROG"),
    "morpho": ("штыревые разъёмы ST morpho (любые)", "Это разъёмы ST morpho.", "E-MCU-PROG"),
    "pins": ("ряд выводов платы (любой)", "Это ряд выводов.", "E-MCU-PROG"),
}
MCU_CONFUSE = {"mcu": ("uart", "stlink_mcu", "ldo", "crystal"), "stlink_mcu": ("mcu",), "uart": ("mcu", "module", "ldo"),
               "ldo": ("uart", "crystal", "mcu"), "crystal": ("ldo", "mcu"), "btn_boot": ("btn_reset", "btn_user"),
               "btn_reset": ("btn_boot", "btn_user"), "btn_user": ("btn_reset", "btn_boot"), "swd": ("pins", "jp_stlink", "morpho"),
               "icsp": ("pins", "hdr_digital", "hdr_power"), "module": ("uart", "antenna"), "antenna": ("module",),
               "hdr_digital": ("hdr_analog", "hdr_power"), "hdr_analog": ("hdr_digital", "hdr_power"),
               "hdr_power": ("hdr_digital", "hdr_analog"), "arduino": ("morpho",), "morpho": ("arduino",),
               "jp_stlink": ("swd",), "boot_jp": ("btn_reset",)}
BTN = ["btn_boot", "btn_reset", "btn_user", "btn_other"]


def mcu_single() -> dict:
    asks = []
    for k, (single, okt, code) in MCU.items():
        a = {"id": k, "needZones": [k], "title": f"Плата {{subject}}. Найди {single}.", "okText": f"Верно. {okt}",
             "errors": {k2: code for k2 in MCU_CONFUSE.get(k, ())}, "defaultError": code}
        if k.startswith("btn_"):
            a["strict"] = BTN      # неуверенная кнопка на плате: о кнопках на этой плате не спрашиваем
        if k == "crystal":
            a["skipPhotos"] = ["mcu-nucleo-f401", "mcu-nucleo-f411"]
        if k == "mcu":
            a["notZones"] = ["stlink_mcu"]
            asks.append({**a, "id": "mcu-target", "idFormat": "{short}-mcu", "needZones": ["mcu", "stlink_mcu"], "targets": ["mcu"],
                         "notZones": [], "title": "Плата {subject}. Найди целевой микроконтроллер платы (не программатор ST-LINK)."})
        asks.append(a)
    return {"base": "mcu", "minStatus": "checked", "mode": "single", "asks": asks}


MCU_ALL = [("btn", BTN, "все кнопки"), ("hdr", ["pins", "hdr_digital", "hdr_analog", "hdr_power", "arduino", "morpho"],
                                          "все ряды выводов и разъёмы для проводов (по краям платы)"),
           ("mcu", ["mcu", "stlink_mcu"], "все микроконтроллеры (их больше одного)"), ("icsp", ["icsp"], "все разъёмы ICSP"),
           ("usb", ["usb"], "все разъёмы USB"), ("leds", ["leds"], "все группы светодиодов"),
           ("arduino", ["arduino"], "все гнёзда, совместимые с Arduino Uno"), ("morpho", ["morpho"], "все разъёмы ST morpho")]


# ---------------------------------------------------------------- кристаллы (Б-КР)
DIE_SINGLE = [  # kind/anyOf, найди …, верно, код, {kind промаха: код}
    ("core", ["core"], "одно ядро процессора (любое)", "Это одно из ядер.", "E-DIE-CORE", {"l3": "E-DIE-CORE", "gpu": "E-DIE-CORE", "fabric": "E-DIE-CORE"}),
    ("l3", ["l3"], "кэш L3 (любой блок)", "Это общий кэш L3.", "E-DIE-L3", {"core": "E-DIE-L3", "fabric": "E-DIE-L3"}),
    ("gpu", ["gpu"], "встроенное графическое ядро", "Это встроенная графика.", "E-DIE-GPU", {"sa": "E-DIE-GPU", "core": "E-DIE-GPU"}),
    ("sa", ["sa"], "системный агент", "В системном агенте контроллер памяти, линии PCIe, контроллер дисплея.", "E-DIE-SA", {"gpu": "E-DIE-SA"}),
    ("phy_ddr", ["phy_ddr"], "физический интерфейс памяти DDR (PHY)", "Через этот PHY идут сигналы к модулям памяти.", "E-DIE-PHY",
     {"phy_pcie": "E-DIE-PHYIO", "soc": "E-DIE-PHYIO"}),
    ("phy_pcie", ["phy_pcie"], "физический интерфейс PCIe (PHY)", "Через этот PHY идут линии PCIe.", "E-DIE-PHYIO",
     {"phy_ddr": "E-DIE-PHYIO", "soc": "E-DIE-PHYIO"}),
    ("fabric", ["fabric"], "полосу Infinity Fabric и служебной логики", "Это Infinity Fabric.", "E-DIE-FABRIC", {"l3": "E-DIE-FABRIC"}),
    ("soc", ["soc"], "центральную логику: Data Fabric и контроллеры", "Это Data Fabric и контроллеры.", "E-DIE-LOGIC",
     {"phy_ddr": "E-DIE-LOGIC", "phy_pcie": "E-DIE-LOGIC"}),
    ("rf", ["rf"], "радиочасть Wi-Fi/Bluetooth", "Радиочасть видно по спиральным катушкам.", "E-DIE-RF", {"digital": "E-DIE-RF"}),
    ("digital", ["digital"], "цифровую часть (ядра, ОЗУ, периферия)", "Это цифровая часть.", "E-DIE-LOGIC", {"rf": "E-DIE-LOGIC"}),
    ("logic", ["logic"], "цифровую логику (стандартные ячейки)", "Это цифровая логика.", "E-DIE-LOGIC",
     {"otp": "E-DIE-LOGIC", "mem": "E-DIE-LOGIC", "flash": "E-DIE-LOGIC"}),
    ("otp", ["otp"], "память программ OTP (ровный массив)", "Это массив памяти программ OTP.", "E-DIE-MEM", {"logic": "E-DIE-MEM"}),
    ("flash", ["flash"], "флеш-память программ (регулярный массив)", "Это массив флеш-памяти.", "E-DIE-MEM", {"logic": "E-DIE-MEM"}),
    ("mem", ["mem"], "массив памяти (ровная повторяющаяся структура)", "Это массив памяти.", "E-DIE-MEM", {"logic": "E-DIE-MEM"}),
    ("pads", ["pads"], "контактные площадки (любые)", "Это контактные площадки.", "E-DIE-PADS",
     {"digital": "E-DIE-PADS", "rf": "E-DIE-PADS", "logic": "E-DIE-PADS", "otp": "E-DIE-PADS"}),
]
DIE_ALL = [("cores", ["core"], "все ядра"), ("l3", ["l3"], "все блоки кэша L3"),
           ("phy", ["phy_ddr", "phy_pcie", "phy_gddr", "phy_misc"], "все физические интерфейсы (PHY)"),
           ("pads", ["pads"], "все контактные площадки по краям")]


def die_single() -> dict:
    asks = [{"id": aid, "anyOf": kinds, "title": f"{{subject}}. Найди {single}.", "okText": f"Верно. {okt}",
             "errors": errs, "defaultError": code} for aid, kinds, single, okt, code, errs in DIE_SINGLE]
    return {"base": "die", "minStatus": "checked", "mode": "single", "skipFlags": ["not-att"], "asks": asks}


def die_mcu_all() -> dict:
    asks = [{"id": aid, "base": "die", "idFormat": "{short}-{id}-all", "anyOf": kinds, "minCount": 2,
             "title": f"{{subject}}. Отметь {alln}.", "okText": "Верно. Отмечено всё: {count}.",
             "errorsOther": "E-DIE-ALL", "defaultError": "E-DIE-ALL", "skipFlags": ["not-att"]} for aid, kinds, alln in DIE_ALL]
    for g, kinds, alln in MCU_ALL:
        a = {"id": f"mcu-{g}", "idFormat": "{short}-" + g + "-all", "base": "mcu", "anyOf": kinds, "minCount": 2,
             "title": f"Плата {{subject}}. Отметь {alln}.", "okText": "Верно. Отмечено всё: {count}.",
             "errorsOther": "E-MCU-ALL", "defaultError": "E-MCU-ALL"}
        if g == "btn":
            a["strict"] = BTN
        if g == "hdr":
            a["skipPhotos"] = ["mcu-bluepill"]   # отдельная непаяная планка рядом: неясно, считать ли её
        asks.append(a)
    return {"minStatus": "checked", "mode": "all", "asks": asks}


DIE_LABELS = {"core": ["core", "Ядро"], "l3": ["l3", "Кэш L3 (общий)"], "gpu": ["gpu", "Встроенное графическое ядро"],
              "sa": ["sa", "Системный агент"], "phy_ddr": ["phy", "Интерфейс памяти DDR (PHY)"],
              "fabric": ["fabric", "Infinity Fabric: связь с I/O-кристаллом и служебная логика"],
              "pads": ["pads", "Контактные площадки"], "rf": ["rf", "Радиочасть Wi-Fi/Bluetooth"],
              "digital": ["digital", "Цифровая часть: ядра, ОЗУ, периферия"],
              "logic": ["logic", "Цифровая логика (стандартные ячейки)"], "otp": ["otp", "Память программ OTP"],
              "flash": ["flash", "Флеш-память программ"], "mem": ["mem", "Массив памяти"], "analog": ["analog", "Аналоговые блоки"]}
DIE_EXTRA = [["l1", "Кэш L1", "E-DIE-L1"], ["l2", "Кэш L2", "E-DIE-L2L3"], ["sb", "Южный мост", "E-DIE-SB"],
             ["nb", "Северный мост", "E-DIE-NB"], ["eeprom", "EEPROM", "E-DIE-MCU"], ["sata", "Контроллер SATA", "E-DIE-SB"],
             ["usb", "Контроллер USB", "E-DIE-IOD"], ["pcie", "Контроллер PCIe", "E-DIE-IOD"], ["hdmi", "Контроллер HDMI", "E-DIE-MCU"],
             ["adc", "АЦП", "E-DIE-MCU"], ["gpu", "Встроенное графическое ядро", "E-DIE-GPU"], ["rf", "Радиочасть Wi-Fi", "E-DIE-MCU"],
             ["flash", "Флеш-память", "E-DIE-MCU"], ["l3", "Кэш L3 (общий)", "E-DIE-MCU"]]


def die_label() -> dict:
    return {"base": "die", "minStatus": "checked", "skipFlags": ["not-att"], "asks": [
        {"id": "label", "labels": DIE_LABELS, "ignore": ["l2"], "extra": DIE_EXTRA, "perPhoto": 16,
         "okText": "Верно. Все зоны кристалла подписаны.", "defaultError": "E-LABEL-WRONG"}]}


# ---------------------------------------------------------------- глава 2 (gen_ch23.py: board_find)
def ch2_vrm_eps_chip() -> dict:
    return {"base": "mb", "minStatus": "checked", "mode": "single", "skipPhotos": ["mb-cuv4x-c"], "asks": [
        {"id": "eps", "idFormat": "{id}-{short}", "needZones": ["eps"], "title": "Найди разъём питания процессора (EPS12V / ATX12V).",
         "okText": "Верно. От этого разъёма питается цепь VRM процессора.",
         "errors": {"atx24": "E-MB-ATX", "atx20": "E-MB-ATX", "cpu_fan": "E-MB-EPS"}, "defaultError": "E-FIND-WRONG"},
        {"id": "vrm", "idFormat": "{id}-{short}", "needZones": ["vrm"], "title": "Найди цепь питания процессора VRM (или её радиатор).",
         "okText": "Верно. VRM стоит вокруг сокета и превращает +12 В в напряжение ядра.",
         "errors": {"chipset": "E-MB-VRM", "nb": "E-MB-VRM"}, "defaultError": "E-FIND-WRONG"},
        {"id": "chip", "idFormat": "{id}-{short}", "anyOf": ["chipset", "sb"], "title": "Найди чипсет (южный мост) или его радиатор.",
         "okText": "Верно. Через чипсет работают SATA, часть M.2, USB, звук и сеть.",
         "errors": {"vrm": "E-CHIPSET", "sio": "E-CHIPSET", "m2": "E-CHIPSET"}, "defaultError": "E-FIND-WRONG"},
    ]}


def ch2_atx() -> dict:
    return {"base": "mb", "minStatus": "checked", "mode": "single", "skipPhotos": ["mb-cuv4x-c"], "asks": [
        {"id": "atx", "idFormat": "{id}-{short}", "anyOf": ATX,
         "title": "Найди разъём, в который вставляют основной кабель питания платы ATX 24-pin.",
         "okText": "Верно. Это основной разъём питания платы ATX.",
         "errors": {"eps": "E-MB-ATX", "usb3_hdr": "E-MB-ATX", "ide": "E-MB-ATX"}, "defaultError": "E-FIND-WRONG"}]}


def ch2_fan() -> dict:
    return {"base": "mb", "minStatus": "checked", "mode": "single", "skipPhotos": ["mb-cuv4x-c"], "asks": [
        {"id": "fan", "idFormat": "{id}-{short}", "needZones": ["cpu_fan"], "title": "Найди колодку вентилятора процессора CPU_FAN.",
         "okText": "Верно. К CPU_FAN подключают вентилятор кулера процессора.",
         "errors": {"eps": "E-MB-HDR", "usb_hdr": "E-MB-HDR"}, "defaultError": "E-FIND-WRONG"}]}


# файл наряда, id задания → pool
SPECS = {
    ("chapter-1/wo-1.1", "t1"): die_label, ("chapter-1/wo-1.1", "t2"): die_single, ("chapter-1/wo-1.1", "t3"): die_mcu_all,
    ("chapter-1/wo-1.1", "t9"): mcu_single,
    ("chapter-1/wo-1.2", "t9"): io_single, ("chapter-1/wo-1.2", "t10"): io_all,
    ("chapter-1/wo-1.3", "t1"): mb_single, ("chapter-1/wo-1.3", "t2"): mb_all, ("chapter-1/wo-1.3", "t3"): mb_count,
    ("chapter-1/wo-1.3", "t4"): socket_choice, ("chapter-1/wo-1.3", "t9"): socket_find,
    ("chapter-2/wo-2.8", "t1"): ch2_vrm_eps_chip, ("chapter-2/wo-2.11", "t4"): ch2_atx, ("chapter-2/wo-2.12", "t5"): ch2_fan,
}
# Не переводятся (смысл задания держится на одном конкретном снимке/сценарии):
NOT_POOLED = {
    ("chapter-1/wo-1.2", "t1"): "diag «Нет связи»: точки осмотра и факты — сценарий конкретной неисправности; база Б-СТ пуста",
    ("chapter-1/endless", "q89"): "match по цифрам 1–9, которые автор нанёс на сам снимок io-legacy; на других фото цифр нет",
}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def dump(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def run(content: Path, init: bool, restore: bool, dry: bool) -> list[str]:
    photos = load(content / "media" / "photos.json")["photos"]
    snap_path = content / "pools.snapshot.json"
    snap = load(snap_path) if snap_path.is_file() else {}
    report = ["| Задание | Было экз. | Ручных осталось | Убрано (есть эквивалент) | Новых смыслов от pool | Стало (до limit) | Фото в pool (≥ minStatus) |",
              "|---|---|---|---|---|---|---|"]
    files = sorted({f for f, _ in SPECS} | {f for f, _ in snap_key_files(snap)})
    for f in files:
        wo_p, ans_p = content / f"{f}.json", content / f"{f}.answers.json"
        if not wo_p.is_file():
            continue
        wo, ans = load(wo_p), load(ans_p)
        changed = False
        for t in wo.get("tasks") or wo.get("items") or []:
            key = f"{f}/{t['id']}"
            if "pool" not in t and init and (f, t["id"]) in SPECS:
                t["pool"] = SPECS[(f, t["id"])]()
                changed = True
            if "pool" not in t and restore and key in snap:
                t["pool"] = snap[key]
                changed = True
            if "pool" not in t:
                continue
            snap[key] = t["pool"]
            errs: list = []
            gen = poolmod.expand(key, t, photos, errs)
            if errs:
                raise SystemExit("\n".join(errs))
            by_sig = {}
            for i, a in gen:
                by_sig.setdefault(poolmod.signature(t["engine"], i, a), []).append((i, a))
            a_t = ans["answers"].setdefault(t["id"], {})
            oa_all = dict(a_t)
            old = list(t.get("instances") or [])
            keep, dropped = [], 0
            for inst in old:
                oa = a_t.get(inst["id"], {})
                cands = by_sig.get(poolmod.signature(t["engine"], inst, oa), [])
                if any(poolmod.equivalent(t["engine"], (inst, oa), c) for c in cands):
                    dropped += 1
                    a_t.pop(inst["id"], None)
                else:
                    keep.append(inst)
            have = {poolmod.signature(t["engine"], i, a_t.get(i["id"], {}) or oa_all.get(i["id"], {})) for i in old}
            fresh = sum(1 for sig in by_sig if sig not in have)   # новых смыслов сверх прежних экземпляров
            total = len(keep) + sum(1 for sig in by_sig if sig not in
                                    {poolmod.signature(t["engine"], i, a_t.get(i["id"], {})) for i in keep})
            nphotos = len({i["photo"] for i, _ in gen})
            if dropped:
                changed = True
            if keep:
                t["instances"] = keep
            else:
                t.pop("instances", None)
                ans["answers"].pop(t["id"], None)
            report.append(f"| {key.split('/', 1)[1]} | {len(old)} | {len(keep)} | {dropped} | {fresh} | {total} | {nphotos} |")
        if changed and not dry:
            dump(wo_p, wo)
            dump(ans_p, ans)
    if not dry:
        dump(snap_path, dict(sorted(snap.items())))
    for (f, tid), why in NOT_POOLED.items():
        report.append(f"| {f.split('/', 1)[1]}/{tid} | — | — | — | — | не переводится | {why} |")
    return report


def snap_key_files(snap: dict):
    for k in snap:
        f, tid = k.rsplit("/", 1)
        yield f, tid


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--content", default=str(ROOT / "content"))
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    print("\n".join(run(Path(a.content), a.init, a.restore, a.dry)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Разовая (повторяемая) миграция реестра фото на общие базы: content/media/photos.json.

Что ставит (content/SCHEMA.md §10):
  фото:  base (mb | socket | io | die | mcu | stand), subject (как называть снимок в формулировке),
         attrs ({"socket": "AM4"} — для заданий «сокет на фото»), flags (digits, no-color, not-att);
  зона:  kind — единый id из словаря content/media/zone-kinds.json (синонимы старых id сведены),
         status — draft | checked | verified.
Статус по умолчанию — checked; draft — если разметчик пометил зону низкой уверенностью
(поле confidence: low в content/chapter-1/zones/<фото>.json или список «Низкая уверенность: …» в zonesNote),
и все зоны board-atx (прямоугольники «на глаз», zonesNote «УСЛОВНО»). Уже проставленные kind/status не трогает.
Запуск: python3 -I tools/migrate_photo_bases.py [--content content] [--check]   (--check — только показать)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

BASE_BY_PREFIX = [("mb-", "mb"), ("board-", "mb"), ("sock-", "socket"), ("socket-", "socket"), ("io-", "io"),
                  ("die-", "die"), ("mcu-", "mcu"), ("stand-", "stand"), ("pc-", "pc")]

# старые id зон → kind (порядок важен, fullmatch). Перенесено из классификаторов МЕТОДИСТА (gen_ch1.py MB_T, MCU_T, io_kind).
LEGACY = {
    "mb": [("socket", r"socket\d?"), ("cooler_mount", r"cooler_mount"), ("cooler", r"cooler"), ("dimm", r"dimm\d|dimm_[ab]\d"),
           ("pcie16", r"pcie16(_\d)?"), ("pcie1", r"pcie1(_\d)?"), ("pci", r"pci(_\d)?"), ("agp", r"agp"), ("isa", r"isa(_\d)?"),
           ("atx24", r"atx24"), ("atx20", r"atx20"), ("eps", r"eps(\d|_\d|8)?"), ("sata", r"sata.*"), ("ide", r"ide\d?"),
           ("fdd", r"fdd"), ("cmos", r"cmos"), ("clr_cmos", r"clr_cmos"), ("chipset", r"chipset"), ("nb", r"nb"), ("sb", r"sb"),
           ("vrm_fan", r"vrm_fan"), ("vrm", r"vrm\d?|vrm_(left|top)"), ("bios", r"bios(_[mb])?"), ("sio", r"sio"),
           ("usb_hdr", r"usb_hdr"), ("usb3_hdr", r"usb3_hdr"), ("f_panel", r"f_panel"), ("cpu_fan", r"cpu_fan"),
           ("cha_fan", r"cha_fan"), ("aio_pump", r"aio_pump"), ("audio_hdr", r"audio_hdr"), ("rgb_hdr", r"rgb"),
           ("com_hdr", r"com|com_hdr"), ("game_hdr", r"game_hdr"), ("m2", r"m2(_\d+|_heatsink)?"), ("io", r"io(_cover)?"),
           ("post_led", r"post_led"), ("btn_pwr", r"btn_(pwr|start)"), ("btn_reset", r"btn_(reset|rst)"), ("btn_memok", r"btn_memok"),
           ("molex", r"molex"), ("gpu_chip", r"vga"), ("antenna", r"antenna"), ("slot_unknown", r"slot.*|left_conn")],
    "mcu": [("mcu", r"mcu(_[ab])?"), ("stlink_mcu", r"stlink_mcu"), ("module", r"module"), ("antenna", r"antenna"),
            ("uart", r"uart"), ("ldo", r"ldo"), ("crystal", r"crystal"), ("crystal_stlink", r"crystal_stlink"),
            ("usb", r"usbc?(_[ab])?"), ("btn_boot", r"btn_boot"), ("btn_reset", r"btn_(reset|rst|en|a|b)"),
            ("btn_user", r"btn_user"), ("btn_other", r"btn_(left|right)"), ("swd", r"swd"), ("icsp", r"icsp(_[ab])?"),
            ("boot_jp", r"boot_jp"), ("jp_stlink", r"jp_stlink"), ("dc_jack", r"dc_jack"), ("uext", r"uext"),
            ("battery", r"battery"), ("leds", r"leds(_[ab])?"), ("rgb_led", r"rgb_led"), ("hdr_digital", r"hdr_digital"),
            ("hdr_analog", r"hdr_analog"), ("hdr_power", r"hdr_power"), ("arduino", r"arduino_[lr]"), ("morpho", r"morpho_[lr]"),
            ("pins", r"pins_.*"), ("led_misc", r"led_.*|ld\d"), ("marking", r"label|logo(_st)?"), ("loose_header", r"loose_header")],
    "die": [("core", r"core\d[a-d]?|core_(tl|tr|bl|br|[lr]\d)"), ("cpu_cluster", r"cpu"), ("l2", r"l2_.*"),
            ("l3", r"l3(_\d|[a-c])?"), ("gpu", r"gpu(_[ab])?"), ("sa", r"sa"), ("phy_ddr", r"phy|ddr_phy"),
            ("phy_pcie", r"pcie_phy"), ("phy_gddr", r"gddr_(top|bot)"), ("phy_misc", r"misc_phy"), ("fabric", r"fabric"),
            ("ifop", r"ifop"), ("soc", r"soc"), ("umc", r"umc"), ("io_block", r"io|io_right"), ("io_cells", r"io_cells|io_left"),
            ("other", r"apu_rest"), ("pads", r"pads_.*"), ("logic", r"logic"), ("digital", r"digital"), ("rf", r"rf"),
            ("analog", r"analog(_br|_r)?|osc|mixed"), ("adc", r"adc"), ("dac", r"dac"), ("mem", r"mem"), ("flash", r"flash"),
            ("otp", r"otp"), ("rom", r"rom"), ("ram", r"ram|sram"), ("mem_aux", r"decoder")],
    "socket": [(k, k) for k in ("contacts", "holes", "lever", "frame", "load_plate", "cavity", "label", "silk", "housing",
                                "caps", "dimm", "dimm_label")],
    "stand": [],
    "pc": [],
}

# подписи снимков для формулировок (из генераторов МЕТОДИСТА: MCU_BOARD, DIE_CAP)
SUBJECT = {
    "mcu-esp32-devkit": "ESP32 DevKit (ESP-WROOM-32)", "mcu-esp32-c3": "ESP32-C3", "mcu-esp32-c6": "ESP32-C6",
    "mcu-nucleo-f411": "STM32 Nucleo-F411RE", "mcu-nucleo-f401": "STM32 Nucleo-F401RE", "mcu-bluepill": "Blue Pill (STM32F103C8)",
    "mcu-nano-gravitech": "Arduino Nano (две платы)", "mcu-nano-make": "Arduino Nano (клон)",
    "mcu-iskra-nano": "Iskra Nano Pro (Амперка)", "mcu-leonardo": "Arduino Leonardo", "mcu-olimexino-32u4": "OLIMEXINO-32U4",
    "die-skylake": "Кристалл Intel Core i7-6700", "die-zen2-ccd": "Кристалл CCD AMD Ryzen 5 3600",
    "die-zen2-iod": "I/O-кристалл AMD Ryzen 5 3600", "die-zen5-ccd": "Кристалл CCD AMD Ryzen 5 9600X",
    "die-ps5-ccx": "Фрагмент кристалла PS5: комплекс из 4 ядер", "die-esp32": "Кристалл ESP32",
    "die-ny8a051": "Кристалл 8-битного МК Nyquest NY8A051H", "die-1986ve91t": "Кристалл МК Миландр 1986ВЕ91Т",
    "die-mldr32f2": "Кристалл Миландр MLDR32F2Q", "die-sh79f1616": "Кристалл 8-битного МК SH79F1616",
    "die-ps5-oberon": "Кристалл APU AMD Oberon (PlayStation 5)",
}
SOCK_PHOTO = {"sock-am4": "AM4", "sock-am5": "AM5", "sock-lga1200": "LGA1200", "sock-lga1700": "LGA1700",
              "sock-lga1851": "LGA1851", "socket-am5": "AM5", "socket-lga1700": "LGA1700"}
SOCK_RX = [("AM3+", r"AM3\+"), ("AM2+/AM3", r"AM2\+/AM3"), ("AM3", r"AM3\b"), ("AM2", r"AM2\b"), ("AM4", r"AM4"),
           ("FM1", r"FM1"), ("Socket A", r"Socket A"), ("Socket 7", r"Socket 7\b"), ("Socket 370", r"Socket 370"),
           ("Socket 478", r"Socket 478"), ("LGA775", r"LGA775"), ("LGA771", r"LGA771"), ("LGA1156", r"LGA1156"),
           ("LGA1150", r"LGA1150"), ("LGA1200", r"LGA1200"), ("LGA1700", r"LGA1700")]
FLAGS = {"io-legacy": ["digits"], "io-computer-ports": ["no-color"],
         "mb-cuv4x-c": ["not-att"], "die-ps5-oberon": ["not-att"], "sock-lga1851": ["not-att"]}
ALL_DRAFT = {"board-atx"}   # зоны «на глаз» с макета (zonesNote: УСЛОВНО)


def base_of(pid: str) -> str | None:
    for pre, b in BASE_BY_PREFIX:
        if pid.startswith(pre):
            return b
    return None


def io_kind(zid: str, name: str) -> str | None:
    """Порт задней панели по id и названию зоны (как io_kind в gen_ch1.py, но сразу в kind словаря)."""
    nm = name.lower()
    if zid.startswith("a_"):
        for sub, keys in (("a_mic", ("микрофон", "mic")), ("a_lineout", ("линейный выход", "line out", "l-out")),
                          ("a_linein", ("линейный вход", "line in", "line-in")), ("a_csub", ("центр", "c/sub", "cs-out")),
                          ("a_rear", ("тыл", "rear", "rs-out")), ("a_side", ("боков",))):
            if any(k in nm for k in keys):
                return sub
        return "audio"
    if zid.startswith("usbc"):
        return "usbc"
    if zid.startswith("usb"):
        if "3." in nm or "usb3" in zid or "красн" in nm:
            return "usb3"
        if "2.0" in nm:
            return "usb2"
        return "usb"
    for k, rx in (("ps2_ms", r"ps2_ms"), ("ps2_kb", r"ps2_kb"), ("ps2", r"ps2"), ("rj45", r"rj45.*"), ("vga", r"vga"),
                  ("dvi", r"dvi"), ("hdmi", r"hdmi"), ("dp", r"dp"), ("com", r"com\d?"), ("lpt", r"lpt"), ("game", r"game"),
                  ("firewire", r"firewire"), ("esata", r"esata"), ("spdif_opt", r"spdif|optical"), ("spdif_coax", r"coax"),
                  ("antenna", r"antenna|ant\d"), ("dc_in", r"dc_in"), ("btn_cmos", r"btn_cmos"), ("btn_flash", r"btn_flash"),
                  ("btn_flashback", r"btn_flashback")):
        if re.fullmatch(rx, zid):
            return k
    return None


def kind_of(base: str, zone: dict) -> str | None:
    if zone.get("background"):
        return "background"
    if base == "io":
        return io_kind(zone["id"], zone.get("name", ""))
    for k, rx in LEGACY.get(base, []):
        if re.fullmatch(rx, zone["id"]):
            return k
    return None


def board_socket(zones: list) -> str | None:
    txt = " ".join(z.get("name", "") for z in zones if z.get("kind") in ("socket", "cooler"))
    for s, rx in SOCK_RX:
        if re.search(rx, txt):
            return s
    return None


def low_ids(content: Path, pid: str, photo: dict) -> set[str]:
    low = set()
    zf = content / "chapter-1" / "zones" / f"{pid}.json"
    if zf.is_file():
        for z in json.loads(zf.read_text(encoding="utf-8")).get("zones", []):
            if z.get("confidence") == "low":
                low.add(z["id"])
    m = re.search(r"Низкая уверенность:\s*([^.]+)\.", photo.get("zonesNote", ""))
    if m:
        low |= {x.strip() for x in m.group(1).split(",") if x.strip()}
    return low


def migrate(content: Path) -> tuple[dict, list[str]]:
    path = content / "media" / "photos.json"
    reg = json.loads(path.read_text(encoding="utf-8"))
    kinds = json.loads((content / "media" / "zone-kinds.json").read_text(encoding="utf-8"))["bases"]
    problems = []
    for pid, ph in reg["photos"].items():
        base = ph.get("base") or base_of(pid)
        if not base:
            problems.append(f"{pid}: не понять базу по префиксу")
            continue
        ph["base"] = base
        ph.setdefault("subject", SUBJECT.get(pid) or (f"Сокет {SOCK_PHOTO[pid]}" if pid in SOCK_PHOTO else ph["caption"]))
        low = low_ids(content, pid, ph)
        for z in ph.get("zones", []):
            if not z.get("kind"):
                k = kind_of(base, z)
                if k is None:
                    problems.append(f"{pid}#{z['id']}: нет kind в словаре базы {base}")
                    k = "other" if "other" in kinds[base]["kinds"] else None
                if k:
                    z["kind"] = k
            if z.get("kind") and z["kind"] not in kinds[base]["kinds"]:
                problems.append(f"{pid}#{z['id']}: kind {z['kind']} нет в словаре базы {base}")
            if not z.get("background") and "status" not in z:
                z["status"] = "draft" if (z["id"] in low or pid in ALL_DRAFT) else "checked"
        attrs = dict(ph.get("attrs") or {})
        if "socket" not in attrs:
            s = SOCK_PHOTO.get(pid) or (board_socket(ph.get("zones", [])) if base == "mb" else None)
            if s:
                attrs["socket"] = s
        if attrs:
            ph["attrs"] = attrs
        if pid in FLAGS and not ph.get("flags"):
            ph["flags"] = FLAGS[pid]
        st = {z.get("status") for z in ph.get("zones", []) if not z.get("background")}
        ph["zonesStatus"] = "none" if not st else ("verified" if st == {"verified"} else
                                                    "checked" if st <= {"checked", "verified"} else "draft")
    return reg, problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--content", default=str(ROOT / "content"))
    ap.add_argument("--check", action="store_true", help="ничего не писать, только показать проблемы")
    a = ap.parse_args(argv)
    content = Path(a.content)
    reg, problems = migrate(content)
    for p in problems:
        print("внимание:", p)
    zones = [z for ph in reg["photos"].values() for z in ph.get("zones", []) if not z.get("background")]
    by = {s: sum(1 for z in zones if z.get("status") == s) for s in ("draft", "checked", "verified")}
    print(f"фото {len(reg['photos'])}, зон {len(zones)}: " + ", ".join(f"{k} {v}" for k, v in by.items()))
    if not a.check:
        (content / "media" / "photos.json").write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

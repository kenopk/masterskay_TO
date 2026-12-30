#!/usr/bin/env python3
"""Добавить партию фото в общие базы: папка с PNG/JPG + JSON-описание партии → реестр content/media/photos.json.

  python3 -I tools/add_photos.py <папка> <партия.json> [--content content] [--dry] [--skip-bad] [--allow-similar] [--teacher]

Формат описания — research/finder/batch-format.md (по нему работает ИСКАТЕЛЬ). Что делает:
  1) проверяет каждое фото: база и kind зон по словарю content/media/zone-kinds.json, координаты 0..1,
     лицензия (только CC0, PD, CC BY, CC BY-SA любых версий; «собственный снимок» — своя съёмка колледжа;
     «предоставлено преподавателем для учебного использования» — фото, присланные преподавателем: только с
     источником teacher — поле партии/фото "source": "teacher" или флаг --teacher;
     снимок с сайта не Commons — поле "source_site" из SITES (zeptobars.com): commons_file не нужен,
     page_url — страница статьи на этом сайте, source_image — адрес самой картинки (ловит дубль)),
     автор и ссылки, размер (длинная сторона ≥ 1000 px), пропорции = исходный размер (иначе доли зон сдвинутся);
  2) не даёт добавить дубль: тот же commons_file уже в реестре или в партии; перцептивный хеш (dHash 64 бит)
     ближе 6 бит к любому фото реестра (тот же снимок под другим именем);
  3) пережимает как существующие фото: JPEG progressive, качество 85, без метаданных, длинная сторона ≤ 1600 px
     (или WebP, --format webp), поворот по EXIF применяется;
  4) пишет content/media/<id>.jpg, запись в photos.json (base, subject, attrs, zones с kind/status, phash, batch)
     и атрибуцию в content/photos/credits.json.
Ошибка хоть в одном фото — ничего не пишется (код 1), если не задан --skip-bad (тогда добавляются годные).
Нужен Pillow (python3 -m pip install pillow) — есть в среде проекта.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_SIDE = 1000
MAX_SIDE = 1600
SIMILAR_BITS = 6
ID_RX = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)+$")
ZONE_ID_RX = re.compile(r"^[a-z0-9_]+$")
PREFIX = {"mb": "mb", "socket": "sock", "io": "io", "die": "die", "mcu": "mcu", "stand": "stand", "pc": "pc", "defect": "defect", "ds": "ds"}
TEACHER_LICENSE = "предоставлено преподавателем для учебного использования"
TEACHER_AUTHOR = "прислал преподаватель"
SITES = {"zeptobars.com": "Zeptobars", "docs.arduino.cc": "Arduino Docs", "docs.espressif.com": "Espressif Documentation"}   # сайты-источники кроме Commons: домен → как подписывать источник
LICENSE_RX = re.compile(r"^(CC0|PD|CC BY(-SA)? [1-4]\.[05](?: [A-Z]{2,3})?|собственный снимок|" + TEACHER_LICENSE + r")$")


def norm_license(s: str) -> str | None:
    """«CC-BY-SA-4.0», «cc by sa 3.0», «Public domain», «CC0 1.0» → вид реестра; None — лицензия не годится."""
    t = re.sub(r"[\s_-]+", " ", (s or "").strip()).upper()
    if re.search(r"\b(NC|ND)\b|NONCOMMERCIAL|NODERIV|FAIR USE|GFDL ONLY|ALL RIGHTS", t):
        return None
    if t in ("CC0", "CC0 1.0", "CC ZERO", "PUBLIC DOMAIN", "PD", "PUBLIC DOMAIN MARK", "PDM"):
        return "CC0" if t.startswith("CC") else "PD"
    if t.startswith("PD "):
        return "PD"
    m = re.fullmatch(r"CC BY( SA)? ([1-4])(?: ?\.([05]))?(?: ([A-Z]{2,3}))?", t)
    if m:
        ver = f"{m.group(2)}.{m.group(3) or '0'}"
        return f"CC BY{'-SA' if m.group(1) else ''} {ver}" + (f" {m.group(4)}" if m.group(4) else "")
    if (s or "").strip().lower() == "собственный снимок":
        return "собственный снимок"
    if (s or "").strip().lower() == TEACHER_LICENSE:
        return TEACHER_LICENSE
    return None


def commons_key(s: str) -> str:
    from urllib.parse import unquote
    t = unquote((s or "").strip())
    t = re.sub(r"^https?://commons\.wikimedia\.org/wiki/", "", t)
    t = re.sub(r"^(File|Файл):", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t.replace("_", " ")).strip().casefold()


def source_key(url: str) -> str:
    """Адрес картинки с сайта-источника → ключ дубля (без схемы, ?query, суффикса -HD)."""
    t = re.sub(r"^https?://", "", (url or "").strip().lower()).split("?")[0]
    return "src:" + re.sub(r"-hd(\.[a-z]+)$", r"\1", t)


def dhash(img) -> int:
    from PIL import Image
    g = img.convert("L").resize((9, 8), Image.LANCZOS)
    px = list(g.tobytes())
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | (1 if px[y * 9 + x] > px[y * 9 + x + 1] else 0)
    return bits


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def dump(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def rect_to_poly(r) -> list:
    x, y, w, h = r
    return [[round(x, 4), round(y, 4)], [round(x + w, 4), round(y, 4)], [round(x + w, 4), round(y + h, 4)], [round(x, 4), round(y + h, 4)]]


def slug(s: str) -> str:
    out = "".join(ch.lower() if ch.isascii() and ch.isalnum() else "-" for ch in s)
    return re.sub(r"-+", "-", out).strip("-")[:40] or "photo"


def registry_hashes(content: Path, reg: dict) -> dict[str, int]:
    """phash каждого фото реестра (досчитывает и сохраняет в запись, если не было)."""
    from PIL import Image
    out = {}
    for pid, ph in reg["photos"].items():
        if ph.get("phash"):
            out[pid] = int(ph["phash"], 16)
            continue
        f = content / "media" / ph.get("file", "")
        if f.is_file():
            with Image.open(f) as im:
                h = dhash(im)
            ph["phash"] = f"{h:016x}"
            out[pid] = h
    return out


def check_photo(n: int, d: dict, folder: Path, kinds: dict, reg: dict, seen_commons: dict, errs: list):
    """→ подготовленная запись или None. Ошибки — в errs."""
    from PIL import Image, ImageOps
    where = f"фото {n + 1} ({d.get('file', '?')})"
    bad = lambda msg: errs.append(f"{where}: {msg}")  # noqa: E731
    teacher = d.get("source") == "teacher"
    if teacher:   # фото из архива преподавателя: лицензия и автор по умолчанию, ссылок на Commons нет
        d.setdefault("license", TEACHER_LICENSE)
        d.setdefault("author", TEACHER_AUTHOR)
        for k in ("commons_file", "page_url"):
            if d.get(k):
                bad(f"источник teacher: поле {k} не нужно (фото не с Commons)")
    base = d.get("base")
    if base not in kinds:
        bad(f"base = {', '.join(kinds)}")
        return None
    f = folder / str(d.get("file", ""))
    if not d.get("file") or not f.is_file():
        bad("нет файла в папке партии")
        return None
    lic = norm_license(d.get("license", ""))
    if not lic or not LICENSE_RX.match(lic):
        bad(f"лицензия «{d.get('license')}» не годится: только CC0, PD, CC BY, CC BY-SA (любые версии) или «собственный снимок»")
    if not (d.get("author") or "").strip():
        bad("нет автора")
    if lic == TEACHER_LICENSE and not teacher:
        bad("лицензия преподавателя — только с источником teacher (\"source\": \"teacher\" или --teacher)")
    own = lic in ("собственный снимок", TEACHER_LICENSE)
    site = (d.get("source_site") or "").strip().lower()
    if site and site not in SITES:
        bad(f"source_site «{site}» — только {', '.join(SITES)}")
    if not own:
        for k in (("page_url", "license_url", "source_image") if site else ("commons_file", "page_url", "license_url")):
            if not (d.get(k) or "").strip():
                bad(f"нет поля {k}")
        if d.get("page_url") and not str(d["page_url"]).startswith("https://"):
            bad("page_url должен начинаться с https://")
        if site:
            if d.get("commons_file"):
                bad(f"источник {site}: поле commons_file не нужно (фото не с Commons)")
            for k in ("page_url", "source_image"):
                host = re.sub(r"^https://([^/]+)/.*$", r"\1", str(d.get(k) or "")).lower()
                if d.get(k) and not (host == site or host.endswith("." + site)):
                    bad(f"{k} должен быть на сайте {site}")
    ck = commons_key(d.get("commons_file") or "")
    keys = {ck} | ({commons_key(d["page_url"])} if "commons.wikimedia.org/wiki/" in str(d.get("page_url") or "") else set())
    if site and d.get("source_image"):
        keys.add(source_key(d["source_image"]))
    for k in keys - {""}:
        if k in seen_commons:
            bad(f"этот файл Commons уже {seen_commons[k]}")
            break
    for k in keys - {""}:
        seen_commons[k] = f"в партии ({where})"
    if not (d.get("subject") or "").strip():
        bad("нет subject (как называть снимок в формулировке: «Материнская плата ATX ASUS P8Z77-V (LGA1155, 2012)»)")
    try:
        with Image.open(f) as im0:
            im = ImageOps.exif_transpose(im0)
            im.load()
    except Exception as e:  # noqa: BLE001
        bad(f"не читается как картинка: {e}")
        return None
    w, h = im.size
    if max(w, h) < MIN_SIDE:
        bad(f"мелко: {w}×{h}, нужна длинная сторона ≥ {MIN_SIDE} px")
    osz = d.get("original_size")
    if osz:
        try:
            ow, oh = (int(osz[0]), int(osz[1])) if isinstance(osz, list) else map(int, str(osz).lower().split("x"))
            if abs(ow / oh - w / h) > 0.01 * (w / h):
                bad(f"пропорции файла {w}×{h} не совпадают с исходным {ow}×{oh}: доли зон не подойдут к оригиналу")
        except (ValueError, ZeroDivisionError, TypeError):
            bad("original_size: [ширина, высота] или «ШxВ»")
    kd = kinds[base]["kinds"]
    zones, zids = [], set()
    for k, z in enumerate(d.get("zones") or []):
        zw = f"зона {k + 1}"
        kind = z.get("kind")
        if kind not in kd:
            bad(f"{zw}: kind {kind!r} нет в словаре базы {base} (content/media/zone-kinds.json)")
            continue
        if kind == "background":
            continue
        zid = z.get("id") or kind
        if zid in zids and not z.get("id"):
            m = 2
            while f"{kind}_{m}" in zids:
                m += 1
            zid = f"{kind}_{m}"
        if not ZONE_ID_RX.match(zid) or zid in zids:
            bad(f"{zw}: id {zid!r} — латиница, цифры, _ и без повторов на фото")
            continue
        zids.add(zid)
        if "rect" in z:
            r = z["rect"]
            if not (isinstance(r, list) and len(r) == 4 and all(isinstance(v, (int, float)) for v in r)
                    and r[0] >= 0 and r[1] >= 0 and r[2] > 0 and r[3] > 0 and r[0] + r[2] <= 1.0001 and r[1] + r[3] <= 1.0001):
                bad(f"{zw} ({zid}): rect = [x, y, w, h] в долях 0..1, внутри кадра")
                continue
            poly = rect_to_poly(r)
        else:
            poly = z.get("polygon") or z.get("poly")
            if not (isinstance(poly, list) and len(poly) >= 3 and all(
                    isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) and -0.0001 <= v <= 1.0001 for v in p)
                    for p in poly)):
                bad(f"{zw} ({zid}): polygon = [[x, y], …] ≥ 3 точек в долях 0..1 (или rect)")
                continue
            poly = [[round(p[0], 4), round(p[1], 4)] for p in poly]
        st = z.get("status", "draft")
        if st not in ("draft", "checked", "verified"):
            bad(f"{zw} ({zid}): status = draft | checked | verified")
        zone = {"id": zid, "name": (z.get("name") or kd[kind]["name"]).strip(), "poly": poly, "kind": kind, "status": st}
        if z.get("note"):
            zone["note"] = str(z["note"])
        zones.append(zone)
    if not zones:
        bad("нет ни одной зоны (размечаем все видимые зоны по словарю базы)")
    zones.append({"id": "background", "name": kd["background"]["name"], "background": True, "kind": "background"})
    pid = d.get("id") or f"{PREFIX[base]}-{slug(d.get('subject') or f.stem)}"
    if not ID_RX.match(pid):
        bad(f"id {pid!r}: латиница, цифры, дефисы (mb-p8z77-v)")
    if pid in reg["photos"]:
        bad(f"id {pid} уже есть в реестре")
    return {"id": pid, "img": im, "lic": lic, "zones": zones, "src": d, "commons": ck, "own": own, "teacher": teacher, "site": site}


def encode(im, fmt: str) -> tuple[bytes, int, int]:
    from PIL import Image
    im = im.convert("RGB")
    w, h = im.size
    if max(w, h) > MAX_SIDE:
        k = MAX_SIDE / max(w, h)
        im = im.resize((round(w * k), round(h * k)), Image.LANCZOS)
    buf = io.BytesIO()
    if fmt == "webp":
        im.save(buf, "WEBP", quality=85, method=6)
    else:
        im.save(buf, "JPEG", quality=85, optimize=True, progressive=True)
    return buf.getvalue(), im.size[0], im.size[1]


def run(folder: Path, batch_path: Path, content: Path, dry=False, skip_bad=False, allow_similar=False, fmt="jpg",
        teacher=False) -> tuple[int, list[str]]:
    batch = load(batch_path)
    src_default = "teacher" if teacher else batch.get("source")
    if src_default:
        for d in batch.get("photos", []):
            d.setdefault("source", src_default)
    reg = load(content / "media" / "photos.json")
    kinds = load(content / "media" / "zone-kinds.json")["bases"]
    credits_p = content / "photos" / "credits.json"
    credits = load(credits_p) if credits_p.is_file() else {}
    seen = {}
    for pid, ph in reg["photos"].items():
        c = ph.get("credit", {})
        keys = {commons_key(c.get("title", "")), commons_key(ph.get("commonsFile", ""))}
        if "commons.wikimedia.org/wiki/" in (c.get("sourceUrl") or ""):
            keys.add(commons_key(c["sourceUrl"]))
        if ph.get("sourceImage"):
            keys.add(source_key(ph["sourceImage"]))
        for k in keys - {""}:
            seen.setdefault(k, f"в реестре ({pid})")
    hashes = registry_hashes(content, reg)
    log, errs_all, ready = [], [], []
    for n, d in enumerate(batch.get("photos", [])):
        errs: list[str] = []
        r = check_photo(n, d, folder, kinds, reg, seen, errs)
        if r and not errs:
            h = dhash(r["img"])
            near = sorted((hamming(h, h2), p) for p, h2 in hashes.items())
            if near and near[0][0] <= SIMILAR_BITS and not allow_similar:
                errs.append(f"фото {n + 1} ({d.get('file')}): похоже на {near[0][1]} (dHash, разница {near[0][0]} бит из 64) — дубль? "
                            "Если это другой снимок, запусти с --allow-similar")
            else:
                r["phash"] = h
                hashes[r["id"]] = h
        if errs:
            errs_all += errs
            continue
        if any(x["id"] == r["id"] for x in ready):
            errs_all.append(f"фото {n + 1}: id {r['id']} повторяется в партии")
            continue
        ready.append(r)
    if errs_all and not skip_bad:
        return 1, errs_all + [f"ПАРТИЯ НЕ ДОБАВЛЕНА: ошибок {len(errs_all)} (исправь или запусти с --skip-bad)"]
    for r in ready:
        d = r["src"]
        data, w, h = encode(r["img"], fmt)
        fname = f"{r['id']}.{'webp' if fmt == 'webp' else 'jpg'}"
        title = re.sub(r"^(File|Файл):", "", d.get("commons_file") or "", flags=re.I).strip() or d.get("source_title") or d.get("subject")
        st = {z["status"] for z in r["zones"] if not z.get("background")}
        entry = {"file": fname, "width": w, "height": h, "caption": d.get("caption") or d["subject"],
                 "credit": {"title": title, "author": d["author"].strip(), "license": r["lic"],
                            "licenseUrl": d.get("license_url") or "", "sourceUrl": d.get("page_url") or ""},
                 "base": d["base"], "subject": d["subject"].strip()}
        if d.get("attrs"):
            entry["attrs"] = d["attrs"]
        if d.get("flags"):
            entry["flags"] = d["flags"]
        entry["zonesStatus"] = "verified" if st == {"verified"} else "checked" if st <= {"checked", "verified"} else "draft"
        note = (d.get("zones_note") or "").strip()
        entry["zonesNote"] = (note + " " if note else "") + f"Партия {batch.get('batch', batch_path.stem)}."
        entry["zones"] = r["zones"]
        entry["phash"] = f"{r['phash']:016x}"
        entry["batch"] = batch.get("batch", batch_path.stem)
        if d.get("original_size"):
            osz = d["original_size"]
            entry["originalSize"] = f"{osz[0]}x{osz[1]}" if isinstance(osz, list) else str(osz)
        if r["commons"]:
            entry["commonsFile"] = title
        reg["photos"][r["id"]] = entry
        credits[r["id"]] = {"file": fname, "kind": d["base"], "caption": entry["caption"], "title": title,
                            "author": entry["credit"]["author"], "license": r["lic"], "licenseUrl": entry["credit"]["licenseUrl"],
                            "sourceUrl": entry["credit"]["sourceUrl"], "width": w, "height": h,
                            "originalSize": entry.get("originalSize", f"{r['img'].size[0]}x{r['img'].size[1]}"),
                            "sha1_file": hashlib.sha1(data).hexdigest(), "batch": entry["batch"],
                            "capture": d.get("capture") or "tools/add_photos.py: пережато в JPEG 85, длинная сторона ≤ 1600 px",
                            "attribution": f"{entry['credit']['author']} · {r['lic']} · " + (
                                d.get("source_title") or "архив преподавателя" if r["teacher"]
                                else f"{SITES[r['site']]} ({r['site']})" if r["site"]
                                else "Wikimedia Commons" if not r["own"] else "Мастерская КСиК")}
        if r["site"]:
            entry["sourceSite"] = r["site"]
            entry["sourceImage"] = d["source_image"]
            credits[r["id"]]["sourceSite"] = r["site"]
            credits[r["id"]]["sourceImage"] = d["source_image"]
        if r["teacher"]:
            entry["source"] = "teacher"
            credits[r["id"]]["source"] = "teacher"
            if d.get("source_file"):
                credits[r["id"]]["sourceFile"] = d["source_file"]
        if not dry:
            (content / "media" / fname).write_bytes(data)
        zs = sum(1 for z in r["zones"] if not z.get("background"))
        log.append(f"+ {r['id']} ({d['base']}, {w}×{h}, зон {zs}, {r['lic']})")
    if not dry and ready:
        dump(content / "media" / "photos.json", reg)
        credits_p.parent.mkdir(parents=True, exist_ok=True)
        dump(credits_p, credits)
    elif not dry:
        dump(content / "media" / "photos.json", reg)   # могли досчитаться phash реестра
    tail = f"добавлено {len(ready)} из {len(batch.get('photos', []))}" + (" (пробный прогон, ничего не записано)" if dry else "")
    return (1 if errs_all and not ready else 0), errs_all + log + [tail]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder")
    ap.add_argument("batch")
    ap.add_argument("--content", default=str(ROOT / "content"))
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--skip-bad", action="store_true")
    ap.add_argument("--allow-similar", action="store_true")
    ap.add_argument("--format", choices=("jpg", "webp"), default="jpg")
    ap.add_argument("--teacher", action="store_true",
                    help="все фото партии — из архива преподавателя (лицензия и автор по умолчанию, без ссылок на Commons)")
    a = ap.parse_args(argv)
    code, lines = run(Path(a.folder), Path(a.batch), Path(a.content), a.dry, a.skip_bad, a.allow_similar, a.format, a.teacher)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())

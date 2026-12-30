"""Значки вкладки из логотипа «Мастерская КСиК» (web/public/img/logo-color.svg, его делает tools/logo_m.py) — без генерации:
берём щит с буквой «М» как есть.

  python3 -I tools/favicon_from_logo.py web/public/img/logo-color.svg web/public/icons/favicon.svg
Убирает буквы надписи (по цвету #293F94) и метаданные, ставит квадратную рамку вокруг щита, прореживает градиент.
Если установлен cairosvg — рядом с favicon.svg рисует PNG 16/32/48, apple-touch-icon.png (180, белый фон, без прозрачности),
icon-192/512.png и favicon.ico (16+32+48, Pillow). Без cairosvg — только SVG (PNG тогда отрисовать отдельно).
"""
import io, os, re, sys

src = open(sys.argv[1], encoding="utf-8").read()
out = []
for ln in src.split("\n"):
    if ln.startswith("<path") and "16.067505%, 24.679565%, 58.029175%" in ln:  # буквы надписи — в значке не нужны
        continue
    out.append(ln)
s = "\n".join(out)
s = re.sub(r"<metadata.*?</metadata>", "", s, flags=re.S)
s = re.sub(r"<title>.*?</title>\n?", "", s, flags=re.S)
s = s.replace(' xmlns:c2pa="http://c2pa.org/manifest"', "")
# квадрат вокруг щита (щит: x 84–245, y 187.7–380.3), поля ~2 %
s = re.sub(r'width="606.75" height="192.50" viewBox="[^"]+"', 'width="200" height="200" viewBox="64.4 184 200 200"', s, count=1)
assert 'viewBox="64.4 184 200 200"' in s, "у входного логотипа другой габарит — ожидается 606.75×192.50"
stops = re.findall(r"<stop [^>]*/>\n?", s)
keep = [st for i, st in enumerate(stops) if i % 8 == 0 or i == len(stops) - 1]
s = s.replace("".join(stops), "".join(keep))
open(sys.argv[2], "w", encoding="utf-8").write(s)
print("svg", sys.argv[2])

try:
    import cairosvg
    from PIL import Image
except ImportError:
    sys.exit(0)

d = os.path.dirname(os.path.abspath(sys.argv[2]))


def png(n, bg=None):
    raw = cairosvg.svg2png(bytestring=s.encode("utf-8"), output_width=n, output_height=n, background_color=bg)
    return Image.open(io.BytesIO(raw))


for n in (16, 32, 48):
    png(n).save(os.path.join(d, "favicon-%d.png" % n), optimize=True)
png(180, "#ffffff").convert("RGB").save(os.path.join(d, "apple-touch-icon.png"), optimize=True)
for n in (192, 512):
    png(n).save(os.path.join(d, "icon-%d.png" % n), optimize=True)
png(48).save(os.path.join(d, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
print("png+ico", d)

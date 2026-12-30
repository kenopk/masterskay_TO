"""Логотип «Мастерская КСиК»: тот же щит и градиент, в щите буква «М» вместо прежней «П», надпись «МАСТЕРСКАЯ / КСиК».

Без генерации изображений: щит и градиент берутся из входного SVG как есть, «М» — многоугольник, посчитанный здесь
(толщина штриха, высота, скругления углов r = 4.05 — как у прежней «П»), надпись — контуры шрифта Evolventa Regular
(тем же шрифтом и цветом #293F94 была набрана прежняя надпись: пропорции «П» в надписи совпали с Evolventa до 0,1 %).

  python3 -I tools/logo_m.py web/public/img/logo-color.svg web/public/fonts/Evolventa-Regular.woff2 ВЫХОДНАЯ_ПАПКА
Выход: logo-color.svg, logo-white.svg (одноцветный белый, «М» вырезана), mark-color.svg, mark-white.svg (только щит).
Значки вкладки — потом tools/favicon_from_logo.py из logo-color.svg (буквы надписи у него убираются по цвету).
Повторный запуск на своём же выходе даёт тот же результат (щит и градиент читаются из входа).
"""
import math, os, re, sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

SRC, FONT, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
X0, Y0, X1, Y1 = 84.0, 187.75, 690.75, 380.25      # габарит прежнего логотипа (не меняем: размеры <img> везде те же)
MX1 = 245.0                                         # правый край щита
INK = "rgb(16.067505%, 24.679565%, 58.029175%)"     # #293F94 — цвет прежней надписи; по нему favicon_from_logo.py убирает буквы
WHITE = "rgb(100%, 100%, 100%)"

# ---------------------------------------------------------------- «М» в щите
# Прежняя «П»: x 123.1875…204.2539 (центр 163.72), y 221.4727…326.2227, ножки 26.87, перекладина 25.89, скругления r 4.05.
CX, TOP, BOT = 163.7207, 221.4727, 326.2227
STEM = 26.8711          # толщина ножки — как у «П»
DIAG = 21.0             # толщина наклонного штриха по нормали (тоньше ножки: иначе на 16 px вырез «V» не виден)
HALF = 56.0             # полуширина буквы (у «П» 40.53: «М» шире, иначе средний «V» не помещается)
NOTCH = 55.0            # глубина верхнего выреза «V» от верха буквы (подобрано по значкам 16/32 px)
R = 4.05                # радиус скругления углов — как у «П»


def m_polygon():
    L, Rr = CX - HALF, CX + HALF
    dx = HALF - STEM                       # по горизонтали от внутреннего края ножки до оси
    k = math.hypot(dx, NOTCH) / dx         # вертикальный сдвиг между параллельными краями наклонного штриха = DIAG·k
    off = DIAG * k
    yr = TOP + off                         # где нижний край наклонного штриха встречает внутренний край ножки
    vt, vb = TOP + NOTCH, TOP + NOTCH + off
    assert vb < BOT - R, "остриё «V» ушло за базовую линию: уменьшите NOTCH или DIAG"
    return [(L, TOP), (L + STEM, TOP), (CX, vt), (Rr - STEM, TOP), (Rr, TOP), (Rr, BOT), (Rr - STEM, BOT),
            (Rr - STEM, yr), (CX, vb), (L + STEM, yr), (L + STEM, BOT), (L, BOT)]


def rounded_path(pts, r):
    """Замкнутый многоугольник (по часовой на экране) со скруглёнными углами: дуги радиуса r, касательные к сторонам."""
    n, segs = len(pts), []
    for i in range(n):
        a, v, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        u1 = ((a[0] - v[0]), (a[1] - v[1])); l1 = math.hypot(*u1); u1 = (u1[0] / l1, u1[1] / l1)
        u2 = ((c[0] - v[0]), (c[1] - v[1])); l2 = math.hypot(*u2); u2 = (u2[0] / l2, u2[1] / l2)
        th = math.acos(max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1])))
        d = min(r / math.tan(th / 2), l1 * 0.45, l2 * 0.45)
        rr = d * math.tan(th / 2)
        t1 = (v[0] + u1[0] * d, v[1] + u1[1] * d)
        t2 = (v[0] + u2[0] * d, v[1] + u2[1] * d)
        cross = (v[0] - a[0]) * (c[1] - v[1]) - (v[1] - a[1]) * (c[0] - v[0])
        segs.append((t1, t2, rr, 1 if cross > 0 else 0))
    f = lambda p: "%.6f %.6f" % p
    out = ["M " + f(segs[0][1])]
    for i in range(1, n + 1):
        t1, t2, rr, sw = segs[i % n]
        out.append("L " + f(t1))
        out.append("A %.6f %.6f 0 0 %d %s" % (rr, rr, sw, f(t2)))
    out.append("Z")
    return " ".join(out)


M_D = rounded_path(m_polygon(), R)

# ---------------------------------------------------------------- надпись Evolventa Regular
font = TTFont(FONT)
gs, cmap = font.getGlyphSet(), font.getBestCmap()


def run(text, scale, ox, base):
    """Контуры строки: начало строки ox, базовая линия base, без трекинга (у прежней надписи трекинг 0)."""
    paths, x = [], ox
    for ch in text:
        g = cmap[ord(ch)]
        if ch != " ":
            pen = SVGPathPen(gs, ntos=lambda v: ("%.4f" % v).rstrip("0").rstrip("."))
            gs[g].draw(TransformPen(pen, (scale, 0, 0, -scale, x, base)))
            paths.append(pen.getCommands())
        x += gs[g].width * scale
    return paths


def ink_bounds(text, scale, ox, base):
    bp, x = BoundsPen(gs), ox
    for ch in text:
        g = cmap[ord(ch)]
        gs[g].draw(TransformPen(bp, (scale, 0, 0, -scale, x, base)))
        x += gs[g].width * scale
    return bp.bounds


UPM_CAP = 1513.0
# Строка 2 «КСиК» — кегль и место прежней строки «КОЛЛЕДЖ»: высота прописной 62.29, базовая 331.22, левый край знака 269.22.
s2 = 62.293 / UPM_CAP
b = ink_bounds("КСиК", s2, 0, 0); ox2 = 269.2227 - b[0]
# Строка 1 «МАСТЕРСКАЯ» — базовая прежней строки 1 (252.04); кегль подобран, чтобы строка заняла всю ширину надписи 269.43…690.38.
b = ink_bounds("МАСТЕРСКАЯ", 1.0, 0, 0)
s1 = (690.3789 - 269.4297) / (b[2] - b[0])
ox1 = 269.4297 - b[0] * s1
TEXT = run("МАСТЕРСКАЯ", s1, ox1, 252.0391) + run("КСиК", s2, ox2, 331.2188)

# ---------------------------------------------------------------- сборка
s = open(SRC, encoding="utf-8").read()
s = re.sub(r"<metadata.*?</metadata>", "", s, flags=re.S)
shield_d = re.search(r'<clipPath id="clip-1">\s*<path[^>]* d="([^"]+)"', s).group(1)
grad = re.search(r"<linearGradient .*?</linearGradient>", s, re.S).group(0)
defs = ('<defs>\n<clipPath id="clip-1">\n<path clip-rule="nonzero" d="%s"/>\n</clipPath>\n%s\n</defs>\n' % (shield_d, grad))
shield = ('<g clip-path="url(#clip-1)">\n<path fill-rule="nonzero" fill="url(#linear-pattern-0)" '
          'd="M 81.964844 187.769531 L 81.964844 380.253906 L 249.121094 380.253906 L 249.121094 187.769531 Z"/>\n</g>\n')
letter = '<path fill-rule="nonzero" fill="%s" fill-opacity="1" d="%s"/>\n' % (WHITE, M_D)
text_color = "".join('<path fill-rule="nonzero" fill="%s" fill-opacity="1" d="%s"/>\n' % (INK, d) for d in TEXT)
text_white = "".join('<path fill="#FFFFFF" d="%s"/>\n' % d for d in TEXT)
white_shield = '<path fill="#FFFFFF" fill-rule="evenodd" d="%s %s"/>\n' % (shield_d, M_D)


def svg(vb, inner, label):
    w, h = vb[2], vb[3]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="%.2f" height="%.2f" '
            'viewBox="%.2f %.2f %.2f %.2f" role="img" aria-label="%s">\n<title>%s</title>\n%s</svg>\n'
            % (w, h, vb[0], vb[1], w, h, label, label, inner))


full = (X0, Y0, X1 - X0, Y1 - Y0)
mark = (X0, Y0, MX1 - X0, Y1 - Y0)
os.makedirs(OUT, exist_ok=True)
files = {
    "logo-color.svg": svg(full, defs + shield + letter + text_color, "Мастерская КСиК"),
    "logo-white.svg": svg(full, white_shield + text_white, "Мастерская КСиК"),
    "mark-color.svg": svg(mark, defs + shield + letter, "Мастерская КСиК"),
    "mark-white.svg": svg(mark, white_shield, "Мастерская КСиК"),
}
for name, body in files.items():
    open(os.path.join(OUT, name), "w", encoding="utf-8").write(body)
print("ok", OUT, "строка 1: кегль %.2f (прописная %.2f)" % (s1 * 2048, s1 * UPM_CAP))

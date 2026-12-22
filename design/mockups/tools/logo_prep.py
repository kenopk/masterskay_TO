# -*- coding: utf-8 -*-
"""logo_prep.py — нарезка логотипа колледжа из sources/logo/logo.svg (лист Letter 792×612).
Границы логотипа найдены рендером (альфа-канал): x 84…690.75, y 187.75…380.25.
Выход (design/mockups/assets/):
  logo-color.svg  — оригинал: щит с градиентом + «ПЕТРОВСКИЙ КОЛЛЕДЖ» (#293F94), viewBox обрезан
  logo-white.svg  — одноцветный белый для цветного фона (брендбук с. 4): щит белый, «П» вырезана (evenodd)
  mark-color.svg / mark-white.svg — сокращённая версия «часть Б» (только щит)
Градиент, контуры и кривые — без изменений (брендбук с. 5: только оригинальная векторная версия).
Единица охранного поля u = длина горизонтального штриха «П» = 81.07 ед. (x 123.19…204.25) = 0.4211 высоты логотипа.
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SRC = os.path.join(ROOT, 'sources', 'logo', 'logo.svg')
OUT = os.path.join(HERE, '..', 'assets')
X0, Y0, X1, Y1 = 84.0, 187.75, 690.75, 380.25
MX1 = 245.0  # правый край щита

s = open(SRC, encoding='utf-8').read()
s = re.sub(r'<metadata.*?</metadata>', '', s, flags=re.S)
s = re.sub(r'\s+xmlns:c2pa="[^"]*"', '', s)
defs = re.search(r'<defs>.*?</defs>', s, re.S).group(0)
body = s[s.find('</defs>') + 7:s.rfind('</svg>')]
shield_d = re.search(r'<clipPath id="clip-1">\s*<path[^>]* d="([^"]+)"', s).group(1)
p_d = re.search(r'fill="rgb\(100%, 100%, 100%\)" fill-opacity="1" d="([^"]+)"', s).group(1)
text_paths = re.findall(r'<path fill-rule="nonzero" fill="rgb\(16\.067505%, 24\.679565%, 58\.029175%\)"[^>]*/>', s)
assert len(text_paths) == 17, len(text_paths)

def svg(vb, inner, defs_=''):
    w, h = vb[2], vb[3]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="%.2f" height="%.2f" '
            'viewBox="%.2f %.2f %.2f %.2f">%s%s</svg>\n' % (w, h, vb[0], vb[1], w, h, defs_, inner))

full = (X0, Y0, X1 - X0, Y1 - Y0)
mark = (X0, Y0, MX1 - X0, Y1 - Y0)
color_inner = body
grad_group = body[body.find('<g clip-path'):]
white_shield = '<path fill="#FFFFFF" fill-rule="evenodd" d="%s %s"/>' % (shield_d, p_d)
white_text = ''.join(re.sub(r'fill="rgb\([^)]*\)"', 'fill="#FFFFFF"', p) for p in text_paths)
os.makedirs(OUT, exist_ok=True)
open(os.path.join(OUT, 'logo-color.svg'), 'w').write(svg(full, color_inner, defs))
open(os.path.join(OUT, 'mark-color.svg'), 'w').write(svg(mark, grad_group, defs))
open(os.path.join(OUT, 'logo-white.svg'), 'w').write(svg(full, white_shield + white_text))
open(os.path.join(OUT, 'mark-white.svg'), 'w').write(svg(mark, white_shield))
print('ok', OUT)

# -*- coding: utf-8 -*-
"""kit.py — общие компоненты макетов «Мастерская КСиК» (этап 2).
SVG-строки → cairosvg → PNG. Шрифты: копии с уникальными именами (tools/fonts_prep.py),
потому что cairo не умеет выбирать начертание вариативного шрифта.
Все цвета берутся из design/color/tokens.json (пересборка подхватывает новую палитру).
"""
import json, os, math, html, re, base64, io
from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
TOKENS = json.load(open(os.path.join(ROOT, 'design', 'color', 'tokens.json'), encoding='utf-8'))
FONTDIR = os.path.expanduser('~/.fonts/mk')

L = TOKENS['light']; D = TOKENS['dark']; A = TOKENS['annotation']; S = TOKENS['scale']; B = TOKENS['brand']
INK = S['ink']['950']; SKY = B['oit.sky']; SKY_L = B['oit.light']; DEEP = B['oit.deep']
NIGHT = B['college.night']; INDIGO = B['college.indigo']; WHITE = '#FFFFFF'
MAG = A['annot.hint']

# ---------------------------------------------------------------- темы
def theme(name):
    t = dict(L if name == 'light' else D)
    t['name'] = name
    return t
LT = theme('light'); DT = theme('dark')

# ---------------------------------------------------------------- шрифты
FAM = {('g', w): 'MkGolos%d' % w for w in (400, 500, 600, 700, 800, 900)}
FAM.update({('e', 400): 'MkEvo400', ('e', 700): 'MkEvo700',
            ('m', 400): 'MkMono400', ('m', 500): 'MkMono500', ('m', 700): 'MkMono700'})
_fcache = {}
def _font(f, w, size):
    k = (f, w, round(size * 4))
    if k not in _fcache:
        _fcache[k] = ImageFont.truetype(os.path.join(FONTDIR, FAM[(f, w)] + '.ttf'), size * 4)
    return _fcache[k]

def tw(s, size, f='g', w=400, ls=0.0):
    """ширина строки в px (без хвостового межбуквенного)."""
    if not s:
        return 0.0
    return _font(f, w, size).getlength(s) / 4.0 + ls * (len(s) - 1)

def esc(s):
    return html.escape(str(s), quote=True)

_cmaps = {}
_TRANSL = {'ł': 'l', 'Ł': 'L', 'ø': 'o', 'Ø': 'O', 'đ': 'd', 'Đ': 'D', 'ß': 'ss', 'ı': 'i', 'æ': 'ae', 'œ': 'oe'}
def glyph_safe(s, f='g', w=400):
    """символы, которых нет в шрифте (польские ł, ś… в подписях Commons), заменяем базовой латиницей."""
    key = FAM[(f, w)]
    if key not in _cmaps:
        try:
            from fontTools.ttLib import TTFont
            _cmaps[key] = set(TTFont(os.path.join(FONTDIR, key + '.ttf')).getBestCmap().keys())
        except Exception:
            _cmaps[key] = None
    cm = _cmaps[key]
    if not cm or all(ord(c) in cm for c in s):
        return s
    import unicodedata
    out = []
    for c in s:
        if ord(c) in cm:
            out.append(c); continue
        r = _TRANSL.get(c)
        if r is None:
            r = ''.join(ch for ch in unicodedata.normalize('NFKD', c) if not unicodedata.combining(ch)) or '?'
        out.append(r)
    return ''.join(out)

def text(x, y, s, size=16, f='g', w=400, fill=INK, anchor='start', ls=0, op=None, extra=''):
    """y — базовая линия. anchor считается здесь (cairosvg + letter-spacing ненадёжны)."""
    s = glyph_safe(str(s), f, w)
    width = tw(s, size, f, w, ls)
    if anchor == 'end':
        x = x - width
    elif anchor == 'middle':
        x = x - width / 2
    a = ''
    if ls:
        a += ' letter-spacing="%.2f"' % ls
    if op is not None:
        a += ' opacity="%s"' % op
    return '<text x="%.2f" y="%.2f" font-family="%s" font-size="%.2f" fill="%s"%s %s>%s</text>' % (
        x, y, FAM[(f, w)], size, fill, a, extra, esc(s))

def wrap(s, size, maxw, f='g', w=400, ls=0):
    lines = []
    for para in str(s).split('\n'):
        words = para.split(' ')
        cur = ''
        for wd in words:
            t = (cur + ' ' + wd) if cur else wd
            if tw(t, size, f, w, ls) <= maxw or not cur:
                cur = t
            else:
                lines.append(cur); cur = wd
        lines.append(cur)
    return lines

def para(x, y, s, size=16, maxw=400, lh=None, f='g', w=400, fill=INK, ls=0, maxlines=None, anchor='start'):
    """абзац; y — базовая линия первой строки. → (svg, число строк, низ последней базовой)."""
    lh = lh or round(size * 1.45)
    ls_ = wrap(s, size, maxw, f, w, ls)
    if maxlines and len(ls_) > maxlines:
        raise ValueError('не помещается (%d>%d строк): %s' % (len(ls_), maxlines, s[:60]))
    out = [text(x, y + i * lh, l, size, f, w, fill, anchor, ls) for i, l in enumerate(ls_)]
    return ''.join(out), len(ls_), y + (len(ls_) - 1) * lh

def fit(s, size, maxw, f='g', w=400, ls=0):
    if tw(s, size, f, w, ls) > maxw:
        raise ValueError('строка не помещается (%.0f>%.0f): %s' % (tw(s, size, f, w, ls), maxw, s))
    return s

# ---------------------------------------------------------------- примитивы
def rect(x, y, w, h, fill='none', stroke=None, sw=1, dash=None, op=None, rx=0, extra=''):
    a = ' stroke="%s" stroke-width="%s"' % (stroke, sw) if stroke else ''
    if dash:
        a += ' stroke-dasharray="%s"' % dash
    if op is not None:
        a += ' opacity="%s"' % op
    if rx:
        a += ' rx="%s"' % rx
    return '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s"%s %s/>' % (x, y, w, h, fill, a, extra)

def line(x1, y1, x2, y2, stroke=INK, sw=1, dash=None, op=None, cap='butt'):
    a = ' stroke-dasharray="%s"' % dash if dash else ''
    if op is not None:
        a += ' opacity="%s"' % op
    return '<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="%s" stroke-linecap="%s"%s/>' % (
        x1, y1, x2, y2, stroke, sw, cap, a)

def path(d, stroke='none', sw=1, fill='none', op=None, dash=None, join='miter', cap='butt', extra=''):
    a = ' opacity="%s"' % op if op is not None else ''
    if dash:
        a += ' stroke-dasharray="%s"' % dash
    return '<path d="%s" fill="%s" stroke="%s" stroke-width="%s" stroke-linejoin="%s" stroke-linecap="%s"%s %s/>' % (
        d, fill, stroke, sw, join, cap, a, extra)

def circle(cx, cy, r, fill='none', stroke=None, sw=1, op=None):
    a = ' stroke="%s" stroke-width="%s"' % (stroke, sw) if stroke else ''
    if op is not None:
        a += ' opacity="%s"' % op
    return '<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s"%s/>' % (cx, cy, r, fill, a)

def g(content, tr=None, op=None):
    a = ' transform="%s"' % tr if tr else ''
    if op is not None:
        a += ' opacity="%s"' % op
    return '<g%s>%s</g>' % (a, content)

# ---------------------------------------------------------------- сетка 1366
M, GUT, COLS = 40, 16, 12
CW = (1366 - 2 * M - (COLS - 1) * GUT) / COLS  # 92.5
def cx(c):
    """левый край колонки c (0..12)."""
    return M + c * (CW + GUT)
def span(n):
    return n * CW + (n - 1) * GUT

# ---------------------------------------------------------------- иконки 20×20, штрих 2
ICON_NAMES = []
def icon(name, x, y, s=20, c=INK, sw=2):
    k = s / 20.0
    P = {
        'zoom_in': 'M8.5 3a5.5 5.5 0 1 1 0 11a5.5 5.5 0 1 1 0-11zM12.5 12.5L17 17M6 8.5h5M8.5 6v5',
        'zoom_out': 'M8.5 3a5.5 5.5 0 1 1 0 11a5.5 5.5 0 1 1 0-11zM12.5 12.5L17 17M6 8.5h5',
        'full': 'M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4',
        'fit': 'M3 3h14v14H3zM7 7h6v6H7z',
        'reset': 'M4 10a6 6 0 1 0 2-4.5M4 3v3.5h3.5',
        'book': 'M3 4h5a2 2 0 0 1 2 2v11a2 2 0 0 0-2-2H3zM17 4h-5a2 2 0 0 0-2 2v11a2 2 0 0 1 2-2h5z',
        'arrow': 'M3 10h13M11 5l5 5l-5 5',
        'arrow_l': 'M17 10H4M9 5L4 10l5 5',
        'check': 'M4 10.5l4 4L16 6',
        'cross': 'M5 5l10 10M15 5L5 15',
        'lock': 'M5 9h10v8H5zM7 9V6a3 3 0 0 1 6 0v3',
        'download': 'M10 3v10M6 9l4 4l4-4M4 17h12',
        'flag': 'M5 17V3M5 4h9l-2 3l2 3H5',
        'clock': 'M10 3a7 7 0 1 1 0 14a7 7 0 1 1 0-14zM10 6v4l3 2',
        'user': 'M10 3a3.5 3.5 0 1 1 0 7a3.5 3.5 0 1 1 0-7zM3.5 17a6.5 6.5 0 0 1 13 0',
        'search': 'M8.5 3a5.5 5.5 0 1 1 0 11a5.5 5.5 0 1 1 0-11zM12.5 12.5L17 17',
        'eye': 'M2 10s3-5.5 8-5.5S18 10 18 10s-3 5.5-8 5.5S2 10 2 10zM10 7.5a2.5 2.5 0 1 1 0 5a2.5 2.5 0 1 1 0-5z',
        'exit': 'M8 4H4v12h4M12 6l4 4l-4 4M16 10H8',
        'print': 'M6 8V3h8v5M6 14H3V8h14v6h-3M6 12h8v5H6z',
        'key': 'M7 7a4 4 0 1 1 0 .1zM10 10l7 7M14 14l2-2M16 16l1.5-1.5',
        'grid': 'M3 3h6v6H3zM11 3h6v6h-6zM3 11h6v6H3zM11 11h6v6h-6z',
        'pause': 'M7 4v12M13 4v12',
        'text': 'M3 16L7.5 4h1L13 16M5 12h6M14 16l2.5-6l2.5 6M14.8 14h3.4',
        'motion': 'M2 10h3l2-5l3 10l3-8l2 3h3',
        'chev': 'M7 8l3 3l3-3',
        'list': 'M7 5h10M7 10h10M7 15h10M3 5h1M3 10h1M3 15h1',
        'map': 'M3 4l5 2l4-2l5 2v11l-5-2l-4 2l-5-2zM8 6v11M12 4v11',
        'target': 'M10 2v4M10 14v4M2 10h4M14 10h4M10 7a3 3 0 1 1 0 6a3 3 0 1 1 0-6z',
        'atlas': 'M3 3h6v14H3zM11 3h6v6h-6zM11 11h6v6h-6z',
        'star': 'M10 2.5l2.3 4.9l5.2.6l-3.9 3.6l1.1 5.2L10 14.2L5.3 16.8l1.1-5.2L2.5 8l5.2-.6z',
        'refresh': 'M16 10a6 6 0 1 1-2-4.5M16 3v3.5h-3.5',
        'plus': 'M10 4v12M4 10h12',
        'minus': 'M4 10h12',
        'upload': 'M10 13V3M6 7l4-4l4 4M4 17h12',
    }
    return '<path d="%s" transform="translate(%.2f %.2f) scale(%.3f)" fill="none" stroke="%s" stroke-width="%.2f" stroke-linecap="square" stroke-linejoin="miter"/>' % (
        P[name], x, y, k, c, sw / k)

# ---------------------------------------------------------------- метки, кнопки, бейджи
def eyebrow(x, y, s, fill=None, t=LT, size=12):
    """метка КАПС Evolventa Bold с разрядкой."""
    return text(x, y, s.upper(), size, 'e', 700, fill or t['text.secondary'], ls=size * 0.08)

def mono(x, y, s, size=12, fill=INK, w=500, anchor='start', ls=0.3):
    return text(x, y, s, size, 'm', w, fill, anchor, ls)

BTN_H = 44
def btn_w(label, icon_name=None, arrow=False, size=13, pad=20):
    w = tw(label.upper(), size, 'e', 700, size * 0.08) + pad * 2
    if icon_name:
        w += 28
    if arrow:
        w += 28
    return w

def btn(x, y, label, kind='primary', t=LT, w=None, h=BTN_H, icon_name=None, arrow=False, size=13, anchor='start', pad=20):
    """кнопка: всегда с подписью (правка заказчика №9). kind: primary|accent|secondary|danger|disabled|ghost"""
    bw = w or btn_w(label, icon_name, arrow, size, pad)
    if anchor == 'end':
        x = x - bw
    if kind == 'primary':
        bg, fg, bd = t['action.primary.bg'], t['action.primary.fg'], None
    elif kind == 'accent':
        bg, fg, bd = t['action.accent.bg'], t['action.accent.fg'], None
    elif kind == 'secondary':
        bg, fg, bd = 'none', t['action.secondary.fg'], t['action.secondary.border']
    elif kind == 'danger':
        bg, fg, bd = 'none', t['error.fg'], t['error.fg']
    elif kind == 'disabled':
        bg, fg, bd = t['action.disabled.bg'], t['action.disabled.fg'], None
    else:  # ghost
        bg, fg, bd = 'none', t['text.primary'], None
    out = [rect(x, y, bw, h, bg)]
    if bd:
        out.append(rect(x + 1, y + 1, bw - 2, h - 2, 'none', bd, 2))
    tx = x + pad
    if icon_name:
        out.append(icon(icon_name, tx, y + h / 2 - 9, 18, fg, 2))
        tx += 28
    out.append(text(tx, y + h / 2 + size * 0.36, label.upper(), size, 'e', 700, fg, ls=size * 0.08))
    if arrow:
        out.append(icon('arrow', x + bw - pad - 18, y + h / 2 - 9, 18, fg, 2))
    return ''.join(out), bw

def chip(x, y, label, fg=INK, bg='none', bd=None, size=11, h=22, f='m', w=500, pad=8, dash=None, ls=0.3):
    cw = tw(label, size, f, w, ls) + pad * 2
    out = rect(x, y, cw, h, bg)
    if bd:
        out += rect(x + .5, y + .5, cw - 1, h - 1, 'none', bd, 1, dash)
    out += text(x + pad, y + h / 2 + size * 0.36, label, size, f, w, fg, ls=ls)
    return out, cw

def level(x, y, code, t=LT):
    """бейдж уровня [Б]/[О]/[Р]/[ДЭ]/[★] (звезды нет в JetBrains Mono — рисуем значком)."""
    if '★' in code:
        w = 40
        o = rect(x + .5, y + .5, w - 1, 21, 'none', t['border.strong'], 1)
        o += mono(x + 6, y + 15, '[', 11, t['text.primary'], 700, ls=0) + mono(x + w - 6, y + 15, ']', 11, t['text.primary'], 700, 'end', 0)
        o += icon('star', x + w / 2 - 7, y + 4, 14, t['text.primary'], 1.6)
        return o, w
    return chip(x, y, code, t['text.primary'], 'none', t['border.strong'], 11, 22, 'm', 700, 6)

def chips_row(x, y, items, gap=6):
    out = []
    for it in items:
        s, w = it(x, y)
        out.append(s); x += w + gap
    return ''.join(out), x

def status_badge(x, y, state, t=LT, label=None, size=11, h=24):
    """состояние: цвет + форма + текст (не только цветом)."""
    m = {
        'not': ('НЕ НАЧАТ', t['state.notStarted.fg'], 'none', t['state.notStarted.border'], 'circle'),
        'work': ('В РАБОТЕ', t['state.inProgress.fg'], t['state.inProgress.bg'], None, 'half'),
        'closed': ('НАРЯД ЗАКРЫТ', t['state.passed.fg'], t['state.passed.bg'], t['state.passed.border'], 'check'),
        'admit': ('ДОПУСК ПОЛУЧЕН', t['state.admitted.fg'], t['state.admitted.bg'], None, 'check'),
        'fail': ('НЕТ ДОПУСКА', t['state.failed.fg'], t['state.failed.bg'], t['state.failed.border'], 'cross'),
        'locked': ('ЗАКРЫТО', t['state.locked.fg'], t['state.locked.bg'], None, 'lock'),
        'soon': ('СКОРО', t['state.soon.fg'], t['state.soon.bg'], t['state.soon.border'], 'clock'),
        'return': ('ВОЗВРАТ', t['warning.fg'], t['warning.subtle'], None, 'refresh'),
        'exam': ('АТТЕСТАЦИЯ', t['text.primary'], 'none', t['border.strong'], 'clock'),
    }
    lab, fg, bg, bd, shape = m[state]
    lab = label or lab
    wid = tw(lab, size, 'e', 700, size * .08) + 12 + 22
    out = [rect(x, y, wid, h, bg)]
    if bd:
        out.append(rect(x + .5, y + .5, wid - 1, h - 1, 'none', bd, 1, '2 4' if state == 'soon' else None))
    ix, iy = x + 7, y + h / 2
    if shape == 'circle':
        out.append(circle(ix + 5, iy, 4.5, 'none', fg, 1.5))
    elif shape == 'half':
        out.append(circle(ix + 5, iy, 5, 'none', fg, 1.5)); out.append(path('M%.1f %.1f a5 5 0 0 1 0 10z' % (ix + 5, iy - 5), fill=fg))
    elif shape == 'dash':
        out.append(line(ix, iy, ix + 10, iy, fg, 2, '3 2'))
    else:
        nm = {'check': 'check', 'cross': 'cross', 'lock': 'lock', 'refresh': 'refresh', 'clock': 'clock'}[shape]
        out.append(icon(nm, ix - 1, iy - 6, 12, fg, 1.6))
    out.append(text(x + 22, y + h / 2 + size * .36, lab, size, 'e', 700, fg, ls=size * .08))
    return ''.join(out), wid

def progress(x, y, w, frac, t=LT, h=8, segments=None, fill=None, track=None, ret=None, todo_border=None, poster=False):
    """полоса до 100 %. segments: 'ok' (заливка), 'ret' (warning + контур + ↺), 'now' (контур 2 px), 'todo' (пустой с контуром).
    Смысл не только цветом: заливка / контур / значок (замечания цветовика 1, 2, 8)."""
    dark = t['name'] == 'dark'
    okc = fill or (t['accent.fill'] if dark else INK)
    if poster:
        okc = t['poster.ink']
    tb = todo_border or (t['poster.outline'] if poster else t['border.control'])
    if segments:
        n = len(segments); gap = 3; sw = (w - gap * (n - 1)) / n; out = []
        for i, sgm in enumerate(segments):
            sx = x + i * (sw + gap)
            if sgm == 'ok':
                out.append(rect(sx, y, sw, h, okc))
            elif sgm == 'ret':
                out.append(rect(sx, y, sw, h, t['warning.fill']))
                out.append(rect(sx + .5, y + .5, sw - 1, h - 1, 'none', INK, 1))
                if sw >= 22 and h >= 8:
                    out.append(icon('refresh', sx + sw / 2 - h * .55, y + h / 2 - h * .55, h * 1.1, INK, 1.6))
            elif sgm == 'now':
                out.append(rect(sx, y, sw, h, t['bg.canvas'] if not poster else t['poster.paper']))
                out.append(rect(sx + 1, y + 1, sw - 2, h - 2, 'none', t['border.strong'] if not poster else t['poster.outline'], 2))
            else:
                out.append(rect(sx + .75, y + .75, sw - 1.5, h - 1.5, 'none', tb, 1.5 if poster else 1))
        return ''.join(out)
    track = track or t['bg.sunken']
    return rect(x, y, w, h, track) + rect(x + .5, y + .5, w - 1, h - 1, 'none', t['border.control'], 1) + rect(x, y, w * frac, h, okc)

# ---------------------------------------------------------------- логотип колледжа (новый, этап 3)
# Файлы — assets/*.svg (tools/logo_prep.py режет sources/logo/logo.svg, вектор не меняется).
# Брендбук с. 3–5: охранное поле u = длина горизонтального штриха «П» = 0.4211·h; без теней и обводок;
# не перекрывать фоном/градиентом; на цветном фоне — одноцветный белый; ч/б и чёрный вариант запрещены.
LOGO_AR = 606.75 / 192.5      # ширина/высота полного логотипа
MARK_AR = 161.0 / 192.5       # ширина/высота щита («часть Б»)
LOGO_U = 81.07 / 192.5        # единица охранного поля в долях высоты
_logo_src = {}
_lid = [0]
def _logo_inner(name):
    if name not in _logo_src:
        s = open(os.path.join(HERE, 'assets', name + '.svg'), encoding='utf-8').read()
        s = re.sub(r'<metadata.*?</metadata>', '', s, flags=re.S)   # хранилище дописывает в SVG манифест C2PA
        s = s[s.find('<svg'):]
        vb = re.search(r'viewBox="([^"]+)"', s).group(1)
        inner = s[s.find('>') + 1:s.rfind('</svg>')]
        _logo_src[name] = (vb, inner)
    return _logo_src[name]

def logo(x, y, h, variant='color', mark=False, guard=False):
    """логотип высотой h. variant: color (на белом/светлом) | white (на цветном/тёмном фоне).
    → (svg, ширина, u). guard=True — показать охранное поле (только для листа дизайн-системы)."""
    name = ('mark-' if mark else 'logo-') + variant
    vb, inner = _logo_inner(name)
    _lid[0] += 1; pre = 'lg%d-' % _lid[0]
    inner = re.sub(r'id="([^"]+)"', lambda m: 'id="%s%s"' % (pre, m.group(1)), inner)
    inner = re.sub(r'url\(#([^)]+)\)', lambda m: 'url(#%s%s)' % (pre, m.group(1)), inner)
    w = h * (MARK_AR if mark else LOGO_AR)
    u = h * LOGO_U
    out = '<svg x="%.2f" y="%.2f" width="%.2f" height="%.2f" viewBox="%s" preserveAspectRatio="xMinYMin meet" overflow="visible">%s</svg>' % (x, y, w, h, vb, inner)
    if guard:
        out = rect(x - u, y - u, w + 2 * u, h + 2 * u, 'none', MAG, 1, '4 3') + out
    return out, w, u

def logo_lockup(x, y, h, t=None, variant=None, caption=('Отделение информационных технологий', '09.02.01 · Компьютерные системы и комплексы'), fg=None, fg2=None, csize=11):
    """логотип + подпись отделения справа, за охранным полем (u) и тонкой линией. → (svg, полная ширина)."""
    t = t or LT
    variant = variant or ('white' if t['name'] == 'dark' else 'color')
    s, w, u = logo(x, y, h, variant)
    lx = x + w + u
    out = [s, line(lx, y + 2, lx, y + h - 2, fg2 or t['border.default'], 1)]
    tx = lx + max(12, u * .8)
    c1, c2 = caption
    out.append(text(tx, y + h / 2 - 3, c1, csize, 'g', 600, fg or t['text.primary']))
    out.append(text(tx, y + h / 2 + csize + 2, c2, csize - .5, 'm', 400, fg2 or t['text.secondary'], ls=.2))
    cw = max(tw(c1, csize, 'g', 600), tw(c2, csize - .5, 'm', 400, .2))
    return ''.join(out), tx + cw - x

def gerb_slot(x, y, w=48, h=40, t=LT, label=True):
    """совместимость со старыми вызовами: теперь ставит знак колледжа («часть Б»), вписанный в рамку w×h."""
    mh = min(h, w / MARK_AR)
    s, mw, u = logo(x + (w - mh * MARK_AR) / 2, y + (h - mh) / 2, mh, 'white' if t['name'] == 'dark' else 'color', mark=True)
    return s

# ---------------------------------------------------------------- шапка/подвал
def header(t=LT, active='План', user=('Смирнов К.', '53-55', 'Разряд 3'), mode='student', W=1366, title=None):
    """тонкая полоса ОИТ (как утилита сайта колледжа) + шапка 56 px."""
    dark = t['name'] == 'dark'
    bg = t['bg.canvas'] if not dark else t['bg.sunken']
    out = [rect(0, 0, W, 4, SKY), rect(0, 4, W, 56, bg), line(0, 60, W, 60, t['border.default'], 1)]
    # логотип h=28 → охранное поле u≈11.8 px: 18−11.8 > 4 (полоса ОИТ), 46+11.8 < 60 (линия шапки)
    s, lw = logo_lockup(M, 18, 28, t, caption=('Отделение информационных технологий', '09.02.01 · КСиК · ПМ.03'), csize=11)
    out.append(s)
    # продукт
    px = cx(4) - 16
    out.append(line(px, 16, px, 48, t['border.default'], 1))
    out.append(text(px + 16, 29, 'МАСТЕРСКАЯ КСиК', 12, 'e', 700, t['text.primary'], ls=1.0))
    out.append(text(px + 16, 46, 'кабинет преподавателя' if mode == 'teacher' else 'сервисный центр ОИТ', 11, 'm', 400, t['text.secondary'], ls=.2))
    # навигация
    nav = ['Группы', 'Аттестация', 'Ошибки', 'Выгрузка'] if mode == 'teacher' else ['План', 'Атлас', 'Профиль']
    nx = cx(6) + 8 if mode != 'teacher' else px + 16 + tw('кабинет преподавателя', 11, 'm', 400, .2) + 36
    for n in nav:
        w = tw(n.upper(), 12, 'e', 700, 1.0)
        col = t['text.primary'] if n == active else t['text.secondary']
        out.append(text(nx, 38, n.upper(), 12, 'e', 700, col, ls=1.0))
        if n == active:
            out.append(rect(nx, 56, w, 4, t['text.primary']))
        nx += w + 26
    # справа: пользователь + доступность + выход
    rx = W - M
    s, ew = btn(rx, 14, 'Выйти', 'ghost', t, h=32, icon_name='exit', size=11, anchor='end', pad=8)
    out.append(s); rx -= ew + 8
    out.append(line(rx, 18, rx, 42, t['border.default'])); rx -= 12
    # переключатели доступности: «Аа+», «Анимация»
    for lab, ic in ((('Анимация', 'motion'), ('Аа+', 'text')) if mode != 'teacher' else (('Аа+', 'text'),)):
        s, ew = btn(rx, 14, lab, 'ghost', t, h=32, icon_name=ic, size=10.5, anchor='end', pad=6)
        out.append(s); rx -= ew + 2
    out.append(line(rx - 6, 18, rx - 6, 42, t['border.default'])); rx -= 18
    name, grp, rank = user
    ublock = max(tw(name, 13, 'g', 600), tw('%s · %s' % (grp, rank), 11, 'm', 400, .2))
    if nx - 26 > rx - ublock - 16:
        raise ValueError('шапка: навигация наезжает на блок пользователя')
    out.append(text(rx, 29, name, 13, 'g', 600, t['text.primary'], 'end'))
    out.append(text(rx, 46, '%s · %s' % (grp, rank), 11, 'm', 400, t['text.secondary'], 'end', .2))
    return ''.join(out)

def footer(t=LT, W=1366, H=768, extra=''):
    y = H - 22
    out = line(0, y, W, y, t['border.subtle'])
    out += mono(M, y + 15, '© СПб ГБПОУ «Петровский колледж» · ОИТ · Мастерская КСиК · макет v0.3 · 22.12.2026', 10, t['text.muted'], 400, ls=.2)
    out += mono(W - M, y + 15, extra or 'Источники фото · Доступность · Помощь', 10, t['text.muted'], 400, 'end', .2)
    return out

# ---------------------------------------------------------------- координатная рамка A–L / 01–NN
LET = 'ABCDEFGHIJKL'
def coord_frame(x, y, w, h, cols=12, rows=6, t=LT, color=None, size=10, ticks=True, inside=False, left=True, top=True):
    c = color or t['coord.fg']
    out = []
    cw_, rh = w / cols, h / rows
    for i in range(cols):
        if top:
            out.append(mono(x + cw_ * i + cw_ / 2, y - 6, LET[i], size, c, 500, 'middle', 0))
        if ticks and i:
            out.append(line(x + cw_ * i, y - 4, x + cw_ * i, y, c, 1))
    for j in range(rows):
        if left:
            out.append(mono(x - 6, y + rh * j + rh / 2 + size * .36, '%02d' % (j + 1), size, c, 500, 'end', 0))
        if ticks and j:
            out.append(line(x - 4, y + rh * j, x, y + rh * j, c, 1))
    return ''.join(out)

# ---------------------------------------------------------------- фото: реальный снимок из слота или заглушка
# ИСКАТЕЛЬ кладёт design/photos/<slot>.jpg + design/photos/credits.json {slot: {file, title, author, license, license_url, source_url}}.
# В заданиях — без цветовых фильтров и без генерации: фото вставляется как есть (только кадрирование/масштаб).
PHOTOS = os.path.join(ROOT, 'design', 'photos')
_credits = {}
def credits():
    p = os.path.join(PHOTOS, 'credits.json')
    if 'data' not in _credits:
        try:
            d = json.load(open(p, encoding='utf-8'))
            if isinstance(d, list):   # допускаем и список записей со слотом внутри
                d = {r.get('slot'): r for r in d if r.get('slot')}
            _credits['data'] = d
        except Exception:
            _credits['data'] = {}
    return _credits['data']

def slot_file(slot):
    """путь к файлу слота или None. Имя берём из credits.json (file), иначе <slot>.jpg/.jpeg/.png."""
    if not slot:
        return None
    c = credits().get(slot) or {}
    cands = []
    if c.get('file'):
        cands.append(c['file'] if os.path.isabs(c['file']) else os.path.join(PHOTOS, os.path.basename(c['file'])))
    cands += [os.path.join(PHOTOS, slot + e) for e in ('.jpg', '.jpeg', '.png', '.webp')]
    for f in cands:
        if os.path.isfile(f):
            return f
    return None

USED_SLOTS = {}   # slot → экраны (для README/витрины)
def _img_uri(im, fmt='JPEG'):
    buf = io.BytesIO()
    if fmt == 'JPEG':
        im.convert('RGB').save(buf, 'JPEG', quality=86, optimize=True)
        return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()
    im.save(buf, 'PNG', optimize=True)
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()

def photo_image(f, x, y, w, h, fit='cover', focus=(.5, .5), bg='#1A1A1A', scale=2):
    """вставка снимка: cover — заполнить и обрезать по фокусу, contain — вписать целиком на нейтральный фон."""
    from PIL import Image
    im = Image.open(f); im.load()
    iw, ih = im.size
    W2, H2 = int(round(w * scale)), int(round(h * scale))
    if fit == 'cover':
        k_ = max(W2 / iw, H2 / ih)
        cw_, ch_ = W2 / k_, H2 / k_
        x0 = min(max(0, focus[0] * iw - cw_ / 2), iw - cw_); y0 = min(max(0, focus[1] * ih - ch_ / 2), ih - ch_)
        im2 = im.crop((int(x0), int(y0), int(x0 + cw_), int(y0 + ch_))).resize((W2, H2), Image.LANCZOS)
        return '<image x="%.2f" y="%.2f" width="%.2f" height="%.2f" preserveAspectRatio="none" href="%s"/>' % (x, y, w, h, _img_uri(im2))
    k_ = min(W2 / iw, H2 / ih)
    nw, nh = max(1, int(iw * k_)), max(1, int(ih * k_))
    im2 = im.resize((nw, nh), Image.LANCZOS)
    dw, dh = nw / scale, nh / scale
    return rect(x, y, w, h, bg) + '<image x="%.2f" y="%.2f" width="%.2f" height="%.2f" preserveAspectRatio="none" href="%s"/>' % (
        x + (w - dw) / 2, y + (h - dh) / 2, dw, dh, _img_uri(im2))

def photo_box(slot, x, y, w, h, fit='contain'):
    """прямоугольник, который реально займёт снимок слота (для contain — вписанный), иначе вся рамка.
    Нужен, чтобы координатная сетка и условные зоны ложились на само фото, а не на подложку."""
    f = slot_file(slot)
    if not f or fit != 'contain':
        return x, y, w, h
    from PIL import Image
    iw, ih = Image.open(f).size
    k_ = min(w / iw, h / ih)
    dw, dh = iw * k_, ih * k_
    return x + (w - dw) / 2, y + (h - dh) / 2, dw, dh

def cover_map(slot, w, h, focus=(.5, .5)):
    """для fit='cover': функция «доли снимка → доли рамки» (тот же расчёт кадрирования, что в photo_image)."""
    f = slot_file(slot)
    if not f:
        return lambda fx, fy: (fx, fy)
    from PIL import Image
    iw, ih = Image.open(f).size
    k_ = max(w / iw, h / ih)
    cw_, ch_ = w / k_, h / k_
    x0 = min(max(0, focus[0] * iw - cw_ / 2), iw - cw_); y0 = min(max(0, focus[1] * ih - ch_ / 2), ih - ch_)
    return lambda fx, fy: ((fx * iw - x0) / cw_, (fy * ih - y0) / ch_)

def cell_name(fx, fy, cols=12, rows=8):
    """координата клетки сетки A–L / 01–08 по долям кадра."""
    return '%s%02d' % (LET[min(cols - 1, int(fx * cols))], min(rows, int(fy * rows) + 1))

_pid = [0]
def photo(x, y, w, h, title='Материнская плата ATX, вид сверху', t=DT, note='ожидает загрузки · bank.zip (Commons)', label_pos='tl', big=False,
          slot=None, fit='cover', focus=(.5, .5), screen_id=None):
    """если в design/photos есть файл слота — реальный снимок; иначе серая штрихованная плашка-заглушка."""
    f = slot_file(slot)
    if slot:
        USED_SLOTS.setdefault(slot, set()).add(screen_id or '?')
    if f:
        bg = '#1A1A1A' if t['name'] == 'dark' else t['bg.sunken']
        return photo_image(f, x, y, w, h, fit, focus, bg)
    _pid[0] += 1; pid = 'hatch%d' % _pid[0]
    dark = t['name'] == 'dark'
    base = '#4C4D5A' if dark else '#D9DAE0'
    hl = '#565766' if dark else '#CDCED6'
    tc = '#B6B7BF' if dark else '#545565'
    out = ['<defs><pattern id="%s" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
           '<rect width="14" height="14" fill="%s"/><line x1="0" y1="0" x2="0" y2="14" stroke="%s" stroke-width="5"/></pattern></defs>' % (pid, base, hl)]
    out.append(rect(x, y, w, h, 'url(#%s)' % pid))
    lab = 'ФОТО · ' + title
    if slot and note and 'слот' not in note:
        note = 'слот %s · %s' % (slot, note)
    s1 = 12 if not big else 15
    if label_pos == 'tl':
        lw = max(tw(lab, s1, 'm', 700, .3), tw(note, s1 - 1, 'm', 400, .2)) + 20
        out.append(rect(x + 12, y + 12, lw, 44 if not big else 52, '#0D0D1E' if dark else '#FFFFFF', op=.82))
        out.append(mono(x + 22, y + 30, lab, s1, '#FFFFFF' if dark else INK, 700))
        out.append(mono(x + 22, y + 47 if not big else y + 52, note, s1 - 1, tc, 400, ls=.2))
    elif label_pos == 'center':
        out.append(mono(x + w / 2, y + h / 2 - 4, lab, s1, tc, 700, 'middle'))
        out.append(mono(x + w / 2, y + h / 2 + 14, note, s1 - 1, tc, 400, 'middle', .2))
    return ''.join(out)

def has_photo(slot):
    return slot_file(slot) is not None

def _src_short(u):
    u = (u or '').split('://')[-1]
    host = u.split('/')[0]
    names = {'commons.wikimedia.org': 'Wikimedia Commons', 'upload.wikimedia.org': 'Wikimedia Commons',
             'www.flickr.com': 'Flickr', 'flickr.com': 'Flickr'}
    return names.get(host, host or 'источник')

# Чистые подписи для макетов (правка ГЛАВНОГО): вместо сырого имени файла Commons — что на фото, по-русски.
# Автор, лицензия, источник — из credits.json (автор сокращён только до имени, под которым он публикуется).
CAPTION = {
    'board-atx': 'Материнская плата Asus ROG STRIX Z690-A GAMING WIFI',
    'die-skylake': 'Кристалл Intel Core i7-6700 (Skylake)',
    'stand-uart': 'Arduino Uno и датчик DHT11',
    'socket-am5': 'Сокет AMD AM5',
    'socket-lga1700': 'Сокет LGA1700 (Asus ROG STRIX Z690-A)',
    'cutout': 'Процессор Intel Core i7-12700K',
    'atlas-dimm': 'Модули памяти DDR4 Crucial Ballistix Sport',
    'atlas-m2': 'SSD M.2 Samsung 970 EVO Plus 250 ГБ',
    'atlas-rj45': 'Вилка RJ45 (8P8C) на кабеле',
    'atlas-multimeter': 'Цифровой мультиметр UNI-T UT33B',
    'atlas-arduino': 'Плата Arduino Uno',
    'atlas-backpanel': 'Задняя панель разъёмов Asus ROG STRIX Z690-A',
}
AUTHOR_SHORT = {'Fritzchens Fritz from Berlin': 'Fritzchens Fritz', 'Eric Gaba (Sting - fr:Sting)': 'Eric Gaba (Sting)'}

def credit_line(slot, who='Автор', lic='Лицензия', src='Источник', title=None):
    """«Название — Автор, Лицензия, Источник» из credits.json; без записи — заглушка."""
    c = credits().get(slot) if slot else None
    if c and slot_file(slot):
        ttl = CAPTION.get(slot) or (c.get('title') or title or slot).replace('File:', '')
        if ttl.lower().endswith(('.jpg', '.jpeg', '.png', '.tif', '.tiff', '.webp')):
            ttl = ttl.rsplit('.', 1)[0]
        au = c.get('author') or 'автор не указан'
        return ttl, AUTHOR_SHORT.get(au, au), c.get('license') or '—', _src_short(c.get('source_url'))
    return None

def credit(x, y, w, t=DT, who='Автор', lic='Лицензия', src='Источник', size=11, slot=None, title=None, fill=None, anchor='start'):
    c = fill or t['text.muted']
    cl = credit_line(slot, title=title)
    if cl:
        ttl, a, l, s_ = cl
        tail = ' — %s, %s, %s' % (a, l, s_)
        head = 'ФОТО · '
        room = w - tw(head + tail, size, 'm', 400, .2)
        while ttl and tw(ttl, size, 'm', 400, .2) > room:
            ttl = ttl[:-2].rstrip() + '…' if len(ttl) > 2 else ''
            if ttl.endswith('……'):
                ttl = ttl[:-1]
        if ttl.endswith('…') and len(ttl) < 16:   # огрызок названия не нужен — только автор, лицензия, источник
            ttl = ''
        s = head + ttl + tail if ttl else head + tail[3:]
        if tw(s, size, 'm', 400, .2) > w:   # очень длинный автор — сократить автора
            s = head + ttl + ' — ' + a[:24] + '…, ' + l + ', ' + s_
    else:
        s = 'ФОТО · %s · %s · %s' % (who, lic, src)
    return mono(x, y, s, size, c, 400, anchor, ls=.2)

# ---------------------------------------------------------------- мотив «320» (постеры 320-летия Петербурга), этап 3
# Огромные цифры плотного гротеска, наложенные и уходящие за край; ч/б вырезанная деталь поверх; два цвета.
# Только в «моментах» (обложка главы, итог аттестации, обложка проекта). Логотип в срыв не попадает.
def big_digits(items, fill, clip_box=None, f='g', w=900):
    """items: [(строка, x, y_базовая, кегль, межбукв.)]. Цифры одного цвета сливаются при наложении — как на референсе."""
    out = ''.join(text(x, y, s, size, f, w, fill, ls=ls) for s, x, y, size, ls in items)
    return clip(*clip_box, out) if clip_box else out

_cut = {}
# Вырезки для мотива «320» (этап 3, правка ГЛАВНОГО): деталь крупно, стоймя, ч/б.
# poly — контур детали в пикселях исходного снимка (фон не белый — порог не работает), иначе порог яркости thr.
# rot — поворот после вырезки (PIL, против часовой), чтобы высокий предмет вставал вертикально.
CUT_SPEC = {
    'cutout':     {'slot': 'cutout', 'thr': 232, 'rot': 0},
    'cpu-tilt':   {'slot': 'cutout', 'thr': 232, 'rot': 13},
    'dimm-up':    {'slot': 'atlas-dimm', 'rot': 90, 'lift': 60,      # нижний модуль DDR4 из пары, контактами вправо
                   'poly': [(37, 308), (604, 313), (607, 322), (609, 440), (343, 439), (342, 429), (327, 428), (326, 438), (35, 436), (36, 330)]},
    'm2-up':      {'slot': 'atlas-m2', 'thr': 238, 'rot': -90, 'lift': 78},   # SSD M.2 2280 стоймя, ключом M вниз
}

def cutout_png(spec='cutout', thr=None, feather=1.6, max_side=1600):
    """вырезка детали (PIL) → ч/б RGBA. По порогу: фон = светлая область, связанная с краем кадра
    (заливка от рамки, «дыры» внутри детали остаются), эрозия против светлой каймы, мягкий край.
    По контуру poly: маска-многоугольник. Затем поворот rot. Оттенки серого — декор обложек, не задание."""
    if spec in _cut:
        return _cut[spec]
    sp = dict(CUT_SPEC.get(spec, {'slot': spec, 'thr': 232, 'rot': 0}))
    slot = sp['slot']
    f = slot_file(slot)
    if not f:
        _cut[spec] = None; return None
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
    im = Image.open(f).convert('L')
    w, h = im.size
    if sp.get('poly'):
        a = Image.new('L', (w, h), 0)
        ImageDraw.Draw(a).polygon(sp['poly'], fill=255)
        a = a.filter(ImageFilter.GaussianBlur(.8))
    else:
        t_ = thr or sp.get('thr', 232)
        bgc = im.point(lambda v: 255 if v >= t_ else 0).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
        pad = Image.new('L', (w + 2, h + 2), 255); pad.paste(bgc, (1, 1))
        ImageDraw.floodfill(pad, (0, 0), 128)
        a = pad.crop((1, 1, w + 1, h + 1)).point(lambda v: 0 if v == 128 else 255)
        a = a.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(feather))
    bb = a.point(lambda v: 255 if v > 40 else 0).getbbox() or (0, 0, w, h)
    g_ = ImageOps.autocontrast(im, cutoff=1)
    if sp.get('lift'):   # поднять «чёрную точку»: тёмная плата не сливается с чернилами цифр (серая шкала сохраняется)
        lf = sp['lift']; g_ = g_.point(lambda v: int(lf + v * (255 - lf) / 255))
    rgba = Image.merge('RGBA', (g_, g_, g_, a)).crop(bb)
    if sp.get('rot'):
        rgba = rgba.rotate(sp['rot'], resample=Image.BICUBIC, expand=True)
        bb2 = rgba.getchannel('A').point(lambda v: 255 if v > 40 else 0).getbbox()
        rgba = rgba.crop(bb2)
    rgba.thumbnail((max_side, max_side), Image.LANCZOS)
    out = os.path.join(HERE, 'assets', 'cutout-%s.png' % spec)
    rgba.save(out)
    _cut[spec] = (out, rgba.size, slot)
    return _cut[spec]

def cutout_size(spec, h):
    """ширина вырезки при высоте h (для раскладки)."""
    c = cutout_png(spec)
    if not c:
        return h * .3
    iw, ih = c[1]
    return iw * h / ih

def cutout_at(x, y_bottom, h, spec, screen_id=None):
    """вырезка высотой h, нижний край на y_bottom, левый край x. Возвращает (svg, w)."""
    c = cutout_png(spec)
    from PIL import Image
    f, (iw, ih), slot = c
    USED_SLOTS.setdefault(slot, set()).add(screen_id or '?')
    dw = iw * h / ih
    im = Image.open(f)
    im2 = im.resize((max(1, int(dw * 2)), max(1, int(h * 2))), Image.LANCZOS) if dw * 2 < iw else im
    return '<image x="%.2f" y="%.2f" width="%.2f" height="%.2f" preserveAspectRatio="none" href="%s"/>' % (x, y_bottom - h, dw, h, _img_uri(im2, 'PNG')), dw

def cutout(x, y, w, h, slot='cutout', anchor='bottom', t=LT, label=True, kind='dimm', screen_id=None):
    """вырезанная ч/б деталь, вписанная в рамку w×h (по низу). Нет файла — силуэт-заглушка с подписью."""
    USED_SLOTS.setdefault(slot, set()).add(screen_id or '?')
    c = cutout_png(slot)
    if c:
        from PIL import Image
        f, (iw, ih), _s = c
        k_ = min(w / iw, h / ih)
        dw, dh = iw * k_, ih * k_
        dx = x + (w - dw) / 2
        dy = y + h - dh if anchor == 'bottom' else y + (h - dh) / 2
        im = Image.open(f)
        im2 = im.resize((max(1, int(dw * 2)), max(1, int(dh * 2))), Image.LANCZOS)
        return '<image x="%.2f" y="%.2f" width="%.2f" height="%.2f" preserveAspectRatio="none" href="%s"/>' % (dx, dy, dw, dh, _img_uri(im2, 'PNG'))
    # силуэт-заглушка: декоративная форма детали (графика дизайна, не задание), серые тона = будущее ч/б фото
    o = []
    G1, G2, G3 = '#3A3B45', '#6C6D7B', '#B6B7BF'
    if kind == 'dimm':     # модуль памяти стоймя, как шпиль на референсе
        mw = min(w * .34, h * .2); mx = x + (w - mw) / 2; my = y + h * .02; mh = h * .98
        notch = my + mh * .56
        d = ('M%.1f %.1f H%.1f V%.1f h-6 v14 h6 V%.1f H%.1f V%.1f h6 v-14 h-6 Z' % (mx, my, mx + mw, notch - 7, my + mh, mx, notch + 7))
        o.append(path(d, fill=G1))
        for i in range(8):
            o.append(rect(mx + mw * .18, my + mh * (.06 + i * .055 + (.05 if i > 3 else 0)), mw * .56, mh * .042, G2))
        o.append(rect(mx + mw * .82, my + mh * .02, mw * .1, mh * .96, G2, op=.5))
        o.append(path('M%.1f %.1f V%.1f' % (mx + mw * .93, my + mh * .04, my + mh * .96), G3, 1.2, dash='2 3'))
    else:                  # процессор/микросхема
        s = min(w, h) * .8; sx = x + (w - s) / 2; sy = y + h - s
        o.append(rect(sx, sy, s, s, G1))
        o.append(rect(sx + s * .22, sy + s * .22, s * .56, s * .56, G2))
        for i in range(12):
            for side in range(4):
                p = sx + s * (.08 + i * .075)
                if side == 0: o.append(rect(p, sy - 6, 4, 6, G3))
    if label:
        lab = 'ВЫРЕЗКА · ч/б фото детали'
        sub = 'слот %s · ожидает загрузки' % slot
        lw = max(tw(lab, 10.5, 'm', 700, .2), tw(sub, 9.5, 'm', 400, .2)) + 16
        lx = x + w - lw; ly = y + h - 40
        o.append(rect(lx, ly, lw, 38, '#FFFFFF', op=.9))
        o.append(mono(lx + 8, ly + 16, lab, 10.5, INK, 700, ls=.2))
        o.append(mono(lx + 8, ly + 30, sub, 9.5, '#545565', 400, ls=.2))
    return ''.join(o)

# ---------------------------------------------------------------- разметка на фото («сэндвич»)
def zone_rect(x, y, w, h, kind='zone', dashed=False, fill=False):
    col = {'zone': A['annot.zone'], 'correct': A['annot.correct'], 'wrong': A['annot.wrong'],
           'hint': A['annot.hint'], 'selected': A['annot.selected']}[kind]
    d = '6 4' if dashed else ('8 4' if kind == 'wrong' else None)
    out = ''
    if fill:
        out += rect(x, y, w, h, col, op=A['annot.fillOpacity'])
    out += rect(x, y, w, h, 'none', A['annot.halo'], 5, d, op=A['annot.haloOpacity'])
    out += rect(x, y, w, h, 'none', col, 3, d)
    out += rect(x, y, w, h, 'none', A['annot.inner'], 1, d, op=A['annot.innerOpacity'])
    return out

def zone_poly(pts, kind='zone', dashed=False, fill=False):
    col = {'zone': A['annot.zone'], 'correct': A['annot.correct'], 'wrong': A['annot.wrong'],
           'hint': A['annot.hint'], 'selected': A['annot.selected']}[kind]
    d = 'M' + ' L'.join('%.1f %.1f' % p for p in pts) + ' Z'
    da = '6 4' if dashed else None
    out = ''
    if fill:
        out += path(d, fill=col, op=A['annot.fillOpacity'])
    out += path(d, A['annot.halo'], 5, op=A['annot.haloOpacity'], dash=da)
    out += path(d, col, 3, dash=da)
    out += path(d, A['annot.inner'], 1, op=A['annot.innerOpacity'], dash=da)
    return out

def annot_label(x, y, s, kind=None, size=11, anchor='start'):
    """моно-метка на фото: тёмная плашка, белый текст, цветная полоса слева."""
    w = tw(s, size, 'm', 700, .3) + 16 + (4 if kind else 0)
    if anchor == 'end':
        x -= w
    out = rect(x, y, w, 20, A['annot.label.bg'])
    if kind:
        col = {'correct': A['annot.correct'], 'wrong': A['annot.wrong'], 'hint': A['annot.hint'], 'selected': A['annot.selected'], 'zone': '#FFFFFF'}[kind]
        out += rect(x, y, 4, 20, col)
    out += mono(x + 8 + (4 if kind else 0), y + 14, s, size, A['annot.label.fg'], 700)
    return out, w

def click_marker(x, y, n, kind='wrong'):
    """крест + номер клика."""
    col = {'wrong': A['annot.wrong'], 'correct': A['annot.correct'], 'mark': A['annot.selected'], 'neutral': '#FFFFFF'}[kind]
    out = ''
    for c, w in (('#000000', 6), (col, 3)):
        out += line(x - 8, y - 8, x + 8, y + 8, c, w) + line(x + 8, y - 8, x - 8, y + 8, c, w)
    out += rect(x + 9, y - 22, 18, 18, '#0D0D1E') + mono(x + 18, y - 9, str(n), 11, col, 700, 'middle', 0)
    return out

def dot_marker(x, y, n, kind='mark'):
    col = {'wrong': A['annot.wrong'], 'correct': A['annot.correct'], 'mark': A['annot.selected']}[kind]
    out = circle(x, y, 11, '#000000', op=.85) + circle(x, y, 9, col) + mono(x, y + 4, str(n), 11, INK, 700, 'middle', 0)
    return out

def dim_except(x, y, w, h, hx, hy, hw, hh, op=.55):
    """затемнение всего кадра, кроме зоны-подсказки (ступень 2 ТАКТ)."""
    d = 'M%.1f %.1f h%.1f v%.1f h%.1f Z M%.1f %.1f v%.1f h%.1f v%.1f Z' % (x, y, w, h, -w, hx, hy, hh, hw, -hh)
    return path(d, fill='#000000', op=op, extra='fill-rule="evenodd"')

# ---------------------------------------------------------------- маскот ТАКТ
def takt_glyph(x, y, w=40, h=20, c=SKY, sw=3):
    """меандр — тактовый сигнал: 2,5 периода."""
    p = w / 5.0
    d = 'M%.1f %.1f h%.1f V%.1f h%.1f V%.1f h%.1f V%.1f h%.1f V%.1f h%.1f V%.1f h%.1f' % (
        x, y + h, p * .5, y, p, y + h, p, y, p, y + h, p, y, p * .5)
    return path(d, c, sw, cap='square')

def takt_say(x, y, w, lines, t=DT, link=None, state='говорит', size=13, lh=20, pointer_dot=False):
    """реплика маскота: моно-плашка-терминал. lines — текст (переносится сам). → (svg, h)"""
    pad = 14
    body = []
    yy = y + pad + 30
    wrapped = wrap(lines, size, w - pad * 2 - 10, 'm', 400)
    for l in wrapped:
        body.append(mono(x + pad, yy, l, size, '#F4F5F8', 400, ls=0)); yy += lh
    h = (yy - y) - lh + 14
    if link:
        lw = wrap(link, size - 1, w - pad * 2 - 22, 'm', 700)
        yy += 6
        for i, l in enumerate(lw):
            if i == 0:
                body.append(icon('book', x + pad, yy - 13, 16, D['text.link'], 1.8))
            body.append(mono(x + pad + 22, yy, l, size - 1, D['text.link'], 700, ls=0))
            body.append(line(x + pad + 22, yy + 3, x + pad + 22 + tw(l, size - 1, 'm', 700), yy + 3, D['text.link'], 1))
            yy += lh
        h = (yy - y) - lh + 14
    out = [rect(x, y, w, h, '#0D0D1E')]
    if t['name'] == 'dark':
        out.append(rect(x + .5, y + .5, w - 1, h - 1, 'none', '#45465D', 1))
    out.append(rect(x, y, 4, h, MAG if pointer_dot else SKY))
    out.append(takt_glyph(x + pad, y + 12, 30, 12, SKY, 2.5))
    out.append(mono(x + pad + 40, y + 23, 'ТАКТ', 11, SKY, 700, ls=1))
    out.append(mono(x + w - pad, y + 23, state, 10, '#92939D', 400, 'end', .3))
    out += body
    return ''.join(out), h

def pointer(x1, y1, x2, y2, c=MAG, elbow=True):
    """выноска маскота как на чертеже: линия с точкой на объекте."""
    out = ''
    if elbow:
        d = 'M%.1f %.1f H%.1f L%.1f %.1f' % (x1, y1, x1 + (x2 - x1) * .35, x2, y2)
    else:
        d = 'M%.1f %.1f L%.1f %.1f' % (x1, y1, x2, y2)
    out += path(d, '#000000', 5, op=.7) + path(d, c, 2.5)
    out += circle(x2, y2, 6, '#000000', op=.8) + circle(x2, y2, 4.5, c) + circle(x1, y1, 3, c)
    return out

# ---------------------------------------------------------------- штамп / плакат
def stamp(x, y, s, color, size=22, rot=-4, sub=None):
    w = tw(s, size, 'e', 700, size * .06) + 28
    h = size + 22 + (16 if sub else 0)
    inner = rect(0, 0, w, h, 'none', color, 3) + rect(5, 5, w - 10, h - 10, 'none', color, 1)
    inner += text(14, 11 + size * .9, s, size, 'e', 700, color, ls=size * .06)
    if sub:
        inner += mono(14, 11 + size * .9 + 17, sub, 10, color, 500, ls=.4)
    return g(inner, 'translate(%.1f %.1f) rotate(%s %.1f %.1f)' % (x, y, rot, w / 2, h / 2)), w, h

_cid = [0]
def clip(x, y, w, h, content):
    _cid[0] += 1; cid = 'clip%d' % _cid[0]
    return '<defs><clipPath id="%s"><rect x="%.2f" y="%.2f" width="%.2f" height="%.2f"/></clipPath></defs><g clip-path="url(#%s)">%s</g>' % (cid, x, y, w, h, cid, content)

def ticker(y, s, t=LT, h=32, size=13, bg=None, fg=None, x0=0, W=1366, offset=0, f='e', w=700, ls=1.5, sep='   ·   '):
    """бегущая строка-паттерн (статичный кадр); рядом всегда кнопка «Пауза» (WCAG 2.2.2)."""
    bg = bg or t['bg.inverse']; fg = fg or t['text.inverse']
    unit = s + sep
    uw = tw(unit, size, f, w, ls) + ls
    row = []
    x = x0 - offset
    while x < x0 + W:
        row.append(text(x, y + h / 2 + size * .36, unit, size, f, w, fg, ls=ls)); x += uw
    return rect(x0, y, W, h, bg) + clip(x0, y, W, h, ''.join(row))

def pause_btn(x, y, t=LT, bg=None, fg=None):
    bg = bg or t['bg.inverse']; fg = fg or t['text.inverse']
    lab = 'ПАУЗА'
    w = tw(lab, 10, 'e', 700, .8) + 36
    return rect(x - w, y, w, 24, bg) + rect(x - w + .5, y + .5, w - 1, 23, 'none', fg, 1) + icon('pause', x - w + 8, y + 5, 14, fg, 2) + text(x - w + 26, y + 16, lab, 10, 'e', 700, fg, ls=.8)

# ---------------------------------------------------------------- поле ввода
def field(x, y, w, label, value='', t=LT, placeholder='', h=48, state='default', right=None, hint=None, mono_value=False):
    out = [text(x, y, label, 13, 'g', 600, t['text.primary'])]
    fy = y + 10
    bd = {'default': t['border.control'], 'focus': t['focus.ring'], 'error': t['error.fg']}[state]
    out.append(rect(x, fy, w, h, t['surface.default']))
    out.append(rect(x + (1 if state == 'default' else 1), fy + 1, w - 2, h - 2, 'none', bd, 1 if state == 'default' else 2))
    if state == 'focus':
        out.append(rect(x - 3, fy - 3, w + 6, h + 6, 'none', t['focus.ring'], 1.5, op=.35))
    if value:
        out.append(text(x + 14, fy + h / 2 + 6, value, 16, 'm' if mono_value else 'g', 500 if mono_value else 400, t['text.primary']))
        if state == 'focus':
            cxp = x + 14 + tw(value, 16, 'm' if mono_value else 'g', 500 if mono_value else 400) + 2
            out.append(rect(cxp, fy + 13, 2, h - 26, t['text.primary']))
    elif placeholder:
        out.append(text(x + 14, fy + h / 2 + 6, placeholder, 16, 'g', 400, t['text.muted']))
    if right:
        out.append(right)
    if hint:
        out.append(text(x, fy + h + 18, hint, 12, 'g', 400, t['error.fg'] if state == 'error' else t['text.secondary']))
    return ''.join(out)

# ---------------------------------------------------------------- документ и рендер
def doc(w, h, body, bg=WHITE):
    return ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            'width="%d" height="%d" viewBox="0 0 %d %d">%s%s</svg>' % (w, h, w, h, rect(0, 0, w, h, bg), body))

def render(name, svg, w, h, outdir=None):
    import cairosvg
    outdir = outdir or os.path.join(HERE, 'png')
    os.makedirs(os.path.join(outdir, '1x'), exist_ok=True)
    os.makedirs(os.path.join(HERE, 'svg'), exist_ok=True)
    open(os.path.join(HERE, 'svg', name + '.svg'), 'w', encoding='utf-8').write(svg)
    cairosvg.svg2png(bytestring=svg.encode('utf-8'), write_to=os.path.join(outdir, name + '.png'), output_width=w * 2, output_height=h * 2)
    # @1x — уменьшение готового @2x (не повторный рендер: у cairo при 1x хинтинг сдвигает ширину мелкого текста)
    from PIL import Image
    Image.open(os.path.join(outdir, name + '.png')).convert('RGB').resize((w, h), Image.LANCZOS).save(os.path.join(outdir, '1x', name + '.png'), optimize=True)
    return os.path.join(outdir, name + '.png')

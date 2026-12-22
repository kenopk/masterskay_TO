# -*- coding: utf-8 -*-
"""build.py — генератор макетов «Мастерская КСиК», этапы 2–3 (этап 3: логотип, мотив «320», фото-слоты, экраны 03a, 17–19).
Запуск:  python3 tools/fonts_prep.py   (один раз: копии шрифтов с уникальными именами в ~/.fonts/mk)
         python3 build.py              (все экраны)  |  python3 build.py 01 04  (выборочно)
Выход:   png/NN-name.png (@2x), png/1x/NN-name.png (@1x), svg/NN-name.svg
Тексты заданий — research/metodist/mockup-texts.md; данные кабинета — research/programmer/teacher-data-spec.md.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import *

W, H = 1366, 768
SCREENS = {}
def screen(key, name, w=W, h=H):
    def deco(fn):
        SCREENS[key] = (name, fn, w, h)
        return fn
    return deco


# =====================================================================================
# 01 ВХОД — момент C (плакат) + форма портала колледжа
# =====================================================================================
@screen('01', '01-login')
def s01():
    t = LT
    o = []
    PX = cx(7) - GUT / 2          # граница плаката
    o.append(rect(0, 0, PX, H, SKY))
    # координатная рамка на плакате
    o.append(coord_frame(M, 40, PX - M - 24, H - 120, 7, 1, t, INK, 10, top=True, left=False))
    o.append(line(M, 40, PX - 24, 40, INK, 1))
    # верх плаката
    o.append(eyebrow(M, 84, 'Отделение информационных технологий', INK, t, 12))
    o.append(mono(PX - 24, 84, '09.02.01 · ПМ.03', 12, INK, 500, 'end'))
    o.append(text(M - 4, 186, 'Мастерская', 92, 'g', 900, INK, ls=-3.5))
    o.append(text(M - 4, 270, 'КСиК', 92, 'g', 900, INK, ls=-3.5))
    s, n, yb = para(M, 322, 'Сервисный центр ОИТ. Принимай наряды, ищи детали на реальных платах, закрывай их на 100 % и получай допуск к следующей главе.', 18, span(5) - 10, 27, 'g', 500, INK)
    o.append(s)
    # три факта швейцарской колонкой
    facts = [('01', 'Наряды', 'Заявки клиентов по 5–8 заданий. Наряд закрывается на 100 %.'),
             ('02', 'Реальные платы', 'Только настоящие фото с автором и лицензией.'),
             ('03', 'Допуск', 'Аттестация главы на паре. Допуск от 80 %.')]
    fx = M
    for num, h1, tx in facts:
        o.append(line(fx, 420, fx + span(2) - 8, 420, INK, 2))
        o.append(mono(fx, 442, num, 12, INK, 700))
        o.append(text(fx, 472, h1, 20, 'g', 800, INK, ls=-.3))
        s, n, yb = para(fx, 498, tx, 14, span(2) - 16, 20, 'g', 500, INK)
        o.append(s); fx += span(2) + GUT
    # срыв сетки: гигантские контурные цифры, обрезаны краем плаката и низом окна
    big = '09.02.01'
    o.append(clip(0, 0, PX, H, text(M - 10, H + 52, big, 230, 'g', 900, 'none', ls=-9,
                                     extra='stroke="%s" stroke-width="2"' % INK)))
    # бегущая строка + пауза
    o.append(ticker(H - 160, 'КОМПЬЮТЕРНЫЕ СИСТЕМЫ И КОМПЛЕКСЫ   ·   09.02.01   ·   ДИАГНОСТИКА   ·   РЕМОНТ   ·   ОБСЛУЖИВАНИЕ', t, 36, 13, INK, WHITE, 0, PX, 40))
    o.append(pause_btn(PX - 30, H - 154, t, INK, WHITE))
    # ---- правая колонка: форма
    FX = cx(8); FW = span(4)
    o.append(rect(PX, 0, W - PX, 4, SKY))
    # логотип h=48 → охранное поле u≈20 (до линии 124 — 32 px)
    s_, lw_ = logo_lockup(FX, 46, 48, t, caption=('Отделение информационных', 'технологий · 09.02.01'), csize=13)
    o.append(s_)
    o.append(line(FX, 124, FX + FW, 124, t['border.default']))
    o.append(eyebrow(FX, 166, 'Вход в мастерскую', t['text.secondary'], t))
    o.append(text(FX - 2, 214, 'Вход', 44, 'g', 800, INK, ls=-1.2))
    s, n, yb = para(FX, 246, 'Логин и пароль выдаёт преподаватель на первой паре.', 15, FW, 22, 'g', 400, t['text.secondary'])
    o.append(s)
    o.append(field(FX, 296, FW, 'Логин', 'smirnov.ka.53', t, state='focus', mono_value=True))
    eye = icon('eye', FX + FW - 116, 396 + 14, 20, t['text.primary'], 1.8) + text(FX + FW - 90, 396 + 30, 'Показать', 14, 'g', 600, t['text.link'])
    o.append(field(FX, 386, FW, 'Пароль', '', t, placeholder='Пароль с листка или свой', right=eye))
    s, bw = btn(FX, 474, 'Войти', 'primary', t, w=FW, h=52, arrow=True, size=14)
    o.append(s)
    s, n, yb = para(FX, 560, 'Забыли пароль? Обратитесь к преподавателю: он сбросит его в кабинете и выдаст новый.', 14, FW, 21, 'g', 400, t['text.secondary'])
    o.append(s)
    s, n, yb2 = para(FX, yb + 28, 'Первый вход: система попросит сменить пароль с листка на свой.', 14, FW, 21, 'g', 400, t['text.secondary'])
    o.append(s)
    # доступность
    ay = H - 98
    o.append(line(FX, ay, FX + FW, ay, t['border.subtle']))
    x = FX
    for lab, ic in (('Крупный текст', 'text'), ('Анимация: вкл', 'motion'), ('Тема: светлая', 'eye')):
        s, bw = btn(x, ay + 12, lab, 'ghost', t, h=32, icon_name=ic, size=10.5, pad=0)
        o.append(s); x += bw + 22
    o.append(mono(FX, H - 30, 'Мастерская КСиК · макет v0.3 · 22.12.2026', 10, t['text.muted'], 400, ls=.2))
    return doc(W, H, ''.join(o))



# =====================================================================================
# общие куски экрана студента
# =====================================================================================
def rank_block(x, y, w, t=LT, rank=3, compact=False):
    """разряд: лестница из 7 ступеней (игровая аналогия, не квалификация)."""
    steps = ['Стажёр', '2', '3', '4', '5', '6', 'Мастер']
    o = [eyebrow(x, y, 'Разряд', t['text.secondary'], t)]
    o.append(text(x - 2, y + 58, str(rank), 64, 'g', 900, t['text.primary'], ls=-2))
    o.append(text(x + 46, y + 36, 'разряд', 18, 'g', 700, t['text.primary']))
    o.append(text(x + 46, y + 56, 'до 4-го: 2 наряда', 13, 'g', 400, t['text.secondary']))
    sw = (w - 6 * 4) / 7
    for i, st in enumerate(steps):
        sx = x + i * (sw + 4)
        hh = 8 + i * 3
        if i < rank:
            o.append(rect(sx, y + 96 - hh, sw, hh, t['text.primary']))
        elif i == rank:
            o.append(rect(sx, y + 96 - hh, sw, hh, t['accent.fill']) + rect(sx + .5, y + 96 - hh + .5, sw - 1, hh - 1, 'none', INK, 1))
        else:
            o.append(rect(sx + .5, y + 96 - hh + .5, sw - 1, hh - 1, 'none', t['border.control'], 1))
        o.append(mono(sx + sw / 2, y + 112, st if len(st) < 3 else st[:3] + '.', 9.5, t['text.secondary'], 500, 'middle', 0))
    o.append(text(x, y + 132, 'Игровая аналогия, не квалификация.', 11, 'g', 400, t['text.muted']))
    return ''.join(o)

def door(x, y, horiz, size, floor, t=LT, flip=False):
    """проём в стене + дуга открывания двери (архитектурный план)."""
    o = []
    if horiz:
        o.append(rect(x, y - 3, size, 6, floor))
        sgn = -1 if flip else 1
        o.append(path('M%.1f %.1f L%.1f %.1f A%.1f %.1f 0 0 %d %.1f %.1f' % (x, y, x, y + sgn * size, size, size, 0 if flip else 1, x + size, y) , t['text.primary'], 1))
    else:
        o.append(rect(x - 3, y, 6, size, floor))
        o.append(path('M%.1f %.1f L%.1f %.1f A%.1f %.1f 0 0 0 %.1f %.1f' % (x, y, x + size, y, size, size, x, y + size), t['text.primary'], 1))
    return ''.join(o)

def hatch_def(pid, base, linec, gap=10, wdt=1.2):
    return ('<defs><pattern id="%s" width="%d" height="%d" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            '<rect width="%d" height="%d" fill="%s"/><line x1="0" y1="0" x2="0" y2="%d" stroke="%s" stroke-width="%s"/></pattern></defs>') % (
            pid, gap, gap, gap, gap, base, gap, linec, wdt)


# =====================================================================================
# 02 КАРТА «Сервисного центра ОИТ» — архитектурный план на сетке A–L / 01–06
# =====================================================================================
@screen('02', '02-map')
def s02():
    t = LT
    o = [header(t, 'План')]
    # ---- левая колонка
    LX, LW = M, span(3)
    o.append(eyebrow(LX, 100, 'Стажёр сервисного центра', t['text.secondary'], t))
    o.append(text(LX, 130, 'Смирнов К.', 26, 'g', 800, INK, ls=-.5))
    o.append(mono(LX, 152, 'группа 53-55 · вариант 047', 12, t['text.secondary'], 400))
    o.append(line(LX, 172, LX + LW, 172, t['border.default']))
    o.append(rank_block(LX, 200, LW, t))
    o.append(line(LX, 352, LX + LW, 352, t['border.default']))
    # что дальше
    o.append(eyebrow(LX, 382, 'Что дальше', t['text.secondary'], t))
    o.append(rect(LX, 394, LW, 140, t['bg.sunken']))
    o.append(rect(LX, 394, 4, 140, SKY))
    o.append(mono(LX + 20, 420, 'U1 · НАРЯД 1.3 · ЗАДАНИЕ 5 ИЗ 8', 11, t['text.secondary'], 500))
    o.append(text(LX + 20, 448, 'Плата: что куда', 21, 'g', 800, INK, ls=-.3))
    o.append(text(LX + 20, 470, 'Клиент: компьютерный класс 214', 13, 'g', 400, t['text.secondary']))
    s, bw = btn(LX + 20, 482, 'Продолжить', 'primary', t, w=LW - 40, arrow=True)
    o.append(s)
    # легенда
    o.append(eyebrow(LX, 572, 'Обозначения', t['text.secondary'], t))
    leg = [('work', 'Глава в работе'), ('locked', 'Закрыта: нужен допуск'), ('admit', 'Допуск получен'), ('soon', 'Скоро: ведёт другой')]
    ly = 586
    for i, (st, lab) in enumerate(leg):
        bx = LX + (i % 2) * (LW / 2 + 4); by = ly + (i // 2) * 52
        sb, bw = status_badge(bx, by, st, t)
        o.append(sb)
        o.append(text(bx, by + 40, lab, 11.5, 'g', 400, t['text.secondary']))
    # ---- план
    PX0 = cx(3); PW = span(9)
    o.append(eyebrow(PX0, 100, 'План здания · главы курса', t['text.secondary'], t))
    o.append(text(PX0 - 2, 136, 'Сервисный центр ОИТ', 32, 'g', 800, INK, ls=-.8))
    o.append(mono(PX0 + PW, 136, 'ваши главы 1–3 · главы 4–11 скоро', 12, t['text.secondary'], 400, 'end'))
    X0, Y0 = PX0 + 26, 186
    GW, GH = (PW - 26) / 12.0, (H - 40 - Y0) / 6.0
    o.append(coord_frame(X0, Y0, GW * 12, GH * 6, 12, 6, t))
    # тонкая сетка
    for i in range(13):
        o.append(line(X0 + GW * i, Y0, X0 + GW * i, Y0 + GH * 6, t['border.subtle'], 1))
    for j in range(7):
        o.append(line(X0, Y0 + GH * j, X0 + GW * 12, Y0 + GH * j, t['border.subtle'], 1))
    o.append(hatch_def('lockH', t['state.locked.bg'], t['border.default'], 9, 1.2))
    def R(c, r, cw, rh):
        return X0 + GW * c, Y0 + GH * r, GW * cw, GH * rh
    floor = WHITE
    rooms = []
    # U1 — в работе
    x, y, w, h = R(0, 0, 4, 3)
    o.append(rect(x, y, w, h, SKY))
    o.append(mono(x + 16, y + 26, 'U1 · ГЛАВА 1', 12, INK, 700))
    o.append(mono(x + w - 16, y + 26, 'A01', 11, INK, 500, 'end'))
    s_, n, yb = para(x + 16, y + 58, 'Архитектура и устройство КС', 22, w - 32, 25, 'g', 800, INK, -.3)
    o.append(s_)
    o.append(text(x + 16, yb + 24, 'Лаборатория схемотехники', 13, 'g', 500, INK))
    o.append(text(x + 14, y + h - 64, '25 %', 54, 'g', 900, INK, ls=-2))
    o.append(text(x + 150, y + h - 84, '2 из 8 нарядов', 13, 'g', 600, INK))
    o.append(text(x + 150, y + h - 66, 'закрыто на 100 %', 13, 'g', 400, INK))
    o.append(progress(x + 16, y + h - 46, w - 32, 0, t, 8, ['ok', 'ok', 'now', 'todo', 'todo', 'todo', 'todo', 'todo'], poster=True))
    o.append(mono(x + 16, y + h - 18, 'аттестация: после 8 из 8 · допуск от 80 %', 10.5, INK, 500, ls=.1))
    rooms.append((x, y, w, h, 3))
    # U2 — закрыта (серая штриховка + замок)
    x, y, w, h = R(4, 0, 4, 3)
    o.append(rect(x, y, w, h, 'url(#lockH)'))
    o.append(mono(x + 16, y + 26, 'U2 · ГЛАВА 2', 12, t['text.secondary'], 700))
    o.append(mono(x + w - 16, y + 26, 'E01', 11, t['text.muted'], 500, 'end'))
    s_, n, yb = para(x + 16, y + 58, 'Подбор, сборка и первичное обслуживание', 22, w - 32, 25, 'g', 800, INK, -.3)
    o.append(s_)
    o.append(text(x + 16, yb + 24, 'Участок сборки · 15 участков', 13, 'g', 500, t['text.secondary']))
    sb, bw = status_badge(x + 16, y + h - 74, 'locked', t, 'ЗАКРЫТО')
    o.append(sb)
    s_, n, yb = para(x + 16, y + h - 30, 'Откроется после допуска по главе 1.', 13, w - 32, 18, 'g', 400, t['text.secondary'])
    o.append(s_)
    rooms.append((x, y, w, h, 3))
    # U3 — закрыта
    x, y, w, h = R(8, 0, 4, 2)
    o.append(rect(x, y, w, h, 'url(#lockH)'))
    o.append(mono(x + 16, y + 26, 'U3 · ГЛАВА 3', 12, t['text.secondary'], 700))
    o.append(mono(x + w - 16, y + 26, 'I01', 11, t['text.muted'], 500, 'end'))
    o.append(text(x + 16, y + 58, 'Серверы, сети, ЦОД', 22, 'g', 800, INK, ls=-.3))
    o.append(text(x + 16, y + 82, 'Серверная · 9 участков', 13, 'g', 500, t['text.secondary']))
    sb, bw = status_badge(x + 16, y + h - 44, 'locked', t, 'ЗАКРЫТО')
    o.append(sb)
    o.append(text(x + 26 + bw, y + h - 27, 'после допуска по главе 2', 12, 'g', 400, t['text.secondary']))
    rooms.append((x, y, w, h, 2))
    # будущие главы
    fut = [(4, 'Аппаратная диагностика', R(8, 2, 2, 1)), (5, 'Монтаж, пайка и ремонт', R(10, 2, 2, 1)),
           (6, 'Программная диагностика и восстановление ОС', R(0, 4, 2, 2)), (7, 'Сети, виртуализация, мониторинг', R(2, 4, 2, 2)),
           (8, 'ЕСКД/ЕСПД, эксплуатационная документация', R(4, 4, 2, 2)), (9, '3D-моделирование, Falstad, EasyEDA', R(6, 4, 2, 2)),
           (10, 'Робоплатформы, полигон, дроны', R(8, 4, 2, 2)), (11, 'Итоговый проект и защита', R(10, 4, 2, 2))]
    for num, nm, (x, y, w, h) in fut:
        # «скоро»: белый фон + точечный пунктир + часы + чёрный ярлык (state.soon.*)
        o.append(rect(x, y, w, h, t['state.soon.bg']))
        o.append(rect(x + 6, y + 6, w - 12, h - 12, 'none', t['state.soon.border'], 1, '2 4'))
        o.append(mono(x + 12, y + 24, 'U%d' % num, 10.5, t['state.soon.fg'], 700))
        tg, tgw = chip(x + 40, y + 11, 'СКОРО', t['state.soon.tag.fg'], t['state.soon.tag.bg'], None, 9.5, 18, 'e', 700, 6, ls=.8)
        o.append(tg)
        o.append(icon('clock', x + w - 30, y + 12, 16, t['state.soon.fg'], 1.6))
        small = h < GH * 1.5
        s_, n, yb = para(x + 12, y + (44 if small else 50), nm, 12.5 if small else 14, w - 24, 16 if small else 18, 'g', 700, t['state.soon.fg'], maxlines=2 if small else 4)
        o.append(s_)
        rooms.append((x, y, w, h, 0))
    # стены
    for (x, y, w, h, _) in rooms:
        o.append(rect(x, y, w, h, 'none', INK, 3))
    # коридор
    cx0, cy0, cw0, ch0 = R(0, 3, 12, 1)
    o.append(mono(cx0 + cw0 / 2, cy0 + ch0 / 2 + 4, 'КОРИДОР  ·  ГЛАВЫ 4–11 ВЕДЁТ ДРУГОЙ ПРЕПОДАВАТЕЛЬ', 11, t['text.muted'], 500, 'middle', 0))
    # двери: из комнат в коридор
    for c in (2.6, 6.6, 8.6, 10.6):
        o.append(door(R(c, 3, 0, 0)[0], cy0, True, 24, SKY if c < 4 else WHITE, t, False))
    for c in (1.2, 3.2, 5.2, 7.2, 9.2, 11.2):
        o.append(door(R(c, 4, 0, 0)[0], cy0 + ch0, True, 22, WHITE, t, True))
    # вход
    ex, ey = X0, cy0 + ch0 / 2
    o.append(path('M%.1f %.1f h20 M%.1f %.1f l6 6 l-6 6' % (ex - 2, ey, ex + 10, ey - 6), INK, 2))
    o.append(eyebrow(ex + 28, ey + 4, 'Вход', INK, t, 11))
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 03 ГЛАВА 1 — обложка главы + наряды-заявки (карточки-«штампы»)
# =====================================================================================
NARYADY = [
    ('1.1', 'Что на кристалле', 'Музей вычислительной техники колледжа', '«Готовим стенд со снимками кристаллов. Подпишите все зоны на трёх снимках: процессор, видеочип, микроконтроллер.»', 'Т03 · Т10 · Т04', 7, 'closed', 'О'),
    ('1.2', 'Нет связи', 'Лаборатория экологии', '«Метеостанция на Arduino Uno молчит. Модуль CO2 светится, но по UART не приходит ни байта.»', 'Т08 · Т06 · Т05', 8, 'closed', 'Р'),
    ('1.3', 'Плата: что куда', 'Компьютерный класс 214', '«Пришли новые материнские платы. Перед сборкой отметьте разъёмы и слоты, чтобы сборщики не перепутали.»', 'Т01 · Т02 · Т11', 8, 'work', 'Б'),
    ('1.4', 'Шина молчит', 'Учебная теплица', '«Три датчика на шине RS-485. Третий не отвечает на запросы Modbus.»', 'Т05 · Т06 · Т08', 6, 'not', 'О'),
    ('1.5', 'Проверка CAN', 'Стенд «Автомобильная электроника»', '«На стенде пропадают сообщения CAN. Проверьте шину мультиметром, питание отключено.»', 'Т07 · Т06', 6, 'not', 'О'),
    ('1.6', 'Развязка входа', 'Проект «Умный щиток»', '«Нужно развязать вход контроллера через оптопару. Подберите резистор и соберите узел.»', 'Т17 · Т04 · Т01', 6, 'not', 'О'),
    ('1.7', 'Сеть без интернета', 'Лаборатория робототехники', '«Два контроллера на одном коммутаторе не видят друг друга. Интернета в лаборатории нет.»', 'Т13 · Т17 · Т08', 7, 'soon', 'Р'),
    ('1.8', 'Связь за 2 км', 'Агроучасток колледжа', '«Датчик влажности стоит в поле в 2 км от здания. Выберите связь и порядок подключения.»', 'Т09 · Т10 · Т12', 6, 'soon', 'О'),
]

def naryad_card(x, y, w, h, n, t=LT):
    num, title, client, req, types, cnt, st, lvl = n
    o = []
    soon = st == 'soon'
    if soon:
        o.append(rect(x, y, w, h, t['state.soon.bg']))
    else:
        o.append(rect(x, y, w, h, t['surface.default']))
    strip = {'closed': t['state.passed.border'], 'work': SKY, 'not': t['border.control'], 'soon': t['border.default']}[st]
    o.append(rect(x + .5, y + .5, w - 1, h - 1, 'none', t['border.strong'] if st == 'work' else (t['state.soon.border'] if soon else t['border.default']), 2 if st == 'work' else 1, '2 4' if soon else None))
    o.append(rect(x, y, w, 4, strip))
    p = 16
    sec = t['text.secondary']
    o.append(mono(x + p, y + 26, 'НАРЯД ' + num, 12, t['text.primary'] if not soon else sec, 700))
    lv, lw = level(x + w - p - 30, y + 12, '[%s]' % lvl, t)
    o.append(lv)
    o.append(mono(x + w - p - 38, y + 27, types, 10.5, sec, 500, 'end', .1))
    o.append(text(x + p, y + 56, title, 21, 'g', 800, t['text.primary'] if not soon else sec, ls=-.4))
    o.append(text(x + p, y + 76, client, 12.5, 'g', 600, sec))
    s_, nl, yb = para(x + p, y + 98, req, 12.5, w - 2 * p, 17, 'g', 400, t['text.primary'] if not soon else sec, maxlines=3)
    o.append(s_)
    # ячейки штампа
    cy_ = y + h - 74
    cells = [('ЗАДАНИЙ', str(cnt)), ('ПК', '3.1'), ('ВАРИАНТ', '047' if not soon else '—')]
    cw_ = (w - 2 * p) / 3
    o.append(line(x + p, cy_, x + w - p, cy_, t['border.default']))
    for i, (k, v) in enumerate(cells):
        xx = x + p + i * cw_
        if i:
            o.append(line(xx, cy_, xx, cy_ + 30, t['border.default']))
        o.append(mono(xx + (8 if i else 0), cy_ + 12, k, 8.5, t['text.muted'], 500, ls=.4))
        o.append(mono(xx + (8 if i else 0), cy_ + 26, v, 12, t['text.primary'] if not soon else sec, 700))
    o.append(line(x + p, cy_ + 30, x + w - p, cy_ + 30, t['border.default']))
    by = y + h - 34
    if st == 'closed':
        sb, bw = status_badge(x + p, by, 'closed', t)
        o.append(sb)
        o.append(mono(x + w - p, by + 16, '100 % · с первой 86 %', 10.5, sec, 500, 'end', .1))
    elif st == 'work':
        segs = ['ok', 'ok', 'ok', 'ok', 'ret', 'now', 'todo', 'todo']
        o.append(progress(x + p, by + 2, w - 2 * p, 0, t, 6, segs))
        o.append(mono(x + p, by + 24, 'верно 4 из 8 · вернётся: 1', 11, t['text.primary'], 700))
        o.append(mono(x + w - p, by + 24, 'В РАБОТЕ', 10.5, t['text.primary'], 700, 'end', .6))
    elif st == 'not':
        sb, bw = status_badge(x + p, by, 'not', t)
        o.append(sb)
        o.append(mono(x + w - p, by + 16, '0 из %d' % cnt, 10.5, sec, 500, 'end', .1))
    else:
        sb, bw = status_badge(x + p, by, 'soon', t)
        o.append(sb)
        o.append(text(x + w - p, by + 16, 'наряд готовится', 11.5, 'g', 400, sec, 'end'))
    return ''.join(o)

@screen('03', '03-chapter-1')
def s03():
    t = LT
    o = [header(t, 'План')]
    # обложка главы (момент, приглушённый): голубое поле, гигантский обрезанный номер
    BY, BH = 60, 168
    o.append(rect(0, BY, W, BH, SKY))
    o.append(clip(0, BY, W, BH, text(cx(6) + 72, BY + BH + 66, '01', 300, 'g', 900, 'none', ls=-14, extra='stroke="%s" stroke-width="2"' % INK)))
    o.append(mono(M, BY + 30, '← ПЛАН  ·  U1 · ГЛАВА 1 · ЛАБОРАТОРИЯ СХЕМОТЕХНИКИ', 11.5, INK, 700))
    o.append(text(M - 3, BY + 88, 'Архитектура и устройство КС', 48, 'g', 900, INK, ls=-1.8))
    o.append(mono(M, BY + 122, 'ПК 3.1 · 8 нарядов · аттестация 20 заданий · допуск от 80 %', 12, INK, 500))
    o.append(progress(M, BY + 140, span(7), 0, t, 6, ['ok', 'ok', 'now'] + ['todo'] * 5, poster=True))
    # справа: прогресс главы + аттестация
    RX = cx(9)
    o.append(rect(RX, BY + 22, span(3), BH - 44, WHITE))
    o.append(eyebrow(RX + 16, BY + 46, 'Аттестация главы', t['text.secondary'], t))
    o.append(text(RX + 16, BY + 72, 'Откроется после 8 из 8', 15, 'g', 700, INK))
    o.append(text(RX + 16, BY + 92, 'Запуск на паре по коду преподавателя.', 12.5, 'g', 400, t['text.secondary']))
    s_, bw = btn(RX + 16, BY + 102, 'Аттестация закрыта', 'disabled', t, w=span(3) - 32, h=36, icon_name='lock', size=11.5)
    o.append(s_)
    # список нарядов
    o.append(eyebrow(M, 262, 'Наряды главы · заявки клиентов', t['text.secondary'], t))
    o.append(text(cx(5), 262, 'Наряд закрывается на 100 %. Ошибка не страшна: задание вернётся в другом варианте.', 13, 'g', 400, t['text.secondary']))
    o.append(mono(W - M, 262, '2 из 8 закрыто · 25 %', 12, INK, 700, 'end'))
    CY, CH = 278, 220
    for i, n in enumerate(NARYADY):
        r, c = divmod(i, 4)
        o.append(naryad_card(cx(c * 3), CY + r * (CH + 14), span(3), CH, n, t))
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# каркас задания (S06): полоса задания, панель, инструменты фото
# =====================================================================================
# =====================================================================================
# 03a ОБЛОЖКА ГЛАВЫ — мотив постеров 320-летия Петербурга (этап 3, «чуть-чуть»):
# огромные цифры одного цвета внахлёст и за край, жирный гротеск капсом, ч/б вырезка поверх, два цвета.
# =====================================================================================
DIG_TOP = 0.73   # высота цифры Golos 900 в долях кегля (от базовой линии)

def poster_flag(x, y, lines, k=INK, size=12):
    """подпись внизу слева, как «320 лет со дня основания» на референсе: вертикальная планка + капс."""
    o = [rect(x, y, 4, len(lines) * (size + 5) - 2, k)]
    for i, l in enumerate(lines):
        o.append(text(x + 14, y + size + i * (size + 5) - 2, l, size, 'e', 700, k, ls=size * .06))
    return ''.join(o)

def poster_weave(back, cut_svg, front, k, box, front_clip=None):
    """переплетение слоёв мотива «320»: цифры за фото → ч/б вырезка → цифры перед фото.
    front_clip (x, y, w, h) — передние цифры видны только в этой полосе (цифра проходит перед фото частично)."""
    o = big_digits(back, k) + cut_svg
    f_ = big_digits(front, k)
    o += clip(*front_clip, f_) if front_clip else f_
    return clip(*box, o)

@screen('03a', '03a-chapter-cover')
def s03a():
    t = LT
    F, K = t['poster.field'], t['poster.ink']
    o = [header(t, 'План')]
    FY, FH = 61, H - 22 - 61
    o.append(rect(0, FY, W, FH, F))
    # мотив «320» (правка ГЛАВНОГО): «0» — за деталью, «1» — перед ней; модуль DDR4 стоймя, ч/б,
    # от нижнего края поля вверх между цифрами (≈70 % высоты экрана). Два цвета + серая шкала фото.
    S = 720
    YB1 = 556                                   # базовая линия «1»; нижняя «перекладина» «1» — 0,21 кегля над ней
    back = [('0', 560, FY + FH + 120, S, 0), ('1', 880, YB1, S, 0)]
    front = [('1', 880, YB1, S, 0)]
    band = (0, YB1 - .213 * S, W, .213 * S + 2)  # «1» проходит ПЕРЕД модулем только перекладиной
    CH = 570
    cut_s, cut_w = cutout_at(930, FY + FH, CH, 'dimm-up', '03a')
    o.append(poster_weave(back, cut_s, front, K, (0, FY, W, FH), band))
    # заголовок — жирный гротеск капсом, слева над цифрами
    o.append(mono(M, FY + 44, 'U1 · ГЛАВА 1 · ЛАБОРАТОРИЯ СХЕМОТЕХНИКИ', 11.5, K, 700))
    for i, l in enumerate(('АРХИТЕКТУРА', 'И УСТРОЙСТВО', 'КС')):
        o.append(text(M - 3, FY + 118 + i * 60, l, 60, 'g', 900, K, ls=-1.6))
    s_, n, yb = para(M, FY + 310, 'Как устроен компьютер изнутри: процессор и кристалл, шины и интерфейсы, память, материнская плата. 8 нарядов-заявок, потом аттестация на паре.', 16, span(4) + 20, 23, 'g', 500, K, maxlines=4)
    o.append(s_)
    s_, bw = btn(M, yb + 28, 'Продолжить наряд 1.3', 'primary', t, h=52, arrow=True, size=14)
    o.append(s_)
    s_, bw2 = btn(M + bw + 12, yb + 28, 'Все наряды', 'secondary', t, h=52, icon_name='list', size=14)
    o.append(s_)
    o.append(poster_flag(M, FY + FH - 84, ['8 НАРЯДОВ · 2 ИЗ 8 ЗАКРЫТО', 'АТТЕСТАЦИЯ 20 ЗАДАНИЙ · ДОПУСК ОТ 80 %', 'ПК 3.1 · ПМ.03'], K, 11))
    o.append(credit(M, FY + FH - 12, span(5), t, size=9, slot='atlas-dimm', fill=K))   # кредит слева внизу — фото его не перекрывает
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# Условные зоны на снимке board-atx (доли кадра; Asus ROG STRIX Z690-A, Commons). Прикидка по фото для макета —
# точные полигоны размечает методист/программист в редакторе зон (README «Зоны на реальных фото»).
ATX = {   # доли кадра board-atx (1200×1445). Размечено по снимку крупно (правка ГЛАВНОГО, этап 3):
    # на Z690-A слоты M.2 закрыты радиаторами — зона = крышка радиатора с надписью «GEN4 M.2» / «DUAL M.2».
    'hint':  (.08, .49, .86, .37),      # зона поиска: нижняя половина, от верхнего радиатора M.2 до DUAL M.2
    'm2_1':  (.096, .507, .621, .054),  # крышка «GEN4 M.2» над первым PCIe x16 (под ней верхний слот M.2)
    'm2_2':  (.329, .702, .463, .081),  # крышка «GEN4 M.2» посередине
    'm2_34': (.185, .785, .736, .064),  # крышка «DUAL M.2» — под ней два слота
    'sata':  (.873, .601, .052, .140),  # разъёмы SATA у правого края, развёрнуты вбок
    'pcie1': (.246, .571, .388, .031),  # слот PCIe x16 (верхний)
}
ATX_SHORT = {'m2_1': 'верно · M.2 верх', 'm2_2': 'верно · M.2 центр', 'm2_34': 'верно · DUAL M.2'}
ATX_NAME = {'m2_1': 'GEN4 M.2 · верх', 'm2_2': 'GEN4 M.2 · середина', 'm2_34': 'DUAL M.2 · 2 слота'}

def task_bar(t, crumb, k, n, segs, ret=1, y=60, h=52, right='Сохранить и выйти'):
    o = [rect(0, y, W, h, t['bg.canvas']), line(0, y + h, W, y + h, t['border.default'])]
    o.append(mono(M, y + 22, fit(crumb, 11.5, cx(4) - M, 'm', 500, .3), 11.5, t['text.secondary'], 500))
    o.append(text(M, y + 42, 'Задание %d из %d' % (k, n), 15, 'g', 700, t['text.primary']))
    px = cx(4) + 20; pw = span(4) - 20
    o.append(progress(px, y + 30, pw, 0, t, 8, segs))
    o.append(mono(px, y + 22, 'до 100 %', 10.5, t['text.secondary'], 500))
    if ret:
        o.append(mono(px + pw, y + 22, 'вернётся: %d' % ret, 10.5, t['warning.fg'], 700, 'end'))
    s_, bw = btn(W - M, y + 9, right, 'secondary', t, h=34, icon_name='exit', size=11, anchor='end', pad=12)
    o.append(s_)
    return ''.join(o)

def photo_tools(x, y, t=DT, zoom='100 %', align='end'):
    """инструменты фото поверх кадра: у каждой кнопки подпись (правка №9)."""
    o = []
    items = [('НА ВЕСЬ ЭКРАН', 'full'), ('ВПИСАТЬ', 'fit')]
    xx = x
    for lab, ic in items:
        w = tw(lab, 10.5, 'e', 700, .8) + 40
        xx -= w
        o.append(rect(xx, y, w, 32, '#0D0D1E', op=.88))
        o.append(icon(ic, xx + 10, y + 8, 16, WHITE, 1.8))
        o.append(text(xx + 32, y + 20, lab, 10.5, 'e', 700, WHITE, ls=.8))
        xx -= 4
    # зум
    zw = 150
    xx -= zw
    o.append(rect(xx, y, zw, 32, '#0D0D1E', op=.88))
    o.append(text(xx + 10, y + 20, 'ЗУМ', 10.5, 'e', 700, '#B6B7BF', ls=.8))
    o.append(rect(xx + 44, y + 4, 24, 24, 'none', '#92939D', 1) + icon('minus', xx + 48, y + 8, 16, WHITE, 2))
    o.append(mono(xx + 97, y + 21, zoom, 11, WHITE, 700, 'middle', 0))
    o.append(rect(xx + 122, y + 4, 24, 24, 'none', '#92939D', 1) + icon('plus', xx + 126, y + 8, 16, WHITE, 2))
    return ''.join(o)

def hint_ladder(x, y, w, step, t=DT):
    """лестница подсказок ТАКТ: 1 что выбрал → 2 зона → 3 лекция."""
    labs = ['1 · что отмечено', '2 · зона поиска', '3 · пункт лекции']
    sw = (w - 8) / 3
    o = []
    for i, l in enumerate(labs):
        xx = x + i * (sw + 4)
        on = i < step
        cur = i == step - 1
        o.append(rect(xx, y, sw, 4, SKY if on else t['border.control']))
        o.append(mono(xx, y + 18, l, 10, t['text.primary'] if cur else t['text.muted'], 700 if cur else 400, ls=0))
    return ''.join(o)


# =====================================================================================
# 04 ЗАДАНИЕ «НАЙДИ / ОТМЕТЬ НА ФОТО» — тёмная сцена B, ошибка 2 (зона поиска)
# =====================================================================================
@screen('04', '04-task-photo')
def s04():
    t = DT
    o = [header(t, 'План')]
    o.append(task_bar(t, 'U1 · НАРЯД 1.3 «ПЛАТА: ЧТО КУДА» · КОМПЬЮТЕРНЫЙ КЛАСС 214', 4, 8,
                      ['ok', 'ok', 'ok', 'ret', 'now', 'todo', 'todo', 'todo'], 1))
    # сцена
    SX, SY, SW, SH = 0, 113, cx(8) - 8, H - 22 - 113
    o.append(rect(SX, SY, SW, SH, t['photo.mat']))
    PX, PY, PW, PH = 58, 174, 810, 498          # шапка области фото (y 113…166) — под инструменты, фото они не закрывают
    o.append(photo_tools(SX + SW - 24, SY + 10, t))
    o.append(mono(PX, SY + 31, 'ФОТО · МАТЕРИНСКАЯ ПЛАТА ATX, ВИД СВЕРХУ', 10.5, '#B6B7BF', 700))
    o.append(photo(PX, PY, PW, PH, 'Материнская плата ATX, вид сверху', t, slot='board-atx', fit='contain', screen_id='04'))
    IX, IY, IW, IH = photo_box('board-atx', PX, PY, PW, PH, 'contain')   # сетка и зоны — по самому снимку
    def P(fx, fy):
        return IX + IW * fx, IY + IH * fy
    o.append(coord_frame(IX, IY, IW, IH, 12, 8, t, '#92939D', 10))
    # ступень 2: затемнение кроме зоны поиска
    a_, b_, c_, d_ = ATX['hint']
    hx, hy = P(a_, b_); hw, hh = IW * c_, IH * d_
    o.append(dim_except(IX, IY, IW, IH, hx, hy, hw, hh, .8))     # затемняем, не осветляем: плата в зоне — как на снимке
    o.append(zone_rect(hx, hy, hw, hh, 'hint', dashed=True))
    lb, lw = annot_label(hx, hy - 24, 'ЗОНА ПОИСКА · подсказка 2', 'hint')
    o.append(lb)
    # отметка 1 — неверно (разъём SATA), отметка 2 — засчитана
    a_, b_, c_, d_ = ATX['sata']
    zx, zy = P(a_, b_)
    o.append(zone_rect(zx, zy, IW * c_, IH * d_, 'wrong'))
    mx, my = P(a_ + c_ / 2, b_ + d_ / 2)
    o.append(click_marker(mx, my, 1, 'wrong'))
    c1 = cell_name(a_ + c_ / 2, b_ + d_ / 2)
    lb, lw = annot_label(zx + IW * c_, zy - 30, '1 · разъёмы SATA', 'wrong', anchor='end')
    o.append(lb)
    a_, b_, c_, d_ = ATX['m2_2']
    gx, gy = P(a_, b_)
    o.append(zone_rect(gx, gy, IW * c_, IH * d_, 'correct'))
    o.append(dot_marker(gx + IW * c_ / 2, gy + IH * d_ / 2, 2, 'correct'))
    c2 = cell_name(a_ + c_ / 2, b_ + d_ / 2)
    lb, lw = annot_label(gx - 8, gy + IH * d_ / 2 - 11, '2 · засчитано', 'correct', anchor='end')   # слева, не на крышке DUAL M.2
    o.append(lb)
    o.append(credit(PX, PY + PH + 22, PW, t, 'Автор', 'Лицензия', 'Источник  ·  материнская плата ATX, вид сверху', slot='board-atx'))
    # ---- панель задания
    RX, RW = cx(8), span(4)
    o.append(rect(RX - 8, SY, W - RX + 8, SH, t['bg.canvas']))
    y = SY + 34
    o.append(eyebrow(RX + 8, y, 'Задание 4 · Т02 «Отметь все»', t['text.secondary'], t))
    bx = RX + 8
    for code in ('[Б]', 'ПК 3.1', 'ВАРИАНТ 047'):
        c_, cw_ = chip(bx, y + 12, code, t['text.primary'], 'none', t['border.control'], 11, 22, 'm', 700, 6)
        o.append(c_); bx += cw_ + 6
    s_, nl, yb = para(RX + 8, y + 74, 'Отметь все слоты M.2 (они могут быть под радиаторами).', 22, RW - 16, 28, 'g', 700, t['text.primary'], -.3)
    o.append(s_)
    s_, nl, yb = para(RX + 8, yb + 28, 'Их может быть несколько. Отметь каждый, потом нажми «Проверить».', 15, RW - 16, 22, 'g', 400, t['text.secondary'])
    o.append(s_)
    # мои отметки
    y2 = yb + 30
    o.append(line(RX + 8, y2, RX + RW - 8, y2, t['border.default']))
    o.append(eyebrow(RX + 8, y2 + 22, 'Мои отметки: 2', t['text.secondary'], t, 11))
    o.append(mono(RX + RW - 8, y2 + 22, 'повторный клик снимает отметку', 10, t['text.muted'], 400, 'end', 0))
    o.append(icon('cross', RX + 8, y2 + 34, 14, t['error.fg'], 2.2))
    o.append(mono(RX + 30, y2 + 46, '1 · %s · не то: разъёмы SATA' % c1, 12, t['error.fg'], 700, ls=0))
    o.append(icon('check', RX + 8, y2 + 54, 14, t['success.fg'], 2.2))
    o.append(mono(RX + 30, y2 + 66, '2 · %s · засчитано: крышка M.2' % c2, 12, t['success.fg'], 700, ls=0))
    # маскот
    y3 = y2 + 90
    o.append(hint_ladder(RX + 8, y3, RW - 16, 2, t))
    sy = y3 + 32
    say, sh = takt_say(RX + 8, sy, RW - 16,
                       'Ты отметил разъёмы SATA. Слоты M.2 здесь закрыты радиаторами: ищи металлические крышки с надписью «M.2» между слотами PCIe.',
                       t, link='Лекция 1.3, п. 4 «Слоты M.2: ключи B и M»', state='подсказка 2 из 3', pointer_dot=True)
    o.append(say)
    o.append(pointer(RX + 8, sy + 22, mx + 10, my + 2))
    # кнопки
    by = SY + SH - 112
    s_, bw = btn(RX + 8, by, 'Справочник', 'secondary', t, w=(RW - 24) / 2, icon_name='book')
    o.append(s_)
    s_, bw = btn(RX + 16 + (RW - 24) / 2, by, 'Сбросить', 'secondary', t, w=(RW - 24) / 2, icon_name='reset')
    o.append(s_)
    s_, bw = btn(RX + 8, by + 54, 'Проверить', 'primary', t, w=RW - 16, h=48, arrow=True, size=14)
    o.append(s_)
    o.append(footer(t, extra='Источники фото · Доступность · Помощь'))
    return doc(W, H, ''.join(o), t['bg.canvas'])


# =====================================================================================
# 05 РАЗМЕТКА КРИСТАЛЛА — «конструктор»: каждая зона подписана
# =====================================================================================
@screen('05', '05-task-die')
def s05():
    t = DT
    o = [header(t, 'План')]
    o.append(task_bar(t, 'U1 · НАРЯД 1.1 «ЧТО НА КРИСТАЛЛЕ» · МУЗЕЙ КОЛЛЕДЖА', 2, 7,
                      ['ok', 'now', 'todo', 'todo', 'todo', 'todo', 'todo'], 0))
    SX, SY, SW, SH = 0, 113, cx(8) - 8, H - 22 - 113
    o.append(rect(SX, SY, SW, SH, t['photo.mat']))
    PX, PY, PW, PH = 58, 178, 810, 466
    o.append(photo(PX, PY, PW, PH, 'кристалл процессора, снимок 2 из 3', t, '', 'none', slot='die-skylake', fit='contain', screen_id='05'))
    IX, IY, IW, IH = photo_box('die-skylake', PX, PY, PW, PH, 'contain')   # зоны — по самому снимку (условно)
    o.append(coord_frame(IX, IY, IW, IH, 12, 8, t, '#92939D', 10))
    # Зоны сверены со снимком (правка ГЛАВНОГО): Skylake-S 4+2 — слева GPU (GT2), в середине 4 ядра 2×2 (зеркально),
    # между ними тёмные полосы SRAM — кэш L3; справа системный агент; вдоль верхнего края — полоса PHY.
    # Координаты — пиксели снимка 1200×817. Деление L3 по ядрам и назначение полосы PHY — «вероятно» (README).
    DW, DH = 1200.0, 817.0
    def Q(px, py):
        return IX + IW * px / DW, IY + IH * py / DH
    def R(x0, y0, x1, y1):
        a_, b_ = Q(x0, y0); c_, d_ = Q(x1, y1)
        return a_, b_, c_ - a_, d_ - b_
    gpu_poly = [(4, 8), (318, 8), (318, 62), (458, 62), (458, 810), (4, 810)]
    zones = [(None, 'Встроенное графическое ядро'),
             ((458, 62, 492, 810), 'Кэш L3'),
             ((492, 62, 690, 390), 'Ядро'), ((492, 390, 690, 810), 'Ядро'),
             ((690, 62, 750, 810), 'Кэш L3'),
             ((750, 62, 945, 390), 'Ядро'), ((750, 390, 945, 810), 'Ядро'),
             ((945, 62, 982, 810), 'Кэш L3'),
             ((982, 62, 1196, 810), 'Системный агент'),
             ((318, 8, 1196, 62), 'Физические интерфейсы (PHY)')]
    sel = 4   # средняя полоса L3
    for i, (bx_, lab) in enumerate(zones):
        kind = 'selected' if i == sel else 'zone'
        if bx_ is None:
            pts = [Q(px + (2 if px < 300 else -2), py + (2 if py < 400 else -2)) for px, py in gpu_poly]
            o.append(zone_poly(pts, kind))
        else:
            x, y, w, h = R(*bx_)
            o.append(zone_rect(x + 1.5, y + 1.5, w - 3, h - 3, kind, fill=(i == sel)))
    for i, (bx_, lab) in enumerate(zones):
        kind = 'selected' if i == sel else None
        if bx_ is None:
            x, y, w, h = R(4, 62, 458, 810)
        else:
            x, y, w, h = R(*bx_)
        lw_ = tw(lab, 11, 'm', 700, .3) + 16
        if w < 40:      # узкая полоса L3 — подпись вертикально
            lb, lww = annot_label(0, 0, lab, kind)
            o.append(g(lb, 'translate(%.1f %.1f) rotate(-90)' % (x + w / 2 - 10, y + h / 2 + lww / 2)))
        elif h < 40:    # полоса PHY — подпись в строку, кегль меньше
            lb, lww = annot_label(x + w / 2 - (tw(lab, 10, 'm', 700, .3) + 16) / 2, y + h / 2 - 10, lab, kind, 10)
            o.append(lb)
        elif lw_ > w - 8:
            parts = lab.split(' ', 1)
            for k, ptxt in enumerate(parts):
                lb, lww = annot_label(x + w / 2 - (tw(ptxt, 11, 'm', 700, .3) + 16) / 2, y + h / 2 - 20 + k * 22, ptxt, kind)
                o.append(lb)
        else:
            lb, lww = annot_label(x + w / 2 - lw_ / 2, y + h / 2 - 10, lab, kind)
            o.append(lb)
    o.append(photo_tools(PX + PW, SY + 14, t, '100 %'))
    if not has_photo('die-skylake'):
        o.append(mono(PX, SY + 34, 'ФОТО · кристалл процессора · слот die-skylake · ожидает загрузки', 11, '#B6B7BF', 700))
    o.append(credit(PX, PY + PH + 26, PW, t, slot='die-skylake'))
    # ---- панель
    RX, RW = cx(8), span(4)
    o.append(rect(RX - 8, SY, W - RX + 8, SH, t['bg.canvas']))
    y = SY + 34
    o.append(eyebrow(RX + 8, y, 'Задание 2 · Т03 «Разметь кристалл»', t['text.secondary'], t))
    bx = RX + 8
    for code in ('[О]', 'ПК 3.1', 'ВАРИАНТ 047 · СНИМОК 2'):
        c_, cw_ = chip(bx, y + 12, code, t['text.primary'], 'none', t['border.control'], 11, 22, 'm', 700, 6)
        o.append(c_); bx += cw_ + 6
    s_, nl, yb = para(RX + 8, y + 72, 'Разметь весь кристалл. Выбери зону и подпиши её названием из списка.', 19, RW - 16, 25, 'g', 700, t['text.primary'], -.2)
    o.append(s_)
    o.append(text(RX + 8, yb + 24, 'Неподписанных зон быть не должно.', 14, 'g', 400, t['text.secondary']))
    # счётчик (в Т03 можно: зоны видны)
    y2 = yb + 44
    o.append(rect(RX + 8, y2, RW - 16, 40, t['success.subtle']))
    o.append(icon('check', RX + 18, y2 + 11, 18, t['success.fg'], 2.2))
    o.append(text(RX + 44, y2 + 25, 'Подписано зон: 10 из 10', 14, 'g', 700, t['success.fg']))
    o.append(mono(RX + RW - 18, y2 + 25, 'выбрана: H05', 11, t['text.secondary'], 500, 'end'))
    # конструктор
    y3 = y2 + 62
    o.append(eyebrow(RX + 8, y3, 'Список названий · в нём есть лишние', t['text.secondary'], t, 11))
    groups = [('Вычисления', ['Ядро', 'Встроенное графическое ядро']),
              ('Память', ['Кэш L1', 'Кэш L2', 'Кэш L3', 'Контроллер памяти', 'SRAM', 'Флеш-память']),
              ('Интерфейсы', ['Системный агент', 'Физические интерфейсы (PHY)', 'Контроллер PCIe', 'Контроллер дисплея', 'Южный мост', 'Контактные площадки']),
              ('Аналог', ['АЦП'])]
    used = {'Ядро': 4, 'Встроенное графическое ядро': 1, 'Кэш L3': 3, 'Системный агент': 1, 'Физические интерфейсы (PHY)': 1}
    yy = y3 + 14
    for gname, items in groups:
        o.append(mono(RX + 8, yy + 15, gname.upper(), 9.5, t['text.muted'], 500, ls=.6))
        xx = RX + 8 + 86
        rowy = yy
        for it in items:
            lab = it + (' ×%d' % used[it] if it in used else '')
            wdt = tw(lab, 11, 'm', 500, .2) + 16
            if xx + wdt > RX + RW - 8:
                xx = RX + 8 + 86; rowy += 26
            if it == 'Кэш L3':
                c_, cw_ = chip(xx, rowy, lab, INK, A['annot.selected'], None, 11, 22, 'm', 700, 8, ls=.2)
            elif it in used:
                c_, cw_ = chip(xx, rowy, lab, t['text.primary'], t['surface.raised'], t['border.control'], 11, 22, 'm', 500, 8, ls=.2)
            else:
                c_, cw_ = chip(xx, rowy, lab, t['text.secondary'], 'none', t['border.default'], 11, 22, 'm', 500, 8, ls=.2)
            o.append(c_); xx += cw_ + 5
        yy = rowy + 32
    # ТАКТ ждёт
    say, sh = takt_say(RX + 8, yy + 4, RW - 16, 'Все зоны подписаны. Проверь границы: полосы кэша L3 идут вплотную к ядрам.', t, state='ждёт')
    o.append(say)
    by = SY + SH - 58
    s_, bw = btn(RX + 8, by, 'Сбросить', 'secondary', t, w=(RW - 24) * .38, icon_name='reset')
    o.append(s_)
    s_, bw = btn(RX + 16 + (RW - 24) * .38, by, 'Проверить', 'primary', t, w=(RW - 24) * .62, h=44, arrow=True, size=14)
    o.append(s_)
    o.append(footer(t))
    return doc(W, H, ''.join(o), t['bg.canvas'])


# =====================================================================================
# 06 ДИАГНОСТИКА «НЕТ СВЯЗИ» (Т08) — осмотр всего → измерение → вывод
# =====================================================================================
def radio(x, y, label, on=False, t=LT, w=380, size=14, wrong=False):
    c = t['text.primary']
    o = [rect(x, y, w, 40, t['accent.fill'] if on else t['surface.default'])]
    o.append(rect(x + .5, y + .5, w - 1, 39, 'none', t['border.strong'] if on else t['border.default'], 2 if on else 1))
    o.append(circle(x + 20, y + 20, 8, WHITE, c, 2))
    if on:
        o.append(circle(x + 20, y + 20, 4, c))
    s_, n, yb = para(x + 38, y + 25, label, size, w - 50, 18, 'g', 600 if on else 400, c, maxlines=1)
    o.append(s_)
    return ''.join(o)

def scope_mini(x, y, w, h, t=LT, flat=True):
    o = [rect(x, y, w, h, '#0D0D1E')]
    for i in range(1, 6):
        o.append(line(x + w * i / 6, y, x + w * i / 6, y + h, '#34354B', 1))
    for j in range(1, 3):
        o.append(line(x, y + h * j / 3, x + w, y + h * j / 3, '#34354B', 1))
    o.append(line(x + 4, y + h * .35, x + w - 4, y + h * .35, D['success.fg'], 2))   # график симулятора — токен UI, не annot.*
    o.append(mono(x + 4, y + h - 4, 'RX · 1 В/дел · 200 мкс', 8, '#92939D', 400, ls=0))
    return ''.join(o)

@screen('06', '06-task-diagnostics')
def s06():
    t = LT
    o = [header(t, 'План')]
    o.append(task_bar(t, 'U1 · НАРЯД 1.2 «НЕТ СВЯЗИ» · ЛАБОРАТОРИЯ ЭКОЛОГИИ', 6, 8,
                      ['ok', 'ok', 'ok', 'ok', 'ok', 'now', 'todo', 'todo'], 0))
    top = 136
    # ---- шаги (лента)
    steps = [('1', 'Осмотр', 'done'), ('2', 'Измерение', 'done'), ('3', 'Вывод', 'now')]
    sx = cx(4); swd = span(8) / 3
    for i, (n, lab, st) in enumerate(steps):
        xx = sx + i * swd
        col = INK if st != 'todo' else t['text.muted']
        o.append(rect(xx, top - 8, swd - 6, 4, SKY if st == 'now' else INK))
        o.append(mono(xx, top + 14, 'ШАГ ' + n, 10.5, t['text.secondary'], 700))
        o.append(text(xx + 54, top + 14, lab, 15, 'g', 800, col))
        if st == 'done':
            o.append(icon('check', xx + swd - 30, top + 1, 16, t['success.fg'], 2.2))
    # ---- левая колонка: заявка + известные факты
    LX, LW = M, span(4)
    o.append(rect(LX, top - 8, LW, 170, t['bg.sunken']))
    o.append(rect(LX, top - 8, 4, 170, INK))
    o.append(mono(LX + 18, top + 14, 'ЗАЯВКА 1.2-047 · Т08 · [Р]', 11, t['text.secondary'], 700))
    o.append(mono(LX + LW - 16, top + 14, 'время: 06:12', 11, t['text.secondary'], 500, 'end'))
    o.append(text(LX + 18, top + 40, 'Лаборатория экологии', 19, 'g', 800, INK, ls=-.3))
    s_, n, yb = para(LX + 18, top + 64, 'Нет связи с модулем по UART. Метеостанция на Arduino Uno: индикатор модуля CO2 светится, но скетч не принимает ни одного байта.', 13.5, LW - 36, 19, 'g', 400, INK, maxlines=3)
    o.append(s_)
    o.append(mono(LX + 18, yb + 24, 'Модуль ДК-1 (учебная модель): питание 5 В,', 11, t['text.secondary'], 500, ls=0))
    o.append(mono(LX + 18, yb + 40, 'UART 5 В (ТТЛ), 9600 бод, 8N1 · Uno: D0 = RX, D1 = TX', 11, t['text.secondary'], 500, ls=0))
    fy = top + 186
    o.append(eyebrow(LX, fy, 'Известные факты · 5', t['text.secondary'], t))
    o.append(mono(LX + LW, fy, 'растут после каждой проверки', 10, t['text.muted'], 400, 'end', 0))
    facts = [('ok', 'Земля (GND)', 'Провод от GND модуля идёт на GND платы. Прозвонка: 0,2 Ом.'),
             ('ok', 'Питание 5 В', 'Мультиметр на VCC–GND модуля: 4,96 В.'),
             ('bad', 'RX платы · D0', 'Провод идёт на вывод RX модуля. Осциллограф на D0: импульсов нет.'),
             ('bad', 'TX платы · D1', 'Провод идёт на вывод TX модуля.'),
             ('ok', 'Скорость UART', 'Serial.begin(9600);  // как у модуля')]
    yy = fy + 14
    for st, k, v in facts:
        hgt = 62 if st == 'bad' and 'Осциллограф' in v else 50
        o.append(line(LX, yy, LX + LW, yy, t['border.default']))
        if st == 'ok':
            o.append(icon('check', LX, yy + 9, 16, t['success.fg'], 2.2))
            o.append(mono(LX + LW, yy + 20, 'НОРМА', 9.5, t['success.fg'], 700, 'end', .6))
        else:
            o.append(icon('cross', LX, yy + 9, 16, t['error.fg'], 2.2))
            o.append(mono(LX + LW, yy + 20, 'НЕ НОРМА', 9.5, t['error.fg'], 700, 'end', .6))
        o.append(text(LX + 24, yy + 21, k, 13.5, 'g', 700, INK))
        if v.startswith('Serial.'):
            o.append(mono(LX + 24, yy + 40, v, 11.5, t['text.secondary'], 500, ls=0))
        else:
            maxw = LW - 24 - (132 if 'Осциллограф' in v else 0)
            s_, n, yb = para(LX + 24, yy + 39, v, 12.5, maxw, 16, 'g', 400, t['text.secondary'], maxlines=2)
            o.append(s_)
            if 'Осциллограф' in v:
                o.append(scope_mini(LX + LW - 120, yy + 28, 120, 30, t))
        yy += hgt
    o.append(line(LX, yy, LX + LW, yy, t['border.default']))
    # ---- середина: фото стенда + места осмотра
    MX, MW = cx(4), span(4)
    PY, PH = top + 30, 286
    FOC = (.5, .6)   # кадр захватывает и цифровой разъём (D0/D1), и разъём питания (5V/GND)
    o.append(photo(MX, PY, MW, PH, 'стенд: Arduino Uno + модуль', LT, 'ожидает загрузки', 'tl', slot='stand-uart', fit='cover', focus=FOC, screen_id='06'))
    cm = cover_map('stand-uart', MW, PH, FOC)
    def P(px, py):   # пиксели снимка 1200×1144 → экран
        u, v = cm(px / 1200.0, py / 1144.0)
        return MX + MW * u, PY + PH * v
    # места осмотра — на настоящих выводах Uno: питание (5V, GND) внизу, D1/D0 (TX→1, RX←0) вверху справа
    spots = [('5 В', 566, 985, 'correct', 'end', -46), ('GND', 594, 985, 'correct', 'start', -46),
             ('TX · D1', 806, 412, 'wrong', 'end', -30), ('RX · D0', 831, 412, 'wrong', 'end', 12)]
    for lab, px, py, k, anc, dy in spots:
        x, y = P(px, py)
        lx = x - 6 if anc == 'end' else x + 6
        o.append(line(x, y, lx, y + dy + 10, A['annot.label.bg'], 2))
        o.append(circle(x, y, 6, '#000000', op=.8) + circle(x, y, 4.5, A['annot.correct'] if k == 'correct' else A['annot.wrong']))
        lb, lw = annot_label(lx, y + dy, lab + (' · норма' if k == 'correct' else ' · не норма'), k, 10, anchor=anc)
        o.append(lb)
    o.append(credit(MX, PY + PH + 18, MW, LT, slot='stand-uart', size=10))
    o.append(eyebrow(MX, PY + PH + 50, 'Что осмотреть · можно всё', t['text.secondary'], t, 11))
    places = ['Земля (GND)', 'Питание 5 В', 'RX платы (D0)', 'TX платы (D1)', 'Скорость UART в программе']
    xx, yy = MX, PY + PH + 62
    for pl in places:
        wdt = tw(pl, 12.5, 'g', 600) + 44
        if xx + wdt > MX + MW:
            xx = MX; yy += 40
        o.append(rect(xx, yy, wdt, 34, t['bg.sunken']))
        o.append(icon('check', xx + 10, yy + 9, 16, t['success.fg'], 2.2))
        o.append(text(xx + 32, yy + 22, pl, 12.5, 'g', 600, INK))
        xx += wdt + 6
    o.append(text(MX, yy + 58, 'Осмотрено 5 из 5. Лишняя проверка отнимает время смены.', 12, 'g', 400, t['text.secondary']))
    # ---- справа: вывод
    RX_, RW = cx(8), span(4)
    o.append(text(RX_, top + 52, 'Причина', 19, 'g', 800, INK))
    causes = [('RX платы на RX модуля, TX на TX', True), ('Нет общей земли', False), ('Скорость 115200 при 9600 у модуля', False), ('Модуль запитан от 3,3 В', False)]
    yy = top + 64
    for lab, on in causes:
        o.append(radio(RX_, yy, lab, on, t, RW, 13.5)); yy += 46
    o.append(text(RX_, yy + 24, 'Действие', 19, 'g', 800, INK))
    acts = [('Перекрестить: TX модуля → D0, RX модуля → D1', True), ('Заменить модуль', False), ('Поднять скорость до 115200', False), ('Подать на модуль 3,3 В', False), ('Заменить кабель USB', False)]
    yy += 36
    for lab, on in acts:
        o.append(radio(RX_, yy, lab, on, t, RW, 13.5)); yy += 46
    s_, n, yb = para(RX_, yy + 14, 'Засчитываются верная причина и верное действие вместе. На Uno D0/D1 общие с USB: на время загрузки скетча модуль отсоединяют.', 12, RW, 16, 'g', 400, t['text.secondary'], maxlines=3)
    o.append(s_)
    s_, bw = btn(RX_, H - 22 - 60, 'Проверить вывод', 'primary', t, w=RW, h=48, arrow=True, size=14)
    o.append(s_)
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 07 БЕСКОНЕЧНЫЙ ТЕСТ ДО 100 % — серия, перемешивание, очередь возвратов
# =====================================================================================
@screen('07', '07-endless-test')
def s07():
    t = LT
    o = [header(t, 'План')]
    # верх: заголовок + гигантский счёт
    o.append(mono(M, 92, 'U1 · НАРЯД 1.3 · БЕСКОНЕЧНЫЙ ТЕСТ ДО 100 %', 11.5, t['text.secondary'], 700))
    o.append(text(M - 2, 134, 'Сокеты, кэш и память', 36, 'g', 800, INK, ls=-1))
    o.append(text(M, 160, 'Тест идёт, пока все задания не будут верны. Ошибка возвращается в другом варианте.', 14, 'g', 400, t['text.secondary']))
    o.append(text(W - M, 158, '75 %', 96, 'g', 900, INK, 'end', -4))
    o.append(mono(W - M - 252, 104, 'ВЕРНО 9 ИЗ 12', 12, INK, 700, 'end'))
    o.append(mono(W - M - 252, 122, 'осталось 3 · вернутся 2', 11, t['text.secondary'], 500, 'end'))
    segs = ['ok'] * 9 + ['ret', 'ret', 'now']
    o.append(progress(M, 184, W - 2 * M, 0, t, 12, segs))
    for i in range(12):
        sx = M + i * ((W - 2 * M - 33) / 12 + 3)
        o.append(mono(sx, 212, '%02d' % (i + 1), 9.5, t['text.muted'], 500, ls=0))
    # ---- слева: серия и очередь
    LX, LW = M, span(3)
    y = 252
    o.append(eyebrow(LX, y, 'Серия', t['text.secondary'], t))
    o.append(text(LX - 2, y + 52, '4', 56, 'g', 900, INK, ls=-2))
    o.append(text(LX + 42, y + 30, 'верных подряд', 15, 'g', 700, INK))
    o.append(text(LX + 42, y + 50, 'лучшая серия: 7', 13, 'g', 400, t['text.secondary']))
    y += 82
    o.append(line(LX, y, LX + LW, y, t['border.default']))
    o.append(eyebrow(LX, y + 28, 'Очередь возвратов · 2', t['text.secondary'], t))
    queue = [('Т01 · другая плата', 'Разъём питания процессора EPS12V'), ('Т10 · другое фото', 'Сокет AM5: чем отличается от AM4')]
    yy = y + 42
    for k, v in queue:
        ch = 66 if len(wrap(v, 13, LW - 28, 'g', 600)) == 1 else 84
        o.append(rect(LX, yy, LW, ch, t['warning.subtle']))
        o.append(rect(LX, yy, 4, ch, t['warning.fill']))
        o.append(icon('refresh', LX + 14, yy + 12, 14, t['warning.fg'], 2))
        o.append(mono(LX + 34, yy + 24, k, 11, t['warning.fg'], 700, ls=0))
        s_, n, yb = para(LX + 14, yy + 46, v, 13, LW - 28, 17, 'g', 600, INK, maxlines=2)
        o.append(s_)
        yy += ch + 8
    o.append(line(LX, yy + 6, LX + LW, yy + 6, t['border.default']))
    o.append(eyebrow(LX, yy + 32, 'Порядок', t['text.secondary'], t))
    o.append(text(LX, yy + 54, 'Перемешан · вариант 047', 13, 'g', 600, INK))
    o.append(text(LX, yy + 74, 'Оценки здесь нет: это тренировка.', 13, 'g', 400, t['text.secondary']))
    # ---- вопрос
    QX, QW = cx(3) + 24, span(9) - 24
    o.append(line(QX - 24, 238, QX - 24, H - 40, t['border.default']))
    o.append(mono(QX, 262, 'ЗАДАНИЕ 10 · Т10 ВЫБОР ОДНОГО ПО ФОТО · [Б] · ПК 3.1', 11, t['text.secondary'], 700))
    s_, n, yb = para(QX, 302, 'Какой процессорный сокет на фото?', 28, QW, 34, 'g', 800, INK, -.6)
    o.append(s_)
    # реальное фото сокета (слот socket-lga1700) — без фильтров, вписано целиком
    PHW, PHH = 236, 2 * 76 + 12
    oy = yb + 26
    o.append(photo(QX, oy, PHW, PHH, 'сокет на плате', LT, 'ожидает загрузки', 'none', slot='socket-lga1700', fit='cover', focus=(.5, .45), screen_id='07'))
    if not has_photo('socket-lga1700'):
        o.append(mono(QX + 10, oy + 20, 'ФОТО · сокет', 10, INK, 700))
    o.append(rect(QX + .5, oy + .5, PHW - 1, PHH - 1, 'none', t['border.default'], 1))
    o.append(credit(QX, oy + PHH + 16, QW, t, size=9, slot='socket-lga1700'))
    opts = [('A', 'LGA1200', False), ('B', 'LGA1700', True), ('C', 'AM4', False), ('D', 'AM5', False)]
    OX = QX + PHW + 16
    ow = (QW - PHW - 16 - 12) / 2; oh = 76
    for i, (k, v, ok) in enumerate(opts):
        r_, c_ = divmod(i, 2)
        x = OX + c_ * (ow + 12); y_ = oy + r_ * (oh + 12)
        if ok:
            o.append(rect(x, y_, ow, oh, t['success.subtle']))
            o.append(rect(x + 1, y_ + 1, ow - 2, oh - 2, 'none', t['success.fg'], 2))
            o.append(icon('check', x + ow - 36, y_ + oh / 2 - 11, 22, t['success.fg'], 2.4))
            o.append(mono(x + ow - 44, y_ + oh / 2 + 5, 'ВЕРНО', 11, t['success.fg'], 700, 'end', .6))
        else:
            o.append(rect(x + .5, y_ + .5, ow - 1, oh - 1, 'none', t['border.default'], 1))
        o.append(rect(x + 16, y_ + oh / 2 - 15, 30, 30, 'none', t['border.strong'] if not ok else t['success.fg'], 1.5))
        o.append(mono(x + 31, y_ + oh / 2 + 5, k, 13, INK, 700, 'middle', 0))
        o.append(text(x + 60, y_ + oh / 2 + 9, v, 24, 'g', 800, INK, ls=-.5))
    fy = oy + 2 * (oh + 12) + 26
    say, sh = takt_say(QX, fy, QW - 220, 'Верно. LGA1700 — сокет Intel Core 12–14 поколения: прямоугольное гнездо, 1700 контактов-пружин, рамка с рычагом. Следующее: найти контроллер памяти на кристалле.', LT, state='верно')
    o.append(say)
    s_, bw = btn(QX + QW, fy, 'Дальше', 'primary', t, w=204, h=52, arrow=True, size=14, anchor='end')
    o.append(s_)
    o.append(mono(QX + QW, fy + 72, 'клавиша Enter', 10.5, t['text.muted'], 400, 'end', 0))
    by = H - 22 - 70
    o.append(line(QX, by, QX + QW, by, t['border.default']))
    o.append(eyebrow(QX, by + 28, 'В серии смешаны', t['text.secondary'], t, 11))
    xx = QX + 136
    for lab in ('Т10 выбор ответа', 'Т17 ввод числа', 'Т01 найди на фото', 'Т12 порядок'):
        c_, cw_ = chip(xx, by + 13, lab, INK, 'none', t['border.default'], 11, 24, 'm', 500, 8)
        o.append(c_); xx += cw_ + 6
    s_, bw = btn(QX + QW, by + 10, 'Сохранить и выйти', 'secondary', t, h=34, icon_name='exit', size=11, anchor='end', pad=12)
    o.append(s_)
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 08 ИТОГ АТТЕСТАЦИИ — момент C: «ДОПУСК ПОЛУЧЕН» и «Нет допуска»
# =====================================================================================
def data_cells(x, y, w, cells, t=LT, fg=INK, line_c=INK, cols=4, h=64):
    o = []
    cw_ = w / cols
    for i, (k, v) in enumerate(cells):
        r_, c_ = divmod(i, cols)
        xx = x + c_ * cw_; yy = y + r_ * h
        o.append(line(xx, yy, xx + cw_ - 12, yy, line_c, 2 if r_ == 0 else 1))
        o.append(mono(xx, yy + 20, k, 10, fg, 700, ls=.6))
        o.append(text(xx, yy + 50, v, 24, 'g', 800, fg, ls=-.5))
    return ''.join(o)

@screen('08a', '08a-attestation-pass')
def s08a():
    t = LT
    o = [header(t, 'План')]
    o.append(rect(0, 61, W, H - 22 - 61, SKY))
    # срыв сетки, мотив «320» (правка ГЛАВНОГО): «8» и «5» внахлёст, за верхний и нижний край, «%» отдельно.
    # Переплетение: SSD M.2 стоймя (ч/б, ≈73 % высоты экрана) встаёт от бегущей строки, перед «8» и телом «5»,
    # но ЗА верхней перекладиной «5».
    FY, FB = 61, H - 22 - 40
    S = 560
    T5 = 330                                         # верх «5» (перекладина 0…0,205 кегля)
    back = [('8', 700, 40 + .73 * S, S, 0), ('5', 930, T5 + .715 * S, S, 0), ('%', 1180, 300, 200, 0)]
    front = [('5', 930, T5 + .715 * S, S, 0)]
    band = (0, T5 - 4, W, .205 * S + 4)
    cut_s, cut_w = cutout_at(1020, FB, 560, 'm2-up', '08a')
    o.append(poster_weave(back, cut_s, front, INK, (0, FY, W, FB - FY), band))
    o.append(mono(M, 100, 'АТТЕСТАЦИЯ · ГЛАВА 1 · 22.12.2026 · ВАРИАНТ 047', 11.5, INK, 700))
    if has_photo('cutout'):
        o.append(credit(M, FB - 12, span(5) + 20, t, size=9, slot='atlas-m2', fill=INK))
    o.append(text(M - 4, 172, 'Допуск', 76, 'g', 900, INK, ls=-3))
    o.append(text(M - 4, 244, 'получен', 76, 'g', 900, INK, ls=-3))
    o.append(data_cells(M, 278, span(5) + 40, [('РЕЗУЛЬТАТ', '17 из 20'), ('ПОРОГ', '80 %'), ('ВРЕМЯ', '31 мин'), ('ОТКРЫТО', 'Глава 2')], t, INK, INK, 4))
    s_, n, yb = para(M, 384, 'Следующий шаг: устная защита акта на паре. Вопросы составлены по твоему варианту.', 17, span(5), 25, 'g', 500, INK)
    o.append(s_)
    s_, bw = btn(M, yb + 26, 'Оформить акт', 'primary', t, w=230, h=52, arrow=True, size=14)
    o.append(s_)
    s_, bw2 = btn(M + 242, yb + 26, 'К плану', 'secondary', t, h=52, icon_name='map', size=14)
    o.append(s_)
    # разбор ошибок — мелко
    ey = yb + 112
    o.append(eyebrow(M, ey, 'Разбор ошибок · 3', INK, t, 11))
    errs = [('№4', 'RS-485: где ставить терминаторы', 'Лекция 1.4, п. 2'), ('№11', 'Кадр UART: порядок бит', 'Лекция 1.2, п. 5'), ('№18', 'CAN: 120 Ом между CAN_H и CAN_L', 'Лекция 1.5, п. 3')]
    yy = ey + 14
    for k, v, l in errs:
        o.append(line(M, yy, M + span(5), yy, INK, 1, op=.4))
        o.append(mono(M, yy + 20, k, 11, INK, 700))
        o.append(text(M + 44, yy + 20, v, 13.5, 'g', 600, INK))
        o.append(mono(M + span(5), yy + 20, l, 11, INK, 500, 'end'))
        yy += 28
    # бегущая строка
    o.append(ticker(H - 22 - 40, 'ДОПУСК ПОЛУЧЕН   ·   ГЛАВА 1   ·   АРХИТЕКТУРА И УСТРОЙСТВО КС   ·   85 %', t, 40, 15, INK, WHITE, 0, W, 60))
    o.append(pause_btn(W - M, H - 22 - 32, t, INK, WHITE))
    o.append(footer(t))
    return doc(W, H, ''.join(o))

@screen('08b', '08b-attestation-fail')
def s08b():
    t = LT
    o = [header(t, 'План')]
    o.append(clip(0, 61, W, H - 22 - 61, text(cx(6) + 10, H - 30, '70%', 520, 'g', 900, 'none', ls=-28, extra='stroke="%s" stroke-width="2"' % INK)))
    o.append(mono(M, 100, 'АТТЕСТАЦИЯ · ГЛАВА 1 · 22.12.2026 · ВАРИАНТ 047', 11.5, t['text.secondary'], 700))
    sb, bw = status_badge(M, 116, 'fail', t)
    o.append(sb)
    o.append(text(M - 3, 202, 'Допуска пока нет', 60, 'g', 900, INK, ls=-2.4))
    s_, n, yb = para(M, 240, 'Нужно 80 %. У тебя 14 из 20, это 70 %. Пересдача на паре другим вариантом, по коду преподавателя.', 17, span(6), 25, 'g', 500, INK)
    o.append(s_)
    o.append(data_cells(M, yb + 30, span(6), [('РЕЗУЛЬТАТ', '14 из 20'), ('ПОРОГ', '80 %'), ('НЕ ХВАТИЛО', '2 задания'), ('ПЕРЕСДАЧА', 'на паре')], t, INK, INK, 4))
    py = yb + 128
    o.append(eyebrow(M, py, 'План доработки · наряды откроются снова', t['text.secondary'], t))
    plan = [('1.2', 'Нет связи', 'Т06 кадр UART · ошибки №4, №9'), ('1.4', 'Шина молчит', 'Т05 терминаторы RS-485 · ошибки №11, №13'),
            ('1.5', 'Проверка CAN', 'Т07 120 Ом между CAN_H и CAN_L · ошибки №15, №18')]
    yy = py + 14
    for num, nm, why in plan:
        o.append(rect(M, yy, span(6), 56, t['bg.sunken']))
        o.append(rect(M, yy, 4, 56, t['warning.fill']))
        o.append(mono(M + 18, yy + 24, 'НАРЯД ' + num, 11, t['text.secondary'], 700))
        o.append(text(M + 110, yy + 25, nm, 16, 'g', 800, INK))
        o.append(text(M + 110, yy + 44, why, 12.5, 'g', 400, t['text.secondary']))
        sb, bw = status_badge(M + span(6) - 16 - 110, yy + 16, 'return', t, 'ВОЗВРАТ')
        o.append(sb.replace('x="%.2f"' % (M + span(6) - 16 - 110), 'x="%.2f"' % (M + span(6) - 16 - 110)))
        yy += 62
    s_, bw = btn(M, yy + 18, 'Начать доработку', 'primary', t, w=260, h=52, arrow=True, size=14)
    o.append(s_)
    s_, bw = btn(M + 272, yy + 18, 'К плану', 'secondary', t, h=52, icon_name='map', size=14)
    o.append(s_)
    say, sh = takt_say(cx(8), 96, span(4), 'Две ошибки про кадр UART. Начни с наряда 1.2: там порядок бит разбирается на осциллографе.', LT, state='разбор')
    o.append(say)
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 09 АКТ ВЫПОЛНЕННЫХ РАБОТ — код проверки, устная защита, основная надпись (по мотивам ГОСТ 2.104)
# =====================================================================================
def checkbox(x, y, label, t=LT, size=11, on=False):
    o = rect(x, y, 12, 12, 'none', INK, 1.2)
    if on:
        o += icon('check', x - 1, y - 1, 14, INK, 2)
    return o + text(x + 18, y + 10, label, size, 'g', 400, INK)

def title_block(x, y, w, h, t=LT):
    """основная надпись по мотивам ГОСТ 2.104 (упрощённо, для акта)."""
    o = [rect(x, y, w, h, WHITE), rect(x, y, w, h, 'none', INK, 1.6)]
    lw = w * .40
    rows = 5; rh = h / rows
    for i in range(1, rows):
        o.append(line(x, y + i * rh, x + lw, y + i * rh, INK, .7))
    cols = [0, .22, .56, .76, 1.0]
    for c in cols[1:-1]:
        o.append(line(x + lw * c, y, x + lw * c, y + h, INK, .7))
    o.append(line(x + lw, y, x + lw, y + h, INK, 1.6))
    labels = [('Изм.', 'Лист', 'Подп.', 'Дата'), ('Разраб.', 'Смирнов К.', '', '22.12'), ('Пров.', 'препод.', '', ''), ('', '', '', ''), ('Утв.', '', '', '')]
    for r_, row in enumerate(labels):
        for c_, v in enumerate(row):
            if v:
                o.append(text(x + lw * cols[c_] + 3, y + r_ * rh + rh * .68, v, 8, 'g', 500 if r_ == 0 else 400, INK))
    # правая часть
    mx = x + lw; mw = w - lw
    o.append(line(mx, y + h * .52, x + w, y + h * .52, INK, 1.6))
    o.append(mono(mx + mw / 2, y + h * .24, 'U1-047-7KQ2', 13, INK, 700, 'middle', .5))
    o.append(text(mx + mw / 2, y + h * .43, 'Акт выполненных работ · Глава 1', 10, 'g', 600, INK, 'middle'))
    sw_ = mw * .55
    o.append(line(mx + sw_, y + h * .52, mx + sw_, y + h, INK, 1.6))
    s_, n, yb = para(mx + 5, y + h * .52 + 15, 'Аттестация главы 1. Устная защита', 9, sw_ - 10, 11, 'g', 500, INK)
    o.append(s_)
    o.append(line(mx + sw_, y + h * .76, x + w, y + h * .76, INK, .7))
    for i, (k, v) in enumerate((('Лит.', 'У'), ('Лист', '1'), ('Листов', '1'))):
        cx_ = mx + sw_ + (mw - sw_) / 3 * i
        if i:
            o.append(line(cx_, y + h * .52, cx_, y + h * .76, INK, .7))
        o.append(text(cx_ + 3, y + h * .52 + 10, k, 7, 'g', 400, INK))
        o.append(mono(cx_ + 3, y + h * .52 + 22, v, 9, INK, 700, ls=0))
    o.append(text(mx + sw_ + (mw - sw_) / 2, y + h * .88, 'Петровский колледж', 8.5, 'g', 600, INK, 'middle'))
    o.append(text(mx + sw_ + (mw - sw_) / 2, y + h * .97, 'ОИТ · гр. 53-55', 8, 'g', 400, INK, 'middle'))
    return ''.join(o)

@screen('09', '09-act')
def s09():
    t = LT
    o = [header(t, 'Профиль')]
    o.append(rect(0, 61, W, H - 22 - 61, t['bg.sunken']))
    SX, SY, SWd, SHt = M, 86, span(8) + 20, 640
    o.append(rect(SX + 4, SY + 4, SWd, SHt, '#000000', op=.06))
    o.append(rect(SX, SY, SWd, SHt, WHITE))
    x0, y0, x1, y1 = SX + 30, SY + 10, SX + SWd - 10, SY + SHt - 10
    o.append(rect(x0, y0, x1 - x0, y1 - y0, 'none', INK, 1.6))
    # шапка
    s_, lw_ = logo_lockup(x0 + 14, y0 + 13, 26, t, caption=('СПб ГБПОУ «Петровский колледж»', 'Отделение информационных технологий'), csize=11.5, fg=INK, fg2=INK)
    o.append(s_)
    o.append(mono(x1 - 12, y0 + 24, 'МАСТЕРСКАЯ КСиК · 09.02.01 · ПМ.03', 10, INK, 500, 'end'))
    o.append(mono(x1 - 12, y0 + 40, 'печатная форма A4 · альбомная', 10, t['text.secondary'], 400, 'end'))
    o.append(line(x0, y0 + 52, x1, y0 + 52, INK, 1))
    o.append(text(x0 + 12, y0 + 84, 'Акт выполненных работ № U1-047-7KQ2', 22, 'g', 800, INK, ls=-.4))
    # поля
    fields = [('ФИО', 'Смирнов К.'), ('Группа', '53-55'), ('Глава', '1 · Архитектура и устройство КС'), ('Вариант', '047'), ('Дата', '22.12.2026')]
    fw = [.16, .10, .44, .12, .18]
    fx = x0 + 12; fy = y0 + 98; FW = x1 - x0 - 24
    for (k, v), ww in zip(fields, fw):
        o.append(text(fx, fy + 12, k, 9, 'g', 500, t['text.secondary']))
        o.append(text(fx, fy + 30, v, 13, 'g', 600, INK))
        o.append(line(fx, fy + 36, fx + FW * ww - 10, fy + 36, INK, .7))
        fx += FW * ww
    # таблица нарядов
    TX, TW = x0 + 12, 430
    ty = fy + 58
    hdr = [('Наряд', 0), ('Название', 46), ('Заданий', 220), ('С 1-й попытки', 282), ('Статус', 360)]
    o.append(rect(TX, ty, TW, 20, t['bg.sunken']))
    for h_, dx in hdr:
        o.append(text(TX + 6 + dx, ty + 14, h_, 9.5, 'g', 600, INK))
    rows = [('1.1', 'Что на кристалле', 7, '86 %'), ('1.2', 'Нет связи', 8, '75 %'), ('1.3', 'Плата: что куда', 8, '88 %'), ('1.4', 'Шина молчит', 6, '67 %'),
            ('1.5', 'Проверка CAN', 6, '83 %'), ('1.6', 'Развязка входа', 6, '100 %'), ('1.7', 'Сеть без интернета', 7, '71 %'), ('1.8', 'Связь за 2 км', 6, '83 %')]
    yy = ty + 20
    for num, nm, c, pc in rows:
        o.append(line(TX, yy, TX + TW, yy, t['border.default'], .8))
        o.append(mono(TX + 6, yy + 15, num, 10.5, INK, 700, ls=0))
        o.append(text(TX + 52, yy + 15, nm, 11, 'g', 400, INK))
        o.append(mono(TX + 6 + 220, yy + 15, str(c), 10.5, INK, 500, ls=0))
        o.append(mono(TX + 6 + 282, yy + 15, pc, 10.5, INK, 500, ls=0))
        o.append(mono(TX + 6 + 360, yy + 15, 'ЗАКРЫТ', 9.5, t['success.fg'], 700, ls=.3))
        yy += 21
    o.append(line(TX, yy, TX + TW, yy, INK, 1.2))
    o.append(text(TX + 6, yy + 18, 'Аттестация главы 1: 17 из 20 · 85 % · допуск от 80 %', 11.5, 'g', 700, INK))
    o.append(mono(TX + TW - 6, yy + 18, 'ДОПУСК', 10, t['state.admitted.bg'], 700, 'end', .5))
    o.append(line(TX, yy + 26, TX + TW, yy + 26, INK, 1.2))
    # код проверки + QR
    qy = yy + 44
    o.append(rect(TX, qy, 64, 64, 'none', INK, 1, '3 2'))
    o.append(mono(TX + 32, qy + 36, 'QR', 12, t['text.muted'], 700, 'middle', 0))
    o.append(text(TX + 78, qy + 14, 'Код проверки акта', 10, 'g', 500, t['text.secondary']))
    o.append(mono(TX + 78, qy + 42, '7KQ2-M4XD', 24, INK, 700, ls=1.5))
    o.append(text(TX + 78, qy + 60, 'Преподаватель вводит код в кабинете.', 10, 'g', 400, t['text.secondary']))
    # устная защита
    QX = TX + TW + 28; QW = x1 - 12 - QX
    o.append(text(QX, ty + 14, 'Устная защита · вопросы по варианту 047', 12, 'g', 700, INK))
    qs = ['Вариант 047, снимок 2: ты отметил системный агент. Какие блоки в него входят и как ты отличил его от ядер?',
          'Заявка «Нет связи»: ты нашёл причину. Что проверишь дальше, если после перекрёстки RX и TX данных всё равно нет?',
          'Твоя плата в наряде 1.3 с сокетом LGA1700. Почему в неё нельзя поставить Intel Core Ultra 200S?',
          'В твоей шине RS-485 три устройства. Покажи на схеме, где стоят терминаторы, и скажи, что будет без них.']
    yy = ty + 38
    for i, q in enumerate(qs):
        o.append(mono(QX, yy, '%d.' % (i + 1), 11, INK, 700, ls=0))
        s_, n, yb = para(QX + 20, yy, q, 11, QW - 20, 15, 'g', 400, INK, maxlines=3)
        o.append(s_)
        o.append(checkbox(QX + 20, yb + 8, 'зачтено', t, 9.5))
        o.append(checkbox(QX + 92, yb + 8, 'не зачтено', t, 9.5))
        yy = yb + 36
    # отметка преподавателя (слева внизу)
    by = y1 - 112
    o.append(text(TX, by + 50, 'Защита: зачтено / не зачтено', 11.5, 'g', 700, INK))
    o.append(text(TX, by + 72, 'Комментарий преподавателя', 9.5, 'g', 400, t['text.secondary']))
    o.append(line(TX + 156, by + 72, TX + TW - 80, by + 72, INK, .7))
    o.append(line(TX, by + 98, TX + TW - 80, by + 98, INK, .7))
    # основная надпись
    o.append(title_block(x1 - 372, y1 - 104, 372, 104, t))
    # ---- правая панель
    RX_, RW = cx(9) + 20, span(3) - 20
    o.append(eyebrow(RX_, 110, 'Акт · глава 1', t['text.secondary'], t))
    sb, bw = status_badge(RX_, 124, 'exam', t, 'ГОТОВ К ЗАЩИТЕ')
    o.append(sb)
    s_, n, yb = para(RX_, 186, 'Покажи акт преподавателю на паре. Он проверит код, задаст вопросы и отметит защиту.', 15, RW, 22, 'g', 500, INK)
    o.append(s_)
    s_, bw = btn(RX_, yb + 26, 'Печать A4', 'primary', t, w=RW, icon_name='print')
    o.append(s_)
    s_, bw = btn(RX_, yb + 80, 'Скачать PDF', 'secondary', t, w=RW, icon_name='download')
    o.append(s_)
    o.append(eyebrow(RX_, yb + 166, 'Состояния акта', t['text.secondary'], t, 11))
    sts = [('Черновик', 'появится после аттестации'), ('Готов к защите', 'сейчас'), ('Защищён', 'отметка преподавателя'), ('Не защищён', 'вернуть на доработку')]
    yy = yb + 180
    for i, (k, v) in enumerate(sts):
        o.append(line(RX_, yy, RX_ + RW, yy, t['border.default']))
        o.append(text(RX_, yy + 22, k, 13, 'g', 700 if i == 1 else 400, INK))
        o.append(text(RX_ + RW, yy + 22, v, 11, 'g', 400, t['text.secondary'], 'end'))
        if i == 1:
            o.append(rect(RX_ - 12, yy + 6, 4, 22, SKY))
        yy += 34
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 10 КАБИНЕТ ПРЕПОДАВАТЕЛЯ — таблица группы (К2)
# =====================================================================================
TEACHER = ('Преподаватель', 'ОИТ', '2 группы')

def dropdown(x, y, label, value, w, t=LT, h=36):
    o = [text(x, y - 6, label, 10.5, 'g', 600, t['text.secondary'])]
    o.append(rect(x, y, w, h, WHITE) + rect(x + .5, y + .5, w - 1, h - 1, 'none', t['border.control'], 1))
    o.append(text(x + 10, y + h / 2 + 5, value, 13.5, 'g', 600, INK))
    o.append(icon('chev', x + w - 26, y + h / 2 - 10, 20, INK, 2))
    return ''.join(o)

def toggle_chip(x, y, label, on, t=LT, ic=None, h=36):
    w = tw(label, 12.5, 'g', 600) + 24 + (22 if ic else 0)
    o = rect(x, y, w, h, INK if on else WHITE)
    o += rect(x + .5, y + .5, w - 1, h - 1, 'none', INK if on else t['border.control'], 1)
    tx = x + 12
    if ic:
        o += icon(ic, tx, y + h / 2 - 8, 16, WHITE if on else INK, 1.8); tx += 22
    o += text(tx, y + h / 2 + 5, label, 12.5, 'g', 600, WHITE if on else INK)
    return o, w

def cell_state(x, y, w, h, st, t=LT):
    """ячейка таблицы группы: статус наряда + % с первой попытки (форма + текст, не только цвет)."""
    kind, val = st
    o = []
    if kind == 'c':
        o.append(rect(x + 2, y + 3, w - 4, h - 6, t['success.subtle']))
        o.append(icon('check', x + 7, y + h / 2 - 7, 14, t['success.fg'], 2.2))
        o.append(mono(x + w - 7, y + h / 2 + 4, val, 11, t['success.fg'], 700, 'end', 0))
    elif kind == 'w':
        a, b = val.split('/')
        o.append(mono(x + 7, y + h / 2 + 1, val, 11, INK, 700, ls=0))
        # мини-полоса: контур border.control (4.9:1) + чернильная заливка — видна и без цвета (SC 1.4.11)
        o.append(rect(x + 7.5, y + h / 2 + 5.5, w - 15, 4, 'none', t['border.control'], 1))
        o.append(rect(x + 7, y + h / 2 + 5, (w - 14) * int(a) / int(b), 5, INK))
    elif kind == 'r':
        o.append(rect(x + 2, y + 3, w - 4, h - 6, t['warning.subtle']))
        o.append(icon('refresh', x + 7, y + h / 2 - 7, 14, t['warning.fg'], 2))
        o.append(mono(x + w - 7, y + h / 2 + 4, val, 11, t['warning.fg'], 700, 'end', 0))
    else:
        o.append(mono(x + w / 2, y + h / 2 + 4, '—', 11, t['text.muted'], 400, 'middle', 0))
    return ''.join(o)

@screen('10', '10-teacher-group')
def s10():
    t = LT
    o = [header(t, 'Группы', TEACHER, 'teacher')]
    o.append(mono(M, 92, 'КАБИНЕТ ПРЕПОДАВАТЕЛЯ · К2 · ТАБЛИЦА ГРУППЫ', 11.5, t['text.secondary'], 700))
    o.append(text(M - 2, 128, 'Группа 53-55 · Глава 1', 32, 'g', 800, INK, ls=-.8))
    o.append(mono(M + 420, 126, '27 студентов · онлайн 6 · обновлено 24.12.2026 19:42', 11.5, t['text.secondary'], 500))
    s_, bw = btn(W - M, 96, 'Выгрузить в журнал', 'primary', t, icon_name='download', anchor='end', h=40, size=12)
    o.append(s_)
    s_, bw2 = btn(W - M - bw - 10, 96, 'Код аттестации на пару', 'secondary', t, icon_name='key', anchor='end', h=40, size=12)
    o.append(s_)
    o.append(mono(W - M, 150, 'CSV (UTF-8, «;») · XLSX · ФИО, группа, глава, %, допуск, дата', 10, t['text.muted'], 400, 'end', 0))
    # фильтры
    fy = 182
    o.append(dropdown(M, fy, 'Группа', '53-55', 120, t))
    o.append(dropdown(M + 132, fy, 'Глава', '1 · Архитектура и устройство КС', 290, t))
    o.append(dropdown(M + 434, fy, 'Статус', 'все', 120, t))
    xx = M + 570
    c_, w_ = toggle_chip(xx, fy, 'Только с флагами', False, t, 'flag'); o.append(c_); xx += w_ + 8
    c_, w_ = toggle_chip(xx, fy, 'Только отстающие', False, t); o.append(c_); xx += w_ + 8
    sw_ = W - M - xx
    o.append(rect(xx, fy, sw_, 36, WHITE) + rect(xx + .5, fy + .5, sw_ - 1, 35, 'none', t['border.control'], 1))
    o.append(icon('search', xx + 10, fy + 9, 18, t['text.secondary'], 2))
    o.append(text(xx + 36, fy + 23, 'Поиск по ФИО', 13.5, 'g', 400, t['text.muted']))
    # таблица
    ty = 236
    cols = [('ФИО', 186), ('1.1', 72), ('1.2', 72), ('1.3', 72), ('1.4', 72), ('1.5', 72), ('1.6', 72), ('1.7', 72), ('1.8', 72),
            ('Глава', 70), ('Аттестация', 118), ('Акт', 104), ('Флаги', 70), ('Вход', 0)]
    tot = W - 2 * M
    fixed = sum(c[1] for c in cols)
    cols[-1] = ('Вход', tot - fixed)
    xs = [M]
    for c in cols:
        xs.append(xs[-1] + c[1])
    o.append(rect(M, ty, tot, 34, t['bg.sunken']))
    for i, (nm, w_) in enumerate(cols):
        o.append(text(xs[i] + 8, ty + 22, nm, 11.5, 'g', 700, INK))
    o.append(mono(xs[1] + 8, ty + 50 - 50 + 34 + 0, '', 1))
    rows = [
        ('Алексеев Д.', ['c86', 'c75', 'c90', 'c83', 'c67', 'w4/6', 'n', 'n'], '56 %', ('—', None), ('—', None), 0, '24.12'),
        ('Белова А.', ['c100', 'c88', 'c94', 'c100', 'c83', 'c100', 'c86', 'c83'], '100 %', ('90 %', 'admit'), ('защищён', 'ok'), 0, '24.12'),
        ('Васильев М.', ['c71', 'r50', 'n', 'n', 'n', 'n', 'n', 'n'], '13 %', ('—', None), ('—', None), 2, '19.12'),
        ('Гришин П.', ['c86', 'c63', 'c75', 'c67', 'c83', 'c67', 'c57', 'c67'], '100 %', ('70 %', 'fail'), ('—', None), 1, '24.12'),
        ('Дмитриева С.', ['c100', 'c88', 'c88', 'c83', 'w3/6', 'n', 'n', 'n'], '50 %', ('—', None), ('—', None), 0, '23.12'),
        ('Егоров Н.', ['w5/7', 'n', 'n', 'n', 'n', 'n', 'n', 'n'], '0 %', ('—', None), ('—', None), 0, '17.12'),
        ('Жукова В.', ['c86', 'c88', 'c81', 'c83', 'c83', 'c100', 'c71', 'c83'], '100 %', ('85 %', 'admit'), ('готов', 'wait'), 0, '24.12'),
        ('Ильин Т.', ['c71', 'c75', 'c63', 'r40', 'n', 'n', 'n', 'n'], '38 %', ('—', None), ('—', None), 3, '24.12'),
        ('Ковалёва Е.', ['c100', 'c100', 'c88', 'c100', 'c100', 'c83', 'c100', 'c100'], '100 %', ('95 %', 'admit'), ('защищён', 'ok'), 0, '22.12'),
        ('Морозов И.', ['c86', 'c75', 'w6/8', 'n', 'n', 'n', 'n', 'n'], '25 %', ('—', None), ('—', None), 0, '24.12'),
        ('Смирнов К.', ['c86', 'c75', 'c88', 'c67', 'c83', 'c100', 'c71', 'c83'], '100 %', ('85 %', 'admit'), ('готов', 'wait'), 1, '24.12'),
    ]
    rh = 34
    yy = ty + 34
    for ri, (nm, cells, ch, att, act, fl, last) in enumerate(rows):
        sel = nm.startswith('Смирнов')
        if sel:
            o.append(rect(M, yy, tot, rh, t['info.subtle']))
            o.append(rect(M, yy, 4, rh, SKY))
        o.append(line(M, yy + rh, M + tot, yy + rh, t['border.subtle']))
        o.append(text(xs[0] + 12, yy + 22, nm, 13.5, 'g', 700 if sel else 500, INK))
        for ci, cv in enumerate(cells):
            kind = cv[0]; val = cv[1:] + ('' if kind in 'wn' else '')
            o.append(cell_state(xs[1 + ci], yy, cols[1 + ci][1], rh, (kind, val), t))
        o.append(mono(xs[9] + 8, yy + 22, ch, 11.5, INK, 700, ls=0))
        av, ak = att
        if ak:
            col = {'admit': t['state.admitted.bg'], 'fail': t['error.fg']}[ak]
            o.append(mono(xs[10] + 8, yy + 22, av, 11.5, col, 700, ls=0))
            o.append(mono(xs[10] + 54, yy + 22, 'ДОПУСК' if ak == 'admit' else 'НЕТ', 9.5, col, 700, ls=.4))
        else:
            o.append(mono(xs[10] + 8, yy + 22, av, 11, t['text.muted'], 400, ls=0))
        tv, tk = act
        col = {'ok': t['success.fg'], 'wait': INK, None: t['text.muted']}[tk]
        o.append(text(xs[11] + 8, yy + 22, tv, 12.5, 'g', 600 if tk else 400, col))
        if fl:
            o.append(icon('flag', xs[12] + 8, yy + 9, 16, t['warning.fg'], 2))
            o.append(mono(xs[12] + 28, yy + 22, str(fl), 11.5, t['warning.fg'], 700, ls=0))
        o.append(mono(xs[13] + 8, yy + 22, last, 11, t['text.secondary'], 400, ls=0))
        yy += rh
    o.append(mono(M, yy + 18, 'показано 11 из 27 · ячейка: статус наряда и % с первой попытки · клик по студенту → разбор', 10.5, t['text.muted'], 400, ls=0))
    # легенда
    lx = W - M
    for lab, kind in (('не начат', 'n'), ('возврат', 'r'), ('в работе', 'w'), ('наряд закрыт', 'c')):
        lw = tw(lab, 11, 'g', 400)
        lx -= lw
        o.append(text(lx, yy + 18, lab, 11, 'g', 400, t['text.secondary']))
        lx -= 50
        o.append(cell_state(lx, yy + 4, 44, 20, (kind, '86' if kind == 'c' else ('3/6' if kind == 'w' else ('50' if kind == 'r' else ''))), t))
        lx -= 18
    # сводка типичных ошибок
    sy = yy + 36
    o.append(line(M, sy, W - M, sy, INK, 2))
    o.append(eyebrow(M, sy + 22, 'Типичные ошибки группы · К5', t['text.secondary'], t, 11))
    errs = [('1.3 · Слоты M.2 под радиаторами', '14 из 27', 'разъёмы SATA (9), слот PCIe x1 (4)'),
            ('1.1 · Разметка кристалла', '11 из 27', 'путают кэш L2 и L3 (8)'),
            ('1.2 · Нет связи', '8 из 27', '«заменить модуль» без осмотра RX/TX (6)')]
    ew = (W - 2 * M - 230) / 3
    for i, (k, n, v) in enumerate(errs):
        ex = M + 230 + i * ew
        o.append(text(ex, sy + 22, k, 13, 'g', 700, INK))
        o.append(mono(ex + ew - 20, sy + 22, n, 11, t['error.fg'], 700, 'end', 0))
        o.append(text(ex, sy + 40, v, 11.5, 'g', 400, t['text.secondary']))
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 11 КАБИНЕТ — разбор одного студента: где именно ошибся (К3 + К4)
# =====================================================================================
@screen('11', '11-teacher-student')
def s11():
    t = LT
    o = [header(t, 'Группы', TEACHER, 'teacher')]
    o.append(mono(M, 92, '← ГРУППА 53-55 · ГЛАВА 1 · К4 РАЗБОР ПОПЫТКИ', 11.5, t['text.secondary'], 700))
    o.append(text(M - 2, 128, 'Смирнов К.', 32, 'g', 800, INK, ls=-.8))
    o.append(mono(M + 196, 126, 'smirnov.ka.53 · вариант 047 · банк 2027.1 · аттестация 85 % · защита не проведена', 11.5, t['text.secondary'], 500, ls=0))
    xr = W - M
    for lab, kind, ic in (('Отметить защиту', 'primary', 'check'), ('Сменить вариант', 'secondary', 'refresh'), ('Сбросить наряд', 'danger', 'reset')):
        s_, bw = btn(xr, 150, lab, kind, t, h=36, icon_name=ic, size=11, anchor='end', pad=12)
        o.append(s_); xr -= bw + 8
    # ---- слева: ошибки студента
    LX, LW = M, span(3)
    y0 = 206
    o.append(eyebrow(LX, y0, 'Ошибки студента · глава 1', t['text.secondary'], t))
    items = [('НАРЯД 1.3 · ЗАДАНИЕ 4 · Т02', 'Клик в K06: разъёмы SATA. Нужно: 3 крышки радиаторов M.2 (4 слота).', 'попытка 2: верно', True),
             ('НАРЯД 1.2 · ЗАДАНИЕ 6 · Т08', 'Осмотрено: питание, скорость. Не осмотрено: RX, TX. Вывод «заменить модуль».', 'неверно · возврат', False),
             ('НАРЯД 1.2 · ЗАДАНИЕ 3 · Т06', 'Кадр UART: ввёл 0x82, верно 0x41. Читал биты старшим вперёд.', 'попытка 2: верно', False),
             ('АТТЕСТАЦИЯ · ГЛАВА 1', '17 из 20 · 85 %. Ошибки: №4, №11, №18.', 'допуск получен', False)]
    yy = y0 + 14
    for k, v, st, sel in items:
        lines_ = wrap(v, 12.5, LW - 28, 'g', 400)
        hh = 54 + len(lines_) * 17
        o.append(rect(LX, yy, LW, hh, t['info.subtle'] if sel else WHITE))
        o.append(rect(LX + .5, yy + .5, LW - 1, hh - 1, 'none', t['border.strong'] if sel else t['border.default'], 2 if sel else 1))
        if sel:
            o.append(rect(LX, yy, 4, hh, SKY))
        o.append(mono(LX + 14, yy + 20, k, 10.5, INK, 700, ls=.1))
        s_, n, yb = para(LX + 14, yy + 40, v, 12.5, LW - 28, 17, 'g', 400, INK)
        o.append(s_)
        o.append(mono(LX + 14, yb + 20, st, 10.5, t['text.secondary'], 500, ls=0))
        yy += hh + 8
    # флаг
    o.append(rect(LX, yy + 4, LW, 70, t['warning.subtle']))
    o.append(icon('flag', LX + 12, yy + 16, 16, t['warning.fg'], 2))
    o.append(mono(LX + 34, yy + 29, 'ФЛАГ · 23.12 14:07 · НАРЯД 1.5', 10.5, t['warning.fg'], 700, ls=0))
    s_, n, yb = para(LX + 12, yy + 50, '6 ответов подряд быстрее 3 секунд. Проверить на паре.', 12.5, LW - 24, 17, 'g', 500, INK)
    o.append(s_)
    # ---- разбор попытки
    MX = cx(3) + 20; MW = W - M - MX
    o.append(line(MX - 20, 196, MX - 20, H - 40, t['border.default']))
    o.append(mono(MX, y0, 'НАРЯД 1.3 «ПЛАТА: ЧТО КУДА» · ЗАДАНИЕ 4 ИЗ 8 · Т02 · ВАРИАНТ 047 · ТРЕНИРОВКА', 10.5, t['text.secondary'], 700, ls=0))
    o.append(text(MX, y0 + 28, 'Отметь все слоты M.2 (они могут быть под радиаторами).', 18, 'g', 700, INK))
    # вкладки попыток
    tx_ = MX; ty_ = y0 + 42
    for lab, on in (('Попытка 1 · неверно', True), ('Попытка 2 · верно', False)):
        w_ = tw(lab, 12.5, 'g', 600) + 28
        o.append(rect(tx_, ty_, w_, 32, INK if on else WHITE) + rect(tx_ + .5, ty_ + .5, w_ - 1, 31, 'none', INK, 1))
        o.append(text(tx_ + 14, ty_ + 21, lab, 12.5, 'g', 600, WHITE if on else INK))
        tx_ += w_ - 1
    o.append(icon('arrow', MX + MW - 18, ty_ + 8, 16, INK, 2))
    o.append(text(MX + MW - 24, ty_ + 21, 'следующая', 12, 'g', 600, INK, 'end'))
    o.append(text(MX + MW - 110, ty_ + 21, 'предыдущая', 12, 'g', 600, INK, 'end'))
    o.append(icon('arrow_l', MX + MW - 210, ty_ + 8, 16, INK, 2))
    # фото как видел студент
    PX, PY, PW, PH = MX + 14, ty_ + 48, 530, 318
    o.append(rect(PX - 22, PY - 18, PW + 30, PH + 26, D['photo.mat']))
    o.append(photo(PX, PY, PW, PH, 'плата варианта 047, как видел студент', DT, 'ожидает загрузки', 'tl', slot='board-atx', fit='contain', screen_id='11'))
    IX, IY, IW, IH = photo_box('board-atx', PX, PY, PW, PH, 'contain')
    o.append(coord_frame(IX, IY, IW, IH, 12, 8, DT, '#B6B7BF', 8.5))
    def P(fx, fy):
        return IX + IW * fx, IY + IH * fy
    for key in ('m2_1', 'm2_2', 'm2_34'):   # верные зоны — крышки радиаторов M.2 (видит только преподаватель)
        a_, b_, c_, d_ = ATX[key]
        x, y = P(a_, b_)
        o.append(zone_rect(x, y, IW * c_, IH * d_, 'correct', dashed=True))
    for key, side in (('m2_1', 'l'), ('m2_2', 'l'), ('m2_34', 'l')):
        a_, b_, c_, d_ = ATX[key]
        x, y = P(a_, b_)
        lb, lw = annot_label(IX - 30, y + IH * d_ / 2 - 9 + {'m2_2': -8, 'm2_34': 8}.get(key, 0), ATX_SHORT[key], 'correct', 9.5, anchor='end')
        o.append(lb)
    a_, b_, c_, d_ = ATX['sata']
    zx, zy = P(a_, b_)
    o.append(zone_rect(zx, zy, IW * c_, IH * d_, 'wrong'))
    x, y = P(a_ + c_ / 2, b_ + d_ / 2)
    o.append(click_marker(x, y, 1, 'wrong'))
    c1 = cell_name(a_ + c_ / 2, b_ + d_ / 2)
    lb, lw = annot_label(IX + IW + 10, zy + 2, '1 · %s · SATA' % c1, 'wrong', 10)
    o.append(lb)
    lb, lw = annot_label(IX + IW + 10, zy + 26, '6 с · 100 %', 'wrong', 10)
    o.append(lb)
    o.append(credit(PX, PY + PH + 26, PW, LT, 'Автор', 'Лицензия', 'Источник', slot='board-atx'))
    # таблица «выбрал / верно»
    KX = PX + PW + 28; KW = MX + MW - KX
    rows = [('Выбрал', 'K06 · разъёмы SATA', 'error.fg'), ('Нужно', '3 крышки M.2 (4 слота)', 'success.fg'), ('Код ошибки', 'E-MB-12 · SATA вместо M.2', None),
            ('Подсказки ТАКТ', 'ступень 1 из 3', None), ('Справочник', 'не открывал', None), ('Время', 'показ 10:41:05', None),
            ('', 'первое действие 6 с · ответ 21 с', None), ('Масштаб', '100 % · полный экран: нет', None)]
    yy = PY - 10
    for k, v, c in rows:
        if k:
            o.append(line(KX, yy, KX + KW, yy, t['border.default']))
        o.append(text(KX, yy + 22, k, 11.5, 'g', 600, t['text.secondary']))
        o.append(text(KX + 110, yy + 22, v, 12.5, 'g', 700 if c else 400, t[c] if c else INK))
        yy += 32 if k else 24
    # лента времени
    ly = PY + PH + 56
    o.append(eyebrow(MX, ly, 'Лента времени · попытки 1 и 2', t['text.secondary'], t, 11))
    tlx, tlw, tly = MX, MW, ly + 34
    o.append(line(tlx, tly, tlx + tlw, tly, INK, 2))
    # в интерфейсе — только токены UI (error.fg / success.fg / индиго); annot.* остаются на фото (замечание цветовика 9, 11)
    ev = [(0, 'показ', INK), (6, 'клик 1 · K06', t['error.fg']), (21, 'Проверить', INK), (25, 'ТАКТ 1', INDIGO),
          (29, 'клик 2 · E05', t['success.fg']), (33, 'клик 3 · G06', t['success.fg']), (37, 'клик 4 · G07', t['success.fg']),
          (41, 'верно', t['success.fg'])]
    for sec, lab, c in ev:
        x = tlx + tlw * sec / 41.0
        o.append(rect(x - 1.5, tly - 7, 3, 14, c))
        o.append(mono(x, tly - 12, '%d с' % sec, 9.5, t['text.secondary'], 500, 'end' if sec == 41 else ('start' if sec == 0 else 'middle'), 0))
        if c == t['error.fg']:
            o.append(icon('cross', x - 5, tly + 30, 10, c, 1.8))
        elif c == t['success.fg'] and sec != 41:
            o.append(icon('check', x - 5, tly + 30, 10, c, 1.8))
        o.append(text(x, tly + 24, lab, 11, 'g', 600, c, 'middle' if 0 < sec < 41 else ('start' if sec == 0 else 'end')))
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 12 ПРОФИЛЬ — паспорт стажёра, разряд, «Атлас» (коллекция), история актов
# =====================================================================================
def atlas_card(x, y, w, h, name, where, cat, state, t=LT, slot=None):
    o = []
    ph = 104
    if state == 'locked':
        o.append(rect(x, y, w, h, t['bg.sunken']))
        o.append(rect(x + .5, y + .5, w - 1, h - 1, 'none', t['border.default'], 1, '4 3'))
        o.append(icon('lock', x + w / 2 - 10, y + ph / 2 - 14, 20, t['text.muted'], 2))
        o.append(mono(x + w / 2, y + ph / 2 + 22, cat.upper(), 10, t['text.secondary'], 700, 'middle', .4))
        s_, n, yb = para(x + 12, y + ph + 26, 'Откроется: ' + where, 12, w - 24, 16, 'g', 400, t['text.secondary'], maxlines=2)
        o.append(s_)
        return ''.join(o)
    o.append(rect(x, y, w, h, WHITE) + rect(x + .5, y + .5, w - 1, h - 1, 'none', t['border.default'], 1))
    o.append(photo(x, y, w, ph, cat, LT, '', 'none', slot=slot, fit='cover', screen_id='12'))
    if not has_photo(slot):
        o.append(mono(x + 8, y + 18, 'ФОТО · ' + cat, 9.5, t['text.secondary'], 700, ls=0))
        if slot:
            o.append(mono(x + 8, y + 32, 'слот ' + slot, 9, t['text.secondary'], 400, ls=0))
    if state == 'new':
        c_, cw_ = chip(x + w - 60, y + 8, 'НОВАЯ', INK, SKY, None, 10, 20, 'e', 700, 8, ls=.8)
        o.append(c_)
    s_, n, yb = para(x + 12, y + ph + 24, name, 15, w - 24, 18, 'g', 800, INK, maxlines=2)
    o.append(s_)
    o.append(text(x + 12, yb + 20, 'встретился: ' + where, 11.5, 'g', 400, t['text.secondary']))
    cl = credit_line(slot)
    if cl:
        cs = '%s, %s' % (cl[1], cl[2])
        while tw(cs, 9, 'm', 400) > w - 24 and len(cs) > 4:
            cs = cs[:-2] + '…'
        o.append(mono(x + 12, y + h - 10, cs, 9, t['text.muted'], 400, ls=0))
    else:
        o.append(mono(x + 12, y + h - 10, 'Автор · Лицензия · Источник', 9, t['text.muted'], 400, ls=0))
    return ''.join(o)

@screen('12', '12-profile-atlas')
def s12():
    t = LT
    o = [header(t, 'Профиль')]
    LX, LW = M, span(3)
    o.append(eyebrow(LX, 100, 'Паспорт стажёра', t['text.secondary'], t))
    o.append(text(LX, 132, 'Смирнов К.', 28, 'g', 800, INK, ls=-.6))
    o.append(mono(LX, 154, 'smirnov.ka.53 · группа 53-55', 11.5, t['text.secondary'], 400, ls=0))
    o.append(line(LX, 174, LX + LW, 174, t['border.default']))
    o.append(rank_block(LX, 202, LW, t))
    o.append(line(LX, 354, LX + LW, 354, t['border.default']))
    stats = [('Нарядов закрыто', '10'), ('С первой попытки', '81 %'), ('Атлас', '23 из 140'), ('Лучшая серия', '7')]
    for i, (k, v) in enumerate(stats):
        r_, c_ = divmod(i, 2)
        xx = LX + c_ * (LW / 2); yy = 378 + r_ * 66
        o.append(mono(xx, yy, k.upper(), 9.5, t['text.secondary'], 700, ls=.4))
        o.append(text(xx, yy + 32, v, 26, 'g', 800, INK, ls=-.6))
    o.append(line(LX, 518, LX + LW, 518, t['border.default']))
    o.append(eyebrow(LX, 546, 'Настройки', t['text.secondary'], t))
    for i, (lab, ic) in enumerate((('Сменить пароль', 'key'), ('Крупный текст · +25 %', 'text'), ('Анимация: вкл', 'motion'), ('Тема: светлая', 'eye'))):
        yy = 562 + i * 40
        o.append(rect(LX, yy, LW, 34, WHITE) + rect(LX + .5, yy + .5, LW - 1, 33, 'none', t['border.default'], 1))
        o.append(icon(ic, LX + 10, yy + 8, 18, INK, 1.8))
        o.append(text(LX + 38, yy + 22, lab, 13, 'g', 600, INK))
        o.append(icon('chev', LX + LW - 28, yy + 7, 20, INK, 2) if False else icon('arrow', LX + LW - 28, yy + 8, 18, INK, 1.8))
    # ---- Атлас
    AX = cx(3) + 24; AW = W - M - AX
    o.append(line(AX - 24, 84, AX - 24, H - 40, t['border.default']))
    o.append(eyebrow(AX, 100, 'Атлас · коллекция реальных объектов', t['text.secondary'], t))
    o.append(text(AX - 2, 136, 'Атлас', 34, 'g', 900, INK, ls=-1))
    o.append(text(AX + 116, 134, '23 из 140 карточек', 18, 'g', 700, t['text.secondary']))
    xx = AX + AW
    for lab, on in reversed([('Все', True), ('Сокеты', False), ('Кристаллы', False), ('Разъёмы', False), ('Платы МК', False), ('Накопители', False)]):
        w_ = tw(lab, 12, 'g', 600) + 22
        xx -= w_
        o.append(rect(xx, 112, w_, 30, INK if on else WHITE) + rect(xx + .5, 112.5, w_ - 1, 29, 'none', INK if on else t['border.control'], 1))
        o.append(text(xx + 11, 132, lab, 12, 'g', 600, WHITE if on else INK))
        xx -= 6
    cards = [('Сокет LGA1700', 'наряд 1.3', 'сокет', 'new', 'socket-lga1700'), ('Модуль памяти DIMM', 'наряд 1.3', 'память', 'open', 'atlas-dimm'),
             ('SSD M.2 NVMe, ключ M', 'наряд 1.3', 'накопитель', 'open', 'atlas-m2'), ('Arduino Uno', 'наряд 1.2', 'плата МК', 'open', 'atlas-arduino'),
             ('Задняя панель I/O', 'наряд 1.3', 'разъём', 'open', 'atlas-backpanel'), ('Разъём RJ-45', 'наряд 1.7', 'разъём', 'locked', 'atlas-rj45'),
             ('Мультиметр', 'наряд 1.2', 'прибор', 'open', 'atlas-multimeter'), ('Кристалл GPU', 'наряд 1.1', 'кристалл', 'locked', None)]
    cw_ = (AW - 3 * 14) / 4; ch_ = 206
    for i, (nm, wh, cat, st, sl) in enumerate(cards):
        r_, c_ = divmod(i, 4)
        o.append(atlas_card(AX + c_ * (cw_ + 14), 160 + r_ * (ch_ + 14), cw_, ch_, nm, wh, cat, st, t, sl))
    # история актов
    hy = 160 + 2 * (ch_ + 14) + 14
    o.append(eyebrow(AX, hy, 'История актов', t['text.secondary'], t, 11))
    acts = [('U1-047-7KQ2', 'Глава 1 · Архитектура и устройство КС', '85 %', 'готов к защите', '22.12.2026'),
            ('—', 'Глава 2 · Подбор, сборка и первичное обслуживание', '—', 'после аттестации', '—')]
    yy = hy + 12
    for code, nm, pc, st, d in acts:
        o.append(line(AX, yy, AX + AW, yy, INK, 1.5))
        o.append(mono(AX, yy + 24, code, 12, INK, 700, ls=.3))
        o.append(text(AX + 130, yy + 24, nm, 13.5, 'g', 600, INK))
        o.append(mono(AX + 470, yy + 24, pc, 12, INK, 700))
        o.append(text(AX + 540, yy + 24, st, 13, 'g', 400, t['text.secondary']))
        o.append(mono(AX + AW, yy + 24, d, 11.5, t['text.secondary'], 400, 'end'))
        o.append(line(AX, yy + 38, AX + AW, yy + 38, t['border.default']))
        yy += 38
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 13–14 ТЕЛЕФОН 390×844
# =====================================================================================
PW_, PH_ = 390, 844
PM = 16
def phone_header(t, title='МАСТЕРСКАЯ КСиК'):
    dark = t['name'] == 'dark'
    o = [rect(0, 0, PW_, 4, SKY), rect(0, 4, PW_, 48, t['bg.sunken'] if dark else WHITE), line(0, 52, PW_, 52, t['border.default'])]
    # логотип h=24 → u≈10: 16−10 > 4, 40+10 < 52
    s_, lw_, u_ = logo(PM, 16, 24, 'white' if dark else 'color')
    o.append(s_)
    lx_ = PM + lw_ + u_
    o.append(line(lx_, 18, lx_, 38, t['border.default']))
    o.append(text(lx_ + 10, 26, title, 11, 'e', 700, t['text.primary'], ls=.8))
    o.append(mono(lx_ + 10, 41, 'ОИТ · 09.02.01', 10, t['text.secondary'], 400, ls=.2))
    s_, bw = btn(PW_ - PM, 10, 'Меню', 'secondary', t, h=34, icon_name='list', size=11, anchor='end', pad=10)
    o.append(s_)
    return ''.join(o)

@screen('13', '13-phone-task', PW_, PH_)
def s13():
    t = DT
    o = [phone_header(t)]
    o.append(mono(PM, 74, 'НАРЯД 1.3 · ЗАДАНИЕ 4 ИЗ 8', 11, t['text.secondary'], 700))
    o.append(mono(PW_ - PM, 74, 'вернётся: 1', 10.5, t['warning.fg'], 700, 'end'))
    o.append(progress(PM, 84, PW_ - 2 * PM, 0, t, 6, ['ok', 'ok', 'ok', 'ret', 'now', 'todo', 'todo', 'todo']))
    PX, PY, PW, PH = 0, 102, PW_, 260
    FOC = (.5, .67)
    o.append(photo(PX, PY, PW, PH, 'плата ATX, вид сверху', t, '', 'none', slot='board-atx', fit='cover', focus=FOC, screen_id='13'))
    cm = cover_map('board-atx', PW, PH, FOC)
    def P(fx, fy):
        u, v = cm(fx, fy)
        return PX + PW * u, PY + PH * v
    def Z(key):
        a_, b_, c_, d_ = ATX[key]
        x0, y0 = P(a_, b_); x1, y1 = P(a_ + c_, b_ + d_)
        return x0, y0, x1 - x0, y1 - y0
    hx, hy, hw, hh = Z('hint')
    o.append(dim_except(PX, PY, PW, PH, hx, hy, hw, hh, .8))
    o.append(zone_rect(hx, hy, hw, hh, 'hint', dashed=True))
    zx, zy, zw, zh = Z('sata')
    o.append(zone_rect(zx, zy, zw, zh, 'wrong'))
    o.append(click_marker(zx + zw / 2, zy + zh / 2, 1, 'wrong'))
    gx, gy, gw, gh = Z('m2_2')
    o.append(zone_rect(gx, gy, gw, gh, 'correct'))
    o.append(dot_marker(gx + gw / 2, gy + gh / 2, 2, 'correct'))
    lb, lw = annot_label(hx, hy - 24, 'ЗОНА ПОИСКА', 'hint', 10)
    o.append(lb)
    if not has_photo('board-atx'):
        o.append(mono(PM, PY + 20, 'ФОТО · слот board-atx · ожидает загрузки', 10, '#D2D3D9', 700))
    # инструменты под фото
    ty = PY + PH + 8
    o.append(rect(PM, ty, 150, 36, t['surface.default']))
    o.append(text(PM + 10, ty + 23, 'ЗУМ', 10.5, 'e', 700, t['text.secondary'], ls=.8))
    o.append(rect(PM + 44, ty + 6, 24, 24, 'none', '#92939D', 1) + icon('minus', PM + 48, ty + 10, 16, WHITE, 2))
    o.append(mono(PM + 97, ty + 23, '100 %', 11, WHITE, 700, 'middle', 0))
    o.append(rect(PM + 122, ty + 6, 24, 24, 'none', '#92939D', 1) + icon('plus', PM + 126, ty + 10, 16, WHITE, 2))
    s_, bw = btn(PW_ - PM, ty, 'На весь экран', 'secondary', t, h=36, icon_name='full', size=10.5, anchor='end', pad=10)
    o.append(s_)
    o.append(credit(PM, ty + 56, PW_ - 2 * PM, t, size=9.5, slot='board-atx'))
    # условие
    s_, n, yb = para(PM, ty + 90, 'Отметь все слоты M.2 (они могут быть под радиаторами).', 19, PW_ - 2 * PM, 24, 'g', 700, t['text.primary'], -.2)
    o.append(s_)
    o.append(text(PM, yb + 24, 'Их может быть несколько. Отметь каждый.', 13.5, 'g', 400, t['text.secondary']))
    o.append(icon('cross', PM, yb + 40, 14, t['error.fg'], 2.2))
    o.append(mono(PM + 20, yb + 52, '1 · не то: разъёмы SATA', 11.5, t['error.fg'], 700, ls=0))
    o.append(icon('check', PM + 196, yb + 40, 14, t['success.fg'], 2.2))
    o.append(mono(PM + 216, yb + 52, '2 · засчитано', 11.5, t['success.fg'], 700, ls=0))
    say, sh = takt_say(PM, yb + 70, PW_ - 2 * PM, 'Слоты M.2 здесь под радиаторами: ищи крышки с надписью «M.2».', t,
                       link='Лекция 1.3, п. 4', state='подсказка 2 из 3', size=12, lh=18, pointer_dot=True)
    o.append(say)
    # нижняя панель
    by = PH_ - 76
    o.append(rect(0, by - 12, PW_, 88, t['bg.sunken']) + line(0, by - 12, PW_, by - 12, t['border.default']))
    s_, bw = btn(PM, by, 'Справочник', 'secondary', t, w=146, h=48, icon_name='book', size=11.5, pad=12)
    o.append(s_)
    s_, bw = btn(PW_ - PM, by, 'Проверить', 'primary', t, w=PW_ - 2 * PM - 154, h=48, arrow=True, size=13, anchor='end')
    o.append(s_)
    o.append(text(PW_ / 2, PH_ - 12, 'Сбросить отметки · Сохранить и выйти', 11, 'g', 600, t['text.link'], 'middle'))
    return doc(PW_, PH_, ''.join(o), t['bg.canvas'])

@screen('14', '14-phone-map', PW_, PH_)
def s14():
    t = LT
    o = [phone_header(t)]
    o.append(eyebrow(PM, 82, 'План здания', t['text.secondary'], t, 11))
    o.append(text(PM - 1, 112, 'Сервисный центр ОИТ', 26, 'g', 900, INK, ls=-.8))
    o.append(mono(PM, 134, 'Смирнов К. · разряд 3 · вариант 047', 11, t['text.secondary'], 400, ls=0))
    # мини-план
    X0, Y0, GW, GH = PM + 18, 168, (PW_ - 2 * PM - 18) / 12, 18
    o.append(coord_frame(X0, Y0, GW * 12, GH * 6, 12, 6, t, t['text.muted'], 8, ticks=False))
    o.append(hatch_def('plock', t['state.locked.bg'], t['border.default'], 6, 1))
    def R(c, r, cw, rh):
        return X0 + GW * c, Y0 + GH * r, GW * cw, GH * rh
    rooms = [(R(0, 0, 4, 3), SKY, 'U1'), (R(4, 0, 4, 3), 'url(#plock)', 'U2'), (R(8, 0, 4, 2), 'url(#plock)', 'U3'),
             (R(8, 2, 2, 1), WHITE, 'U4'), (R(10, 2, 2, 1), WHITE, 'U5')] + \
            [(R(c, 4, 2, 2), WHITE, 'U%d' % (6 + i)) for i, c in enumerate(range(0, 12, 2))]
    for (x, y, w, h), f, lab in rooms:
        o.append(rect(x, y, w, h, f) + rect(x, y, w, h, 'none', INK, 2))
        if f == WHITE:
            o.append(rect(x + 3, y + 3, w - 6, h - 6, 'none', t['state.soon.border'], .8, '2 3'))
        o.append(mono(x + 4, y + 12, lab, 8.5, INK if lab in ('U1', 'U2', 'U3') else t['text.secondary'], 700, ls=0))
    o.append(mono(X0 + GW * 6, Y0 + GH * 3.5 + 3, 'КОРИДОР', 8, t['text.muted'], 500, 'middle', 1))
    # список глав
    y = Y0 + GH * 6 + 24
    # U1
    o.append(rect(PM, y, PW_ - 2 * PM, 128, SKY))
    o.append(mono(PM + 14, y + 22, 'U1 · ГЛАВА 1 · В РАБОТЕ', 10.5, INK, 700))
    o.append(text(PM + 14, y + 48, 'Архитектура и устройство КС', 19, 'g', 800, INK, ls=-.3))
    o.append(text(PM + 12, y + 94, '25 %', 40, 'g', 900, INK, ls=-1.5))
    o.append(text(PM + 112, y + 80, '2 из 8 нарядов закрыто', 13, 'g', 600, INK))
    o.append(text(PM + 112, y + 97, 'Лаборатория схемотехники', 12, 'g', 400, INK))
    o.append(progress(PM + 14, y + 110, PW_ - 2 * PM - 28, 0, t, 6, ['ok', 'ok', 'now'] + ['todo'] * 5, poster=True))
    y += 140
    for num, nm, note in (('U2 · ГЛАВА 2', 'Подбор, сборка и первичное обслуживание', 'после допуска по главе 1'), ('U3 · ГЛАВА 3', 'Серверы, сети, ЦОД', 'после допуска по главе 2')):
        lines_ = wrap(nm, 16, PW_ - 2 * PM - 28, 'g', 800)
        hh = 64 + 20 * len(lines_)
        o.append(rect(PM, y, PW_ - 2 * PM, hh, 'url(#plock)') + rect(PM + .5, y + .5, PW_ - 2 * PM - 1, hh - 1, 'none', INK, 1.5))
        o.append(mono(PM + 14, y + 22, num, 10.5, t['text.secondary'], 700))
        o.append(icon('lock', PW_ - PM - 30, y + 10, 16, t['text.secondary'], 2))
        s_, n, yb = para(PM + 14, y + 46, nm, 16, PW_ - 2 * PM - 28, 20, 'g', 800, INK)
        o.append(s_)
        o.append(text(PM + 14, yb + 22, 'Закрыто: ' + note, 12, 'g', 400, t['text.secondary']))
        y += hh + 10
    o.append(rect(PM, y, PW_ - 2 * PM, 40, WHITE) + rect(PM + .5, y + .5, PW_ - 2 * PM - 1, 39, 'none', t['state.soon.border'], 1, '2 4') + icon('clock', PW_ - PM - 30, y + 12, 16, t['state.soon.fg'], 1.6))
    assert y + 40 < PH_ - 128, 'список глав наезжает на кнопку'
    o.append(text(PM + 14, y + 25, 'Главы 4–11 · ведёт другой преподаватель · скоро', 12, 'g', 600, t['text.secondary']))
    # таб-бар + продолжить
    by = PH_ - 124
    s_, bw = btn(PM, by, 'Продолжить наряд 1.3', 'primary', t, w=PW_ - 2 * PM, h=48, arrow=True, size=12.5)
    o.append(s_)
    ty = PH_ - 68
    o.append(rect(0, ty, PW_, 68, WHITE) + line(0, ty, PW_, ty, t['border.default']))
    for i, (lab, ic) in enumerate((('План', 'map'), ('Атлас', 'atlas'), ('Профиль', 'user'))):
        cxp = PW_ / 6 * (2 * i + 1)
        on = i == 0
        o.append(icon(ic, cxp - 11, ty + 12, 22, INK if on else t['text.secondary'], 2))
        o.append(text(cxp, ty + 52, lab.upper(), 10.5, 'e', 700, INK if on else t['text.secondary'], 'middle', .8))
        if on:
            o.append(rect(cxp - 30, ty, 60, 3, INK))
    return doc(PW_, PH_, ''.join(o))


# =====================================================================================
# 16 ОБЛОЖКА ПРОЕКТА — момент C, для показа заказчику
# =====================================================================================
@screen('16', '16-cover')
def s16():
    """обложка проекта: мотив «320» — цифры 09 · 02 · 01 внахлёст и за край, ч/б вырезка поверх, два цвета."""
    t = LT
    F = t['poster.field']; K = t['poster.ink']
    o = [rect(0, 0, W, H, F)]
    TB = H - 48                     # верх бегущей строки
    # цифры специальности — каскадом справа, за верхний, правый и нижний край
    S = 330   # лесенка 09 → 02 → 01 слева-сверху вправо-вниз, строки внахлёст на ~10 px
    # переплетение (правка ГЛАВНОГО): процессор i7-12700K, повёрнут на 13°, ч/б, ≈61 % высоты экрана, стоит
    # от бегущей строки. Верх «02» — за процессором, низ «02» (от y 318) проходит перед ним; «09», «01» — фон.
    back = [('09', cx(5) + 60, 200, S, -12), ('02', cx(7) + 34, 430, S, -12), ('01', cx(9) + 8, 660, S, -12)]
    front = [('02', cx(7) + 34, 430, S, -12)]
    cut_s, cut_w = cutout_at(566, TB, 470, 'cpu-tilt', '16')
    o.append(poster_weave(back, cut_s, front, K, (0, 0, W, TB), (0, 318, W, 120)))
    # координатная рамка (только слева, логотип в срыв не попадает)
    o.append(line(M, 46, cx(5) - 8, 46, K, 1))
    o.append(coord_frame(M, 46, cx(5) - 8 - M, 640, 5, 1, t, K, 10, left=False))
    # логотип: на цветном фоне — одноцветный белый (брендбук с. 4); h=48 → охранное поле ≈20
    s_, lw_, u_ = logo(M, 72, 48, 'white')
    o.append(s_)
    o.append(mono(M, 72 + 48 + u_ + 16, 'ОТДЕЛЕНИЕ ИНФОРМАЦИОННЫХ ТЕХНОЛОГИЙ · 09.02.01', 11, K, 700))
    # заголовок — жирный гротеск капсом
    for i, l in enumerate(('МАСТЕРСКАЯ', 'КСиК')):
        o.append(text(M - 4, 262 + i * 74, l, 72, 'g', 900, K, ls=-2.4))
    o.append(text(M, 392, 'Техпаспорт, который играет', 22, 'g', 800, K, ls=-.4))
    s_, n, yb = para(M, 430, 'Сайт-игра для студентов специальности 09.02.01 «Компьютерные системы и комплексы». ПМ.03: техническое обслуживание и ремонт.', 15, span(4) + 30, 22, 'g', 500, K, maxlines=3)
    o.append(s_)
    cells = [('A', 'Чертёж', 'светлая система'), ('B', 'Ночная смена', 'тёмная сцена фото'), ('C', 'Плакат', 'моменты успеха')]
    cy_ = yb + 46; cw_ = (span(4) + 30) / 3
    for i, (k_, nm, sub) in enumerate(cells):
        x = M + i * cw_
        o.append(line(x, cy_ - 12, x + cw_ - 12, cy_ - 12, K, 2))
        o.append(mono(x, cy_ + 6, k_, 12, K, 700))
        o.append(text(x, cy_ + 30, nm, 16, 'g', 800, K, ls=-.3))
        o.append(text(x, cy_ + 49, sub, 12, 'g', 500, K))
    o.append(rect(M, cy_ + 72, 110, 28, K))
    o.append(takt_glyph(M + 10, cy_ + 79, 28, 13, F, 2.5))
    o.append(mono(M + 48, cy_ + 91, 'ТАКТ', 12, F, 700, ls=1))
    o.append(text(M + 122, cy_ + 91, 'маскот: говорит и указывает на ошибку', 13, 'g', 600, K))
    o.append(poster_flag(M, TB - 78, ['ЭТАП 3 · ПОЛНЫЙ ДИЗАЙН · 22.12.2026', 'ПЕТРОВСКИЙ КОЛЛЕДЖ · САНКТ-ПЕТЕРБУРГ'], K, 11))
    if has_photo('cutout'):
        o.append(credit(M, TB - 12, span(5), t, size=9, slot='cutout', fill=K))
    # бегущая строка
    o.append(ticker(TB, 'МАСТЕРСКАЯ КСиК   ·   СЕРВИСНЫЙ ЦЕНТР ОИТ   ·   НАРЯДЫ ДО 100 %   ·   РЕАЛЬНЫЕ ПЛАТЫ   ·   ДОПУСК ОТ 80 %', t, 48, 16, t['marquee.bg'], t['marquee.fg'], 0, W, 30))
    o.append(pause_btn(W - M, H - 36, t, t['marquee.bg'], t['marquee.fg']))
    return doc(W, H, ''.join(o), F)


# =====================================================================================
# 17 ВХОД В АТТЕСТАЦИЮ ПО КОДУ ПРЕПОДАВАТЕЛЯ (S09/S10) — система A «Чертёж»
# =====================================================================================
def code_cells(x, y, chars, n=6, cw=58, ch=72, gap=10, t=LT, focus_i=None, sep_after=3):
    o = []
    xx = x
    for i in range(n):
        if i == sep_after:
            o.append(rect(xx + 2, y + ch / 2 - 1.5, 12, 3, t['text.secondary'])); xx += 16 + gap - 10
        on = i == focus_i
        o.append(rect(xx, y, cw, ch, t['surface.default']))
        o.append(rect(xx + (1 if not on else 1), y + 1, cw - 2, ch - 2, 'none', t['focus.ring'] if on else t['border.control'], 2 if on else 1))
        if on:
            o.append(rect(xx - 3, y - 3, cw + 6, ch + 6, 'none', t['focus.ring'], 1.5, op=.35))
            o.append(rect(xx + cw / 2 - 1, y + 18, 2, ch - 36, t['text.primary']))
        if i < len(chars):
            o.append(mono(xx + cw / 2, y + ch / 2 + 12, chars[i], 32, INK, 700, 'middle', 0))
        xx += cw + gap
    return ''.join(o), xx - gap - x

@screen('17', '17-attestation-code')
def s17():
    t = LT
    o = [header(t, 'План')]
    o.append(mono(M, 92, '← ПЛАН · U1 · ГЛАВА 1 · АТТЕСТАЦИЯ', 11.5, t['text.secondary'], 700))
    o.append(text(M - 3, 150, 'Аттестация главы 1', 48, 'g', 900, INK, ls=-1.8))
    o.append(text(M, 182, 'Архитектура и устройство КС · допуск к главе 2 от 80 %', 16, 'g', 500, t['text.secondary']))
    s_, w_ = status_badge(M, 202, 'exam', t, 'ОТКРЫТА: 8 ИЗ 8 НАРЯДОВ ЗАКРЫТО')
    o.append(s_)
    # правила — швейцарская таблица
    rows = [('Задания', '20 заданий, смешанные типы, твой вариант'),
            ('Время', '40 минут · таймер виден всегда'),
            ('Выключено', 'ТАКТ, справочник и отклик «верно / неверно»'),
            ('Где', 'только на паре в мастерской 214, по коду преподавателя'),
            ('Результат', 'сразу после «Сдать»: процент и разбор ошибок'),
            ('Пересдача', 'по новому коду, в другом варианте')]
    y = 268
    o.append(line(M, y, M + span(6), y, INK, 2))
    for k, v in rows:
        o.append(text(M, y + 30, k, 13, 'g', 700, INK))
        o.append(text(M + span(2) - 20, y + 30, v, 14, 'g', 400, INK))
        y += 44
        o.append(line(M, y, M + span(6), y, t['border.default']))
    s_, n, yb = para(M, y + 34, 'Нужно больше времени по медицинским причинам — скажи преподавателю до начала: он включит +50 % в кабинете.', 13, span(6), 19, 'g', 400, t['text.secondary'], maxlines=2)
    o.append(s_)
    # карточка кода
    CX, CW = cx(7) + 16, span(5) - 16
    CY, CH = 200, 470
    o.append(rect(CX, CY, CW, CH, t['bg.subtle']))
    o.append(rect(CX, CY, CW, 4, INK))
    o.append(eyebrow(CX + 32, CY + 44, 'Код на доске', t['text.secondary'], t))
    o.append(text(CX + 32, CY + 86, 'Введи код аттестации', 26, 'g', 800, INK, ls=-.6))
    s_, n, yb = para(CX + 32, CY + 116, 'Его выводит преподаватель на экран в начале пары. 6 знаков, буквы и цифры.', 14, CW - 64, 20, 'g', 400, t['text.secondary'], maxlines=2)
    o.append(s_)
    s_, cw_ = code_cells(CX + 32, CY + 166, 'K7Q4', 6, 58, 72, 10, t, focus_i=4)
    o.append(s_)
    o.append(icon('clock', CX + 32, CY + 262, 16, t['text.secondary'], 1.8))
    o.append(text(CX + 56, CY + 275, 'Код действует 15 минут, один раз для группы 53-55.', 13, 'g', 500, t['text.secondary']))
    # ошибка — пример состояния (не только цветом: значок + текст)
    o.append(rect(CX + 32, CY + 296, CW - 64, 54, t['error.subtle']))
    o.append(rect(CX + 32, CY + 296, 4, 54, t['error.fg']))
    o.append(icon('cross', CX + 48, CY + 313, 16, t['error.fg'], 2.2))
    o.append(text(CX + 74, CY + 318, 'Прошлый код «H2D9XA» не подошёл: срок вышел.', 13, 'g', 700, t['error.fg']))
    o.append(text(CX + 74, CY + 337, 'Попроси новый — это не попытка, она не потрачена.', 12.5, 'g', 400, INK))
    s_, bw = btn(CX + 32, CY + 372, 'Начать аттестацию', 'disabled', t, w=CW - 64, h=52, icon_name='lock', size=14)
    o.append(s_)
    o.append(text(CX + 32, CY + 446, 'Кнопка откроется, когда введены все 6 знаков.', 12.5, 'g', 400, t['text.secondary']))
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 18 ПЕРВЫЙ ВХОД / ЗНАКОМСТВО (S02) — что за игра, наряды, допуск, ТАКТ
# =====================================================================================
@screen('18', '18-onboarding')
def s18():
    t = LT
    o = [header(t, 'План')]
    # левая колонка: приветствие
    o.append(mono(M, 92, 'ПЕРВЫЙ ВХОД · ЗНАКОМСТВО · 1 МИНУТА', 11.5, t['text.secondary'], 700))
    for i, l in enumerate(('Добро', 'пожаловать', 'в сервисный', 'центр ОИТ')):
        o.append(text(M - 3, 150 + i * 52, l, 50, 'g', 900, INK, ls=-1.8))
    s_, n, yb = para(M, 380, 'Ты — стажёр сервисного центра. Клиенты приносят заявки: найти деталь на плате, разметить кристалл, понять, почему модуль молчит. Всё на настоящих фото.', 15, span(4), 22, 'g', 400, INK, maxlines=5)
    o.append(s_)
    # иерархия
    hy = yb + 36
    o.append(eyebrow(M, hy, 'Как устроено', t['text.secondary'], t, 11))
    steps = ['Глава', 'Участок', 'Наряд', 'Задание']
    xx = M; hy += 14
    for i, s in enumerate(steps):
        w_ = tw(s, 13, 'g', 700) + 24
        o.append(rect(xx, hy, w_, 32, INK if i == 2 else WHITE) + rect(xx + .5, hy + .5, w_ - 1, 31, 'none', INK, 1))
        o.append(text(xx + 12, hy + 21, s, 13, 'g', 700, WHITE if i == 2 else INK))
        xx += w_
        if i < 3:
            o.append(icon('arrow', xx + 4, hy + 7, 18, INK, 1.8)); xx += 26
    o.append(text(M, hy + 54, 'Глава = тема курса · наряд = заявка из 5–8 заданий', 12.5, 'g', 400, t['text.secondary']))
    # правая часть: 4 карточки 2×2
    GX = cx(5) + 8; GW = W - M - GX
    cw_ = (GW - 16) / 2; ch_ = 262
    cards = [
        ('01', 'Наряды', 'Наряд закрывается на 100 %. Ошибка не страшна: задание вернётся в другом варианте, пока не решишь верно.', 'closed'),
        ('02', 'Реальные платы', 'Только настоящие фото с автором и лицензией. Отвечаешь действием: кликни, обведи, соедини, а не выбери букву.', None),
        ('03', 'Допуск', 'Все наряды главы закрыты → аттестация на паре по коду преподавателя. От 80 % — допуск и акт с устной защитой.', 'admit'),
        ('04', 'ТАКТ', '', None)]
    for i, (num, ttl, body, st) in enumerate(cards):
        r_, c_ = divmod(i, 2)
        x = GX + c_ * (cw_ + 16); y = 86 + r_ * (ch_ + 16)
        o.append(rect(x, y, cw_, ch_, WHITE) + rect(x + .5, y + .5, cw_ - 1, ch_ - 1, 'none', t['border.default'], 1))
        o.append(rect(x, y, cw_, 4, INK if num != '04' else SKY))
        o.append(text(x + 24, y + 78, num, 56, 'g', 900, INK, ls=-2))
        o.append(text(x + 24, y + 116, ttl, 22, 'g', 800, INK, ls=-.4))
        if body:
            s_, n, yb2 = para(x + 24, y + 146, body, 14, cw_ - 48, 20, 'g', 400, INK, maxlines=4)
            o.append(s_)
        if st:
            s_, w_ = status_badge(x + 24, y + ch_ - 44, st, t)
            o.append(s_)
        if num == '02':
            o.append(icon('target', x + 24, y + ch_ - 44, 22, INK, 2))
            o.append(mono(x + 54, y + ch_ - 28, 'Т01 «Найди на фото» · Т03 «Разметь кристалл»', 10.5, t['text.secondary'], 500, ls=0))
        if num == '04':
            say, sh = takt_say(x + 24, y + 134, cw_ - 48, 'Я ТАКТ. Подскажу в три шага: назову, что ты отметил → покажу зону → дам пункт лекции.', DT, state='знакомство', size=12, lh=18)
            o.append(say)
    # низ: настройки + кнопки
    by = H - 22 - 74
    o.append(line(M, by - 14, W - M, by - 14, t['border.default']))
    x = M
    for lab, ic in (('Крупный текст', 'text'), ('Анимация: вкл', 'motion'), ('Тема: светлая', 'eye')):
        s_, bw = btn(x, by + 4, lab, 'ghost', t, h=36, icon_name=ic, size=10.5, pad=0)
        o.append(s_); x += bw + 22
    s_, bw = btn(W - M, by, 'К плану здания', 'primary', t, h=48, arrow=True, size=14, anchor='end')
    o.append(s_)
    s_, bw2 = btn(W - M - bw - 12, by, 'Пропустить', 'secondary', t, h=48, size=13, anchor='end')
    o.append(s_)
    o.append(footer(t))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 19 МЯГКАЯ ПАУЗА (S17) — при подозрительно быстрых ответах: без блокировки, флаг преподавателю
# =====================================================================================
@screen('19', '19-soft-pause')
def s19():
    t = LT
    base = s07()
    inner = base[base.find('>') + 1:base.rfind('</svg>')]
    o = [inner, rect(0, 0, W, H, INK, op=.72)]
    DW, DH = 560, 404
    DX, DY = (W - DW) / 2, 160
    o.append(rect(DX, DY, DW, DH, WHITE))
    o.append(rect(DX, DY, DW, 4, SKY))
    # таймер-кольцо (дублируется числом)
    rx_, ry_, r_ = DX + 64, DY + 82, 34
    o.append(circle(rx_, ry_, r_, 'none', t['border.default'], 6))
    o.append(path('M%.1f %.1f A%.1f %.1f 0 1 1 %.1f %.1f' % (rx_, ry_ - r_, r_, r_, rx_ - r_ * .95, ry_ - r_ * .31), INK, 6))
    o.append(mono(rx_, ry_ + 7, '8', 22, INK, 700, 'middle', 0))
    o.append(mono(rx_, ry_ + r_ + 22, 'секунд', 10, t['text.secondary'], 500, 'middle', 0))
    o.append(eyebrow(DX + 122, DY + 62, 'Пауза · 10 секунд', t['text.secondary'], t, 11))
    o.append(text(DX + 122, DY + 98, 'Давай чуть медленнее', 28, 'g', 800, INK, ls=-.6))
    s_, n, yb = para(DX + 32, DY + 160, 'Последние 6 ответов — быстрее 3 секунд. Так задание не успеть прочитать. Перечитай условие и посмотри на фото ещё раз.', 15, DW - 64, 22, 'g', 400, INK, maxlines=3)
    o.append(s_)
    o.append(rect(DX + 32, yb + 22, DW - 64, 62, t['bg.subtle']))
    o.append(icon('flag', DX + 46, yb + 34, 16, INK, 2))
    s_, n, yb2 = para(DX + 72, yb + 46, 'Преподаватель увидит отметку «быстрые ответы» и поговорит на паре. Баллы не снимаются, наряд не блокируется.', 12.5, DW - 120, 17, 'g', 400, INK, maxlines=2)
    o.append(s_)
    by = DY + DH - 76
    s_, bw = btn(DX + 32, by, 'Перечитать задание', 'secondary', t, h=48, icon_name='eye', size=12.5)
    o.append(s_)
    s_, bw2 = btn(DX + DW - 32, by, 'Продолжить · 8 с', 'disabled', t, h=48, size=12.5, anchor='end', icon_name='clock')
    o.append(s_)
    o.append(text(DX + 32, DY + DH - 12, 'Esc и «Перечитать» закрывают паузу сразу; «Продолжить» откроется через 8 с.', 11, 'g', 400, t['text.secondary']))
    return doc(W, H, ''.join(o))


# =====================================================================================
# 15 ЛИСТ ДИЗАЙН-СИСТЕМЫ — сетка, шрифты, цвета (tokens.json), компоненты, иконки, маскот, обводки
# =====================================================================================
ICONS = ['zoom_in', 'zoom_out', 'full', 'fit', 'reset', 'book', 'arrow', 'arrow_l', 'check', 'cross', 'lock', 'download', 'flag', 'clock',
         'user', 'search', 'eye', 'exit', 'print', 'key', 'pause', 'text', 'motion', 'list', 'map', 'atlas', 'refresh', 'plus', 'minus', 'upload']

def sec_title(x, y, num, title, sub=None, w=None):
    o = [line(x, y, x + (w or (W - 2 * M)), y, INK, 2)]
    o.append(mono(x, y + 22, num, 12, INK, 700))
    o.append(text(x + 44, y + 26, title, 24, 'g', 800, INK, ls=-.5))
    if sub:
        o.append(text(x + 44, y + 48, sub, 12.5, 'g', 400, LT['text.secondary']))
    return ''.join(o)

def swatch(x, y, name, hexv, w=96, h=56, note=None):
    o = [rect(x, y, w, h, hexv), rect(x + .5, y + .5, w - 1, h - 1, 'none', '#D2D3D9', 1)]
    o.append(text(x, y + h + 15, name, 10.5, 'g', 600, INK))
    o.append(mono(x, y + h + 29, hexv.upper(), 10, LT['text.secondary'], 500, ls=0))
    if note:
        o.append(text(x, y + h + 43, note, 9.5, 'g', 400, LT['text.muted']))
    return ''.join(o)

DS_H = 3940
@screen('15', '15-design-system', W, DS_H)
def s15():
    t = LT
    o = [rect(0, 0, W, 4, SKY)]
    s_, lw_ = logo_lockup(M, 22, 34, t, caption=('Отделение информационных технологий', 'Мастерская КСиК · лист дизайн-системы'), csize=12)
    o.append(s_)
    o.append(mono(W - M, 40, 'v0.3 · tokens.json v%s · 22.12.2026' % TOKENS['meta'].get('version', '?'), 11, INK, 700, 'end'))
    o.append(mono(W - M, 58, 'A «Чертёж» · B «Ночная смена» · C «Плакат»', 11, t['text.secondary'], 500, 'end'))
    o.append(text(M - 4, 140, 'Дизайн-система', 64, 'g', 900, INK, ls=-2.6))
    o.append(text(cx(7), 116, 'Swiss / neo-swiss + брендбук колледжа. Строгая сетка, жирный гротеск, линейки вместо теней, углы 0, один акцент: голубой ОИТ. Срыв сетки только в «моментах».', 14, 'g', 400, INK) if False else '')
    s_, n, yb = para(cx(7), 104, 'Swiss / neo-swiss + брендбук колледжа. Строгая сетка, жирный гротеск, линейки вместо теней, углы 0, один акцент: голубой ОИТ. Срыв сетки только в «моментах».', 14, span(5), 20, 'g', 400, INK)
    o.append(s_)
    # ---------- 01 сетка
    y = 180
    o.append(sec_title(M, y, '01', 'Сетка', '1366×768 — главный размер (ПК колледжа): 12 колонок, поля 40, межколонник 16, колонка 92,5, база 8 px · телефон 4 колонки, поля 16'))
    gy = y + 70; gw = span(6); sc = gw / 1366.0; gh = 768 * sc
    o.append(rect(M, gy, gw, gh, t['bg.sunken']))
    for c in range(12):
        o.append(rect(M + cx(c) * sc, gy, CW * sc, gh, SKY, op=.22))
    o.append(rect(M, gy, gw, 60 * sc, INK, op=.85))
    o.append(rect(M + 8 * sc, gy + 113 * sc, (cx(8) - 16) * sc, (768 - 135) * sc, '#1A1A1A', op=.9))
    o.append(rect(M + cx(8) * sc, gy + 113 * sc, span(4) * sc, (768 - 135) * sc, NIGHT, op=.9))
    o.append(mono(M + 10, gy + gh - 10, 'экран задания: сцена 8 кол. | панель 4 кол.', 10, WHITE, 500, ls=0))
    for c in range(12):
        o.append(mono(M + (cx(c) + CW / 2) * sc, gy - 6, LET[c], 9, t['coord.fg'], 500, 'middle', 0))
    # телефон
    px_ = M + gw + 40; pw_ = 390 * sc * 1.0; ph_ = gh
    pw_ = ph_ * 390 / 844
    o.append(rect(px_, gy, pw_, ph_, t['bg.sunken']))
    pcw = (390 - 32 - 48) / 4
    for c in range(4):
        o.append(rect(px_ + (16 + c * (pcw + 16)) * pw_ / 390, gy, pcw * pw_ / 390, ph_, SKY, op=.22))
    o.append(mono(px_, gy + ph_ + 16, '390×844 · 4 кол.', 10, t['text.secondary'], 500, ls=0))
    rx_ = px_ + pw_ + 32
    rules = ['Всё важное задания — в 1366×560 без прокрутки.', 'Фото — целыми модулями, 3:2 / 16:9 / 4:3.', 'Строка атрибуции под фото всегда.',
             'Координатная рамка A–L / 01–08 = язык ответов «зона E3».', 'Один срыв на экран и только в моментах.', 'Срыв не закрывает кнопки, фото задания и текст условия.']
    yy = gy + 8
    for r_ in rules:
        o.append(rect(rx_, yy - 9, 6, 6, INK))
        s_, n, yb = para(rx_ + 14, yy, r_, 12.5, W - M - rx_ - 14, 17, 'g', 400, INK)
        o.append(s_); yy = yb + 24
    # ---------- 02 типографика
    y = gy + gh + 56
    o.append(sec_title(M, y, '02', 'Типографика', 'Golos Text — основной гротеск (OFL) · Evolventa — бренд-метки, кнопки, навигация (GPLv2 | LPPL) · JetBrains Mono — коды, координаты, ТАКТ (OFL)'))
    scale = [('d2', 'Golos 900 · 80–240', 'g', 900, 72, '100 %'), ('d1', 'Golos 900 · 56–112', 'g', 900, 52, 'Допуск получен'),
             ('h1', 'Golos 800 · 48/48', 'g', 800, 40, 'Архитектура и устройство КС'), ('h2', 'Golos 800 · 32/36', 'g', 800, 30, 'Сервисный центр ОИТ'),
             ('h3', 'Golos 700 · 24/28', 'g', 700, 22, 'Плата: что куда'), ('lead', 'Golos 500 · 20/28', 'g', 500, 19, 'Отметь все слоты M.2 (они могут быть под радиаторами).'),
             ('body', 'Golos 400 · 16/24', 'g', 400, 16, 'Наряд закрывается на 100 %. Ошибка не страшна: задание вернётся в другом варианте.'),
             ('small', 'Golos 400 · 14/20', 'g', 400, 14, 'Логин и пароль выдаёт преподаватель на первой паре.'),
             ('label', 'Evolventa Bold · 13 КАПС +0.08em', 'e', 700, 13, 'НАРЯД ЗАКРЫТ · ПРОВЕРИТЬ · ДОПУСК ПОЛУЧЕН'),
             ('micro', 'JetBrains Mono 500 · 12', 'm', 500, 12, 'U1 · НАРЯД 1.3 · ВАРИАНТ 047 · ЗОНА E3 · 9600 бод 8N1')]
    yy = y + 70
    for tok, spec, f, w_, sz, sample in scale:
        lh = max(sz * 1.05, 22) + 14
        o.append(line(M, yy + lh - sz * .1 + 4, W - M, yy + lh - sz * .1 + 4, t['border.subtle']))
        o.append(mono(M, yy + lh - sz * .1 - 4, '--fs-' + tok, 11, INK, 700, ls=0))
        o.append(text(M + 90, yy + lh - sz * .1 - 4, spec, 11, 'g', 400, t['text.secondary']))
        ls_ = sz * .08 if f == 'e' else (-sz * .03 if sz > 30 else 0)
        o.append(text(cx(3), yy + lh - sz * .1 - 4, fit(sample, sz, W - M - cx(3), f, w_, ls_), sz, f, w_, INK, ls=ls_))
        yy += lh + 6
    # ---------- 03 цвета
    y = yy + 36
    o.append(sec_title(M, y, '03', 'Цвета · из design/color/tokens.json', 'Брендбук: колледж — напечатанные HEX; ОИТ — по CMYK брендбука (ICC). Белый на голубом запрещён (2,4:1): на голубом только чёрный.'))
    yy = y + 70
    br = [('ОИТ голубой', B['oit.sky']), ('ОИТ светлый', B['oit.light']), ('ОИТ тёмный', B['oit.deep']), ('Тёмный', B['college.night']),
          ('Индиго', B['college.indigo']), ('Синий', B['college.blue']), ('Бирюза', B['college.turquoise']), ('Туман', B['neutral.mist']), ('Чернила', INK), ('Белый', WHITE)]
    for i, (nm, hv) in enumerate(br):
        o.append(swatch(M + i * 128, yy, nm, hv, 116, 56))
    yy += 124
    o.append(mono(M, yy, 'INK 50–950', 10.5, t['text.secondary'], 700, ls=.5))
    for i, k in enumerate(['50', '100', '200', '300', '400', '500', '600', '700', '800', '900', '950']):
        o.append(rect(M + 110 + i * 64, yy - 14, 60, 22, S['ink'][k]))
        o.append(mono(M + 110 + i * 64, yy + 22, k, 9, t['text.secondary'], 500, ls=0))
    o.append(mono(cx(8) + 40, yy, 'SKY 50–950', 10.5, t['text.secondary'], 700, ls=.5))
    for i, k in enumerate(['50', '100', '200', '300', '400', '500', '600', '700', '800', '900', '950']):
        o.append(rect(cx(8) + 140 + i * 20, yy - 14, 18, 22, S['sky'][k]))
    yy += 52
    sem = [('текст', L['text.primary']), ('вторичный', L['text.secondary']), ('ссылка', L['text.link']), ('фокус', L['focus.ring']),
           ('верно', L['success.fg']), ('ошибка', L['error.fg']), ('внимание', L['warning.fill']), ('допуск', L['state.admitted.bg']),
           ('тёмн. фон', D['bg.canvas']), ('у фото', D['photo.mat'])]
    for i, (nm, hv) in enumerate(sem):
        o.append(swatch(M + i * 128, yy, nm, hv, 116, 40))
    yy += 88
    an = [('зона', A['annot.zone']), ('верно', A['annot.correct']), ('неверно', A['annot.wrong']), ('подсказка ТАКТ', A['annot.hint']), ('выбрано', A['annot.selected'])]
    o.append(mono(M, yy + 10, 'НА ФОТО', 10.5, t['text.secondary'], 700, ls=.5))
    for i, (nm, hv) in enumerate(an):
        o.append(swatch(M + 110 + i * 128, yy - 8, nm, hv, 116, 30))
    o.append(text(cx(8) - 20, yy + 6, 'annot.* — только поверх фото; в интерфейсе — error.fg / success.fg.', 12, 'g', 400, INK))
    o.append(text(cx(8) - 20, yy + 24, 'Маджента — только выноска ТАКТ к фото.', 12, 'g', 400, INK))
    # ---------- 04 компоненты
    y = yy + 76
    o.append(sec_title(M, y, '04', 'Компоненты и состояния', 'Кнопки всегда с подписью (правка №9), высота 44/48, Evolventa Bold КАПС. Состояние = цвет + форма + текст.'))
    yy = y + 76
    xx = M
    for lab, kind, ic, ar in (('Проверить', 'primary', None, True), ('Продолжить', 'accent', None, True), ('Справочник', 'secondary', 'book', False),
                              ('Сбросить наряд', 'danger', 'reset', False), ('Аттестация закрыта', 'disabled', 'lock', False)):
        s_, bw = btn(xx, yy, lab, kind, t, icon_name=ic, arrow=ar)
        o.append(s_); xx += bw + 12
    # тёмные
    dx = xx + 12
    o.append(rect(dx, yy - 12, W - M - dx, 68, D['bg.canvas']))
    assert dx + 14 + btn_w('Проверить', arrow=True) + 12 + btn_w('Сбросить') <= W - M - 8, 'тёмные кнопки не помещаются'
    s_, bw = btn(dx + 14, yy, 'Проверить', 'primary', DT, arrow=True)
    o.append(s_)
    s_, bw2 = btn(dx + 26 + bw, yy, 'Сбросить', 'secondary', DT)
    o.append(s_)
    yy += 76
    xx = M
    for st in ('not', 'work', 'closed', 'return', 'locked', 'soon', 'exam', 'admit', 'fail'):
        sb, bw = status_badge(xx, yy, st, t)
        o.append(sb); xx += bw + 10
    yy += 44
    xx = M
    for code in ('[Б]', '[О]', '[Р]', '[ДЭ]', '[★]'):
        c_, cw_ = level(xx, yy, code, t)
        o.append(c_); xx += cw_ + 6
    o.append(text(xx + 8, yy + 16, 'уровни КТП', 12, 'g', 400, t['text.secondary']))
    o.append(progress(M + 330, yy + 6, 380, 0, t, 10, ['ok', 'ok', 'ok', 'ok', 'ret', 'now', 'todo', 'todo']))
    o.append(text(M + 724, yy + 16, 'до 100 %: верно · вернётся · сейчас · не начато', 12, 'g', 400, t['text.secondary']))
    yy += 48
    o.append(field(M, yy + 14, 260, 'Логин', 'smirnov.ka.53', t, mono_value=True))
    o.append(field(M + 280, yy + 14, 260, 'Логин · фокус', 'smirnov.ka.53', t, state='focus', mono_value=True))
    o.append(field(M + 560, yy + 14, 260, 'Пароль · ошибка', '••••••••', t, state='error', hint='Логин или пароль не подходят.'))
    o.append(naryad_card(cx(8) + 30, yy - 6, W - M - cx(8) - 30, 210, NARYADY[2], t))
    yy += 110
    o.append(radio(M, yy, 'RX платы на RX модуля, TX на TX', True, t, 400, 13.5))
    o.append(radio(M + 416, yy, 'Нет общей земли', False, t, 400, 13.5))
    # ---------- 05 иконки + 06 маскот
    y = yy + 112
    o.append(sec_title(M, y, '05', 'Иконки · 20 px, штрих 2, только рядом с подписью', w=span(6)))
    yy = y + 64
    for i, nm in enumerate(ICONS):
        r_, c_ = divmod(i, 10)
        x = M + c_ * 64; y_ = yy + r_ * 60
        o.append(icon(nm, x + 6, y_, 22, INK, 2))
        o.append(mono(x, y_ + 40, nm, 8.5, t['text.secondary'], 400, ls=0))
    MX = cx(6) + 8
    o.append(sec_title(MX, y, '06', 'Маскот ТАКТ — тактовый сигнал', w=W - M - MX))
    yy = y + 64
    o.append(rect(MX, yy, 150, 84, INK))
    o.append(takt_glyph(MX + 20, yy + 22, 110, 40, SKY, 5))
    s_, n, yb = para(MX + 166, yy + 14, 'Без лица (Clark 2016, Wouters 2013). Говорит моно-строкой, на ошибку указывает выноской как на чертеже. Никогда не называет число объектов и не обводит ответ.', 12.5, W - M - MX - 166, 17, 'g', 400, INK)
    o.append(s_)
    states = [('говорит', 'Ты отметил разъёмы SATA. В задании — слоты M.2.', False), ('указывает', 'Слоты M.2 — под крышками радиаторов.', True),
              ('верно', 'Верно. Все слоты M.2 отмечены.', False), ('притормозим', 'Три ответа за 2 секунды. Продолжим через 5 с.', False)]
    yy2 = yy + 100
    sw2 = (W - M - MX - 12) / 2
    for i, (st, txt_, ptr) in enumerate(states):
        r_, c_ = divmod(i, 2)
        say, sh = takt_say(MX + c_ * (sw2 + 12), yy2 + r_ * 96, sw2, txt_, LT, state=st, size=12, lh=17, pointer_dot=ptr)
        o.append(say)
    o.append(rect(MX, yy2 + 196, W - M - MX, 30, t['bg.sunken']))
    o.append(mono(MX + 12, yy2 + 216, 'выключен: в аттестации маскот, справочник и отклик «верно/неверно» скрыты', 10.5, t['text.secondary'], 500, ls=0))
    # ---------- 07 обводки
    y = max(yy + 3 * 60, yy2 + 240) + 30
    o.append(sec_title(M, y, '07', 'Разметка на фото — «сэндвич»', 'ореол #000 0,85 · 5 px → цвет 3 px → белая жилка 1 px 0,9. Неверно — штрих 8/4, подсказка — пунктир 6/4. Толщина не растёт при зуме. Фото без фильтров.'))
    yy = y + 72
    PX, PY, PW, PH = M, yy, span(8), 300
    o.append(photo(PX, PY, PW, PH, 'фото платы', DT, 'заглушка', 'tl', slot='board-atx', fit='cover', focus=(.5, .72), screen_id='15'))
    cm15 = cover_map('board-atx', PW, PH, (.5, .72))
    def P15(fx, fy):
        u, v = cm15(fx, fy); return PX + PW * u, PY + PH * v
    def C15(key):
        a_, b_, c_, d_ = ATX[key]; return P15(a_ + c_ / 2, b_ + d_ / 2)
    HX0, HY0 = P15(.30, .55); HX1, HY1 = P15(.94, .86)       # зона поиска демо: правая часть нижней половины
    HX0, HY0, HX1, HY1 = max(HX0, PX + 2), max(HY0, PY + 30), min(HX1, PX + PW - 2), min(HY1, PY + PH - 2)
    o.append(dim_except(PX, PY, PW, PH, HX0, HY0, HX1 - HX0, HY1 - HY0, .8))
    o.append(zone_rect(HX0, HY0, HX1 - HX0, HY1 - HY0, 'hint', dashed=True))
    items = [('zone', .06, .3, 'зона'), ('correct', .2, .3, 'верно'), ('wrong', .06, .62, 'неверно'), ('selected', .2, .62, 'выбрано')]
    for k, fx, fy, lab in items:
        x, y_ = PX + PW * fx, PY + PH * fy
        o.append(zone_rect(x, y_, 80, 56, k, fill=(k == 'selected')))
        lb, lw = annot_label(x, y_ + 62, lab, k if k != 'zone' else 'zone', 10)
        o.append(lb)
    mx_, my_ = C15('sata'); o.append(click_marker(mx_, my_, 1, 'wrong'))        # 1 · разъёмы SATA — неверно
    x2_, y2_ = C15('m2_2'); o.append(dot_marker(x2_, y2_, 2, 'correct'))          # 2 · крышка M.2 — засчитано
    x3_, y3_ = C15('m2_34'); o.append(dot_marker(x3_, min(y3_, PY + PH - 14), 3, 'mark'))   # 3 · DUAL M.2 — отмечено
    lb, lw = annot_label(HX0, HY0 - 24, 'ЗОНА ПОИСКА · ступень 2', 'hint', 10)
    o.append(lb)
    o.append(pointer(PX + PW + 30, PY + PH * .8, mx_ + 10, my_ + 2))
    o.append(credit(PX, PY + PH + 20, PW, LT, slot='board-atx'))
    rx_ = PX + PW + 44
    notes = ['Клик → крест + номер; «отметь все» → точка + номер, повторный клик снимает.', 'Ступень 1 ТАКТ — называет, что отмечено.',
             'Ступень 2 — затемнение всего, кроме ~¼ кадра (зона поиска).', 'Ступень 3 — пункт лекции; задание вернётся в другом варианте.',
             'Счётчика «осталось найти» в «Отметь все» нет (правило №7).', 'Подпись «ФОТО · Автор · Лицензия · Источник» — под каждым кадром.']
    yy3 = PY + 10
    for n_ in notes:
        o.append(rect(rx_, yy3 - 9, 6, 6, INK))
        s_, n, yb = para(rx_ + 14, yy3, n_, 12.5, W - M - rx_ - 14, 17, 'g', 400, INK)
        o.append(s_); yy3 = yb + 22
    # ---------- 08 логотип
    y = PY + PH + 70
    o.append(sec_title(M, y, '08', 'Логотип колледжа (новый)', 'Брендбук с. 3–5: только оригинальный вектор · охранное поле = длина горизонтального штриха «П» · без теней и обводок · не на градиентных плашках · ч/б запрещён · на цвете — белый.'))
    ty = y + 78; tw2 = (W - 2 * M - 3 * 16) / 4; th2 = 170
    tiles = [('На белом — цветной', WHITE, 'color', False, 'охранное поле показано пунктиром'), ('На голубом ОИТ — белый', SKY, 'white', False, 'моменты C: вход, обложки'),
             ('На тёмной сцене — белый', NIGHT, 'white', False, 'шапка «Ночной смены»'), ('Часть Б — знак', WHITE, 'color', True, 'иконка, телефон ≤ 360 px')]
    for i, (lab, bg, var, mk, note) in enumerate(tiles):
        x = M + i * (tw2 + 16)
        o.append(rect(x, ty, tw2, th2, bg) + rect(x + .5, ty + .5, tw2 - 1, th2 - 1, 'none', t['border.default'], 1))
        lh_ = 48
        lw_ = lh_ * (MARK_AR if mk else LOGO_AR)
        s_, w_, u_ = logo(x + (tw2 - lw_) / 2, ty + (th2 - lh_) / 2, lh_, var, mark=mk, guard=(i == 0 or i == 3))
        o.append(s_)
        o.append(text(x, ty + th2 + 20, lab, 12.5, 'g', 700, INK))
        o.append(text(x, ty + th2 + 38, note, 11.5, 'g', 400, t['text.secondary']))
    # шапка: размеры
    hy = ty + th2 + 66
    s_, lw_ = logo_lockup(M, hy + 12, 28, t, caption=('Отделение информационных технологий', '09.02.01 · КСиК · ПМ.03'))
    o.append(rect(M - 12, hy, lw_ + 24, 52, 'none', t['border.default'], 1, '3 3') + s_)
    s_, n, yb = para(M + lw_ + 40, hy + 20, 'Шапка 56 px: логотип h 28 (u ≈ 12 px) + линия + подпись отделения. Телефон: h 24. Акт A4: h 26. Вход: h 48. Логотип никогда не попадает в срыв сетки и не перекрывается цифрами-плакатом.', 12.5, W - 2 * M - lw_ - 40, 18, 'g', 400, INK, maxlines=3)
    o.append(s_)
    # ---------- 09 мотив «320»
    y = hy + 100
    o.append(sec_title(M, y, '09', 'Мотив «320» — только в моментах C', 'Референс заказчика: постеры 320-летия Петербурга. Огромные цифры внахлёст и за край · плотный гротеск капсом · ч/б вырезка от нижнего края, переплетена с цифрами · два цвета.'))
    py_ = y + 78; pw_, ph_ = 520, 300
    F_, K_ = t['poster.field'], t['poster.ink']
    mini = rect(M, py_, pw_, ph_, F_)
    YB_ = py_ + 214
    cs_, cw_ = cutout_at(M + 372, py_ + ph_, 226, 'dimm-up', '15')
    mini += poster_weave([('0', M + 196, py_ + ph_ + 54, 300, 0), ('1', M + 330, YB_, 300, 0)], cs_, [('1', M + 330, YB_, 300, 0)], K_,
                         (M, py_, pw_, ph_), (M, YB_ - .213 * 300, pw_, .213 * 300 + 1))
    for i, l in enumerate(('АРХИТЕКТУРА', 'И УСТРОЙСТВО', 'КС')):
        mini += text(M + 18, py_ + 48 + i * 26, l, 24, 'g', 900, K_, ls=-.6)
    mini += poster_flag(M + 18, py_ + ph_ - 46, ['ГЛАВА 1 · 8 НАРЯДОВ', 'ДОПУСК ОТ 80 %'], K_, 9)
    o.append(mini)
    rules = ['Где: обложка главы (03a), итог аттестации (08a), обложка проекта (16). Вход (01) — контурные цифры остаются.',
             'Цвета: голубое поле #00B2EF + чернила #0D0D1E. Третьего цвета нет; вырезка — ч/б (декор, не задание).',
             'Цифры: Golos Text 900, 300–640 px, один цвет — при наложении сливаются. Минимум одна цифра уходит за край.',
             'Текст рядом с цифрами — только в свободной колонке, не поверх цифр (чернила на чернилах не читаются).',
             'Вырезка: ч/б, крупно (55–75 % высоты экрана), стоит от нижнего края поля; высокий предмет стоймя: DIMM (03a), SSD M.2 (08a), процессор под углом (16).',
             'Переплетение: часть цифр за фото, часть перед ним (перекладина «1», верх «5», низ «02»). Тёмным платам поднимаем чёрную точку — не сливаются с чернилами.',
             'Подпись автора фото — мелко, чернилами, в свободной колонке: фото её не перекрывает (kit.cutout_png / cutout_at).',
             'Анимация (вёрстка): цифры въезжают по очереди 600 мс, вырезка — последней; при prefers-reduced-motion — без движения.']
    rx_ = M + pw_ + 32; yy3 = py_ + 12
    for n_ in rules:
        o.append(rect(rx_, yy3 - 9, 6, 6, INK))
        s_, n, yb = para(rx_ + 14, yy3, n_, 12.5, W - M - rx_ - 14, 17, 'g', 400, INK)
        o.append(s_); yy3 = yb + 22
    o.append(footer(t, W, DS_H))
    assert py_ + ph_ + 40 < DS_H - 22, 'лист: не хватает высоты (%d)' % (py_ + ph_ + 40)
    return doc(W, DS_H, ''.join(o))

def overview():
    """00-overview.png — все экраны одним листом (превью для заказчика)."""
    from PIL import Image, ImageDraw, ImageFont
    d1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'png', '1x')
    keys = [k for k in sorted(SCREENS) if SCREENS[k][2] == W and SCREENS[k][3] == H]
    tw_, th_ = 440, int(440 * H / W); gap = 24; cols = 4
    rows = (len(keys) + cols - 1) // cols
    phones = [k for k in sorted(SCREENS) if SCREENS[k][2] == 390]
    ow = cols * tw_ + (cols + 1) * gap + 2 * (200 + gap)
    oh = 90 + rows * (th_ + 40 + gap) + gap
    img = Image.new('RGB', (ow, oh), '#F2F2F5'); dr = ImageDraw.Draw(img)
    fb = ImageFont.truetype(os.path.join(FONTDIR, 'MkGolos800.ttf'), 30); fm = ImageFont.truetype(os.path.join(FONTDIR, 'MkMono500.ttf'), 14)
    dr.text((gap, 26), 'Мастерская КСиК · макеты этапа 3 · 22.12.2026', font=fb, fill=INK)
    for i, k in enumerate(keys):
        r_, c_ = divmod(i, cols)
        x = gap + c_ * (tw_ + gap); y = 90 + r_ * (th_ + 40 + gap)
        im = Image.open(os.path.join(d1, SCREENS[k][0] + '.png')).convert('RGB').resize((tw_, th_), Image.LANCZOS)
        img.paste(im, (x, y)); dr.text((x, y + th_ + 10), SCREENS[k][0] + '.png', font=fm, fill=INK)
    px = gap + cols * (tw_ + gap)
    for j, k in enumerate(phones):
        im = Image.open(os.path.join(d1, SCREENS[k][0] + '.png')).convert('RGB')
        ph = int(200 * im.height / im.width)
        img.paste(im.resize((200, ph), Image.LANCZOS), (px + j * (200 + gap), 90))
        dr.text((px + j * (200 + gap), 90 + ph + 10), SCREENS[k][0] + '.png', font=fm, fill=INK)
    img.save(os.path.join(os.path.dirname(d1), '00-overview.png'), optimize=True)
    print('ok overview')

if __name__ == '__main__':
    keys = sys.argv[1:] or sorted(SCREENS)
    for k in keys:
        name, fn, w, h = SCREENS[k]
        p = render(name, fn(), w, h)
        print('ok', p)
    overview()

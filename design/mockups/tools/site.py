# -*- coding: utf-8 -*-
"""site.py — собирает витрину для заказчика: design/site/index.html (+ fonts/, img/).
Одна самодостаточная страница, все пути относительные, без CDN → папка уходит на GitHub Pages как есть.
Запуск после build.py:  python3 tools/site.py
"""
import os, sys, json, shutil, html, re
HERE = os.path.dirname(os.path.abspath(__file__))
MK = os.path.abspath(os.path.join(HERE, '..'))
ROOT = os.path.abspath(os.path.join(MK, '..', '..'))
SITE = os.path.join(ROOT, 'design', 'site')
sys.path.insert(0, MK)
import kit  # noqa: E402  (токены, credits)

T = kit.TOKENS
L, B, S, A = T['light'], T['brand'], T['scale'], T['annotation']
e = lambda s: html.escape(str(s), quote=True)

# ------------------------------------------------------------------ копирование
def copy():
    for d in ('fonts', 'img', 'img/2x'):
        os.makedirs(os.path.join(SITE, d), exist_ok=True)
    src_f = os.path.join(ROOT, 'design', 'prototype', 'fonts')
    for f in os.listdir(src_f):
        if f.endswith(('.woff2', '.txt')):
            shutil.copy2(os.path.join(src_f, f), os.path.join(SITE, 'fonts', f))
    for f in os.listdir(os.path.join(MK, 'png', '1x')):
        if f.endswith('.png'):
            shutil.copy2(os.path.join(MK, 'png', '1x', f), os.path.join(SITE, 'img', f))
    for f in os.listdir(os.path.join(MK, 'png')):
        if f.endswith('.png'):
            shutil.copy2(os.path.join(MK, 'png', f), os.path.join(SITE, 'img', '2x', f))
    for f in ('db-schema.png', 'flow.png'):
        shutil.copy2(os.path.join(ROOT, 'research', 'programmer', f), os.path.join(SITE, 'img', f))
    for f in ('logo-color.svg', 'logo-white.svg'):
        s = open(os.path.join(MK, 'assets', f), encoding='utf-8').read()
        s = re.sub(r'<metadata.*?</metadata>', '', s, flags=re.S)
        open(os.path.join(SITE, 'img', f), 'w', encoding='utf-8').write(s)
    c = kit.cutout_png('cpu-tilt')   # как на обложке 16: процессор под углом, ч/б
    if c:
        from PIL import Image
        im = Image.open(c[0]); im.thumbnail((1000, 1000))
        im.save(os.path.join(SITE, 'img', 'cutout.png'), optimize=True)

# ------------------------------------------------------------------ данные
SCREENS = [
    ('01-login', 'Вход', 'Плакат ОИТ + форма как на портале колледжа: логин и пароль выдаёт преподаватель, первый вход со сменой пароля, «Крупный текст / Анимация / Тема».'),
    ('18-onboarding', 'Первый вход: знакомство', 'За минуту: что за игра, как устроены наряды, допуск, маскот ТАКТ. Иерархия Глава → Участок → Наряд → Задание.'),
    ('02-map', 'План «Сервисного центра ОИТ»', 'Главы — помещения на швейцарском архитектурном плане A–L / 01–06. Глава 1 в работе, 2–3 закрыты до допуска, 4–11 «скоро» (ведёт другой преподаватель).'),
    ('03a-chapter-cover', 'Обложка главы — мотив «320»', 'Огромные «01» внахлёст и за край; ч/б модуль памяти DDR4 стоймя встаёт от нижнего края между цифрами: перед «0», за перекладиной «1». Два цвета: голубой ОИТ и чернила.'),
    ('03-chapter-1', 'Глава 1: наряды-заявки', '8 нарядов 1.1–1.8 с текстами методиста; статус = цвет + форма + текст; аттестация откроется после 8 из 8.'),
    ('04-task-photo', 'Т02 «Отметь все» на реальной плате', 'Asus ROG STRIX Z690-A: слоты M.2 под радиаторами — верные зоны это крышки «GEN4 M.2» и «DUAL M.2». Ошибка: отмечены разъёмы SATA у правого края. ТАКТ затемняет всё, кроме зоны поиска.'),
    ('05-task-die', 'Т03 «Разметь кристалл»', 'Снимок Core i7-6700 (Skylake 4+2): GPU слева, 4 ядра 2×2, полосы кэша L3 между ними, системный агент справа, PHY вдоль края. 10 зон, все подписываются.'),
    ('06-task-diagnostics', 'Т08 «Нет связи»', 'Arduino Uno, аппаратный UART D0/D1, 5 В, 9600 бод: осмотр → измерение → вывод. Причина — RX на RX; действие — перекрестить TX модуля → D0, RX модуля → D1.'),
    ('07-endless-test', 'Бесконечный тест до 100 %', 'Ошибка возвращается в другом варианте. Вопрос по реальному фото сокета, ответ — действием.'),
    ('19-soft-pause', 'Мягкая пауза', 'При подозрительно быстрых ответах — 10 секунд паузы без блокировки; отметка уходит преподавателю.'),
    ('17-attestation-code', 'Вход в аттестацию по коду', 'Код с доски на паре, 6 знаков, 15 минут. В аттестации выключены ТАКТ, справочник и отклик.'),
    ('08a-attestation-pass', '«Допуск получен» — мотив «320»', '«85 %» цифрами-плакатом; ч/б SSD M.2 стоймя проходит перед «8» и за верхом «5». Разбор ошибок со ссылками на лекции, «Оформить акт».'),
    ('08b-attestation-fail', '«Допуска пока нет»', 'Спокойный белый, план доработки: какие наряды откроются снова. Пересдача другим вариантом.'),
    ('09-act', 'Акт выполненных работ', 'Печатная форма A4 с логотипом, кодом проверки, устными вопросами по варианту и основной надписью.'),
    ('10-teacher-group', 'Кабинет: таблица группы', 'Студенты × наряды: статус и % с первой попытки, аттестация, акт, флаги, «Код аттестации на пару», выгрузка в журнал.'),
    ('11-teacher-student', 'Кабинет: разбор попытки', 'Где именно ошибся студент: клик на фото с координатой, верные зоны, код ошибки, лента времени.'),
    ('12-profile-atlas', 'Профиль и «Атлас»', 'Паспорт стажёра, разряд, коллекция реальных объектов с авторами фото.'),
    ('13-phone-task', 'Телефон: задание', '390 × 844: фото сверху, инструменты под ним, ТАКТ, нижняя панель «Справочник / Проверить».'),
    ('14-phone-map', 'Телефон: план', 'Мини-план, карточки глав, «Продолжить наряд», таб-бар.'),
    ('16-cover', 'Обложка проекта — мотив «320»', 'Код специальности 09 · 02 · 01 лесенкой за край; ч/б процессор под углом встаёт от бегущей строки: верх «02» за ним, низ — перед ним. Логотип белым на голубом.'),
]

PLAN = [
    ('1', 'Архитектура и устройство КС', 'ПК 3.1 · 8 нарядов · аттестация 20 заданий', [
        '1.1 Архитектура ПК и МК — кристалл «конструктором»', '1.2 Интерфейсы: UART, SPI, I²C, CAN… — «Нет связи»',
        '1.3 Интерфейсы материнской платы — поиск на фото', '1.4 RS-485 и Modbus RTU', '1.5 CAN', '1.6 Оптопара и развязка',
        '1.7 Сеть МК по Ethernet без интернета', '1.8 Wi-Fi и LoRa']),
    ('2', 'Подбор, сборка и первичное обслуживание', 'ПК 3.1, ч. ПК 3.2 · 15 участков', [
        '2.1–2.2 СКС: теория и практика (wiremap)', '2.3 Рабочее место, ЭСР', '2.4–2.5 Мониторы, клавиатура и мышь',
        '2.6–2.9 Процессор, ОЗУ, плата, накопители', '2.10–2.13 Видеокарта, БП, охлаждение, корпус', '2.14 Платы расширения и звук',
        '2.15 Итог: сборка по заявке клиента']),
    ('3', 'Серверы, сети, ЦОД', 'ПК 3.1 · 9 участков', [
        '3.1 Сервер · 3.2 Стойка', '3.3 Электропитание серверной', '3.4 Инженерная инфраструктура ЦОД', '3.5 Сетевое оборудование',
        '3.6 Межсетевые экраны и криптозащита', '3.7 Среды передачи', '3.8 История сетей · 3.9 IP-телефония']),
]

QUESTIONS = [
    'Точные цвета ОИТ и бирюзового — сверить с колледжем (сейчас сняты из брендбука, ОИТ — по CMYK).',
    'Маскот: «ТАКТ» (меандр-тактовый сигнал) — подтвердить; альтернативы «Щуп», «Байтик».',
    'Фото: сейчас миниатюры 640–1200 px (снимок вкладки). Для вёрстки взять оригиналы по ссылкам Commons. Зоны на плате Z690-A и кристалле Skylake расставлены по снимку; деление кэша L3 по ядрам и назначение полосы PHY на кристалле — «вероятно».',
    'Задание «Нет связи» переписано под Arduino Uno (D0/D1, 5 В, 9600). На фото Commons модуль DHT11 подключён к D7, а D0/D1 свободны — для вёрстки нужен свой снимок стенда в мастерской с UART-модулем на D0/D1.',
    'Номера пунктов лекций в подсказках ТАКТ и коды ошибок (E-MB-12) — заглушки, сверить с СДО.',
    'Сервер: согласование с колледжем — где разместить, персональные данные (ФИО + оценки).',
    'Мотив «320»: достаточно ли «чуть-чуть» (3 экрана) или добавить на вход и обложки глав 2–3.',
]

# ------------------------------------------------------------------ html
def swatches():
    items = [('Голубой ОИТ', B['oit.sky'], 'поле, акцент'), ('Чернила', S['ink']['950'], 'текст, кнопки'), ('Синий ОИТ глубокий', B['oit.deep'], 'ссылки'),
             ('Индиго колледжа', B['college.indigo'], 'фокус, допуск'), ('Ночь колледжа', B['college.night'], 'тёмная сцена'),
             ('Бирюзовый колледжа', B['college.turquoise'], 'только декор'), ('Успех', L['success.fg'], 'наряд закрыт'),
             ('Ошибка', L['error.fg'], 'неверно'), ('Возврат', L['warning.fill'], '+ значок ↺'), ('Подсказка ТАКТ', A['annot.hint'], 'только на фото')]
    out = []
    for n, h, note in items:
        out.append('<li><span class="sw" style="background:%s"></span><b>%s</b><code>%s</code><small>%s</small></li>' % (e(h), e(n), e(h.upper()), e(note)))
    return '\n'.join(out)

def screens_html():
    out = []
    for i, (f, t_, d) in enumerate(SCREENS):
        phone = f.startswith(('13', '14'))
        out.append('''<figure class="shot%s">
  <a href="img/2x/%s.png" title="Открыть @2x"><img src="img/%s.png" alt="%s" loading="lazy" width="%d" height="%d"></a>
  <figcaption><span class="num">%s</span><b>%s</b><p>%s</p><a class="hd" href="img/2x/%s.png">@2x PNG</a></figcaption>
</figure>''' % (' phone' if phone else '', f, f, e(t_), 390 if phone else 1366, 844 if phone else 768, e(f.split('-')[0]), e(t_), e(d), f))
    return '\n'.join(out)

def credits_html():
    rows = []
    for slot, c in sorted(kit.credits().items()):
        title = (c.get('title') or slot).replace('File:', '')
        title = (kit.CAPTION.get(slot, '') + ' · ' if kit.CAPTION.get(slot) else '') + title
        lic = '<a href="%s">%s</a>' % (e(c['license_url']), e(c.get('license', ''))) if c.get('license_url') else e(c.get('license', ''))
        src = '<a href="%s">Wikimedia Commons</a>' % e(c['source_url']) if c.get('source_url') else '—'
        rows.append('<tr><td><code>%s</code></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (e(slot), e(title), e(c.get('author', '')), lic, src))
    return '\n'.join(rows)

def plan_html():
    out = []
    for n, t_, sub, items in PLAN:
        out.append('<article class="ch"><div class="chn">%s</div><h3>%s</h3><p class="mono">%s</p><ul>%s</ul></article>' % (
            e(n), e(t_), e(sub), ''.join('<li>%s</li>' % e(i) for i in items)))
    return '\n'.join(out)

def cut_credit():
    c = kit.credits().get('cutout')
    if not c:
        return ''
    au = c.get('author', '')
    return 'Фото: %s — %s, %s, Wikimedia Commons' % (e(kit.CAPTION.get('cutout', '')), e(kit.AUTHOR_SHORT.get(au, au)), e(c.get('license', '')))

CSS = '''
@font-face{font-family:"Golos";src:url("fonts/Golos-Variable.woff2") format("woff2");font-weight:400 900;font-display:swap}
@font-face{font-family:"Evolventa";src:url("fonts/Evolventa-Bold.woff2") format("woff2");font-weight:700;font-display:swap}
@font-face{font-family:"Evolventa";src:url("fonts/Evolventa-Regular.woff2") format("woff2");font-weight:400;font-display:swap}
@font-face{font-family:"JB Mono";src:url("fonts/JetBrainsMono-Variable.woff2") format("woff2");font-weight:100 800;font-display:swap}
:root{--sky:%(sky)s;--ink:%(ink)s;--paper:#fff;--muted:%(muted)s;--line:%(line)s;--sub:%(sub)s;--link:%(link)s;--focus:%(focus)s;
--m:clamp(16px,2.9vw,40px);--g:16px}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font:400 16px/1.5 "Golos",system-ui,sans-serif;color:var(--ink);background:var(--paper)}
a{color:var(--link)}a:focus-visible,button:focus-visible{outline:2px solid var(--focus);outline-offset:3px}
.mono,code{font-family:"JB Mono",ui-monospace,monospace;font-size:.82em;letter-spacing:.02em}
.eb{font:700 12px/1 "Evolventa",sans-serif;letter-spacing:.1em;text-transform:uppercase}
.wrap{padding:0 var(--m);max-width:1440px;margin:0 auto}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:#fff;padding:8px;z-index:9}
/* шапка */
.top{position:sticky;top:0;z-index:5;background:#fff;border-top:4px solid var(--sky);border-bottom:1px solid var(--line)}
.top .wrap{display:flex;align-items:center;gap:24px;height:60px}
.top img{height:28px;width:auto;margin-right:12px}.top .cap{border-left:1px solid var(--line);padding-left:14px;font-size:12px;line-height:1.25}
.top nav{margin-left:auto;display:flex;gap:20px;flex-wrap:wrap}.top nav a{color:var(--ink);text-decoration:none}
.top nav a:hover{text-decoration:underline}
@media (max-width:900px){.top nav{display:none}}
/* обложка — мотив «320» */
.cover{background:var(--sky);position:relative;overflow:hidden;min-height:min(86vh,760px)}
.cover .wrap{position:relative;z-index:2;padding-top:48px;padding-bottom:48px;display:grid;grid-template-columns:repeat(12,1fr);gap:var(--g)}
.cover .txt{grid-column:1/span 6}
.cover .logo{height:52px;width:auto;margin:0 0 40px}
.cover h1{font:900 clamp(40px,5.6vw,80px)/.92 "Golos";letter-spacing:-.035em;margin:0 0 18px}
.cover .lead{font:800 clamp(20px,2vw,26px)/1.2 "Golos";margin:0 0 14px}
.cover p{max-width:34em;font-weight:500}
.digits{position:absolute;inset:0;z-index:1;pointer-events:none}
.digits span{position:absolute;font:900 clamp(220px,30vw,420px)/.8 "Golos";letter-spacing:-.05em;color:var(--ink)}
.d1{left:47%%;top:-4%%}.d2{left:62%%;top:30%%}.d3{left:77%%;top:64%%}
.cut{position:absolute;z-index:2;left:41%%;bottom:0;height:61%%;width:auto;max-width:34vw;object-fit:contain;object-position:bottom}
.digits.front{z-index:3;clip-path:inset(47%% 0 0 0)}  /* переплетение: низ «02» проходит перед процессором */
.cover .wrap{z-index:4}
.flag{border-left:4px solid var(--ink);padding-left:12px;margin-top:40px}
.credit{font:400 10px/1.3 "JB Mono",monospace;margin-top:24px}
@media (max-width:900px){.cover .txt{grid-column:1/-1}.digits,.cut{opacity:.18}}
@media (prefers-reduced-motion:no-preference){.digits span{animation:up .7s cubic-bezier(.2,.7,.2,1) both}.d2{animation-delay:.12s!important}.d3{animation-delay:.24s!important}
@keyframes up{from{transform:translateY(12%%);opacity:0}to{transform:none;opacity:1}}}
/* секции */
section{padding:72px 0;border-top:1px solid var(--line);scroll-margin-top:64px}
.sh{display:grid;grid-template-columns:80px 1fr;gap:var(--g);border-top:2px solid var(--ink);padding-top:14px;margin-bottom:32px}
.sh .n{font:700 14px "JB Mono",monospace}.sh h2{font:900 clamp(30px,4vw,52px)/1 "Golos";letter-spacing:-.03em;margin:0}
.sh p{grid-column:2;margin:8px 0 0;color:var(--muted);max-width:52em}
.cols3{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--g)}
.cols3>div{border-top:2px solid var(--ink);padding-top:12px}.cols3 h3{font:800 20px/1.2 "Golos";margin:6px 0}
@media (max-width:800px){.cols3{grid-template-columns:1fr}}
/* экраны */
.shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%%,420px),1fr));gap:32px var(--g)}
.shot{margin:0}.shot img{width:100%%;height:auto;display:block;border:1px solid var(--line)}
.shot.phone img{max-height:520px;width:auto;margin:0 auto}
.shot figcaption{display:grid;grid-template-columns:44px 1fr;gap:0 8px;margin-top:10px;font-size:14px}
.shot .num{font:700 12px "JB Mono",monospace;padding-top:3px}.shot figcaption p{grid-column:2;margin:2px 0;color:var(--muted)}
.shot .hd{grid-column:2;font:500 12px "JB Mono",monospace}
/* палитра */
.pal{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:var(--g)}
.pal li{display:grid;gap:2px;font-size:13px}.sw{display:block;height:64px;border:1px solid var(--line)}
.pal small{color:var(--muted)}
.type{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--g);margin:32px 0}
.type div{border-top:2px solid var(--ink);padding-top:10px}
.t1{font:900 56px/1 "Golos";letter-spacing:-.03em}.t2{font:700 22px "Evolventa";letter-spacing:.06em;text-transform:uppercase}.t3{font:500 22px "JB Mono",monospace}
@media (max-width:800px){.type{grid-template-columns:1fr}}
.wide img{width:100%%;height:auto;border:1px solid var(--line)}
/* план */
.plan{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--g)}
.ch{border-top:4px solid var(--ink);padding-top:12px}.chn{font:900 96px/.85 "Golos";letter-spacing:-.05em}
.ch h3{font:800 22px/1.15 "Golos";margin:10px 0 4px}.ch ul{padding-left:18px;margin:12px 0 0}.ch li{margin:4px 0}
.later{margin-top:24px;border:1px dotted var(--muted);padding:12px 16px;color:var(--muted)}
@media (max-width:900px){.plan{grid-template-columns:1fr}}
/* архитектура */
.arch{display:grid;grid-template-columns:1fr 1fr;gap:var(--g)}.arch figure{margin:0}.arch img{width:100%%;height:auto;border:1px solid var(--line)}
.arch figcaption{font-size:13px;color:var(--muted);margin-top:6px}
@media (max-width:900px){.arch{grid-template-columns:1fr}}
.facts{display:grid;grid-template-columns:repeat(4,1fr);gap:var(--g);margin:0 0 32px}
.facts div{border-top:2px solid var(--ink);padding-top:10px;font-size:14px}.facts b{display:block;font:800 18px "Golos"}
@media (max-width:900px){.facts{grid-template-columns:1fr 1fr}}
ol.q{padding-left:22px;max-width:60em}ol.q li{margin:8px 0}
table{border-collapse:collapse;width:100%%;font-size:13px}th,td{text-align:left;padding:8px 10px 8px 0;border-bottom:1px solid var(--line);vertical-align:top}
th{font:700 11px "Evolventa";letter-spacing:.08em;text-transform:uppercase;border-bottom:2px solid var(--ink)}
.tbl{overflow-x:auto}
footer{background:var(--ink);color:#fff;padding:32px 0;font-size:13px}footer a{color:#4DC2F8}
.ticker{background:var(--ink);color:#fff;overflow:hidden;white-space:nowrap;font:700 15px "Evolventa";letter-spacing:.1em;padding:12px 0;display:flex;align-items:center}
.ticker .run{display:inline-block;padding-left:100%%}
@media (prefers-reduced-motion:no-preference){.ticker .run{animation:run 40s linear infinite}.ticker.paused .run{animation-play-state:paused}}
@keyframes run{to{transform:translateX(-100%%)}}
.ticker button{flex:none;margin:0 var(--m) 0 16px;background:var(--ink);color:#fff;border:1px solid #fff;font:700 11px "Evolventa";letter-spacing:.08em;padding:5px 10px;cursor:pointer}
.ticker .clipx{overflow:hidden;flex:1}
''' % dict(sky=B['oit.sky'], ink=S['ink']['950'], muted=L['text.secondary'], line=L['border.default'], sub=L['bg.subtle'], link=L['text.link'], focus=L['focus.ring'])

def page():
    has_cut = os.path.isfile(os.path.join(SITE, 'img', 'cutout.png'))
    return '''<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Мастерская КСиК — дизайн сайта-игры · ОИТ Петровского колледжа</title>
<meta name="description" content="Дизайн сайта-игры «Мастерская КСиК» для специальности 09.02.01: макеты экранов, дизайн-система, план обучения, архитектура.">
<link rel="icon" href="img/logo-color.svg">
<style>%(css)s</style>
</head>
<body>
<a class="skip" href="#idea">К содержанию</a>
<header class="top"><div class="wrap">
  <img src="img/logo-color.svg" alt="Петровский колледж" width="88" height="28">
  <div class="cap"><b>Отделение информационных технологий</b><br><span class="mono">09.02.01 · Мастерская КСиК</span></div>
  <nav aria-label="Разделы"><a href="#idea">Идея</a><a href="#world">Мир</a><a href="#screens">Экраны</a><a href="#ds">Дизайн-система</a><a href="#plan">План</a><a href="#arch">Архитектура</a><a href="#q">Вопросы</a><a href="play/"><b>Играть (демо)</b></a></nav>
</div></header>

<main>
<section class="cover" aria-labelledby="h1" style="border-top:0;padding:0">
  <div class="digits" aria-hidden="true"><span class="d1">09</span><span class="d2">02</span><span class="d3">01</span></div>
  %(cut)s
  <div class="digits front" aria-hidden="true"><span class="d2">02</span></div>
  <div class="wrap"><div class="txt">
    <img class="logo" src="img/logo-white.svg" alt="Петровский колледж" width="164" height="52">
    <p class="eb">Отделение информационных технологий · 09.02.01</p>
    <h1 id="h1">МАСТЕРСКАЯ КСиК</h1>
    <p class="lead">Техпаспорт, который играет</p>
    <p>Сайт-игра для студентов специальности 09.02.01 «Компьютерные системы и комплексы», ПМ.03: техническое обслуживание и ремонт. Наряды на реальных платах, допуск от 80 %%, кабинет преподавателя на сервере колледжа.</p>
    <div class="flag eb">Этап 3 · полный дизайн · 22.12.2026<br>Макеты, не готовый сайт</div>
    %(cutcredit)s
  </div></div>
</section>
<div class="ticker" id="tk"><div class="clipx"><span class="run">МАСТЕРСКАЯ КСиК · СЕРВИСНЫЙ ЦЕНТР ОИТ · НАРЯДЫ ДО 100 %% · РЕАЛЬНЫЕ ПЛАТЫ · ДОПУСК ОТ 80 %% · КАБИНЕТ ПРЕПОДАВАТЕЛЯ</span></div><button type="button" aria-pressed="false" onclick="var t=document.getElementById('tk');t.classList.toggle('paused');this.setAttribute('aria-pressed',t.classList.contains('paused'));this.textContent=t.classList.contains('paused')?'ПУСК':'ПАУЗА'">ПАУЗА</button></div>

<section id="idea"><div class="wrap">
  <div class="sh"><span class="n">01</span><h2>Идея</h2><p>Строгий швейцарский лист соединяется с языком самой профессии: координатная сетка платы A–L / 01–08 как шелкография, позиционные обозначения, основная надпись ЕСКД и моноширинный «терминал». Яркие плакатные приёмы — только в моментах.</p></div>
  <div class="cols3">
    <div><span class="mono">A</span><h3>Чертёж</h3><p>Светлая система для навигации, кабинета и акта. Белый, чернила, один акцент — голубой ОИТ. Линейки вместо теней, углы 0.</p></div>
    <div><span class="mono">B</span><h3>Ночная смена</h3><p>Тёмная сцена для фото-заданий: нейтральная подложка вплотную к снимку, разметка «сэндвичем», фото без фильтров.</p></div>
    <div><span class="mono">C</span><h3>Плакат</h3><p>Моменты: вход, обложка главы, итог аттестации. Мотив постеров 320-летия Петербурга — огромные цифры внахлёст и за край, ч/б деталь от нижнего края переплетена с цифрами.</p></div>
  </div>
</div></section>

<section id="world"><div class="wrap">
  <div class="sh"><span class="n">02</span><h2>Мир «Сервисный центр ОИТ»</h2><p>Студент — стажёр сервисного центра при Отделении ИТ. Клиенты (лаборатории, кафедры, стартапы) присылают заявки-наряды. Здание центра — карта игры: каждая глава курса — помещение, новые главы — новые помещения.</p></div>
  <div class="facts">
    <div><b>Глава → Участок → Наряд → Задание</b>глава = тема курса, наряд = заявка из 5–8 заданий</div>
    <div><b>Наряд закрыт = 100 %%</b>ошибка возвращается в другом варианте</div>
    <div><b>Допуск от 80 %%</b>аттестация на паре по коду преподавателя, потом акт и устная защита</div>
    <div><b>ТАКТ</b>маскот-меандр: называет, что отмечено → показывает зону → даёт пункт лекции</div>
  </div>
  <div class="cols3">
    <div><h3>Только реальные фото</h3><p>Снимки плат, кристаллов и сокетов с автором и лицензией. Сгенерированных картинок в заданиях нет.</p></div>
    <div><h3>Ответ — действием</h3><p>Кликни на фото, обведи зону, соедини выводы, прочитай кадр на осциллографе — а не выбери букву.</p></div>
    <div><h3>Честно про ИИ</h3><p>Трение + варианты + оценка в контролируемых точках: аттестация в мастерской и устная защита по своему варианту.</p></div>
  </div>
</div></section>

<section id="screens"><div class="wrap">
  <div class="sh"><span class="n">03</span><h2>Экраны</h2><p>20 макетов: 1366 × 768 (ПК колледжа) и 390 × 844 (телефон). Нажмите на картинку, чтобы открыть @2x. Все люди, клиенты и результаты вымышлены.</p></div>
  <div class="shots">
%(screens)s
  </div>
  <p style="margin-top:32px"><a href="img/2x/00-overview.png">Все экраны одним листом (PNG)</a></p>
</div></section>

<section id="ds"><div class="wrap">
  <div class="sh"><span class="n">04</span><h2>Дизайн-система</h2><p>Сетка 12 колонок (поля 40, межколонник 16), база 8 px. Кнопки всегда с подписью. Состояние = цвет + форма + текст. Логотип — по брендбуку: охранное поле, на цвете — белый.</p></div>
  <div class="type">
    <div><div class="t1">Golos Text</div><p>Текст и заголовки · SIL OFL 1.1</p></div>
    <div><div class="t2">Evolventa Bold</div><p>Метки, кнопки, навигация · GPLv2 / LPPL</p></div>
    <div><div class="t3">JetBrains Mono</div><p>Коды, координаты, ТАКТ · SIL OFL 1.1</p></div>
  </div>
  <figure class="wide" style="margin:0"><a href="img/2x/15-design-system.png"><img src="img/15-design-system.png" alt="Лист дизайн-системы: сетка, шрифты, цвета, компоненты, иконки, маскот, разметка фото, логотип, мотив 320" loading="lazy" width="1366" height="3940"></a></figure>
</div></section>

<section id="palette"><div class="wrap">
  <div class="sh"><span class="n">05</span><h2>Палитра</h2><p>Цвета брендбука колледжа и ОИТ. Текст на голубом — только чернилами (7,9:1); белый на голубом не используем. Контраст текста ≥ 4,5:1, элементов ≥ 3:1. Цвета разметки фото — только поверх снимков.</p></div>
  <ul class="pal">
%(swatches)s
  </ul>
</div></section>

<section id="plan"><div class="wrap">
  <div class="sh"><span class="n">06</span><h2>План обучения</h2><p>Главы 1–3 — темы курса «ТО и ремонт КС и К» (ведёт заказчик). Подробный план с нормативной базой — у методиста.</p></div>
  <div class="plan">
%(plan)s
  </div>
  <p class="later">Главы 4–11 ведёт другой преподаватель: в игре — помещения «скоро» без содержания.</p>
</div></section>

<section id="arch"><div class="wrap">
  <div class="sh"><span class="n">07</span><h2>Архитектура с сервером</h2><p>Сервер обязателен: база студентов и их ответов, преподаватель видит, где именно ошибся студент. Проверка ответов — только на сервере, верный ответ не уходит в браузер.</p></div>
  <div class="facts">
    <div><b>Фронтенд</b>TypeScript + Web Components, без CDN</div>
    <div><b>Сервер</b>Python, WSGI, стандартная библиотека</div>
    <div><b>База</b>SQLite (WAL); PostgreSQL — по желанию колледжа</div>
    <div><b>Moodle</b>ссылка из курса, свои логины; LTI — позже</div>
  </div>
  <div class="arch">
    <figure><a href="img/db-schema.png"><img src="img/db-schema.png" alt="Схема базы данных" loading="lazy"></a><figcaption>Схема БД: студенты, группы, попытки, клики с координатами, коды аттестации, акты.</figcaption></figure>
    <figure><a href="img/flow.png"><img src="img/flow.png" alt="Потоки данных" loading="lazy"></a><figcaption>Потоки: вход → задание → проверка на сервере → кабинет преподавателя → выгрузка в журнал.</figcaption></figure>
  </div>
</div></section>

<section id="q"><div class="wrap">
  <div class="sh"><span class="n">08</span><h2>Открытые вопросы</h2><p>Нужны решения или файлы от заказчика и колледжа.</p></div>
  <ol class="q">%(questions)s</ol>
</div></section>

<section id="credits"><div class="wrap">
  <div class="sh"><span class="n">09</span><h2>Источники фото</h2><p>Фото в макетах — с Wikimedia Commons, под свободными лицензиями. На обложках деталь вырезана и переведена в ч/б (декор); в заданиях фото без изменений, только кадрирование.</p></div>
  <div class="tbl"><table><thead><tr><th>Слот</th><th>Файл</th><th>Автор</th><th>Лицензия</th><th>Источник</th></tr></thead><tbody>
%(credits)s
  </tbody></table></div>
  <p class="mono" style="margin-top:16px">Логотип — СПб ГБПОУ «Петровский колледж», по брендбуку. Шрифты: Golos Text и JetBrains Mono — SIL OFL 1.1, Evolventa — GPLv2 / LPPL 1.3c (тексты лицензий в папке fonts/).</p>
</div></section>
</main>
<footer><div class="wrap">© СПб ГБПОУ «Петровский колледж» · Отделение информационных технологий · Мастерская КСиК · дизайн, этап 3, 22.12.2026</div></footer>
</body>
</html>
''' % dict(css=CSS, screens=screens_html(), swatches=swatches(), plan=plan_html(), credits=credits_html(),
           questions=''.join('<li>%s</li>' % e(q) for q in QUESTIONS),
           cut='<img class="cut" src="img/cutout.png" alt="" aria-hidden="true">' if has_cut else '',
           cutcredit='<p class="credit">%s</p>' % cut_credit() if has_cut else '')

if __name__ == '__main__':
    os.makedirs(SITE, exist_ok=True)
    copy()
    open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8').write(page())
    print('ok', os.path.join(SITE, 'index.html'))

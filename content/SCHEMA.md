# Банк заданий — формат (для МЕТОДИСТА и ИСКАТЕЛЯ)
ПРОГРАММИСТ · 22.12.2026 · к CONTRACT.md §4.5, §6, §7. JSON Schema 2020-12 — `content/schema/*.schema.json` (VS Code подсказывает поля по строке `"$schema"` в начале файла). Проверка всего банка: `python3 -I tools/build_bank.py` — печатает ошибки с путём к файлу и заданию.

## 1. Файлы
```
content/bank.json                 версия банка, список глав, карточки будущих глав (plan)
content/media/photos.json         реестр фото: атрибуция + зоны-полигоны (ИСКАТЕЛЬ + разметчик)
content/media/<id>.jpg            сами снимки (длинная сторона ≥ 1200 px; лучше оригинал Commons)
content/chapter-1/chapter.json    глава: участки, список работ, пулы
content/chapter-1/wo-1.3.json     работа (бывший «наряд»): публичная часть заданий            ← в браузер можно
content/chapter-1/wo-1.3.answers.json  ключи ответов к нему               ← НИКОГДА в браузер (колледж)
content/chapter-1/endless.json (+ .answers.json)       бесконечный тест: пул вопросов
content/chapter-1/attestation.json (+ .answers.json)   аттестация: пул, size 20, passPct 80
```
Ответы лежат **отдельно** от формулировок: сервер колледжа отдаёт в браузер только публичную часть; демо на Pages собирает `bank.demo.json` с ответами и честно пишет об этом баннером.

## 2. Иерархия
Глава (`ch1`) → участок (`1.3`) → работа (`wo-1.3`, 5–8 заданий) → задание (`t1`…) → **экземпляр** (`instances[]`: конкретное фото/набор данных) → вариант 1..100 (сборка сама раскладывает 100 вариантов по экземплярам).
Ключ задания — `ch1/wo-1.3/t2`, в пуле — `ch1/endless/q3`. Задание из работы можно взять в пул ссылкой `{"ref": "wo-1.3/t2"}` (ключ и статистика общие).

## 3. Задание (публичная часть)
```json
{ "id": "t2", "no": 2, "type": "T02", "engine": "find", "level": "Б", "pk": ["ПК 3.1"],
  "title": "Отметь все слоты M.2 (они могут быть под радиаторами).",
  "sub": "Их может быть несколько. Отметь каждый, потом нажми «Проверить».",
  "lecture": {"label": "Лекция 1.3, п. 4 «Слоты M.2: ключи B и M»", "url": null},
  "draft": "зоны условные",
  "instances": [ {"id": "z690", "photo": "board-atx", "payload": {"mode": "all"}} ] }
```
- `type` — код каталога ИССЛЕДОВАТЕЛЯ (для отчётов), `engine` — как проверять. Допустимые пары: T01/T02→find · T03→label · T04/T05→match|choice · T06→uart · T08→diag · T11/T17→input · Q (вопрос теста)→choice|match|input.
- `draft` — пометка «пример/условно». Сборка предупреждает; в аттестацию колледжа такие не пускать.
- Вместо `instances` можно `generator` (сейчас `uart-byte`: `{"kind":"uart-byte","chars":"AB…"}` → экземпляр на каждый символ).
- У экземпляра можно своё `title`/`sub` (другая формулировка того же типа).

## 4. Payload (в браузер) и ключ (в `*.answers.json`) по движкам
Все `id` пишем понятными латиницей (`lga1700`, `cross`) — **сборка сама** перемешает варианты и заменит id на непрозрачные (`o7f3a1`), чтобы id не подсказывал ответ.

| Движок | `payload` (автор) | Ключ (автор) |
|---|---|---|
| `find` | `{"mode":"single"\|"all"}` + `photo` у экземпляра. Зоны в браузер не уходят | `targets: [id зон]`, `focus: {x,y,w,h}` (¼ кадра для 2-й ступени ТАКТ), `tol?` (0.006), `takt1?: {зона: "Ты отметил …"}`, `errors?: {зона: код}` |
| `label` | `zones: [id зон фото]` (что подписать), `labels: [{id,text}]` с лишними | `accept: {зона: [id подписей]}` (у трёх полос L3 — одна подпись `l3`), `errors?: {id неверной подписи: код}` |
| `diag` | `client {name, request, specs}`, `points [{id,label,at?}]`, `causes`, `actions` | `cause`, `action`, `mustInspect: [точки]`, `facts: {точка: {text, norm, extra?}}` (факт открывается только после осмотра) |
| `choice` | `options [{id,text}]`, `multiple` | `correct: [id]`, `errors?: {id: код}` |
| `match` | `left [{id,text}]`, `right [{id,text}]` | `pairs: {левый: правый}` |
| `input` | `kind: number\|text\|hex`, `unit` | `number {value, tol}` · `text [допустимые]` (без регистра и лишних пробелов) · `hex` (целое); `errors?: {нормализованный ответ: код}` |
| `uart` | только генератор | `byte` (ставит генератор); «старшим вперёд» сам даёт `E-UART-MSB` |
Общие поля ключа: `okText` — короткий факт при верном ответе; `defaultError` — код, если в `errors` нет совпадения (иначе `E-<ДВИЖОК>-WRONG`).
Пример ключа: `{"t2": {"z690": {"targets": ["m2_1","m2_2","m2_34"], "focus": {...}, "errors": {"sata": "E-MB-M2-SATA"}, "okText": "Верно. …"}}}`.

## 5. Фото и зоны (`media/photos.json`)
```json
"board-atx": { "file": "board-atx.jpg", "width": 1200, "height": 1445, "caption": "Материнская плата ATX, вид сверху",
  "credit": {"title": "…", "author": "Jacek Halicki", "license": "CC BY-SA 4.0", "licenseUrl": "…", "sourceUrl": "…"},
  "zonesStatus": "draft", "zones": [ {"id": "sata", "name": "разъёмы SATA", "poly": [[0.873,0.601],[0.925,0.601],[0.925,0.741],[0.873,0.741]]},
                                     {"id": "background", "name": "текстолит, здесь ничего нет", "background": true} ] }
```
- Координаты — **доли 0..1 исходного снимка** (x вправо, y вниз), полигон ≥ 3 точек. Миниатюра и оригинал дают одинаковые доли, если пропорции те же.
- **Размечаем всё значимое** на снимке, у каждой зоны имя («Ты отметил: <имя>»). Зона `background` — подпись промаха.
- `zonesStatus` — сводка по зонам фото (худший статус зоны): `none` (зон нет) · `draft` · `checked` · `verified`. Статус каждой зоны и её `kind` — §10.
- Лицензии — только CC0 / PD / CC BY / CC BY-SA; автор обязателен (схема не пропустит другое).

## 6. Варианты и «100 вариантов»
- Вариант → экземпляр: `H("instance|<ключ>|<v>") mod n` (CONTRACT §6). Совпали вариант и версия банка → совпал ответ.
- Цель: ≥ 25 экземпляров на задание на фото (STS(25): 100 троек, любые две делят ≤ 1 фото). Сейчас в примерах по 1 экземпляру — сборка предупреждает «мало экземпляров».
- После выдачи вариантов студентам **версию банка не меняем**: правки — новой версией (`bankVersion` в bank.json).

## 7. Что сейчас в chapter-1 (примеры, всё `draft`)
| Ключ | Тип/движок | Что |
|---|---|---|
| `wo-1.1/t1` | T03 label | кристалл Skylake (die-skylake), 10 зон по макету 05, 11 подписей с лишними |
| `wo-1.2/t1` | T08 diag | «Нет связи», Arduino Uno (stand-uart), RX↔RX — сценарий макета 06 |
| `wo-1.2/t2` | T06 uart | генератор: 36 байт (A–Z, 0–9) |
| `wo-1.3/t1` | T01 find single | верхний PCIe x16 на Z690-A (board-atx) |
| `wo-1.3/t2` | T02 find all | все крышки M.2 на Z690-A (3 зоны), ошибка SATA — с репликой ТАКТ |
| `endless/q1…q7` | Q choice/input/match | 5 вопросов из mockup-texts.md §6 + PCH + пример match |
| `attestation/a1, a2` + ссылки | T17 input, Q choice | 104 мкс, CAN 120 Ом; ссылки на wo-1.3/t2 и wo-1.2/t2 |
Открыто для МЕТОДИСТА: номера пунктов лекций, словарь кодов ошибок (`E-…`), формулировки q7; для ИСКАТЕЛЯ/разметчика: полигоны по оригиналам, своё фото стенда UART (D0/D1), ≥ 25 плат на тип.

## 8. Словарь ошибок, устная защита, «факт на проверку» (ПРОГРАММИСТ-СЕРВЕР, 22.12.2026)
- `chapter-N/errors.json` — `{"codes": {"E-…": {"what", "takt": {"1","2","3"}, "lecture"}}}`. Сборка кладёт словарь в `bank.answers.json` (`errorCodes`) — **только сервер** (и демо). Сервер берёт тексты ступеней ТАКТ по коду ошибки: ступень 1 — `takt1` экземпляра (find, по зоне клика), иначе `takt.1`; ступень 2 — `takt.2` (+ рамка `focus` у find); ступень 3 — `takt.3` и `lecture` кода (иначе — лекция задания/участка). Кода нет в словаре — общие фразы сервера.
- `chapter-N/oral.json` — `{"pick": 3, "questions": [{"id", "task": "ch1/wo-1.1/t1", "text"}]}`; плейсхолдеры `{variant}` (3 цифры, `047`) и `{instance}` (формулировка экземпляра, который решал студент). В акт идут `pick` вопросов по заданиям, которые студент решал в главе: сначала по заданиям с ошибками, не больше одного на задание, выбор детерминирован по варианту.
- `verify: true` + `verifyNote` у задания — факт на проверку по даташиту: сборка предупреждает; в аттестацию сервер берёт такие (и `draft`) **в последнюю очередь** — только если чистых заданий меньше `size`.

## 9. Лекции (`chapter-N/lectures/N.M.md`) — ПРОГРАММИСТ-СЕРВЕР, 23.12.2026 (договорено с МЕТОДИСТАМИ на доске)
Файл `N.M.md` = лекция `N.M` = раздел главы `N.M` = работа `wo-N.M` (если такая работа есть — у работы появляется `lectureId`, клиент показывает кнопку «Лекция»). Глава без `chapter.json` (главы 2–3, пока нет заданий) тоже попадает в банк: название и состояние — из `plan` в `bank.json`. UTF-8, Markdown-подмножество:
~~~
# Лекция 1.3. Интерфейсы материнской платы      ← строка 1 (номер в заголовке = имя файла, иначе предупреждение)
> Статус: черновик                               ← необязательно, сразу после заголовка
Вводный абзац (до первого ##) — блок intro.
## 4. Слоты M.2: ключи B и M                     ← пункт; якорь 1.3-p4; «п. 4» в ссылках
### 4.1 Ключ M                                    ← подпункт; якорь 1.3-p4-1
Абзац: строки подряд склеиваются, пустая строка — граница. **жирный**, *курсив*, `код`.
- пункт списка (или 1. нумерованный); продолжение — строка с отступом; вложенных списков нет
| Шапка | Шапка |
|---|---|
| ячейка | ячейка |
```блок кода```  (три обратные кавычки на отдельных строках)
> Заметка (выделенный абзац)
## Контрольные вопросы                           ← последним; каждый пункт списка = вопрос
1. …
~~~
Ошибка сборки: нет `# Лекция …` в первой строке, картинки `![]()`, ссылки `[..](..)`, HTML-теги, заголовки `####`, второй `# `, повтор номера пункта, незакрытый блок кода. Предупреждение: нет пунктов `## N.`, нет контрольных вопросов, таблица без строки `|---|`, вложенный список.

**Выход сборки** (`bank.public.json` и демо): `lectureChapters: [{id, no, title, state, lectures: LectureCard[]}]`, `lectures: {"1.3": Lecture}` — JSON-блоки (CONTRACT.md §12.4). **Ссылки** `{"label": "Лекция 1.3, п. 4 «…»"}` в заданиях, участках и `errors.json` сборка дополняет полями `lectureId` (`"1.3"`, если лекция есть, иначе `null`) и `anchor` (`"1.3-p4"`; при «п. [?]» — пункт ищется по названию в «…», без учёта регистра и ё/е; не нашёлся — `null`). Поэтому названия пунктов в ссылках лучше писать так же, как заголовки `##` в лекции.

### 9.1 Факты из лекций (`chapter-N/facts.json`) — ГЛАВНЫЙ ДИЗАЙНЕР + ПРОГРАММИСТ-КЛИЕНТ, 23.12.2026
Колонка «Из лекций» на экране «Главы» (правка заказчика 23.12: «справа пусто»). Формат: `{"facts": [{"id", "lecture": "1.3", "section": "9", "text", "avoid": ["wo-1.3"]}]}`.
`text` — дословно или близко к тексту пункта лекции, до 320 знаков, без разметки и без новых цифр. `section` — номер `## N.` в лекции. `avoid` — работы, где факт подсказал бы ответ (клиент прячет факт, пока студент в этой работе); пункты, на которых стоят задания работ и аттестации, в факты не берём.
Сборка (ошибка: нет лекции/пункта, повтор id, пустой или длинный текст; предупреждение: нет работы из `avoid`) кладёт их в `lectureChapters[].lectureFacts: [{id, text, lectureId, anchor, label: "Лекция 1.3, п. 9", section, draft, avoid}]` (`draft` — лекция со статусом «черновик», такие факты идут последними). Ответов к заданиям в фактах нет. Поле названо `lectureFacts`, а не `facts`: `"facts"` — ключ ответов движка диагностики, тест test_bank проверяет, что его нет в публичном банке.


## 10. Общие базы фото и словарь зон — ПРОГРАММИСТ, 23.12.2026 (план ИСКАТЕЛЯ research/finder/photo-plan-100.md §3)
Фото больше не принадлежат заданию. Каждое фото лежит в одной **базе** (по предмету), на нём размечены **все видимые зоны**
по единому словарю, а задание берёт из базы все фото, где есть нужные зоны (§11).

**Реестр** — по-прежнему `content/media/photos.json` (одна запись на фото); у записи новые поля:
```json
"mb-ab350m": { "file": "mb-ab350m.jpg", "width": 1280, "height": 960, "caption": "…", "credit": {…},
  "base": "mb", "subject": "Материнская плата mATX ASRock AB350M Pro4 (AM4, 2017)", "attrs": {"socket": "AM4"}, "flags": [],
  "zonesStatus": "checked", "phash": "c3e1…", "batch": "mb-2026-12-24-a", "commonsFile": "ASRock AB350M Pro4.jpg",
  "zones": [ {"id": "dimm1", "kind": "dimm", "status": "checked", "name": "слот DIMM (DDR4)", "poly": [[…]]},
             {"id": "background", "kind": "background", "name": "текстолит, здесь ничего нет", "background": true} ] }
```
- `base`: `mb` Б-МП · `socket` Б-СОК · `io` Б-IO · `die` Б-КР · `mcu` Б-МК · `stand` Б-СТ · `pc` Б-ПК (внутренности системного блока). Отдельных файлов баз нет: база — это фильтр реестра по `base`.
- `subject` — как называть снимок в формулировке (`{subject}`); `attrs` — свойства снимка для вопросов по атрибуту (`socket`); `flags`: `digits` (на снимке цифры автора — не для «найди»), `no-color` (порты без цвета), `not-att` (размыто, не для аттестации).
- **Зона**: `id` — уникален на фото (`dimm1`, `dimm2` — это две зоны одного вида); `kind` — **единый id вида из словаря** базы; `status`:
  `draft` — размечено → `checked` — проверено вторым агентом → `verified` — подтвердил заказчик. В игру идут зоны со статусом ≥ `minStatus` задания (по умолчанию `checked`).
  Перевод 23.12: все 1015 прежних зон получили `kind` (синонимы сведены) и `status: checked`; 195 зон — `draft`: 176 помечены разметчиком
  `confidence: low` (`chapter-1/zones/*.json`) и все зоны `board-atx` (прямоугольники «на глаз»). Скрипт перевода — `tools/migrate_photo_bases.py` (повторяемый).
- **Словарь** — `content/media/zone-kinds.json` (база → `kinds` → `{name}`; там же код базы и цель по числу фото). Сборка проверяет: у фото с `base` каждая зона имеет `kind` из словаря базы и `status`. Нового вида зоны нет в словаре — попроси ПРОГРАММИСТА добавить (одна строка JSON).
- Фото с длинной стороной < 1000 px в pool не берутся. Новые фото добавляет только `tools/add_photos.py` (формат партии — `research/finder/batch-format.md`).

| База | Что на фото | Цель | kind (единый id зоны) | Старые id → kind |
|---|---|---|---|---|
| **Б-МП** `mb` | Материнские платы целиком, вид сверху (ATX, mATX, ITX, AT, серверные) | 300 | `socket`, `cooler`, `cooler_mount`, `dimm`, `pcie16`, `pcie1`, `pci`, `agp`, `isa`, `slot_unknown`, `atx24`, `atx20`, `eps`, `molex`, `sata`, `ide`, `fdd`, `m2`, `cmos`, `clr_cmos`, `chipset`, `nb`, `sb`, `vrm`, `vrm_fan`, `bios`, `sio`, `gpu_chip`, `usb_hdr`, `usb3_hdr`, `f_panel`, `cpu_fan`, `cha_fan`, `aio_pump`, `audio_hdr`, `rgb_hdr`, `com_hdr`, `game_hdr`, `io`, `post_led`, `btn_pwr`, `btn_reset`, `btn_memok`, `antenna`, `pcie4`, `pcie8`, `background` | socket1/2→socket; dimm1…6, dimm_a1…b2→dimm; pcie16_N→pcie16; pcie1_N→pcie1; pci_N→pci; isa_N→isa; eps1/eps2/eps8/eps_1/eps_2→eps; sata_*→sata; ide1/ide2→ide; vrm1…3, vrm_left/top→vrm; bios_m/bios_b→bios; m2_N, m2_heatsink→m2; io_cover→io; btn_start→btn_pwr; btn_rst→btn_reset; com→com_hdr; rgb→rgb_hdr; vga (видеочип)→gpu_chip; slot*, left_conn→slot_unknown |
| **Б-СОК** `socket` | Процессорные сокеты крупным планом | 150 | `contacts`, `holes`, `lever`, `frame`, `load_plate`, `cavity`, `label`, `silk`, `housing`, `caps`, `dimm`, `dimm_label`, `background` | id зон = kind |
| **Б-IO** `io` | Задние панели ПК фронтально | 100 | `ps2_ms`, `ps2_kb`, `ps2`, `usb2`, `usb3`, `usb`, `usbc`, `rj45`, `vga`, `dvi`, `hdmi`, `dp`, `com`, `lpt`, `game`, `firewire`, `esata`, `spdif_opt`, `spdif_coax`, `antenna`, `dc_in`, `btn_cmos`, `btn_flash`, `btn_flashback`, `a_lineout`, `a_mic`, `a_linein`, `a_csub`, `a_rear`, `a_side`, `audio`, `background` | a_* — по названию зоны (линейный выход/микрофон/линейный вход/центр/тыл/боковые); usb* — по названию (3.x/красный → usb3, 2.0 → usb2, иначе usb); usbc_* → usbc; com1/com2 → com; rj45_* → rj45; spdif, optical → spdif_opt; coax → spdif_coax; ant1/ant2 → antenna |
| **Б-КР** `die` | Кристаллы микросхем (ЦП, GPU, МК) | 150 | `core`, `cpu_cluster`, `l2`, `l3`, `gpu`, `sa`, `phy_ddr`, `phy_pcie`, `phy_gddr`, `phy_misc`, `fabric`, `ifop`, `soc`, `umc`, `io_block`, `io_cells`, `pads`, `logic`, `digital`, `rf`, `analog`, `adc`, `dac`, `mem`, `flash`, `otp`, `rom`, `ram`, `mem_aux`, `other`, `background` | core1…4, core1a…2d, core_tl/tr/bl/br, core_l1…r4→core; l2_*→l2; l3, l3_1/2, l3a…c→l3; gpu_a/b→gpu; phy, ddr_phy→phy_ddr; pcie_phy→phy_pcie; gddr_top/bot→phy_gddr; pads_*→pads; analog*, osc, mixed→analog; ram, sram→ram; io, io_right→io_block; io_cells, io_left→io_cells; apu_rest→other |
| **Б-МК** `mcu` | Платы микроконтроллеров (Arduino, ESP32, STM32, отечественные) | 150 | `mcu`, `stlink_mcu`, `module`, `antenna`, `uart`, `ldo`, `crystal`, `crystal_stlink`, `usb`, `btn_boot`, `btn_reset`, `btn_user`, `btn_other`, `swd`, `icsp`, `boot_jp`, `jp_stlink`, `dc_jack`, `uext`, `battery`, `leds`, `rgb_led`, `led_misc`, `hdr_digital`, `hdr_analog`, `hdr_power`, `arduino`, `morpho`, `pins`, `marking`, `loose_header`, `usbc`, `usb_micro`, `usb_mini`, `usb_b`, `jtag`, `led_user`, `led_power`, `eth_phy`, `rj45`, `flash`, `psram`, `switch`, `sd_slot`, `gpio`, `ldo_33`, `ldo_5`, `camera`, `display`, `background` | mcu_a/b→mcu; usb_a/b, usbc→usb; btn_reset/rst/en/a/b→btn_reset; btn_left/right→btn_other; icsp_a/b→icsp; leds_a/b→leds; arduino_l/r→arduino; morpho_l/r→morpho; pins_*→pins; led_*, ld1/ld2→led_misc; label, logo, logo_st→marking |
| **Б-СТ** `stand` | Стенд UART: ошибки проводки (своя съёмка) | 100 | `board`, `module`, `usb_uart`, `pin_rx`, `pin_tx`, `pin_gnd`, `pin_vcc`, `wire_rx`, `wire_tx`, `wire_gnd`, `wire_vcc`, `background` | зон пока нет (своя съёмка) |
| **Б-ПК** `pc` | Системный блок изнутри (открытый корпус, вид сбоку) — Лаба 1 | 100 | `mb`, `socket`, `cpu`, `cpu_cooler`, `aio_pump`, `aio_rad`, `ram`, `dimm`, `gpu`, `card_other`, `pcie16`, `pcie8`, `pcie4`, `pcie1`, `pci`, `agp`, `slot_unknown`, `m2`, `m2_ssd`, `chipset`, `nb`, `sb`, `vrm`, `eps`, `atx24`, `atx20`, `pcie_pwr`, `molex`, `sata`, `ide`, `cpu_fan`, `cha_fan`, `f_panel`, `usb_hdr`, `usb3_hdr`, `usbc_hdr`, `audio_hdr`, `cmos`, `io_shield`, `psu`, `psu_cables`, `psu_shroud`, `fan_front`, `fan_rear`, `fan_top`, `fan_bottom`, `fan_side`, `fan_case`, `drive_cage`, `drive_sled`, `hdd`, `ssd`, `odd`, `fdd_drive`, `bay525`, `fp_cables`, `fp_usb3`, `fp_usb2`, `fp_usbc`, `fp_audio`, `fp_btn_pwr`, `fp_btn_reset`, `riser`, `slot_covers`, `case`, `isa`, `bios`, `background` | новая база 23.12 вечер; вентиляторы корпуса — по сторонам (`fan_front/rear/top/bottom/side`), кулер ЦП отдельно (`cpu_cooler`) |

- **Дополнено 23.12 вечер (ПРОГРАММИСТ-1, по запросу на доске):** база `pc`; в `mcu` — тип USB различается (`usbc`, `usb_micro`, `usb_mini`, `usb_b`; старый `usb` = «тип не размечен», в вопросах про конкретный тип такие зоны не годятся — разметчики, переразметьте), `jtag`, `led_user`, `led_power`, `eth_phy`, `rj45`, `flash`, `psram`, `switch`, `sd_slot`, `gpio`, `ldo_33` (5 → 3,3 В), `ldo_5`, `camera`, `display`; в `mb` — `pcie4`, `pcie8`. Группы «засчитывается любая из» (охлаждение = любой вентилятор корпуса) задаются в задании-серии полем `accept` (§12), не в словаре.

## 11. Поле `pool` в задании — ПРОГРАММИСТ, 23.12.2026
Вместо (или вместе с) ручного `instances`. Сборка разворачивает pool детерминированно: **каждая формулировка × каждое фото базы, где есть нужные зоны со статусом ≥ minStatus** → экземпляр. Ответы (зоны, верные варианты) — только в `bank.answers.json`, как раньше. Задания без pool работают как прежде.
```json
"pool": { "base": "mb", "minStatus": "checked", "mode": "single", "limit": 300,
  "asks": [ { "id": "atx24", "idFormat": "{short}-atx", "needZones": ["atx24"],
              "title": "Найди на плате основной разъём питания платы ATX (24 контакта).",
              "okText": "Верно. Это основной разъём питания ATX.",
              "errors": {"eps": "E-MB-ATX", "usb3_hdr": "E-MB-ATX", "ide": "E-MB-ATX"}, "defaultError": "E-MB-ATX" } ] }
```
Короткая форма (одна формулировка) — поля прямо в pool: `{"base": "mb", "needZones": ["cpu_fan"], "minStatus": "checked", "title": …}`. Поля pool наследуются формулировками (у формулировки можно переопределить `base`, — например, в 1.3/t4 вопросы по сокетам на платах `mb` и на крупных планах `socket`).

| Поле формулировки | Что |
|---|---|
| `id` | уникален в задании; id экземпляра = `idFormat` (по умолчанию `{short}-{id}`, `short` — id фото без префикса: `ab350m`) |
| `needZones` | все эти kind должны быть на фото со статусом ≥ minStatus; по умолчанию они же — ответ |
| `anyOf` | хотя бы один из kind; ответ — все зоны всех найденных kind |
| `targets` | какие kind — ответ, если не совпадает с needZones (USB 3.x: needZones `[usb3, usb2]`, targets `[usb3]`) |
| `notZones` | фото с такими kind не берём (любой статус): слот неясного типа → не спрашиваем PCI/PCIe x1 |
| `strict` | все зоны этих kind должны быть ≥ minStatus (неуверенная кнопка → о кнопках на плате не спрашиваем) |
| `minCount` / `maxCount` | число зон-ответов («отметь все» — от 2) |
| `photos` / `skipPhotos` / `skipFlags` | белый / чёрный список фото, пропуск по `flags` |
| `mode` | find: `single` (любая из целей) / `all` (все цели) |
| `title`, `sub`, `okText` | шаблоны; подстановки `{subject}`, `{name}` (имя первой зоны-ответа), `{count}`, `{right}` (верный вариант), любой ключ `attrs` (`{socket}`), `vars` |
| `errors` | kind промаха → код ТАКТ; `errorsOther` — код для всех прочих зон («отметь все»); промах мимо зон → `E-FIND-MISS` сам; `defaultError` |
| input | ответ — число зон-ответов на фото (`Сколько слотов DIMM?`) |
| choice | `attr` + `table` (значение атрибута фото → верный текст), `wrong` (пул неверных, по умолчанию все значения table), `k` (вариантов, 4), `wrongError` / `errorsByText` / `errorsIf` |
| label | `labels` (kind → [id подписи, текст]), `ignore` (kind без подписи, например `l2` внутри ядер), `extra` (лишние подписи [id, текст, код]), `perPhoto` (наборов лишних на фото, 16). Фото берётся, только если **каждая** зона на нём подписывается или в `ignore` |

**Правила отбора** (перенесены из генераторов МЕТОДИСТОВ, чтобы старые экземпляры совпали дословно): зона-цель со статусом ниже minStatus → фото не берём (студент мог бы честно попасть в неуверенную зону); центр каждой цели должен попадать в неё же (проверка сервера `zone_at`), для `single` первой ставится годная цель; фото < 1000 px не берём; для choice статус зон не важен (зону не кликают).
**Порядок и объём:** ручные экземпляры идут первыми и важнее: сгенерированный с тем же смыслом (то же фото и ответ) отбрасывается. Затем отбор до `limit` (по умолчанию 300: в варианты 1..100 всё равно попадает ≤ 100) — по кругу по фото, и раскладка: соседние номера вариантов получают разные фото (перенос `arrange` из gen_ch1.py). Сборка предупреждает: `wo-1.3/t1: 28 фото из 100`.
**Отчёт о покрытии** — `python3 -I tools/photo_coverage.py` → `research/finder/coverage.md` (задание → фото verified/checked/draft → до 100; базы; старые экземпляры на месте). Перезапускать после каждой партии.

**Что переведено 23.12** (`tools/migrate_pool.py --init`): 14 заданий — 1.1/t1, t2, t3, t9 · 1.2/t9, t10 · 1.3/t1, t2, t3, t4, t9 · 2.8/t1 · 2.11/t4 · 2.12/t5. Ручной экземпляр удалён, только если pool даёт эквивалент не хуже (те же фото, ответ, тексты; коды ошибок ⊇ прежних): 865 из 963. Остались ручными 98 — с текстом под конкретный снимок (кристаллы: «У Core i7-6700 четыре ядра»), особые цели (верхний/нижний CCX, DIMM_A2, резервная B_BIOS) и все экземпляры на `board-atx` (зоны стали draft). Проверка: для всех 963 прежних экземпляров есть эквивалент (отчёт покрытия, раздел «Старые экземпляры»; снимок — `tests/fixtures/pool-legacy.json`).
**Не переведены** (смысл держится на одном снимке): 1.2/t1 diag «Нет связи» — точки осмотра и факты описывают конкретную неисправность, база Б-СТ пуста (после своей съёмки: атрибут фото `fault` + таблица сценариев); endless/q89 match — цифры 1–9 нанёс автор на сам снимок io-legacy, на других фото цифр нет.
**Генераторы МЕТОДИСТОВ** (`research/metodist*/tools/gen_*.py`) перезаписывают работы целиком и pool не знают. После их перезапуска: `python3 -I tools/migrate_pool.py --restore` (вернёт pool из `content/pools.snapshot.json`) и затем без ключей (уберёт ручные дубли).


## 12. Механики раунда «Лабы и интерактив» — ПРОГРАММИСТ-1, 23.12.2026 (вечер)
Вид — `design/lead/labs-spec.md`, API — CONTRACT.md §15. Демо-задания каждого вида ставит `tools/add_lab_tasks.py` (идемпотентно; запускать после генераторов МЕТОДИСТА: gen_ch1 → gen_ch23 → migrate_pool --restore → migrate_pool → add_lab_tasks → build_bank).

| Тип | Движок | Как задаётся в контенте |
|---|---|---|
| T20 серия | `series` | поле задания `series` (ниже) |
| T21 что это | `choice` | `pool: {base, whatis: true, labels: {kind: "название"}, title, k: 4, perPhoto: 3, minStatus}` — подсвечивается одна проверенная зона, варианты — названия других kind из `labels` |
| T22 подпиши | `label` | как label-пул + `"pins": true` |
| T23 сравни | `choice` | `pool: {base, compare: true, needZones: [kind], title, wrongError?}` — на фото А узел есть (статус ≥ minStatus), фото Б той же базы размечено полностью (≥ 8 зон, zonesStatus ≥ checked) и такого kind на нём нет |
| T24 неисправность | `find` | обычный find-пул по базе `defect` |
| T25 порядок | `order` | экземпляр `{id, photos?: [id], payload: {items: [{id, text, photo?: id}]}}`, ключ `{order: [id…]}` |
| T26 построй кадр | `uartbuild` | генератор `{kind: "uart-build", chars, show: "hex"\|"bin"\|"char", title?, sub?}` (подстановки `{hex}` `{bin}` `{char}`) |
| T06 кадр → двоичный | `uart` | генератор `uart-byte` + `ask: "bin"` (+ `title`, `sub` с подстановками) |

**Серия** (`tools/series.py`):
```json
"series": { "base": "pc" | ["pc", "mb"], "photos": 4, "steps": 12, "instances": 60, "minStatus": "checked", "minAsks": 2,
  "skipPhotos": [], "skipFlags": ["not-att"], "okText": "…", "defaultError": "E-SERIES-MISS",
  "asks": [ {"id": "casefan", "title": "Найди вентилятор охлаждения корпуса (любой).",
             "accept": ["fan_front", "fan_rear", "fan_top", "fan_bottom", "fan_side", "fan_case"],
             "errors": {"cpu_cooler": "E-PC-COOLER"}, "defaultError": "…"} ] }
```
- Шаг засчитывается кликом в **любую** зону из `accept` на фото шага («Type-C» — `accept: ["usbc"]`, только он).
- Вопрос задаётся на фото, только если все зоны нужных kind там ≥ minStatus и центр хотя бы одной попадает в неё же; фото берётся, если на нём ≥ minAsks вопросов.
- Экземпляр: `photos` фото (наборы не повторяются), до `steps` шагов. Порядок шагов: соседние — разные фото и разные вопросы (если возможно), из подходящих — фото, где вопросов осталось больше. Детерминированно (хеш от ключа задания).
- `errors` — kind зоны промаха → код ТАКТ (для зон этого kind на фото шага).

**Стенд** (diag): факт точки — `{"tool", "expect", "actual", "why", "norm"}` (или `text` «Чем: … · Должно быть: … · Есть: … · Почему: …» — разбирается сам); место неисправности — `faultZones: [{id, label, poly}]` в ключе сценария (нет — ошибка в программе, на фото её нет). Координаты `at` у точек больше не рисуются.
**Разметка** в title/sub: `**жирный**`, `_курсив_`.

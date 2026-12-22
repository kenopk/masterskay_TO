# Мастерская КСиК

Сайт-игра для обучения по специальности **09.02.01 «Компьютерные системы и комплексы»** — СПб ГБПОУ «Петровский колледж», Отделение информационных технологий (ОИТ). Студент работает «стажёром сервисного центра»: принимает наряды, ищет детали на реальных фотографиях плат и кристаллов, закрывает задания на 100 % и сдаёт аттестацию главы.

> **Статус: этап дизайна.** В репозитории — дизайн-пакет: макеты экранов, документы команды, генератор макетов. Код игры пишется **после согласования дизайна** с заказчиком.

**Витрина дизайна (GitHub Pages):** https://kenopk.github.io/masterskay_TO/

В настройках репозитория: Settings → Pages → Source: GitHub Actions.

## Состав

| Папка | Что внутри |
|---|---|
| `site/` | Витрина дизайна — статическая страница `index.html`, макеты `img/` (@1x и `img/2x/`), шрифты `fonts/`. Публикуется как есть, без сборки. |
| `docs/` | Документы команды: план обучения и нормативка (`research/metodist/plan.md`), концепция игры (`research/researcher/concept.md`), архитектура и данные кабинета преподавателя (`research/programmer/`), направление дизайна (`design/lead/direction.md`), палитра по брендбуку (`design/color/palette.md`), описание макетов (`design/mockups/README.md`), общий бриф (`sources/BRIEF.md`). |
| `design/` | Генератор макетов: `mockups/build.py`, `mockups/kit.py`, `mockups/tools/`, `mockups/assets/` (логотип, вырезка), `color/tokens.json` (цвета брендбука), `photos/` (фото слотов + `credits.json`). |
| `tools/` | `sync_from_project.sh` — переносит свежую версию дизайна из рабочей папки проекта в репозиторий. |
| `.github/workflows/deploy.yml` | Публикация `site/` на GitHub Pages при push в `main`. |

## Как пересобрать макеты

Нужны Python 3 и пакеты `cairosvg`, `pillow`, `fonttools`; шрифты Golos, Evolventa и JetBrains Mono (`.ttf`) в `~/.fonts/`.

```bash
python3 design/mockups/tools/fonts_prep.py   # один раз: копии шрифтов с уникальными именами в ~/.fonts/mk
python3 design/mockups/build.py              # все экраны → design/mockups/png/ (@2x), png/1x/, svg/
python3 design/mockups/build.py 01 04        # выборочно (после первой полной сборки: лист 00-overview собирается из всех png/1x)
```

`png/` и `svg/` в репозиторий не кладутся (см. `.gitignore`); готовые PNG для показа лежат в `site/img/`. Цвета берутся из `design/color/tokens.json` — после правки токенов достаточно пересобрать.

## Фото и лицензии

В заданиях — только реальные фотографии (без сгенерированных картинок). Фото взяты с Wikimedia Commons; авторы и лицензии — в `design/photos/credits.json` и в подписях на витрине `site/`. При использовании указывайте автора и лицензию; для CC BY-SA производные снимки распространяются на тех же условиях. В репозитории — уменьшенные копии (640–1200 px); оригиналы — по ссылкам.

| Слот | Автор | Лицензия | Источник |
|---|---|---|---|
| board-atx | Jacek Halicki | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:2023_P%C5%82yta_g%C5%82%C3%B3wna_Asus_ROG_STRIX_Z690-A_GAMING_WIFI.jpg) |
| die-skylake | Fritzchens Fritz from Berlin | [CC0](http://creativecommons.org/publicdomain/zero/1.0/deed.en) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Intel@14nm@Skylake@Skylake-S@Core_i7-6700@SR2BT_Stack-DSC02930-DSC02972_-_ZS-retouched--_(29775795330).jpg) |
| stand-uart | Edwiyanto | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Arduino_uno_dht11.jpg) |
| socket-am5 | CristoCalis | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:AMD_AM5_Socket.png) |
| socket-lga1700 | Jacek Halicki | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:2023_Podstawka_LGA_1700.jpg) |
| cutout | Eric Gaba (Sting - fr:Sting) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Intel_CPU_Core_i7_12700K_Alder_Lake_top.jpg) |
| atlas-dimm | ITEagle Europe - Sebastiaan Broekhoven | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Crucial_Ballistix_Sport_8GB_DDR4-2400_UDIMM_BLS4G4D240FSA.jpg) |
| atlas-m2 | Jacek Halicki | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:2023_Nap%C4%99d_Samsung_970_EVO_Plus_250GB_(1).jpg) |
| atlas-rj45 | David Monniaux | [CC BY-SA 3.0](http://creativecommons.org/licenses/by-sa/3.0/) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Ethernet_RJ45_connector_p1160054.jpg) |
| atlas-multimeter | Jacek Halicki | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:2017_Cyfrowy_miernik_uniwersalny.jpg) |
| atlas-arduino | JrawX | [CC0](http://creativecommons.org/publicdomain/zero/1.0/deed.en) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Arduino_Uno_board.jpg) |
| atlas-backpanel | Jacek Halicki | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:2023_Z%C5%82%C4%85cza_wej%C5%9Bcia-wyj%C5%9Bcia_p%C5%82yty_g%C5%82%C3%B3wnej_PC.jpg) |

Шрифты: Golos, Onest, JetBrains Mono — SIL Open Font License; Evolventa — GPLv2 / LPPL (тексты лицензий в `site/fonts/`). Логотип — Петровский колледж, используется по брендбуку колледжа.

## Игра: Глава 1 (версия 0.1)
- **Демо на GitHub Pages:** https://kenopk.github.io/masterskay_TO/play/ — прогресс хранится в браузере; вход студента `student` (группа 53-55), преподавателя `teacher` / `ksik-demo`, код аттестации `DEMO-0000`. В демо ответы есть в браузере, это не аттестация.
- **Сервер для колледжа:** `server/` (Python, стандартная библиотека, SQLite) — логины с группой NN-NN, база ответов с каждым кликом на фото, единый кабинет преподавателя (выбор группы, главы, наряда, задания, периода; поиск, сортировка, даты, удаление и блокировка, CSV). Развёртывание и что попросить у ИТ колледжа — `README_SERVER.md`.
- **Банк заданий:** `content/chapter-1/` (155 заданий, ~1600 экземпляров), фото с Wikimedia Commons с авторами и лицензиями — `content/photos/credits.json`.
- Сборка и тесты: `npm ci && npm test && npm run build:demo` (или `build:college`). Контракт API — `CONTRACT.md`.

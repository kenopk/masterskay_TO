#!/usr/bin/env bash
# sync_from_project.sh — переносит дизайн-пакет «Мастерская КСиК» из папки проекта в этот репозиторий.
# Запуск из любого места:  bash tools/sync_from_project.sh [ПАПКА_ПРОЕКТА]
# По умолчанию ПАПКА_ПРОЕКТА = /mnt/project-files/game-ksik
#   design/site/                       → site/        (витрина, публикуется на GitHub Pages)
#   документы команды (список DOCS)    → docs/        (с очисткой: телефоны, e-mail, локальные пути)
#   генераторы макетов, токены, фото   → design/      (без png/ и svg/ — они пересобираются)
set -euo pipefail

SRC="${1:-/mnt/project-files/game-ksik}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -d "$SRC/design/site" ] || { echo "нет $SRC/design/site" >&2; exit 1; }

DOCS=(
  research/metodist/plan.md
  research/researcher/concept.md
  research/programmer/architecture.md
  research/programmer/teacher-data-spec.md
  design/lead/direction.md
  design/color/palette.md
  design/mockups/README.md
  sources/BRIEF.md
)

# Копия папки целиком (старое содержимое заменяется) без кэша Python, служебных файлов и черновиков tmp/.
copy_dir() {
  rm -rf "$2"; mkdir -p "$(dirname "$2")"; cp -a "$1" "$2"
  find "$2" \( -name '__pycache__' -o -name 'tmp' \) -type d -prune -exec rm -rf {} +
  find "$2" \( -name '*.pyc' -o -name '.DS_Store' \) -type f -delete
}

echo "1/3 витрина: design/site → site/"
copy_dir "$SRC/design/site" "$REPO/site"

echo "2/3 документы → docs/"
rm -rf "$REPO/docs"
for f in "${DOCS[@]}"; do
  [ -f "$SRC/$f" ] || { echo "  ! нет $f — пропущен" >&2; continue; }
  mkdir -p "$REPO/docs/$(dirname "$f")"
  # 1) локальные пути машины → пути относительно корня проекта;
  # 2) телефоны РФ (+7 / 8 и 10 цифр в любой записи) → [телефон удалён];
  # 3) адреса e-mail → [e-mail удалён];
  # 4) название колледжа → «колледж» (заказчик 30.12: без названия учреждения).
  sed -E \
    -e "s#/mnt/project-files/game-ksik/##g" \
    -e "s#/mnt/project-files/##g" \
    -e 's#(\+7|\b8)[ (-]*[0-9]{3}[ )-]*[0-9]{3}[ -]*[0-9]{2}[ -]*[0-9]{2}\b#[телефон удалён]#g' \
    -e 's#[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}#[e-mail удалён]#g' \
    -e 's#(СПб )?ГБПОУ «Петровский колледж»#колледж#g' \
    -e 's#«Петровск(ий|ого|ому|ом) колледж(а|у|е|ем)?»#колледж\2#g' \
    -e 's#Петровск(ий|ого|ому|им|ом) колледж(а|у|е|ем)?#колледж\2#g' \
    -e 's#знак-щит с буквой «П» \(градиент\) \+ надпись «ПЕТРОВСКИЙ КОЛЛЕДЖ»#знак-щит с буквой «М» (градиент) + надпись «МАСТЕРСКАЯ КСиК»#g' \
    -e 's#ПЕТРОВСКИЙ КОЛЛЕДЖ#МАСТЕРСКАЯ КСиК#g' \
    -e 's#[Pp]etrocollege\.ru[^ )]*#[сайт колледжа]#g' \
    "$SRC/$f" > "$REPO/docs/$f"
  if ! cmp -s "$SRC/$f" "$REPO/docs/$f"; then echo "  ~ $f: очищено ($(diff "$SRC/$f" "$REPO/docs/$f" | grep -c '^<') строк)"; fi
done

# Карта проекта и правила работы — ведётся в team/PROJECT_MAP.md, публикуется как docs/PROJECT_MAP.md (ссылка из README).
[ -f "$SRC/team/PROJECT_MAP.md" ] && cp "$SRC/team/PROJECT_MAP.md" "$REPO/docs/PROJECT_MAP.md"

echo "3/3 генераторы макетов → design/"
# Структура повторяет проект: kit.py ищет ../../design/color/tokens.json и ../../design/photos от своей папки.
mkdir -p "$REPO/design/mockups" "$REPO/design/color" "$REPO/design/photos"
cp "$SRC/design/mockups/build.py" "$SRC/design/mockups/kit.py" "$SRC/design/mockups/README.md" "$REPO/design/mockups/"
copy_dir "$SRC/design/mockups/tools"  "$REPO/design/mockups/tools"
copy_dir "$SRC/design/mockups/assets" "$REPO/design/mockups/assets"
cp "$SRC/design/color/tokens.json" "$REPO/design/color/"
# Фото для слотов макетов (миниатюры с Wikimedia Commons) + credits.json с авторами и лицензиями.
copy_dir "$SRC/design/photos" "$REPO/design/photos"

# Последняя проверка: нет ли телефонов/e-mail в том, что уйдёт в репозиторий (текстовые файлы).
if grep -rIlE '(\+7[ (-]*[0-9]{3})|([A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,})' \
     "$REPO/site" "$REPO/docs" "$REPO/design" --include='*.html' --include='*.md' --include='*.json' --include='*.py' --include='*.css' --include='*.js' 2>/dev/null; then
  echo "  ! ВНИМАНИЕ: в файлах выше похоже на телефон или e-mail — проверьте вручную" >&2
fi

echo "готово: $(du -sh "$REPO" --exclude=.git | cut -f1) без .git"

#!/usr/bin/env python3
"""Конвертер палитры ДИЗАЙНЕРА ПО ЦВЕТУ в CSS-переменные прототипа.

Вход:  design/color/tokens.json  (группы brand / scale / light / dark / annotation / logo)
Выход: design/prototype/styles/tokens.css

Запуск из папки design/prototype:
    python3 -I tools/tokens_to_css.py
или с явными путями:
    python3 -I tools/tokens_to_css.py ../color/tokens.json styles/tokens.css

Правила имён: "text.primary" -> --text-primary, "scale.sky.500" -> --sky-500,
"brand.college.blue" -> --brand-college-blue, "annot.zone" -> --annot-zone.
Тема: светлая/тёмная по prefers-color-scheme + ручное переключение
атрибутом data-theme="light|dark" на <html>.
Только стандартная библиотека Python (docs.python.org/3/library/json.html).
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_IN = HERE.parent.parent / "color" / "tokens.json"
DEFAULT_OUT = HERE.parent / "styles" / "tokens.css"


def css_name(*parts: str) -> str:
    raw = "-".join(parts)
    raw = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", raw)  # camelCase -> camel-case
    raw = raw.replace(".", "-").replace("_", "-").lower()
    return "--" + re.sub(r"[^a-z0-9-]", "", raw)


def decl(name: str, value: str, indent: str = "  ") -> str:
    return f"{indent}{name}: {value};"


def build(tokens: dict) -> str:
    meta = tokens.get("meta", {})
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out: list[str] = [
        "/* СГЕНЕРИРОВАНО tools/tokens_to_css.py — руками не править.",
        f"   Источник: design/color/tokens.json, версия {meta.get('version', '?')}"
        f" ({meta.get('status', '')}). Сборка: {stamp}. */",
        "",
        "@layer tokens {",
        ":root {",
    ]
    for key, val in tokens.get("brand", {}).items():
        out.append(decl(css_name("brand", key), val))
    for ramp, steps in tokens.get("scale", {}).items():
        for step, val in steps.items():
            out.append(decl(css_name(ramp, step), val))
    for key, val in tokens.get("annotation", {}).items():
        out.append(decl(css_name(key), val))
    for key, val in tokens.get("logo", {}).items():
        if key.endswith(".note"):
            continue
        out.append(decl(css_name(key), val))
    out.append("}")
    out.append("")

    light = tokens.get("light", {})
    dark = tokens.get("dark", {})

    def theme_block(selector: str, theme: dict, scheme: str, indent: str = "") -> None:
        out.append(f"{indent}{selector} {{")
        out.append(decl("color-scheme", scheme, indent + "  "))
        for key, val in theme.items():
            out.append(decl(css_name(key), val, indent + "  "))
        out.append(f"{indent}}}")

    # По умолчанию светлая; тёмная — по системной настройке, если пользователь не выбрал тему вручную.
    theme_block(":root, :root[data-theme=\"light\"]", light, "light")
    out.append("")
    out.append("@media (prefers-color-scheme: dark) {")
    theme_block(":root:not([data-theme=\"light\"])", dark, "dark", "  ")
    out.append("}")
    out.append("")
    # .scene-night — сцена B «Ночная смена» (фото-задания) на любой теме: те же тёмные значения.
    theme_block(":root[data-theme=\"dark\"], .scene-night", dark, "dark")
    out.append("}")
    out.append("")
    return "\n".join(out)


def main() -> int:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_IN
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT
    tokens = json.loads(src.read_text(encoding="utf-8"))
    css = build(tokens)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(css, encoding="utf-8")
    print(f"tokens.css: {dst} ({len(css.splitlines())} строк)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

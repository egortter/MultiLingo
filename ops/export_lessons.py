"""Вынести генератор Миланы и открытый сертификат учебного API в сборку сайта."""
import argparse
import ast
from pathlib import Path
import subprocess
from textwrap import indent

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "web_demo/parts/lesson_source.py"
MODULES = ("words", "grammar", "reading", "writing", "lesson_builder")


def export(read):
    sections = ['''"""Сгенерировано ops/export_lessons.py из lessons и cloud_ru/endpoint.py."""
import json
import logging
import random
import uuid
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
''']
    endpoint = read("cloud_ru/endpoint.py")
    for node in ast.parse(endpoint).body:
        if isinstance(node, ast.Assign) and node.targets[0].id in ("HOST", "PORT", "CA_CERT"):
            sections.append(ast.get_source_segment(endpoint, node))
    # Изолируем зависимости от консольного приложения и пакета app с тем же
    # именем. Передаём соединение со снимком одного профиля и клиент модели.
    sections.append("\n\ndef build(user_id, get_connection, ask, safe_task):")
    for name in MODULES:
        source = read(f"lessons/{name}.py")
        for node in ast.parse(source).body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                code = ast.get_source_segment(source, node)
                if isinstance(node, ast.FunctionDef):
                    code = "@safe_task\n" + code
                sections.append(indent("\n".join(line.rstrip() for line in code.splitlines()), "    ") + "\n")
    sections.append("    return LessonBuilder(user_id).build_lesson()\n")
    return "\n".join(sections)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ref", help="Проверенная версия уроков, например origin/main")
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()

    def read(name):
        if args.ref:
            return subprocess.check_output(["git", "show", f"{args.ref}:{name}"], cwd=ROOT, text=True)
        return (ROOT / name).read_text(encoding="utf-8")

    content = export(read)
    if args.check:
        if DEST.read_text(encoding="utf-8") != content:
            raise SystemExit("Исходники lessons и копия для сайта различаются")
    else:
        DEST.write_text(content, encoding="utf-8")

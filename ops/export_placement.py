"""Экспорт двух функций Аяза для сервиса сайта без запуска консоли словаря."""
import argparse
import ast
from pathlib import Path
import subprocess
from textwrap import indent

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "web_demo/parts/placement_source.py"


def render(source):
    definitions = {f.name: f for f in ast.parse(source).body if isinstance(f, ast.FunctionDef)}

    def function(name):
        text = ast.get_source_segment(source, definitions[name])
        return "\n".join(line.rstrip() for line in text.splitlines())

    return f'''"""Автоматически из vocabulary/main.py. Обновляется через ops/export_placement.py."""
from datetime import datetime


{function("get_test_api")}


def bind(get_connection):
    """На сайте соединением управляет API аккаунтов."""
{indent(function("update_level_after_test"), "    ")}

    return update_level_after_test
'''


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ref", help="Ревизия с обновлённым тестом, например origin/main")
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    path = "vocabulary/main.py"
    source = (subprocess.check_output(["git", "show", f"{args.ref}:{path}"], cwd=ROOT, text=True)
              if args.ref else (ROOT / path).read_text(encoding="utf-8"))
    generated = render(source)
    if args.check:
        if generated != DEST.read_text(encoding="utf-8"):
            raise SystemExit("Тест на сайте отличается от выбранной версии Аяза")
    else:
        DEST.write_text(generated, encoding="utf-8")

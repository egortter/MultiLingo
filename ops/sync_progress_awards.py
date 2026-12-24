"""Sync awards from the repository into disposable copies of the 7f906a4 site and account API."""
from hashlib import sha256
from pathlib import Path
import sys


SOURCE = Path(__file__).resolve().parents[1]
WEB = ["web_demo/static/src/stats.js"]


def read_checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected base for {path.name}. Check the deployed version.")
    return data.decode("utf-8")


def section(text, start, end):
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


def update_labels(path):
    js = read_checked(path, "b5d54026e28353b95433339e346233b1608b253dea01ab33c1539ec068f42f56")
    js = js.replace("Try four different activities.",
                    "Try {target} different activities. Flashcards don’t count towards this award.")
    js = js.replace("Try 9 different activities on the same day.",
                    "Do all {target} activities in one UTC day. Complete Vocabulary, Grammar, Reading, "
                    "Writing, Listening, Speaking and all four games.")
    js = js.replace("details.textContent = rule;", 'details.textContent = rule.replace("{target}", String(target));')
    js = js.replace(section(js, "    first_mastered:", "  };"), "")
    path.write_text(js, encoding="utf-8")


def prepare(web, backend):
    # The hosted API groups old lesson IDs and saves attempts within lesson transactions.
    # Preserve those adapters, transferring only the definitions shared with main.
    if (web.resolve() in (Path("/opt/multilingo-web/current/web_demo").resolve(), SOURCE / "web_demo")
            or backend.resolve() == Path("/opt/multilingo-accounts/backend").resolve()):
        raise RuntimeError("Stage in disposable directories first")
    schemas, api = backend / "app/schemas.py", backend / "app/main.py"
    types = read_checked(schemas, "9c9fd4f7c10d4d39a839699dfc98fab08f68c3574fe9d8ef7344170d2fb1e02f")
    site = read_checked(api, "b1f0e63557edcca475728af14c969cd172c92f8c4539057e23c7f27edabcaf6c")
    source_types = (SOURCE / "app/schemas.py").read_text(encoding="utf-8")
    main = (SOURCE / "app/main.py").read_text(encoding="utf-8")
    types = types.replace(section(types, "ALLOWED_ACTIVITY_TYPES =", "class UserRegister"),
                          section(source_types, "AWARD_ACTIVITY_TYPES =", "class UserRegister"))
    site = site.replace("    ALLOWED_ACTIVITY_TYPES,", "    ALLOWED_ACTIVITY_TYPES,\n    AWARD_ACTIVITY_TYPES,")
    endpoint = '@app.post("/api/v1/attempts"'
    site = site.replace(section(site, "def _achievements(", endpoint), section(main, "def _achievements(", endpoint))
    site = site.replace('if row["kind"] in ALLOWED_ACTIVITY_TYPES:', 'if row["kind"] in AWARD_ACTIVITY_TYPES:')
    site = site.replace(section(site, "        mastered_total = connection.execute(", "        zero_correct_count ="), "")
    site = site.replace('            "mastered_total": mastered_total,\n', "")
    if "mastered_total" in site or "NOT GLOB 'minigame_*'" not in site:
        raise RuntimeError("Unexpected aggregation logic")
    update_labels(web / "static/src/stats.js")
    schemas.write_text(types, encoding="utf-8")
    api.write_text(site, encoding="utf-8")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))

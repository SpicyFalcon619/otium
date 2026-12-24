"""Opens the real window on a small made-up library, goes through its main screens in both themes, and closes it again.

    dotnet build -c Debug -o <folder> native/Otium      (a test build: the app people get has none of this in it)
    python tests/window.py <folder> [where to put the pictures]

Nothing here touches a real library or an account. GitHub runs it after every push. It works with the PC locked, too.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILMS = [("The Paper Lighthouse", 2019), ("Nine Quiet Rooms", 2021), ("A Map of Rain", 2008), ("Orchard Street", 2015), ("The Last Ferry North", 2023)]


def library(home, theme):
    """In a process of its own: core looks at EH_HOME once."""
    code = f"""
import core
films = {FILMS!r}
items = [core.make_item("manual", medium=m, title=f"{{t}} {{end}}".strip(), year=y, status=s, rating=r, genres=["Drama", "Mystery"])
         for m, end in (("movie", ""), ("tv", "Stories"), ("anime", "Tales"), ("game", "Saga")) for (t, y), s, r in zip(films, ("completed", "planned", "in_progress", "completed", "planned"), (9, None, None, 7, None))]
core.write_source("manual", items, ["made up"])
core.save_config({{"profile": {{"name": "Test", "welcomed": True}}}})
core.build_library()
import prefs
prefs.set_look({{"theme": {theme!r}}})
"""
    subprocess.run([sys.executable, "-c", code], env=clean(home), cwd=ROOT / "scripts", check=True)


def clean(home, **more):
    env = {**os.environ, "EH_HOME": str(home), "OTIUM_DOOR": "", "OTIUM_GAMES": "", "EH_NO_AUTOSYNC": "1", **more}
    env.pop("EH_CONFIG", None)
    return env


def one(folder, pictures, theme, port):
    """The window starts in the other theme, changes to this one, and shows every screen in it."""
    home = Path(tempfile.mkdtemp(prefix="eh-test-"))
    out = Path(pictures or home / "pictures").resolve() / theme
    out.mkdir(parents=True, exist_ok=True)
    for old in [out / "report.txt", *out.glob("*.jpg")]:
        old.unlink(missing_ok=True)
    library(home, "light" if theme == "dark" else "dark")
    env = clean(home, EH_PORT=str(port), EH_ENGINE=str(ROOT), EH_AUDIT=str(out), EH_AUDIT_ONLY="smoke", EH_AUDIT_PARTS=theme, EH_AUDIT_DRAW="1", EH_AUDIT_SIZE="1280x800", OTIUM_QUIET="1", OTIUM_FEED="http://127.0.0.1:1/none")
    began = time.time()
    app = subprocess.Popen([str(Path(folder).resolve() / "Otium.exe")], env=env)
    try:
        code = app.wait(240)
    except subprocess.TimeoutExpired:
        app.kill()
        code = "it did not close by itself"
    report = (out / "report.txt").read_text(encoding="utf-8") if (out / "report.txt").exists() else ""
    broken = [x for x in report.splitlines() if "x broke:" in x]
    good = bool(report) and code == 0 and not broken
    return good, json.dumps({"theme": theme, "seconds": round(time.time() - began), "exit": code, "pictures": len(list(out.glob("*.jpg"))), "good": good}) + "\n" + (report or "no report: the window stopped before the end")


def main(folder, pictures=None):
    with ThreadPoolExecutor(2) as pool:
        done = list(pool.map(lambda x: one(folder, pictures, *x), (("dark", 8877), ("light", 8878))))
    print("\n".join(text for _, text in done))
    return 0 if all(good for good, _ in done) else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))

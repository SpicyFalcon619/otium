"""Takes Otium's registration at Google out of the file Google lets you download, and keeps it on this PC for building.

    python native/google_app.py              the newest client_secret_*.json in the Downloads folder
    python native/google_app.py <file>       that file
    python native/google_app.py --copied <client id>    the client secret is on the clipboard

It goes to scripts/google-app.json, which git ignores: Google does not allow it in public code. Nothing of it is shown here.
"""
import json
import subprocess
import sys
from pathlib import Path

TO = Path(__file__).resolve().parent.parent / "scripts" / "google-app.json"


def keep(app, word):
    TO.write_text(json.dumps({"id": app, "word": word}), encoding="utf-8")


def main(args):
    if args[:1] == ["--copied"] and len(args) == 2:
        word = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, text=True).stdout.strip()
        if not word.startswith("GOCSPX-") or len(word.split()) != 1:
            sys.exit("What is on the clipboard is not a client secret from Google.")
        keep(args[1], word)
        return print("Kept.")
    found = [Path(args[0])] if args else sorted((Path.home() / "Downloads").glob("client_secret*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not found:
        sys.exit("No client_secret*.json in the Downloads folder.")
    try:
        app = json.loads(found[0].read_text(encoding="utf-8"))["installed"]
        app, word = app["client_id"], app["client_secret"]
    except (OSError, ValueError, KeyError, TypeError):
        sys.exit(f"{found[0].name} is not the file of a desktop app from Google.")
    keep(app, word)
    print(f"Kept for app {app.split('-')[0]}. {found[0].name} can be deleted now.")


if __name__ == "__main__":
    main(sys.argv[1:])

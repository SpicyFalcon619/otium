"""Builds the Windows installer: native/out/Otium-Setup-<version>.exe

    python native/pack.py            build everything (about a minute and a half)
    python native/pack.py --quick    keep the app that was built last, only pack it again
    python native/pack.py --no-sync  without online sync, for a copy that has no registration at Google (native/google_app.py)

The installer brings its own trimmed copy of Python, so nothing has to be on the PC beforehand. Nothing is downloaded while building.
"""
import compileall
import io
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "out"
APP, PACK = OUT / "release", OUT / "pack"
DOTNET = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "dotnet" / "dotnet.exe"
VS = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft Visual Studio" / "Installer"
# Parts of Python the engine never uses: tests, windows toolkits, package tools, consoles, other people's file formats.
LEAVE = {"test", "tkinter", "idlelib", "ensurepip", "venv", "turtledemo", "lib2to3", "site-packages", "pydoc_data", "__pycache__", "sqlite3", "dbm", "curses", "unittest", "wsgiref", "xmlrpc", "_pyrepl", "asyncio", "multiprocessing", "profiling"}
LEAVE_FILES = {"turtle.py", "pydoc.py", "doctest.py", "pdb.py", "_pydecimal.py", "_pyio.py", "cProfile.py", "profile.py", "pstats.py", "antigravity.py", "this.py"}
NATIVE = ("_socket", "select", "_ssl", "_hashlib", "_bz2", "_lzma", "_queue", "_ctypes", "_decimal", "_elementtree", "pyexpat", "unicodedata", "_uuid", "_wmi")


def dotnet(folder, out):
    env = {**os.environ, "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1", "PATH": f"{DOTNET.parent};{VS};{os.environ['PATH']}"}
    r = subprocess.run([str(DOTNET), "publish", "-c", "Release", "-o", str(out), "--nologo", "-v", "q"], cwd=folder, env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout[-3000:] + r.stderr[-1000:])


def python(to: Path):
    """Python's own core, the few native parts the engine uses, and the standard library compiled into one file."""
    base = Path(sys.base_prefix)
    to.mkdir(parents=True)
    tag = f"python{sys.version_info[0]}{sys.version_info[1]}"
    for n in ("pythonw.exe", f"{tag}.dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        shutil.copy2(base / n, to / n)
    for n in NATIVE:
        shutil.copy2(base / "DLLs" / f"{n}.pyd", to)
    for n in ("libssl-3.dll", "libcrypto-3.dll", "libffi-8.dll", "zlib1.dll"):
        if (base / "DLLs" / n).exists():
            shutil.copy2(base / "DLLs" / n, to)
    shutil.copy2(base / "LICENSE.txt", to / "PYTHON-LICENSE.txt")
    import importlib._bootstrap_external as boot
    with zipfile.ZipFile(to / f"{tag}.zip", "w", zipfile.ZIP_STORED) as z:          # the installer compresses everything at once, better than a zip could
        for f in sorted((base / "Lib").rglob("*.py")):
            rel = f.relative_to(base / "Lib")
            if rel.parts[0] in LEAVE or "__pycache__" in rel.parts or "test" in rel.parts or "tests" in rel.parts or rel.name in LEAVE_FILES:
                continue
            code = compile(f.read_bytes(), str(rel), "exec", dont_inherit=True, optimize=2)
            z.writestr(zipfile.ZipInfo(rel.with_suffix(".pyc").as_posix(), (2026, 1, 1, 0, 0, 0)), boot._code_to_timestamp_pyc(code))
    (to / f"{tag}._pth").write_text(f"{tag}.zip\n.\n", encoding="ascii")          # its own library only, whatever else is on the PC


def engine(to: Path):
    to.mkdir(parents=True, exist_ok=True)
    for n in ("tracker.py", "VERSION", "CHANGELOG.md", "LICENSE", "config.example.json"):
        shutil.copy2(ROOT / n, to)
    shutil.copytree(ROOT / "scripts", to / "scripts", ignore=shutil.ignore_patterns("__pycache__", "*.log"))
    compileall.compile_dir(to, quiet=1, invalidation_mode=__import__("py_compile").PycInvalidationMode.UNCHECKED_HASH, stripdir=str(to))


def check():
    """The packed engine must start with its own Python, on an empty profile, and nothing private may be inside."""
    import tempfile
    for f in PACK.rglob("*"):
        if f.name in ("config.json", "secrets", "library.json") or f.suffix in (".token", ".log"):
            sys.exit(f"private file in the package: {f}")
    code = "import sys; sys.path.insert(0, 'scripts'); import tracker, ssl, hashlib, zipfile, xml.etree.ElementTree, csv, gzip; print('ok', file=open(sys.argv[1], 'w'))"
    note = Path(tempfile.mkdtemp(prefix="eh-test-")) / "said.txt"
    env = {"SYSTEMROOT": os.environ["SYSTEMROOT"], "EH_HOME": str(note.parent), "PATH": "", "TEMP": tempfile.gettempdir()}
    (PACK / "engine" / "probe.py").write_text(f"import sys\nsys.path.insert(0, {str(PACK / 'engine')!r})\ntry:\n    exec({code!r})\nexcept BaseException as e:\n    import traceback\n    open(sys.argv[1], 'w').write(traceback.format_exc())\n")
    subprocess.run([str(PACK / "engine" / "python" / "pythonw.exe"), str(PACK / "engine" / "probe.py"), str(note)], cwd=PACK / "engine", env=env, timeout=60)
    (PACK / "engine" / "probe.py").unlink()
    said = note.read_text() if note.exists() else "it did not start"
    if said.strip() != "ok":
        sys.exit("the packed engine does not run:\n" + said)


def main():
    version = (ROOT / "VERSION").read_text().strip()
    if not (ROOT / "scripts" / "google-app.json").exists() and "--no-sync" not in sys.argv:
        sys.exit("scripts/google-app.json is missing, so online sync would be gone from this version. Run python native/google_app.py first, or add --no-sync.")
    if "--quick" not in sys.argv or not APP.exists():
        dotnet(HERE / "Otium", APP)
    if PACK.exists():
        shutil.rmtree(PACK)
    shutil.copytree(APP, PACK, ignore=shutil.ignore_patterns("*.winmd", "*.pdb", "*.xml", "createdump.exe"))
    python(PACK / "engine" / "python")
    engine(PACK / "engine")
    check()
    dotnet(HERE / "Setup", OUT / "setup")
    stub, final = OUT / "setup" / "Setup.exe", OUT / f"Otium-Setup-{version}.exe"
    r = subprocess.run([str(stub), "--pack", str(PACK), str(final), version])
    if r.returncode or not final.exists():
        sys.exit("packing failed")
    size = sum(f.stat().st_size for f in PACK.rglob("*") if f.is_file())
    print(f"{final.name}: {final.stat().st_size / 1e6:.1f} MB, {size / 1e6:.0f} MB once installed")


if __name__ == "__main__":
    main()

"""Builds the package for the Microsoft Store: native/out/Otium-Store-<version>.msix

    python native/pack.py            first: builds the app and its engine into native/out/pack
    python native/store.py           then this: the same files as a Store package
    python native/store.py --loose   also lays the files out in native/out/store, to try the package on a PC in developer mode

The three names in native/store.json come from Partner Center (Product management, Product identity) and must match it to the letter.
The package is not signed here: Microsoft signs it when it is published.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "brand"))
from make import draw  # noqa: E402

OUT = HERE / "out"
PACK, STORE = OUT / "pack", OUT / "store"
KIT = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Windows Kits" / "10" / "bin"
GROUND = "#17151C"
ABOUT = "Your films, series, anime, games, books and music in one library, kept on your PC."

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10" xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities" IgnorableNamespaces="uap rescap">
  <Identity Name={name} Publisher={publisher} Version="{version}.0" ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>{title}</DisplayName>
    <PublisherDisplayName>{who}</PublisherDisplayName>
    <Logo>Tiles\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0" />
  </Dependencies>
  <Resources>
    <Resource Language="en-US" />
  </Resources>
  <Applications>
    <Application Id="Otium" Executable="Otium.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName={shown} Description={about} BackgroundColor="{ground}" Square150x150Logo="Tiles\\Square150x150Logo.png" Square44x44Logo="Tiles\\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Tiles\\Wide310x150Logo.png" Square71x71Logo="Tiles\\SmallTile.png" Square310x310Logo="Tiles\\LargeTile.png" ShortName="Otium" />
      </uap:VisualElements>
      <Extensions>
        <uap:Extension Category="windows.protocol"><uap:Protocol Name="otium-library"><uap:DisplayName>Otium Library</uap:DisplayName></uap:Protocol></uap:Extension>
      </Extensions>
    </Application>
  </Applications>
  <Capabilities>
    <Capability Name="internetClient" />
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
"""


def tool(name):
    found = sorted(KIT.glob(f"10.*/x64/{name}.exe"))
    if not found:
        sys.exit(f"{name}.exe is missing. It comes with the Windows SDK.")
    return found[-1]


def run(*args):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, errors="replace")
    if r.returncode:
        sys.exit((r.stdout + r.stderr)[-3000:])


def tiles(to: Path):
    """Every size Windows asks for. The mark stands on the tile's own ground; the taskbar gets it on its rounded tile, as the installer's copy has it."""
    from PIL import Image
    to.mkdir(parents=True)

    def tile(name, w, h, mark):
        for scale in (100, 125, 150, 200, 400):
            a, b, m = (round(n * scale / 100) for n in (w, h, mark))
            im = Image.new("RGBA", (a, b), GROUND)
            one = draw(m, 1.2, tile=False)
            im.alpha_composite(one, ((a - m) // 2, (b - m) // 2))
            im.save(to / f"{name}.scale-{scale}.png", optimize=True)
    tile("Square44x44Logo", 44, 44, 40)
    tile("SmallTile", 71, 71, 58)
    tile("Square150x150Logo", 150, 150, 96)
    tile("Wide310x150Logo", 310, 150, 100)
    tile("LargeTile", 310, 310, 180)
    tile("StoreLogo", 50, 50, 44)
    for n, grow in {16: 1.3, 20: 1.28, 24: 1.24, 30: 1.18, 32: 1.16, 36: 1.14, 40: 1.12, 48: 1.08, 60: 1.05, 64: 1.04, 72: 1.03, 80: 1.02, 96: 1.0, 256: 1.0}.items():
        im = draw(n, grow)
        for form in ("", "_altform-unplated", "_altform-lightunplated"):
            im.save(to / f"Square44x44Logo.targetsize-{n}{form}.png", optimize=True)


def main():
    if not (PACK / "Otium.exe").exists():
        sys.exit("Run python native/pack.py first.")
    version = (HERE.parent / "VERSION").read_text().strip()
    if (PACK / "engine" / "VERSION").read_text().strip() != version or "-" in version:
        sys.exit("native/out/pack holds another version, or this one is a beta. Run python native/pack.py again.")
    names = json.loads((HERE / "store.json").read_text(encoding="utf-8"))
    if STORE.exists():
        shutil.rmtree(STORE)
    shutil.copytree(PACK, STORE)
    tiles(STORE / "Tiles")
    (STORE / "AppxManifest.xml").write_text(MANIFEST.format(
        name=quoteattr(names["name"]), publisher=quoteattr(names["publisher"]), version=version, title=names["title"], who=names["publisherName"],
        shown=quoteattr(names["title"]), about=quoteattr(ABOUT), ground=GROUND), encoding="utf-8")
    # Windows reads one resource file in a package, resources.pri. The app's own (its screens) goes into it, together with the sizes of the tiles.
    pri, conf = tool("makepri"), OUT / "store-pri.xml"
    (STORE / "Otium.pri").unlink()
    run(pri, "createconfig", "/cf", conf, "/dq", "en-US", "/o")
    conf.write_text(CONFIG, encoding="utf-8")
    base = OUT / "store-base"
    if base.exists():
        shutil.rmtree(base)
    shutil.copytree(STORE / "Tiles", base / "Tiles")
    shutil.copy2(PACK / "Otium.pri", base / "Otium.pri")
    run(pri, "new", "/pr", base, "/cf", conf, "/mn", STORE / "AppxManifest.xml", "/of", STORE / "resources.pri", "/o")
    shutil.rmtree(base)
    conf.unlink()
    final = OUT / f"Otium-Store-{version}.msix"
    run(tool("makeappx"), "pack", "/d", STORE, "/p", final, "/o")
    if "--loose" not in sys.argv:
        shutil.rmtree(STORE)
    print(f"{final.name}: {final.stat().st_size / 1e6:.1f} MB, for {names['name']}")


CONFIG = """<?xml version="1.0" encoding="utf-8"?>
<resources targetOsVersion="10.0.0" majorVersion="1">
  <index root="\\" startIndexAt="\\">
    <default><qualifier name="Language" value="en-US" /><qualifier name="Contrast" value="standard" /><qualifier name="Scale" value="200" /><qualifier name="HomeRegion" value="001" /><qualifier name="TargetSize" value="256" /><qualifier name="LayoutDirection" value="LTR" /><qualifier name="DXFeatureLevel" value="DX9" /><qualifier name="Configuration" value="" /><qualifier name="AlternateForm" value="" /></default>
    <indexer-config type="folder" foldernameAsQualifier="true" filenameAsQualifier="true" qualifierDelimiter="." />
    <indexer-config type="PRI" />
  </index>
</resources>
"""

if __name__ == "__main__":
    main()

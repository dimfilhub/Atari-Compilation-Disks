"""Build a standalone executable for the current OS with PyInstaller (run: python build.py)."""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import PyInstaller.__main__
import screenscraper

def make_icon(image, stem):
    """An .icns (macOS) or .ico (Windows) made from `image`; None elsewhere or on failure."""
    if sys.platform not in ("darwin", "win32"):
        return None  # Linux binaries cannot embed an icon
    try:
        from PIL import Image, ImageOps
        with Image.open(image) as im:
            fitted = ImageOps.contain(im.convert("RGBA"), (1024, 1024))
        square = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        square.paste(fitted, ((1024 - fitted.width) // 2, (1024 - fitted.height) // 2))
        if sys.platform == "win32":
            out = stem.with_suffix(".ico")
            square.save(out, sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])
            return out
        out = stem.with_suffix(".icns")
        with tempfile.TemporaryDirectory() as tmp:
            iconset = Path(tmp) / "app.iconset"
            iconset.mkdir()
            for size in (16, 32, 128, 256, 512):
                for scale, suffix in ((1, ""), (2, "@2x")):
                    px = size * scale
                    square.resize((px, px), Image.LANCZOS).save(iconset / f"icon_{size}x{size}{suffix}.png")
            subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], check=True)
        return out
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None


NAME = "AtariCompDisksPlayer"
separator = ";" if sys.platform == "win32" else ":"
args = [
    "comp_disks_player.py",
    "--name", NAME,
    "--windowed",
    "--noconfirm",
    "--add-data", f"CompDisks.json{separator}.",
    "--add-data", f"disk_hashes.json{separator}.",
    "--add-data", f"no_screenshot.png{separator}.",
    "--add-data", f"images/icon.png{separator}images",
]
# ScreenScraper developer login: written from the build environment, never kept in the repository.
credentials = Path(screenscraper.CREDENTIALS_NAME)
if os.environ.get("SCREENSCRAPER_DEVID") and os.environ.get("SCREENSCRAPER_DEVPASSWORD"):
    credentials.write_text(json.dumps({"devid": os.environ["SCREENSCRAPER_DEVID"],
                                       "devpassword": os.environ["SCREENSCRAPER_DEVPASSWORD"]}), encoding="utf-8")
if credentials.exists():
    args += ["--add-data", f"{credentials}{separator}."]
else:
    print("No ScreenScraper login found: this build will not offer game details.")
# App icon: .ico on Windows, .icns on macOS (Linux binaries cannot embed one).
Path("build").mkdir(exist_ok=True)
icon = make_icon(Path("images/icon.png"), Path("build/app_icon"))
if icon:
    args += ["--icon", str(icon)]
if sys.platform != "darwin":  # Windows/Linux: single executable in dist/, next to the data folder
    args.append("--onefile")
PyInstaller.__main__.run(args)

if sys.platform == "darwin":
    # PyInstaller writes version 0.0.0 into Info.plist; use the app's own version instead.
    version = re.search(r'^APP_VERSION = "(.+)"', Path("settings_store.py").read_text(), re.M).group(1)
    app = Path("dist") / f"{NAME}.app"
    plist_path = app / "Contents" / "Info.plist"
    plist = plistlib.loads(plist_path.read_bytes())
    plist["CFBundleShortVersionString"] = plist["CFBundleVersion"] = version
    plist_path.write_bytes(plistlib.dumps(plist))
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)

# Ship the TOS ROM folder next to the app, where the player looks for `data`.
shutil.copytree("data/roms", "dist/data/roms", dirs_exist_ok=True)

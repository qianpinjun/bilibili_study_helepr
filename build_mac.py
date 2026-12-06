#!/usr/bin/env python3
"""
Build a standalone macOS .app bundle and drag-to-Applications .dmg (no App Store required).

Run on macOS (Apple Silicon arm64 or Intel x86_64 — locally or via GitHub Actions macOS runner):
    python3 build_mac.py

Outputs:
    dist/BilibiliVideoHelper.app
    dist/BilibiliVideoHelper_macOS_<arch>.dmg
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def draw_little_tv_image(size: int = 1024) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = size / 512.0

    pink = (251, 114, 153, 255)
    pink_dark = (232, 91, 132, 255)
    blue = (0, 174, 236, 255)
    white = (255, 255, 255, 255)

    draw.line([(168 * s, 54 * s), (222 * s, 126 * s)], fill=pink, width=int(26 * s))
    draw.line([(344 * s, 54 * s), (290 * s, 126 * s)], fill=pink, width=int(26 * s))
    for cx, cy in ((168, 54), (344, 54)):
        r = 16 * s
        draw.ellipse([cx * s - r, cy * s - r, cx * s + r, cy * s + r], fill=pink)

    draw.rounded_rectangle([126 * s, 412 * s, 182 * s, 466 * s], radius=int(22 * s), fill=pink_dark)
    draw.rounded_rectangle([330 * s, 412 * s, 386 * s, 466 * s], radius=int(22 * s), fill=pink_dark)
    draw.rounded_rectangle([42 * s, 110 * s, 470 * s, 434 * s], radius=int(84 * s), fill=pink)
    draw.rounded_rectangle([84 * s, 152 * s, 428 * s, 392 * s], radius=int(50 * s), fill=white)
    draw.rounded_rectangle([232 * s, 184 * s, 280 * s, 286 * s], radius=int(18 * s), fill=blue)
    draw.polygon([(176 * s, 260 * s), (336 * s, 260 * s), (256 * s, 344 * s)], fill=blue)
    draw.rounded_rectangle([166 * s, 352 * s, 346 * s, 374 * s], radius=int(11 * s), fill=pink)
    return img


def generate_icns(staging_dir: Path) -> Path:
    """Create a native macOS .icns icon using iconutil (with Pillow fallback)."""
    iconset = staging_dir / "app_icon.iconset"
    if iconset.exists():
        shutil.rmtree(iconset)
    iconset.mkdir(parents=True, exist_ok=True)

    master = draw_little_tv_image(1024)
    sizes = [
        ("icon_16x16.png", 16),
        ("icon_16x16@2x.png", 32),
        ("icon_32x32.png", 32),
        ("icon_32x32@2x.png", 64),
        ("icon_128x128.png", 128),
        ("icon_128x128@2x.png", 256),
        ("icon_256x256.png", 256),
        ("icon_256x256@2x.png", 512),
        ("icon_512x512.png", 512),
        ("icon_512x512@2x.png", 1024),
    ]
    for fname, sz in sizes:
        master.resize((sz, sz), Image.Resampling.LANCZOS).save(iconset / fname, format="PNG")

    icns_path = staging_dir / "app_icon.icns"
    if shutil.which("iconutil"):
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(icns_path)], check=True)
    else:
        master.save(icns_path, format="ICNS")
    return icns_path


def resolve_mac_ffmpeg() -> Path:
    try:
        import imageio_ffmpeg  # type: ignore

        src = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if src.is_file():
            return src
    except Exception:
        pass

    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return Path(sys_ff)
    raise RuntimeError("ffmpeg not found. Install imageio-ffmpeg or `brew install ffmpeg`.")


def build_dmg(app_bundle: Path, dmg_path: Path) -> None:
    """Package .app + Applications symlink + first-open note into a clean macOS .dmg."""
    dmg_stage = app_bundle.parent / "_dmg_stage"
    if dmg_stage.exists():
        shutil.rmtree(dmg_stage)
    dmg_stage.mkdir(parents=True, exist_ok=True)

    shutil.copytree(app_bundle, dmg_stage / app_bundle.name, symlinks=True)
    os.symlink("/Applications", dmg_stage / "Applications")
    (dmg_stage / "How to Open on Mac.txt").write_text(
        "Bilibili Study Video Helper (macOS)\n"
        "===================================\n\n"
        "1. Drag BilibiliVideoHelper.app into the Applications folder.\n"
        "2. Because this app is not distributed through the Apple App Store,\n"
        "   the FIRST time you open it:\n"
        "   - Right-click (or Control-click) BilibiliVideoHelper.app -> Open -> Open.\n"
        "   - If macOS still says 'damaged' or 'unverified', open Terminal and run:\n"
        "       xattr -cr /Applications/BilibiliVideoHelper.app\n"
        "3. Tip: Clicking the red X hides the window while keeping the app running in the Dock.\n"
        "   Press Cmd+Q (or Dock -> Quit) to exit completely.\n",
        encoding="utf-8",
    )

    if dmg_path.exists():
        dmg_path.unlink()

    subprocess.run(
        [
            "hdiutil",
            "create",
            "-volname",
            "Bilibili Video Helper",
            "-srcfolder",
            str(dmg_stage),
            "-ov",
            "-format",
            "UDZO",
            str(dmg_path),
        ],
        check=True,
    )
    shutil.rmtree(dmg_stage, ignore_errors=True)


def main() -> int:
    if sys.platform != "darwin":
        print(
            "Error: PyInstaller cannot cross-compile macOS .app bundles from Windows/Linux.\n"
            "Run this script on a Mac, or use the GitHub Actions macOS workflow (.github/workflows/build-mac.yml).",
            file=sys.stderr,
        )
        return 1

    root = Path(__file__).resolve().parent
    staging_dir = root / "build_assets_mac"
    staging_dir.mkdir(exist_ok=True)

    icns_path = generate_icns(staging_dir)
    print(f"Generated macOS icon: {icns_path}")

    ff_src = resolve_mac_ffmpeg()
    staged_ff = staging_dir / "ffmpeg"
    shutil.copy2(ff_src, staged_ff)
    os.chmod(staged_ff, 0o755)
    print(f"Staged macOS ffmpeg: {staged_ff} ({staged_ff.stat().st_size / 1048576:.1f} MB)")

    # Use --onedir + --windowed on macOS to produce a standard instant-launch .app bundle
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "BilibiliVideoHelper",
        "--osx-bundle-identifier",
        "com.checkriver.bilibilivideohelper",
        "--icon",
        str(icns_path),
        "--add-binary",
        f"{staged_ff}:.",
        "--exclude-module",
        "imageio_ffmpeg",
        "--exclude-module",
        "pystray",
        "--collect-data",
        "customtkinter",
        "--collect-submodules",
        "yt_dlp",
        str(root / "bili_gui.py"),
    ]

    print("Building BilibiliVideoHelper.app...")
    res = subprocess.run(cmd, cwd=root)
    if res.returncode != 0:
        return res.returncode

    app_bundle = root / "dist" / "BilibiliVideoHelper.app"
    if not app_bundle.is_dir():
        print("Error: BilibiliVideoHelper.app was not created.", file=sys.stderr)
        return 1

    # Ad-hoc sign so Apple Silicon macOS allows launching cleanly
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app_bundle)], check=False)

    arch = platform.machine().lower()  # arm64 or x86_64
    dmg_path = root / "dist" / f"BilibiliVideoHelper_macOS_{arch}.dmg"
    print(f"Packaging {dmg_path.name}...")
    build_dmg(app_bundle, dmg_path)

    print(f"\nSuccess! Created:\n  {app_bundle}\n  {dmg_path} ({dmg_path.stat().st_size / 1048576:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

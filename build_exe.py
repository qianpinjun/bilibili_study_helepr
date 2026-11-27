#!/usr/bin/env python3
"""
Build a standalone Windows .exe for Bilibili Study Video Helper using PyInstaller.

Bundles Python, CustomTkinter GUI (with assets), Bilibili Little-TV custom icon,
yt-dlp, qrcode, Pillow, and a compact ffmpeg.exe (from imageio-ffmpeg).
Never bundles personal cookies.txt or downloads/.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def resolve_ffmpeg_source() -> Path:
    """Prefer compact imageio-ffmpeg binary; fall back to system ffmpeg."""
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

    raise RuntimeError(
        "No ffmpeg binary found. Install imageio-ffmpeg (pip install imageio-ffmpeg) or add ffmpeg to PATH."
    )


def draw_little_tv_image(size: int = 512) -> Image.Image:
    """Render a crisp Bilibili-inspired Little TV (小电视) icon with download badge."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = size / 512.0

    pink = (251, 114, 153, 255)       # #FB7299 Bilibili Sakura Pink
    pink_dark = (232, 91, 132, 255)   # #E85B84
    blue = (0, 174, 236, 255)         # #00AEEC Bilibili Sky Blue
    white = (255, 255, 255, 255)

    # Two little TV antennas on top
    draw.line([(168 * s, 54 * s), (222 * s, 126 * s)], fill=pink, width=int(26 * s))
    draw.line([(344 * s, 54 * s), (290 * s, 126 * s)], fill=pink, width=int(26 * s))
    for cx, cy in ((168, 54), (344, 54)):
        r = 16 * s
        draw.ellipse([cx * s - r, cy * s - r, cx * s + r, cy * s + r], fill=pink)

    # Little TV feet
    draw.rounded_rectangle([126 * s, 412 * s, 182 * s, 466 * s], radius=int(22 * s), fill=pink_dark)
    draw.rounded_rectangle([330 * s, 412 * s, 386 * s, 466 * s], radius=int(22 * s), fill=pink_dark)

    # Main TV body
    draw.rounded_rectangle([42 * s, 110 * s, 470 * s, 434 * s], radius=int(84 * s), fill=pink)

    # Inner white TV screen
    draw.rounded_rectangle([84 * s, 152 * s, 428 * s, 392 * s], radius=int(50 * s), fill=white)

    # Cute sky-blue download arrow inside the screen
    draw.rounded_rectangle([232 * s, 184 * s, 280 * s, 286 * s], radius=int(18 * s), fill=blue)
    draw.polygon(
        [(176 * s, 260 * s), (336 * s, 260 * s), (256 * s, 344 * s)],
        fill=blue,
    )
    draw.rounded_rectangle([166 * s, 352 * s, 346 * s, 374 * s], radius=int(11 * s), fill=pink)

    return img


def generate_app_icon(out_path: Path) -> Path:
    img = draw_little_tv_image(512)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(
        out_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    return out_path


def main() -> int:
    root = Path(__file__).resolve().parent
    staging_dir = root / "build_assets"
    staging_dir.mkdir(exist_ok=True)

    icon_path = generate_app_icon(staging_dir / "app_icon.ico")
    print(f"Generated Bilibili Little-TV icon at {icon_path}")

    ffmpeg_src = resolve_ffmpeg_source()
    staged_ffmpeg = staging_dir / "ffmpeg.exe"
    shutil.copy2(ffmpeg_src, staged_ffmpeg)
    size_mb = staged_ffmpeg.stat().st_size / (1024 * 1024)
    print(f"Staged ffmpeg.exe from {ffmpeg_src} ({size_mb:.1f} MB)")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "BilibiliVideoHelper",
        "--icon",
        str(icon_path),
        "--add-data",
        f"{icon_path};.",
        "--add-binary",
        f"{staged_ffmpeg};.",
        "--exclude-module",
        "imageio_ffmpeg",
        "--collect-data",
        "customtkinter",
        "--collect-submodules",
        "yt_dlp",
        str(root / "bili_gui.py"),
    ]

    print("Running PyInstaller...")
    result = subprocess.run(cmd, cwd=root)
    if result.returncode != 0:
        return result.returncode

    exe_path = root / "dist" / "BilibiliVideoHelper.exe"
    if exe_path.is_file():
        exe_mb = exe_path.stat().st_size / (1024 * 1024)
        print(f"\nSuccess! Standalone exe created at:\n  {exe_path} ({exe_mb:.1f} MB)")
        print("Share ONLY this .exe (never bundle or share your personal cookies.txt).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

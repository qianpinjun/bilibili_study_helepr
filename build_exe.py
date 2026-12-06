#!/usr/bin/env python3
"""
Build BOTH standalone Windows executables using PyInstaller:
1. dist/BilibiliVideoHelper.exe        — Main Bilibili-styled desktop app (stays in tray/process on X)
2. dist/BilibiliVideoHelper_Setup.exe  — Self-contained Installer Wizard that installs to PC + creates Desktop shortcut (桌面快捷方式)

Never bundles personal cookies.txt or downloads/.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def resolve_ffmpeg_source() -> Path:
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

    # 1. Build main application exe
    main_cmd = [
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
        "--collect-submodules",
        "pystray",
        str(root / "bili_gui.py"),
    ]

    print("\n[1/2] Building BilibiliVideoHelper.exe...")
    res1 = subprocess.run(main_cmd, cwd=root)
    if res1.returncode != 0:
        return res1.returncode

    app_exe = root / "dist" / "BilibiliVideoHelper.exe"
    if not app_exe.is_file():
        print("Error: BilibiliVideoHelper.exe was not created.", file=sys.stderr)
        return 1

    app_mb = app_exe.stat().st_size / (1024 * 1024)
    print(f"Created {app_exe} ({app_mb:.1f} MB)")

    # 2. Build self-contained Setup Installer exe (bundles BilibiliVideoHelper.exe + icon)
    setup_cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "BilibiliVideoHelper_Setup",
        "--icon",
        str(icon_path),
        "--add-data",
        f"{icon_path};.",
        "--add-data",
        f"{app_exe};.",
        "--collect-data",
        "customtkinter",
        str(root / "installer_gui.py"),
    ]

    print("\n[2/2] Building BilibiliVideoHelper_Setup.exe...")
    res2 = subprocess.run(setup_cmd, cwd=root)
    if res2.returncode != 0:
        return res2.returncode

    setup_exe = root / "dist" / "BilibiliVideoHelper_Setup.exe"
    if setup_exe.is_file():
        setup_mb = setup_exe.stat().st_size / (1024 * 1024)
        print(f"\nSuccess! Built both executables:")
        print(f"  App:       {app_exe} ({app_mb:.1f} MB)")
        print(f"  Installer: {setup_exe} ({setup_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

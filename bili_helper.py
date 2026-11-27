#!/usr/bin/env python3
"""
Simple Bilibili video & subtitle downloader for personal study (powered by yt-dlp).

Uses your own authorized Bilibili session (via browser cookies or cookies.txt)
for higher-quality streams available to your account, and ffmpeg for merging
video/audio streams. Does not bypass DRM or access controls.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

try:
    import yt_dlp
except ImportError:
    print(
        "Missing dependency: yt-dlp.\n"
        "Install it with:\n"
        "    pip install -r requirements.txt\n"
        "or:\n"
        "    pip install yt-dlp",
        file=sys.stderr,
    )
    sys.exit(1)


BV_PATTERN = re.compile(r"^(BV[0-9A-Za-z]{10})$")


def normalize_url(target: str) -> str:
    """Allow passing either a full Bilibili URL or a bare BV ID."""
    target = target.strip()
    if BV_PATTERN.match(target):
        return f"https://www.bilibili.com/video/{target}"
    return target


def build_format_selector(quality: str, audio_only: bool) -> str:
    if audio_only:
        return "bestaudio/best"
    if quality == "1080p":
        return "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
    if quality == "720p":
        return "bestvideo[height<=720]+bestaudio/best[height<=720]/best"
    return "bestvideo+bestaudio/best"


def build_ydl_options(args: argparse.Namespace) -> dict:
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.playlist:
        outtmpl = str(
            output_dir / "%(playlist_title,title)s" / "%(playlist_index)02d - %(title)s [%(id)s].%(ext)s"
        )
    else:
        outtmpl = str(output_dir / "%(title)s [%(id)s].%(ext)s")

    postprocessors = []
    if args.audio_only:
        postprocessors.append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        )

    if args.subtitles:
        postprocessors.append(
            {
                "key": "FFmpegSubtitlesConvertor",
                "format": "srt",
            }
        )

    opts: dict = {
        "format": build_format_selector(args.quality, args.audio_only),
        "outtmpl": outtmpl,
        "noplaylist": not args.playlist,
        "merge_output_format": "mp4" if not args.audio_only else None,
        "postprocessors": postprocessors,
        "writesubtitles": args.subtitles,
        "writeautomaticsub": args.subtitles,
        "subtitleslangs": [lang.strip() for lang in args.sub_langs.split(",") if lang.strip()],
        "ignoreerrors": args.playlist,
        "retries": 3,
        "fragment_retries": 3,
        "concurrent_fragment_downloads": 3,
        # Respect rate limits gently
        "sleep_interval_requests": 1,
    }

    # Remove None values
    opts = {k: v for k, v in opts.items() if v is not None}

    if args.cookies:
        cookie_path = Path(args.cookies).resolve()
        if not cookie_path.is_file():
            raise FileNotFoundError(f"Cookie file not found: {cookie_path}")
        opts["cookiefile"] = str(cookie_path)
    elif args.browser:
        opts["cookiesfrombrowser"] = (args.browser.lower(),)

    return opts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download Bilibili videos/audio/subtitles for personal language study."
    )
    parser.add_argument(
        "urls",
        nargs="*",
        help="One or more Bilibili video URLs or BV IDs (e.g. BV1xx411c7mD). If omitted, prompts interactively.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="downloads",
        help="Output directory (default: ./downloads)",
    )
    parser.add_argument(
        "-q",
        "--quality",
        choices=["best", "1080p", "720p"],
        default="1080p",
        help="Preferred max video quality (default: 1080p)",
    )
    parser.add_argument(
        "--audio-only",
        action="store_true",
        help="Extract MP3 audio only (handy for French listening practice)",
    )
    parser.add_argument(
        "--subtitles",
        action="store_true",
        help="Download available subtitles and convert them to .srt",
    )
    parser.add_argument(
        "--sub-langs",
        default="fr,fr-FR,zh-CN,zh-Hans,ai-zh,en",
        help="Comma-separated subtitle language codes (default: fr,fr-FR,zh-CN,zh-Hans,ai-zh,en)",
    )
    parser.add_argument(
        "-p",
        "--playlist",
        action="store_true",
        help="Download all parts / episodes in a multi-part video or collection",
    )
    parser.add_argument(
        "-c",
        "--cookies",
        help="Path to a Netscape-format cookies.txt exported from your logged-in browser",
    )
    parser.add_argument(
        "-b",
        "--browser",
        choices=["firefox", "chrome", "edge", "brave", "opera", "vivaldi"],
        help="Read cookies directly from a logged-in browser (Firefox is most reliable on Windows)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not shutil.which("ffmpeg"):
        print(
            "Warning: ffmpeg was not found on PATH. Video/audio merging and MP3/SRT conversion may fail.",
            file=sys.stderr,
        )

    urls = list(args.urls)
    if not urls:
        raw = input("Paste Bilibili video URL or BV ID: ").strip()
        if not raw:
            print("No URL provided. Exiting.")
            return 0
        urls = [raw]

        if not args.cookies and not args.browser:
            cookie_file = Path("cookies.txt")
            if cookie_file.is_file():
                use_local = input("Found ./cookies.txt. Use it for your Bilibili account? [Y/n]: ").strip().lower()
                if use_local in ("", "y", "yes"):
                    args.cookies = str(cookie_file)

        if not args.subtitles:
            want_subs = input("Download subtitles (.srt) if available? [Y/n]: ").strip().lower()
            if want_subs in ("", "y", "yes"):
                args.subtitles = True

    normalized_urls = [normalize_url(u) for u in urls]

    try:
        ydl_opts = build_ydl_options(args)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Saving to: {Path(args.output).resolve()}")
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download(normalized_urls)
    except yt_dlp.utils.DownloadError as exc:
        print(f"\nDownload failed: {exc}", file=sys.stderr)
        if args.browser in ("chrome", "edge"):
            print(
                "Tip: On Windows, Chrome/Edge lock or encrypt cookies while running. "
                "Try closing the browser, using --browser firefox, or exporting cookies.txt "
                "and passing --cookies cookies.txt.",
                file=sys.stderr,
            )
        return 1

    print("\nDone!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

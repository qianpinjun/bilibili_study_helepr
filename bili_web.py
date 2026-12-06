#!/usr/bin/env python3
"""
Local Web Server for Bilibili Study Video Helper (serves web/index.html on 127.0.0.1).

Zero third-party web framework dependencies (uses Python's built-in ThreadingHTTPServer).
Reuses the same private %LOCALAPPDATA% settings & cookies.txt as bili_gui.py.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.cookiejar
import io
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import qrcode
import yt_dlp


URL_RE = re.compile(r"https?://[^\s<>\"'】）)\],，。；;]+", re.IGNORECASE)
BV_RE = re.compile(r"\b(BV[0-9A-Za-z]{10})\b")
AV_RE = re.compile(r"\b(av\d+)\b", re.IGNORECASE)
PARTS_RANGE_RE = re.compile(r"^\s*\d+(\s*-\s*\d+)?(\s*,\s*\d+(\s*-\s*\d+)?)*\s*$")
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)

# Double-hashed server API token (sha256("api:" + sha256("bili-study-v1:" + code)))
EXPECTED_API_TOKEN_HASH = "2b0bb29327c607c056a695b5146147c50269cd0ff5409eb72171cd683d5c6290"


def verify_api_token(token: str) -> bool:
    if not token:
        return False
    digest = hashlib.sha256(("api:" + token).encode("utf-8")).hexdigest()
    return hmac.compare_digest(digest, EXPECTED_API_TOKEN_HASH)


class DownloadCancelled(Exception):
    pass


def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_bundle_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def get_user_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        path = Path(base) / "BilibiliVideoHelper"
    else:
        path = Path.home() / ".config" / "BilibiliVideoHelper"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_default_downloads_dir() -> Path:
    dl = Path.home() / "Downloads" / "Bilibili"
    try:
        dl.mkdir(parents=True, exist_ok=True)
        return dl
    except Exception:
        fallback = get_app_dir() / "downloads"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def find_ffmpeg() -> str | None:
    for path in (
        get_bundle_dir() / "ffmpeg.exe",
        get_app_dir() / "ffmpeg.exe",
        get_app_dir() / "build_assets" / "ffmpeg.exe",
    ):
        if path.is_file():
            return str(path)
    try:
        import imageio_ffmpeg  # type: ignore

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def find_index_html() -> Path:
    for rel in (("docs", "index.html"), ("web", "index.html")):
        for base in (get_bundle_dir(), get_app_dir()):
            p = base.joinpath(*rel)
            if p.is_file():
                return p
    raise FileNotFoundError("docs/index.html not found")


def strip_ansi(text: str) -> str:
    return ANSI_ESCAPE.sub("", text)


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def build_format_selector(quality: str, universal_h264: bool) -> str:
    if quality == "audio":
        return "bestaudio/best"
    hf = "[height<=1080]" if quality == "1080p" else ("[height<=720]" if quality == "720p" else "")
    if universal_h264:
        return (
            f"bestvideo{hf}[vcodec^=avc]+bestaudio[acodec^=mp4a]/"
            f"bestvideo{hf}[vcodec^=avc]+bestaudio/"
            f"bestvideo{hf}+bestaudio/"
            f"best{hf}/best"
        )
    return f"bestvideo{hf}+bestaudio/best{hf}/best"


def _make_cookie(name: str, value: str, expires: int | None = None) -> http.cookiejar.Cookie:
    return http.cookiejar.Cookie(
        version=0,
        name=name,
        value=value,
        port=None,
        port_specified=False,
        domain=".bilibili.com",
        domain_specified=True,
        domain_initial_dot=True,
        path="/",
        path_specified=True,
        secure=False,
        expires=expires,
        discard=False,
        comment=None,
        comment_url=None,
        rest={},
        rfc2109=False,
    )


def fetch_account_dict(cookie_path: Path | None) -> dict:
    if not cookie_path or not cookie_path.is_file():
        return {"logged_in": False, "has_cookie_file": False}
    try:
        jar = http.cookiejar.MozillaCookieJar(str(cookie_path))
        jar.load(ignore_discard=True, ignore_expires=True)
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        req = urllib.request.Request(
            "https://api.bilibili.com/x/web-interface/nav",
            headers={"User-Agent": USER_AGENT, "Referer": "https://www.bilibili.com/"},
        )
        with opener.open(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        data = payload.get("data") or {}
        if data.get("isLogin"):
            return {
                "logged_in": True,
                "uname": data.get("uname") or "Bilibili User",
                "is_vip": bool(data.get("vipStatus") == 1),
                "has_cookie_file": True,
                "cookie_name": cookie_path.name,
            }
    except Exception:
        pass
    return {"logged_in": False, "has_cookie_file": True, "cookie_name": cookie_path.name}


def fetch_video_preview(url: str, cookie_path: Path | None = None) -> dict | None:
    """Fetch Bilibili video title, UP主, duration, parts count, and proxied cover URL."""
    target = url.strip()
    if not target:
        return None

    # Primary: use yt-dlp metadata extraction (handles b23.tv, cookies, 412, bangumi, playlists cleanly)
    try:
        opts: dict = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "extract_flat": "in_playlist",
            "skip_download": True,
        }
        if cookie_path and cookie_path.is_file():
            opts["cookiefile"] = str(cookie_path)
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=False)
        if isinstance(info, dict):
            entries = info.get("entries")
            parts = len(entries) if isinstance(entries, list) and entries else int(info.get("playlist_count") or 1)
            first_entry = entries[0] if (isinstance(entries, list) and entries and isinstance(entries[0], dict)) else None
            title = info.get("title") or (first_entry.get("title") if first_entry else "") or ""
            owner = (
                info.get("uploader")
                or info.get("channel")
                or (first_entry.get("uploader") if first_entry else "")
                or ""
            )
            dur = info.get("duration") or (first_entry.get("duration") if first_entry else 0) or 0
            pic = (info.get("thumbnail") or (first_entry.get("thumbnail") if first_entry else "") or "").replace(
                "http://", "https://"
            )
            if title:
                return {
                    "title": title,
                    "owner": owner,
                    "duration": format_duration(int(dur)) if dur else "",
                    "parts": max(1, parts),
                    "cover_proxy": f"/api/cover?url={urllib.parse.quote(pic, safe='')}" if pic else "",
                }
    except Exception:
        pass

    return None


class AppState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.data_dir = get_user_data_dir()
        self.settings_path = self.data_dir / "settings.json"
        self.private_cookie_path = self.data_dir / "cookies.txt"
        self.ffmpeg_path = find_ffmpeg()

        self.cookie_path: Path | None = None
        if self.private_cookie_path.is_file():
            self.cookie_path = self.private_cookie_path
        elif (get_app_dir() / "cookies.txt").is_file():
            self.cookie_path = get_app_dir() / "cookies.txt"

        self.settings = self._load_settings()
        self.account = {"logged_in": False, "has_cookie_file": bool(self.cookie_path)}
        self.qr_sessions: dict[str, dict] = {}
        self.file_tokens: dict[str, Path] = {}

        self.cancel_event = threading.Event()
        self.job = {
            "running": False,
            "progress": 0.0,
            "status_text": "Ready to download." if self.ffmpeg_path else "Warning: ffmpeg not found.",
            "logs": [],
            "files": [],
            "result": None,
            "done_seq": 0,
        }

        # Refresh cached account info asynchronously at startup
        threading.Thread(target=self.refresh_account, daemon=True).start()

    def _load_settings(self) -> dict:
        try:
            if self.settings_path.is_file():
                return json.loads(self.settings_path.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def save_settings(self, updates: dict) -> None:
        with self.lock:
            self.settings.update(updates)
            try:
                self.settings_path.parent.mkdir(parents=True, exist_ok=True)
                self.settings_path.write_text(
                    json.dumps(self.settings, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            except Exception:
                pass

    def refresh_account(self) -> dict:
        info = fetch_account_dict(self.cookie_path)
        with self.lock:
            self.account = info
        return info

    def append_log(self, line: str) -> None:
        clean = strip_ansi(str(line)).strip()
        if not clean or clean.startswith("[debug]"):
            return
        with self.lock:
            self.job["logs"].append(clean)
            if len(self.job["logs"]) > 400:
                self.job["logs"] = self.job["logs"][-400:]

    def register_file(self, filepath: str) -> None:
        p = Path(filepath)
        if not p.is_file():
            return
        with self.lock:
            # Avoid duplicates
            for existing in self.job["files"]:
                if existing.get("_path") == str(p):
                    return
            token = secrets.token_urlsafe(16)
            self.file_tokens[token] = p
            size_mb = round(p.stat().st_size / (1024 * 1024), 2)
            self.job["files"].append(
                {
                    "token": token,
                    "name": p.name,
                    "size_mb": f"{size_mb:.2f}",
                    "_path": str(p),
                }
            )

    def start_qr(self) -> dict:
        jar = http.cookiejar.MozillaCookieJar(str(self.private_cookie_path))
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        req = urllib.request.Request(
            "https://passport.bilibili.com/x/passport-login/web/qrcode/generate",
            headers={"User-Agent": USER_AGENT, "Referer": "https://www.bilibili.com/"},
        )
        with opener.open(req, timeout=10) as resp:
            gen = json.loads(resp.read().decode("utf-8"))
        if gen.get("code") != 0:
            raise RuntimeError(gen.get("message") or "Failed to generate QR code")

        qr_url = gen["data"]["url"]
        qr_key = gen["data"]["qrcode_key"]

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(qr_url)
        qr.make(fit=True)
        buf = io.BytesIO()
        qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

        sid = secrets.token_urlsafe(12)
        with self.lock:
            # Keep only recent sessions
            if len(self.qr_sessions) > 10:
                self.qr_sessions.clear()
            self.qr_sessions[sid] = {"jar": jar, "opener": opener, "qr_key": qr_key}

        return {"session_id": sid, "qr_data_url": data_url}

    def poll_qr(self, sid: str) -> dict:
        with self.lock:
            sess = self.qr_sessions.get(sid)
        if not sess:
            return {"state": "expired"}

        opener = sess["opener"]
        jar: http.cookiejar.MozillaCookieJar = sess["jar"]
        poll_url = (
            "https://passport.bilibili.com/x/passport-login/web/qrcode/poll?qrcode_key="
            + urllib.parse.quote(sess["qr_key"])
        )
        req = urllib.request.Request(
            poll_url,
            headers={"User-Agent": USER_AGENT, "Referer": "https://www.bilibili.com/"},
        )
        with opener.open(req, timeout=10) as resp:
            polled = json.loads(resp.read().decode("utf-8"))
        data = polled.get("data") or {}
        code = data.get("code")

        if code == 86101:
            return {"state": "waiting"}
        if code == 86090:
            return {"state": "scanned"}
        if code == 86038:
            with self.lock:
                self.qr_sessions.pop(sid, None)
            return {"state": "expired"}
        if code == 0:
            cb_url = data.get("url") or ""
            default_exp = int(time.time()) + 86400 * 180
            if cb_url:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(cb_url).query)
                exp_vals = qs.get("Expires")
                exp_ts = int(exp_vals[0]) if exp_vals and exp_vals[0].isdigit() else default_exp
                existing = {c.name for c in jar}
                for k in ("DedeUserID", "DedeUserID__ckMd5", "SESSDATA", "bili_jct"):
                    if k in qs and qs[k] and k not in existing:
                        jar.set_cookie(_make_cookie(k, qs[k][0], exp_ts))
            try:
                home = urllib.request.Request("https://www.bilibili.com/", headers={"User-Agent": USER_AGENT})
                with opener.open(home, timeout=8) as r:
                    r.read(512)
            except Exception:
                pass
            for c in jar:
                if c.expires is None:
                    c.expires = default_exp
                    c.discard = False

            self.private_cookie_path.parent.mkdir(parents=True, exist_ok=True)
            jar.save(str(self.private_cookie_path), ignore_discard=True, ignore_expires=True)
            with self.lock:
                self.cookie_path = self.private_cookie_path
                self.qr_sessions.pop(sid, None)
            acct = self.refresh_account()
            return {"state": "success", "account": acct}

        return {"state": "error", "message": data.get("message") or f"Code {code}"}

    def logout(self) -> None:
        with self.lock:
            if self.cookie_path and self.cookie_path == self.private_cookie_path and self.cookie_path.is_file():
                try:
                    self.cookie_path.unlink()
                except Exception:
                    pass
            self.cookie_path = None
            self.account = {"logged_in": False, "has_cookie_file": False}

    def start_download(self, payload: dict) -> None:
        urls = [str(u).strip() for u in (payload.get("urls") or []) if str(u).strip()]
        if not urls:
            raise ValueError("No valid URLs provided.")

        playlist = bool(payload.get("playlist", False))
        parts_range = str(payload.get("parts_range") or "").strip() if playlist else ""
        if parts_range and not PARTS_RANGE_RE.match(parts_range):
            raise ValueError("Invalid parts range. Use format like '1-5, 8'.")

        raw_out = str(payload.get("output_dir") or "").strip()
        output_dir = Path(raw_out).resolve() if raw_out else get_default_downloads_dir()
        output_dir.mkdir(parents=True, exist_ok=True)

        with self.lock:
            if self.job["running"]:
                raise RuntimeError("A download is already running.")
            self.cancel_event.clear()
            self.job["running"] = True
            self.job["progress"] = 0.0
            self.job["status_text"] = "Preparing download..."
            self.job["logs"] = [f"URLs ({len(urls)}): {', '.join(urls)}", f"Output: {output_dir}"]
            self.job["files"] = []
            self.job["result"] = None
            cookie_file = str(self.cookie_path) if (self.cookie_path and self.cookie_path.is_file()) else None

        params = {
            "urls": urls,
            "output_dir": output_dir,
            "quality": str(payload.get("quality") or "1080p"),
            "subtitles": bool(payload.get("subtitles", True)),
            "compat_h264": bool(payload.get("compat_h264", True)),
            "playlist": playlist,
            "parts_range": re.sub(r"\s+", "", parts_range) if parts_range else None,
            "save_cover": bool(payload.get("save_cover", False)),
            "save_danmaku": bool(payload.get("save_danmaku", False)),
            "cookie_file": cookie_file,
        }
        threading.Thread(target=self._download_worker, args=(params,), daemon=True).start()

    def _download_worker(self, params: dict) -> None:
        quality = params["quality"]
        audio_only = quality == "audio"
        playlist = params["playlist"]
        subtitles = params["subtitles"]
        danmaku = params["save_danmaku"]
        output_dir: Path = params["output_dir"]

        fmt = build_format_selector(quality, params["compat_h264"])
        if playlist:
            outtmpl = str(
                output_dir / "%(playlist_title,title)s" / "%(playlist_index)02d - %(title)s [%(id)s].%(ext)s"
            )
        else:
            outtmpl = str(output_dir / "%(title)s [%(id)s].%(ext)s")

        postprocessors = []
        if audio_only:
            postprocessors.append(
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
            )

        sub_langs: list[str] = []
        if subtitles:
            sub_langs.extend(["fr", "fr-.*", "ai-fr", "zh.*", "ai-zh", "en", "en-.*"])
        if danmaku:
            sub_langs.append("danmaku")

        completed_ids: set[str] = set()
        errors: list[str] = []
        app_state = self

        class WebLogger:
            def debug(self, msg: str) -> None:
                app_state.append_log(msg)

            def info(self, msg: str) -> None:
                app_state.append_log(msg)

            def warning(self, msg: str) -> None:
                app_state.append_log(f"Warning: {msg}")

            def error(self, msg: str) -> None:
                clean = strip_ansi(str(msg)).strip()
                if clean:
                    errors.append(clean)
                    app_state.append_log(f"Error: {clean}")

        def progress_hook(d: dict) -> None:
            if self.cancel_event.is_set():
                raise DownloadCancelled("Cancelled by user")
            status = d.get("status")
            info = d.get("info_dict") or {}
            pl_idx = info.get("playlist_index")
            pl_cnt = info.get("n_entries") or info.get("playlist_count")
            prefix = f"[{pl_idx}/{pl_cnt}] " if (pl_idx and pl_cnt and pl_cnt > 1) else ""

            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                frac = (downloaded / total) if total else 0.0
                speed = strip_ansi(str(d.get("_speed_str") or "")).strip()
                eta = strip_ansi(str(d.get("_eta_str") or "")).strip()
                fname = Path(d.get("filename") or "").name
                text = f"{prefix}{frac * 100:.1f}%"
                if speed:
                    text += f" · {speed}"
                if eta:
                    text += f" · ETA {eta}"
                if fname:
                    text += f" · {fname[:42]}"
                with self.lock:
                    self.job["progress"] = frac
                    self.job["status_text"] = text
            elif status == "finished":
                vid = info.get("id") or d.get("filename")
                if vid:
                    completed_ids.add(str(vid))
                with self.lock:
                    self.job["progress"] = 1.0
                    self.job["status_text"] = f"{prefix}Merging with ffmpeg..."
                # Register direct single-file outputs (if no postprocessor replaces it)
                fname = d.get("filename")
                if fname and not any(fname.endswith(ext) for ext in (".m4s", ".f30080.mp4", ".part")):
                    if Path(fname).suffix.lower() in (".mp4", ".mp3", ".mkv", ".m4a"):
                        self.register_file(fname)

        def postprocessor_hook(d: dict) -> None:
            if d.get("status") == "finished":
                fp = (d.get("info_dict") or {}).get("filepath")
                if fp:
                    self.register_file(fp)

        ydl_opts: dict = {
            "format": fmt,
            "outtmpl": outtmpl,
            "noplaylist": not playlist,
            "postprocessors": postprocessors,
            "writesubtitles": bool(sub_langs),
            "writeautomaticsub": subtitles,
            "subtitleslangs": sub_langs if sub_langs else ["fr", "zh.*", "en"],
            "writethumbnail": params["save_cover"],
            "ignoreerrors": playlist,
            "windowsfilenames": True,
            "trim_file_name": 100,
            "retries": 3,
            "fragment_retries": 3,
            "concurrent_fragment_downloads": 3,
            "sleep_interval_requests": 1,
            "logger": WebLogger(),
            "progress_hooks": [progress_hook],
            "postprocessor_hooks": [postprocessor_hook],
            "no_color": True,
        }
        if params["parts_range"]:
            ydl_opts["playlist_items"] = params["parts_range"]
        if not audio_only:
            ydl_opts["merge_output_format"] = "mp4"
        if self.ffmpeg_path:
            ydl_opts["ffmpeg_location"] = self.ffmpeg_path
        if params["cookie_file"]:
            ydl_opts["cookiefile"] = params["cookie_file"]

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ret = ydl.download(params["urls"])
            ok_count = len(completed_ids)
            err_count = len(errors)
            with self.lock:
                self.job["running"] = False
                self.job["done_seq"] += 1
                if ret != 0 or err_count > 0:
                    if ok_count > 0:
                        self.job["result"] = "partial"
                        self.job["status_text"] = f"Finished with warnings ({ok_count} succeeded, {max(err_count, 1)} failed)."
                    else:
                        self.job["result"] = "error"
                        self.job["progress"] = 0.0
                        self.job["status_text"] = errors[-1] if errors else "Download failed."
                else:
                    self.job["result"] = "ok"
                    self.job["progress"] = 1.0
                    self.job["status_text"] = "Download finished!"
        except DownloadCancelled:
            with self.lock:
                self.job["running"] = False
                self.job["progress"] = 0.0
                self.job["result"] = "cancelled"
                self.job["status_text"] = "Cancelled."
                self.job["done_seq"] += 1
        except Exception as exc:
            msg = strip_ansi(str(exc))
            self.append_log(f"Error: {msg}")
            with self.lock:
                self.job["running"] = False
                self.job["progress"] = 0.0
                self.job["result"] = "error"
                self.job["status_text"] = msg
                self.job["done_seq"] += 1


def make_handler(app_state: AppState, index_html_path: Path):
    ALLOWED_ORIGINS = {
        "https://bilifetch.checkriver.com",
        "https://qianpinjun.github.io",
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            # Keep terminal output quiet and clean
            return

        def _allowed_origin(self) -> str | None:
            origin = (self.headers.get("Origin") or "").strip()
            if not origin:
                return None
            if origin in ALLOWED_ORIGINS:
                return origin
            parsed = urllib.parse.urlparse(origin)
            if parsed.hostname in ("127.0.0.1", "localhost"):
                return origin
            return None

        def _send_cors_headers(self) -> None:
            origin = self._allowed_origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Private-Network", "true")

        def do_OPTIONS(self) -> None:
            origin = self._allowed_origin()
            if not origin:
                self.send_response(HTTPStatus.FORBIDDEN)
                self.end_headers()
                return
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Access-Token")
            self.send_header("Access-Control-Max-Age", "600")
            self.end_headers()

        def _send_json(self, obj: dict, status: int = 200) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 1_048_576:
                return {}
            body = self.rfile.read(length)
            return json.loads(body.decode("utf-8"))

        def _check_origin(self) -> bool:
            origin = self.headers.get("Origin")
            if not origin:
                return True
            return self._allowed_origin() is not None

        def _is_authorized(self, qs: dict[str, list[str]] | None = None) -> bool:
            token = (self.headers.get("X-Access-Token") or "").strip()
            if not token and qs:
                token = (qs.get("tk") or [""])[0].strip()
            return verify_api_token(token)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path in ("/", "/index.html"):
                html = index_html_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(html)
                return

            if path == "/wechat_pay.jpg":
                img_path = index_html_path.parent / "wechat_pay.jpg"
                if not img_path.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                img_bytes = img_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(img_bytes)))
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                self.wfile.write(img_bytes)
                return

            if path.startswith("/api/") and not self._is_authorized(qs):
                self._send_json({"error": "Unauthorized"}, 401)
                return

            if path == "/api/status":
                with app_state.lock:
                    job_copy = {
                        "running": app_state.job["running"],
                        "progress": app_state.job["progress"],
                        "status_text": app_state.job["status_text"],
                        "logs": list(app_state.job["logs"]),
                        "files": [
                            {k: v for k, v in f.items() if k != "_path"}
                            for f in app_state.job["files"]
                        ],
                        "result": app_state.job["result"],
                        "done_seq": app_state.job["done_seq"],
                    }
                    payload = {
                        "ffmpeg": bool(app_state.ffmpeg_path),
                        "default_output_dir": str(get_default_downloads_dir()),
                        "settings": dict(app_state.settings),
                        "account": dict(app_state.account),
                        "job": job_copy,
                    }
                self._send_json(payload)
                return

            if path == "/api/cover":
                raw_url = (qs.get("url") or [""])[0]
                u = urllib.parse.urlparse(raw_url)
                host = (u.hostname or "").lower()
                if u.scheme not in ("http", "https") or not host.endswith(".hdslb.com"):
                    self.send_error(HTTPStatus.FORBIDDEN, "Disallowed cover host")
                    return
                try:
                    req = urllib.request.Request(
                        raw_url,
                        headers={"User-Agent": USER_AGENT, "Referer": "https://www.bilibili.com/"},
                    )
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        img_bytes = resp.read()
                        ctype = resp.headers.get("Content-Type") or "image/jpeg"
                    self.send_response(HTTPStatus.OK)
                    self._send_cors_headers()
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(img_bytes)))
                    self.send_header("Cache-Control", "public, max-age=3600")
                    self.end_headers()
                    self.wfile.write(img_bytes)
                except Exception:
                    self.send_error(HTTPStatus.BAD_GATEWAY, "Cover fetch failed")
                return

            if path == "/api/qr/poll":
                sid = (qs.get("id") or [""])[0]
                try:
                    self._send_json(app_state.poll_qr(sid))
                except Exception as exc:
                    self._send_json({"state": "error", "message": str(exc)}, 500)
                return

            if path == "/api/file":
                token = (qs.get("token") or [""])[0]
                with app_state.lock:
                    fp = app_state.file_tokens.get(token)
                if not fp or not fp.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                    return
                size = fp.stat().st_size
                encoded_name = urllib.parse.quote(fp.name)
                self.send_response(HTTPStatus.OK)
                self._send_cors_headers()
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{encoded_name}")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with fp.open("rb") as f:
                    shutil.copyfileobj(f, self.wfile, length=65536)
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            if not self._check_origin():
                self._send_json({"error": "Forbidden origin"}, 403)
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            if path.startswith("/api/") and not self._is_authorized(qs):
                self._send_json({"error": "Unauthorized"}, 401)
                return

            try:
                body = self._read_json()
            except Exception:
                self._send_json({"error": "Invalid JSON body"}, 400)
                return

            if path == "/api/preview":
                url = str(body.get("url") or "")
                self._send_json({"preview": fetch_video_preview(url, app_state.cookie_path)})
                return

            if path == "/api/qr/start":
                try:
                    self._send_json(app_state.start_qr())
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 500)
                return

            if path == "/api/logout":
                app_state.logout()
                self._send_json({"ok": True})
                return

            if path == "/api/settings":
                app_state.save_settings(body)
                self._send_json({"ok": True})
                return

            if path == "/api/download":
                try:
                    app_state.start_download(body)
                    self._send_json({"ok": True})
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, 400)
                except RuntimeError as exc:
                    self._send_json({"error": str(exc)}, 409)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 500)
                return

            if path == "/api/cancel":
                app_state.cancel_event.set()
                with app_state.lock:
                    if app_state.job["running"]:
                        app_state.job["status_text"] = "Cancelling..."
                self._send_json({"ok": True})
                return

            if path == "/api/open-folder":
                raw_out = str(body.get("output_dir") or "").strip()
                folder = Path(raw_out).resolve() if raw_out else get_default_downloads_dir()
                folder.mkdir(parents=True, exist_ok=True)
                try:
                    if sys.platform == "win32":
                        os.startfile(str(folder))  # type: ignore[attr-defined]
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", str(folder)])
                    else:
                        subprocess.Popen(["xdg-open", str(folder)])
                    self._send_json({"ok": True})
                except Exception as exc:
                    self._send_json({"error": str(exc)}, 500)
                return

            self._send_json({"error": "Not found"}, 404)

    return Handler


def pick_available_port(preferred: int = 8765) -> int:
    for port in range(preferred, preferred + 25):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Bilibili Study Video Helper local web UI.")
    parser.add_argument("--port", type=int, default=8765, help="Local port (default: 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    index_html = find_index_html()
    state = AppState()
    port = pick_available_port(args.port)
    url = f"http://127.0.0.1:{port}/"

    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state, index_html))
    print(f"Bilibili Study Video Helper Web UI running at {url}")
    print("Press Ctrl+C to stop.")

    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

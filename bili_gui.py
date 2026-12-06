#!/usr/bin/env python3
"""
Bilibili Study Video Helper — Bilibili-styled standalone desktop GUI
(CustomTkinter + yt-dlp + bundled ffmpeg + QR Login + Floating Watch Popup).

Features:
- Bilibili-inspired Sakura Pink & Sky Blue UI with Little-TV mascot icon
- Floating Watch Assistant: automatically pops up a sleek mini UI when watching
  Bilibili in your browser or copying a Bilibili link, with 1-click Grab / Open / Quick Download
- Live Bilibili Video Preview card (cover thumbnail, UP主, duration, parts count)
- Official Bilibili App QR Code Login (saved privately in %LOCALAPPDATA%, never bundled)
- Universal MP4 (H.264 + AAC) for PowerPoint & Windows Media Player compatibility
- Subtitles (.srt), Cover (.jpg), Danmaku (.xml), MP3 audio, and Multi-part range (分P选择)
- EN / 中文 / FR switcher + Light/Dark mode
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import http.cookiejar
import io
import json
import os
import queue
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
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import qrcode
import yt_dlp
from PIL import Image, ImageDraw

try:
    import pystray  # type: ignore
except Exception:
    pystray = None


URL_RE = re.compile(r"https?://[^\s<>\"'】）)\],，。；;]+", re.IGNORECASE)
BV_RE = re.compile(r"\b(BV[0-9A-Za-z]{10})\b")
AV_RE = re.compile(r"\b(av\d+)\b", re.IGNORECASE)
PARTS_RANGE_RE = re.compile(r"^\s*\d+(\s*-\s*\d+)?(\s*,\s*\d+(\s*-\s*\d+)?)*\s*$")
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)

# Platform-native fonts
UI_FONT = "Segoe UI" if sys.platform == "win32" else ("Helvetica Neue" if sys.platform == "darwin" else "DejaVu Sans")
MONO_FONT = "Consolas" if sys.platform == "win32" else ("Menlo" if sys.platform == "darwin" else "Monospace")

# Bilibili Official-Inspired Palette
BILI_PINK = "#FB7299"
BILI_PINK_HOVER = "#E85B84"
BILI_PINK_SOFT = ("#FFF0F5", "#2D1E25")
BILI_BLUE = "#00AEEC"
BILI_BLUE_HOVER = "#0095CC"
BILI_BLUE_SOFT = ("#EBF8FF", "#182933")
DANGER = "#EF4444"
DANGER_HOVER = "#DC2626"
SUCCESS = "#16A34A"
BG_COLOR = ("#F6F7F8", "#17181A")
CARD_BG = ("#FFFFFF", "#202124")
CARD_BORDER = ("#E3E5E7", "#2F3134")
TEXT_PRIMARY = ("#18191C", "#F1F2F3")
TEXT_MUTED = ("#61666D", "#9499A0")
SUBTLE_BTN = ("#F1F2F3", "#2A2C30")
SUBTLE_BTN_HOVER = ("#E3E5E7", "#36393F")


TRANSLATIONS: dict[str, dict[str, str]] = {
    "EN": {
        "window_title": "Bilibili Study Video Helper",
        "app_title": "Bilibili Video Helper",
        "app_subtitle": "Save videos, MP3 audio & subtitles for language study",
        "mini_btn": "Mini Popup",
        "watch_toggle": "Watch Popup",
        "not_logged_in": "Not logged in · Standard quality",
        "checking_login": "Checking saved Bilibili login...",
        "logged_in_as": "{name}",
        "vip_badge": "大会员",
        "user_badge": "Logged in",
        "using_cookie_file": "Using {name}",
        "qr_login_btn": "QR Login",
        "cookie_btn": "cookies.txt",
        "logout_btn": "Log Out",
        "links_title": "Video Links or BV IDs",
        "links_hint": "Paste Bilibili links, share text, b23.tv links, or BV IDs...",
        "links_count_0": "No links",
        "links_count_1": "1 link ready",
        "links_count_n": "{n} links ready",
        "paste": "Paste",
        "clear": "Clear",
        "preview_loading": "Fetching Bilibili video info...",
        "preview_parts": "{n} parts",
        "options_title": "Format & Bilibili Options",
        "quality_label": "Quality",
        "q_1080p": "1080p MP4",
        "q_best": "Best MP4",
        "q_720p": "720p MP4",
        "q_audio": "MP3 Audio",
        "opt_subs": "Subtitles (.srt)",
        "opt_compat": "Universal MP4 (H.264 / PowerPoint)",
        "opt_playlist": "All parts / playlist",
        "opt_cover": "Save cover (.jpg)",
        "opt_danmaku": "Save danmaku (.xml)",
        "parts_label": "Parts (optional):",
        "parts_placeholder": "e.g. 1-5, 8 (blank = all)",
        "invalid_parts_title": "Invalid Parts Range",
        "invalid_parts_msg": "Please enter a valid parts range like '1-5' or '1,3,5-8', or leave it blank.",
        "folder_label": "Save to",
        "browse": "Browse",
        "open_folder": "Open Folder",
        "download": "Start Download",
        "downloading_btn": "Downloading...",
        "cancel": "Cancel",
        "ready": "Ready. Tip: Watch Popup pops up automatically while browsing Bilibili!",
        "ready_no_ffmpeg": "Warning: ffmpeg not found; video merging may fail.",
        "starting": "Fetching video streams...",
        "merging": "Merging audio & video with ffmpeg...",
        "cancelling": "Cancelling after current chunk...",
        "done_status": "Download finished!",
        "done_partial": "Finished with warnings ({ok} succeeded, {err} failed).",
        "stopped": "Stopped.",
        "grab_failed_tip": "Couldn't auto-read browser URL — press Ctrl+C in Bilibili, then Paste.",
        "show_logs": "Details ▾",
        "hide_logs": "Details ▴",
        "no_url_title": "No Links Found",
        "no_url_msg": "Please paste at least one Bilibili video link, share text, or BV ID.",
        "done_title": "Download Complete",
        "done_msg": "Saved successfully! Click 'Open Folder' to view your files.",
        "partial_title": "Completed with Warnings",
        "partial_msg": "{ok} item(s) succeeded, {err} failed.\nCheck Details for more info.",
        "fail_title": "Download Failed",
        "logout_title": "Log Out",
        "logout_msg": "Remove the saved Bilibili login session from this PC?",
        "exit_title": "Download in Progress",
        "exit_msg": "A download is currently running. Cancel and close the app?",
        "qr_title": "Bilibili QR Code Login",
        "qr_heading": "Scan with the Bilibili Phone App",
        "qr_sub": "Your login is stored privately on this PC only.",
        "qr_loading": "Generating QR code...",
        "qr_waiting": "Waiting for scan...",
        "qr_scanned": "Scanned! Tap 'Confirm' on your phone.",
        "qr_expired": "QR code expired. Click Refresh.",
        "qr_saving": "Login confirmed! Saving session...",
        "qr_refresh": "Refresh",
        "qr_success_title": "Login Successful",
        "qr_success_msg": "Signed in to Bilibili!\n{name}\nYou can now download videos & CC subtitles at your account's quality.",
        # Floating popup strings
        "float_watching_tag": "Watching Bilibili",
        "float_copied_tag": "Bilibili Link Copied",
        "float_mini_tag": "Bilibili Helper",
        "float_mini_sub": "Click Open or browse Bilibili",
        "float_grab": "Grab & Open",
        "float_quick_dl": "Quick Download",
        "float_open": "Open",
    },
    "中文": {
        "window_title": "B站学习视频下载助手",
        "app_title": "B站学习视频助手",
        "app_subtitle": "轻松保存 Bilibili 视频、音频与字幕，支持看片自动弹出",
        "mini_btn": "悬浮小窗",
        "watch_toggle": "看片浮窗",
        "not_logged_in": "未登录 · 普通画质",
        "checking_login": "正在检查登录状态...",
        "logged_in_as": "{name}",
        "vip_badge": "大会员",
        "user_badge": "已登录",
        "using_cookie_file": "已加载 {name}",
        "qr_login_btn": "扫码登录",
        "cookie_btn": "cookies",
        "logout_btn": "退出",
        "links_title": "视频链接或 BV 号",
        "links_hint": "粘贴 B站链接、分享文案、b23.tv 短链或 BV 号（支持多个）...",
        "links_count_0": "未检测到链接",
        "links_count_1": "已识别 1 个链接",
        "links_count_n": "已识别 {n} 个链接",
        "paste": "粘贴",
        "clear": "清空",
        "preview_loading": "正在获取 B站视频封面与信息...",
        "preview_parts": "共 {n} P",
        "options_title": "清晰度与 B站专属选项",
        "quality_label": "清晰度",
        "q_1080p": "1080p MP4",
        "q_best": "最高画质 MP4",
        "q_720p": "720p MP4",
        "q_audio": "仅 MP3 音频",
        "opt_subs": "下载字幕 (.srt)",
        "opt_compat": "通用兼容 MP4（H.264 / PPT 可播）",
        "opt_playlist": "下载全部分 P / 合集",
        "opt_cover": "保存封面 (.jpg)",
        "opt_danmaku": "保存弹幕 (.xml)",
        "parts_label": "分P范围（可选）：",
        "parts_placeholder": "例如 1-5, 8（留空=全部）",
        "invalid_parts_title": "分P范围格式有误",
        "invalid_parts_msg": "请输入类似 '1-5' 或 '1,3,5-8' 的格式，或留空下载全部。",
        "folder_label": "保存到",
        "browse": "选择",
        "open_folder": "打开文件夹",
        "download": "开始下载",
        "downloading_btn": "下载中...",
        "cancel": "取消",
        "ready": "准备就绪。提示：在浏览器看 B站时会自动弹出悬浮小窗！",
        "ready_no_ffmpeg": "提示：未检测到 ffmpeg，音视频合并可能失败。",
        "starting": "正在解析视频流...",
        "merging": "正在使用 ffmpeg 合并音视频...",
        "cancelling": "正在取消当前下载...",
        "done_status": "下载完成！",
        "done_partial": "部分完成（成功 {ok} 个，失败 {err} 个）。",
        "stopped": "已停止。",
        "grab_failed_tip": "未能自动读取浏览器地址，请在 B站页面按 Ctrl+C 复制链接后粘贴。",
        "show_logs": "日志 ▾",
        "hide_logs": "日志 ▴",
        "no_url_title": "未检测到链接",
        "no_url_msg": "请先粘贴至少一个 B站视频链接、分享文案或 BV 号。",
        "done_title": "下载完成",
        "done_msg": "保存成功！点击“打开文件夹”即可查看文件。",
        "partial_title": "部分下载完成",
        "partial_msg": "成功 {ok} 个，失败 {err} 个。\n请展开日志查看详情。",
        "fail_title": "下载失败",
        "logout_title": "退出登录",
        "logout_msg": "确定删除本机保存的 B站登录凭证并退出吗？",
        "exit_title": "正在下载",
        "exit_msg": "当前有任务正在下载，确定取消并关闭软件吗？",
        "qr_title": "哔哩哔哩扫码登录",
        "qr_heading": "请使用手机哔哩哔哩 App 扫码",
        "qr_sub": "登录凭证仅保存在本机，不会上传或分享给他人。",
        "qr_loading": "正在生成二维码...",
        "qr_waiting": "等待扫码...",
        "qr_scanned": "已扫码！请在手机上点击“确认登录”。",
        "qr_expired": "二维码已过期，请点击刷新。",
        "qr_saving": "登录成功！正在保存会话...",
        "qr_refresh": "刷新二维码",
        "qr_success_title": "登录成功",
        "qr_success_msg": "B站账号登录成功！\n{name}\n现在可以下载账号支持的高清画质与字幕了。",
        "float_watching_tag": "正在看 B站",
        "float_copied_tag": "检测到 B站链接",
        "float_mini_tag": "B站视频助手",
        "float_mini_sub": "点击展开主窗口，或浏览 B站自动提示",
        "float_grab": "抓取导入",
        "float_quick_dl": "一键下载",
        "float_open": "打开",
    },
    "FR": {
        "window_title": "Assistant Vidéo Bilibili",
        "app_title": "Assistant Vidéo Bilibili",
        "app_subtitle": "Téléchargez vidéos, MP3 et sous-titres Bilibili facilement",
        "mini_btn": "Mini-bulle",
        "watch_toggle": "Bulle auto",
        "not_logged_in": "Non connecté · Qualité standard",
        "checking_login": "Vérification de la session...",
        "logged_in_as": "{name}",
        "vip_badge": "VIP 大会员",
        "user_badge": "Connecté",
        "using_cookie_file": "Fichier : {name}",
        "qr_login_btn": "QR Code",
        "cookie_btn": "cookies.txt",
        "logout_btn": "Quitter",
        "links_title": "Liens vidéo ou identifiants BV",
        "links_hint": "Collez des liens Bilibili, texte partagé, b23.tv ou codes BV...",
        "links_count_0": "Aucun lien",
        "links_count_1": "1 lien prêt",
        "links_count_n": "{n} liens prêts",
        "paste": "Coller",
        "clear": "Effacer",
        "preview_loading": "Chargement des infos Bilibili...",
        "preview_parts": "{n} parties",
        "options_title": "Format et options Bilibili",
        "quality_label": "Qualité",
        "q_1080p": "1080p MP4",
        "q_best": "Meilleur MP4",
        "q_720p": "720p MP4",
        "q_audio": "Audio MP3",
        "opt_subs": "Sous-titres (.srt)",
        "opt_compat": "MP4 universel (H.264 / PowerPoint)",
        "opt_playlist": "Toute la playlist / parties",
        "opt_cover": "Miniature (.jpg)",
        "opt_danmaku": "Danmaku (.xml)",
        "parts_label": "Parties (optionnel) :",
        "parts_placeholder": "ex. 1-5, 8 (vide = tout)",
        "invalid_parts_title": "Plage invalide",
        "invalid_parts_msg": "Entrez une plage valide comme '1-5' ou '1,3,5-8', ou laissez vide.",
        "folder_label": "Dossier",
        "browse": "Parcourir",
        "open_folder": "Ouvrir",
        "download": "Télécharger",
        "downloading_btn": "Téléchargement...",
        "cancel": "Annuler",
        "ready": "Prêt. Astuce : une bulle apparaît automatiquement quand vous regardez Bilibili !",
        "ready_no_ffmpeg": "Attention : ffmpeg introuvable ; la fusion peut échouer.",
        "starting": "Analyse de la vidéo...",
        "merging": "Fusion audio/vidéo avec ffmpeg...",
        "cancelling": "Annulation en cours...",
        "done_status": "Téléchargement terminé !",
        "done_partial": "Terminé avec erreurs ({ok} réussis, {err} échoués).",
        "stopped": "Arrêté.",
        "grab_failed_tip": "Impossible de lire l'URL du navigateur — faites Ctrl+C puis Coller.",
        "show_logs": "Détails ▾",
        "hide_logs": "Détails ▴",
        "no_url_title": "Aucun lien",
        "no_url_msg": "Veuillez coller au moins un lien Bilibili ou un identifiant BV.",
        "done_title": "Terminé",
        "done_msg": "Téléchargement réussi ! Cliquez sur « Ouvrir » pour voir vos fichiers.",
        "partial_title": "Terminé avec avertissements",
        "partial_msg": "{ok} réussi(s), {err} échoué(s).\nConsultez les détails.",
        "fail_title": "Échec",
        "logout_title": "Déconnexion",
        "logout_msg": "Supprimer la session Bilibili enregistrée sur cet ordinateur ?",
        "exit_title": "Téléchargement en cours",
        "exit_msg": "Un téléchargement est en cours. Annuler et quitter ?",
        "qr_title": "Connexion Bilibili par QR Code",
        "qr_heading": "Scannez avec l'application Bilibili",
        "qr_sub": "Votre session reste enregistrée uniquement sur cet ordinateur.",
        "qr_loading": "Génération du QR code...",
        "qr_waiting": "En attente du scan...",
        "qr_scanned": "Scanné ! Confirmez sur votre téléphone.",
        "qr_expired": "QR code expiré. Cliquez sur Actualiser.",
        "qr_saving": "Connexion confirmée ! Enregistrement...",
        "qr_refresh": "Actualiser",
        "qr_success_title": "Connexion réussie",
        "qr_success_msg": "Connecté à Bilibili !\n{name}\nVous pouvez télécharger en haute qualité.",
        "float_watching_tag": "Vidéo Bilibili détectée",
        "float_copied_tag": "Lien Bilibili copié",
        "float_mini_tag": "Assistant Bilibili",
        "float_mini_sub": "Cliquez Ouvrir ou regardez Bilibili",
        "float_grab": "Capturer",
        "float_quick_dl": "Télécharger",
        "float_open": "Ouvrir",
    },
}


class DownloadCancelled(Exception):
    """Raised inside yt-dlp progress hook when the user cancels."""


# ---------------------------------------------------------------------------
# Brand Icon & Image Helpers
# ---------------------------------------------------------------------------

def make_little_tv_pil(size: int = 128) -> Image.Image:
    """Draw a crisp Bilibili Little-TV (小电视) icon at runtime."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = size / 512.0

    pink = (251, 114, 153, 255)
    pink_dark = (232, 91, 132, 255)
    blue = (0, 174, 236, 255)
    white = (255, 255, 255, 255)

    draw.line([(168 * s, 54 * s), (222 * s, 126 * s)], fill=pink, width=max(2, int(28 * s)))
    draw.line([(344 * s, 54 * s), (290 * s, 126 * s)], fill=pink, width=max(2, int(28 * s)))
    for cx, cy in ((168, 54), (344, 54)):
        r = 16 * s
        draw.ellipse([cx * s - r, cy * s - r, cx * s + r, cy * s + r], fill=pink)

    draw.rounded_rectangle([126 * s, 412 * s, 182 * s, 466 * s], radius=max(2, int(22 * s)), fill=pink_dark)
    draw.rounded_rectangle([330 * s, 412 * s, 386 * s, 466 * s], radius=max(2, int(22 * s)), fill=pink_dark)
    draw.rounded_rectangle([42 * s, 110 * s, 470 * s, 434 * s], radius=max(4, int(84 * s)), fill=pink)
    draw.rounded_rectangle([84 * s, 152 * s, 428 * s, 392 * s], radius=max(3, int(50 * s)), fill=white)
    draw.rounded_rectangle([232 * s, 184 * s, 280 * s, 286 * s], radius=max(2, int(18 * s)), fill=blue)
    draw.polygon([(176 * s, 260 * s), (336 * s, 260 * s), (256 * s, 344 * s)], fill=blue)
    draw.rounded_rectangle([166 * s, 352 * s, 346 * s, 374 * s], radius=max(2, int(11 * s)), fill=pink)
    return img


def make_rounded_cover(pil_img: Image.Image, size: tuple[int, int], duration_str: str) -> Image.Image:
    """Crop/resize Bilibili cover to 16:9 with rounded corners and duration pill."""
    w, h = size
    img = pil_img.convert("RGBA")
    src_w, src_h = img.size
    target_ratio = w / h
    src_ratio = src_w / max(src_h, 1)
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    img = img.resize((w, h), Image.Resampling.LANCZOS)

    # Rounded mask
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w, h], radius=10, fill=255)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)

    if duration_str:
        draw = ImageDraw.Draw(out)
        pill_w = max(40, len(duration_str) * 7 + 12)
        pill_h = 18
        x0 = w - pill_w - 6
        y0 = h - pill_h - 6
        draw.rounded_rectangle([x0, y0, w - 6, h - 6], radius=4, fill=(0, 0, 0, 175))
        draw.text((x0 + 6, y0 + 3), duration_str, fill=(255, 255, 255, 255))

    return out


# ---------------------------------------------------------------------------
# Paths, Parsers & Bilibili Public API Helpers
# ---------------------------------------------------------------------------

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
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "BilibiliVideoHelper"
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


def find_icon_path() -> Path | None:
    for candidate in (
        get_bundle_dir() / "app_icon.ico",
        get_app_dir() / "build_assets" / "app_icon.ico",
        get_app_dir() / "app_icon.ico",
    ):
        if candidate.is_file():
            return candidate
    return None


def find_ffmpeg() -> str | None:
    names = ("ffmpeg.exe",) if sys.platform == "win32" else ("ffmpeg", "ffmpeg.exe")
    for base in (get_bundle_dir(), get_app_dir()):
        for name in names:
            path = base / name
            if path.is_file():
                if sys.platform != "win32":
                    try:
                        os.chmod(path, 0o755)
                    except Exception:
                        pass
                return str(path)
    try:
        import imageio_ffmpeg  # type: ignore

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def extract_urls(raw_text: str) -> list[str]:
    """Extract clean Bilibili video URLs from share captions, short links, or bare BV/av IDs."""
    found: list[str] = []
    seen: set[str] = set()

    def add(url: str) -> None:
        if url not in seen:
            seen.add(url)
            found.append(url)

    remainder = raw_text
    for match in URL_RE.finditer(raw_text):
        url = match.group(0).rstrip(".,;:!?】）)]\"'")
        if url:
            add(url)
            remainder = remainder.replace(match.group(0), " ")

    for match in BV_RE.finditer(remainder):
        add(f"https://www.bilibili.com/video/{match.group(1)}")

    for match in AV_RE.finditer(remainder):
        add(f"https://www.bilibili.com/video/{match.group(1).lower()}")

    return found


def is_bilibili_url(url: str) -> bool:
    low = url.lower()
    return ("bilibili.com/" in low) or ("b23.tv/" in low)


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def build_format_selector(quality: str, universal_h264: bool) -> str:
    if quality == "audio":
        return "bestaudio/best"

    height_filter = ""
    if quality == "1080p":
        height_filter = "[height<=1080]"
    elif quality == "720p":
        height_filter = "[height<=720]"

    if universal_h264:
        return (
            f"bestvideo{height_filter}[vcodec^=avc]+bestaudio[acodec^=mp4a]/"
            f"bestvideo{height_filter}[vcodec^=avc]+bestaudio/"
            f"bestvideo{height_filter}+bestaudio/"
            f"best{height_filter}/best"
        )
    return f"bestvideo{height_filter}+bestaudio/best{height_filter}/best"


def strip_ansi(text: str) -> str:
    return ANSI_ESCAPE.sub("", text)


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


def fetch_account_info(cookie_path: Path) -> tuple[str, bool] | None:
    """Return (nickname, is_vip) if cookies.txt is a valid logged-in Bilibili session."""
    if not cookie_path.is_file():
        return None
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
            uname = data.get("uname") or "Bilibili User"
            return uname, bool(data.get("vipStatus") == 1)
    except Exception:
        pass
    return None


def fetch_video_preview(url: str, cookie_path: Path | None = None) -> dict | None:
    """Fetch Bilibili video title, UP主, duration, parts count, and PIL cover thumbnail (412-safe via yt-dlp)."""
    target = url.strip()
    if not target:
        return None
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
        if not isinstance(info, dict):
            return None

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
        dur_sec = info.get("duration") or (first_entry.get("duration") if first_entry else 0) or 0
        duration = format_duration(int(dur_sec)) if dur_sec else ""
        pic_url = (info.get("thumbnail") or (first_entry.get("thumbnail") if first_entry else "") or "").replace(
            "http://", "https://"
        )
        if not title:
            return None

        cover_img = None
        if pic_url:
            try:
                img_req = urllib.request.Request(
                    pic_url,
                    headers={"User-Agent": USER_AGENT, "Referer": "https://www.bilibili.com/"},
                )
                with urllib.request.urlopen(img_req, timeout=8) as img_resp:
                    raw = img_resp.read()
                cover_img = make_rounded_cover(Image.open(io.BytesIO(raw)), (144, 81), duration)
            except Exception:
                cover_img = None

        return {
            "url": url,
            "title": title,
            "owner": owner,
            "duration": duration,
            "parts": max(1, parts),
            "cover_img": cover_img,
        }
    except Exception:
        return None


def load_settings(path: Path) -> dict:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def save_settings(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Safe Win32 Helpers (Watch Detector, Non-Activating Popup, Thread-Safe Clipboard)
# ---------------------------------------------------------------------------

def win32_get_foreground_bili_info() -> tuple[int, str, bool] | None:
    """
    If the user's active foreground window is a browser watching a Bilibili video
    (and NOT our own app), return (hwnd, clean_video_title, is_fullscreen).
    """
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None

        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None

        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0 or length > 512:
            return None
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value

        marker = "_哔哩哔哩_bilibili"
        idx = title.find(marker)
        if idx == -1:
            return None

        video_title = title[:idx].strip()
        if not video_title:
            return None

        # Check if window covers full primary screen (fullscreen video playback)
        rect = wintypes.RECT()
        is_fullscreen = False
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            sw = user32.GetSystemMetrics(0)
            sh = user32.GetSystemMetrics(1)
            if (rect.right - rect.left) >= sw and (rect.bottom - rect.top) >= sh:
                is_fullscreen = True

        return int(hwnd), video_title, is_fullscreen
    except Exception:
        return None


def get_clipboard_text() -> str | None:
    """Thread-safe cross-platform clipboard reader (Win32 on Windows, pbpaste on macOS)."""
    if sys.platform == "win32":
        return win32_get_clipboard_text()
    if sys.platform == "darwin":
        try:
            out = subprocess.check_output(["pbpaste"], timeout=1.5)
            return out.decode("utf-8", errors="ignore")
        except Exception:
            return None
    return None


def macos_get_foreground_bili_info() -> tuple[str, str] | None:
    """
    On macOS, detect if the frontmost browser (Chrome/Safari/Edge/Arc/Brave) is on a Bilibili video
    and return (video_title, video_url) cleanly via AppleScript.
    """
    if sys.platform != "darwin":
        return None
    script = r'''
    tell application "System Events"
      set frontApp to name of first application process whose frontmost is true
    end tell
    if frontApp is in {"Google Chrome", "Microsoft Edge", "Arc", "Brave Browser"} then
      tell application frontApp
        if (count of windows) > 0 then
          set t to title of active tab of front window
          set u to URL of active tab of front window
          return t & "\n" & u
        end if
      end tell
    else if frontApp is "Safari" then
      tell application "Safari"
        if (count of windows) > 0 then
          set t to name of current tab of front window
          set u to URL of current tab of front window
          return t & "\n" & u
        end if
      end tell
    end if
    '''
    try:
        out = subprocess.check_output(["osascript", "-e", script], stderr=subprocess.DEVNULL, timeout=1.5)
        lines = out.decode("utf-8", errors="ignore").strip().splitlines()
        if len(lines) >= 2:
            raw_title, raw_url = lines[0].strip(), lines[1].strip()
            if is_bilibili_url(raw_url):
                marker = "_哔哩哔哩_bilibili"
                clean_title = raw_title.split(marker)[0].strip() if marker in raw_title else raw_title
                return clean_title or raw_url, raw_url
    except Exception:
        pass
    return None


def win32_get_clipboard_text() -> str | None:
    """Thread-safe Windows clipboard text reader."""
    if sys.platform != "win32":
        return None
    CF_UNICODETEXT = 13
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.GetClipboardData.restype = ctypes.c_void_p

    if not user32.OpenClipboard(None):
        return None
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    except Exception:
        return None
    finally:
        user32.CloseClipboard()


def win32_set_clipboard_text(text: str) -> None:
    """Thread-safe Windows clipboard text writer."""
    if sys.platform != "win32":
        return
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]

    if not user32.OpenClipboard(None):
        return
    try:
        user32.EmptyClipboard()
        data = (text + "\0").encode("utf-16-le")
        hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not hmem:
            return
        ptr = kernel32.GlobalLock(hmem)
        if not ptr:
            return
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(hmem)
        user32.SetClipboardData(CF_UNICODETEXT, hmem)
    except Exception:
        pass
    finally:
        user32.CloseClipboard()


def win32_send_ctrl_key(vk_code: int) -> None:
    """Send Ctrl+<key> cleanly using Win32 SendInput."""
    if sys.platform != "win32":
        return

    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    VK_CONTROL = 0x11

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("_pad", ctypes.c_byte * 32)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]

    def make_key(vk: int, up: bool = False) -> INPUT:
        inp = INPUT()
        inp.type = INPUT_KEYBOARD
        inp.u.ki = KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, 0)
        return inp

    seq = (INPUT * 4)(
        make_key(VK_CONTROL, False),
        make_key(vk_code, False),
        make_key(vk_code, True),
        make_key(VK_CONTROL, True),
    )
    ctypes.windll.user32.SendInput(4, ctypes.byref(seq), ctypes.sizeof(INPUT))


def win32_grab_url_from_browser(hwnd: int) -> str | None:
    """
    User-initiated helper: focus the user's Bilibili browser window, copy the address bar
    via Ctrl+L -> Ctrl+C, extract the Bilibili URL, and restore the prior clipboard text.
    """
    if sys.platform != "win32" or not hwnd:
        return None
    user32 = ctypes.windll.user32
    if not user32.IsWindow(hwnd):
        return None

    prev_clip = win32_get_clipboard_text()
    try:
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.14)
        win32_send_ctrl_key(0x4C)  # Ctrl+L (focus address bar in Chrome/Edge/Firefox)
        time.sleep(0.10)
        win32_send_ctrl_key(0x43)  # Ctrl+C
        time.sleep(0.14)
        grabbed = win32_get_clipboard_text() or ""
        urls = [u for u in extract_urls(grabbed) if is_bilibili_url(u)]
        if urls:
            if prev_clip is not None and prev_clip != grabbed:
                win32_set_clipboard_text(prev_clip)
            return urls[0]
    except Exception:
        pass
    return None


def win32_make_floating_noactivate(win: ctk.CTkToplevel) -> None:
    """Make floating popup topmost + toolwindow + non-focus-stealing on Windows."""
    if sys.platform != "win32":
        return
    try:
        GWL_EXSTYLE = -20
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Floating Watch Popup (pops up when watching Bilibili or copying a link!)
# ---------------------------------------------------------------------------

class FloatingWatchPopup(ctk.CTkToplevel):
    """Sleek Bilibili-styled floating card anchored at bottom-right (draggable, no focus steal)."""

    def __init__(self, app: "BiliHelperApp") -> None:
        super().__init__(app)
        self.app = app
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self._chroma_key = "#010203"
        if sys.platform == "win32":
            self.configure(fg_color=self._chroma_key)
            try:
                self.wm_attributes("-transparentcolor", self._chroma_key)
            except Exception:
                pass
        else:
            self.configure(fg_color=BG_COLOR)
        self.withdraw()

        self.mode: str = "mini"  # "watching" | "clipboard" | "mini"
        self.current_url: str | None = None
        self.current_hwnd: int | None = None
        self.current_title: str = ""
        self._drag_x = 0
        self._drag_y = 0
        self._custom_pos: tuple[int, int] | None = None

        self._tv_img = ctk.CTkImage(
            light_image=make_little_tv_pil(72),
            dark_image=make_little_tv_pil(72),
            size=(34, 34),
        )

        # Outer Bilibili pink accent border frame
        self.card = ctk.CTkFrame(
            self,
            fg_color=CARD_BG,
            border_width=2,
            border_color=BILI_PINK,
            corner_radius=14,
        )
        self.card.pack(fill="both", expand=True)
        self.card.grid_columnconfigure(1, weight=1)

        # Icon
        self.icon_lbl = ctk.CTkLabel(self.card, image=self._tv_img, text="", cursor="fleur")
        self.icon_lbl.grid(row=0, column=0, rowspan=2, padx=(12, 8), pady=10)

        # Tag + close button row
        top_row = ctk.CTkFrame(self.card, fg_color="transparent")
        top_row.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=(8, 0))
        top_row.grid_columnconfigure(0, weight=1)

        self.tag_lbl = ctk.CTkLabel(
            top_row,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold"),
            text_color=BILI_PINK,
            anchor="w",
            cursor="fleur",
        )
        self.tag_lbl.grid(row=0, column=0, sticky="w")

        self.close_btn = ctk.CTkButton(
            top_row,
            text="✕",
            width=22,
            height=22,
            corner_radius=11,
            fg_color="transparent",
            hover_color=SUBTLE_BTN,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._on_dismiss,
        )
        self.close_btn.grid(row=0, column=1, sticky="e")

        # Video title / subtitle
        self.title_lbl = ctk.CTkLabel(
            self.card,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=12),
            text_color=TEXT_PRIMARY,
            anchor="w",
            width=210,
        )
        self.title_lbl.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=(0, 6))

        # Action buttons row
        btn_row = ctk.CTkFrame(self.card, fg_color="transparent")
        btn_row.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))
        btn_row.grid_columnconfigure(0, weight=1)

        self.primary_btn = ctk.CTkButton(
            btn_row,
            text="",
            height=30,
            corner_radius=8,
            fg_color=BILI_PINK,
            hover_color=BILI_PINK_HOVER,
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
            command=self._on_primary,
        )
        self.primary_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.open_btn = ctk.CTkButton(
            btn_row,
            text="",
            width=74,
            height=30,
            corner_radius=8,
            fg_color=BILI_BLUE,
            hover_color=BILI_BLUE_HOVER,
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
            command=self._on_open_main,
        )
        self.open_btn.grid(row=0, column=1)

        # Make header/icon draggable
        for w in (self.card, self.icon_lbl, self.tag_lbl, self.title_lbl):
            w.bind("<ButtonPress-1>", self._start_drag)
            w.bind("<B1-Motion>", self._on_drag)

        self.after(150, lambda: win32_make_floating_noactivate(self))

    def _start_drag(self, event) -> None:
        self._drag_x = event.x_root - self.winfo_x()
        self._drag_y = event.y_root - self.winfo_y()

    def _on_drag(self, event) -> None:
        x = event.x_root - self._drag_x
        y = event.y_root - self._drag_y
        self._custom_pos = (x, y)
        self.geometry(f"+{x}+{y}")

    def _position_window(self) -> None:
        self.update_idletasks()
        w = 310
        h = 112
        if self._custom_pos is not None:
            x, y = self._custom_pos
        else:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            x = max(16, sw - w - 24)
            y = max(16, sh - h - 72)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def show_watching(self, hwnd: int, video_title: str, direct_url: str | None = None) -> None:
        self.mode = "watching"
        self.current_hwnd = hwnd
        self.current_title = video_title
        self.current_url = direct_url
        short = (video_title[:24] + "…") if len(video_title) > 25 else video_title
        self.tag_lbl.configure(text=self.app.t("float_watching_tag"), text_color=BILI_PINK)
        self.title_lbl.configure(text=short)
        self.primary_btn.configure(text=self.app.t("float_grab"), fg_color=BILI_PINK, hover_color=BILI_PINK_HOVER)
        self.primary_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.open_btn.configure(text=self.app.t("float_open"), width=74)
        self.open_btn.grid(row=0, column=1, columnspan=1, sticky="e")
        self._reveal()

    def show_clipboard(self, url: str) -> None:
        self.mode = "clipboard"
        self.current_url = url
        self.current_hwnd = None
        short = url.replace("https://www.bilibili.com/video/", "").replace("https://", "")
        if len(short) > 28:
            short = short[:27] + "…"
        self.tag_lbl.configure(text=self.app.t("float_copied_tag"), text_color=BILI_BLUE)
        self.title_lbl.configure(text=short)
        self.primary_btn.configure(text=self.app.t("float_quick_dl"), fg_color=BILI_PINK, hover_color=BILI_PINK_HOVER)
        self.primary_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.open_btn.configure(text=self.app.t("float_open"), width=74)
        self.open_btn.grid(row=0, column=1, columnspan=1, sticky="e")
        self._reveal()

    def show_mini(self) -> None:
        self.mode = "mini"
        self.current_url = None
        self.current_hwnd = None
        self.tag_lbl.configure(text=self.app.t("float_mini_tag"), text_color=BILI_PINK)
        self.title_lbl.configure(text=self.app.t("float_mini_sub"))
        self.primary_btn.grid_remove()
        self.open_btn.configure(text=self.app.t("float_open"), width=120)
        self.open_btn.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._reveal()

    def _reveal(self) -> None:
        self._position_window()
        self.deiconify()
        self.attributes("-topmost", True)
        win32_make_floating_noactivate(self)

    def _on_dismiss(self) -> None:
        if self.mode == "watching" and self.current_title:
            self.app.snoozed_browser_title = self.current_title
        self.withdraw()
        if self.mode == "mini" and not self.app.winfo_viewable():
            self.app.restore_main_window()

    def _on_primary(self) -> None:
        if self.mode == "watching":
            if self.current_url:
                url = self.current_url
                self.withdraw()
                self.app.receive_external_url(url, auto_start=False)
            elif self.current_hwnd:
                hwnd = self.current_hwnd
                self.withdraw()
                self.app.grab_from_browser_async(hwnd)
        elif self.mode == "clipboard" and self.current_url:
            url = self.current_url
            self.withdraw()
            self.app.receive_external_url(url, auto_start=True)

    def _on_open_main(self) -> None:
        url = self.current_url if self.mode == "clipboard" else None
        self.withdraw()
        if url:
            self.app.receive_external_url(url, auto_start=False)
        else:
            self.app.restore_main_window()


# ---------------------------------------------------------------------------
# QR Code Login Dialog
# ---------------------------------------------------------------------------

class QRLoginDialog(ctk.CTkToplevel):
    """Modal dialog for official Bilibili App QR code login."""

    QR_GENERATE_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/generate"
    QR_POLL_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/poll"

    def __init__(self, parent: ctk.CTk, t, cookie_save_path: Path, on_success) -> None:
        super().__init__(parent)
        self.t = t
        self.cookie_save_path = cookie_save_path
        self.on_success = on_success
        self.stop_event = threading.Event()
        self.ui_queue: queue.Queue = queue.Queue()
        self._qr_ctk_image: ctk.CTkImage | None = None

        self.title(t("qr_title"))
        self.geometry("360x456")
        self.resizable(False, False)
        self.configure(fg_color=BG_COLOR)
        self.transient(parent)
        self.grab_set()

        icon = find_icon_path()
        if icon:
            self.after(250, lambda: self._safe_set_icon(icon))

        container = ctk.CTkFrame(
            self,
            fg_color=CARD_BG,
            border_width=1,
            border_color=CARD_BORDER,
            corner_radius=14,
        )
        container.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            container,
            text=t("qr_heading"),
            font=ctk.CTkFont(family=UI_FONT, size=15, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(pady=(18, 2), padx=16)

        ctk.CTkLabel(
            container,
            text=t("qr_sub"),
            font=ctk.CTkFont(family=UI_FONT, size=11),
            text_color=TEXT_MUTED,
            wraplength=290,
        ).pack(pady=(0, 14), padx=16)

        qr_holder = ctk.CTkFrame(
            container,
            width=236,
            height=236,
            fg_color="#FFFFFF",
            border_width=2,
            border_color=BILI_PINK,
            corner_radius=12,
        )
        qr_holder.pack()
        qr_holder.pack_propagate(False)

        self.qr_label = ctk.CTkLabel(qr_holder, text="", fg_color="#FFFFFF")
        self.qr_label.pack(expand=True)

        self.status_var = ctk.StringVar(value=t("qr_loading"))
        ctk.CTkLabel(
            container,
            textvariable=self.status_var,
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
            text_color=BILI_PINK,
            wraplength=290,
        ).pack(pady=(14, 12), padx=16)

        btns = ctk.CTkFrame(container, fg_color="transparent")
        btns.pack(pady=(0, 14))
        ctk.CTkButton(
            btns,
            text=t("qr_refresh"),
            width=112,
            height=32,
            corner_radius=8,
            fg_color=BILI_BLUE,
            hover_color=BILI_BLUE_HOVER,
            command=self._start_qr_flow,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns,
            text=t("cancel"),
            width=100,
            height=32,
            corner_radius=8,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_PRIMARY,
            command=self._close,
        ).pack(side="left")

        self.protocol("WM_DELETE_WINDOW", self._close)
        self._start_qr_flow()
        self._poll_ui_queue()

    def _safe_set_icon(self, icon: Path) -> None:
        try:
            self.iconbitmap(str(icon))
        except Exception:
            pass

    def _close(self) -> None:
        self.stop_event.set()
        self.destroy()

    def _render_qr(self, url: str) -> None:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        qr.add_data(url)
        qr.make(fit=True)
        pil_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        pil_img = pil_img.resize((212, 212), Image.Resampling.NEAREST)
        self._qr_ctk_image = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=(212, 212))
        self.qr_label.configure(image=self._qr_ctk_image, text="")

    def _start_qr_flow(self) -> None:
        self.stop_event.set()
        self.stop_event = threading.Event()
        self.status_var.set(self.t("qr_loading"))
        self.qr_label.configure(image=None, text="...")
        stop_ev = self.stop_event
        threading.Thread(target=self._qr_worker, args=(stop_ev,), daemon=True).start()

    def _qr_worker(self, stop_ev: threading.Event) -> None:
        jar = http.cookiejar.MozillaCookieJar(str(self.cookie_save_path))
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

        try:
            req = urllib.request.Request(
                self.QR_GENERATE_URL,
                headers={"User-Agent": USER_AGENT, "Referer": "https://www.bilibili.com/"},
            )
            with opener.open(req, timeout=10) as resp:
                gen = json.loads(resp.read().decode("utf-8"))
            if gen.get("code") != 0:
                self.ui_queue.put(("status", f"Error: {gen.get('message')}"))
                return
            qr_url = gen["data"]["url"]
            qr_key = gen["data"]["qrcode_key"]
            self.ui_queue.put(("qr", qr_url))
            self.ui_queue.put(("status", self.t("qr_waiting")))
        except Exception as exc:
            self.ui_queue.put(("status", f"Network error: {exc}"))
            return

        poll_url = f"{self.QR_POLL_URL}?qrcode_key={urllib.parse.quote(qr_key)}"
        while not stop_ev.is_set():
            time.sleep(2.0)
            if stop_ev.is_set():
                return
            try:
                req = urllib.request.Request(
                    poll_url,
                    headers={"User-Agent": USER_AGENT, "Referer": "https://www.bilibili.com/"},
                )
                with opener.open(req, timeout=10) as resp:
                    polled = json.loads(resp.read().decode("utf-8"))
                data = polled.get("data") or {}
                code = data.get("code")
                if code == 86101:
                    continue
                if code == 86090:
                    self.ui_queue.put(("status", self.t("qr_scanned")))
                    continue
                if code == 86038:
                    self.ui_queue.put(("status", self.t("qr_expired")))
                    return
                if code == 0:
                    self.ui_queue.put(("status", self.t("qr_saving")))
                    cb_url = data.get("url") or ""
                    default_exp = int(time.time()) + 86400 * 180
                    if cb_url:
                        qs = urllib.parse.parse_qs(urllib.parse.urlparse(cb_url).query)
                        exp_vals = qs.get("Expires")
                        exp_ts = int(exp_vals[0]) if exp_vals and exp_vals[0].isdigit() else default_exp
                        existing_names = {c.name for c in jar}
                        for key in ("DedeUserID", "DedeUserID__ckMd5", "SESSDATA", "bili_jct"):
                            if key in qs and qs[key] and key not in existing_names:
                                jar.set_cookie(_make_cookie(key, qs[key][0], exp_ts))

                    try:
                        home_req = urllib.request.Request(
                            "https://www.bilibili.com/",
                            headers={"User-Agent": USER_AGENT},
                        )
                        with opener.open(home_req, timeout=8) as r:
                            r.read(512)
                    except Exception:
                        pass

                    for c in jar:
                        if c.expires is None:
                            c.expires = default_exp
                            c.discard = False

                    self.cookie_save_path.parent.mkdir(parents=True, exist_ok=True)
                    jar.save(str(self.cookie_save_path), ignore_discard=True, ignore_expires=True)
                    info = fetch_account_info(self.cookie_save_path)
                    self.ui_queue.put(("success", info))
                    return
                self.ui_queue.put(("status", f"Status ({code}): {data.get('message')}"))
                return
            except Exception as exc:
                self.ui_queue.put(("status", f"Polling error: {exc}"))
                return

    def _poll_ui_queue(self) -> None:
        if not self.winfo_exists():
            return
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "qr":
                    self._render_qr(payload)
                elif kind == "status":
                    self.status_var.set(payload)
                elif kind == "success":
                    self.stop_event.set()
                    self.on_success(self.cookie_save_path, payload)
                    self.destroy()
                    return
        except queue.Empty:
            pass
        self.after(100, self._poll_ui_queue)


# ---------------------------------------------------------------------------
# yt-dlp Logger Bridge
# ---------------------------------------------------------------------------

class QueueLogger:
    def __init__(self, msg_queue: queue.Queue) -> None:
        self.msg_queue = msg_queue
        self.errors: list[str] = []

    def debug(self, msg: str) -> None:
        clean = strip_ansi(str(msg)).strip()
        if clean and not clean.startswith("[debug]"):
            self.msg_queue.put(("log", clean))

    def info(self, msg: str) -> None:
        clean = strip_ansi(str(msg)).strip()
        if clean:
            self.msg_queue.put(("log", clean))

    def warning(self, msg: str) -> None:
        clean = strip_ansi(str(msg)).strip()
        if clean:
            self.msg_queue.put(("log", f"Warning: {clean}"))

    def error(self, msg: str) -> None:
        clean = strip_ansi(str(msg)).strip()
        if clean:
            self.errors.append(clean)
            self.msg_queue.put(("log", f"Error: {clean}"))


# ---------------------------------------------------------------------------
# Main Application Window
# ---------------------------------------------------------------------------

class BiliHelperApp(ctk.CTk):
    QUALITY_KEYS = ["1080p", "best", "720p", "audio"]

    def __init__(self) -> None:
        super().__init__()
        self.app_dir = get_app_dir()
        self.data_dir = get_user_data_dir()
        self.settings_path = self.data_dir / "settings.json"
        self.settings = load_settings(self.settings_path)

        self.lang = self.settings.get("lang", "EN")
        if self.lang not in TRANSLATIONS:
            self.lang = "EN"

        self.appearance = self.settings.get("appearance", "light")
        ctk.set_appearance_mode(self.appearance)
        ctk.set_default_color_theme("blue")

        self.ffmpeg_path = find_ffmpeg()
        self.msg_queue: queue.Queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.is_running = False
        self.logs_visible = False
        self.placeholder_active = True

        # Session / cookies stored privately in %LOCALAPPDATA%
        self.private_cookie_path = self.data_dir / "cookies.txt"
        self.cookie_path: Path | None = None
        if self.private_cookie_path.is_file():
            self.cookie_path = self.private_cookie_path
        elif (self.app_dir / "cookies.txt").is_file():
            self.cookie_path = self.app_dir / "cookies.txt"

        self.account_info: tuple[str, bool] | None = None
        self.quality_code = self.settings.get("quality", "1080p")
        if self.quality_code not in self.QUALITY_KEYS:
            self.quality_code = "1080p"

        # Preview state
        self._preview_after_id: str | None = None
        self._last_preview_url: str | None = None
        self._cover_ctk_img: ctk.CTkImage | None = None
        self._preview_data: dict | None = None

        # Watch-mode & clipboard state
        self.watch_popup_var = ctk.BooleanVar(value=self.settings.get("watch_popup", True))
        self.snoozed_browser_title: str | None = None
        self._last_clipboard: str = get_clipboard_text() or ""
        self._suppress_clip_until: float = 0.0
        self._in_mini_mode: bool = False
        self._qr_dialog: QRLoginDialog | None = None

        # Brand logo
        self._brand_img = ctk.CTkImage(
            light_image=make_little_tv_pil(96),
            dark_image=make_little_tv_pil(96),
            size=(40, 40),
        )

        self.title(self.t("window_title"))
        self.geometry("780x710")
        self.minsize(700, 640)
        self.configure(fg_color=BG_COLOR)

        icon = find_icon_path()
        if icon:
            try:
                self.iconbitmap(str(icon))
            except Exception:
                pass

        self._build_ui()
        self.floating_popup = FloatingWatchPopup(self)
        self._tray_icon = None
        self._tray_notified = False
        self._ipc_sock: socket.socket | None = None
        self._ipc_stop = threading.Event()
        self._ipc_path = self.data_dir / "ipc.json"

        self._apply_translations()
        self._refresh_account_status_async()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_queue()
        self._poll_watch_mode()

    def t(self, key: str, **kwargs) -> str:
        text = TRANSLATIONS.get(self.lang, TRANSLATIONS["EN"]).get(key, key)
        return text.format(**kwargs) if kwargs else text

    def _save_current_settings(self) -> None:
        save_settings(
            self.settings_path,
            {
                "lang": self.lang,
                "appearance": self.appearance,
                "output_dir": self.output_var.get().strip(),
                "quality": self.quality_code,
                "subtitles": bool(self.subtitles_var.get()),
                "playlist": bool(self.playlist_var.get()),
                "compat_h264": bool(self.compat_var.get()),
                "save_cover": bool(self.cover_var.get()),
                "save_danmaku": bool(self.danmaku_var.get()),
                "watch_popup": bool(self.watch_popup_var.get()),
            },
        )

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        # --- Top Bilibili Header ---
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(14, 10))
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(header, image=self._brand_img, text="").grid(row=0, column=0, padx=(0, 10))

        title_col = ctk.CTkFrame(header, fg_color="transparent")
        title_col.grid(row=0, column=1, sticky="w")
        self.title_lbl = ctk.CTkLabel(
            title_col,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=19, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        self.title_lbl.pack(anchor="w")
        self.subtitle_lbl = ctk.CTkLabel(
            title_col,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=11),
            text_color=TEXT_MUTED,
        )
        self.subtitle_lbl.pack(anchor="w")

        right_ctrl = ctk.CTkFrame(header, fg_color="transparent")
        right_ctrl.grid(row=0, column=2, sticky="e")

        self.mini_btn = ctk.CTkButton(
            right_ctrl,
            text="",
            height=30,
            width=88,
            corner_radius=8,
            fg_color=BILI_PINK_SOFT,
            hover_color=SUBTLE_BTN_HOVER,
            border_width=1,
            border_color=BILI_PINK,
            text_color=BILI_PINK,
            font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold"),
            command=self._enter_mini_mode,
        )
        self.mini_btn.pack(side="left", padx=(0, 8))

        self.lang_seg = ctk.CTkSegmentedButton(
            right_ctrl,
            values=["EN", "中文", "FR"],
            command=self._on_lang_change,
            height=30,
            selected_color=BILI_PINK,
            selected_hover_color=BILI_PINK_HOVER,
            font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold"),
        )
        self.lang_seg.set(self.lang)
        self.lang_seg.pack(side="left", padx=(0, 6))

        self.theme_btn = ctk.CTkButton(
            right_ctrl,
            text="🌙" if self.appearance == "light" else "☀",
            width=32,
            height=30,
            corner_radius=8,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_PRIMARY,
            command=self._toggle_theme,
        )
        self.theme_btn.pack(side="left")

        # --- Account & Watch-Mode Bar ---
        acct_card = ctk.CTkFrame(
            self,
            fg_color=CARD_BG,
            border_width=1,
            border_color=CARD_BORDER,
            corner_radius=12,
        )
        acct_card.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
        acct_card.grid_columnconfigure(2, weight=1)

        self.acct_dot = ctk.CTkLabel(acct_card, text="●", font=ctk.CTkFont(size=13), text_color=TEXT_MUTED)
        self.acct_dot.grid(row=0, column=0, padx=(14, 6), pady=9)

        self.vip_pill = ctk.CTkLabel(
            acct_card,
            text="",
            fg_color=BILI_PINK,
            text_color="#FFFFFF",
            corner_radius=5,
            padx=6,
            pady=1,
            font=ctk.CTkFont(family=UI_FONT, size=10, weight="bold"),
        )
        # Packed/gridded dynamically when logged in

        self.acct_status_lbl = ctk.CTkLabel(
            acct_card,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.acct_status_lbl.grid(row=0, column=2, sticky="ew", padx=(4, 8), pady=9)

        acct_btns = ctk.CTkFrame(acct_card, fg_color="transparent")
        acct_btns.grid(row=0, column=3, padx=(0, 12), pady=7, sticky="e")

        self.watch_switch = ctk.CTkSwitch(
            acct_btns,
            text="",
            variable=self.watch_popup_var,
            progress_color=BILI_PINK,
            switch_width=36,
            switch_height=18,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            command=self._on_watch_toggle,
        )
        self.watch_switch.pack(side="left", padx=(0, 10))

        self.qr_btn = ctk.CTkButton(
            acct_btns,
            text="",
            height=28,
            width=84,
            corner_radius=8,
            fg_color=BILI_BLUE,
            hover_color=BILI_BLUE_HOVER,
            font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold"),
            command=self._open_qr_login,
        )
        self.qr_btn.pack(side="left", padx=(0, 6))

        self.cookie_btn = ctk.CTkButton(
            acct_btns,
            text="",
            height=28,
            width=74,
            corner_radius=8,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            command=self._browse_cookie,
        )
        self.cookie_btn.pack(side="left", padx=(0, 6))

        self.logout_btn = ctk.CTkButton(
            acct_btns,
            text="",
            height=28,
            width=60,
            corner_radius=8,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            command=self._logout,
            state="disabled",
        )
        self.logout_btn.pack(side="left")

        # --- Card 1: Video Links + Live Bilibili Preview Card ---
        links_card = ctk.CTkFrame(
            self,
            fg_color=CARD_BG,
            border_width=1,
            border_color=CARD_BORDER,
            corner_radius=12,
        )
        links_card.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))
        links_card.grid_columnconfigure(0, weight=1)

        links_top = ctk.CTkFrame(links_card, fg_color="transparent")
        links_top.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 6))
        links_top.grid_columnconfigure(0, weight=1)

        self.links_title_lbl = ctk.CTkLabel(
            links_top,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        self.links_title_lbl.grid(row=0, column=0, sticky="w")

        self.links_count_lbl = ctk.CTkLabel(
            links_top,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold"),
            text_color=TEXT_MUTED,
        )
        self.links_count_lbl.grid(row=0, column=1, padx=(0, 10))

        self.paste_btn = ctk.CTkButton(
            links_top,
            text="",
            width=62,
            height=26,
            corner_radius=6,
            fg_color=BILI_BLUE_SOFT,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=BILI_BLUE,
            font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold"),
            command=self._paste_url,
        )
        self.paste_btn.grid(row=0, column=2, padx=(0, 6))

        self.clear_btn = ctk.CTkButton(
            links_top,
            text="",
            width=60,
            height=26,
            corner_radius=6,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            command=self._clear_urls,
        )
        self.clear_btn.grid(row=0, column=3)

        self.url_box = ctk.CTkTextbox(
            links_card,
            height=64,
            corner_radius=8,
            border_width=1,
            border_color=CARD_BORDER,
            font=ctk.CTkFont(family=UI_FONT, size=12),
            wrap="word",
        )
        self.url_box.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 10))
        self.url_box.bind("<FocusIn>", self._on_url_focus_in)
        self.url_box.bind("<FocusOut>", self._on_url_focus_out)
        self.url_box.bind("<KeyRelease>", lambda _e: self._on_urls_changed())

        # Bilibili Video Preview Strip (hidden until a valid Bilibili link is detected)
        self.preview_frame = ctk.CTkFrame(
            links_card,
            fg_color=BG_COLOR,
            corner_radius=10,
        )
        self.preview_frame.grid_columnconfigure(1, weight=1)

        self.preview_thumb_lbl = ctk.CTkLabel(self.preview_frame, text="", width=144, height=81)
        self.preview_thumb_lbl.grid(row=0, column=0, rowspan=2, padx=(8, 12), pady=8)

        self.preview_title_lbl = ctk.CTkLabel(
            self.preview_frame,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self.preview_title_lbl.grid(row=0, column=1, sticky="sw", padx=(0, 10), pady=(10, 4))

        meta_row = ctk.CTkFrame(self.preview_frame, fg_color="transparent")
        meta_row.grid(row=1, column=1, sticky="nw", padx=(0, 10), pady=(0, 8))

        self.up_badge = ctk.CTkLabel(
            meta_row,
            text="UP",
            fg_color=BILI_BLUE,
            text_color="#FFFFFF",
            corner_radius=4,
            padx=5,
            pady=0,
            font=ctk.CTkFont(family=UI_FONT, size=10, weight="bold"),
        )
        self.up_badge.pack(side="left", padx=(0, 6))

        self.preview_owner_lbl = ctk.CTkLabel(
            meta_row,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=11),
            text_color=TEXT_MUTED,
        )
        self.preview_owner_lbl.pack(side="left", padx=(0, 10))

        self.preview_parts_pill = ctk.CTkLabel(
            meta_row,
            text="",
            fg_color=BILI_PINK_SOFT,
            text_color=BILI_PINK,
            corner_radius=5,
            padx=7,
            pady=1,
            font=ctk.CTkFont(family=UI_FONT, size=10, weight="bold"),
        )

        # --- Card 2: Format & Bilibili Options ---
        opts_card = ctk.CTkFrame(
            self,
            fg_color=CARD_BG,
            border_width=1,
            border_color=CARD_BORDER,
            corner_radius=12,
        )
        opts_card.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 10))
        opts_card.grid_columnconfigure(1, weight=1)

        self.options_title_lbl = ctk.CTkLabel(
            opts_card,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
        )
        self.options_title_lbl.grid(row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(10, 6))

        self.quality_lbl = ctk.CTkLabel(
            opts_card,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=12),
            text_color=TEXT_MUTED,
        )
        self.quality_lbl.grid(row=1, column=0, sticky="w", padx=(14, 10), pady=(0, 8))

        self.quality_seg = ctk.CTkSegmentedButton(
            opts_card,
            values=["1080p MP4", "Best MP4", "720p MP4", "MP3 Audio"],
            command=self._on_quality_change,
            height=30,
            selected_color=BILI_PINK,
            selected_hover_color=BILI_PINK_HOVER,
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
        )
        self.quality_seg.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(0, 14), pady=(0, 8))

        # 2-column compact switch grid
        sw_grid = ctk.CTkFrame(opts_card, fg_color="transparent")
        sw_grid.grid(row=2, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 6))
        sw_grid.grid_columnconfigure(0, weight=1)
        sw_grid.grid_columnconfigure(1, weight=1)

        self.subtitles_var = ctk.BooleanVar(value=self.settings.get("subtitles", True))
        self.subs_switch = ctk.CTkSwitch(
            sw_grid,
            text="",
            variable=self.subtitles_var,
            progress_color=BILI_PINK,
            font=ctk.CTkFont(family=UI_FONT, size=12),
            command=self._save_current_settings,
        )
        self.subs_switch.grid(row=0, column=0, sticky="w", pady=(0, 6))

        self.compat_var = ctk.BooleanVar(value=self.settings.get("compat_h264", True))
        self.compat_switch = ctk.CTkSwitch(
            sw_grid,
            text="",
            variable=self.compat_var,
            progress_color=BILI_PINK,
            font=ctk.CTkFont(family=UI_FONT, size=12),
            command=self._save_current_settings,
        )
        self.compat_switch.grid(row=0, column=1, sticky="w", pady=(0, 6))

        self.playlist_var = ctk.BooleanVar(value=self.settings.get("playlist", False))
        self.playlist_switch = ctk.CTkSwitch(
            sw_grid,
            text="",
            variable=self.playlist_var,
            progress_color=BILI_PINK,
            font=ctk.CTkFont(family=UI_FONT, size=12),
            command=self._on_playlist_toggle,
        )
        self.playlist_switch.grid(row=1, column=0, sticky="w", pady=(0, 6))

        extras_col = ctk.CTkFrame(sw_grid, fg_color="transparent")
        extras_col.grid(row=1, column=1, sticky="w", pady=(0, 6))

        self.cover_var = ctk.BooleanVar(value=self.settings.get("save_cover", False))
        self.cover_switch = ctk.CTkSwitch(
            extras_col,
            text="",
            variable=self.cover_var,
            progress_color=BILI_BLUE,
            switch_width=34,
            switch_height=18,
            font=ctk.CTkFont(family=UI_FONT, size=12),
            command=self._save_current_settings,
        )
        self.cover_switch.pack(side="left", padx=(0, 12))

        self.danmaku_var = ctk.BooleanVar(value=self.settings.get("save_danmaku", False))
        self.danmaku_switch = ctk.CTkSwitch(
            extras_col,
            text="",
            variable=self.danmaku_var,
            progress_color=BILI_BLUE,
            switch_width=34,
            switch_height=18,
            font=ctk.CTkFont(family=UI_FONT, size=12),
            command=self._save_current_settings,
        )
        self.danmaku_switch.pack(side="left")

        # Optional Parts range row (shown/enabled cleanly when playlist is ON)
        self.parts_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        self.parts_row.grid_columnconfigure(1, weight=1)
        self.parts_lbl = ctk.CTkLabel(
            self.parts_row,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=11),
            text_color=TEXT_MUTED,
        )
        self.parts_lbl.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.parts_var = ctk.StringVar(value="")
        self.parts_entry = ctk.CTkEntry(
            self.parts_row,
            textvariable=self.parts_var,
            height=28,
            corner_radius=8,
            border_width=1,
            border_color=CARD_BORDER,
            font=ctk.CTkFont(family=UI_FONT, size=11),
        )
        self.parts_entry.grid(row=0, column=1, sticky="ew")
        if self.playlist_var.get():
            self.parts_row.grid(row=3, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 8))

        # Folder row
        self.folder_lbl = ctk.CTkLabel(
            opts_card,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=12),
            text_color=TEXT_MUTED,
        )
        self.folder_lbl.grid(row=4, column=0, sticky="w", padx=(14, 10), pady=(2, 12))

        saved_dir = self.settings.get("output_dir") or str(get_default_downloads_dir())
        self.output_var = ctk.StringVar(value=saved_dir)
        self.output_entry = ctk.CTkEntry(
            opts_card,
            textvariable=self.output_var,
            height=30,
            corner_radius=8,
            border_width=1,
            border_color=CARD_BORDER,
            font=ctk.CTkFont(family=UI_FONT, size=12),
        )
        self.output_entry.grid(row=4, column=1, sticky="ew", padx=(0, 8), pady=(2, 12))

        folder_btns = ctk.CTkFrame(opts_card, fg_color="transparent")
        folder_btns.grid(row=4, column=2, padx=(0, 14), pady=(2, 12))

        self.browse_btn = ctk.CTkButton(
            folder_btns,
            text="",
            width=76,
            height=30,
            corner_radius=8,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family=UI_FONT, size=12),
            command=self._browse_output,
        )
        self.browse_btn.pack(side="left", padx=(0, 6))

        self.open_folder_btn = ctk.CTkButton(
            folder_btns,
            text="",
            width=92,
            height=30,
            corner_radius=8,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family=UI_FONT, size=12),
            command=self._open_output_folder,
        )
        self.open_folder_btn.pack(side="left")

        # --- Card 3: Download & Progress ---
        prog_card = ctk.CTkFrame(
            self,
            fg_color=CARD_BG,
            border_width=1,
            border_color=CARD_BORDER,
            corner_radius=12,
        )
        prog_card.grid(row=4, column=0, sticky="nsew", padx=20, pady=(0, 16))
        prog_card.grid_columnconfigure(0, weight=1)
        prog_card.grid_rowconfigure(3, weight=1)

        action_row = ctk.CTkFrame(prog_card, fg_color="transparent")
        action_row.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 8))
        action_row.grid_columnconfigure(0, weight=1)

        self.download_btn = ctk.CTkButton(
            action_row,
            text="",
            height=40,
            corner_radius=10,
            fg_color=BILI_PINK,
            hover_color=BILI_PINK_HOVER,
            font=ctk.CTkFont(family=UI_FONT, size=14, weight="bold"),
            command=self._start_download,
        )
        self.download_btn.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.cancel_btn = ctk.CTkButton(
            action_row,
            text="",
            width=92,
            height=40,
            corner_radius=10,
            fg_color=SUBTLE_BTN,
            hover_color=DANGER_HOVER,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold"),
            state="disabled",
            command=self._cancel_download,
        )
        self.cancel_btn.grid(row=0, column=1)

        status_row = ctk.CTkFrame(prog_card, fg_color="transparent")
        status_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 6))
        status_row.grid_columnconfigure(0, weight=1)

        self.status_lbl = ctk.CTkLabel(
            status_row,
            text="",
            font=ctk.CTkFont(family=UI_FONT, size=12),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.status_lbl.grid(row=0, column=0, sticky="ew")

        self.toggle_logs_btn = ctk.CTkButton(
            status_row,
            text="",
            width=92,
            height=24,
            corner_radius=6,
            fg_color="transparent",
            hover_color=SUBTLE_BTN,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(family=UI_FONT, size=11),
            command=self._toggle_logs,
        )
        self.toggle_logs_btn.grid(row=0, column=1, sticky="e")

        self.progress_bar = ctk.CTkProgressBar(
            prog_card,
            height=10,
            corner_radius=5,
            progress_color=BILI_BLUE,
        )
        self.progress_bar.set(0.0)
        self.progress_bar.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 12))

        self.log_box = ctk.CTkTextbox(
            prog_card,
            height=110,
            corner_radius=8,
            border_width=1,
            border_color=CARD_BORDER,
            font=ctk.CTkFont(family=MONO_FONT, size=11),
            state="disabled",
            wrap="word",
        )

    # -----------------------------------------------------------------------
    # Translations & Theme
    # -----------------------------------------------------------------------

    def _quality_labels(self) -> list[str]:
        return [self.t(f"q_{k}") for k in self.QUALITY_KEYS]

    def _apply_translations(self) -> None:
        self.title(self.t("window_title"))
        self.title_lbl.configure(text=self.t("app_title"))
        self.subtitle_lbl.configure(text=self.t("app_subtitle"))
        self.mini_btn.configure(text=self.t("mini_btn"))
        self.watch_switch.configure(text=self.t("watch_toggle"))

        self.qr_btn.configure(text=self.t("qr_login_btn"))
        self.cookie_btn.configure(text=self.t("cookie_btn"))
        self.logout_btn.configure(text=self.t("logout_btn"))

        self.links_title_lbl.configure(text=self.t("links_title"))
        self.paste_btn.configure(text=self.t("paste"))
        self.clear_btn.configure(text=self.t("clear"))

        if self.placeholder_active:
            self._set_placeholder()
        self._update_link_count()

        if self._preview_data and self._preview_data.get("parts", 1) > 1:
            self.preview_parts_pill.configure(text=self.t("preview_parts", n=self._preview_data["parts"]))

        self.options_title_lbl.configure(text=self.t("options_title"))
        self.quality_lbl.configure(text=self.t("quality_label"))

        labels = self._quality_labels()
        self.quality_seg.configure(values=labels)
        idx = self.QUALITY_KEYS.index(self.quality_code)
        self.quality_seg.set(labels[idx])

        self.subs_switch.configure(text=self.t("opt_subs"))
        self.compat_switch.configure(
            text=self.t("opt_compat"),
            state="disabled" if (self.is_running or self.quality_code == "audio") else "normal",
        )
        self.playlist_switch.configure(text=self.t("opt_playlist"))
        self.cover_switch.configure(text=self.t("opt_cover"))
        self.danmaku_switch.configure(text=self.t("opt_danmaku"))
        self.parts_lbl.configure(text=self.t("parts_label"))
        self.parts_entry.configure(placeholder_text=self.t("parts_placeholder"))

        self.folder_lbl.configure(text=self.t("folder_label"))
        self.browse_btn.configure(text=self.t("browse"))
        self.open_folder_btn.configure(text=self.t("open_folder"))

        self.download_btn.configure(text=self.t("downloading_btn") if self.is_running else self.t("download"))
        self.cancel_btn.configure(text=self.t("cancel"))
        self.toggle_logs_btn.configure(text=self.t("hide_logs") if self.logs_visible else self.t("show_logs"))

        if not self.is_running:
            self.status_lbl.configure(text=self.t("ready") if self.ffmpeg_path else self.t("ready_no_ffmpeg"))

        self._render_account_label()

    def _render_account_label(self) -> None:
        if self.account_info:
            uname, is_vip = self.account_info
            self.acct_dot.configure(text_color=SUCCESS)
            self.vip_pill.configure(
                text=self.t("vip_badge") if is_vip else self.t("user_badge"),
                fg_color=BILI_PINK if is_vip else BILI_BLUE,
            )
            self.vip_pill.grid(row=0, column=1, padx=(0, 6), pady=9)
            self.acct_status_lbl.configure(text=self.t("logged_in_as", name=uname))
            self.logout_btn.configure(state="normal", text_color=TEXT_PRIMARY)
        elif self.cookie_path and self.cookie_path.is_file():
            self.acct_dot.configure(text_color=BILI_BLUE)
            self.vip_pill.grid_forget()
            self.acct_status_lbl.configure(text=self.t("using_cookie_file", name=self.cookie_path.name))
            self.logout_btn.configure(state="normal", text_color=TEXT_PRIMARY)
        else:
            self.acct_dot.configure(text_color=TEXT_MUTED)
            self.vip_pill.grid_forget()
            self.acct_status_lbl.configure(text=self.t("not_logged_in"))
            self.logout_btn.configure(state="disabled", text_color=TEXT_MUTED)

    def _on_lang_change(self, value: str) -> None:
        self.lang = value
        self._apply_translations()
        self._save_current_settings()

    def _toggle_theme(self) -> None:
        self.appearance = "dark" if self.appearance == "light" else "light"
        ctk.set_appearance_mode(self.appearance)
        self.theme_btn.configure(text="🌙" if self.appearance == "light" else "☀")
        self._save_current_settings()

    def _on_quality_change(self, selected_label: str) -> None:
        labels = self._quality_labels()
        if selected_label in labels:
            self.quality_code = self.QUALITY_KEYS[labels.index(selected_label)]
        self.compat_switch.configure(state="disabled" if self.quality_code == "audio" else "normal")
        self._save_current_settings()

    def _on_playlist_toggle(self) -> None:
        if self.playlist_var.get():
            self.parts_row.grid(row=3, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 8))
        else:
            self.parts_row.grid_forget()
        self._save_current_settings()

    def _on_watch_toggle(self) -> None:
        if not self.watch_popup_var.get():
            if self.floating_popup.winfo_viewable() and self.floating_popup.mode in ("watching", "clipboard"):
                self.floating_popup.withdraw()
        self._save_current_settings()

    # -----------------------------------------------------------------------
    # Watch-Mode, Mini-Mode & External URL Intake
    # -----------------------------------------------------------------------

    def _enter_mini_mode(self) -> None:
        self._in_mini_mode = True
        self.withdraw()
        self.floating_popup.show_mini()

    def restore_main_window(self) -> None:
        self._in_mini_mode = False
        self.floating_popup.withdraw()
        self.deiconify()
        self.lift()
        try:
            self.focus_force()
        except Exception:
            pass

    def receive_external_url(self, url: str, auto_start: bool = False) -> None:
        self.restore_main_window()
        if self.placeholder_active:
            self._on_url_focus_in()
        existing = extract_urls(self._get_raw_url_text())
        if url not in existing:
            if existing:
                self.url_box.insert("end", "\n" + url)
            else:
                self.url_box.delete("1.0", "end")
                self.url_box.insert("1.0", url)
        self._on_urls_changed()
        if auto_start and not self.is_running:
            self.after(200, self._start_download)

    def grab_from_browser_async(self, hwnd: int) -> None:
        self._suppress_clip_until = time.time() + 2.5

        def worker() -> None:
            url = win32_grab_url_from_browser(hwnd)
            self.msg_queue.put(("grab_result", url))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_watch_mode(self) -> None:
        if not self.winfo_exists():
            return
        try:
            now = time.time()
            # 1. Check clipboard for newly copied Bilibili links
            if self.watch_popup_var.get() and now >= self._suppress_clip_until:
                clip = get_clipboard_text() or ""
                if clip and clip != self._last_clipboard:
                    self._last_clipboard = clip
                    bili_urls = [u for u in extract_urls(clip) if is_bilibili_url(u)]
                    main_focused = bool(self.focus_displayof())
                    if bili_urls and not main_focused:
                        self.floating_popup.show_clipboard(bili_urls[0])

            # 2. Check if user is watching a Bilibili video in browser (Win32 on Windows, AppleScript on macOS)
            if self.watch_popup_var.get() and not self.is_running:
                if sys.platform == "win32":
                    info = win32_get_foreground_bili_info()
                    if info:
                        hwnd, video_title, is_fullscreen = info
                        if is_fullscreen:
                            if self.floating_popup.winfo_viewable() and self.floating_popup.mode == "watching":
                                self.floating_popup.withdraw()
                        elif video_title != self.snoozed_browser_title:
                            if (
                                not self.floating_popup.winfo_viewable()
                                or (self.floating_popup.mode == "watching" and self.floating_popup.current_title != video_title)
                                or self.floating_popup.mode == "mini"
                            ):
                                self.floating_popup.show_watching(hwnd, video_title)
                    else:
                        if self.floating_popup.winfo_viewable() and self.floating_popup.mode == "watching":
                            if self._in_mini_mode:
                                self.floating_popup.show_mini()
                            else:
                                self.floating_popup.withdraw()
                elif sys.platform == "darwin":
                    mac_info = macos_get_foreground_bili_info()
                    if mac_info:
                        video_title, video_url = mac_info
                        if video_title != self.snoozed_browser_title:
                            if (
                                not self.floating_popup.winfo_viewable()
                                or (self.floating_popup.mode == "watching" and self.floating_popup.current_title != video_title)
                                or self.floating_popup.mode == "mini"
                            ):
                                self.floating_popup.show_watching(0, video_title, direct_url=video_url)
                    else:
                        if self.floating_popup.winfo_viewable() and self.floating_popup.mode == "watching":
                            if self._in_mini_mode:
                                self.floating_popup.show_mini()
                            else:
                                self.floating_popup.withdraw()
        except Exception:
            pass
        self.after(750, self._poll_watch_mode)

    # -----------------------------------------------------------------------
    # URL Input & Live Bilibili Video Preview
    # -----------------------------------------------------------------------

    def _set_placeholder(self) -> None:
        self.url_box.delete("1.0", "end")
        self.url_box.insert("1.0", self.t("links_hint"))
        self.url_box.configure(text_color=TEXT_MUTED)
        self.placeholder_active = True

    def _on_url_focus_in(self, _event=None) -> None:
        if self.placeholder_active:
            self.url_box.delete("1.0", "end")
            self.url_box.configure(text_color=TEXT_PRIMARY)
            self.placeholder_active = False

    def _on_url_focus_out(self, _event=None) -> None:
        if not self.url_box.get("1.0", "end").strip():
            self._set_placeholder()

    def _get_raw_url_text(self) -> str:
        if self.placeholder_active:
            return ""
        return self.url_box.get("1.0", "end").strip()

    def _update_link_count(self) -> None:
        urls = extract_urls(self._get_raw_url_text())
        n = len(urls)
        if n == 0:
            self.links_count_lbl.configure(text=self.t("links_count_0"), text_color=TEXT_MUTED)
        elif n == 1:
            self.links_count_lbl.configure(text=self.t("links_count_1"), text_color=BILI_PINK)
        else:
            self.links_count_lbl.configure(text=self.t("links_count_n", n=n), text_color=BILI_PINK)

    def _on_urls_changed(self) -> None:
        self._update_link_count()
        if self._preview_after_id:
            try:
                self.after_cancel(self._preview_after_id)
            except Exception:
                pass
        self._preview_after_id = self.after(550, self._schedule_preview)

    def _schedule_preview(self) -> None:
        self._preview_after_id = None
        urls = [u for u in extract_urls(self._get_raw_url_text()) if is_bilibili_url(u)]
        if not urls:
            self._last_preview_url = None
            self._preview_data = None
            self.preview_frame.grid_forget()
            return
        first = urls[0]
        if first == self._last_preview_url:
            return
        self._last_preview_url = first
        self.preview_title_lbl.configure(text=self.t("preview_loading"))
        self.preview_owner_lbl.configure(text="")
        self.preview_parts_pill.pack_forget()
        self.preview_thumb_lbl.configure(image=None, text="...")
        self.preview_frame.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 12))

        def worker(target_url: str, ck: Path | None) -> None:
            data = fetch_video_preview(target_url, ck)
            self.msg_queue.put(("preview", target_url, data))

        threading.Thread(target=worker, args=(first, self.cookie_path), daemon=True).start()

    def _apply_preview(self, target_url: str, data: dict | None) -> None:
        if target_url != self._last_preview_url:
            return
        if not data:
            self._preview_data = None
            self.preview_frame.grid_forget()
            return
        self._preview_data = data
        self.preview_title_lbl.configure(text=data["title"])
        self.preview_owner_lbl.configure(text=data["owner"])
        if data["parts"] > 1:
            self.preview_parts_pill.configure(text=self.t("preview_parts", n=data["parts"]))
            self.preview_parts_pill.pack(side="left")
        else:
            self.preview_parts_pill.pack_forget()

        cover = data.get("cover_img")
        if cover is not None:
            self._cover_ctk_img = ctk.CTkImage(light_image=cover, dark_image=cover, size=(144, 81))
            self.preview_thumb_lbl.configure(image=self._cover_ctk_img, text="")
        else:
            self.preview_thumb_lbl.configure(image=None, text="Bilibili")
        self.preview_frame.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 12))

    def _paste_url(self) -> None:
        clip = get_clipboard_text()
        if clip is None:
            try:
                clip = self.clipboard_get()
            except Exception:
                return
        clip = clip.strip()
        if not clip:
            return
        if self.placeholder_active:
            self._on_url_focus_in()
        existing = self.url_box.get("1.0", "end").strip()
        if existing:
            self.url_box.insert("end", "\n" + clip)
        else:
            self.url_box.insert("1.0", clip)
        self._on_urls_changed()

    def _clear_urls(self) -> None:
        self._set_placeholder()
        self._last_preview_url = None
        self._preview_data = None
        self.preview_frame.grid_forget()
        self._update_link_count()

    def _toggle_logs(self, force_show: bool | None = None) -> None:
        target = (not self.logs_visible) if force_show is None else force_show
        if target == self.logs_visible:
            return
        self.logs_visible = target
        if self.logs_visible:
            self.log_box.grid(row=3, column=0, sticky="nsew", padx=14, pady=(0, 12))
            if self.winfo_height() < 780:
                self.geometry(f"{max(self.winfo_width(), 780)}x790")
        else:
            self.log_box.grid_forget()
        self.toggle_logs_btn.configure(text=self.t("hide_logs") if self.logs_visible else self.t("show_logs"))

    # -----------------------------------------------------------------------
    # Account & Folder Actions
    # -----------------------------------------------------------------------

    def _refresh_account_status_async(self) -> None:
        if not self.cookie_path or not self.cookie_path.is_file():
            self.account_info = None
            self._render_account_label()
            return
        self.acct_status_lbl.configure(text=self.t("checking_login"))
        cookie_file = self.cookie_path

        def check() -> None:
            info = fetch_account_info(cookie_file)
            self.msg_queue.put(("account", info))

        threading.Thread(target=check, daemon=True).start()

    def _open_qr_login(self) -> None:
        def on_success(path: Path, info: tuple[str, bool] | None) -> None:
            self.cookie_path = path
            self.account_info = info
            self._render_account_label()
            label = f"{info[0]} ({self.t('vip_badge')})" if (info and info[1]) else (info[0] if info else path.name)
            messagebox.showinfo(self.t("qr_success_title"), self.t("qr_success_msg", name=label))

        self._qr_dialog = QRLoginDialog(self, self.t, self.private_cookie_path, on_success)

    def _browse_cookie(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select cookies.txt",
            initialdir=str(self.app_dir),
            filetypes=[("Cookie files", "*.txt"), ("All files", "*.*")],
        )
        if chosen:
            self.cookie_path = Path(chosen)
            self.account_info = None
            self._refresh_account_status_async()

    def _logout(self) -> None:
        if not messagebox.askyesno(self.t("logout_title"), self.t("logout_msg")):
            return
        if self.cookie_path and self.cookie_path == self.private_cookie_path and self.cookie_path.is_file():
            try:
                self.cookie_path.unlink()
            except Exception as exc:
                messagebox.showerror("Error", str(exc))
                return
        self.cookie_path = None
        self.account_info = None
        self._render_account_label()

    def _browse_output(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.output_var.get() or str(get_default_downloads_dir()))
        if chosen:
            self.output_var.set(chosen)
            self._save_current_settings()

    def _open_output_folder(self) -> None:
        folder = Path(self.output_var.get().strip() or str(get_default_downloads_dir()))
        folder.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(str(folder))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    # -----------------------------------------------------------------------
    # Download Engine
    # -----------------------------------------------------------------------

    def _append_log(self, msg: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _set_running(self, running: bool) -> None:
        self.is_running = running
        self.download_btn.configure(
            state="disabled" if running else "normal",
            text=self.t("downloading_btn") if running else self.t("download"),
        )
        self.cancel_btn.configure(
            state="normal" if running else "disabled",
            fg_color=DANGER if running else SUBTLE_BTN,
            text_color="#FFFFFF" if running else TEXT_MUTED,
        )
        ctrl_state = "disabled" if running else "normal"
        for w in (
            self.qr_btn,
            self.cookie_btn,
            self.quality_seg,
            self.subs_switch,
            self.playlist_switch,
            self.cover_switch,
            self.danmaku_switch,
        ):
            w.configure(state=ctrl_state)
        self.compat_switch.configure(
            state="disabled" if (running or self.quality_code == "audio") else "normal"
        )

    def _start_download(self) -> None:
        urls = extract_urls(self._get_raw_url_text())
        if not urls:
            messagebox.showinfo(self.t("no_url_title"), self.t("no_url_msg"))
            return

        playlist_enabled = bool(self.playlist_var.get())
        parts_range = self.parts_var.get().strip() if playlist_enabled else ""
        if parts_range and not PARTS_RANGE_RE.match(parts_range):
            messagebox.showerror(self.t("invalid_parts_title"), self.t("invalid_parts_msg"))
            return

        output_dir = Path(self.output_var.get().strip() or str(get_default_downloads_dir())).resolve()
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            messagebox.showerror("Error", f"Could not create save folder:\n{exc}")
            return

        self._save_current_settings()
        self.cancel_event.clear()
        self.progress_bar.set(0.0)
        self.status_lbl.configure(text=self.t("starting"), text_color=TEXT_PRIMARY)

        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")
        self._set_running(True)

        cookie_file = str(self.cookie_path) if (self.cookie_path and self.cookie_path.is_file()) else None
        params = {
            "urls": urls,
            "output_dir": output_dir,
            "quality": self.quality_code,
            "subtitles": bool(self.subtitles_var.get()),
            "danmaku": bool(self.danmaku_var.get()),
            "save_cover": bool(self.cover_var.get()),
            "playlist": playlist_enabled,
            "parts_range": re.sub(r"\s+", "", parts_range) if parts_range else None,
            "compat_h264": bool(self.compat_var.get()),
            "cookie_file": cookie_file,
        }
        threading.Thread(target=self._download_worker, args=(params,), daemon=True).start()

    def _cancel_download(self) -> None:
        self.cancel_event.set()
        self.status_lbl.configure(text=self.t("cancelling"))
        self._append_log("Cancel requested...")

    def _download_worker(self, params: dict) -> None:
        quality: str = params["quality"]
        audio_only = quality == "audio"
        playlist: bool = params["playlist"]
        subtitles: bool = params["subtitles"]
        danmaku: bool = params["danmaku"]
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
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            )

        # Bilibili CC/AI subtitles are already generated as .srt natively by yt-dlp's BiliBiliIE,
        # so we don't pass FFmpegSubtitlesConvertor (which would break if danmaku .xml is enabled!).
        sub_langs: list[str] = []
        if subtitles:
            sub_langs.extend(["fr", "fr-.*", "ai-fr", "zh.*", "ai-zh", "en", "en-.*"])
        if danmaku:
            sub_langs.append("danmaku")

        completed_ids: set[str] = set()

        def progress_hook(d: dict) -> None:
            if self.cancel_event.is_set():
                raise DownloadCancelled("Cancelled by user")
            status = d.get("status")
            info_dict = d.get("info_dict") or {}
            pl_idx = info_dict.get("playlist_index")
            pl_cnt = info_dict.get("n_entries") or info_dict.get("playlist_count")
            prefix = f"[{pl_idx}/{pl_cnt}] " if (pl_idx and pl_cnt and pl_cnt > 1) else ""

            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                frac = (downloaded / total) if total else 0.0
                pct = frac * 100.0
                speed = strip_ansi(str(d.get("_speed_str") or "")).strip()
                eta = strip_ansi(str(d.get("_eta_str") or "")).strip()
                fname = Path(d.get("filename") or "").name
                short_name = (fname[:34] + "…") if len(fname) > 36 else fname
                info = f"{prefix}{pct:.1f}%"
                if speed:
                    info += f"  ·  {speed}"
                if eta:
                    info += f"  ·  ETA {eta}"
                if short_name:
                    info += f"  ·  {short_name}"
                self.msg_queue.put(("progress", frac, info))
            elif status == "finished":
                vid = info_dict.get("id") or d.get("filename")
                if vid:
                    completed_ids.add(str(vid))
                self.msg_queue.put(("progress", 1.0, f"{prefix}{self.t('merging')}"))

        logger = QueueLogger(self.msg_queue)
        ydl_opts: dict = {
            "format": fmt,
            "outtmpl": outtmpl,
            "noplaylist": not playlist,
            "postprocessors": postprocessors,
            "writesubtitles": bool(sub_langs),
            "writeautomaticsub": subtitles,
            "subtitleslangs": sub_langs if sub_langs else ["fr", "zh.*", "en"],
            "writethumbnail": bool(params["save_cover"]),
            "ignoreerrors": playlist,
            "windowsfilenames": True,
            "trim_file_name": 100,
            "retries": 3,
            "fragment_retries": 3,
            "concurrent_fragment_downloads": 3,
            "sleep_interval_requests": 1,
            "logger": logger,
            "progress_hooks": [progress_hook],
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

        self.msg_queue.put(("log", f"URLs ({len(params['urls'])}): {', '.join(params['urls'])}"))
        self.msg_queue.put(("log", f"Output: {output_dir}"))

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ret = ydl.download(params["urls"])
            err_count = len(logger.errors)
            ok_count = len(completed_ids)
            if ret != 0 or err_count > 0:
                if ok_count > 0:
                    self.msg_queue.put(("done", "partial", (ok_count, max(err_count, 1))))
                else:
                    detail = logger.errors[-1] if logger.errors else "Download failed (no media saved)."
                    self.msg_queue.put(("done", "error", detail))
            else:
                self.msg_queue.put(("done", "ok", None))
        except DownloadCancelled:
            self.msg_queue.put(("done", "cancelled", None))
        except Exception as exc:
            self.msg_queue.put(("done", "error", strip_ansi(str(exc))))

    # -----------------------------------------------------------------------
    # UI Queue Loop & Lifecycle
    # -----------------------------------------------------------------------

    def _poll_queue(self) -> None:
        if not self.winfo_exists():
            return
        try:
            while True:
                item = self.msg_queue.get_nowait()
                kind = item[0]
                if kind == "log":
                    self._append_log(item[1])
                elif kind == "account":
                    self.account_info = item[1]
                    self._render_account_label()
                elif kind == "restore_main":
                    self.restore_main_window()
                elif kind == "show_mini":
                    self._enter_mini_mode()
                elif kind == "quit_app":
                    self._quit_completely(force=bool(item[1]))
                elif kind == "preview":
                    self._apply_preview(item[1], item[2])
                elif kind == "grab_result":
                    grabbed_url = item[1]
                    if grabbed_url:
                        self.receive_external_url(grabbed_url, auto_start=False)
                    else:
                        self.restore_main_window()
                        self.status_lbl.configure(text=self.t("grab_failed_tip"), text_color=BILI_PINK)
                elif kind == "progress":
                    _, frac, text = item
                    self.progress_bar.set(max(0.0, min(1.0, frac)))
                    self.status_lbl.configure(text=text, text_color=TEXT_PRIMARY)
                elif kind == "done":
                    _, state, payload = item
                    self._set_running(False)
                    if state == "ok":
                        self.progress_bar.set(1.0)
                        self.status_lbl.configure(text=self.t("done_status"), text_color=SUCCESS)
                        messagebox.showinfo(self.t("done_title"), self.t("done_msg"))
                    elif state == "partial":
                        ok_n, err_n = payload
                        self.status_lbl.configure(
                            text=self.t("done_partial", ok=ok_n, err=err_n),
                            text_color="#D97706",
                        )
                        self._toggle_logs(force_show=True)
                        messagebox.showwarning(
                            self.t("partial_title"),
                            self.t("partial_msg", ok=ok_n, err=err_n),
                        )
                    elif state == "cancelled":
                        self.progress_bar.set(0.0)
                        self.status_lbl.configure(text=self.t("stopped"), text_color=TEXT_MUTED)
                    else:
                        self.progress_bar.set(0.0)
                        self.status_lbl.configure(text=self.t("stopped"), text_color=DANGER)
                        self._toggle_logs(force_show=True)
                        messagebox.showerror(self.t("fail_title"), str(payload))
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def start_background_services(self) -> None:
        """Start System Tray (Windows), Dock reopen (macOS), and single-instance IPC listener."""
        if sys.platform == "darwin":
            try:
                self.createcommand("tk::mac::ReopenApplication", self.restore_main_window)
                self.createcommand("tk::mac::Quit", lambda: self._quit_completely(force=False))
            except Exception:
                pass
            self.bind_all("<Command-q>", lambda _e: self._quit_completely(force=False))
        else:
            self._start_tray_icon()
        self._start_ipc_listener()

    def _start_tray_icon(self) -> None:
        if sys.platform != "win32" or pystray is None or self._tray_icon is not None:
            return
        try:
            menu = pystray.Menu(
                pystray.MenuItem(
                    "Open / 打开主窗口",
                    lambda _icon, _item: self.msg_queue.put(("restore_main", None)),
                    default=True,
                ),
                pystray.MenuItem(
                    "Mini Popup / 悬浮小窗",
                    lambda _icon, _item: self.msg_queue.put(("show_mini", None)),
                ),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(
                    "Quit / 彻底退出",
                    lambda _icon, _item: self.msg_queue.put(("quit_app", False)),
                ),
            )
            self._tray_icon = pystray.Icon(
                "BilibiliVideoHelper",
                make_little_tv_pil(64),
                "Bilibili Video Helper / B站学习视频助手",
                menu,
            )
            self._tray_icon.run_detached()
        except Exception:
            self._tray_icon = None

    def _start_ipc_listener(self) -> None:
        try:
            nonce = secrets.token_hex(12)
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", 0))
            port = int(sock.getsockname()[1])
            sock.listen(4)
            sock.settimeout(0.6)
            self._ipc_sock = sock
            self._ipc_path.write_text(
                json.dumps({"port": port, "nonce": nonce, "pid": os.getpid()}),
                encoding="utf-8",
            )

            def loop() -> None:
                while not self._ipc_stop.is_set():
                    try:
                        conn, _addr = sock.accept()
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    try:
                        data = conn.recv(256).decode("utf-8", errors="ignore").strip()
                        conn.close()
                        if data == f"SHOW {nonce}":
                            self.msg_queue.put(("restore_main", None))
                        elif data == f"QUIT {nonce}":
                            self.msg_queue.put(("quit_app", True))
                    except Exception:
                        pass

            threading.Thread(target=loop, daemon=True).start()
        except Exception:
            self._ipc_sock = None

    def _on_close(self) -> None:
        """Clicking X hides the window and keeps the app alive in the background process & System Tray."""
        self._save_current_settings()
        self.withdraw()
        if not self._tray_notified and self._tray_icon is not None:
            self._tray_notified = True
            try:
                self._tray_icon.notify(
                    "已最小化到系统托盘并在后台运行（右键托盘图标可彻底退出）。",
                    "Bilibili Video Helper",
                )
            except Exception:
                pass

    def _quit_completely(self, force: bool = False) -> None:
        """Truly terminate the background process (via tray Quit or installer upgrade)."""
        if self.is_running and not force:
            self.restore_main_window()
            if not messagebox.askyesno(self.t("exit_title"), self.t("exit_msg")):
                return
            self.cancel_event.set()
        elif self.is_running:
            self.cancel_event.set()

        self._ipc_stop.set()
        if self._ipc_sock:
            try:
                self._ipc_sock.close()
            except Exception:
                pass
        try:
            if self._ipc_path.is_file():
                self._ipc_path.unlink()
        except Exception:
            pass
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None
        if self._qr_dialog and self._qr_dialog.winfo_exists():
            self._qr_dialog._close()
        self._save_current_settings()
        try:
            self.floating_popup.destroy()
        except Exception:
            pass
        self.destroy()


def _send_ipc_command(cmd: str) -> bool:
    """Send SHOW or QUIT to an already-running background instance via local IPC."""
    ipc_file = get_user_data_dir() / "ipc.json"
    if not ipc_file.is_file():
        return False
    try:
        info = json.loads(ipc_file.read_text(encoding="utf-8"))
        port = int(info["port"])
        nonce = str(info["nonce"])
        with socket.create_connection(("127.0.0.1", port), timeout=1.5) as s:
            s.sendall(f"{cmd} {nonce}\n".encode("utf-8"))
        return True
    except Exception:
        return False


def _acquire_single_instance_mutex():
    """Return lock handle if this is the primary instance, or None if already running."""
    if sys.platform == "win32":
        try:
            ERROR_ALREADY_EXISTS = 183
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.CreateMutexW(None, False, "Local\\BilibiliStudyVideoHelper_SingleInstance")
            if handle and kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(handle)
                return None
            return handle
        except Exception:
            return True
    try:
        import fcntl  # type: ignore

        lock_path = get_user_data_dir() / "instance.lock"
        fp = open(lock_path, "w", encoding="utf-8")
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fp
    except BlockingIOError:
        return None
    except Exception:
        return True


def _enable_windows_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def run_self_test() -> None:
    """Comprehensive offline self-test for frozen .exe and source runs."""
    ff = find_ffmpeg()
    assert ff and Path(ff).is_file(), f"Bundled ffmpeg missing: {ff}"
    assert yt_dlp.version.__version__, "yt-dlp version missing"

    # 1. URL extraction on messy share text
    sample = (
        "【法语入门第一课！】 https://www.bilibili.com/video/BV1xx411c7mD/?vd_source=123）\n"
        "短链 https://b23.tv/abc1234，还有 BV1ab411c7mE 和 av170001\n"
        "duplicate: https://www.bilibili.com/video/BV1xx411c7mD/?vd_source=123"
    )
    parsed = extract_urls(sample)
    assert len(parsed) == 4, f"Unexpected parsed URLs: {parsed}"
    assert all(is_bilibili_url(u) for u in parsed)

    # 2. Parts range validation
    assert PARTS_RANGE_RE.match("1-5, 8")
    assert PARTS_RANGE_RE.match("2")
    assert not PARTS_RANGE_RE.match("1-abc")

    # 3. Format selectors & duration formatting
    assert "vcodec^=avc" in build_format_selector("1080p", True)
    assert "vcodec^=avc" not in build_format_selector("1080p", False)
    assert build_format_selector("audio", True) == "bestaudio/best"
    assert format_duration(213) == "03:33"
    assert format_duration(3665) == "1:01:05"

    # 4. Brand icon + rounded cover + QR image generation
    tv = make_little_tv_pil(96)
    assert tv.size == (96, 96)
    cov = make_rounded_cover(Image.new("RGB", (320, 200), (251, 114, 153)), (144, 81), "03:33")
    assert cov.size == (144, 81)
    qr = qrcode.QRCode(border=2)
    qr.add_data("https://www.bilibili.com/")
    qr.make(fit=True)
    assert qr.make_image(fill_color="black", back_color="white").size[0] > 0

    # 5. Full UI + Floating Popup + 3-language cycle (without overwriting settings)
    app = BiliHelperApp()
    app.withdraw()
    orig_lang = app.lang
    for lang in ("EN", "中文", "FR"):
        app.lang = lang
        app._apply_translations()
        app.update_idletasks()
    app.lang = orig_lang
    app.floating_popup.show_watching(12345, "法语零基础发音教程第一课")
    app.floating_popup.withdraw()
    app.floating_popup.show_clipboard("https://www.bilibili.com/video/BV1xx411c7mD")
    app.floating_popup.withdraw()
    app.floating_popup.show_mini()
    app.floating_popup.withdraw()
    app.destroy()


def main() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    _enable_windows_dpi_awareness()

    if "--self-test" in sys.argv:
        run_self_test()
        return

    if "--quit" in sys.argv:
        _send_ipc_command("QUIT")
        return

    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        # Already running in background process — wake up existing window and exit!
        _send_ipc_command("SHOW")
        return

    app = BiliHelperApp()
    app.start_background_services()
    app.mainloop()


if __name__ == "__main__":
    main()

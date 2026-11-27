# Bilibili Study Video Helper (`BilibiliVideoHelper.exe`)

A Bilibili-styled, standalone Windows desktop app (CustomTkinter + [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) + bundled `ffmpeg`) for saving Bilibili videos, MP3 audio, subtitles, covers, and danmaku for language learning and teaching.

> Note: This tool does not bypass DRM or access controls. Please use it only for personal/educational offline study and respect creators' rights and Bilibili's Terms of Service.

## Highlights

- **Bilibili-Inspired Design:** Sakura Pink (`#FB7299`) & Sky Blue (`#00AEEC`) palette, Little-TV (`小电视`) mascot icon, `大会员` badge, and live **Video Preview Card** (cover thumbnail, duration, UP主, and part count).
- **Floating Watch Popup (`看片浮窗` / `Mini Popup`):**
  - While you're watching a Bilibili video in Chrome, Edge, or Firefox (non-fullscreen), a small floating Bilibili Little-TV card appears in the bottom-right corner without stealing focus—click **Grab & Open (`抓取导入`)** to jump straight into the main `.exe` with that video loaded, or **Open (`打开`)** to bring up the app.
  - Also pops up automatically when you copy a Bilibili link (`Ctrl+C` / Share button) with a 1-click **Quick Download (`一键下载`)** button.
  - Click **Mini Popup (`悬浮小窗`)** in the header anytime to shrink the main window into a floating bubble while browsing.
- **Zero Setup for Your Teacher:** Everything (Python, UI, `yt-dlp`, `ffmpeg`) is packed into a single `BilibiliVideoHelper.exe`.
- **EN / 中文 / FR Interface** + Light/Dark mode toggle.
- **Built-in Bilibili QR Code Login (`扫码登录`):** Log in with the Bilibili phone app—saved privately in `%LOCALAPPDATA%\BilibiliVideoHelper\cookies.txt` (never inside the `.exe` folder).
- **PowerPoint & Windows Compatible MP4:** Prefers H.264 + AAC by default so downloaded clips play cleanly in PowerPoint and Windows Media Player.
- **Bilibili Extras:** Subtitles (`.srt`), optional parts range (`分P范围`, e.g. `1-5, 8`), cover thumbnail (`.jpg`), danmaku (`.xml`), and MP3 audio-only mode.

## For Your Teacher (Using the `.exe`)

1. Share **`dist\BilibiliVideoHelper.exe`** (only this single file).
2. Double-click `BilibiliVideoHelper.exe` (on first launch, click **More info → Run anyway** if Windows SmartScreen prompts about an unsigned app).
3. Switch language to **EN / 中文 / FR** at the top right if desired.
4. *(Optional)* Click **QR Login (`扫码登录`)** and scan with the Bilibili phone app for your own account's 1080P+ / 大会员 quality and CC subtitles.
5. Keep the app open (or click **Mini Popup**) while watching Bilibili—use **Grab & Open** from the floating card, or paste links directly, then click **Start Download**.

## Web / HTML Version (`docs/index.html` + `bili_web.py`)

Prefer using it right in your browser (Chrome / Edge / Firefox)?

- **Live Web UI (GitHub Pages):** https://qianpinjun.github.io/bilibili_study_helepr/
- **Run with local download engine:**

```powershell
.\.venv\Scripts\python.exe bili_web.py
```

Or double-click **`start_web.bat`**. It starts a local-only server at `http://127.0.0.1:8765/` and opens the Bilibili-styled web app automatically, complete with live cover previews, QR login, EN/中文/FR switcher, Light/Dark mode, browser file downloads, and a drag-to-bookmarks **"Send to Bilibili Helper"** bookmarklet.

## Rebuilding the `.exe`

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe build_exe.py
```

The standalone executable is generated at `dist\BilibiliVideoHelper.exe`.

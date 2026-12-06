#!/usr/bin/env python3
r"""
Bilibili Study Video Helper — Standalone Windows Installer Wizard (BilibiliVideoHelper_Setup.exe).

Installs BilibiliVideoHelper.exe into %LOCALAPPDATA%\Programs\BilibiliVideoHelper (no Admin needed),
creates a native Windows Desktop shortcut (桌面快捷方式) and Start Menu shortcut with the
Bilibili Little-TV icon, and optionally launches the app immediately.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw


BILI_PINK = "#FB7299"
BILI_PINK_HOVER = "#E85B84"
BILI_BLUE = "#00AEEC"
BILI_BLUE_HOVER = "#0095CC"
BG_COLOR = "#F6F7F8"
CARD_BG = "#FFFFFF"
CARD_BORDER = "#E3E5E7"
TEXT_PRIMARY = "#18191C"
TEXT_MUTED = "#61666D"
SUBTLE_BTN = "#F1F2F3"
SUBTLE_BTN_HOVER = "#E3E5E7"

APP_EXE_NAME = "BilibiliVideoHelper.exe"
SHORTCUT_NAME = "B站学习视频助手.lnk"
CREATE_NO_WINDOW = 0x08000000


def get_bundle_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def find_payload_exe() -> Path | None:
    for p in (
        get_bundle_dir() / APP_EXE_NAME,
        Path(__file__).resolve().parent / "dist" / APP_EXE_NAME,
    ):
        if p.is_file():
            return p
    return None


def find_icon_path() -> Path | None:
    for p in (
        get_bundle_dir() / "app_icon.ico",
        Path(__file__).resolve().parent / "build_assets" / "app_icon.ico",
    ):
        if p.is_file():
            return p
    return None


def get_default_install_dir() -> Path:
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local_app) / "Programs" / "BilibiliVideoHelper"


def get_special_folder(name: str) -> Path:
    """Resolve real Windows Desktop or Programs folder (handles OneDrive / custom paths)."""
    if sys.platform == "win32":
        try:
            out = subprocess.check_output(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-WindowStyle",
                    "Hidden",
                    "-Command",
                    f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; [Environment]::GetFolderPath('{name}')",
                ],
                creationflags=CREATE_NO_WINDOW,
                timeout=8,
            )
            txt = out.decode("utf-8", errors="ignore").strip()
            if txt:
                return Path(txt)
        except Exception:
            pass
    if name == "Desktop":
        return Path.home() / "Desktop"
    return Path(os.environ.get("APPDATA") or Path.home()) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def create_windows_shortcut(lnk_path: Path, target_exe: Path, working_dir: Path, icon_path: Path | None) -> None:
    """Create a native Windows .lnk shortcut via WScript.Shell COM (no console window flash)."""
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    esc = lambda s: str(s).replace("'", "''")
    icon_line = f"$s.IconLocation = '{esc(icon_path)},0'" if (icon_path and icon_path.is_file()) else ""
    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{esc(lnk_path)}'); "
        f"$s.TargetPath = '{esc(target_exe)}'; "
        f"$s.WorkingDirectory = '{esc(working_dir)}'; "
        "$s.Description = 'Bilibili Study Video Helper / B站学习视频助手'; "
        f"{icon_line}; "
        "$s.Save()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
        check=True,
        creationflags=CREATE_NO_WINDOW,
        timeout=12,
    )


def request_running_app_quit() -> None:
    """Gracefully ask any background BilibiliVideoHelper.exe to quit before upgrading."""
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    ipc_file = Path(local_app) / "BilibiliVideoHelper" / "ipc.json"
    if not ipc_file.is_file():
        return
    try:
        info = json.loads(ipc_file.read_text(encoding="utf-8"))
        with socket.create_connection(("127.0.0.1", int(info["port"])), timeout=1.5) as s:
            s.sendall(f"QUIT {info['nonce']}\n".encode("utf-8"))
        time.sleep(1.2)
    except Exception:
        pass


def make_little_tv_pil(size: int = 96) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    s = size / 512.0
    pink, pink_dark, blue, white = (251, 114, 153, 255), (232, 91, 132, 255), (0, 174, 236, 255), (255, 255, 255, 255)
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


class InstallerApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.title("B站学习视频助手 安装向导 / Bilibili Video Helper Setup")
        self.geometry("560x430")
        self.resizable(False, False)
        self.configure(fg_color=BG_COLOR)

        icon = find_icon_path()
        if icon:
            try:
                self.iconbitmap(str(icon))
            except Exception:
                pass

        self.payload_exe = find_payload_exe()
        self.install_dir_var = ctk.StringVar(value=str(get_default_install_dir()))
        self.desktop_var = ctk.BooleanVar(value=True)
        self.startmenu_var = ctk.BooleanVar(value=True)
        self.launch_var = ctk.BooleanVar(value=True)
        self._busy = False

        self._tv_img = ctk.CTkImage(light_image=make_little_tv_pil(96), dark_image=make_little_tv_pil(96), size=(48, 48))
        self._build_ui()

    def _build_ui(self) -> None:
        wrap = ctk.CTkFrame(self, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=22, pady=18)

        # Header
        hdr = ctk.CTkFrame(wrap, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 14))
        ctk.CTkLabel(hdr, image=self._tv_img, text="").pack(side="left", padx=(0, 12))
        tcol = ctk.CTkFrame(hdr, fg_color="transparent")
        tcol.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            tcol,
            text="B站学习视频助手 安装向导",
            font=ctk.CTkFont(family="Segoe UI", size=19, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w")
        ctk.CTkLabel(
            tcol,
            text="Bilibili Study Video Helper · 一键安装到本机并创建桌面快捷方式",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=TEXT_MUTED,
        ).pack(anchor="w")

        # Main Card
        card = ctk.CTkFrame(wrap, fg_color=CARD_BG, border_width=1, border_color=CARD_BORDER, corner_radius=14)
        card.pack(fill="both", expand=True, pady=(0, 14))

        ctk.CTkLabel(
            card,
            text="安装位置 / Install Folder:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=16, pady=(14, 6))

        dir_row = ctk.CTkFrame(card, fg_color="transparent")
        dir_row.pack(fill="x", padx=16, pady=(0, 12))
        self.dir_entry = ctk.CTkEntry(
            dir_row,
            textvariable=self.install_dir_var,
            height=34,
            corner_radius=8,
            border_width=1,
            border_color=CARD_BORDER,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.browse_btn = ctk.CTkButton(
            dir_row,
            text="浏览...",
            width=76,
            height=34,
            corner_radius=8,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_PRIMARY,
            command=self._browse,
        )
        self.browse_btn.pack(side="left")

        ctk.CTkCheckBox(
            card,
            text="在桌面创建快捷方式 (Create Desktop Shortcut)",
            variable=self.desktop_var,
            fg_color=BILI_PINK,
            hover_color=BILI_PINK_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(anchor="w", padx=16, pady=(0, 8))

        ctk.CTkCheckBox(
            card,
            text="在开始菜单创建快捷方式 (Create Start Menu Shortcut)",
            variable=self.startmenu_var,
            fg_color=BILI_PINK,
            hover_color=BILI_PINK_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(anchor="w", padx=16, pady=(0, 8))

        ctk.CTkCheckBox(
            card,
            text="安装完成后立即启动 (Launch immediately after install)",
            variable=self.launch_var,
            fg_color=BILI_BLUE,
            hover_color=BILI_BLUE_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        ).pack(anchor="w", padx=16, pady=(0, 12))

        self.status_lbl = ctk.CTkLabel(
            card,
            text="准备就绪（无需管理员权限，支持点击 X 后保持后台托盘运行）。",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=TEXT_MUTED,
        )
        self.status_lbl.pack(anchor="w", padx=16, pady=(2, 6))

        self.progress = ctk.CTkProgressBar(card, height=9, corner_radius=5, progress_color=BILI_BLUE)
        self.progress.set(0.0)
        self.progress.pack(fill="x", padx=16, pady=(0, 14))

        # Action Buttons
        btns = ctk.CTkFrame(wrap, fg_color="transparent")
        btns.pack(fill="x")

        self.uninstall_btn = ctk.CTkButton(
            btns,
            text="卸载 / Uninstall",
            width=118,
            height=40,
            corner_radius=10,
            fg_color=SUBTLE_BTN,
            hover_color=SUBTLE_BTN_HOVER,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._start_uninstall,
        )
        self.uninstall_btn.pack(side="left")

        self.install_btn = ctk.CTkButton(
            btns,
            text="立即安装 / Install Now",
            height=40,
            corner_radius=10,
            fg_color=BILI_PINK,
            hover_color=BILI_PINK_HOVER,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            command=self._start_install,
        )
        self.install_btn.pack(side="right", fill="x", expand=True, padx=(12, 0))

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.install_dir_var.get() or str(get_default_install_dir()))
        if chosen:
            self.install_dir_var.set(str(Path(chosen) / "BilibiliVideoHelper"))

    def _set_status(self, text: str, prog: float | None = None) -> None:
        def apply() -> None:
            self.status_lbl.configure(text=text)
            if prog is not None:
                self.progress.set(prog)

        self.after(0, apply)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.install_btn.configure(state=state)
        self.uninstall_btn.configure(state=state)
        self.browse_btn.configure(state=state)
        self.dir_entry.configure(state=state)

    def _start_install(self) -> None:
        if self._busy:
            return
        if not self.payload_exe or not self.payload_exe.is_file():
            messagebox.showerror("Error", f"Bundled {APP_EXE_NAME} not found.")
            return
        target_dir = Path(self.install_dir_var.get().strip() or str(get_default_install_dir())).resolve()
        self._set_busy(True)
        threading.Thread(
            target=self._install_worker,
            args=(target_dir, bool(self.desktop_var.get()), bool(self.startmenu_var.get()), bool(self.launch_var.get())),
            daemon=True,
        ).start()

    def _install_worker(self, target_dir: Path, make_desktop: bool, make_startmenu: bool, launch_now: bool) -> None:
        try:
            self._set_status("正在检查旧版本后台进程...", 0.15)
            request_running_app_quit()

            self._set_status("正在复制主程序到本机...", 0.35)
            target_dir.mkdir(parents=True, exist_ok=True)
            dest_exe = target_dir / APP_EXE_NAME
            shutil.copy2(self.payload_exe, dest_exe)

            icon_src = find_icon_path()
            dest_icon: Path | None = None
            if icon_src and icon_src.is_file():
                dest_icon = target_dir / "app_icon.ico"
                shutil.copy2(icon_src, dest_icon)

            self._set_status("正在创建桌面快捷方式...", 0.72)
            created_shortcuts: list[str] = []
            if make_desktop:
                desk_lnk = get_special_folder("Desktop") / SHORTCUT_NAME
                create_windows_shortcut(desk_lnk, dest_exe, target_dir, dest_icon)
                created_shortcuts.append(str(desk_lnk))

            if make_startmenu:
                sm_lnk = get_special_folder("Programs") / SHORTCUT_NAME
                create_windows_shortcut(sm_lnk, dest_exe, target_dir, dest_icon)
                created_shortcuts.append(str(sm_lnk))

            self._set_status("安装完成！", 1.0)

            def finish() -> None:
                self._set_busy(False)
                if launch_now:
                    subprocess.Popen([str(dest_exe)], cwd=str(target_dir))
                    messagebox.showinfo(
                        "安装完成 / Installed",
                        f"已安装到：\n{dest_exe}\n\n"
                        + ("桌面快捷方式已创建（B站学习视频助手）。\n" if make_desktop else "")
                        + "主程序正在启动（点击窗口 X 会保留在系统托盘后台运行）。",
                    )
                    self.destroy()
                else:
                    messagebox.showinfo(
                        "安装完成 / Installed",
                        f"已安装到：\n{dest_exe}\n\n"
                        + ("桌面快捷方式已创建（B站学习视频助手）。" if make_desktop else ""),
                    )

            self.after(0, finish)
        except Exception as exc:
            err = str(exc)

            def fail() -> None:
                self._set_busy(False)
                self._set_status("安装失败。", 0.0)
                messagebox.showerror(
                    "安装失败 / Install Failed",
                    f"{err}\n\n如果旧版本正在运行，请先右键右下角托盘图标选择“彻底退出”后再试。",
                )

            self.after(0, fail)

    def _start_uninstall(self) -> None:
        if self._busy:
            return
        target_dir = Path(self.install_dir_var.get().strip() or str(get_default_install_dir())).resolve()
        if not messagebox.askyesno(
            "确认卸载 / Confirm Uninstall",
            f"确定删除已安装的程序和桌面快捷方式吗？\n({target_dir})",
        ):
            return
        self._set_busy(True)
        threading.Thread(target=self._uninstall_worker, args=(target_dir,), daemon=True).start()

    def _uninstall_worker(self, target_dir: Path) -> None:
        try:
            self._set_status("正在关闭后台进程...", 0.25)
            request_running_app_quit()

            self._set_status("正在移除快捷方式与程序文件...", 0.65)
            for folder_key in ("Desktop", "Programs"):
                lnk = get_special_folder(folder_key) / SHORTCUT_NAME
                if lnk.is_file():
                    lnk.unlink()
            if target_dir.is_dir():
                shutil.rmtree(target_dir, ignore_errors=False)

            self._set_status("卸载完成。", 1.0)
            self.after(0, lambda: (self._set_busy(False), messagebox.showinfo("卸载完成", "已移除主程序与快捷方式。")))
        except Exception as exc:
            err = str(exc)
            self.after(0, lambda: (self._set_busy(False), self._set_status("卸载失败。", 0.0), messagebox.showerror("Error", err)))


def _enable_dpi() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def main() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    _enable_dpi()

    if "--self-test" in sys.argv:
        exe = find_payload_exe()
        assert exe and exe.is_file(), f"Missing bundled {APP_EXE_NAME}"
        app = InstallerApp()
        app.withdraw()
        app.update_idletasks()
        app.destroy()
        return

    app = InstallerApp()
    app.mainloop()


if __name__ == "__main__":
    main()

import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox

# Wajib sebelum mengimpor Flask agar mode --windowed/--noconsole tidak crash saat logging
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Bungkam log verbose Flask & error saat OBS belum dibuka
logging.getLogger("werkzeug").setLevel(logging.ERROR)
logging.getLogger("obsws_python").setLevel(logging.CRITICAL)
logging.getLogger("websocket").setLevel(logging.CRITICAL)

import psutil
import pystray
from PIL import Image, ImageDraw

import app as web_app

PORT = 5000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Palet Mini PhoneBox
BG_NAVY = "#000c31"
CARD_BG = "#0b1842"
CARD_BORDER = "#2c3f73"
TEXT_MAIN = "#f4f7ff"
TEXT_MUTED = "#9eb0d6"
GOLD = "#e5b84b"
GREEN = "#34d399"
AMBER = "#fbbf24"
RED = "#f87171"
BTN_DARK = "#152559"

stop_event = threading.Event()
usb_state = {"text": "Memeriksa...", "color": TEXT_MUTED}
server_state = {"ok": False, "text": "Menjalankan...", "color": AMBER}


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass

    try:
        _, _, ips = socket.gethostbyname_ex(socket.gethostname())
        for ip in ips:
            if ip.startswith(("192.168.", "10.", "172.")):
                return ip
        for ip in ips:
            if not ip.startswith("127."):
                return ip
    except Exception:
        pass

    return "Tidak terdeteksi"


def find_adb() -> str | None:
    candidates = [
        web_app.BASE_DIR / "adb.exe",
        web_app.BASE_DIR / "platform-tools" / "adb.exe",
    ]
    for path in candidates:
        if path.exists():
            return str(path)

    which_adb = shutil.which("adb")
    if which_adb:
        return which_adb

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        sdk_adb = Path(local_app_data) / "Android" / "Sdk" / "platform-tools" / "adb.exe"
        if sdk_adb.exists():
            return str(sdk_adb)

    return None


def run_adb(adb_path: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [adb_path, *args],
        capture_output=True,
        text=True,
        timeout=5,
        creationflags=NO_WINDOW,
    )


def adb_watcher_loop():
    """Otomatis memasang adb reverse tcp:5000 setiap HP Android tercolok."""
    while not stop_event.is_set():
        adb_path = find_adb()
        if not adb_path:
            usb_state["text"] = "adb.exe tidak ditemukan"
            usb_state["color"] = RED
            stop_event.wait(5)
            continue

        try:
            dev_res = run_adb(adb_path, "devices")
            lines = [
                line.strip()
                for line in dev_res.stdout.splitlines()
                if line.strip() and not line.startswith("List of devices")
            ]

            has_device = any(line.endswith("\tdevice") or line.endswith(" device") for line in lines)
            has_unauth = any("unauthorized" in line for line in lines)

            if has_device:
                rev_list = run_adb(adb_path, "reverse", "--list")
                if f"tcp:{PORT} tcp:{PORT}" not in rev_list.stdout:
                    run_adb(adb_path, "reverse", f"tcp:{PORT}", f"tcp:{PORT}")
                rev_check = run_adb(adb_path, "reverse", "--list")
                if f"tcp:{PORT} tcp:{PORT}" in rev_check.stdout:
                    usb_state["text"] = "Terhubung (USB Reverse aktif)"
                    usb_state["color"] = GREEN
                else:
                    usb_state["text"] = "HP terdeteksi, reverse gagal"
                    usb_state["color"] = AMBER
            elif has_unauth:
                usb_state["text"] = "Perlu izinkan Debugging USB di HP"
                usb_state["color"] = AMBER
            else:
                usb_state["text"] = "Menunggu kabel USB..."
                usb_state["color"] = TEXT_MUTED
        except Exception:
            usb_state["text"] = "Cek USB tertunda..."
            usb_state["color"] = AMBER

        stop_event.wait(3)


def start_flask_server():
    try:
        server_state["ok"] = True
        server_state["text"] = f"Aktif (port {PORT})"
        server_state["color"] = GREEN
        web_app.app.run(
            host="0.0.0.0",
            port=PORT,
            debug=False,
            threaded=True,
            use_reloader=False,
        )
    except Exception as exc:
        server_state["ok"] = False
        server_state["text"] = f"Gagal: {exc}"
        server_state["color"] = RED


def create_tray_icon_image() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((2, 2, size - 2, size - 2), fill=BG_NAVY, outline=GOLD, width=5)
    draw.rounded_rectangle((18, 16, 46, 48), radius=6, outline=GOLD, width=3)
    draw.ellipse((28, 36, 36, 44), fill=GOLD)
    return img


class MiniPhoneBoxDesktop:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Mini PhoneBox v0.5")
        self.root.configure(bg=BG_NAVY)
        self.root.resizable(True, True)
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        self.tray_icon = None
        self._scrollbar_visible = False
        self.current_wifi_url = f"http://{get_lan_ip()}:{PORT}"

        self._build_ui()
        self._fit_window()
        self._start_tray()
        self._refresh_status()

    def _fit_window(self):
        self.root.update_idletasks()
        req_w = max(440, self.content.winfo_reqwidth() + 8)
        req_h = self.content.winfo_reqheight() + 12

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()

        win_w = min(req_w, screen_w - 80)
        win_h = min(req_h, screen_h - 100)

        x = max(0, (screen_w - win_w) // 2)
        y = max(0, (screen_h - win_h) // 2)

        self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")
        self.root.minsize(380, 320)

    def _toggle_scrollbar(self):
        if self.canvas.winfo_height() <= 1:
            return
        need_scroll = self.content.winfo_reqheight() > self.canvas.winfo_height()
        if need_scroll and not self._scrollbar_visible:
            self.scrollbar.grid()
            self._scrollbar_visible = True
        elif not need_scroll and self._scrollbar_visible:
            self.scrollbar.grid_remove()
            self._scrollbar_visible = False
            self.canvas.yview_moveto(0)

    def _on_mousewheel(self, event):
        if self.content.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _make_status_row(self, parent, label_text: str):
        row = tk.Frame(parent, bg=CARD_BG)
        row.pack(fill="x", pady=4)
        tk.Label(
            row,
            text=label_text,
            bg=CARD_BG,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(side="left")
        val = tk.Label(
            row,
            text="-",
            bg=CARD_BG,
            fg=TEXT_MAIN,
            font=("Segoe UI", 9, "bold"),
            anchor="e",
        )
        val.pack(side="right")
        return val

    def _build_ui(self):
        # Wadah Canvas + Scrollbar (muncul otomatis jika jendela diperkecil)
        wrap = tk.Frame(self.root, bg=BG_NAVY)
        wrap.pack(fill="both", expand=True)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(wrap, bg=BG_NAVY, highlightthickness=0, bd=0)
        self.scrollbar = tk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.scrollbar.grid_remove()

        self.content = tk.Frame(self.canvas, bg=BG_NAVY)
        self._canvas_window = self.canvas.create_window(
            (0, 0), window=self.content, anchor="nw"
        )

        self.content.bind(
            "<Configure>",
            lambda _e: (
                self.canvas.configure(scrollregion=self.canvas.bbox("all")),
                self._toggle_scrollbar(),
            ),
        )
        self.canvas.bind(
            "<Configure>",
            lambda e: (
                self.canvas.itemconfig(self._canvas_window, width=e.width),
                self._toggle_scrollbar(),
            ),
        )
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)

        # Header
        header = tk.Frame(self.content, bg=BG_NAVY, padx=18, pady=14)
        header.pack(fill="x")

        title_wrap = tk.Frame(header, bg=BG_NAVY)
        title_wrap.pack(side="left")
        tk.Label(
            title_wrap,
            text="Mini PhoneBox",
            bg=BG_NAVY,
            fg=GOLD,
            font=("Segoe UI", 16, "bold"),
        ).pack(side="left")
        tk.Label(
            title_wrap,
            text="v0.5",
            bg=BG_NAVY,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9),
            padx=8,
        ).pack(side="left", pady=(5, 0))

        # Kartu status
        card = tk.Frame(
            self.content,
            bg=CARD_BG,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        card.pack(fill="x", padx=18, pady=(0, 10))

        self.lbl_server = self._make_status_row(card, "Server Flask")
        self.lbl_obs = self._make_status_row(card, "OBS Studio")
        self.lbl_usb = self._make_status_row(card, "Kabel USB")
        self.lbl_sys = self._make_status_row(card, "CPU / RAM")

        # Kartu alamat koneksi
        addr_card = tk.Frame(
            self.content,
            bg=CARD_BG,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        addr_card.pack(fill="x", padx=18, pady=(0, 12))

        tk.Label(
            addr_card,
            text="Alamat Akses HP",
            bg=CARD_BG,
            fg=GOLD,
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        self.lbl_usb_url = self._make_status_row(addr_card, "Via Kabel USB")
        self.lbl_usb_url.config(text=f"http://127.0.0.1:{PORT}", fg=TEXT_MAIN)
        self.lbl_wifi_url = self._make_status_row(addr_card, "Via Wi-Fi Lokal")
        self.lbl_wifi_url.config(text=self.current_wifi_url, fg=TEXT_MAIN)

        self.lbl_env_path = tk.Label(
            addr_card,
            text=f".env: {web_app.ENV_PATH}",
            bg=CARD_BG,
            fg=TEXT_MUTED,
            font=("Segoe UI", 7),
            anchor="w",
        )
        self.lbl_env_path.pack(fill="x", pady=(6, 0))

        # Tombol aksi baris 1
        btn_row1 = tk.Frame(self.content, bg=BG_NAVY, padx=18)
        btn_row1.pack(fill="x", pady=(0, 8))
        btn_row1.columnconfigure((0, 1), weight=1)

        tk.Button(
            btn_row1,
            text="Salin URL Wi-Fi",
            command=self.copy_wifi_url,
            bg=GOLD,
            fg=BG_NAVY,
            activebackground="#f0c869",
            activeforeground=BG_NAVY,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            height=2,
            cursor="hand2",
        ).grid(row=0, column=0, sticky="ew", padx=(0, 5))

        tk.Button(
            btn_row1,
            text="Buka di Browser",
            command=self.open_in_browser,
            bg=BTN_DARK,
            fg=TEXT_MAIN,
            activebackground="#223678",
            activeforeground=TEXT_MAIN,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            height=2,
            cursor="hand2",
        ).grid(row=0, column=1, sticky="ew", padx=(5, 0))

        # Tombol aksi baris 2
        btn_row2 = tk.Frame(self.content, bg=BG_NAVY, padx=18)
        btn_row2.pack(fill="x", pady=(0, 12))
        btn_row2.columnconfigure((0, 1), weight=1)

        tk.Button(
            btn_row2,
            text="Sembunyikan ke Tray",
            command=self.hide_to_tray,
            bg=BTN_DARK,
            fg=TEXT_MAIN,
            activebackground="#223678",
            activeforeground=TEXT_MAIN,
            font=("Segoe UI", 9),
            relief="flat",
            height=1,
            pady=6,
            cursor="hand2",
        ).grid(row=0, column=0, sticky="ew", padx=(0, 5))

        tk.Button(
            btn_row2,
            text="Keluar",
            command=self.quit_app,
            bg="#3b1623",
            fg="#ffd5d5",
            activebackground="#592235",
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            height=1,
            pady=6,
            cursor="hand2",
        ).grid(row=0, column=1, sticky="ew", padx=(5, 0))

        self.lbl_toast = tk.Label(
            self.content,
            text="Menutup jendela (X) akan menyembunyikan aplikasi ke System Tray.",
            bg=BG_NAVY,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
        )
        self.lbl_toast.pack(fill="x", padx=18, pady=(0, 14))

    def _start_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem(
                "Tampilkan Panel",
                lambda icon, item: self.root.after(0, self.show_window),
                default=True,
            ),
            pystray.MenuItem(
                "Buka di Browser",
                lambda icon, item: self.root.after(0, self.open_in_browser),
            ),
            pystray.MenuItem(
                "Salin URL Wi-Fi",
                lambda icon, item: self.root.after(0, self.copy_wifi_url),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Keluar",
                lambda icon, item: self.root.after(0, self.quit_app),
            ),
        )
        self.tray_icon = pystray.Icon(
            "MiniPhoneBox",
            create_tray_icon_image(),
            "Mini PhoneBox",
            menu,
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _refresh_status(self):
        if stop_event.is_set():
            return

        self.lbl_server.config(text=server_state["text"], fg=server_state["color"])

        if web_app.obs_connected:
            self.lbl_obs.config(text="Terhubung", fg=GREEN)
        elif web_app.obs_auth_failed:
            self.lbl_obs.config(text="Butuh Password OBS", fg=AMBER)
        else:
            self.lbl_obs.config(text="Menunggu OBS...", fg=RED)

        self.lbl_usb.config(text=usb_state["text"], fg=usb_state["color"])

        mem = psutil.virtual_memory()
        self.lbl_sys.config(
            text=f"CPU {web_app.cpu_usage:.0f}%  |  RAM {mem.percent:.0f}%",
            fg=TEXT_MAIN,
        )

        lan_ip = get_lan_ip()
        self.current_wifi_url = f"http://{lan_ip}:{PORT}"
        self.lbl_wifi_url.config(text=self.current_wifi_url)

        self.root.after(2000, self._refresh_status)

    def copy_wifi_url(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.current_wifi_url)
        self.lbl_toast.config(text=f"Disalin: {self.current_wifi_url}", fg=GREEN)
        self.root.after(
            3000,
            lambda: self.lbl_toast.config(
                text="Menutup jendela (X) akan menyembunyikan aplikasi ke System Tray.",
                fg=TEXT_MUTED,
            ),
        )

    def open_in_browser(self):
        webbrowser.open(f"http://127.0.0.1:{PORT}")

    def hide_to_tray(self):
        self.root.withdraw()

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def quit_app(self):
        stop_event.set()
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass
        os._exit(0)

    def run(self):
        self.root.mainloop()


def main():
    if is_port_in_use(PORT):
        tmp = tk.Tk()
        tmp.withdraw()
        messagebox.showinfo(
            "Mini PhoneBox",
            f"Port {PORT} sudah aktif.\nMini PhoneBox mungkin sudah berjalan di System Tray.",
        )
        tmp.destroy()
        return

    threading.Thread(target=web_app.cpu_monitor_loop, daemon=True).start()
    threading.Thread(target=start_flask_server, daemon=True).start()
    threading.Thread(target=adb_watcher_loop, daemon=True).start()

    desktop = MiniPhoneBoxDesktop()
    desktop.run()


if __name__ == "__main__":
    main()
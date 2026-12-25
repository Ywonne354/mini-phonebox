import ctypes
import inspect
import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from datetime import datetime
from pathlib import Path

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
import webview
from dotenv import set_key
from PIL import Image, ImageDraw

import app as web_app

APP_VERSION = "v0.5.1"
PORT = 5000
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

stop_event = threading.Event()
quitting = False

_window = None
_tray_icon = None

log_lock = threading.Lock()
activity_logs = deque(maxlen=120)

server_state = {"ok": False, "text": "Menjalankan...", "level": "warn"}
usb_state = {"text": "Memeriksa...", "level": "muted"}
_last_obs_state = {"key": None}


def add_log(message: str, level: str = "muted"):
    timestamp = datetime.now().strftime("%H:%M:%S")
    with log_lock:
        activity_logs.appendleft(
            {"time": timestamp, "level": level, "msg": str(message)}
        )


def get_logs_snapshot() -> list[dict]:
    with log_lock:
        return list(activity_logs)


def show_native_dialog(title: str, message: str, flags: int = 0x40):
    """Tampilkan pesan popup bawaan Windows tanpa ketergantungan tkinter."""
    try:
        ctypes.windll.user32.MessageBoxW(0, str(message), str(title), flags)
    except Exception:
        pass


def copy_to_clipboard(text: str) -> bool:
    """Salin teks Unicode ke clipboard Windows via Win32 API."""
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    try:
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32

        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalUnlock.restype = ctypes.c_int
        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        kernel32.GlobalFree.restype = ctypes.c_void_p

        user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        user32.OpenClipboard.restype = ctypes.c_int
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = ctypes.c_int
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = ctypes.c_int

        data = str(text).encode("utf-16-le") + b"\x00\x00"
        h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h_mem:
            raise RuntimeError("GlobalAlloc gagal")

        ptr = kernel32.GlobalLock(h_mem)
        if not ptr:
            kernel32.GlobalFree(h_mem)
            raise RuntimeError("GlobalLock gagal")

        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h_mem)

        opened = False
        for _ in range(5):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.04)

        if not opened:
            kernel32.GlobalFree(h_mem)
            raise RuntimeError("Clipboard sedang sibuk")

        user32.EmptyClipboard()
        res = user32.SetClipboardData(CF_UNICODETEXT, h_mem)
        if not res:
            kernel32.GlobalFree(h_mem)
            user32.CloseClipboard()
            raise RuntimeError("SetClipboardData gagal")

        user32.CloseClipboard()
        return True
    except Exception:
        try:
            subprocess.run(
                ["clip"],
                input=str(text),
                text=True,
                encoding="utf-8",
                check=True,
                creationflags=NO_WINDOW,
            )
            return True
        except Exception:
            return False


def get_desktop_ui_dir() -> Path:
    """Prioritaskan folder desktop_ui di sebelah MiniPhoneBox.exe agar mudah diedit tanpa rebuild."""
    external = web_app.BASE_DIR / "desktop_ui"
    if (external / "index.html").exists():
        return external
    return web_app.RESOURCE_DIR / "desktop_ui"


def get_icon_path() -> Path | None:
    candidates = [
        web_app.BASE_DIR / "assets" / "icon.ico",
        web_app.RESOURCE_DIR / "assets" / "icon.ico",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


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


def get_obs_status() -> tuple[str, str]:
    if web_app.obs_connected:
        key, text, level = "connected", "Terhubung", "ok"
    elif web_app.obs_auth_failed:
        key, text, level = "auth_failed", "Butuh Password OBS", "warn"
    else:
        key, text, level = "waiting", "Menunggu OBS...", "err"

    if _last_obs_state["key"] != key:
        _last_obs_state["key"] = key
        if key == "connected":
            add_log("OBS Studio WebSocket terhubung.", "ok")
        elif key == "auth_failed":
            add_log("OBS menolak koneksi: password WebSocket belum cocok.", "warn")
        else:
            add_log("Menunggu OBS Studio WebSocket aktif...", "warn")

    return text, level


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


def set_usb_state(text: str, level: str):
    changed = usb_state["text"] != text or usb_state["level"] != level
    usb_state["text"] = text
    usb_state["level"] = level
    if changed:
        add_log(f"USB: {text}", level)


def adb_watcher_loop():
    """Otomatis memasang adb reverse tcp:5000 setiap HP Android tercolok."""
    while not stop_event.is_set():
        adb_path = find_adb()
        if not adb_path:
            set_usb_state("adb.exe tidak ditemukan", "err")
            stop_event.wait(5)
            continue

        try:
            dev_res = run_adb(adb_path, "devices")
            lines = [
                line.strip()
                for line in dev_res.stdout.splitlines()
                if line.strip() and not line.startswith("List of devices")
            ]

            has_device = any(
                line.endswith("\tdevice") or line.endswith(" device") for line in lines
            )
            has_unauth = any("unauthorized" in line for line in lines)

            if has_device:
                rev_list = run_adb(adb_path, "reverse", "--list")
                if f"tcp:{PORT} tcp:{PORT}" not in rev_list.stdout:
                    run_adb(adb_path, "reverse", f"tcp:{PORT}", f"tcp:{PORT}")
                rev_check = run_adb(adb_path, "reverse", "--list")
                if f"tcp:{PORT} tcp:{PORT}" in rev_check.stdout:
                    set_usb_state("Terhubung (USB Reverse)", "ok")
                else:
                    set_usb_state("HP terdeteksi, reverse gagal", "warn")
            elif has_unauth:
                set_usb_state("Izinkan Debugging USB di HP", "warn")
            else:
                set_usb_state("Menunggu kabel USB...", "muted")
        except Exception:
            set_usb_state("Cek USB tertunda...", "warn")

        stop_event.wait(3)


def start_flask_server():
    try:
        server_state["ok"] = True
        server_state["text"] = f"Aktif (port {PORT})"
        server_state["level"] = "ok"
        add_log(f"Server Flask aktif di port {PORT}.", "ok")
        web_app.app.run(
            host="0.0.0.0",
            port=PORT,
            debug=False,
            threaded=True,
            use_reloader=False,
        )
    except Exception as exc:
        server_state["ok"] = False
        server_state["text"] = "Gagal start server"
        server_state["level"] = "err"
        add_log(f"Server Flask gagal: {exc}", "err")


def load_tray_image() -> Image.Image:
    icon_path = get_icon_path()
    if icon_path is not None:
        try:
            with Image.open(icon_path) as img:
                return img.convert("RGBA").resize((64, 64), Image.LANCZOS)
        except Exception:
            pass

    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (4, 4, size - 4, size - 4),
        radius=16,
        fill=(5, 14, 36, 255),
        outline=(135, 192, 255, 235),
        width=4,
    )
    draw.rounded_rectangle((16, 16, 30, 30), radius=5, fill=(96, 165, 250, 255))
    draw.rounded_rectangle((34, 16, 48, 30), radius=5, fill=(30, 64, 140, 255))
    draw.rounded_rectangle((16, 34, 30, 48), radius=5, fill=(30, 64, 140, 255))
    draw.rounded_rectangle((34, 34, 48, 48), radius=5, fill=(56, 189, 248, 255))
    return img


def show_window():
    if _window is None:
        return
    try:
        _window.show()
        _window.restore()
    except Exception:
        pass


def hide_window():
    if _window is None:
        return
    try:
        _window.hide()
    except Exception:
        pass


def perform_quit():
    global quitting
    if quitting:
        return
    quitting = True
    stop_event.set()

    if _tray_icon is not None:
        try:
            _tray_icon.stop()
        except Exception:
            pass

    if _window is not None:
        try:
            _window.destroy()
        except Exception:
            pass

    threading.Timer(0.15, os._exit, args=(0,)).start()


def on_window_closing():
    if quitting:
        return True
    hide_window()
    return False


def start_tray():
    global _tray_icon

    def on_open_browser(_icon, _item):
        webbrowser.open(f"http://127.0.0.1:{PORT}")

    def on_copy_wifi(_icon, _item):
        copy_to_clipboard(f"http://{get_lan_ip()}:{PORT}")

    menu = pystray.Menu(
        pystray.MenuItem(
            "Tampilkan Panel",
            lambda _icon, _item: show_window(),
            default=True,
        ),
        pystray.MenuItem("Buka di Browser", on_open_browser),
        pystray.MenuItem("Salin URL Wi-Fi", on_copy_wifi),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Keluar", lambda _icon, _item: perform_quit()),
    )

    _tray_icon = pystray.Icon(
        "MiniPhoneBox",
        load_tray_image(),
        f"Mini PhoneBox {APP_VERSION}",
        menu,
    )
    threading.Thread(target=_tray_icon.run, daemon=True).start()


class DesktopAPI:
    """API yang dipanggil dari desktop_ui/script.js lewat window.pywebview.api."""

    def get_status(self) -> dict:
        obs_text, obs_level = get_obs_status()
        mem = psutil.virtual_memory()
        lan_ip = get_lan_ip()

        return {
            "server_text": server_state["text"],
            "server_level": server_state["level"],
            "obs_text": obs_text,
            "obs_level": obs_level,
            "usb_text": usb_state["text"],
            "usb_level": usb_state["level"],
            "cpu": round(float(getattr(web_app, "cpu_usage", 0.0)), 1),
            "ram": round(float(mem.percent), 1),
            "usb_url": f"http://127.0.0.1:{PORT}",
            "wifi_url": f"http://{lan_ip}:{PORT}",
            "env_path": str(web_app.ENV_PATH),
            "logs": get_logs_snapshot(),
        }

    def get_settings(self) -> dict:
        return {
            "obs_host": str(getattr(web_app, "OBS_HOST", "127.0.0.1")),
            "obs_port": int(getattr(web_app, "OBS_PORT", 4455)),
            "obs_password": str(getattr(web_app, "OBS_PASSWORD", "")),
            "obs_mic_name": str(getattr(web_app, "OBS_MIC_NAME", "Mic/Aux")),
            "obs_desktop_name": str(getattr(web_app, "OBS_DESKTOP_NAME", "Desktop Audio")),
        }

    def save_settings(self, payload: dict) -> dict:
        try:
            host = str(payload.get("obs_host", "127.0.0.1")).strip() or "127.0.0.1"
            port = int(payload.get("obs_port", 4455))
            if not (1 <= port <= 65535):
                return {"ok": False, "message": "Port OBS harus antara 1 sampai 65535."}

            password = str(payload.get("obs_password", ""))
            mic_name = str(payload.get("obs_mic_name", "Mic/Aux")).strip() or "Mic/Aux"
            desktop_name = (
                str(payload.get("obs_desktop_name", "Desktop Audio")).strip()
                or "Desktop Audio"
            )

            env_path = Path(web_app.ENV_PATH)
            env_path.parent.mkdir(parents=True, exist_ok=True)
            if not env_path.exists():
                env_path.touch()

            updates = {
                "OBS_HOST": host,
                "OBS_PORT": str(port),
                "OBS_PASSWORD": password,
                "OBS_MIC_NAME": mic_name,
                "OBS_DESKTOP_NAME": desktop_name,
            }
            for key, value in updates.items():
                set_key(str(env_path), key, value)
                os.environ[key] = value

            web_app.OBS_HOST = host
            web_app.OBS_PORT = port
            web_app.OBS_PASSWORD = password
            web_app.OBS_MIC_NAME = mic_name
            web_app.OBS_DESKTOP_NAME = desktop_name

            add_log("Konfigurasi OBS disimpan ke file .env.", "ok")
            return {"ok": True, "message": "Pengaturan disimpan ke .env"}
        except Exception as exc:
            add_log(f"Gagal menyimpan .env: {exc}", "err")
            return {"ok": False, "message": f"Gagal menyimpan: {exc}"}

    def copy_text(self, text: str) -> dict:
        ok = copy_to_clipboard(str(text))
        return {"ok": ok}

    def open_browser(self, url: str) -> dict:
        target = str(url).strip()
        if not target.startswith(("http://", "https://")):
            target = f"http://127.0.0.1:{PORT}"
        webbrowser.open(target)
        return {"ok": True}

    def open_env_folder(self) -> dict:
        try:
            folder = Path(web_app.ENV_PATH).parent
            os.startfile(str(folder))
            return {"ok": True}
        except Exception as exc:
            add_log(f"Gagal membuka folder .env: {exc}", "err")
            return {"ok": False}

    def clear_logs(self) -> dict:
        with log_lock:
            activity_logs.clear()
        return {"ok": True}

    def minimize_window(self):
        if _window is not None:
            try:
                _window.minimize()
            except Exception:
                pass

    def hide_to_tray(self):
        hide_window()

    def quit_app(self):
        perform_quit()


def main():
    global _window

    if is_port_in_use(PORT):
        show_native_dialog(
            "Mini PhoneBox",
            f"Port {PORT} sudah aktif.\nMini PhoneBox mungkin sudah berjalan di System Tray.",
        )
        return

    ui_dir = get_desktop_ui_dir()
    index_file = ui_dir / "index.html"
    if not index_file.exists():
        show_native_dialog(
            "Mini PhoneBox - Error",
            f"File antarmuka tidak ditemukan:\n{index_file}",
            flags=0x10,
        )
        return

    add_log(f"Mini PhoneBox {APP_VERSION} dimulai.", "ok")
    add_log(f"UI dimuat dari: {ui_dir}", "muted")

    threading.Thread(target=web_app.cpu_monitor_loop, daemon=True).start()
    threading.Thread(target=start_flask_server, daemon=True).start()
    threading.Thread(target=adb_watcher_loop, daemon=True).start()

    api = DesktopAPI()
    _window = webview.create_window(
        title=f"Mini PhoneBox {APP_VERSION}",
        url=index_file.resolve().as_uri(),
        js_api=api,
        width=470,
        height=660,
        min_size=(400, 420),
        resizable=True,
        frameless=True,
        easy_drag=False,
        background_color="#020612",
    )
    _window.events.closing += on_window_closing

    start_tray()

    start_kwargs = {"debug": False}
    icon_path = get_icon_path()
    if icon_path is not None and "icon" in inspect.signature(webview.start).parameters:
        start_kwargs["icon"] = str(icon_path)

    webview.start(**start_kwargs)


if __name__ == "__main__":
    main()
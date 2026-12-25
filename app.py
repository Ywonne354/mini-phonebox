import base64
import os
import sys
import threading
import time
from pathlib import Path

import obsws_python as obs
import psutil
from dotenv import load_dotenv, set_key
from flask import Flask, Response, jsonify, render_template, request


def get_resource_dir() -> Path:
    """Folder aset read-only (templates, static) — mendukung PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def get_runtime_dir() -> Path:
    """Folder permanen di sebelah MiniPhoneBox.exe (untuk file .env)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


RESOURCE_DIR = get_resource_dir()
BASE_DIR = get_runtime_dir()
ENV_PATH = BASE_DIR / ".env"
load_dotenv(ENV_PATH)

OBS_HOST = os.getenv("OBS_HOST", "127.0.0.1")
OBS_PORT = int(os.getenv("OBS_PORT", "4455"))
OBS_PASSWORD = os.getenv("OBS_PASSWORD", "")
OBS_MIC_NAME = os.getenv("OBS_MIC_NAME", "Mic/Aux")
OBS_DESKTOP_NAME = os.getenv("OBS_DESKTOP_NAME", "Desktop Audio")

app = Flask(
    __name__,
    template_folder=str(RESOURCE_DIR / "templates"),
    static_folder=str(RESOURCE_DIR / "static"),
)

# Status sistem (background thread agar CPU akurat)
cpu_usage = 0.0

# Status & kunci koneksi OBS (mencegah tabrakan preview vs tombol kontrol)
obs_lock = threading.Lock()
obs_client = None
obs_connected = False
obs_auth_failed = False
obs_last_error = ""
last_connect_attempt = 0.0


def cpu_monitor_loop():
    global cpu_usage
    while True:
        cpu_usage = psutil.cpu_percent(interval=1)


def is_usb_request() -> bool:
    """Kabel USB lewat adb reverse masuk sebagai 127.0.0.1 / localhost."""
    addr = request.remote_addr or ""
    return addr in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def is_auth_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    keywords = ("failed to identify", "authentication", "auth", "password", "4009")
    return any(k in msg for k in keywords)


def save_obs_password_to_env(new_password: str) -> None:
    if not ENV_PATH.exists():
        ENV_PATH.touch()
    set_key(str(ENV_PATH), "OBS_PASSWORD", new_password, quote_mode="always")


def disconnect_obs_unlocked() -> None:
    global obs_client, obs_connected
    if obs_client is not None:
        try:
            obs_client.disconnect()
        except Exception:
            pass
    obs_client = None
    obs_connected = False


def connect_obs_unlocked(password=None, force: bool = False) -> bool:
    """Menyambungkan ke OBS WebSocket. Wajib dipanggil di dalam obs_lock."""
    global obs_client, obs_connected, obs_auth_failed, obs_last_error, last_connect_attempt

    now = time.time()
    if not force:
        if obs_auth_failed:
            return False
        if now - last_connect_attempt < 4.0:
            return obs_connected

    last_connect_attempt = now
    pwd = OBS_PASSWORD if password is None else password

    disconnect_obs_unlocked()
    try:
        client = obs.ReqClient(
            host=OBS_HOST,
            port=OBS_PORT,
            password=pwd,
            timeout=3,
        )
        obs_client = client
        obs_connected = True
        obs_auth_failed = False
        obs_last_error = ""
        return True
    except Exception as exc:
        obs_client = None
        obs_connected = False
        obs_last_error = str(exc)
        obs_auth_failed = is_auth_error(exc)
        return False


def mark_obs_error_unlocked(exc: Exception) -> None:
    global obs_auth_failed, obs_last_error
    obs_last_error = str(exc)
    obs_auth_failed = is_auth_error(exc)
    disconnect_obs_unlocked()


def safe_get_mute_unlocked(input_name: str):
    if not input_name or obs_client is None:
        return None
    try:
        return bool(obs_client.get_input_mute(input_name).input_muted)
    except Exception:
        return None


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    mem = psutil.virtual_memory()
    system_info = {
        "cpu_percent": round(cpu_usage, 1),
        "ram_percent": round(mem.percent, 1),
        "ram_used_gb": round(mem.used / (1024 ** 3), 2),
        "ram_total_gb": round(mem.total / (1024 ** 3), 2),
    }

    obs_info = {
        "connected": False,
        "auth_failed": False,
        "error": "",
        "studio_mode": False,
        "record_active": False,
        "record_paused": False,
        "record_timecode": "00:00:00",
        "scenes": [],
        "current_scene": "",
        "preview_scene": "",
        "mic_name": OBS_MIC_NAME,
        "mic_muted": None,
        "desktop_name": OBS_DESKTOP_NAME,
        "desktop_muted": None,
    }

    with obs_lock:
        if not obs_connected:
            connect_obs_unlocked(force=False)

        if obs_connected and obs_client is not None:
            try:
                rec = obs_client.get_record_status()
                scene_resp = obs_client.get_scene_list()

                studio_mode = False
                try:
                    studio_mode = bool(
                        obs_client.get_studio_mode_enabled().studio_mode_enabled
                    )
                except Exception:
                    studio_mode = False

                scenes = [s["sceneName"] for s in reversed(scene_resp.scenes)]
                raw_tc = getattr(rec, "output_timecode", "00:00:00") or "00:00:00"

                obs_info.update({
                    "connected": True,
                    "auth_failed": False,
                    "error": "",
                    "studio_mode": studio_mode,
                    "record_active": bool(rec.output_active),
                    "record_paused": bool(rec.output_paused),
                    "record_timecode": raw_tc.split(".")[0],
                    "scenes": scenes,
                    "current_scene": scene_resp.current_program_scene_name or "",
                    "preview_scene": scene_resp.current_preview_scene_name or "",
                    "mic_muted": safe_get_mute_unlocked(OBS_MIC_NAME),
                    "desktop_muted": safe_get_mute_unlocked(OBS_DESKTOP_NAME),
                })
            except Exception as exc:
                mark_obs_error_unlocked(exc)
                obs_info["auth_failed"] = obs_auth_failed
                obs_info["error"] = obs_last_error
        else:
            obs_info["auth_failed"] = obs_auth_failed
            obs_info["error"] = obs_last_error

    return jsonify({
        "is_usb": is_usb_request(),
        "system": system_info,
        "obs": obs_info,
    })


@app.route("/api/obs/connect", methods=["POST"])
def api_obs_connect():
    global OBS_PASSWORD
    data = request.get_json(silent=True) or {}
    password = data.get("password", "")
    save_env = bool(data.get("save", False))

    if not isinstance(password, str):
        return jsonify({"ok": False, "error": "Format password tidak valid."}), 400

    with obs_lock:
        ok = connect_obs_unlocked(password=password, force=True)
        if not ok:
            status_code = 401 if obs_auth_failed else 503
            return jsonify({
                "ok": False,
                "auth_failed": obs_auth_failed,
                "error": (
                    "Password WebSocket OBS tidak cocok."
                    if obs_auth_failed
                    else "Tidak dapat terhubung ke OBS. Pastikan OBS Studio sudah terbuka dan WebSocket aktif."
                ),
            }), status_code

    OBS_PASSWORD = password
    os.environ["OBS_PASSWORD"] = password
    saved = False
    if save_env:
        try:
            save_obs_password_to_env(password)
            saved = True
        except Exception as exc:
            return jsonify({
                "ok": True,
                "saved": False,
                "warning": f"Terhubung, tapi gagal menyimpan ke .env: {exc}",
            })

    return jsonify({"ok": True, "saved": saved})


@app.route("/api/obs/record", methods=["POST"])
def api_obs_record():
    data = request.get_json(silent=True) or {}
    action = data.get("action", "toggle")

    with obs_lock:
        if not obs_connected or obs_client is None:
            return jsonify({"ok": False, "error": "OBS belum terhubung."}), 503
        try:
            if action == "start":
                obs_client.start_record()
            elif action == "stop":
                obs_client.stop_record()
            elif action == "pause":
                obs_client.toggle_record_pause()
            else:
                obs_client.toggle_record()
            return jsonify({"ok": True})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/obs/scene", methods=["POST"])
def api_obs_scene():
    data = request.get_json(silent=True) or {}
    scene_name = data.get("scene") or data.get("scene_name")
    if not scene_name:
        return jsonify({"ok": False, "error": "Nama scene kosong."}), 400

    with obs_lock:
        if not obs_connected or obs_client is None:
            return jsonify({"ok": False, "error": "OBS belum terhubung."}), 503
        try:
            obs_client.set_current_program_scene(scene_name)
            return jsonify({"ok": True})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/obs/audio/toggle", methods=["POST"])
def api_obs_audio_toggle():
    data = request.get_json(silent=True) or {}
    target = data.get("target") or data.get("input")

    if target == "mic":
        input_name = OBS_MIC_NAME
    elif target == "desktop":
        input_name = OBS_DESKTOP_NAME
    else:
        return jsonify({"ok": False, "error": "Target audio tidak dikenal."}), 400

    with obs_lock:
        if not obs_connected or obs_client is None:
            return jsonify({"ok": False, "error": "OBS belum terhubung."}), 503
        try:
            res = obs_client.toggle_input_mute(input_name)
            return jsonify({"ok": True, "muted": bool(res.input_muted)})
        except Exception as exc:
            return jsonify({"ok": False, "error": str(exc)}), 500


@app.route("/api/obs/preview")
def api_obs_preview():
    # Preview dikunci khusus jalur lokal / kabel USB (adb reverse)
    if not is_usb_request():
        return jsonify({"ok": False, "error": "Preview hanya tersedia melalui kabel USB."}), 403

    target = request.args.get("target", "program")

    with obs_lock:
        if not obs_connected or obs_client is None:
            return Response(status=503)
        try:
            scene_resp = obs_client.get_scene_list()
            if target == "preview" and scene_resp.current_preview_scene_name:
                source_name = scene_resp.current_preview_scene_name
            else:
                source_name = scene_resp.current_program_scene_name

            if not source_name:
                return Response(status=404)

            shot = obs_client.get_source_screenshot(source_name, "jpg", 640, 360, 65)
            raw = shot.image_data
            if "," in raw:
                raw = raw.split(",", 1)[1]
            img_bytes = base64.b64decode(raw)
        except Exception:
            return Response(status=500)

    return Response(
        img_bytes,
        mimetype="image/jpeg",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )


if __name__ == "__main__":
    threading.Thread(target=cpu_monitor_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
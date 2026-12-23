import os
import threading
import psutil
import obsws_python as obs
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

load_dotenv()

OBS_HOST = os.getenv("OBS_HOST", "127.0.0.1")
OBS_PORT = int(os.getenv("OBS_PORT") or "4455")
OBS_PASSWORD = os.getenv("OBS_PASSWORD", "")
OBS_MIC_NAME = os.getenv("OBS_MIC_NAME", "Mic/Aux")
OBS_DESKTOP_NAME = os.getenv("OBS_DESKTOP_NAME", "Desktop Audio")

app = Flask(__name__)
obs_lock = threading.Lock()
obs_client = None

# Inisialisasi pembacaan CPU pertama agar tidak bernilai 0.0
current_cpu = 0.0


def cpu_monitor():
    global current_cpu
    while True:
        current_cpu = round(psutil.cpu_percent(interval=1), 1)

WINDOWS_SHORTCUTS = {
    "explorer": "explorer.exe",
    "taskmgr": "taskmgr.exe",
    "notepad": "notepad.exe",
    "calc": "calc.exe",
}


def get_obs_client():
    global obs_client
    if obs_client is None:
        obs_client = obs.ReqClient(
            host=OBS_HOST,
            port=OBS_PORT,
            password=OBS_PASSWORD,
            timeout=3,
        )
    return obs_client


def reset_obs_client():
    global obs_client
    if obs_client is not None:
        try:
            obs_client.disconnect()
        except Exception:
            pass
        obs_client = None


def safe_get_mute(client, input_name):
    if not input_name:
        return None
    try:
        return bool(client.get_input_mute(input_name).input_muted)
    except Exception:
        return None


def get_system_status():
    mem = psutil.virtual_memory()
    return {
        "cpu": round(mem.percent, 1),
        "ram_percent": round(mem.percent, 1),
        "ram_used_gb": round(mem.used / (1024 ** 3), 1),
        "ram_total_gb": round(mem.total / (1024 ** 3), 1),
    }


def get_obs_status():
    with obs_lock:
        try:
            cl = get_obs_client()
            scene_info = cl.get_scene_list()
            rec_info = cl.get_record_status()

            scenes = list(
                reversed([s["sceneName"] for s in scene_info.scenes])
            )
            return {
                "connected": True,
                "error": None,
                "recording": bool(rec_info.output_active),
                "paused": bool(rec_info.output_paused),
                "timecode": rec_info.output_timecode.split(".")[0],
                "current_scene": scene_info.current_program_scene_name,
                "scenes": scenes,
                "audio": {
                    "mic": {
                        "name": OBS_MIC_NAME,
                        "muted": safe_get_mute(cl, OBS_MIC_NAME),
                    },
                    "desktop": {
                        "name": OBS_DESKTOP_NAME,
                        "muted": safe_get_mute(cl, OBS_DESKTOP_NAME),
                    },
                },
            }
        except Exception as exc:
            reset_obs_client()
            return {
                "connected": False,
                "error": f"Tidak terhubung ke OBS: {type(exc).__name__}",
                "recording": False,
                "paused": False,
                "timecode": "00:00:00",
                "current_scene": None,
                "scenes": [],
                "audio": {
                    "mic": {"name": OBS_MIC_NAME, "muted": None},
                    "desktop": {"name": OBS_DESKTOP_NAME, "muted": None},
                },
            }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    return jsonify({
        "system": get_system_status(),
        "obs": get_obs_status(),
    })


@app.route("/api/obs/record", methods=["POST"])
def api_obs_record():
    data = request.get_json(silent=True) or {}
    action = data.get("action", "toggle")

    with obs_lock:
        try:
            cl = get_obs_client()
            if action == "start":
                cl.start_record()
            elif action == "stop":
                cl.stop_record()
            elif action == "pause":
                cl.toggle_record_pause()
            else:
                cl.toggle_record()
            return jsonify({"ok": True})
        except Exception as exc:
            reset_obs_client()
            return jsonify({"ok": False, "error": str(type(exc).__name__)}), 503


@app.route("/api/obs/scene", methods=["POST"])
def api_obs_scene():
    data = request.get_json(silent=True) or {}
    scene_name = data.get("scene", "").strip()
    if not scene_name:
        return jsonify({"ok": False, "error": "Nama scene kosong"}), 400

    with obs_lock:
        try:
            cl = get_obs_client()
            cl.set_current_program_scene(scene_name)
            return jsonify({"ok": True, "scene": scene_name})
        except Exception as exc:
            reset_obs_client()
            return jsonify({"ok": False, "error": str(type(exc).__name__)}), 503


@app.route("/api/obs/audio/toggle", methods=["POST"])
def api_obs_audio_toggle():
    data = request.get_json(silent=True) or {}
    target = data.get("target")
    mapping = {
        "mic": OBS_MIC_NAME,
        "desktop": OBS_DESKTOP_NAME,
    }
    input_name = mapping.get(target)
    if not input_name:
        return jsonify({"ok": False, "error": "Target audio tidak valid"}), 400

    with obs_lock:
        try:
            cl = get_obs_client()
            res = cl.toggle_input_mute(input_name)
            muted = getattr(res, "input_muted", None)
            return jsonify({"ok": True, "target": target, "muted": muted})
        except Exception as exc:
            reset_obs_client()
            return jsonify({"ok": False, "error": str(type(exc).__name__)}), 503


@app.route("/api/shortcut/<name>", methods=["POST"])
def api_shortcut(name):
    cmd = WINDOWS_SHORTCUTS.get(name)
    if not cmd:
        return jsonify({"ok": False, "error": "Shortcut tidak ditemukan"}), 404
    try:
        os.startfile(cmd)
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
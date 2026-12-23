import subprocess
import webbrowser
import psutil
from flask import Flask, jsonify, render_template

app = Flask(__name__)

# Daftar aksi yang diizinkan (aman karena dibatasi)
ACTIONS = {
    "browser": lambda: webbrowser.open("https://www.google.com"),
    "explorer": lambda: subprocess.Popen(["explorer.exe"]),
    "notepad": lambda: subprocess.Popen(["notepad.exe"]),
    "calc": lambda: subprocess.Popen(["calc.exe"]),
}


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/stats")
def stats():
    cpu = psutil.cpu_percent(interval=0.2)
    ram = psutil.virtual_memory()
    return jsonify({
        "cpu": cpu,
        "ram_percent": ram.percent,
        "ram_used_gb": round(ram.used / (1024 ** 3), 1),
        "ram_total_gb": round(ram.total / (1024 ** 3), 1),
    })


@app.route("/api/action/<name>", methods=["POST"])
def run_action(name):
    action = ACTIONS.get(name)
    if not action:
        return jsonify({"ok": False, "message": "Aksi tidak ditemukan"}), 404
    try:
        action()
        return jsonify({"ok": True, "message": f"{name} berhasil dijalankan"})
    except Exception as e:
        return jsonify({"ok": False, "message": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
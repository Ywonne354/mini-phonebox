(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const state = {
    usbUrl: "http://127.0.0.1:5000",
    wifiUrl: "http://192.168.0.105:5000",
    logs: [],
    toastTimer: null,
    pollTimer: null,
    settingsLoaded: false,
  };

  function getApi() {
    if (window.pywebview && window.pywebview.api) {
      return window.pywebview.api;
    }
    return null;
  }

  function showToast(message, type) {
    const el = $("toast");
    el.textContent = message;
    el.className = "toast is-show";
    if (type === "ok") el.classList.add("toast--ok");
    if (type === "err") el.classList.add("toast--err");

    if (state.toastTimer) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => {
      el.classList.remove("is-show");
    }, 2800);
  }

  function setPill(el, text, level) {
    el.textContent = text;
    el.className = "pill";
    const allowed = { ok: "pill--ok", warn: "pill--warn", err: "pill--err", muted: "pill--muted" };
    el.classList.add(allowed[level] || "pill--muted");
  }

  function renderLogs(logs) {
    state.logs = Array.isArray(logs) ? logs : [];
    const box = $("log-list");
    $("val-log-count").textContent = state.logs.length + " item";

    box.textContent = "";
    if (state.logs.length === 0) {
      const empty = document.createElement("div");
      empty.className = "log-empty";
      empty.textContent = "Belum ada catatan aktivitas.";
      box.appendChild(empty);
      return;
    }

    state.logs.forEach((entry) => {
      const row = document.createElement("div");
      row.className = "log-item";

      const t = document.createElement("span");
      t.className = "log-time";
      t.textContent = "[" + (entry.time || "--:--:--") + "]";

      const m = document.createElement("span");
      const lvl = entry.level || "muted";
      m.className = "log-msg--" + (["ok", "warn", "err", "muted"].includes(lvl) ? lvl : "muted");
      m.textContent = entry.msg || "";

      row.appendChild(t);
      row.appendChild(m);
      box.appendChild(row);
    });
  }

  function applyStatus(data) {
    if (!data) return;

    setPill($("val-server"), data.server_text || "Menunggu...", data.server_level);
    setPill($("val-obs"), data.obs_text || "Menunggu OBS...", data.obs_level);
    setPill($("val-usb"), data.usb_text || "Menunggu kabel USB...", data.usb_level);

    const cpu = Math.max(0, Math.min(100, Math.round(Number(data.cpu) || 0)));
    const ram = Math.max(0, Math.min(100, Math.round(Number(data.ram) || 0)));
    $("val-cpu").textContent = cpu + "%";
    $("bar-cpu").style.width = cpu + "%";
    $("val-ram").textContent = ram + "%";
    $("bar-ram").style.width = ram + "%";

    if (data.usb_url) {
      state.usbUrl = data.usb_url;
      $("val-usb-url").textContent = data.usb_url;
    }
    if (data.wifi_url) {
      state.wifiUrl = data.wifi_url;
      $("val-wifi-url").textContent = data.wifi_url;
    }
    if (data.env_path) {
      $("val-env-path").textContent = ".env: " + data.env_path;
    }

    if (Array.isArray(data.logs)) {
      renderLogs(data.logs);
    }
  }

  function loadMockPreview() {
    applyStatus({
      server_text: "Aktif (port 5000)",
      server_level: "ok",
      obs_text: "Menunggu OBS...",
      obs_level: "err",
      usb_text: "Terhubung (USB Reverse)",
      usb_level: "ok",
      cpu: 14,
      ram: 62,
      usb_url: "http://127.0.0.1:5000",
      wifi_url: "http://192.168.0.105:5000",
      env_path: "D:\\mini Phonebox\\dist\\MiniPhoneBox\\.env",
      logs: [
        { time: "20:30:01", level: "ok", msg: "Mode preview browser aktif (belum terhubung ke desktop_app.py)." },
        { time: "20:30:03", level: "ok", msg: "Server Flask siap di port 5000." },
        { time: "20:30:06", level: "warn", msg: "Menunggu OBS Studio WebSocket..." },
      ],
    });
    setPill($("badge-live"), "PREVIEW", "warn");
  }

  async function refreshStatus() {
    const api = getApi();
    if (!api) return;
    try {
      const data = await api.get_status();
      setPill($("badge-live"), "LIVE", "ok");
      applyStatus(data);
    } catch (err) {
      setPill($("badge-live"), "TERPUTUS", "err");
    }
  }

  async function loadSettings() {
    const api = getApi();
    if (!api) {
      $("inp-host").value = "127.0.0.1";
      $("inp-port").value = "4455";
      $("inp-mic").value = "Mic/Aux";
      $("inp-desktop").value = "Desktop Audio";
      return;
    }
    try {
      const cfg = await api.get_settings();
      $("inp-host").value = cfg.obs_host || "127.0.0.1";
      $("inp-port").value = cfg.obs_port || 4455;
      $("inp-password").value = cfg.obs_password || "";
      $("inp-mic").value = cfg.obs_mic_name || "Mic/Aux";
      $("inp-desktop").value = cfg.obs_desktop_name || "Desktop Audio";
      state.settingsLoaded = true;
    } catch (err) {
      showToast("Gagal memuat .env", "err");
    }
  }

  async function copyText(text, label) {
    const api = getApi();
    if (api) {
      const res = await api.copy_text(text);
      if (res && res.ok) showToast("Disalin: " + text, "ok");
      else showToast("Gagal menyalin " + (label || "teks"), "err");
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      showToast("Disalin: " + text, "ok");
    } catch {
      showToast("Preview: " + text, "ok");
    }
  }

  function switchTab(tabName) {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.tab === tabName);
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("is-active", panel.id === "tab-" + tabName);
    });
    if (tabName === "settings" && !state.settingsLoaded) {
      loadSettings();
    }
  }

  function bindEvents() {
    // Tabs
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    // Kontrol window
    $("btn-minimize").addEventListener("click", () => {
      const api = getApi();
      if (api) api.minimize_window();
      else showToast("Minimize aktif saat dijalankan lewat .exe");
    });

    const hideToTray = () => {
      const api = getApi();
      if (api) api.hide_to_tray();
      else showToast("Hide to Tray aktif saat dijalankan lewat .exe");
    };

    $("btn-tray").addEventListener("click", hideToTray);
    $("btn-close-hide").addEventListener("click", hideToTray);
    $("btn-hide-tray").addEventListener("click", hideToTray);

    $("btn-quit").addEventListener("click", () => {
      const api = getApi();
      if (api) api.quit_app();
      else showToast("Tombol Keluar aktif saat dijalankan lewat .exe");
    });

    // Salin URL & buka browser
    $("btn-copy-wifi").addEventListener("click", () => copyText(state.wifiUrl, "URL Wi-Fi"));
    $("btn-copy-wifi-mini").addEventListener("click", () => copyText(state.wifiUrl, "URL Wi-Fi"));
    $("btn-copy-usb").addEventListener("click", () => copyText(state.usbUrl, "URL USB"));

    $("btn-open-browser").addEventListener("click", () => {
      const api = getApi();
      if (api) api.open_browser(state.usbUrl);
      else window.open(state.usbUrl, "_blank");
    });

    // Pengaturan .env
    $("btn-toggle-pw").addEventListener("click", () => {
      const inp = $("inp-password");
      inp.type = inp.type === "password" ? "text" : "password";
    });

    $("settings-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = {
        obs_host: $("inp-host").value.trim() || "127.0.0.1",
        obs_port: Number($("inp-port").value) || 4455,
        obs_password: $("inp-password").value,
        obs_mic_name: $("inp-mic").value.trim() || "Mic/Aux",
        obs_desktop_name: $("inp-desktop").value.trim() || "Desktop Audio",
      };

      const api = getApi();
      if (!api) {
        showToast("Simpan .env aktif saat dijalankan lewat .exe", "ok");
        return;
      }

      try {
        const res = await api.save_settings(payload);
        if (res && res.ok) showToast(res.message || "Pengaturan disimpan ke .env", "ok");
        else showToast((res && res.message) || "Gagal menyimpan .env", "err");
      } catch (err) {
        showToast("Error saat menyimpan pengaturan", "err");
      }
    });

    $("btn-open-env-dir").addEventListener("click", () => {
      const api = getApi();
      if (api) api.open_env_folder();
      else showToast("Buka folder aktif saat dijalankan lewat .exe");
    });

    // Log
    $("btn-copy-log").addEventListener("click", () => {
      const text = state.logs
        .map((item) => `[${item.time}] ${item.msg}`)
        .join("\n");
      if (!text) {
        showToast("Log masih kosong");
        return;
      }
      copyText(text, "log");
    });

    $("btn-clear-log").addEventListener("click", async () => {
      const api = getApi();
      if (api) await api.clear_logs();
      renderLogs([]);
      showToast("Log dibersihkan", "ok");
    });
  }

  function startBridge() {
    if (state.pollTimer) clearInterval(state.pollTimer);
    refreshStatus();
    loadSettings();
    state.pollTimer = setInterval(refreshStatus, 2000);
  }

  bindEvents();

  if (getApi()) {
    startBridge();
  } else {
    loadMockPreview();
    window.addEventListener("pywebviewready", startBridge, { once: true });
  }
})();
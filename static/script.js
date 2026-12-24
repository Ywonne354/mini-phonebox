let errorTimer = null;
let isUsbMode = false;
let obsConnected = false;
let studioMode = false;
let lastAuthFailed = false;
let authPromptDismissed = false;

let previewEnabled = true;
let previewTarget = "program";
let previewTimer = null;
let previewInFlight = false;

const el = {
  connBadge: document.getElementById("conn-badge"),
  obsBadge: document.getElementById("obs-badge"),
  btnOpenPw: document.getElementById("btn-open-pw"),
  errorBanner: document.getElementById("error-banner"),

  previewCard: document.getElementById("preview-card"),
  previewToggleBtn: document.getElementById("preview-toggle-btn"),
  previewTargetGroup: document.getElementById("preview-target-group"),
  btnTargetProgram: document.getElementById("btn-target-program"),
  btnTargetPreview: document.getElementById("btn-target-preview"),
  previewImg: document.getElementById("obs-preview-img"),
  previewPlaceholder: document.getElementById("preview-placeholder"),

  cpuValue: document.getElementById("cpu-value"),
  cpuBar: document.getElementById("cpu-bar"),
  ramValue: document.getElementById("ram-value"),
  ramBar: document.getElementById("ram-bar"),
  ramDetail: document.getElementById("ram-detail"),

  recStatusPill: document.getElementById("rec-status-pill"),
  recTimecode: document.getElementById("rec-timecode"),
  btnRecToggle: document.getElementById("btn-rec-toggle"),
  btnRecPause: document.getElementById("btn-rec-pause"),

  sceneList: document.getElementById("scene-list"),

  btnAudioMic: document.getElementById("btn-audio-mic"),
  btnAudioDesktop: document.getElementById("btn-audio-desktop"),
  micLabel: document.getElementById("mic-label"),
  desktopLabel: document.getElementById("desktop-label"),

  pwModal: document.getElementById("pw-modal"),
  pwInput: document.getElementById("pw-input"),
  btnTogglePwVis: document.getElementById("btn-toggle-pw-vis"),
  pwSaveEnv: document.getElementById("pw-save-env"),
  pwError: document.getElementById("pw-error"),
  btnPwCancel: document.getElementById("btn-pw-cancel"),
  btnPwSubmit: document.getElementById("btn-pw-submit"),
};

let currentRecordActive = false;

function showError(message, duration = 3500) {
  el.errorBanner.textContent = message;
  el.errorBanner.classList.remove("hidden");
  if (errorTimer) clearTimeout(errorTimer);
  errorTimer = setTimeout(() => {
    el.errorBanner.classList.add("hidden");
  }, duration);
}

function setMetricBar(barEl, value) {
  const pct = Math.max(0, Math.min(100, value));
  barEl.style.width = `${pct}%`;
  if (pct >= 85) {
    barEl.style.backgroundColor = "#f87171";
  } else if (pct >= 65) {
    barEl.style.backgroundColor = "#fbbf24";
  } else {
    barEl.style.backgroundColor = "#e5b84b";
  }
}

function openPasswordModal() {
  el.pwError.classList.add("hidden");
  el.pwModal.classList.remove("hidden");
  el.pwInput.focus();
}

function closePasswordModal(markDismissed = true) {
  el.pwModal.classList.add("hidden");
  if (markDismissed && lastAuthFailed) {
    authPromptDismissed = true;
  }
}

function renderScenes(scenes, currentScene, previewScene, connected) {
  el.sceneList.innerHTML = "";
  if (!connected || !scenes || scenes.length === 0) {
    const p = document.createElement("p");
    p.className = "empty-text";
    p.textContent = connected
      ? "Belum ada scene di OBS."
      : "Hubungkan OBS untuk menampilkan daftar scene.";
    el.sceneList.appendChild(p);
    return;
  }

  scenes.forEach((name) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "scene-btn";
    btn.textContent = name;
    if (name === currentScene) btn.classList.add("active-program");
    if (studioMode && name === previewScene && name !== currentScene) {
      btn.classList.add("active-preview");
    }
    btn.addEventListener("click", () => switchScene(name));
    el.sceneList.appendChild(btn);
  });
}

function updateAudioButton(btn, labelEl, name, muted, connected) {
  labelEl.textContent = name || "Audio";
  const stateEl = btn.querySelector(".audio-state");

  if (!connected || muted === null || muted === undefined) {
    btn.disabled = true;
    btn.classList.remove("muted");
    stateEl.textContent = connected ? "Tidak ada" : "—";
    return;
  }

  btn.disabled = false;
  if (muted) {
    btn.classList.add("muted");
    stateEl.textContent = "MUTE";
  } else {
    btn.classList.remove("muted");
    stateEl.textContent = "AKTIF";
  }
}

function stopPreviewLoop(placeholderText = "Preview dimatikan") {
  if (previewTimer) {
    clearTimeout(previewTimer);
    previewTimer = null;
  }
  previewInFlight = false;
  el.previewImg.classList.add("hidden");
  el.previewPlaceholder.textContent = placeholderText;
  el.previewPlaceholder.classList.remove("hidden");
}

function shouldRunPreview() {
  return isUsbMode && previewEnabled && obsConnected && !document.hidden;
}

function scheduleNextPreview() {
  if (!shouldRunPreview()) {
    if (!isUsbMode) return;
    if (!previewEnabled) stopPreviewLoop("Preview dimatikan (klik ON untuk mengaktifkan)");
    else if (!obsConnected) stopPreviewLoop("Menunggu koneksi OBS Studio...");
    return;
  }
  if (previewTimer) clearTimeout(previewTimer);
  previewTimer = setTimeout(loadPreviewFrame, 500);
}

function loadPreviewFrame() {
  if (!shouldRunPreview() || previewInFlight) return;
  previewInFlight = true;

  const img = new Image();
  const url = `/api/obs/preview?target=${encodeURIComponent(previewTarget)}&t=${Date.now()}`;

  img.onload = () => {
    previewInFlight = false;
    if (!shouldRunPreview()) return;
    el.previewImg.src = url;
    el.previewImg.classList.remove("hidden");
    el.previewPlaceholder.classList.add("hidden");
    scheduleNextPreview();
  };

  img.onerror = () => {
    previewInFlight = false;
    if (!shouldRunPreview()) return;
    el.previewPlaceholder.textContent = "Gagal memuat preview OBS";
    el.previewPlaceholder.classList.remove("hidden");
    el.previewImg.classList.add("hidden");
    if (previewTimer) clearTimeout(previewTimer);
    previewTimer = setTimeout(loadPreviewFrame, 1500);
  };

  img.src = url;
}

function syncPreviewVisibility() {
  if (!isUsbMode) {
    el.previewCard.classList.add("hidden");
    stopPreviewLoop();
    return;
  }

  el.previewCard.classList.remove("hidden");
  el.previewToggleBtn.textContent = previewEnabled ? "ON" : "OFF";
  el.previewToggleBtn.classList.toggle("active", previewEnabled);

  if (studioMode) {
    el.previewTargetGroup.classList.remove("hidden");
  } else {
    el.previewTargetGroup.classList.add("hidden");
    previewTarget = "program";
  }

  el.btnTargetProgram.classList.toggle("active", previewTarget === "program");
  el.btnTargetPreview.classList.toggle("active", previewTarget === "preview");

  if (shouldRunPreview() && !previewInFlight && !previewTimer) {
    loadPreviewFrame();
  } else if (!shouldRunPreview()) {
    if (!previewEnabled) stopPreviewLoop("Preview dimatikan (klik ON untuk mengaktifkan)");
    else if (!obsConnected) stopPreviewLoop("Menunggu koneksi OBS Studio...");
  }
}

async function fetchStatus() {
  try {
    const res = await fetch("/api/status", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    isUsbMode = Boolean(data.is_usb);
    el.connBadge.textContent = isUsbMode ? "USB" : "WI-FI";
    el.connBadge.className = isUsbMode ? "badge badge-usb" : "badge badge-ok";

    // Sistem laptop
    const sys = data.system;
    el.cpuValue.textContent = `${sys.cpu_percent.toFixed(0)}%`;
    setMetricBar(el.cpuBar, sys.cpu_percent);
    el.ramValue.textContent = `${sys.ram_percent.toFixed(0)}%`;
    setMetricBar(el.ramBar, sys.ram_percent);
    el.ramDetail.textContent = `${sys.ram_used_gb.toFixed(1)} / ${sys.ram_total_gb.toFixed(1)} GB`;

    // Status OBS
    const obs = data.obs;
    obsConnected = Boolean(obs.connected);
    studioMode = Boolean(obs.studio_mode);

    if (obsConnected) {
      el.obsBadge.textContent = "OBS OK";
      el.obsBadge.className = "badge badge-ok";
      lastAuthFailed = false;
      authPromptDismissed = false;
    } else if (obs.auth_failed) {
      el.obsBadge.textContent = "AUTH GAGAL";
      el.obsBadge.className = "badge badge-warn";
      if (!lastAuthFailed && !authPromptDismissed) {
        openPasswordModal();
      }
      lastAuthFailed = true;
    } else {
      el.obsBadge.textContent = "OBS OFF";
      el.obsBadge.className = "badge badge-rec";
      lastAuthFailed = false;
    }

    // Rekaman
    currentRecordActive = Boolean(obs.record_active);
    el.recTimecode.textContent = obs.record_timecode || "00:00:00";

    if (!obsConnected) {
      el.recStatusPill.textContent = "OFFLINE";
      el.recStatusPill.className = "badge badge-muted";
      el.btnRecToggle.disabled = true;
      el.btnRecPause.disabled = true;
      el.btnRecToggle.textContent = "Mulai Rekam";
      el.btnRecToggle.classList.remove("recording");
      el.btnRecPause.textContent = "Jeda";
    } else {
      el.btnRecToggle.disabled = false;
      el.btnRecPause.disabled = !currentRecordActive;

      if (currentRecordActive && obs.record_paused) {
        el.recStatusPill.textContent = "DIJEDA";
        el.recStatusPill.className = "badge badge-warn";
        el.btnRecToggle.textContent = "Stop Rekam";
        el.btnRecToggle.classList.add("recording");
        el.btnRecPause.textContent = "Lanjutkan";
      } else if (currentRecordActive) {
        el.recStatusPill.textContent = "MEREKAM";
        el.recStatusPill.className = "badge badge-rec";
        el.btnRecToggle.textContent = "Stop Rekam";
        el.btnRecToggle.classList.add("recording");
        el.btnRecPause.textContent = "Jeda";
      } else {
        el.recStatusPill.textContent = "SIAGA";
        el.recStatusPill.className = "badge badge-ok";
        el.btnRecToggle.textContent = "Mulai Rekam";
        el.btnRecToggle.classList.remove("recording");
        el.btnRecPause.textContent = "Jeda";
      }
    }

    renderScenes(obs.scenes, obs.current_scene, obs.preview_scene, obsConnected);
    updateAudioButton(el.btnAudioMic, el.micLabel, obs.mic_name, obs.mic_muted, obsConnected);
    updateAudioButton(
      el.btnAudioDesktop,
      el.desktopLabel,
      obs.desktop_name,
      obs.desktop_muted,
      obsConnected
    );

    syncPreviewVisibility();
  } catch (err) {
    el.connBadge.textContent = "OFFLINE";
    el.connBadge.className = "badge badge-rec";
    obsConnected = false;
    stopPreviewLoop("Server laptop tidak terjangkau");
  }
}

async function sendRecordAction(action) {
  try {
    const res = await fetch("/api/obs/record", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) {
      showError(data.error || "Perintah rekaman gagal.");
    }
    fetchStatus();
  } catch (e) {
    showError("Gagal mengirim perintah rekaman.");
  }
}

async function switchScene(sceneName) {
  try {
    const res = await fetch("/api/obs/scene", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scene: sceneName }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) {
      showError(data.error || "Gagal mengganti scene.");
    }
    fetchStatus();
  } catch (e) {
    showError("Gagal mengganti scene.");
  }
}

async function toggleAudio(target) {
  try {
    const res = await fetch("/api/obs/audio/toggle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) {
      showError(data.error || "Gagal mengubah status audio.");
    }
    fetchStatus();
  } catch (e) {
    showError("Gagal mengubah status audio.");
  }
}

async function submitObsPassword() {
  const password = el.pwInput.value;
  const save = el.pwSaveEnv.checked;

  el.btnPwSubmit.disabled = true;
  el.btnPwSubmit.textContent = "Menghubungkan...";
  el.pwError.classList.add("hidden");

  try {
    const res = await fetch("/api/obs/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password, save }),
    });
    const data = await res.json().catch(() => ({}));

    if (!res.ok || !data.ok) {
      el.pwError.textContent = data.error || "Gagal menyambungkan ke OBS.";
      el.pwError.classList.remove("hidden");
    } else {
      el.pwInput.value = "";
      authPromptDismissed = false;
      closePasswordModal(false);
      if (data.warning) showError(data.warning, 4500);
      fetchStatus();
    }
  } catch (e) {
    el.pwError.textContent = "Server laptop tidak merespons.";
    el.pwError.classList.remove("hidden");
  } finally {
    el.btnPwSubmit.disabled = false;
    el.btnPwSubmit.textContent = "Hubungkan";
  }
}

// Event listeners
el.btnRecToggle.addEventListener("click", () => {
  sendRecordAction(currentRecordActive ? "stop" : "start");
});

el.btnRecPause.addEventListener("click", () => {
  sendRecordAction("pause");
});

el.btnAudioMic.addEventListener("click", () => toggleAudio("mic"));
el.btnAudioDesktop.addEventListener("click", () => toggleAudio("desktop"));

el.previewToggleBtn.addEventListener("click", () => {
  previewEnabled = !previewEnabled;
  syncPreviewVisibility();
});

el.btnTargetProgram.addEventListener("click", () => {
  previewTarget = "program";
  syncPreviewVisibility();
  if (shouldRunPreview() && !previewInFlight) loadPreviewFrame();
});

el.btnTargetPreview.addEventListener("click", () => {
  previewTarget = "preview";
  syncPreviewVisibility();
  if (shouldRunPreview() && !previewInFlight) loadPreviewFrame();
});

el.btnOpenPw.addEventListener("click", openPasswordModal);
el.btnPwCancel.addEventListener("click", () => closePasswordModal(true));
el.btnPwSubmit.addEventListener("click", submitObsPassword);

el.pwInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") submitObsPassword();
});

el.btnTogglePwVis.addEventListener("click", () => {
  const isPassword = el.pwInput.type === "password";
  el.pwInput.type = isPassword ? "text" : "password";
  el.btnTogglePwVis.textContent = isPassword ? "Tutup" : "Lihat";
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    stopPreviewLoop("Dijeda saat layar tidak aktif");
  } else {
    fetchStatus();
  }
});

fetchStatus();
setInterval(fetchStatus, 1500);
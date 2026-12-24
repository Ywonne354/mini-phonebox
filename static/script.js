let isFetching = false;
let lastSceneKey = "";
let tempErrorUntil = 0;

function showError(msg, holdMs = 0) {
  const errBox = document.getElementById("obsError");
  if (!msg) {
    if (Date.now() < tempErrorUntil) return;
    errBox.style.display = "none";
    errBox.textContent = "";
    return;
  }
  if (holdMs > 0) {
    tempErrorUntil = Date.now() + holdMs;
  }
  errBox.style.display = "block";
  errBox.textContent = msg;
}

function applyAudioBtn(btnId, labelId, stateId, info, connected) {
  const btn = document.getElementById(btnId);
  const label = document.getElementById(labelId);
  const state = document.getElementById(stateId);
  label.textContent = info.name || "-";

  btn.classList.remove("muted", "unmuted");
  if (!connected || info.muted === null) {
    btn.disabled = true;
    state.textContent = connected ? "TIDAK DITEMUKAN" : "--";
    return;
  }
  btn.disabled = false;
  if (info.muted) {
    btn.classList.add("muted");
    state.textContent = "MUTED";
  } else {
    btn.classList.add("unmuted");
    state.textContent = "AKTIF";
  }
}

function renderScenes(scenes, currentScene, connected) {
  const key = JSON.stringify({ scenes, currentScene, connected });
  if (key === lastSceneKey) return;
  lastSceneKey = key;

  const grid = document.getElementById("sceneGrid");
  grid.innerHTML = "";
  if (!connected || !scenes.length) {
    const empty = document.createElement("button");
    empty.disabled = true;
    empty.textContent = connected ? "Tidak ada scene" : "Menunggu OBS...";
    grid.appendChild(empty);
    return;
  }

  scenes.forEach((name) => {
    const btn = document.createElement("button");
    btn.className = "scene-btn" + (name === currentScene ? " active" : "");
    btn.textContent = name;
    btn.onclick = () => switchScene(name);
    grid.appendChild(btn);
  });
}

async function fetchStatus() {
  if (isFetching) return;
  isFetching = true;
  try {
    const res = await fetch("/api/status");
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();

    const sys = data.system;
    document.getElementById("cpuVal").textContent = `${sys.cpu}%`;
    document.getElementById("cpuBar").style.width = `${Math.min(100, sys.cpu)}%`;
    document.getElementById("ramVal").textContent = `${sys.ram_percent}%`;
    document.getElementById("ramBar").style.width = `${Math.min(100, sys.ram_percent)}%`;
    document.getElementById("ramDetail").textContent = `${sys.ram_used_gb} / ${sys.ram_total_gb} GB`;

    const obs = data.obs;
    const badge = document.getElementById("obsBadge");
    const recToggle = document.getElementById("recToggleBtn");
    const recPause = document.getElementById("recPauseBtn");
    const recDot = document.getElementById("recDot");
    const recState = document.getElementById("recState");
    const recTime = document.getElementById("recTime");

    if (obs.connected) {
      badge.textContent = "OBS: TERHUBUNG";
      badge.className = "badge connected";
      showError("");
    } else {
      badge.textContent = "OBS: TERPUTUS";
      badge.className = "badge disconnected";
      showError(obs.error || "Periksa OBS Studio & file .env");
    }

    recToggle.disabled = !obs.connected;
    recPause.disabled = !obs.connected || !obs.recording;
    recTime.textContent = obs.timecode || "00:00:00";

    if (obs.recording && obs.paused) {
      recDot.className = "dot paused";
      recState.textContent = "DIJEDA";
      recToggle.textContent = "Stop Rekam";
      recToggle.className = "btn-rec-stop";
      recPause.textContent = "Lanjutkan";
    } else if (obs.recording) {
      recDot.className = "dot live";
      recState.textContent = "MEREKAM";
      recToggle.textContent = "Stop Rekam";
      recToggle.className = "btn-rec-stop";
      recPause.textContent = "Jeda";
    } else {
      recDot.className = "dot";
      recState.textContent = "SIAGA";
      recToggle.textContent = "Mulai Rekam";
      recToggle.className = "btn-rec-start";
      recPause.textContent = "Jeda / Lanjut";
    }

    renderScenes(obs.scenes || [], obs.current_scene, obs.connected);
    applyAudioBtn("micBtn", "micLabel", "micState", obs.audio.mic, obs.connected);
    applyAudioBtn("desktopBtn", "desktopLabel", "desktopState", obs.audio.desktop, obs.connected);
  } catch (e) {
    const badge = document.getElementById("obsBadge");
    badge.textContent = "SERVER OFFLINE";
    badge.className = "badge disconnected";
  } finally {
    isFetching = false;
  }
}

async function sendPost(url, payload) {
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showError(err.error || "Perintah gagal dikirim", 3500);
    }
  } catch (e) {
    showError("Tidak bisa menghubungi server laptop", 3500);
  }
  fetchStatus();
}

function obsRecord(action) {
  sendPost("/api/obs/record", { action });
}

function switchScene(scene) {
  sendPost("/api/obs/scene", { scene });
}

function toggleAudio(target) {
  sendPost("/api/obs/audio/toggle", { target });
}

async function runShortcut(name) {
  try {
    await fetch(`/api/shortcut/${name}`, { method: "POST" });
  } catch (e) {
    showError("Shortcut gagal dijalankan", 3500);
  }
}

fetchStatus();
setInterval(fetchStatus, 1500);
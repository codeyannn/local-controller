(() => {
  "use strict";

  const DEADZONE = 0.08;
  const AXIS_THROTTLE_MS = 8; // ~120Hz cap for analog move events; buttons dispatch immediately.
  const DPAD_DIRS = ["up", "down", "left", "right"];
  const LAYOUT_STORAGE_KEY = "ps_controller_layout_v1";
  const PIN_SESSION_KEY = "ps_controller_pin_v1";

  const statusDot = document.getElementById("status-dot");
  const statusText = document.getElementById("status-text");
  const pingText = document.getElementById("ping-text");
  const playersBtn = document.getElementById("players-btn");
  const slotBtn = document.getElementById("slot-btn");
  const editBtn = document.getElementById("edit-btn");
  const modeBtn = document.getElementById("mode-btn");
  const vibBtn = document.getElementById("vib-btn");
  const fsBtn = document.getElementById("fs-btn");
  const dpadEl = document.getElementById("dpad");
  const editToolbar = document.getElementById("edit-toolbar");
  const editTargetEl = document.getElementById("edit-target");
  const editScaleInput = document.getElementById("edit-scale");
  const editScaleVal = document.getElementById("edit-scale-val");
  const editResetBtn = document.getElementById("edit-reset");
  const editDoneBtn = document.getElementById("edit-done");
  const pinModal = document.getElementById("pin-modal");
  const pinForm = document.getElementById("pin-form");
  const pinInput = document.getElementById("pin-input");
  const pinMsg = document.getElementById("pin-msg");

  let ws = null;
  let currentMode = "ds4";
  let currentSlot = 1;
  let maxPlayers = 1;
  let vibEnabled = true;
  let editMode = false;
  let selectedLayoutId = null;
  let sessionPin = sessionStorage.getItem(PIN_SESSION_KEY) || "";
  let waitingForPin = false;
  let lastAxisSent = 0;
  let pendingAxisTimer = null;

  // Custom layout state: { [layoutId]: { tx: number, ty: number, scale: number } }
  const layoutItems = new Map();
  document.querySelectorAll("[data-layout-id]").forEach((el) => {
    layoutItems.set(el.dataset.layoutId, el);
  });
  let layoutConfig = {};

  // Track active buttons by source so multi-touch and D-pad never overwrite each other.
  const buttonPointers = new Map(); // pointerId -> buttonName
  const dpadActive = new Set();
  const axes = { lx: 0, ly: 0, rx: 0, ry: 0 };

  function vibrate(ms) {
    if (vibEnabled && typeof navigator.vibrate === "function") {
      navigator.vibrate(ms);
    }
  }

  function collectButtons() {
    const active = new Set(dpadActive);
    for (const btn of buttonPointers.values()) {
      active.add(btn);
    }
    return Array.from(active);
  }

  function sendState(immediate) {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;

    const now = performance.now();
    if (!immediate && now - lastAxisSent < AXIS_THROTTLE_MS) {
      if (!pendingAxisTimer) {
        pendingAxisTimer = setTimeout(() => {
          pendingAxisTimer = null;
          sendState(true);
        }, AXIS_THROTTLE_MS);
      }
      return;
    }

    if (pendingAxisTimer) {
      clearTimeout(pendingAxisTimer);
      pendingAxisTimer = null;
    }
    lastAxisSent = now;

    const buttons = collectButtons();
    ws.send(
      JSON.stringify({
        type: "state",
        buttons,
        axes,
        triggers: {
          l2: buttons.includes("l2") ? 1.0 : 0.0,
          r2: buttons.includes("r2") ? 1.0 : 0.0,
        },
      })
    );
  }

  function updatePlayerUI() {
    playersBtn.textContent = maxPlayers === 2 ? "2P" : "1P";
    playersBtn.classList.toggle("active", maxPlayers === 2);
    slotBtn.hidden = maxPlayers !== 2;
    slotBtn.textContent = `P${currentSlot}`;
    slotBtn.classList.toggle("slot-p1", currentSlot === 1);
    slotBtn.classList.toggle("slot-p2", currentSlot === 2);
  }

  function updateConnectionUI(online) {
    statusDot.classList.toggle("online", online);
    statusText.textContent = online ? "Connected" : "Reconnecting...";
    if (!online) pingText.textContent = "-- ms";
  }

  function showPinModal(message, isError) {
    waitingForPin = true;
    pinMsg.textContent = message;
    pinMsg.classList.toggle("err", Boolean(isError));
    pinModal.hidden = false;
    pinInput.value = "";
    pinInput.focus();
  }

  function hidePinModal() {
    waitingForPin = false;
    pinModal.hidden = true;
  }

  pinForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sessionPin = pinInput.value.trim();
    if (!sessionPin) return;
    sessionStorage.setItem(PIN_SESSION_KEY, sessionPin);
    hidePinModal();
    connect();
  });

  function connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const query = sessionPin ? `?pin=${encodeURIComponent(sessionPin)}` : "";
    ws = new WebSocket(`${proto}//${location.host}/ws${query}`);

    ws.addEventListener("open", () => {
      updateConnectionUI(true);
      sendState(true);
    });

    ws.addEventListener("message", (event) => {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return;
      }
      if (msg.type === "ready" || msg.type === "config") {
        hidePinModal();
        currentMode = msg.mode === "xbox" ? "xbox" : "ds4";
        modeBtn.textContent = currentMode === "ds4" ? "PS4" : "XBOX";
        if (msg.slot === 1 || msg.slot === 2) currentSlot = msg.slot;
        if (msg.max_players === 1 || msg.max_players === 2) maxPlayers = msg.max_players;
        updatePlayerUI();
      } else if (msg.type === "mode") {
        currentMode = msg.mode === "xbox" ? "xbox" : "ds4";
        modeBtn.textContent = currentMode === "ds4" ? "PS4" : "XBOX";
      } else if (msg.type === "pong" && typeof msg.t === "number") {
        const rtt = Math.max(0, Math.round(performance.now() - msg.t));
        pingText.textContent = `${rtt} ms`;
      }
    });

    ws.addEventListener("close", (event) => {
      updateConnectionUI(false);
      if (event.code === 4401) {
        sessionPin = "";
        sessionStorage.removeItem(PIN_SESSION_KEY);
        const isInvalid = event.reason === "Invalid PIN";
        showPinModal(isInvalid ? "PIN salah, coba lagi." : "Lihat PIN di terminal laptop.", isInvalid);
        return;
      }
      if (event.code === 4429) {
        showPinModal("Terlalu banyak percobaan salah. Tunggu 1 menit.", true);
        return;
      }
      if (!waitingForPin) {
        setTimeout(connect, 1000);
      }
    });

    ws.addEventListener("error", () => {
      ws.close();
    });
  }

  // Periodic ping for live latency display.
  setInterval(() => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "ping", t: performance.now() }));
    }
  }, 2000);

  // Digital buttons (face, shoulders, L3/R3, system).
  document.querySelectorAll("[data-btn]").forEach((el) => {
    const btnName = el.dataset.btn;

    el.addEventListener("pointerdown", (e) => {
      if (editMode) return;
      e.preventDefault();
      el.setPointerCapture(e.pointerId);
      buttonPointers.set(e.pointerId, btnName);
      el.classList.add("pressed");
      vibrate(12);
      sendState(true);
    });

    const release = (e) => {
      if (!buttonPointers.has(e.pointerId)) return;
      buttonPointers.delete(e.pointerId);
      const stillHeld = Array.from(buttonPointers.values()).includes(btnName);
      if (!stillHeld) el.classList.remove("pressed");
      sendState(true);
    };

    el.addEventListener("pointerup", release);
    el.addEventListener("pointercancel", release);
  });

  // Slide-friendly 8-way D-Pad (supports diagonals and thumb-sliding for platformers).
  let dpadPointerId = null;

  function updateDpadFromPoint(clientX, clientY) {
    const rect = dpadEl.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const dx = (clientX - cx) / (rect.width / 2);
    const dy = (clientY - cy) / (rect.height / 2);
    const mag = Math.hypot(dx, dy);

    const next = new Set();
    if (mag >= 0.22) {
      const angle = (Math.atan2(dy, dx) * 180) / Math.PI; // -180..180, 0=right, 90=down
      if (angle > -157.5 && angle < -22.5) next.add("up");
      if (angle > 22.5 && angle < 157.5) next.add("down");
      if (angle > -67.5 && angle < 67.5) next.add("right");
      if (angle > 112.5 || angle < -112.5) next.add("left");
    }

    let changed = next.size !== dpadActive.size;
    if (!changed) {
      for (const dir of next) {
        if (!dpadActive.has(dir)) {
          changed = true;
          break;
        }
      }
    }

    if (changed) {
      dpadActive.clear();
      next.forEach((d) => dpadActive.add(d));
      DPAD_DIRS.forEach((dir) => {
        dpadEl
          .querySelector(`[data-dir="${dir}"]`)
          .classList.toggle("active", dpadActive.has(dir));
      });
      if (dpadActive.size > 0) vibrate(8);
      sendState(true);
    }
  }

  dpadEl.addEventListener("pointerdown", (e) => {
    if (editMode) return;
    e.preventDefault();
    dpadPointerId = e.pointerId;
    dpadEl.setPointerCapture(e.pointerId);
    updateDpadFromPoint(e.clientX, e.clientY);
  });

  dpadEl.addEventListener("pointermove", (e) => {
    if (e.pointerId !== dpadPointerId) return;
    updateDpadFromPoint(e.clientX, e.clientY);
  });

  function clearDpad(e) {
    if (e.pointerId !== dpadPointerId) return;
    dpadPointerId = null;
    if (dpadActive.size > 0) {
      dpadActive.clear();
      DPAD_DIRS.forEach((dir) => {
        dpadEl.querySelector(`[data-dir="${dir}"]`).classList.remove("active");
      });
      sendState(true);
    }
  }

  dpadEl.addEventListener("pointerup", clearDpad);
  dpadEl.addEventListener("pointercancel", clearDpad);

  // Dual virtual analog sticks.
  document.querySelectorAll(".stick-zone").forEach((zone) => {
    const isLeft = zone.dataset.stick === "left";
    const knob = zone.querySelector(".stick-knob");
    let activePointerId = null;

    function updateStick(clientX, clientY) {
      const rect = zone.getBoundingClientRect();
      const maxRadius = rect.width * 0.36;
      let dx = clientX - (rect.left + rect.width / 2);
      let dy = clientY - (rect.top + rect.height / 2);
      const dist = Math.hypot(dx, dy);

      if (dist > maxRadius) {
        dx = (dx / dist) * maxRadius;
        dy = (dy / dist) * maxRadius;
      }

      // Compensate for parent scale so the knob stays aligned with the finger at any custom size.
      const scale = (layoutConfig[zone.dataset.layoutId] && layoutConfig[zone.dataset.layoutId].scale) || 1;
      knob.style.transform = `translate3d(${dx / scale}px, ${dy / scale}px, 0)`;

      let nx = dx / maxRadius;
      let ny = dy / maxRadius;
      if (Math.hypot(nx, ny) < DEADZONE) {
        nx = 0;
        ny = 0;
      }

      if (isLeft) {
        axes.lx = Number(nx.toFixed(3));
        axes.ly = Number(ny.toFixed(3));
      } else {
        axes.rx = Number(nx.toFixed(3));
        axes.ry = Number(ny.toFixed(3));
      }
      sendState(false);
    }

    zone.addEventListener("pointerdown", (e) => {
      if (editMode) return;
      e.preventDefault();
      activePointerId = e.pointerId;
      zone.setPointerCapture(e.pointerId);
      zone.classList.add("active");
      updateStick(e.clientX, e.clientY);
    });

    zone.addEventListener("pointermove", (e) => {
      if (e.pointerId !== activePointerId) return;
      updateStick(e.clientX, e.clientY);
    });

    function releaseStick(e) {
      if (e.pointerId !== activePointerId) return;
      activePointerId = null;
      zone.classList.remove("active");
      knob.style.transform = "translate3d(0, 0, 0)";
      if (isLeft) {
        axes.lx = 0;
        axes.ly = 0;
      } else {
        axes.rx = 0;
        axes.ry = 0;
      }
      sendState(true);
    }

    zone.addEventListener("pointerup", releaseStick);
    zone.addEventListener("pointercancel", releaseStick);
  });

  // Utility controls: 1P/2P toggle, P1/P2 slot switch, PS4/Xbox switch, vibration, fullscreen.
  playersBtn.addEventListener("click", () => {
    const next = maxPlayers === 2 ? 1 : 2;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "players", max_players: next }));
    }
  });

  slotBtn.addEventListener("click", () => {
    if (maxPlayers !== 2) return;
    const nextSlot = currentSlot === 1 ? 2 : 1;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "slot", slot: nextSlot }));
    }
  });

  modeBtn.addEventListener("click", () => {
    const next = currentMode === "ds4" ? "xbox" : "ds4";
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: "mode", mode: next }));
    }
  });

  vibBtn.addEventListener("click", () => {
    vibEnabled = !vibEnabled;
    vibBtn.classList.toggle("active", vibEnabled);
    if (vibEnabled) vibrate(15);
  });

  fsBtn.addEventListener("click", async () => {
    try {
      if (!document.fullscreenElement) {
        await document.documentElement.requestFullscreen();
        if (screen.orientation && screen.orientation.lock) {
          await screen.orientation.lock("landscape").catch(() => {});
        }
      } else {
        await document.exitFullscreen();
      }
    } catch {
      // Ignore fullscreen denial on unsupported browsers.
    }
  });

  function resetAllInputs() {
    buttonPointers.clear();
    dpadActive.clear();
    axes.lx = axes.ly = axes.rx = axes.ry = 0;
    document.querySelectorAll(".pressed").forEach((el) => el.classList.remove("pressed"));
    document.querySelectorAll(".dpad-arm.active").forEach((el) => el.classList.remove("active"));
    document.querySelectorAll(".stick-knob").forEach((knob) => {
      knob.style.transform = "translate3d(0, 0, 0)";
    });
    sendState(true);
  }

  // --- Interactive Layout & Size Editor ---
  function clampNum(v, min, max, fallback) {
    const n = Number(v);
    return Number.isFinite(n) ? Math.max(min, Math.min(max, n)) : fallback;
  }

  function applyLayoutItem(id) {
    const el = layoutItems.get(id);
    if (!el) return;
    const cfg = layoutConfig[id] || { tx: 0, ty: 0, scale: 1 };
    el.style.setProperty("--tx", `${cfg.tx}px`);
    el.style.setProperty("--ty", `${cfg.ty}px`);
    el.style.setProperty("--scale", String(cfg.scale));
  }

  function loadLayout() {
    try {
      const raw = localStorage.getItem(LAYOUT_STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      if (parsed && typeof parsed === "object") {
        layoutConfig = {};
        for (const [id, cfg] of Object.entries(parsed)) {
          if (!layoutItems.has(id) || !cfg || typeof cfg !== "object") continue;
          layoutConfig[id] = {
            tx: clampNum(cfg.tx, -600, 600, 0),
            ty: clampNum(cfg.ty, -400, 400, 0),
            scale: clampNum(cfg.scale, 0.6, 1.6, 1),
          };
        }
      }
    } catch {
      layoutConfig = {};
    }
    layoutItems.forEach((_, id) => applyLayoutItem(id));
  }

  function saveLayout() {
    try {
      localStorage.setItem(LAYOUT_STORAGE_KEY, JSON.stringify(layoutConfig));
    } catch {
      // Ignore storage quota / private mode failures.
    }
  }

  function selectLayoutItem(id) {
    selectedLayoutId = id;
    layoutItems.forEach((el, itemId) => {
      el.classList.toggle("layout-selected", itemId === id);
    });
    if (!id || !layoutItems.has(id)) {
      editTargetEl.textContent = "Pilih tombol lalu geser";
      editScaleInput.disabled = true;
      editScaleInput.value = "100";
      editScaleVal.textContent = "100%";
      return;
    }
    const el = layoutItems.get(id);
    const cfg = layoutConfig[id] || { tx: 0, ty: 0, scale: 1 };
    const pct = Math.round(cfg.scale * 100);
    editTargetEl.textContent = el.dataset.layoutLabel || id;
    editScaleInput.disabled = false;
    editScaleInput.value = String(pct);
    editScaleVal.textContent = `${pct}%`;
  }

  function setEditMode(enabled) {
    editMode = enabled;
    document.body.classList.toggle("edit-mode", enabled);
    editBtn.classList.toggle("active", enabled);
    editToolbar.hidden = !enabled;
    if (enabled) {
      resetAllInputs();
      selectLayoutItem(null);
    } else {
      selectLayoutItem(null);
      saveLayout();
    }
  }

  // Drag-to-move for every editable element in Edit Mode.
  layoutItems.forEach((el, id) => {
    let dragPointerId = null;
    let startX = 0;
    let startY = 0;
    let origTx = 0;
    let origTy = 0;

    el.addEventListener(
      "pointerdown",
      (e) => {
        if (!editMode) return;
        e.preventDefault();
        e.stopPropagation();
        selectLayoutItem(id);
        dragPointerId = e.pointerId;
        el.setPointerCapture(e.pointerId);
        const cfg = layoutConfig[id] || { tx: 0, ty: 0, scale: 1 };
        startX = e.clientX;
        startY = e.clientY;
        origTx = cfg.tx;
        origTy = cfg.ty;
      },
      true // Capture phase ensures dragging works on containers like face-diamond and system-buttons.
    );

    el.addEventListener("pointermove", (e) => {
      if (!editMode || e.pointerId !== dragPointerId) return;
      const cfg = layoutConfig[id] || { tx: 0, ty: 0, scale: 1 };
      cfg.tx = Math.round(clampNum(origTx + (e.clientX - startX), -600, 600, 0));
      cfg.ty = Math.round(clampNum(origTy + (e.clientY - startY), -400, 400, 0));
      layoutConfig[id] = cfg;
      applyLayoutItem(id);
    });

    const endDrag = (e) => {
      if (e.pointerId !== dragPointerId) return;
      dragPointerId = null;
      saveLayout();
    };
    el.addEventListener("pointerup", endDrag);
    el.addEventListener("pointercancel", endDrag);
  });

  editBtn.addEventListener("click", () => setEditMode(!editMode));
  editDoneBtn.addEventListener("click", () => setEditMode(false));

  editScaleInput.addEventListener("input", () => {
    if (!selectedLayoutId) return;
    const pct = clampNum(editScaleInput.value, 60, 160, 100);
    const cfg = layoutConfig[selectedLayoutId] || { tx: 0, ty: 0, scale: 1 };
    cfg.scale = Number((pct / 100).toFixed(2));
    layoutConfig[selectedLayoutId] = cfg;
    editScaleVal.textContent = `${pct}%`;
    applyLayoutItem(selectedLayoutId);
    saveLayout();
  });

  editResetBtn.addEventListener("click", () => {
    layoutConfig = {};
    layoutItems.forEach((_, id) => applyLayoutItem(id));
    selectLayoutItem(selectedLayoutId);
    saveLayout();
  });

  // Safety reset if the tab is backgrounded while holding inputs.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) resetAllInputs();
  });

  loadLayout();
  connect();
})();

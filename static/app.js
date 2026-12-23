(() => {
  "use strict";

  // -------------------------------------------------------------------------
  // State & DOM Refs
  // -------------------------------------------------------------------------
  const body = document.body;
  const statusLabel = document.getElementById("statusLabel");
  const subTelemetry = document.getElementById("subTelemetry");
  const stateCaption = document.getElementById("stateCaption");
  const orbWrapper = document.getElementById("orbWrapper");
  const orbCore = orbWrapper.querySelector(".orb-core");
  const orbCanvas = document.getElementById("orbCanvas");
  const orbCtx = orbCanvas.getContext("2d");

  const transcriptPanel = document.getElementById("transcriptPanel");
  const transcriptList = document.getElementById("transcriptList");
  const chatForm = document.getElementById("chatForm");
  const textInput = document.getElementById("textInput");
  const micBtn = document.getElementById("micBtn");
  const wakeToggleBtn = document.getElementById("wakeToggleBtn");
  const wakeToggleLabel = document.getElementById("wakeToggleLabel");
  const ttsToggleBtn = document.getElementById("ttsToggleBtn");
  const ttsToggleLabel = document.getElementById("ttsToggleLabel");
  const briefingBtn = document.getElementById("briefingBtn");

  // Drawer refs
  const drawer = document.getElementById("hudDrawer");
  const drawerBackdrop = document.getElementById("drawerBackdrop");
  const closeDrawerBtn = document.getElementById("closeDrawerBtn");
  const drawerTasksBtn = document.getElementById("drawerTasksBtn");
  const drawerSettingsBtn = document.getElementById("drawerSettingsBtn");
  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabPanels = document.querySelectorAll(".tab-panel");

  // Settings refs
  const geminiKeyInput = document.getElementById("geminiKeyInput");
  const geminiBadge = document.getElementById("geminiBadge");
  const voiceSelect = document.getElementById("voiceSelect");
  const sttLangSelect = document.getElementById("sttLangSelect");
  const cityInput = document.getElementById("cityInput");
  const stocksInput = document.getElementById("stocksInput");
  const ytKeyInput = document.getElementById("ytKeyInput");
  const ytBadge = document.getElementById("ytBadge");
  const ytChannelInput = document.getElementById("ytChannelInput");
  const googleBadge = document.getElementById("googleBadge");
  const googleConnectBtn = document.getElementById("googleConnectBtn");
  const saveSettingsBtn = document.getElementById("saveSettingsBtn");
  const resetChatBtn = document.getElementById("resetChatBtn");
  const installPwaBtn = document.getElementById("installPwaBtn");
  const settingsFeedback = document.getElementById("settingsFeedback");

  // Tasks & Memory refs
  const addTaskForm = document.getElementById("addTaskForm");
  const newTaskInput = document.getElementById("newTaskInput");
  const tasksList = document.getElementById("tasksList");
  const tasksRawEditor = document.getElementById("tasksRawEditor");
  const saveTasksRawBtn = document.getElementById("saveTasksRawBtn");

  const memNameInput = document.getElementById("memNameInput");
  const memCityInput = document.getElementById("memCityInput");
  const memLikesInput = document.getElementById("memLikesInput");
  const saveProfileBtn = document.getElementById("saveProfileBtn");
  const addMemoryForm = document.getElementById("addMemoryForm");
  const newMemoryInput = document.getElementById("newMemoryInput");
  const memoryFactsList = document.getElementById("memoryFactsList");

  let appState = "idle"; // idle | listening | thinking | speaking
  let ttsMuted = false;
  let wakeWordEnabled = false;
  let wakeRecognition = null;
  let activeRecognition = null;
  let mediaRecorder = null;
  let audioChunks = [];
  let awaitingCommandAfterWake = false;
  let currentAudio = null;
  let audioCtx = null;
  let analyser = null;
  let freqData = null;
  let synthSpeakPulse = 0;
  let deferredInstallPrompt = null;
  let sttLang = localStorage.getItem("ultron_stt_lang") || "en-IN";
  sttLangSelect.value = sttLang;

  const WAKE_REGEX = /\b(?:hey|hi|ok|okay|hello|yo|arey|sun)?\s*(?:ultron|altron|electron|ultorn|अल्ट्रॉन)\b/i;

  // -------------------------------------------------------------------------
  // HUD State & Real-Time Orb Audio Visualizer
  // -------------------------------------------------------------------------
  function setState(next, captionOverride) {
    appState = next;
    body.dataset.state = next;

    const labels = {
      idle: "ULTRON // ONLINE",
      listening: "ULTRON // LISTENING",
      thinking: "ULTRON // PROCESSING",
      speaking: "ULTRON // SPEAKING",
    };
    const captions = {
      idle: wakeWordEnabled
        ? 'WAKE WORD ACTIVE // SAY "HEY ULTRON"'
        : 'SYSTEM READY // TAP MIC OR SAY "HEY ULTRON"',
      listening: "LISTENING... BOLIYE BOSS",
      thinking: "THINKING WITH GEMINI 2.5 FLASH...",
      speaking: "TRANSMITTING AUDIO RESPONSE...",
    };
    statusLabel.textContent = labels[next] || "ULTRON // ONLINE";
    stateCaption.textContent = captionOverride || captions[next] || "";
  }

  let animPhase = 0;
  function drawOrbVisualizer() {
    animPhase += 0.03;
    const w = orbCanvas.width;
    const h = orbCanvas.height;
    const cx = w / 2;
    const cy = h / 2;
    orbCtx.clearRect(0, 0, w, h);

    let level = 0;
    if (appState === "speaking") {
      if (analyser && freqData) {
        analyser.getByteFrequencyData(freqData);
        let sum = 0;
        for (let i = 0; i < freqData.length; i++) sum += freqData[i];
        level = Math.min(1, sum / (freqData.length * 140));
      } else {
        // Fallback organic pulse for browser speechSynthesis
        synthSpeakPulse = 0.35 + 0.35 * Math.abs(Math.sin(animPhase * 3.1)) + 0.18 * Math.sin(animPhase * 6.7);
        level = synthSpeakPulse;
      }
      const scale = 1 + level * 0.24;
      orbCore.style.transform = `scale(${scale.toFixed(3)})`;
    } else if (appState === "listening") {
      level = 0.22 + 0.14 * Math.sin(animPhase * 4.5);
      orbCore.style.transform = "";
    } else {
      orbCore.style.transform = "";
      level = 0.06 + 0.04 * Math.sin(animPhase * 1.4);
    }

    // Radial glowing waveform bars
    const bars = 64;
    const baseR = 96;
    const color = appState === "listening" ? "52, 245, 197" : "0, 229, 255";
    orbCtx.lineWidth = 2.4;
    orbCtx.lineCap = "round";

    for (let i = 0; i < bars; i++) {
      const angle = (i / bars) * Math.PI * 2 + animPhase * (appState === "thinking" ? 0.9 : 0.2);
      let amp = 0;
      if (appState === "speaking" && analyser && freqData) {
        const bin = Math.floor((i / bars) * (freqData.length * 0.65));
        amp = (freqData[bin] / 255) * 34 + 4;
      } else if (appState === "speaking") {
        amp = (Math.abs(Math.sin(angle * 4 + animPhase * 6)) * 22 + 6) * (0.6 + level * 0.6);
      } else if (appState === "listening") {
        amp = Math.abs(Math.sin(angle * 3 - animPhase * 5)) * 18 + 5;
      } else if (appState === "thinking") {
        amp = (Math.sin(angle * 2 + animPhase * 8) * 0.5 + 0.5) * 14 + 3;
      } else {
        amp = Math.sin(angle * 6 + animPhase * 2) * 3 + 4;
      }

      const x1 = cx + Math.cos(angle) * baseR;
      const y1 = cy + Math.sin(angle) * baseR;
      const x2 = cx + Math.cos(angle) * (baseR + amp);
      const y2 = cy + Math.sin(angle) * (baseR + amp);
      const alpha = Math.min(0.95, 0.2 + amp / 36);
      orbCtx.strokeStyle = `rgba(${color}, ${alpha.toFixed(2)})`;
      orbCtx.beginPath();
      orbCtx.moveTo(x1, y1);
      orbCtx.lineTo(x2, y2);
      orbCtx.stroke();
    }

    requestAnimationFrame(drawOrbVisualizer);
  }
  requestAnimationFrame(drawOrbVisualizer);

  // -------------------------------------------------------------------------
  // Transcript Helpers
  // -------------------------------------------------------------------------
  function addMessage(role, text, { toolsUsed = [], actions = [] } = {}) {
    const wrap = document.createElement("div");
    wrap.className = `msg ${role}`;

    const label = document.createElement("div");
    label.className = "msg-role";
    label.textContent = role === "user" ? "BOSS" : "ULTRON";
    wrap.appendChild(label);

    const bodyEl = document.createElement("div");
    bodyEl.textContent = text;
    wrap.appendChild(bodyEl);

    if (toolsUsed && toolsUsed.length) {
      const tags = document.createElement("div");
      tags.className = "tool-tags";
      toolsUsed.forEach((t) => {
        const tag = document.createElement("span");
        tag.className = "tool-tag";
        const name = typeof t === "string" ? t : t.tool;
        tag.textContent = `⚡ ${name}`;
        tags.appendChild(tag);
      });
      wrap.appendChild(tags);
    }

    if (actions && actions.length) {
      actions.forEach((a) => {
        if (a.type === "whatsapp" && a.url) {
          const link = document.createElement("a");
          link.className = "action-card";
          link.href = a.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = `↗ ${a.label || "Open WhatsApp"}`;
          wrap.appendChild(link);
        }
      });
    }

    transcriptList.appendChild(wrap);
    transcriptPanel.scrollTop = transcriptPanel.scrollHeight;
  }

  // -------------------------------------------------------------------------
  // Audio Playback: Gemini TTS -> Web Audio AnalyserNode -> Orb Pulse!
  // Fallback to browser SpeechSynthesis if Gemini TTS is unavailable.
  // -------------------------------------------------------------------------
  function stopSpeaking() {
    if (currentAudio) {
      try {
        currentAudio.pause();
        currentAudio.src = "";
      } catch (_) {}
      currentAudio = null;
    }
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (appState === "speaking") setState("idle");
  }

  function browserSpeakFallback(text) {
    return new Promise((resolve) => {
      if (!("speechSynthesis" in window)) {
        resolve();
        return;
      }
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = sttLang || "en-IN";
      utter.rate = 1.04;
      utter.onstart = () => setState("speaking");
      utter.onend = () => resolve();
      utter.onerror = () => resolve();
      window.speechSynthesis.speak(utter);
    });
  }

  async function speakText(text) {
    if (ttsMuted || !text) return;
    stopSpeaking();
    setState("speaking");

    try {
      const res = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, voice_name: voiceSelect.value || "Kore" }),
      });

      if (!res.ok) {
        await browserSpeakFallback(text);
        return;
      }

      const blob = await res.blob();
      const audioUrl = URL.createObjectURL(blob);
      const audio = new Audio(audioUrl);
      audio.crossOrigin = "anonymous";
      currentAudio = audio;

      // Connect Web Audio API analyser to drive real-time orb pulse
      try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (AudioCtx) {
          if (!audioCtx) audioCtx = new AudioCtx();
          if (audioCtx.state === "suspended") await audioCtx.resume();
          const source = audioCtx.createMediaElementSource(audio);
          analyser = audioCtx.createAnalyser();
          analyser.fftSize = 128;
          freqData = new Uint8Array(analyser.frequencyBinCount);
          source.connect(analyser);
          analyser.connect(audioCtx.destination);
        }
      } catch (_) {
        analyser = null;
      }

      await new Promise((resolve) => {
        audio.onended = () => {
          URL.revokeObjectURL(audioUrl);
          resolve();
        };
        audio.onerror = () => {
          URL.revokeObjectURL(audioUrl);
          resolve();
        };
        audio.play().catch(async () => {
          await browserSpeakFallback(text);
          resolve();
        });
      });
    } catch (_) {
      await browserSpeakFallback(text);
    } finally {
      currentAudio = null;
      if (appState === "speaking") setState("idle");
      if (wakeWordEnabled) ensureWakeListenerRunning();
    }
  }

  // -------------------------------------------------------------------------
  // Send Message to ULTRON Brain
  // -------------------------------------------------------------------------
  async function sendMessage(text) {
    const clean = (text || "").trim();
    if (!clean) return;
    stopSpeaking();
    addMessage("user", clean);
    setState("thinking");

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: clean }),
      });
      const rawText = await res.text();
      let data = {};
      try { data = JSON.parse(rawText); } catch (_) { data = { detail: rawText || `HTTP ${res.status}` }; }
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);

      addMessage("ultron", data.reply, {
        toolsUsed: data.tools_used || [],
        actions: data.actions || [],
      });

      if (data.memory_saved) loadMemory();
      if ((data.tools_used || []).some((t) => (t.tool || t) === "add_task")) loadTasks();
      refreshHealth();

      await speakText(data.reply);

      // If this was just "Hey Ultron", automatically start listening for command
      if (data.wake_reply) {
        startPushToTalk();
      }
    } catch (err) {
      const msg = `Oops boss, error aa gaya: ${err.message}`;
      addMessage("ultron", msg);
      setState("idle");
    }
  }

  async function runMorningBriefing() {
    stopSpeaking();
    addMessage("user", "Morning briefing do");
    setState("thinking", "GENERATING MORNING BRIEFING...");
    try {
      const res = await fetch("/api/briefing");
      const rawText = await res.text();
      let data = {};
      try { data = JSON.parse(rawText); } catch (_) { data = { detail: rawText || `HTTP ${res.status}` }; }
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      addMessage("ultron", data.summary, { toolsUsed: ["morning_briefing"] });
      await speakText(data.summary);
    } catch (err) {
      addMessage("ultron", `Briefing error boss: ${err.message}`);
      setState("idle");
    }
  }

  // -------------------------------------------------------------------------
  // Speech-to-Text: Push/Tap-to-talk (Web Speech API + Gemini STT fallback)
  // -------------------------------------------------------------------------
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;

  function pauseWakeListener() {
    if (wakeRecognition) {
      try { wakeRecognition.abort(); } catch (_) {}
      wakeRecognition = null;
    }
  }

  function startPushToTalk() {
    stopSpeaking();
    pauseWakeListener();

    // Stop if already recording
    if (activeRecognition) {
      try { activeRecognition.stop(); } catch (_) {}
      return;
    }
    if (mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
      return;
    }

    if (SpeechRec) {
      const rec = new SpeechRec();
      activeRecognition = rec;
      rec.lang = sttLang;
      rec.interimResults = true;
      rec.maxAlternatives = 1;

      let finalTranscript = "";
      rec.onstart = () => {
        micBtn.classList.add("recording");
        setState("listening");
      };
      rec.onresult = (event) => {
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const chunk = event.results[i][0].transcript;
          if (event.results[i].isFinal) finalTranscript += chunk + " ";
          else interim += chunk;
        }
        stateCaption.textContent = (finalTranscript + interim).trim() || "LISTENING... BOLIYE BOSS";
      };
      rec.onerror = (e) => {
        micBtn.classList.remove("recording");
        activeRecognition = null;
        if (e.error !== "aborted" && e.error !== "no-speech") {
          stateCaption.textContent = `MIC ERROR: ${e.error.toUpperCase()}`;
        }
        setState("idle");
        if (wakeWordEnabled) ensureWakeListenerRunning();
      };
      rec.onend = () => {
        micBtn.classList.remove("recording");
        activeRecognition = null;
        const text = finalTranscript.trim();
        if (text) {
          sendMessage(text);
        } else {
          setState("idle");
          if (wakeWordEnabled) ensureWakeListenerRunning();
        }
      };
      rec.start();
      return;
    }

    // Fallback: MediaRecorder -> /api/stt (Gemini audio transcription)
    if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      navigator.mediaDevices.getUserMedia({ audio: true }).then((stream) => {
        audioChunks = [];
        mediaRecorder = new MediaRecorder(stream);
        mediaRecorder.ondataavailable = (e) => {
          if (e.data.size > 0) audioChunks.push(e.data);
        };
        mediaRecorder.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          micBtn.classList.remove("recording");
          const blob = new Blob(audioChunks, { type: mediaRecorder.mimeType || "audio/webm" });
          setState("thinking", "TRANSCRIBING VOICE...");
          const form = new FormData();
          form.append("audio", blob, "voice.webm");
          try {
            const res = await fetch("/api/stt", { method: "POST", body: form });
            const data = await res.json();
            if (data.ok && data.text) sendMessage(data.text);
            else {
              addMessage("ultron", data.detail || "Voice clear nahi thi boss, phir bolo!");
              setState("idle");
            }
          } catch (err) {
            addMessage("ultron", `STT error: ${err.message}`);
            setState("idle");
          }
        };
        mediaRecorder.start();
        micBtn.classList.add("recording");
        setState("listening", "RECORDING... TAP MIC TO SEND");
      }).catch(() => {
        addMessage("ultron", "Boss, microphone permission allow karo ya type kar do.");
        setState("idle");
      });
    } else {
      addMessage("ultron", "Is browser me voice input supported nahi hai boss. Type karke baat karo!");
    }
  }

  // -------------------------------------------------------------------------
  // Wake Word: Always listening for "Hey Ultron" (toggle on/off)
  // -------------------------------------------------------------------------
  function ensureWakeListenerRunning() {
    if (!wakeWordEnabled || activeRecognition || appState === "speaking" || appState === "thinking") return;
    if (!SpeechRec) {
      addMessage("ultron", "Wake word Chrome/Edge/Android browser me best chalta hai boss.");
      wakeWordEnabled = false;
      updateWakeUi();
      return;
    }
    if (wakeRecognition) return;

    const rec = new SpeechRec();
    wakeRecognition = rec;
    rec.lang = sttLang;
    rec.continuous = true;
    rec.interimResults = true;

    rec.onresult = (event) => {
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcript = event.results[i][0].transcript.trim();
        if (!transcript) continue;

        if (!awaitingCommandAfterWake && WAKE_REGEX.test(transcript)) {
          const remainder = transcript.replace(WAKE_REGEX, "").trim();
          pauseWakeListener();
          if (remainder.length > 3 && event.results[i].isFinal) {
            // User said "Hey Ultron <command>" in one breath
            sendMessage(remainder);
          } else {
            // Exact wake word reply: "Haan boss, boliye?"
            const wakeReply = "Haan boss, boliye?";
            addMessage("user", "Hey Ultron");
            addMessage("ultron", wakeReply);
            speakText(wakeReply).then(() => {
              startPushToTalk();
            });
          }
          return;
        }
      }
    };

    rec.onerror = () => {};
    rec.onend = () => {
      wakeRecognition = null;
      if (wakeWordEnabled && appState === "idle" && !activeRecognition) {
        setTimeout(ensureWakeListenerRunning, 350);
      }
    };

    try {
      rec.start();
    } catch (_) {
      wakeRecognition = null;
    }
  }

  function updateWakeUi() {
    wakeToggleBtn.setAttribute("aria-pressed", String(wakeWordEnabled));
    wakeToggleLabel.textContent = wakeWordEnabled ? "WAKE WORD // ON" : "WAKE WORD // OFF";
    if (appState === "idle") setState("idle");
  }

  wakeToggleBtn.addEventListener("click", () => {
    wakeWordEnabled = !wakeWordEnabled;
    updateWakeUi();
    if (wakeWordEnabled) {
      ensureWakeListenerRunning();
    } else {
      pauseWakeListener();
    }
  });

  ttsToggleBtn.addEventListener("click", () => {
    ttsMuted = !ttsMuted;
    ttsToggleBtn.setAttribute("aria-pressed", String(ttsMuted));
    ttsToggleLabel.textContent = ttsMuted ? "AUDIO // OFF" : "AUDIO // ON";
    if (ttsMuted) stopSpeaking();
  });

  // -------------------------------------------------------------------------
  // Event Bindings
  // -------------------------------------------------------------------------
  micBtn.addEventListener("click", startPushToTalk);
  orbWrapper.addEventListener("click", startPushToTalk);
  orbWrapper.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      startPushToTalk();
    }
  });

  chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = textInput.value.trim();
    if (!val) return;
    textInput.value = "";
    sendMessage(val);
  });

  briefingBtn.addEventListener("click", runMorningBriefing);

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const prompt = chip.dataset.prompt;
      if (prompt === "Morning briefing do") runMorningBriefing();
      else sendMessage(prompt);
    });
  });

  // -------------------------------------------------------------------------
  // Drawer (Settings / Tasks / Memory)
  // -------------------------------------------------------------------------
  function openDrawer(tab = "settings") {
    drawer.hidden = false;
    drawerBackdrop.hidden = false;
    switchTab(tab);
    if (tab === "settings") loadSettings();
    if (tab === "tasks") loadTasks();
    if (tab === "memory") loadMemory();
  }

  function closeDrawer() {
    drawer.hidden = true;
    drawerBackdrop.hidden = true;
  }

  function switchTab(tab) {
    tabBtns.forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    tabPanels.forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
  }

  drawerSettingsBtn.addEventListener("click", () => openDrawer("settings"));
  drawerTasksBtn.addEventListener("click", () => openDrawer("tasks"));
  closeDrawerBtn.addEventListener("click", closeDrawer);
  drawerBackdrop.addEventListener("click", closeDrawer);

  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      switchTab(tab);
      if (tab === "settings") loadSettings();
      if (tab === "tasks") loadTasks();
      if (tab === "memory") loadMemory();
    });
  });

  // -------------------------------------------------------------------------
  // API Loaders: Health, Settings, Tasks, Memory
  // -------------------------------------------------------------------------
  async function refreshHealth() {
    try {
      const res = await fetch("/api/health");
      const h = await res.json();
      subTelemetry.textContent = `VOICE: ${(h.voice_name || "Kore").toUpperCase()} · TASKS: ${h.pending_tasks} · MEM: ${h.memory_count}`;
    } catch (_) {}
  }

  async function loadSettings() {
    try {
      const res = await fetch("/api/settings");
      const s = await res.json();
      geminiBadge.textContent = s.gemini_configured ? `SET ${s.gemini_key_hint}` : "MISSING";
      geminiBadge.className = `badge ${s.gemini_configured ? "ok" : "warn"}`;
      voiceSelect.value = s.voice_name || "Kore";
      cityInput.value = s.default_city || "Mumbai";
      stocksInput.value = (s.default_stocks || []).join(",");
      ytBadge.textContent = s.youtube_configured ? "SET" : "OPTIONAL";
      ytBadge.className = `badge ${s.youtube_configured ? "ok" : ""}`;
      ytChannelInput.value = s.youtube_channel_id || "";
      googleBadge.textContent = s.google_token_exists ? "CONNECTED" : "OFFLINE";
      googleBadge.className = `badge ${s.google_token_exists ? "ok" : "warn"}`;
    } catch (_) {}
  }

  saveSettingsBtn.addEventListener("click", async () => {
    sttLang = sttLangSelect.value;
    localStorage.setItem("ultron_stt_lang", sttLang);

    const payload = {
      VOICE_NAME: voiceSelect.value,
      DEFAULT_CITY: cityInput.value.trim(),
      DEFAULT_STOCKS: stocksInput.value.trim(),
      YOUTUBE_CHANNEL_ID: ytChannelInput.value.trim(),
    };
    if (geminiKeyInput.value.trim()) payload.GEMINI_API_KEY = geminiKeyInput.value.trim();
    if (ytKeyInput.value.trim()) payload.YOUTUBE_API_KEY = ytKeyInput.value.trim();

    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error("Save failed");
      geminiKeyInput.value = "";
      ytKeyInput.value = "";
      settingsFeedback.textContent = "Saved to .env, boss!";
      loadSettings();
      refreshHealth();
      setTimeout(() => (settingsFeedback.textContent = ""), 3000);
    } catch (err) {
      settingsFeedback.textContent = `Error: ${err.message}`;
    }
  });

  googleConnectBtn.addEventListener("click", async () => {
    try {
      const res = await fetch("/api/auth/google/start");
      const data = await res.json();
      if (data.ok && data.auth_url) {
        window.open(data.auth_url, "_blank", "noopener");
      } else {
        settingsFeedback.textContent = data.error || "credentials.json missing.";
      }
    } catch (err) {
      settingsFeedback.textContent = err.message;
    }
  });

  resetChatBtn.addEventListener("click", async () => {
    await fetch("/api/chat/reset", { method: "POST" });
    transcriptList.innerHTML = "";
    addMessage("ultron", "Fresh slate, boss! Kya order hai?");
    closeDrawer();
  });

  async function loadTasks() {
    try {
      const res = await fetch("/api/tasks");
      const data = await res.json();
      tasksRawEditor.value = data.raw || "";
      tasksList.innerHTML = "";
      (data.items || []).forEach((item) => {
        const row = document.createElement("div");
        row.className = `task-item${item.done ? " done" : ""}`;
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = !!item.done;
        cb.addEventListener("change", async () => {
          await fetch(`/api/tasks/${item.id}/toggle`, { method: "POST" });
          loadTasks();
          refreshHealth();
        });
        const span = document.createElement("span");
        span.textContent = item.text;
        const sec = document.createElement("em");
        sec.className = "task-section-tag";
        sec.textContent = item.section || "";
        row.appendChild(cb);
        row.appendChild(span);
        row.appendChild(sec);
        tasksList.appendChild(row);
      });
    } catch (_) {}
  }

  addTaskForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const val = newTaskInput.value.trim();
    if (!val) return;
    newTaskInput.value = "";
    await fetch("/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: val }),
    });
    loadTasks();
    refreshHealth();
  });

  saveTasksRawBtn.addEventListener("click", async () => {
    await fetch("/api/tasks/raw", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw: tasksRawEditor.value }),
    });
    loadTasks();
    refreshHealth();
  });

  async function loadMemory() {
    try {
      const res = await fetch("/api/memory");
      const mem = await res.json();
      const prof = mem.profile || {};
      memNameInput.value = prof.name || "";
      memCityInput.value = prof.city || "";
      memLikesInput.value = (prof.likes || []).join(", ");

      memoryFactsList.innerHTML = "";
      const facts = [...(mem.facts || [])].reverse();
      if (!facts.length) {
        memoryFactsList.innerHTML = '<div class="hint">Abhi koi memory saved nahi hai. Bolo: "Yaad rakhna..."</div>';
        return;
      }
      facts.forEach((f) => {
        const row = document.createElement("div");
        row.className = "mem-item";
        const content = document.createElement("div");
        content.className = "mem-text";
        const cat = document.createElement("span");
        cat.className = "mem-cat";
        cat.textContent = f.category || "note";
        const txt = document.createElement("div");
        txt.textContent = f.text;
        content.appendChild(cat);
        content.appendChild(txt);

        const del = document.createElement("button");
        del.className = "del-btn";
        del.title = "Delete memory";
        del.textContent = "×";
        del.addEventListener("click", async () => {
          await fetch(`/api/memory/${f.id}`, { method: "DELETE" });
          loadMemory();
          refreshHealth();
        });
        row.appendChild(content);
        row.appendChild(del);
        memoryFactsList.appendChild(row);
      });
    } catch (_) {}
  }

  saveProfileBtn.addEventListener("click", async () => {
    const likes = memLikesInput.value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    await fetch("/api/memory/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: memNameInput.value.trim(),
        city: memCityInput.value.trim(),
        likes,
      }),
    });
    loadMemory();
  });

  addMemoryForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const val = newMemoryInput.value.trim();
    if (!val) return;
    newMemoryInput.value = "";
    await fetch("/api/memory", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: val }),
    });
    loadMemory();
    refreshHealth();
  });

  // -------------------------------------------------------------------------
  // PWA Registration & Install Prompt
  // -------------------------------------------------------------------------
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    installPwaBtn.hidden = false;
  });

  installPwaBtn.addEventListener("click", async () => {
    if (!deferredInstallPrompt) return;
    deferredInstallPrompt.prompt();
    await deferredInstallPrompt.userChoice;
    deferredInstallPrompt = null;
    installPwaBtn.hidden = true;
  });

  // -------------------------------------------------------------------------
  // Startup Greeting
  // -------------------------------------------------------------------------
  (async function init() {
    await Promise.all([refreshHealth(), loadSettings()]);
    addMessage(
      "ultron",
      "ULTRON online hai, boss! Mic dabao ya 'Hey Ultron' toggle on karke bolo. Main Hinglish mein ready hoon — tasks, emails, calendar, stocks, WhatsApp, sab sambhaal lunga."
    );
  })();
})();

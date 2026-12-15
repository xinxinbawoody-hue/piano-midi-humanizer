(() => {
  const NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

  const state = {
    presets: [],
    selectedPreset: "pop_ballad",
    filename: "",
    originalMidiBase64: "",
    humanizedMidiBase64: "",
    summary: null,
    stats: null,
    notes: [],
    aiAnalysis: null,
    seed: 42,
    debounceTimer: null,
    hoveredNote: null,
    // WebAudio playback state
    audioCtx: null,
    masterGain: null,
    reverbNode: null,
    isPlaying: false,
    playMode: "humanized", // "humanized" | "original"
    playStartCtxTime: 0,
    playCursorSec: 0,
    scheduledIndex: 0,
    schedulerId: null,
    rafId: null,
    activeVoices: [],
  };

  const els = {
    dropZone: document.getElementById("dropZone"),
    fileInput: document.getElementById("fileInput"),
    fileMeta: document.getElementById("fileMeta"),
    metaFilename: document.getElementById("metaFilename"),
    metaPills: document.getElementById("metaPills"),
    presetList: document.getElementById("presetList"),
    btnLoadSample: document.getElementById("btnLoadSample"),
    btnDownload: document.getElementById("btnDownload"),
    btnApply: document.getElementById("btnApply"),
    btnRandomSeed: document.getElementById("btnRandomSeed"),
    chkAutoApply: document.getElementById("chkAutoApply"),
    btnPlayHumanized: document.getElementById("btnPlayHumanized"),
    btnPlayOriginal: document.getElementById("btnPlayOriginal"),
    btnStop: document.getElementById("btnStop"),
    playTime: document.getElementById("playTime"),
    totalTime: document.getElementById("totalTime"),
    pianoCanvas: document.getElementById("pianoCanvas"),
    canvasWrap: document.getElementById("canvasWrap"),
    canvasEmpty: document.getElementById("canvasEmpty"),
    hoverInfo: document.getElementById("hoverInfo"),
    statsGrid: document.getElementById("statsGrid"),
    analysisBadge: document.getElementById("analysisBadge"),
    analysisComment: document.getElementById("analysisComment"),
    sectionList: document.getElementById("sectionList"),
    statusBanner: document.getElementById("statusBanner"),
    // Sliders
    rngBaseVel: document.getElementById("rngBaseVel"),
    rngMelodyBoost: document.getElementById("rngMelodyBoost"),
    rngInnerAtten: document.getElementById("rngInnerAtten"),
    rngPhraseDepth: document.getElementById("rngPhraseDepth"),
    rngGroove: document.getElementById("rngGroove"),
    rngJitter: document.getElementById("rngJitter"),
    rngOrigBlend: document.getElementById("rngOrigBlend"),
    valBaseVel: document.getElementById("valBaseVel"),
    valMelodyBoost: document.getElementById("valMelodyBoost"),
    valInnerAtten: document.getElementById("valInnerAtten"),
    valPhraseDepth: document.getElementById("valPhraseDepth"),
    valGroove: document.getElementById("valGroove"),
    valJitter: document.getElementById("valJitter"),
    valOrigBlend: document.getElementById("valOrigBlend"),
    // AI fields
    aiBaseUrl: document.getElementById("aiBaseUrl"),
    aiModel: document.getElementById("aiModel"),
    aiApiKey: document.getElementById("aiApiKey"),
    aiMoodPrompt: document.getElementById("aiMoodPrompt"),
    btnRunAi: document.getElementById("btnRunAi"),
  };

  function pitchToName(pitch) {
    const octave = Math.floor(pitch / 12) - 1;
    return `${NOTE_NAMES[pitch % 12]}${octave}`;
  }

  function formatSec(sec) {
    const s = Math.max(0, Math.floor(sec));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  }

  function showBanner(msg, type = "info") {
    if (!msg) {
      els.statusBanner.classList.add("hidden");
      return;
    }
    els.statusBanner.textContent = msg;
    els.statusBanner.className = `status-banner ${type}`;
  }

  function arrayBufferToBase64(buffer) {
    const bytes = new Uint8Array(buffer);
    let binary = "";
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    return btoa(binary);
  }

  function base64ToBlob(b64, mime = "audio/midi") {
    const binary = atob(b64);
    const len = binary.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    return new Blob([bytes], { type: mime });
  }

  function updateSliderLabels() {
    els.valBaseVel.textContent = els.rngBaseVel.value;
    els.valMelodyBoost.textContent = `+${els.rngMelodyBoost.value}`;
    els.valInnerAtten.textContent = els.rngInnerAtten.value;
    els.valPhraseDepth.textContent = els.rngPhraseDepth.value;
    els.valGroove.textContent = els.rngGroove.value;
    els.valJitter.textContent = els.rngJitter.value;
    els.valOrigBlend.textContent = `${els.rngOrigBlend.value}%`;
  }

  function applyPresetToSliders(preset) {
    els.rngBaseVel.value = preset.base_velocity;
    els.rngMelodyBoost.value = preset.melody_boost;
    els.rngInnerAtten.value = preset.inner_attenuation;
    els.rngPhraseDepth.value = preset.phrase_depth;
    els.rngGroove.value = preset.groove_strength;
    els.rngJitter.value = preset.human_jitter;
    els.rngOrigBlend.value = Math.round(preset.original_blend * 100);
    updateSliderLabels();
  }

  function renderPresets() {
    els.presetList.innerHTML = "";
    state.presets.forEach((p) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `preset-item ${p.id === state.selectedPreset ? "active" : ""}`;
      btn.innerHTML = `
        <div class="preset-head">
          <span class="preset-name">${p.name}</span>
          <span class="preset-sub">${p.subtitle}</span>
        </div>
        <div class="preset-desc">${p.description}</div>
      `;
      btn.addEventListener("click", () => {
        state.selectedPreset = p.id;
        applyPresetToSliders(p);
        renderPresets();
        if (state.originalMidiBase64) {
          runHumanize({ useAi: false });
        }
      });
      els.presetList.appendChild(btn);
    });
  }

  function gatherOptions(sections = null) {
    const opts = {
      preset_id: state.selectedPreset,
      base_velocity: Number(els.rngBaseVel.value),
      melody_boost: Number(els.rngMelodyBoost.value),
      inner_attenuation: Number(els.rngInnerAtten.value),
      phrase_depth: Number(els.rngPhraseDepth.value),
      groove_strength: Number(els.rngGroove.value),
      human_jitter: Number(els.rngJitter.value),
      original_blend: Number(els.rngOrigBlend.value) / 100,
      seed: state.seed,
    };
    if (sections && sections.length) {
      opts.sections = sections;
    }
    return opts;
  }

  function applyServerResult(data, preserveSections = false) {
    state.filename = data.filename || state.filename || "piano.mid";
    state.humanizedMidiBase64 = data.humanized_midi_base64;
    state.summary = data.summary;
    state.stats = data.stats;
    state.notes = data.notes || [];
    if (!preserveSections && data.ai_analysis) {
      state.aiAnalysis = data.ai_analysis;
    }

    els.fileMeta.classList.remove("hidden");
    els.metaFilename.textContent = state.filename;
    els.metaPills.innerHTML = `
      <span class="pill">${data.summary.bpm} BPM</span>
      <span class="pill">${data.summary.time_signature} 拍</span>
      <span class="pill">${data.summary.total_bars} 小节</span>
      <span class="pill">${data.summary.note_count} 个音符</span>
      <span class="pill">${formatSec(data.summary.duration_sec)}</span>
    `;

    els.btnDownload.disabled = false;
    els.btnPlayHumanized.disabled = false;
    els.btnPlayOriginal.disabled = false;
    els.btnStop.disabled = false;
    els.totalTime.textContent = formatSec(data.summary.duration_sec);

    els.canvasEmpty.classList.add("hidden");
    els.canvasWrap.classList.remove("hidden");

    renderStats(data.stats);
    renderAnalysis(state.aiAnalysis);
    drawCanvas();

    if (data.ai_analysis && data.ai_analysis.warning) {
      showBanner(data.ai_analysis.warning, "info");
    } else {
      showBanner("");
    }
  }

  function renderStats(s) {
    if (!s) return;
    els.statsGrid.innerHTML = `
      <div class="stat-box"><span class="stat-k">原版力度范围</span><strong class="stat-v">${s.original_min} ~ ${s.original_max} (均值 ${s.original_avg})</strong></div>
      <div class="stat-box"><span class="stat-k">拟人化范围</span><strong class="stat-v" style="color: var(--accent)">${s.humanized_min} ~ ${s.humanized_max} (均值 ${s.humanized_avg})</strong></div>
      <div class="stat-box"><span class="stat-k">主旋律均值 (${s.melody_count}音)</span><strong class="stat-v" style="color: var(--accent)">${s.melody_avg}</strong></div>
      <div class="stat-box"><span class="stat-k">伴奏内声部均值 (${s.inner_count}音)</span><strong class="stat-v" style="color: var(--blue)">${s.inner_avg}</strong></div>
      <div class="stat-box"><span class="stat-k">低音根音均值 (${s.bass_count}音)</span><strong class="stat-v" style="color: var(--green)">${s.bass_avg}</strong></div>
      <div class="stat-box"><span class="stat-k">动态丰富度 (标准差)</span><strong class="stat-v">${s.original_std} → ${s.humanized_std}</strong></div>
    `;
  }

  function renderAnalysis(analysis) {
    if (!analysis) return;
    els.analysisBadge.textContent = analysis.mode === "llm" ? "🤖 AI 乐句导演" : "✨ 本地智能分段";
    els.analysisComment.textContent = analysis.overall_comment || "";
    els.sectionList.innerHTML = "";
    (analysis.sections || []).forEach((sec) => {
      const row = document.createElement("div");
      row.className = "section-row";
      const sign = sec.energy_offset > 0 ? `+${sec.energy_offset}` : `${sec.energy_offset}`;
      row.innerHTML = `
        <span class="section-bars">第 ${sec.start_bar + 1}-${sec.end_bar + 1} 小节</span>
        <div class="section-main">
          <div><strong>${sec.label}</strong> (${sec.dynamic_curve})</div>
          <div class="section-note">${sec.notes || ""}</div>
        </div>
        <span class="section-offset">${sign}</span>
      `;
      els.sectionList.appendChild(row);
    });
  }

  async function runHumanize({ useAi = false, keepExistingSections = false } = {}) {
    if (!state.originalMidiBase64) return;
    try {
      if (useAi) {
        els.btnRunAi.disabled = true;
        els.btnRunAi.textContent = "⏳ AI 正在分析乐句...";
      }
      const existingSections = keepExistingSections && state.aiAnalysis ? state.aiAnalysis.sections : null;
      const resp = await fetch("/api/humanize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          filename: state.filename,
          midi_base64: state.originalMidiBase64,
          options: gatherOptions(existingSections),
          use_ai: useAi,
          ai_config: {
            base_url: els.aiBaseUrl.value,
            model: els.aiModel.value,
            api_key: els.aiApiKey.value,
            mood_prompt: els.aiMoodPrompt.value,
          },
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || "处理失败");
      }
      if (useAi && data.ai_analysis && data.ai_analysis.recommended_preset) {
        const rec = data.ai_analysis.recommended_preset;
        const found = state.presets.find((p) => p.id === rec);
        if (found) {
          state.selectedPreset = found.id;
          renderPresets();
        }
      }
      applyServerResult(data, keepExistingSections);
    } catch (err) {
      showBanner(`处理出错：${err.message}`, "error");
    } finally {
      els.btnRunAi.disabled = false;
      els.btnRunAi.textContent = "🧠 运行 AI 乐句分析并重排力度";
    }
  }

  function scheduleAutoHumanize() {
    if (!els.chkAutoApply.checked || !state.originalMidiBase64) return;
    clearTimeout(state.debounceTimer);
    state.debounceTimer = setTimeout(() => {
      runHumanize({ useAi: false, keepExistingSections: true });
    }, 220);
  }

  async function handleFile(file) {
    if (!file) return;
    stopPlayback();
    try {
      const buf = await file.arrayBuffer();
      state.filename = file.name;
      state.originalMidiBase64 = arrayBufferToBase64(buf);
      state.aiAnalysis = null;
      await runHumanize({ useAi: false, keepExistingSections: false });
    } catch (err) {
      showBanner(`读取文件失败：${err.message}`, "error");
    }
  }

  async function loadSample() {
    stopPlayback();
    try {
      els.btnLoadSample.disabled = true;
      const resp = await fetch("/api/sample");
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "示例加载失败");
      state.originalMidiBase64 = data.original_midi_base64;
      state.selectedPreset = "pop_ballad";
      const preset = state.presets.find((p) => p.id === "pop_ballad");
      if (preset) applyPresetToSliders(preset);
      renderPresets();
      applyServerResult(data, false);
      showBanner("已载入《流行抒情钢琴示例》（原版全音符机械固定力度 90）。建议先点「试听原版对比」，再切「试听拟人化版」！", "info");
    } catch (err) {
      showBanner(err.message, "error");
    } finally {
      els.btnLoadSample.disabled = false;
    }
  }

  // =========================================================
  // Canvas Piano Roll + Velocity Comparison Chart
  // =========================================================
  function getCanvasGeometry() {
    const wrapW = Math.max(760, els.canvasWrap.clientWidth || 860);
    const totalSec = Math.max(4, state.summary ? state.summary.duration_sec : 12);
    const width = Math.max(wrapW, Math.round(totalSec * 72));
    const height = 430;
    const rollTop = 24;
    const rollHeight = 232;
    const velTop = 278;
    const velHeight = 132;
    const padLeft = 42;
    const padRight = 24;
    const plotW = width - padLeft - padRight;
    return { width, height, rollTop, rollHeight, velTop, velHeight, padLeft, padRight, plotW, totalSec };
  }

  function roleColor(role, alpha = 1) {
    if (role === "melody") return `rgba(245, 176, 65, ${alpha})`;
    if (role === "bass") return `rgba(63, 185, 80, ${alpha})`;
    return `rgba(88, 166, 255, ${alpha})`;
  }

  function drawCanvas() {
    if (!state.notes.length || !state.summary) return;
    const canvas = els.pianoCanvas;
    const dpr = window.devicePixelRatio || 1;
    const g = getCanvasGeometry();

    canvas.width = g.width * dpr;
    canvas.height = g.height * dpr;
    canvas.style.width = `${g.width}px`;
    canvas.style.height = `${g.height}px`;

    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, g.width, g.height);

    const minPitch = Math.max(21, (state.summary.min_pitch || 48) - 3);
    const maxPitch = Math.min(108, (state.summary.max_pitch || 84) + 3);
    const pitchRange = Math.max(12, maxPitch - minPitch + 1);
    const noteH = Math.max(4.5, Math.min(11, g.rollHeight / pitchRange));

    // Background grid & bar lines
    ctx.fillStyle = "#0b0e14";
    ctx.fillRect(0, 0, g.width, g.height);

    // Subtle octave lines
    for (let p = minPitch; p <= maxPitch; p++) {
      if (p % 12 === 0) {
        const y = g.rollTop + g.rollHeight - ((p - minPitch + 0.5) / pitchRange) * g.rollHeight;
        ctx.strokeStyle = "rgba(255,255,255,0.06)";
        ctx.beginPath();
        ctx.moveTo(g.padLeft, y);
        ctx.lineTo(g.width - g.padRight, y);
        ctx.stroke();

        ctx.fillStyle = "#64748b";
        ctx.font = "10px sans-serif";
        ctx.fillText(pitchToName(p), 6, y + 3);
      }
    }

    // Bar markers derived from note bar_index / start_sec
    const bpm = state.summary.bpm || 120;
    const bpb = state.notes[0] ? state.notes[0].beats_per_bar : 4;
    const barSec = (60 / bpm) * bpb;
    const totalBars = Math.max(1, state.summary.total_bars || 8);

    ctx.font = "10.5px sans-serif";
    for (let bar = 0; bar <= totalBars; bar++) {
      const t = bar * barSec;
      if (t > g.totalSec + 0.1) break;
      const x = g.padLeft + (t / g.totalSec) * g.plotW;
      ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
      ctx.beginPath();
      ctx.moveTo(x, g.rollTop);
      ctx.lineTo(x, g.velTop + g.velHeight);
      ctx.stroke();
      if (bar < totalBars) {
        ctx.fillStyle = "#64748b";
        ctx.fillText(`${bar + 1}`, x + 4, 14);
      }
    }

    // Divider & Velocity guides (32, 64, 96, 127)
    ctx.strokeStyle = "rgba(255,255,255,0.08)";
    ctx.beginPath();
    ctx.moveTo(g.padLeft, g.velTop - 10);
    ctx.lineTo(g.width - g.padRight, g.velTop - 10);
    ctx.stroke();

    [32, 64, 96, 127].forEach((v) => {
      const y = g.velTop + g.velHeight - (v / 127) * g.velHeight;
      ctx.strokeStyle = "rgba(255,255,255,0.05)";
      ctx.beginPath();
      ctx.moveTo(g.padLeft, y);
      ctx.lineTo(g.width - g.padRight, y);
      ctx.stroke();
      ctx.fillStyle = "#64748b";
      ctx.fillText(String(v), 8, y + 3);
    });

    // Draw notes + velocity stems
    state.notes.forEach((n) => {
      const x = g.padLeft + (n.start_sec / g.totalSec) * g.plotW;
      const w = Math.max(3, ((n.end_sec - n.start_sec) / g.totalSec) * g.plotW);
      const y = g.rollTop + g.rollHeight - ((n.pitch - minPitch + 0.5) / pitchRange) * g.rollHeight - noteH / 2;

      const isHovered = state.hoveredNote && state.hoveredNote.index === n.index;
      const alpha = 0.35 + (n.new_velocity / 127) * 0.65;

      // Piano roll rectangle
      ctx.fillStyle = roleColor(n.role, Math.min(1, alpha));
      ctx.fillRect(x, y, w, noteH);
      if (isHovered) {
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1.5;
        ctx.strokeRect(x - 1, y - 1, w + 2, noteH + 2);
        ctx.lineWidth = 1;
      }

      // Original velocity ghost bar
      const origH = (n.original_velocity / 127) * g.velHeight;
      const origY = g.velTop + g.velHeight - origH;
      ctx.fillStyle = "rgba(148, 163, 184, 0.28)";
      ctx.fillRect(x - 1, origY, 3, origH);

      // Humanized velocity bar
      const newH = (n.new_velocity / 127) * g.velHeight;
      const newY = g.velTop + g.velHeight - newH;
      ctx.fillStyle = roleColor(n.role, isHovered ? 1 : 0.9);
      ctx.fillRect(x + 1, newY, 3.5, newH);
      ctx.beginPath();
      ctx.arc(x + 2.75, newY, isHovered ? 3.5 : 2.3, 0, Math.PI * 2);
      ctx.fill();
    });

    // Playback cursor
    if (state.isPlaying || state.playCursorSec > 0) {
      const px = g.padLeft + (state.playCursorSec / g.totalSec) * g.plotW;
      ctx.strokeStyle = "#f87171";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(px, 16);
      ctx.lineTo(px, g.velTop + g.velHeight);
      ctx.stroke();
      ctx.lineWidth = 1;
    }
  }

  // Hover inspection on Piano Roll
  els.pianoCanvas.addEventListener("mousemove", (e) => {
    if (!state.notes.length || !state.summary) return;
    const rect = els.pianoCanvas.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const g = getCanvasGeometry();
    const minPitch = Math.max(21, (state.summary.min_pitch || 48) - 3);
    const maxPitch = Math.min(108, (state.summary.max_pitch || 84) + 3);
    const pitchRange = Math.max(12, maxPitch - minPitch + 1);
    const noteH = Math.max(4.5, Math.min(11, g.rollHeight / pitchRange));

    let found = null;
    for (let i = state.notes.length - 1; i >= 0; i--) {
      const n = state.notes[i];
      const x = g.padLeft + (n.start_sec / g.totalSec) * g.plotW;
      const w = Math.max(6, ((n.end_sec - n.start_sec) / g.totalSec) * g.plotW);
      const y = g.rollTop + g.rollHeight - ((n.pitch - minPitch + 0.5) / pitchRange) * g.rollHeight - noteH / 2;
      if (mx >= x - 2 && mx <= x + w + 2 && my >= y - 4 && my <= y + noteH + 4) {
        found = n;
        break;
      }
      // Also match velocity stem area
      if (mx >= x - 3 && mx <= x + 6 && my >= g.velTop && my <= g.velTop + g.velHeight) {
        found = n;
        break;
      }
    }

    if (found !== state.hoveredNote) {
      state.hoveredNote = found;
      if (found) {
        const roleCn = found.role === "melody" ? "主旋律" : found.role === "bass" ? "低音" : "伴奏";
        const diff = found.new_velocity - found.original_velocity;
        const sign = diff >= 0 ? `+${diff}` : `${diff}`;
        els.hoverInfo.textContent = `音符 ${pitchToName(found.pitch)} (${roleCn}) | 第 ${found.bar_index + 1} 小节 | 原力度 ${found.original_velocity} → 新力度 ${found.new_velocity} (${sign})`;
      } else {
        els.hoverInfo.textContent = "将鼠标悬停在音符上可查看原力度与新力度";
      }
      drawCanvas();
    }
  });

  // =========================================================
  // Expressive Pop Piano WebAudio Synthesizer (Offline Ready)
  // =========================================================
  function ensureAudioContext() {
    if (!state.audioCtx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const ctx = new AudioCtx();
      const master = ctx.createGain();
      master.gain.value = 0.85;

      // Lightweight warm room reverb impulse
      const rate = ctx.sampleRate;
      const length = Math.floor(rate * 1.15);
      const impulse = ctx.createBuffer(2, length, rate);
      for (let ch = 0; ch < 2; ch++) {
        const data = impulse.getChannelData(ch);
        for (let i = 0; i < length; i++) {
          data[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / length, 2.8) * 0.35;
        }
      }
      const convolver = ctx.createConvolver();
      convolver.buffer = impulse;
      const wetGain = ctx.createGain();
      wetGain.gain.value = 0.24;
      const dryGain = ctx.createGain();
      dryGain.gain.value = 0.92;

      dryGain.connect(master);
      convolver.connect(wetGain);
      wetGain.connect(master);
      master.connect(ctx.destination);

      state.audioCtx = ctx;
      state.masterGain = { dry: dryGain, wet: convolver };
    }
    if (state.audioCtx.state === "suspended") {
      state.audioCtx.resume();
    }
  }

  function triggerPianoNote(note, when, velocity) {
    const ctx = state.audioCtx;
    const freq = 440 * Math.pow(2, (note.pitch - 69) / 12);
    const normVel = Math.max(0.05, Math.min(1, velocity / 127));
    const amp = Math.pow(normVel, 1.85) * 0.28;
    const dur = Math.max(0.14, Math.min(3.5, note.end_sec - note.start_sec + 0.35));

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    // Hammer brightness opens up dynamically with velocity
    const brightCutoff = Math.min(12500, freq * (1.8 + 8.5 * Math.pow(normVel, 1.4)));
    filter.frequency.setValueAtTime(brightCutoff, when);
    filter.frequency.exponentialRampToValueAtTime(Math.max(220, freq * 1.5), when + Math.min(1.6, dur));

    const env = ctx.createGain();
    env.gain.setValueAtTime(0.0001, when);
    env.gain.linearRampToValueAtTime(amp, when + 0.009);
    env.gain.exponentialRampToValueAtTime(Math.max(0.0002, amp * 0.42), when + 0.16);
    env.gain.exponentialRampToValueAtTime(0.0001, when + dur);

    // Warm piano harmonic pair
    const osc1 = ctx.createOscillator();
    osc1.type = "triangle";
    osc1.frequency.setValueAtTime(freq, when);

    const osc2 = ctx.createOscillator();
    osc2.type = "sine";
    osc2.frequency.setValueAtTime(freq * 2, when);
    const osc2Gain = ctx.createGain();
    osc2Gain.gain.value = 0.22 + normVel * 0.28;

    osc1.connect(filter);
    osc2.connect(osc2Gain);
    osc2Gain.connect(filter);
    filter.connect(env);
    env.connect(state.masterGain.dry);
    env.connect(state.masterGain.wet);

    osc1.start(when);
    osc2.start(when);
    osc1.stop(when + dur + 0.04);
    osc2.stop(when + dur + 0.04);

    state.activeVoices.push(osc1, osc2);
  }

  function updatePlayButtonStyles() {
    els.btnPlayHumanized.classList.toggle("active-ab", state.isPlaying && state.playMode === "humanized");
    els.btnPlayOriginal.classList.toggle("active-ab", state.isPlaying && state.playMode === "original");
  }

  function stopPlayback() {
    state.isPlaying = false;
    clearInterval(state.schedulerId);
    cancelAnimationFrame(state.rafId);
    state.schedulerId = null;
    state.rafId = null;
    state.activeVoices.forEach((osc) => {
      try {
        osc.stop();
      } catch (_) {}
    });
    state.activeVoices = [];
    state.playCursorSec = 0;
    state.scheduledIndex = 0;
    els.playTime.textContent = "00:00";
    updatePlayButtonStyles();
    drawCanvas();
  }

  function startPlayback(mode) {
    if (!state.notes.length || !state.summary) return;
    ensureAudioContext();

    // Allow hot A/B switching while already playing!
    if (state.isPlaying) {
      state.playMode = mode;
      updatePlayButtonStyles();
      showBanner(
        mode === "humanized" ? "正在实时切换至：✨ 拟人化力度" : "正在实时切换至：🤖 原版力度对比",
        "info"
      );
      return;
    }

    state.playMode = mode;
    state.isPlaying = true;
    state.scheduledIndex = 0;
    state.playCursorSec = 0;
    state.playStartCtxTime = state.audioCtx.currentTime + 0.06;
    updatePlayButtonStyles();

    const lookaheadSec = 0.18;
    state.schedulerId = setInterval(() => {
      if (!state.isPlaying) return;
      const nowOffset = state.audioCtx.currentTime - state.playStartCtxTime;
      while (state.scheduledIndex < state.notes.length) {
        const n = state.notes[state.scheduledIndex];
        if (n.start_sec > nowOffset + lookaheadSec) break;
        if (n.start_sec >= nowOffset - 0.05) {
          const vel = state.playMode === "humanized" ? n.new_velocity : n.original_velocity;
          triggerPianoNote(n, state.playStartCtxTime + n.start_sec, vel);
        }
        state.scheduledIndex++;
      }
      if (nowOffset >= state.summary.duration_sec + 0.4) {
        stopPlayback();
      }
    }, 35);

    const tick = () => {
      if (!state.isPlaying) return;
      state.playCursorSec = Math.max(0, state.audioCtx.currentTime - state.playStartCtxTime);
      els.playTime.textContent = formatSec(state.playCursorSec);
      drawCanvas();
      state.rafId = requestAnimationFrame(tick);
    };
    state.rafId = requestAnimationFrame(tick);
  }

  // =========================================================
  // Events & Initialization
  // =========================================================
  els.fileInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (file) handleFile(file);
  });

  els.dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    els.dropZone.classList.add("drag-over");
  });
  els.dropZone.addEventListener("dragleave", () => {
    els.dropZone.classList.remove("drag-over");
  });
  els.dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    els.dropZone.classList.remove("drag-over");
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  });

  [
    els.rngBaseVel,
    els.rngMelodyBoost,
    els.rngInnerAtten,
    els.rngPhraseDepth,
    els.rngGroove,
    els.rngJitter,
    els.rngOrigBlend,
  ].forEach((input) => {
    input.addEventListener("input", () => {
      updateSliderLabels();
      scheduleAutoHumanize();
    });
  });

  els.btnApply.addEventListener("click", () => runHumanize({ useAi: false, keepExistingSections: true }));
  els.btnRandomSeed.addEventListener("click", () => {
    state.seed = Math.floor(Math.random() * 100000);
    runHumanize({ useAi: false, keepExistingSections: true });
  });
  els.btnLoadSample.addEventListener("click", loadSample);
  els.btnRunAi.addEventListener("click", () => runHumanize({ useAi: true, keepExistingSections: false }));

  els.btnPlayHumanized.addEventListener("click", () => startPlayback("humanized"));
  els.btnPlayOriginal.addEventListener("click", () => startPlayback("original"));
  els.btnStop.addEventListener("click", stopPlayback);

  els.btnDownload.addEventListener("click", () => {
    if (!state.humanizedMidiBase64) return;
    const blob = base64ToBlob(state.humanizedMidiBase64);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const baseName = (state.filename || "piano.mid").replace(/\.(mid|midi)$/i, "");
    a.href = url;
    a.download = `${baseName}_humanized.mid`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  });

  document.querySelectorAll(".chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = btn.dataset.provider;
      if (p === "deepseek") {
        els.aiBaseUrl.value = "https://api.deepseek.com/v1";
        els.aiModel.value = "deepseek-chat";
      } else if (p === "openai") {
        els.aiBaseUrl.value = "https://api.openai.com/v1";
        els.aiModel.value = "gpt-4o-mini";
      } else if (p === "ollama") {
        els.aiBaseUrl.value = "http://127.0.0.1:11434/v1";
        els.aiModel.value = "qwen2.5:7b";
      }
    });
  });

  window.addEventListener("resize", () => {
    if (state.notes.length) drawCanvas();
  });

  async function init() {
    updateSliderLabels();
    try {
      const resp = await fetch("/api/presets");
      const data = await resp.json();
      state.presets = data.presets || [];
      const first = state.presets.find((p) => p.id === state.selectedPreset) || state.presets[0];
      if (first) {
        state.selectedPreset = first.id;
        applyPresetToSliders(first);
      }
      renderPresets();
    } catch (err) {
      showBanner(`初始化预设失败：${err.message}`, "error");
    }
  }

  init();
})();

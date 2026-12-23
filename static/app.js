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
    originalPedals: [],
    humanizedPedals: [],
    pedalInfo: null,
    aiAnalysis: null,
    seed: 42,
    debounceTimer: null,
    editSyncTimer: null,
    hoveredNote: null,
    selectedNote: null,
    velocityView: "compare", // "compare" | "humanized" | "original"
    undoStack: [],
    drag: null,
    suppressNextClick: false,
    // Audio engine state ("sf2" | "synth")
    audioEngine: "synth",
    sf2Available: false,
    sf2Path: "",
    sf2Info: null,
    sf2Buffers: { humanized: null, original: null },
    sf2RenderPromises: { humanized: null, original: null },
    // WebAudio playback state
    audioCtx: null,
    masterGain: null,
    isPlaying: false,
    playMode: "humanized", // "humanized" | "original"
    playStartCtxTime: 0,
    playOffsetSec: 0,
    playCursorSec: 0,
    isScrubbing: false,
    manualScrollCooldownUntil: 0,
    isProgrammaticScroll: false,
    pxPerSec: 72,
    scheduledIndex: 0,
    schedulerId: null,
    rafId: null,
    activeVoices: [],
    activeBufferSource: null,
    // Single-note preview: the note now sounding, and rendered notes by sound font, pitch and velocity
    previewVoice: null,
    previewToken: 0,
    previewBuffers: new Map(),
  };

  const els = {
    dropZone: document.getElementById("dropZone"),
    fileInput: document.getElementById("fileInput"),
    fileMeta: document.getElementById("fileMeta"),
    metaFilename: document.getElementById("metaFilename"),
    metaPills: document.getElementById("metaPills"),
    presetList: document.getElementById("presetList"),
    presetActiveDesc: document.getElementById("presetActiveDesc"),
    btnThemeToggle: document.getElementById("btnThemeToggle"),
    selTextureMode: document.getElementById("selTextureMode"),
    textureBadge: document.getElementById("textureBadge"),
    textureStatusText: document.getElementById("textureStatusText"),
    selPedalMode: document.getElementById("selPedalMode"),
    pedalBadge: document.getElementById("pedalBadge"),
    pedalStatusText: document.getElementById("pedalStatusText"),
    btnEngineSf2: document.getElementById("btnEngineSf2"),
    btnEngineSynth: document.getElementById("btnEngineSynth"),
    sf2Panel: document.getElementById("sf2Panel"),
    sf2Badge: document.getElementById("sf2Badge"),
    sf2PathInput: document.getElementById("sf2PathInput"),
    btnLoadSf2: document.getElementById("btnLoadSf2"),
    sf2StatusText: document.getElementById("sf2StatusText"),
    btnLoadSample: document.getElementById("btnLoadSample"),
    btnDownload: document.getElementById("btnDownload"),
    btnApply: document.getElementById("btnApply"),
    btnRandomSeed: document.getElementById("btnRandomSeed"),
    chkAutoApply: document.getElementById("chkAutoApply"),
    btnPlayHumanized: document.getElementById("btnPlayHumanized"),
    btnPlayOriginal: document.getElementById("btnPlayOriginal"),
    btnPause: document.getElementById("btnPause"),
    btnStop: document.getElementById("btnStop"),
    seekBar: document.getElementById("seekBar"),
    playTime: document.getElementById("playTime"),
    totalTime: document.getElementById("totalTime"),
    pianoCanvas: document.getElementById("pianoCanvas"),
    canvasStage: document.getElementById("canvasStage"),
    canvasWrap: document.getElementById("canvasWrap"),
    canvasSpacer: document.getElementById("canvasSpacer"),
    canvasEmpty: document.getElementById("canvasEmpty"),
    btnEmptyUpload: document.getElementById("btnEmptyUpload"),
    btnEmptyLoadSample: document.getElementById("btnEmptyLoadSample"),
    velLayerBtns: document.querySelectorAll(".vel-layer-btn"),
    selReverbType: document.getElementById("selReverbType"),
    rngReverbMix: document.getElementById("rngReverbMix"),
    valReverbMix: document.getElementById("valReverbMix"),
    chkFollowPlayhead: document.getElementById("chkFollowPlayhead"),
    zoomBadge: document.getElementById("zoomBadge"),
    btnZoomOut: document.getElementById("btnZoomOut"),
    btnZoomIn: document.getElementById("btnZoomIn"),
    btnZoomFit: document.getElementById("btnZoomFit"),
    btnResetZoom: document.getElementById("btnResetZoom"),
    hoverInfo: document.getElementById("hoverInfo"),
    noteInspector: document.getElementById("noteInspector"),
    inspectorEmpty: document.getElementById("inspectorEmpty"),
    inspectorControls: document.getElementById("inspectorControls"),
    inspNoteTitle: document.getElementById("inspNoteTitle"),
    rngInspVel: document.getElementById("rngInspVel"),
    inpNoteVel: document.getElementById("inpNoteVel"),
    inpNoteStart: document.getElementById("inpNoteStart"),
    inpNoteDur: document.getElementById("inpNoteDur"),
    btnPreviewSingleNote: document.getElementById("btnPreviewSingleNote"),
    btnDeleteNote: document.getElementById("btnDeleteNote"),
    btnUndoEdit: document.getElementById("btnUndoEdit"),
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
    rngExpressiveness: document.getElementById("rngExpressiveness"),
    rngGroove: document.getElementById("rngGroove"),
    rngJitter: document.getElementById("rngJitter"),
    rngOrigBlend: document.getElementById("rngOrigBlend"),
    rngFigureDepth: document.getElementById("rngFigureDepth"),
    valFigureDepth: document.getElementById("valFigureDepth"),
    rngSectionContrast: document.getElementById("rngSectionContrast"),
    valSectionContrast: document.getElementById("valSectionContrast"),
    valBaseVel: document.getElementById("valBaseVel"),
    valMelodyBoost: document.getElementById("valMelodyBoost"),
    valInnerAtten: document.getElementById("valInnerAtten"),
    valPhraseDepth: document.getElementById("valPhraseDepth"),
    valExpressiveness: document.getElementById("valExpressiveness"),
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

  function clearRenderCache() {
    state.sf2Buffers = { humanized: null, original: null };
    state.sf2RenderPromises = { humanized: null, original: null };
  }

  function updateEngineTabs() {
    els.btnEngineSf2.classList.toggle("active", state.audioEngine === "sf2");
    els.btnEngineSynth.classList.toggle("active", state.audioEngine === "synth");
  }

  function updateSliderLabels() {
    els.valBaseVel.textContent = els.rngBaseVel.value;
    els.valMelodyBoost.textContent = `+${els.rngMelodyBoost.value}`;
    els.valInnerAtten.textContent = els.rngInnerAtten.value;
    els.valPhraseDepth.textContent = els.rngPhraseDepth.value;
    if (els.valExpressiveness && els.rngExpressiveness) {
      els.valExpressiveness.textContent = `${Number(els.rngExpressiveness.value).toFixed(2)}x`;
    }
    els.valGroove.textContent = els.rngGroove.value;
    els.valJitter.textContent = els.rngJitter.value;
    els.valFigureDepth.textContent = Number(els.rngFigureDepth.value).toFixed(1);
    els.valSectionContrast.textContent = `${Number(els.rngSectionContrast.value).toFixed(2)}x`;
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
        <span class="preset-name">${p.name}</span>
        <span class="preset-sub">${p.subtitle}</span>
      `;
      btn.addEventListener("click", () => {
        state.selectedPreset = p.id;
        applyPresetToSliders(p);
        renderPresets();
        if (state.originalMidiBase64) {
          runHumanize({ useAi: false, keepExistingSections: true });
        }
      });
      els.presetList.appendChild(btn);
    });
    const activePreset = state.presets.find((p) => p.id === state.selectedPreset);
    if (els.presetActiveDesc && activePreset) {
      els.presetActiveDesc.textContent = activePreset.description;
    }
  }

  function gatherOptions(sections = null) {
    const opts = {
      preset_id: state.selectedPreset,
      texture_mode: els.selTextureMode.value,
      pedal_mode: els.selPedalMode.value,
      base_velocity: Number(els.rngBaseVel.value),
      melody_boost: Number(els.rngMelodyBoost.value),
      inner_attenuation: Number(els.rngInnerAtten.value),
      phrase_depth: Number(els.rngPhraseDepth.value),
      expressiveness: Number(els.rngExpressiveness ? els.rngExpressiveness.value : 1.0),
      figure_depth: Number(els.rngFigureDepth.value),
      section_contrast: Number(els.rngSectionContrast.value),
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
    stopPlayback();
    clearRenderCache();

    state.filename = data.filename || state.filename || "piano.mid";
    state.humanizedMidiBase64 = data.humanized_midi_base64;
    state.summary = data.summary;
    state.stats = data.stats;
    state.notes = data.notes || [];
    state.selectedNote = null;
    state.undoStack = [];
    state.originalPedals = data.original_pedals || [];
    state.pedalInfo = data.pedal_info || null;
    state.humanizedPedals = state.pedalInfo ? state.pedalInfo.segments || [] : [];

    if (!preserveSections && data.ai_analysis) {
      state.aiAnalysis = data.ai_analysis;
    }

    els.fileMeta.classList.remove("hidden");
    els.metaFilename.textContent = state.filename;
    const pedalCount = state.humanizedPedals.length;
    els.metaPills.innerHTML = `
      <span class="pill">${data.summary.bpm} BPM</span>
      <span class="pill">${data.summary.time_signature} 拍</span>
      <span class="pill">${data.summary.total_bars} 小节</span>
      <span class="pill">${data.summary.note_count} 个音符</span>
      <span class="pill">踏板 ${pedalCount} 段</span>
      <span class="pill">${formatSec(data.summary.duration_sec)}</span>
    `;

    if (state.pedalInfo) {
      els.pedalStatusText.textContent = state.pedalInfo.description;
      els.pedalBadge.textContent =
        state.pedalInfo.applied_mode === "generated"
          ? `自动生成 ${pedalCount} 段`
          : state.pedalInfo.applied_mode === "kept_existing"
            ? `保留原踏板 ${pedalCount} 段`
            : "无踏板";
    }

    els.btnDownload.disabled = false;
    els.btnPlayHumanized.disabled = false;
    els.btnPlayOriginal.disabled = false;
    els.btnPause.disabled = false;
    els.btnStop.disabled = false;
    els.seekBar.disabled = false;
    els.seekBar.max = String(Math.max(1, data.summary.duration_sec));
    els.seekBar.value = "0";
    els.totalTime.textContent = formatSec(data.summary.duration_sec);

    if (data.stats) {
      const eff = data.stats.effective_texture || "solo";
      const req = data.stats.texture_mode || "auto";
      const selectedMode = els.selTextureMode.value;
      const engineVer = Number(data.stats.engine_version || 1);
      if (engineVer < 4 || (selectedMode === "balanced" && req !== "balanced")) {
        els.textureBadge.textContent = "需重启后台生效";
        els.textureBadge.style.color = "var(--amber, #d97706)";
        els.textureStatusText.textContent =
          "⚠️ 检测到你电脑后台运行着旧版引擎窗口！请先关掉黑色命令行窗口，再重新双击桌面快捷方式「流行钢琴 MIDI 拟人化」重启服务，最新算法才会生效。";
        showBanner(
          "⚠️ 检测到后台服务未重启（当前仍是旧版算法）：请关闭黑色命令行窗口后，再双击桌面「流行钢琴 MIDI 拟人化」重启并刷新页面！",
          "error"
        );
      } else if (eff === "balanced") {
        els.textureBadge.textContent = "均衡自然模式";
        els.textureBadge.style.color = "var(--green)";
        els.textureStatusText.textContent =
          "当前按「均衡自然」处理：已完全关闭主旋律加权与高音倾斜，所有声部统一按乐句起伏、段落强弱与节拍律动自然演奏。";
      } else if (eff === "accomp") {
        els.textureBadge.textContent = req === "auto" ? "自动识别：纯伴奏" : "纯伴奏模式";
        els.textureBadge.style.color = "var(--blue)";
        els.textureStatusText.textContent =
          "当前按「纯伴奏织体」处理：已关闭主旋律突出，内声部仅极轻柔化，整体平稳柔和、不抢人声或主奏。";
      } else {
        els.textureBadge.textContent = req === "auto" ? "自动识别：钢琴独奏" : "钢琴独奏模式";
        els.textureBadge.style.color = "var(--accent)";
        els.textureStatusText.textContent =
          "当前按「钢琴独奏」处理：已自动识别高音主旋律线并适度突出歌唱感，低音稳重、内声部柔化。";
      }
    }

    els.canvasEmpty.classList.add("hidden");
    els.canvasStage.classList.remove("hidden");
    els.noteInspector.classList.remove("hidden");

    refreshInspectorUi();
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
    const topLabel = s.effective_texture === "accomp" ? "和弦顶音均值" : "主旋律均值";
    els.statsGrid.innerHTML = `
      <div class="stat-box"><span class="stat-k">原版力度范围</span><strong class="stat-v">${s.original_min} ~ ${s.original_max} (均值 ${s.original_avg})</strong></div>
      <div class="stat-box"><span class="stat-k">拟人化范围</span><strong class="stat-v" style="color: var(--accent)">${s.humanized_min} ~ ${s.humanized_max} (均值 ${s.humanized_avg})</strong></div>
      <div class="stat-box"><span class="stat-k">${topLabel} (${s.melody_count}音)</span><strong class="stat-v" style="color: var(--accent)">${s.melody_avg}</strong></div>
      <div class="stat-box"><span class="stat-k">伴奏内声部均值 (${s.inner_count}音)</span><strong class="stat-v" style="color: var(--blue)">${s.inner_avg}</strong></div>
      <div class="stat-box"><span class="stat-k">低音根音均值 (${s.bass_count}音)</span><strong class="stat-v" style="color: var(--green)">${s.bass_avg}</strong></div>
      <div class="stat-box"><span class="stat-k">动态丰富度 (标准差)</span><strong class="stat-v">${s.original_std} → ${s.humanized_std}</strong></div>
    `;
  }

  const LEVEL_NAMES = { pp: "很轻", p: "轻", mf: "中", f: "重", ff: "很重" };
  const CURVE_NAMES = {
    arch: "自然起伏",
    steady: "平稳",
    crescendo: "渐强",
    decrescendo: "渐弱",
    climax: "高潮保持",
  };

  function sectionStorageKey() {
    return `section-levels:${state.filename}`;
  }

  function saveSectionChoices() {
    const choices = {};
    state.aiAnalysis.sections.forEach((sec) => {
      choices[`${sec.start_bar}-${sec.end_bar}`] = { level: sec.level, curve: sec.dynamic_curve };
    });
    try {
      localStorage.setItem(sectionStorageKey(), JSON.stringify(choices));
    } catch (_) {}
  }

  // Bring back the choices made for this file last time. Returns true if any applied.
  function restoreSectionChoices() {
    let choices = null;
    try {
      choices = JSON.parse(localStorage.getItem(sectionStorageKey()) || "null");
    } catch (_) {}
    if (!choices || !state.aiAnalysis) return false;
    let applied = false;
    state.aiAnalysis.sections.forEach((sec) => {
      const saved = choices[`${sec.start_bar}-${sec.end_bar}`];
      if (!saved) return;
      sec.level = saved.level;
      sec.dynamic_curve = saved.curve;
      applied = true;
    });
    return applied;
  }

  function buildSectionSelect(options, value, title, onChange) {
    const select = document.createElement("select");
    select.className = "select-input";
    select.title = title;
    options.forEach(([key, text]) => select.add(new Option(text, key, false, key === value)));
    select.addEventListener("change", () => {
      onChange(select.value);
      saveSectionChoices();
      runHumanize({ useAi: false, keepExistingSections: true });
    });
    return select;
  }

  function renderAnalysis(analysis) {
    if (!analysis) return;
    els.analysisBadge.textContent = analysis.mode === "llm" ? "🤖 AI 乐句导演" : "✨ 本地智能分段";
    els.analysisComment.textContent = analysis.overall_comment || "";
    els.sectionList.innerHTML = "";
    (analysis.sections || []).forEach((sec) => {
      const row = document.createElement("div");
      row.className = "section-row";
      const target = ((state.stats && state.stats.section_levels) || []).find(
        (item) => item.start_bar === sec.start_bar && item.end_bar === sec.end_bar
      );
      row.innerHTML = `
        <span class="section-bars">第 ${sec.start_bar + 1}-${sec.end_bar + 1} 小节</span>
        <div class="section-main">
          <strong></strong>
          <div class="section-note"></div>
        </div>
        <div class="section-controls"></div>
      `;
      row.querySelector("strong").textContent = sec.label;
      row.querySelector(".section-note").textContent = target
        ? `力度目标 ${Math.round(target.start)} → ${Math.round(target.end)}`
        : sec.notes || "";
      const autoName = target && target.chosen === "auto" ? `自动（${LEVEL_NAMES[target.level]}）` : "自动";
      row.querySelector(".section-controls").append(
        buildSectionSelect(
          [["auto", autoName], ...Object.entries(LEVEL_NAMES)],
          sec.level || "auto",
          "这一段弹多重",
          (value) => {
            sec.level = value;
          }
        ),
        buildSectionSelect(
          Object.entries(CURVE_NAMES),
          sec.dynamic_curve,
          "这一段的走向",
          (value) => {
            sec.dynamic_curve = value;
          }
        )
      );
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
      if (restoreSectionChoices()) {
        await runHumanize({ useAi: false, keepExistingSections: true });
      }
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
      els.selPedalMode.value = "smart";
      const preset = state.presets.find((p) => p.id === "pop_ballad");
      if (preset) applyPresetToSliders(preset);
      renderPresets();
      applyServerResult(data, false);
      showBanner(
        "已载入《流行抒情钢琴示例》（原版全音符机械力度 90 且无踏板）。先点「试听原版对比」，再点「试听拟人化版」感受力度+自动踏板差异！",
        "info"
      );
    } catch (err) {
      showBanner(err.message, "error");
    } finally {
      els.btnLoadSample.disabled = false;
    }
  }

  // =========================================================
  // Canvas Piano Roll + Sustain Pedal Lane + Velocity Chart
  // =========================================================
  function getCanvasGeometry() {
    const viewW = Math.max(320, els.canvasStage.clientWidth || 860);
    const totalSec = Math.max(4, state.summary ? state.summary.duration_sec : 12);
    const width = Math.max(viewW, Math.round(totalSec * state.pxPerSec));
    const height = 460;
    const rollTop = 24;
    const rollHeight = 224;
    const pedalTop = 258;
    const pedalHeight = 22;
    const velTop = 294;
    const velHeight = 144;
    const padLeft = 44;
    const padRight = 24;
    const plotW = width - padLeft - padRight;
    return {
      width,
      viewW,
      height,
      rollTop,
      rollHeight,
      pedalTop,
      pedalHeight,
      velTop,
      velHeight,
      padLeft,
      padRight,
      plotW,
      totalSec,
    };
  }

  function getWorldPointer(e) {
    const rect = els.pianoCanvas.getBoundingClientRect();
    const scrollX = els.canvasWrap ? els.canvasWrap.scrollLeft : 0;
    return {
      mx: e.clientX - rect.left + scrollX,
      my: e.clientY - rect.top,
      viewMx: e.clientX - rect.left,
    };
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

    // Update virtual scrollbar width while keeping actual <canvas> strictly bounded to viewport width!
    els.canvasSpacer.style.width = `${g.width}px`;
    const scrollX = els.canvasWrap ? els.canvasWrap.scrollLeft : 0;
    const viewW = g.viewW;

    const targetPixelW = Math.round(viewW * dpr);
    const targetPixelH = Math.round(g.height * dpr);
    if (canvas.width !== targetPixelW || canvas.height !== targetPixelH) {
      canvas.width = targetPixelW;
      canvas.height = targetPixelH;
    }
    canvas.style.height = `${g.height}px`;

    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, viewW, g.height);

    const minPitch = Math.max(21, (state.summary.min_pitch || 48) - 3);
    const maxPitch = Math.min(108, (state.summary.max_pitch || 84) + 3);
    const pitchRange = Math.max(12, maxPitch - minPitch + 1);
    const noteH = Math.max(4.5, Math.min(11, g.rollHeight / pitchRange));

    // Background
    ctx.fillStyle = "#0b0e14";
    ctx.fillRect(0, 0, viewW, g.height);

    // Horizontal octave grid lines
    for (let p = minPitch; p <= maxPitch; p++) {
      if (p % 12 === 0) {
        const y = g.rollTop + g.rollHeight - ((p - minPitch + 0.5) / pitchRange) * g.rollHeight;
        ctx.strokeStyle = "rgba(255,255,255,0.06)";
        ctx.beginPath();
        ctx.moveTo(g.padLeft, y);
        ctx.lineTo(viewW, y);
        ctx.stroke();
      }
    }

    // Bar markers (cull outside viewport)
    const bpm = state.summary.bpm || 120;
    const bpb = state.notes[0] ? state.notes[0].beats_per_bar : 4;
    const barSec = (60 / bpm) * bpb;
    const totalBars = Math.max(1, state.summary.total_bars || 8);

    ctx.font = "10.5px sans-serif";
    for (let bar = 0; bar <= totalBars; bar++) {
      const t = bar * barSec;
      if (t > g.totalSec + 0.1) break;
      const sx = g.padLeft + (t / g.totalSec) * g.plotW - scrollX;
      if (sx < g.padLeft - 20 || sx > viewW + 20) continue;
      ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
      ctx.beginPath();
      ctx.moveTo(sx, g.rollTop);
      ctx.lineTo(sx, g.velTop + g.velHeight);
      ctx.stroke();
      if (bar < totalBars) {
        ctx.fillStyle = "#64748b";
        ctx.fillText(`${bar + 1}`, sx + 4, 14);
      }
    }

    // Pedal lane background
    ctx.fillStyle = "rgba(168, 85, 247, 0.06)";
    ctx.fillRect(g.padLeft, g.pedalTop, viewW - g.padLeft, g.pedalHeight);

    // Draw visible Sustain Pedal segments
    const activePedals =
      state.isPlaying && state.playMode === "original" ? state.originalPedals : state.humanizedPedals;
    activePedals.forEach((seg) => {
      const sx = g.padLeft + (seg.start_sec / g.totalSec) * g.plotW - scrollX;
      const pw = Math.max(3, ((seg.end_sec - seg.start_sec) / g.totalSec) * g.plotW);
      if (sx + pw < g.padLeft - 4 || sx > viewW + 4) return;
      ctx.fillStyle = "rgba(168, 85, 247, 0.42)";
      ctx.fillRect(sx, g.pedalTop + 4, pw, g.pedalHeight - 8);
      ctx.strokeStyle = "rgba(192, 132, 252, 0.85)";
      ctx.strokeRect(sx, g.pedalTop + 4, pw, g.pedalHeight - 8);
    });

    // Velocity guides
    ctx.strokeStyle = "rgba(255,255,255,0.08)";
    ctx.beginPath();
    ctx.moveTo(g.padLeft, g.velTop - 7);
    ctx.lineTo(viewW, g.velTop - 7);
    ctx.stroke();

    [32, 64, 96, 127].forEach((v) => {
      const y = g.velTop + g.velHeight - (v / 127) * g.velHeight;
      ctx.strokeStyle = "rgba(255,255,255,0.05)";
      ctx.beginPath();
      ctx.moveTo(g.padLeft, y);
      ctx.lineTo(viewW, y);
      ctx.stroke();
    });

    // Notes in Piano Roll (viewport culled)
    state.notes.forEach((n) => {
      const sx = g.padLeft + (n.start_sec / g.totalSec) * g.plotW - scrollX;
      const w = Math.max(3, ((n.end_sec - n.start_sec) / g.totalSec) * g.plotW);
      if (sx + w < g.padLeft - 12 || sx > viewW + 12) return;

      const y =
        g.rollTop +
        g.rollHeight -
        ((n.pitch - minPitch + 0.5) / pitchRange) * g.rollHeight -
        noteH / 2;

      const isHovered = state.hoveredNote === n;
      const isSelected = state.selectedNote === n;
      const velForNote = state.velocityView === "original" ? n.original_velocity : n.new_velocity;
      const alpha = 0.35 + (velForNote / 127) * 0.65;

      ctx.fillStyle = roleColor(n.role, Math.min(1, alpha));
      ctx.fillRect(sx, y, w, noteH);
      if (isSelected) {
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 2;
        ctx.strokeRect(sx - 1, y - 1, w + 2, noteH + 2);
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(sx + w - 3, y, 3, noteH);
        ctx.lineWidth = 1;
      } else if (isHovered) {
        ctx.strokeStyle = "rgba(255,255,255,0.75)";
        ctx.lineWidth = 1.5;
        ctx.strokeRect(sx - 1, y - 1, w + 2, noteH + 2);
        ctx.lineWidth = 1;
      }
    });

    // Fan simultaneous chord velocity stems slightly horizontally (viewport culled)
    const velView = state.velocityView || "compare";
    const stemLayouts = computeStemLayouts(g);
    const drawStem = (item) => {
      const n = item.note;
      const sx = item.stemX - scrollX;
      if (sx < g.padLeft - 12 || sx > viewW + 12) return;

      const isHovered = state.hoveredNote === n;
      const isSelected = state.selectedNote === n;

      const origH = (n.original_velocity / 127) * g.velHeight;
      const origY = g.velTop + g.velHeight - origH;
      const newH = (n.new_velocity / 127) * g.velHeight;
      const newY = g.velTop + g.velHeight - newH;

      if (velView === "original") {
        ctx.fillStyle = isSelected || isHovered ? "rgba(248, 250, 252, 0.96)" : "rgba(203, 213, 225, 0.78)";
        ctx.fillRect(sx - 1.4, origY, 2.8, origH);
        ctx.beginPath();
        ctx.arc(sx, origY, isSelected ? 4.3 : isHovered ? 3.8 : 2.8, 0, Math.PI * 2);
        ctx.fillStyle = isSelected || isHovered ? "#ffffff" : "#e2e8f0";
        ctx.fill();
        if (isSelected) {
          ctx.strokeStyle = "#38bdf8";
          ctx.lineWidth = 1.8;
          ctx.stroke();
          ctx.lineWidth = 1;
        }
        return;
      }

      if (velView === "compare") {
        const ox = sx - 1.6;
        const nx = sx + 1.6;

        // Subtle delta bridge between original and humanized level
        if (Math.abs(n.new_velocity - n.original_velocity) >= 3) {
          const topY = Math.min(origY, newY);
          const diffH = Math.abs(origY - newY);
          ctx.fillStyle =
            n.new_velocity > n.original_velocity
              ? "rgba(245, 158, 11, 0.24)"
              : "rgba(56, 189, 248, 0.24)";
          ctx.fillRect(ox, topY, 3.2, diffH);
        }

        // Original stem (left offset, crisp slate-cyan + hollow ring)
        ctx.fillStyle =
          isSelected || isHovered ? "rgba(241, 245, 249, 0.94)" : "rgba(203, 213, 225, 0.66)";
        ctx.fillRect(ox - 0.9, origY, 1.8, origH);
        ctx.beginPath();
        ctx.arc(ox, origY, isSelected ? 3.4 : isHovered ? 3.0 : 2.2, 0, Math.PI * 2);
        ctx.fillStyle = "#0b0e14";
        ctx.fill();
        ctx.strokeStyle = isSelected || isHovered ? "#ffffff" : "rgba(226, 232, 240, 0.9)";
        ctx.lineWidth = 1.4;
        ctx.stroke();
        ctx.lineWidth = 1;

        // Humanized stem (right offset, solid role color + dot)
        ctx.fillStyle = roleColor(n.role, isSelected || isHovered ? 1 : 0.92);
        ctx.fillRect(nx - 1.2, newY, 2.4, newH);
        ctx.beginPath();
        ctx.arc(nx, newY, isSelected ? 4.2 : isHovered ? 3.7 : 2.7, 0, Math.PI * 2);
        ctx.fill();
        if (isSelected) {
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 1.6;
          ctx.stroke();
          ctx.lineWidth = 1;
        }
        return;
      }

      // "humanized" only view
      ctx.fillStyle = roleColor(n.role, isSelected || isHovered ? 1 : 0.88);
      ctx.fillRect(sx - 1.5, newY, 3, newH);
      ctx.beginPath();
      ctx.arc(sx, newY, isSelected ? 4.3 : isHovered ? 3.8 : 2.8, 0, Math.PI * 2);
      ctx.fill();
      if (isSelected) {
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1.6;
        ctx.stroke();
        ctx.lineWidth = 1;
      }
    };

    stemLayouts.forEach((item) => {
      if (item.note !== state.selectedNote) drawStem(item);
    });
    stemLayouts.forEach((item) => {
      if (item.note === state.selectedNote) drawStem(item);
    });

    // Playback cursor
    if (state.isPlaying || state.playCursorSec > 0) {
      const px = g.padLeft + (state.playCursorSec / g.totalSec) * g.plotW - scrollX;
      if (px >= g.padLeft - 2 && px <= viewW + 2) {
        ctx.strokeStyle = "#f87171";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(px, 16);
        ctx.lineTo(px, g.velTop + g.velHeight);
        ctx.stroke();
        ctx.lineWidth = 1;
      }
    }

    // Pinned left axis gutter so pitch/pedal/velocity labels stay visible at any scroll/zoom
    ctx.fillStyle = "#0b0e14";
    ctx.fillRect(0, 0, g.padLeft - 2, g.height);
    ctx.strokeStyle = "#242c3c";
    ctx.beginPath();
    ctx.moveTo(g.padLeft - 2, 0);
    ctx.lineTo(g.padLeft - 2, g.height);
    ctx.stroke();

    ctx.font = "10px sans-serif";
    for (let p = minPitch; p <= maxPitch; p++) {
      if (p % 12 === 0) {
        const y = g.rollTop + g.rollHeight - ((p - minPitch + 0.5) / pitchRange) * g.rollHeight;
        ctx.fillStyle = "#64748b";
        ctx.fillText(pitchToName(p), 6, y + 3);
      }
    }
    ctx.fillStyle = "#a855f7";
    ctx.fillText("踏板", 8, g.pedalTop + 14);
    [32, 64, 96, 127].forEach((v) => {
      const y = g.velTop + g.velHeight - (v / 127) * g.velHeight;
      ctx.fillStyle = "#64748b";
      ctx.fillText(String(v), 8, y + 3);
    });
    if (velView === "original") {
      ctx.fillStyle = "#e2e8f0";
      ctx.fillText("原版", 8, g.velTop + 10);
    } else if (velView === "humanized") {
      ctx.fillStyle = "#f59e0b";
      ctx.fillText("现版", 8, g.velTop + 10);
    }
  }

  function computeStemLayouts(g) {
    if (!state.notes.length) return [];
    const sorted = [...state.notes].sort((a, b) => a.start_sec - b.start_sec || a.pitch - b.pitch);
    const layouts = [];
    let i = 0;
    while (i < sorted.length) {
      let j = i + 1;
      while (j < sorted.length && sorted[j].start_sec - sorted[i].start_sec <= 0.025) {
        j++;
      }
      const groupCount = j - i;
      const spread = groupCount <= 4 ? 5.5 : 4.0;
      for (let k = i; k < j; k++) {
        const n = sorted[k];
        const baseX = g.padLeft + (n.start_sec / g.totalSec) * g.plotW;
        const offset = (k - i - (groupCount - 1) / 2) * spread;
        layouts.push({ note: n, stemX: baseX + offset });
      }
      i = j;
    }
    return layouts;
  }

  function getPitchMetrics(g) {
    const minPitch = Math.max(21, (state.summary?.min_pitch || 48) - 3);
    const maxPitch = Math.min(108, (state.summary?.max_pitch || 84) + 3);
    const pitchRange = Math.max(12, maxPitch - minPitch + 1);
    const noteH = Math.max(4.5, Math.min(11, g.rollHeight / pitchRange));
    return { minPitch, maxPitch, pitchRange, noteH };
  }

  function hitTestCanvas(mx, my) {
    const g = getCanvasGeometry();
    const m = getPitchMetrics(g);

    if (my >= g.velTop - 6 && my <= g.velTop + g.velHeight + 6) {
      const layouts = computeStemLayouts(g);
      let closest = null;
      let bestScore = 10;
      layouts.forEach((item) => {
        const d = Math.abs(mx - item.stemX);
        const effectiveDist = item.note === state.selectedNote ? d * 0.65 : d;
        if (d <= 9 && effectiveDist < bestScore) {
          bestScore = effectiveDist;
          closest = item.note;
        }
      });
      return { zone: "velocity", note: closest, g, m, layouts };
    }

    if (my >= g.rollTop && my <= g.rollTop + g.rollHeight) {
      for (let i = state.notes.length - 1; i >= 0; i--) {
        const n = state.notes[i];
        const x = g.padLeft + (n.start_sec / g.totalSec) * g.plotW;
        const w = Math.max(6, ((n.end_sec - n.start_sec) / g.totalSec) * g.plotW);
        const y =
          g.rollTop +
          g.rollHeight -
          ((n.pitch - m.minPitch + 0.5) / m.pitchRange) * g.rollHeight -
          m.noteH / 2;
        if (mx >= x - 2 && mx <= x + w + 4 && my >= y - 4 && my <= y + m.noteH + 4) {
          const onRightEdge = mx >= x + Math.max(5, w - 6);
          return { zone: onRightEdge ? "note_resize" : "note_move", note: n, g, m };
        }
      }
      const timeSec = Math.max(0, Math.min(g.totalSec, ((mx - g.padLeft) / g.plotW) * g.totalSec));
      const pitchFloat = m.minPitch + ((g.rollTop + g.rollHeight - my) / g.rollHeight) * m.pitchRange - 0.5;
      const pitch = Math.max(21, Math.min(108, Math.round(pitchFloat)));
      return { zone: "roll_empty", note: null, timeSec, pitch, g, m };
    }

    const timeSec = Math.max(0, Math.min(g.totalSec, ((mx - g.padLeft) / g.plotW) * g.totalSec));
    return { zone: "ruler", note: null, timeSec, g, m };
  }

  function pushUndoSnapshot() {
    const snap = state.notes.map((n) => ({ ...n }));
    const selIdx = state.selectedNote ? state.notes.indexOf(state.selectedNote) : -1;
    state.undoStack.push({ notes: snap, selectedIndex: selIdx });
    if (state.undoStack.length > 35) {
      state.undoStack.shift();
    }
    els.btnUndoEdit.disabled = state.undoStack.length === 0;
  }

  function undoLastEdit() {
    if (!state.undoStack.length) return;
    const snap = state.undoStack.pop();
    state.notes = snap.notes.map((n) => ({ ...n }));
    state.selectedNote =
      snap.selectedIndex >= 0 && snap.selectedIndex < state.notes.length
        ? state.notes[snap.selectedIndex]
        : null;
    els.btnUndoEdit.disabled = state.undoStack.length === 0;
    finalizeManualEdits();
  }

  function refreshInspectorUi() {
    els.btnUndoEdit.disabled = state.undoStack.length === 0;
    const n = state.selectedNote;
    if (!n) {
      els.inspectorEmpty.classList.remove("hidden");
      els.inspectorControls.classList.add("hidden");
      return;
    }
    els.inspectorEmpty.classList.add("hidden");
    els.inspectorControls.classList.remove("hidden");
    els.inspNoteTitle.textContent = `${pitchToName(n.pitch)} (MIDI ${n.pitch})`;
    els.rngInspVel.value = String(n.new_velocity);
    els.inpNoteVel.value = String(n.new_velocity);
    els.inpNoteStart.value = n.start_sec.toFixed(2);
    els.inpNoteDur.value = Math.max(0.04, n.end_sec - n.start_sec).toFixed(2);
  }

  function recomputeLocalStats() {
    if (!state.notes.length) {
      renderStats({
        original_min: 0,
        original_max: 0,
        original_avg: 0,
        humanized_min: 0,
        humanized_max: 0,
        humanized_avg: 0,
        melody_count: 0,
        melody_avg: 0,
        inner_count: 0,
        inner_avg: 0,
        bass_count: 0,
        bass_avg: 0,
        original_std: 0,
        humanized_std: 0,
        effective_texture: state.stats?.effective_texture || "solo",
      });
      return;
    }
    const orig = state.notes.map((n) => n.original_velocity);
    const hum = state.notes.map((n) => n.new_velocity);
    const avg = (arr) => (arr.length ? Math.round((arr.reduce((a, b) => a + b, 0) / arr.length) * 10) / 10 : 0);
    const std = (arr) => {
      if (!arr.length) return 0;
      const m = arr.reduce((a, b) => a + b, 0) / arr.length;
      return Math.round(Math.sqrt(arr.reduce((s, x) => s + (x - m) * (x - m), 0) / arr.length) * 10) / 10;
    };
    const byRole = (r) => state.notes.filter((n) => n.role === r).map((n) => n.new_velocity);
    const mel = byRole("melody");
    const inn = byRole("inner");
    const bas = byRole("bass");

    state.stats = {
      ...(state.stats || {}),
      note_count: state.notes.length,
      melody_count: mel.length,
      inner_count: inn.length,
      bass_count: bas.length,
      original_min: Math.min(...orig),
      original_max: Math.max(...orig),
      original_avg: avg(orig),
      original_std: std(orig),
      humanized_min: Math.min(...hum),
      humanized_max: Math.max(...hum),
      humanized_avg: avg(hum),
      humanized_std: std(hum),
      melody_avg: avg(mel),
      inner_avg: avg(inn),
      bass_avg: avg(bas),
    };
    renderStats(state.stats);
  }

  async function commitManualEditsToServer() {
    if (!state.originalMidiBase64) return;
    try {
      const resp = await fetch("/api/commit_edits", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          midi_base64: state.originalMidiBase64,
          notes: state.notes.map((n) => ({
            track: n.track ?? 0,
            channel: n.channel ?? 0,
            pitch: n.pitch,
            velocity: n.new_velocity,
            start_sec: n.start_sec,
            end_sec: n.end_sec,
          })),
          pedals: state.humanizedPedals,
          replace_pedals: state.pedalInfo ? state.pedalInfo.applied_mode !== "kept_existing" : true,
        }),
      });
      const data = await resp.json();
      if (resp.ok && data.humanized_midi_base64) {
        state.humanizedMidiBase64 = data.humanized_midi_base64;
      }
    } catch (_) {}
  }

  function finalizeManualEdits() {
    state.notes.sort((a, b) => a.start_sec - b.start_sec || a.pitch - b.pitch);
    state.notes.forEach((n, idx) => {
      n.index = idx;
    });
    if (state.notes.length && state.summary) {
      const maxEnd = Math.max(...state.notes.map((n) => n.end_sec));
      state.summary.duration_sec = Math.max(state.summary.duration_sec, maxEnd);
      state.summary.min_pitch = Math.min(...state.notes.map((n) => n.pitch));
      state.summary.max_pitch = Math.max(...state.notes.map((n) => n.pitch));
      state.summary.note_count = state.notes.length;
      els.seekBar.max = String(Math.max(1, state.summary.duration_sec));
      els.totalTime.textContent = formatSec(state.summary.duration_sec);
    }
    clearRenderCache();
    recomputeLocalStats();
    refreshInspectorUi();
    drawCanvas();

    clearTimeout(state.editSyncTimer);
    state.editSyncTimer = setTimeout(() => {
      commitManualEditsToServer();
    }, 180);
  }

  function stopPreviewVoice() {
    if (!state.previewVoice) return;
    const { source, gain } = state.previewVoice;
    state.previewVoice = null;
    const now = state.audioCtx.currentTime;
    gain.gain.setTargetAtTime(0, now, 0.03); // short fade, so quick clicks don't crackle
    source.stop(now + 0.2);
  }

  async function getPreviewBuffer(pitch, velocity, durationSec) {
    const key = `${state.sf2Path}|${pitch}|${velocity}|${durationSec}`;
    const cached = state.previewBuffers.get(key);
    if (cached) return cached;
    const resp = await fetch("/api/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sf2_path: state.sf2Path,
        notes: [{ pitch, start_sec: 0, end_sec: durationSec, velocity }],
        pedals: [],
      }),
    });
    if (!resp.ok) throw new Error("单音渲染失败");
    const buffer = await state.audioCtx.decodeAudioData(await resp.arrayBuffer());
    if (state.previewBuffers.size >= 200) {
      state.previewBuffers.delete(state.previewBuffers.keys().next().value);
    }
    state.previewBuffers.set(key, buffer);
    return buffer;
  }

  // Play one note with the selected sound source, at the velocity currently shown.
  async function previewSingleNote(note) {
    if (!note) return;
    ensureAudioContext();
    const token = ++state.previewToken;
    const velocity = state.velocityView === "original" ? note.original_velocity : note.new_velocity;
    const length = note.end_sec - note.start_sec;

    if (state.audioEngine === "sf2" && state.sf2Available) {
      try {
        const durationSec = Number(Math.min(2, Math.max(0.3, length)).toFixed(1));
        const buffer = await getPreviewBuffer(note.pitch, velocity, durationSec);
        if (token !== state.previewToken) return; // a newer click replaced this one
        stopPreviewVoice();
        const source = state.audioCtx.createBufferSource();
        const gain = state.audioCtx.createGain();
        source.buffer = buffer;
        source.connect(gain);
        gain.connect(state.masterGain.input);
        source.start();
        state.previewVoice = { source, gain };
        return;
      } catch (_) {
        if (token !== state.previewToken) return;
      }
    }
    triggerSynthNote(
      { ...note, start_sec: 0, end_sec: Math.min(0.8, Math.max(0.25, length)) },
      state.audioCtx.currentTime + 0.01,
      velocity
    );
  }

  function deleteSelectedNote() {
    if (!state.selectedNote) return;
    const idx = state.notes.indexOf(state.selectedNote);
    if (idx === -1) return;
    pushUndoSnapshot();
    state.notes.splice(idx, 1);
    state.selectedNote = null;
    if (state.hoveredNote && !state.notes.includes(state.hoveredNote)) {
      state.hoveredNote = null;
    }
    finalizeManualEdits();
  }

  function setVelocityView(mode) {
    state.velocityView = mode;
    els.velLayerBtns.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.velView === mode);
    });
    if (state.notes.length) drawCanvas();
  }

  // Smaller pointer movements count as a click, not a drag.
  const DRAG_THRESHOLD_PX = 5;

  function applyVelocitySingleOrBrush(mx, my, dragState) {
    if (state.velocityView === "original") {
      setVelocityView("compare");
    }
    const g = dragState.g;
    if (!dragState.sweepMode && Math.abs(mx - dragState.startMx) > 14) {
      dragState.sweepMode = true;
    }

    // One note follows the drag distance, so it never jumps to the pointer height.
    // Drawing across several notes sets them to the pointer height.
    const single = !dragState.sweepMode && dragState.lockedNote;
    const rawVel = single
      ? dragState.origVel + ((dragState.startMy - my) / g.velHeight) * 127
      : ((g.velTop + g.velHeight - my) / g.velHeight) * 127;
    const vel = Math.max(1, Math.min(127, Math.round(rawVel)));

    if (single) {
      dragState.lockedNote.new_velocity = vel;
      state.selectedNote = dragState.lockedNote;
      refreshInspectorUi();
      els.hoverInfo.textContent = `单音力度精修：${pitchToName(dragState.lockedNote.pitch)} → 力度 ${vel}`;
      drawCanvas();
      return;
    }

    const minX = Math.min(mx, dragState.lastMx) - 6;
    const maxX = Math.max(mx, dragState.lastMx) + 6;
    let touched = null;
    dragState.layouts.forEach((item) => {
      if (item.stemX >= minX && item.stemX <= maxX) {
        item.note.new_velocity = vel;
        touched = item.note;
      }
    });
    if (touched) {
      state.selectedNote = touched;
      refreshInspectorUi();
      els.hoverInfo.textContent = `批量手绘力度：${pitchToName(touched.pitch)} → 力度 ${vel}`;
    }
    drawCanvas();
  }

  els.pianoCanvas.addEventListener("mousedown", (e) => {
    if (e.button !== 0 || !state.notes.length || !state.summary) return;
    const { mx, my } = getWorldPointer(e);
    const hit = hitTestCanvas(mx, my);

    if (hit.zone === "velocity") {
      // A click only selects. Velocity changes once the pointer is dragged.
      const locked = hit.note;
      if (locked) {
        state.selectedNote = locked;
        refreshInspectorUi();
        drawCanvas();
      }
      state.drag = {
        type: "velocity",
        lockedNote: locked,
        origVel: locked ? locked.new_velocity : 0,
        sweepMode: false,
        startMx: mx,
        startMy: my,
        lastMx: mx,
        g: hit.g,
        layouts: hit.layouts || [],
        moved: false,
      };
      state.suppressNextClick = true;
      return;
    }

    if (hit.zone === "note_move" || hit.zone === "note_resize") {
      const n = hit.note;
      state.selectedNote = n;
      if (!state.isPlaying) previewSingleNote(n);
      refreshInspectorUi();
      drawCanvas();
      state.drag = {
        type: e.altKey ? "note_velocity" : hit.zone,
        note: n,
        startMx: mx,
        startMy: my,
        origPitch: n.pitch,
        origVel: n.new_velocity,
        origStart: n.start_sec,
        origEnd: n.end_sec,
        g: hit.g,
        m: hit.m,
        moved: false,
      };
      state.suppressNextClick = true;
    }
  });

  window.addEventListener("mousemove", (e) => {
    if (!state.drag || !state.summary) return;
    const { mx, my } = getWorldPointer(e);
    const d = state.drag;

    const dx = mx - d.startMx;
    const dy = my - d.startMy;
    if (!d.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD_PX) return;
    if (!d.moved) {
      pushUndoSnapshot();
      d.moved = true;
    }

    if (d.type === "velocity") {
      applyVelocitySingleOrBrush(mx, my, d);
      d.lastMx = mx;
      return;
    }

    const n = d.note;
    const dt = (dx / Math.max(1, d.g.plotW)) * d.g.totalSec;
    if (d.type === "note_velocity") {
      const newVel = Math.max(1, Math.min(127, Math.round(d.origVel - dy * 0.75)));
      n.new_velocity = newVel;
      els.hoverInfo.textContent = `音符力度 (Alt+拖)：${pitchToName(n.pitch)} → 力度 ${newVel}`;
    } else if (d.type === "note_move") {
      const pitchStep = d.g.rollHeight / d.m.pitchRange;
      const dp = Math.round(-dy / Math.max(3, pitchStep));
      const newPitch = Math.max(21, Math.min(108, d.origPitch + dp));
      const dur = Math.max(0.04, d.origEnd - d.origStart);
      const newStart = Math.max(0, d.origStart + dt);
      if (newPitch !== n.pitch) {
        n.pitch = newPitch;
        previewSingleNote(n);
      }
      n.start_sec = newStart;
      n.end_sec = newStart + dur;
      els.hoverInfo.textContent = `移动音符：${pitchToName(n.pitch)} | 起音 ${n.start_sec.toFixed(2)}s | 力度 ${n.new_velocity}`;
    } else if (d.type === "note_resize") {
      n.end_sec = Math.max(n.start_sec + 0.04, d.origEnd + dt);
      els.hoverInfo.textContent = `调整时值：${pitchToName(n.pitch)} | 时值 ${(n.end_sec - n.start_sec).toFixed(2)}s`;
    }
    refreshInspectorUi();
    drawCanvas();
  });

  window.addEventListener("mouseup", () => {
    if (state.isScrubbing) {
      state.isScrubbing = false;
      seekTo(Number(els.seekBar.value), state.isPlaying);
    }
    if (!state.drag) return;
    const wasMoved = state.drag.moved;
    state.drag = null;
    if (wasMoved) {
      finalizeManualEdits();
    }
  });

  els.pianoCanvas.addEventListener("dblclick", (e) => {
    if (!state.summary) return;
    const { mx, my } = getWorldPointer(e);
    const hit = hitTestCanvas(mx, my);
    if (hit.zone !== "roll_empty") return;

    pushUndoSnapshot();
    const refNote = state.notes[0];
    const role = hit.pitch >= 60 ? "melody" : hit.pitch <= 55 ? "bass" : "inner";
    const newNote = {
      index: state.notes.length,
      track: refNote ? refNote.track : 0,
      channel: refNote ? refNote.channel : 0,
      pitch: hit.pitch,
      velocity: 82,
      original_velocity: 82,
      new_velocity: 82,
      start_sec: Number(hit.timeSec.toFixed(3)),
      end_sec: Number((hit.timeSec + 0.45).toFixed(3)),
      start_beat: 0,
      duration_beats: 0.5,
      bar_index: 0,
      beat_in_bar: 0,
      beats_per_bar: refNote ? refNote.beats_per_bar : 4,
      role,
      phrase_id: 0,
    };
    state.notes.push(newNote);
    state.selectedNote = newNote;
    previewSingleNote(newNote);
    finalizeManualEdits();
  });

  els.pianoCanvas.addEventListener("mousemove", (e) => {
    if (state.drag || !state.notes.length || !state.summary) return;
    const { mx, my } = getWorldPointer(e);
    const hit = hitTestCanvas(mx, my);

    if (hit.zone === "note_resize") {
      els.pianoCanvas.style.cursor = "ew-resize";
    } else if (hit.zone === "note_move") {
      els.pianoCanvas.style.cursor = "grab";
    } else if (hit.zone === "velocity") {
      els.pianoCanvas.style.cursor = "ns-resize";
    } else {
      els.pianoCanvas.style.cursor = "crosshair";
    }

    const found = hit.note;
    if (found !== state.hoveredNote) {
      state.hoveredNote = found;
      if (found) {
        const roleCn = found.role === "melody" ? "主旋律" : found.role === "bass" ? "低音" : "伴奏";
        const diff = found.new_velocity - found.original_velocity;
        const sign = diff >= 0 ? `+${diff}` : `${diff}`;
        els.hoverInfo.textContent = `音符 ${pitchToName(found.pitch)} (${roleCn}) | 第 ${found.bar_index + 1} 小节 | 原力度 ${found.original_velocity} → 新力度 ${found.new_velocity} (${sign})`;
      } else {
        els.hoverInfo.textContent = "提示：空格键暂停/继续 · 暂停时点击音符可试听 · Ctrl+滚轮缩放 · 在力度区拖动可手绘力度 · 拖动音符可改音高/位置/长短 · 双击空白加音符";
      }
      drawCanvas();
    }
  });

  // =========================================================
  // Audio Playback: SF2 True Piano Sampler + Fallback Synth
  // =========================================================
  function buildReverbImpulse(ctx, reverbType) {
    const specs = {
      room: { duration: 1.15, decay: 3.1, preDelay: 0.008 },
      hall: { duration: 2.2, decay: 2.4, preDelay: 0.018 },
      cathedral: { duration: 3.4, decay: 1.9, preDelay: 0.028 },
    };
    const cfg = specs[reverbType] || specs.hall;
    const rate = ctx.sampleRate;
    const length = Math.floor(rate * cfg.duration);
    const preFrames = Math.floor(rate * cfg.preDelay);
    const impulse = ctx.createBuffer(2, length, rate);
    for (let ch = 0; ch < 2; ch++) {
      const data = impulse.getChannelData(ch);
      for (let i = preFrames; i < length; i++) {
        const t = (i - preFrames) / Math.max(1, length - preFrames);
        const env = Math.pow(1 - t, cfg.decay);
        data[i] = (Math.random() * 2 - 1) * env * 0.45;
      }
    }
    return impulse;
  }

  function updateReverbMix() {
    const mixVal = Number(els.rngReverbMix ? els.rngReverbMix.value : 28);
    if (els.valReverbMix) {
      els.valReverbMix.textContent = `${mixVal}%`;
    }
    if (!state.masterGain || !state.audioCtx) return;
    const mix = Math.max(0, Math.min(1, mixVal / 100));
    const now = state.audioCtx.currentTime;
    state.masterGain.dry.gain.setTargetAtTime(1.0 - mix * 0.28, now, 0.02);
    state.masterGain.wetGain.gain.setTargetAtTime(mix * 1.25, now, 0.02);
  }

  function rebuildReverbType() {
    if (!state.audioCtx || !state.masterGain) return;
    const reverbType = els.selReverbType ? els.selReverbType.value : "hall";
    state.masterGain.convolver.buffer = buildReverbImpulse(state.audioCtx, reverbType);
  }

  function ensureAudioContext() {
    if (!state.audioCtx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const ctx = new AudioCtx();
      const master = ctx.createGain();
      master.gain.value = 0.88;

      const inputBus = ctx.createGain();
      inputBus.gain.value = 1.0;

      const convolver = ctx.createConvolver();
      const reverbType = els.selReverbType ? els.selReverbType.value : "hall";
      convolver.buffer = buildReverbImpulse(ctx, reverbType);

      // Warm damping filter on reverb tail so piano stays silky, never harsh
      const dampFilter = ctx.createBiquadFilter();
      dampFilter.type = "lowpass";
      dampFilter.frequency.value = 4600;

      const wetGain = ctx.createGain();
      const dryGain = ctx.createGain();

      inputBus.connect(dryGain);
      dryGain.connect(master);

      inputBus.connect(convolver);
      convolver.connect(dampFilter);
      dampFilter.connect(wetGain);
      wetGain.connect(master);

      master.connect(ctx.destination);

      state.audioCtx = ctx;
      state.masterGain = {
        root: master,
        input: inputBus,
        dry: dryGain,
        wet: inputBus,
        wetGain,
        convolver,
      };
      updateReverbMix();
    }
    if (state.audioCtx.state === "suspended") {
      state.audioCtx.resume();
    }
  }

  async function renderSf2Buffer(mode) {
    if (state.sf2Buffers[mode]) return state.sf2Buffers[mode];
    if (state.sf2RenderPromises[mode]) return state.sf2RenderPromises[mode];

    ensureAudioContext();
    const notesPayload = state.notes.map((n) => ({
      pitch: n.pitch,
      start_sec: n.start_sec,
      end_sec: n.end_sec,
      velocity: mode === "humanized" ? n.new_velocity : n.original_velocity,
    }));
    const pedalsPayload = mode === "humanized" ? state.humanizedPedals : state.originalPedals;

    const promise = fetch("/api/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sf2_path: state.sf2Path,
        notes: notesPayload,
        pedals: pedalsPayload,
      }),
    })
      .then(async (resp) => {
        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          throw new Error(err.error || "SF2 渲染失败");
        }
        return resp.arrayBuffer();
      })
      .then((arr) => state.audioCtx.decodeAudioData(arr))
      .then((audioBuf) => {
        state.sf2Buffers[mode] = audioBuf;
        return audioBuf;
      })
      .finally(() => {
        state.sf2RenderPromises[mode] = null;
      });

    state.sf2RenderPromises[mode] = promise;
    return promise;
  }

  function triggerSynthNote(note, when, velocity) {
    const ctx = state.audioCtx;
    const freq = 440 * Math.pow(2, (note.pitch - 69) / 12);
    const normVel = Math.max(0.03, Math.min(1, velocity / 127));
    const amp = Math.pow(normVel, 2.25) * 0.34;

    const activePedals =
      state.playMode === "original" ? state.originalPedals : state.humanizedPedals;
    let effectiveEnd = note.end_sec;
    for (const seg of activePedals) {
      if (seg.start_sec <= effectiveEnd && effectiveEnd <= seg.end_sec) {
        effectiveEnd = Math.max(effectiveEnd, seg.end_sec);
      }
    }
    const dur = Math.max(0.14, Math.min(4.0, effectiveEnd - note.start_sec + 0.35));

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    const brightCutoff = Math.min(12500, freq * (1.8 + 8.5 * Math.pow(normVel, 1.4)));
    filter.frequency.setValueAtTime(brightCutoff, when);
    filter.frequency.exponentialRampToValueAtTime(Math.max(220, freq * 1.5), when + Math.min(1.6, dur));

    const env = ctx.createGain();
    env.gain.setValueAtTime(0.0001, when);
    env.gain.linearRampToValueAtTime(amp, when + 0.009);
    env.gain.exponentialRampToValueAtTime(Math.max(0.0002, amp * 0.42), when + 0.16);
    env.gain.exponentialRampToValueAtTime(0.0001, when + dur);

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
    env.connect(state.masterGain.input);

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

  function stopAudioNodesOnly() {
    state.previewToken++;
    stopPreviewVoice();
    clearInterval(state.schedulerId);
    cancelAnimationFrame(state.rafId);
    state.schedulerId = null;
    state.rafId = null;
    if (state.activeBufferSource) {
      try {
        state.activeBufferSource.stop();
      } catch (_) {}
      state.activeBufferSource = null;
    }
    state.activeVoices.forEach((osc) => {
      try {
        osc.stop();
      } catch (_) {}
    });
    state.activeVoices = [];
  }

  function setScrollLeftProgrammatically(wrap, targetLeft) {
    state.isProgrammaticScroll = true;
    wrap.scrollLeft = Math.max(0, targetLeft);
    requestAnimationFrame(() => {
      state.isProgrammaticScroll = false;
    });
  }

  function scrollToPlayheadIfNeeded(sec, forceCenter = false) {
    if (!state.summary || !els.chkFollowPlayhead.checked) return;
    if (!forceCenter && performance.now() < state.manualScrollCooldownUntil) return;

    const wrap = els.canvasWrap;
    if (!wrap || wrap.clientWidth <= 0) return;
    const g = getCanvasGeometry();
    const px = g.padLeft + (sec / g.totalSec) * g.plotW;
    const viewW = wrap.clientWidth;
    const curLeft = wrap.scrollLeft;

    if (forceCenter) {
      if (px < curLeft + 30 || px > curLeft + viewW - 30) {
        setScrollLeftProgrammatically(wrap, px - viewW * 0.35);
      }
      return;
    }

    // Smooth DAW follow: once playhead reaches 55% of viewport, scroll smoothly with it
    if (px > curLeft + viewW * 0.55) {
      setScrollLeftProgrammatically(wrap, px - viewW * 0.55);
    } else if (px < curLeft + 24) {
      setScrollLeftProgrammatically(wrap, px - viewW * 0.2);
    }
  }

  function updateCursorUi(sec, allowFollow = true) {
    // Do NOT snap playhead/seekBar back while user is dragging the seek bar!
    if (state.isScrubbing) return;
    state.playCursorSec = sec;
    els.playTime.textContent = formatSec(sec);
    els.seekBar.value = String(Math.min(Number(els.seekBar.max || 100), Math.max(0, sec)));
    if (allowFollow && state.isPlaying) {
      scrollToPlayheadIfNeeded(sec, false);
    }
    drawCanvas();
  }

  function pausePlayback() {
    state.isPlaying = false;
    stopAudioNodesOnly();
    updatePlayButtonStyles();
    drawCanvas();
  }

  function stopPlayback() {
    state.isPlaying = false;
    stopAudioNodesOnly();
    state.playOffsetSec = 0;
    state.scheduledIndex = 0;
    updatePlayButtonStyles();
    if (els.canvasWrap) {
      els.canvasWrap.scrollLeft = 0;
    }
    updateCursorUi(0, false);
  }

  function startSf2BufferPlayback(audioBuf, offsetSec) {
    stopAudioNodesOnly();
    const ctx = state.audioCtx;
    const src = ctx.createBufferSource();
    src.buffer = audioBuf;
    src.connect(state.masterGain.input);

    const safeOffset = Math.max(0, Math.min(Math.max(0, audioBuf.duration - 0.05), offsetSec));
    state.activeBufferSource = src;
    state.playOffsetSec = safeOffset;
    state.playStartCtxTime = ctx.currentTime;
    state.isPlaying = true;
    updatePlayButtonStyles();

    src.start(0, safeOffset);

    const tick = () => {
      if (!state.isPlaying) return;
      const elapsed = state.audioCtx.currentTime - state.playStartCtxTime;
      const cur = state.playOffsetSec + elapsed;
      updateCursorUi(cur);
      if (cur >= audioBuf.duration) {
        stopPlayback();
        return;
      }
      state.rafId = requestAnimationFrame(tick);
    };
    state.rafId = requestAnimationFrame(tick);
  }

  function startSynthFrom(offsetSec) {
    stopAudioNodesOnly();
    const safeOffset = Math.max(0, offsetSec);
    let idx = 0;
    while (idx < state.notes.length && state.notes[idx].start_sec < safeOffset - 0.02) {
      idx++;
    }
    state.scheduledIndex = idx;
    state.playOffsetSec = safeOffset;
    state.playStartCtxTime = state.audioCtx.currentTime - safeOffset + 0.04;
    state.isPlaying = true;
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
          triggerSynthNote(n, state.playStartCtxTime + n.start_sec, vel);
        }
        state.scheduledIndex++;
      }
      if (nowOffset >= state.summary.duration_sec + 0.5) {
        stopPlayback();
      }
    }, 35);

    const tick = () => {
      if (!state.isPlaying) return;
      const cur = Math.max(0, state.audioCtx.currentTime - state.playStartCtxTime);
      updateCursorUi(cur);
      state.rafId = requestAnimationFrame(tick);
    };
    state.rafId = requestAnimationFrame(tick);
  }

  async function seekTo(targetSec, resumeIfPlaying = true) {
    if (!state.summary) return;
    const clamped = Math.max(0, Math.min(state.summary.duration_sec, targetSec));
    const wasPlaying = state.isPlaying;
    updateCursorUi(clamped);

    if (wasPlaying && resumeIfPlaying) {
      await startPlayback(state.playMode, clamped);
    }
  }

  async function startPlayback(mode, explicitOffset = null) {
    if (!state.notes.length || !state.summary) return;
    ensureAudioContext();

    const startFrom =
      explicitOffset !== null
        ? explicitOffset
        : state.playCursorSec >= state.summary.duration_sec - 0.05
          ? 0
          : state.playCursorSec;

    if (state.audioEngine === "sf2" && state.sf2Available) {
      const targetBtn = mode === "humanized" ? els.btnPlayHumanized : els.btnPlayOriginal;
      const origLabel = targetBtn.textContent;

      try {
        if (!state.sf2Buffers[mode]) {
          targetBtn.disabled = true;
          targetBtn.textContent = "⏳ 真钢琴渲染中...";
        }
        const buf = await renderSf2Buffer(mode);
        state.playMode = mode;
        startSf2BufferPlayback(buf, startFrom);
        showBanner(
          mode === "humanized"
            ? `正在播放：🎹 ${state.sf2Info?.name || "SF2"} 拟人化版（含自动延音踏板）`
            : `正在播放：🤖 ${state.sf2Info?.name || "SF2"} 原版对比`,
          "info"
        );
        const otherMode = mode === "humanized" ? "original" : "humanized";
        if (!state.sf2Buffers[otherMode]) {
          renderSf2Buffer(otherMode).catch(() => {});
        }
      } catch (err) {
        showBanner(`SF2 音频渲染出错（已可切回轻量合成试听）：${err.message}`, "error");
      } finally {
        targetBtn.disabled = false;
        targetBtn.textContent = origLabel;
      }
      return;
    }

    // Fallback: lightweight built-in WebAudio synth
    if (state.isPlaying && explicitOffset === null) {
      state.playMode = mode;
      updatePlayButtonStyles();
      drawCanvas();
      showBanner(
        mode === "humanized" ? "正在实时切换至：✨ 拟人化力度" : "正在实时切换至：🤖 原版力度对比",
        "info"
      );
      return;
    }

    state.playMode = mode;
    startSynthFrom(startFrom);
  }

  // =========================================================
  // SF2 SoundFont Status & Loader
  // =========================================================
  function applySf2Status(data) {
    if (data.available && data.info) {
      state.sf2Available = true;
      state.sf2Info = data.info;
      state.sf2Path = data.info.path;
      state.audioEngine = "sf2";
      els.sf2PathInput.value = data.info.path;
      els.sf2Badge.textContent = "已加载";
      els.sf2Badge.style.color = "#8ce99a";
      els.sf2StatusText.textContent = `✅ ${data.info.name}（${data.info.size_mb} MB · ${data.info.sample_count} 个采样 · 预置 ${data.info.preset_name}）`;
    } else {
      state.sf2Available = false;
      state.sf2Info = null;
      state.audioEngine = "synth";
      if (data.default_path && !els.sf2PathInput.value) {
        els.sf2PathInput.value = data.default_path;
      }
      els.sf2Badge.textContent = "未加载";
      els.sf2Badge.style.color = "#94a3b8";
      els.sf2StatusText.textContent = data.error
        ? `未加载 SF2（${data.error}），当前将使用内置轻量合成试听。`
        : "还没有加载音源，当前使用内置轻量合成试听。想要真钢琴音色，请填入 .sf2 文件的完整路径再点「加载」。";
    }
    clearRenderCache();
    updateEngineTabs();
  }

  async function inspectCustomSf2() {
    // Windows「复制文件地址」会在路径两端带上英文引号
    const pathVal = els.sf2PathInput.value.trim().replace(/^"+|"+$/g, "").trim();
    if (!pathVal) return;
    els.btnLoadSf2.disabled = true;
    els.btnLoadSf2.textContent = "加载中...";
    try {
      const resp = await fetch("/api/sf2/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: pathVal }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        applySf2Status({ available: false, error: data.error });
        showBanner(`加载音源失败：${data.error}`, "error");
      } else {
        applySf2Status(data);
        showBanner(`成功挂载真钢琴音源：${data.info.name}`, "info");
      }
    } catch (err) {
      showBanner(`加载音源失败：${err.message}`, "error");
    } finally {
      els.btnLoadSf2.disabled = false;
      els.btnLoadSf2.textContent = "加载";
    }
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

  if (els.canvasEmpty) {
    els.canvasEmpty.addEventListener("click", (e) => {
      if (e.target.closest("#btnEmptyLoadSample")) return;
      els.fileInput.click();
    });
    els.canvasEmpty.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        els.fileInput.click();
      }
    });
    els.canvasEmpty.addEventListener("dragover", (e) => {
      e.preventDefault();
      els.canvasEmpty.classList.add("drag-over");
    });
    els.canvasEmpty.addEventListener("dragleave", () => {
      els.canvasEmpty.classList.remove("drag-over");
    });
    els.canvasEmpty.addEventListener("drop", (e) => {
      e.preventDefault();
      els.canvasEmpty.classList.remove("drag-over");
      const file = e.dataTransfer.files[0];
      if (file) handleFile(file);
    });
  }

  if (els.btnEmptyUpload) {
    els.btnEmptyUpload.addEventListener("click", (e) => {
      e.stopPropagation();
      els.fileInput.click();
    });
  }

  if (els.btnEmptyLoadSample) {
    els.btnEmptyLoadSample.addEventListener("click", (e) => {
      e.stopPropagation();
      loadSample();
    });
  }

  els.velLayerBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.velView || "compare";
      setVelocityView(mode);
    });
  });

  [
    els.rngBaseVel,
    els.rngMelodyBoost,
    els.rngInnerAtten,
    els.rngPhraseDepth,
    els.rngExpressiveness,
    els.rngGroove,
    els.rngJitter,
    els.rngOrigBlend,
    els.rngFigureDepth,
    els.rngSectionContrast,
  ].forEach((input) => {
    input.addEventListener("input", () => {
      updateSliderLabels();
      scheduleAutoHumanize();
    });
  });

  els.selPedalMode.addEventListener("change", () => {
    if (state.originalMidiBase64) {
      runHumanize({ useAi: false, keepExistingSections: true });
    }
  });

  els.selTextureMode.addEventListener("change", () => {
    if (state.originalMidiBase64) {
      runHumanize({ useAi: false, keepExistingSections: true });
    }
  });

  els.seekBar.addEventListener("pointerdown", () => {
    state.isScrubbing = true;
  });

  els.seekBar.addEventListener("input", () => {
    state.isScrubbing = true;
    const val = Number(els.seekBar.value);
    state.playCursorSec = val;
    els.playTime.textContent = formatSec(val);
    scrollToPlayheadIfNeeded(val, true);
    drawCanvas();
  });

  els.seekBar.addEventListener("change", () => {
    state.isScrubbing = false;
    state.manualScrollCooldownUntil = 0;
    seekTo(Number(els.seekBar.value), state.isPlaying);
  });

  els.canvasWrap.addEventListener("scroll", () => {
    if (!state.isProgrammaticScroll && state.isPlaying) {
      // Give the user 2.5s of freedom to inspect other bars before auto-follow resumes
      state.manualScrollCooldownUntil = performance.now() + 2500;
    }
    if (state.notes.length) drawCanvas();
  });

  els.pianoCanvas.addEventListener("click", (e) => {
    if (state.suppressNextClick) {
      state.suppressNextClick = false;
      return;
    }
    if (!state.summary) return;
    const { mx, my } = getWorldPointer(e);
    const hit = hitTestCanvas(mx, my);
    if (hit.zone === "roll_empty" || hit.zone === "ruler") {
      state.selectedNote = null;
      refreshInspectorUi();
      state.manualScrollCooldownUntil = 0;
      seekTo(hit.timeSec, state.isPlaying);
    }
  });

  function getMinPxPerSec() {
    const viewW = Math.max(320, els.canvasStage?.clientWidth || 860);
    const totalSec = Math.max(4, state.summary ? state.summary.duration_sec : 12);
    return Math.max(2, Math.min(18, (viewW - 72) / totalSec));
  }

  function applyHorizontalZoom(nextPxPerSec, anchorTime = null, mouseOffsetInView = null) {
    if (!state.summary) return;
    const wrap = els.canvasWrap;
    const minPx = getMinPxPerSec();
    const clamped = Math.max(minPx, Math.min(600, nextPxPerSec));
    const oldG = getCanvasGeometry();

    let focusTime = anchorTime;
    let offsetInView = mouseOffsetInView;
    if (focusTime === null) {
      offsetInView = oldG.viewW * 0.4;
      focusTime = Math.max(
        0,
        Math.min(oldG.totalSec, ((wrap.scrollLeft + offsetInView - oldG.padLeft) / Math.max(1, oldG.plotW)) * oldG.totalSec)
      );
    }

    state.pxPerSec = clamped;
    els.zoomBadge.textContent = `${Math.round((state.pxPerSec / 72) * 100)}%`;
    drawCanvas();

    const newG = getCanvasGeometry();
    const newCanvasX = newG.padLeft + (focusTime / newG.totalSec) * newG.plotW;
    setScrollLeftProgrammatically(wrap, newCanvasX - (offsetInView ?? newG.viewW * 0.4));
  }

  // Ctrl + Wheel horizontal zoom anchored at mouse position (supports zoom-out to full song & zoom-in up to 800%)
  const handleStageWheel = (e) => {
    if (!state.summary) return;
    const wrap = els.canvasWrap;
    if (e.ctrlKey || e.metaKey) {
      e.preventDefault();
      const stageRect = els.canvasStage.getBoundingClientRect();
      const mouseOffsetInView = e.clientX - stageRect.left;
      const oldG = getCanvasGeometry();
      const oldCanvasX = wrap.scrollLeft + mouseOffsetInView;
      const anchorTime = Math.max(
        0,
        Math.min(oldG.totalSec, ((oldCanvasX - oldG.padLeft) / Math.max(1, oldG.plotW)) * oldG.totalSec)
      );

      const factor = e.deltaY < 0 ? 1.2 : 1 / 1.2;
      applyHorizontalZoom(state.pxPerSec * factor, anchorTime, mouseOffsetInView);
      return;
    }

    // Horizontal trackpad/Shift+wheel scrolling over canvas
    if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
      e.preventDefault();
      const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
      wrap.scrollLeft += delta;
    }
  };

  els.canvasStage.addEventListener("wheel", handleStageWheel, { passive: false });

  els.rngReverbMix.addEventListener("input", updateReverbMix);
  els.selReverbType.addEventListener("change", rebuildReverbType);

  els.btnZoomOut.addEventListener("click", () => applyHorizontalZoom(state.pxPerSec / 1.35));
  els.btnZoomIn.addEventListener("click", () => applyHorizontalZoom(state.pxPerSec * 1.35));
  els.btnZoomFit.addEventListener("click", () => {
    if (!state.summary) return;
    const viewW = Math.max(320, els.canvasStage.clientWidth || 860);
    const totalSec = Math.max(4, state.summary.duration_sec);
    const fitPx = Math.max(2, (viewW - 72) / totalSec);
    state.pxPerSec = fitPx;
    els.zoomBadge.textContent = `${Math.round((fitPx / 72) * 100)}%`;
    setScrollLeftProgrammatically(els.canvasWrap, 0);
    drawCanvas();
  });

  els.btnResetZoom.addEventListener("click", () => {
    state.pxPerSec = 72;
    els.zoomBadge.textContent = "100%";
    drawCanvas();
    scrollToPlayheadIfNeeded(state.playCursorSec, true);
  });

  // Sidebar Tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab-pane").forEach((p) => {
        p.classList.toggle("active", p.dataset.tabPane === target);
      });
    });
  });

  // Light / Dark Theme Toggle
  function applyTheme(mode) {
    const isDark = mode === "dark";
    document.body.classList.toggle("theme-dark", isDark);
    document.body.classList.toggle("theme-light", !isDark);
    if (els.btnThemeToggle) {
      els.btnThemeToggle.textContent = isDark ? "☀️ 浅色模式" : "🌙 深色模式";
    }
    try {
      localStorage.setItem("piano_humanizer_theme", isDark ? "dark" : "light");
    } catch (_) {}
  }

  if (els.btnThemeToggle) {
    els.btnThemeToggle.addEventListener("click", () => {
      const next = document.body.classList.contains("theme-dark") ? "light" : "dark";
      applyTheme(next);
    });
  }
  try {
    const savedTheme = localStorage.getItem("piano_humanizer_theme");
    if (savedTheme === "dark" || savedTheme === "light") applyTheme(savedTheme);
  } catch (_) {}

  // Spacebar Play/Pause, Delete note, Ctrl+Z Undo
  window.addEventListener("keydown", (e) => {
    const active = document.activeElement;
    const isTextField =
      active &&
      (active.tagName === "TEXTAREA" ||
        active.tagName === "SELECT" ||
        (active.tagName === "INPUT" && active.type !== "range"));

    if ((e.ctrlKey || e.metaKey) && e.code === "KeyZ" && !isTextField) {
      if (state.undoStack.length) {
        e.preventDefault();
        undoLastEdit();
      }
      return;
    }

    if ((e.code === "Delete" || e.code === "Backspace") && !isTextField) {
      if (state.selectedNote) {
        e.preventDefault();
        deleteSelectedNote();
      }
      return;
    }

    if (e.code !== "Space" || isTextField) return;
    if (!state.notes.length) return;
    e.preventDefault();
    if (state.isPlaying) {
      pausePlayback();
    } else {
      startPlayback(state.playMode);
    }
  });

  // Inspector controls
  document.querySelectorAll("[data-pitch-delta]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.selectedNote) return;
      pushUndoSnapshot();
      const delta = Number(btn.dataset.pitchDelta || 0);
      state.selectedNote.pitch = Math.max(21, Math.min(108, state.selectedNote.pitch + delta));
      previewSingleNote(state.selectedNote);
      finalizeManualEdits();
    });
  });

  els.rngInspVel.addEventListener("pointerdown", () => {
    if (state.selectedNote) pushUndoSnapshot();
  });

  els.rngInspVel.addEventListener("input", () => {
    if (!state.selectedNote) return;
    const v = Math.max(1, Math.min(127, Math.round(Number(els.rngInspVel.value) || 80)));
    state.selectedNote.new_velocity = v;
    els.inpNoteVel.value = String(v);
    drawCanvas();
  });

  els.rngInspVel.addEventListener("change", () => {
    if (!state.selectedNote) return;
    previewSingleNote(state.selectedNote);
    finalizeManualEdits();
  });

  els.inpNoteVel.addEventListener("change", () => {
    if (!state.selectedNote) return;
    pushUndoSnapshot();
    const v = Math.max(1, Math.min(127, Math.round(Number(els.inpNoteVel.value) || 80)));
    state.selectedNote.new_velocity = v;
    els.rngInspVel.value = String(v);
    previewSingleNote(state.selectedNote);
    finalizeManualEdits();
  });

  els.inpNoteStart.addEventListener("change", () => {
    if (!state.selectedNote) return;
    pushUndoSnapshot();
    const dur = Math.max(0.04, state.selectedNote.end_sec - state.selectedNote.start_sec);
    const ns = Math.max(0, Number(els.inpNoteStart.value) || 0);
    state.selectedNote.start_sec = ns;
    state.selectedNote.end_sec = ns + dur;
    finalizeManualEdits();
  });

  els.inpNoteDur.addEventListener("change", () => {
    if (!state.selectedNote) return;
    pushUndoSnapshot();
    const dur = Math.max(0.04, Number(els.inpNoteDur.value) || 0.25);
    state.selectedNote.end_sec = state.selectedNote.start_sec + dur;
    finalizeManualEdits();
  });

  els.btnPreviewSingleNote.addEventListener("click", () => previewSingleNote(state.selectedNote));
  els.btnDeleteNote.addEventListener("click", deleteSelectedNote);
  els.btnUndoEdit.addEventListener("click", undoLastEdit);

  els.btnEngineSf2.addEventListener("click", () => {
    stopPlayback();
    if (state.sf2Available) {
      state.audioEngine = "sf2";
      updateEngineTabs();
    } else if (els.sf2PathInput.value.trim()) {
      inspectCustomSf2();
    } else {
      showBanner("请先在下方填入你电脑上 .sf2 音源文件的完整路径，再点「加载」。", "info");
      els.sf2PathInput.focus();
    }
  });

  els.btnEngineSynth.addEventListener("click", () => {
    stopPlayback();
    state.audioEngine = "synth";
    updateEngineTabs();
  });

  els.btnLoadSf2.addEventListener("click", inspectCustomSf2);

  els.btnApply.addEventListener("click", () => runHumanize({ useAi: false, keepExistingSections: true }));
  els.btnRandomSeed.addEventListener("click", () => {
    state.seed = Math.floor(Math.random() * 100000);
    runHumanize({ useAi: false, keepExistingSections: true });
  });
  els.btnLoadSample.addEventListener("click", loadSample);
  els.btnRunAi.addEventListener("click", () => runHumanize({ useAi: true, keepExistingSections: false }));

  els.btnPlayHumanized.addEventListener("click", () => startPlayback("humanized"));
  els.btnPlayOriginal.addEventListener("click", () => startPlayback("original"));
  els.btnPause.addEventListener("click", pausePlayback);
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
      const [presetsResp, sf2Resp] = await Promise.all([
        fetch("/api/presets"),
        fetch("/api/sf2/status"),
      ]);
      const presetsData = await presetsResp.json();
      state.presets = presetsData.presets || [];
      const first = state.presets.find((p) => p.id === state.selectedPreset) || state.presets[0];
      if (first) {
        state.selectedPreset = first.id;
        applyPresetToSliders(first);
      }
      renderPresets();

      const sf2Data = await sf2Resp.json();
      applySf2Status(sf2Data);
    } catch (err) {
      showBanner(`初始化失败：${err.message}`, "error");
    }
  }

  init();
})();

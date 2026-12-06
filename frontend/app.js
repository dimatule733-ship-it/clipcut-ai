(() => {
  const STORAGE_KEY = "clipcut_ai_settings_v1";
  const THEME_KEY = "clipcut_ai_theme_v1";

  const state = {
    job: null,
    segments: [],
    pollTimer: null,
    playerMode: "source",
    previewSegmentStart: null,
    previewSegmentEnd: null,
    activeSegmentId: null,
    settings: loadSettings(),
  };

  const els = {
    brandHomeBtn: document.getElementById("brandHomeBtn"),
    newVideoBtn: document.getElementById("newVideoBtn"),
    engineDot: document.getElementById("engineDot"),
    engineLabel: document.getElementById("engineLabel"),
    openSettingsBtn: document.getElementById("openSettingsBtn"),
    openShareBtn: document.getElementById("openShareBtn"),

    intakeSection: document.getElementById("intakeSection"),
    tabYoutube: document.getElementById("tabYoutube"),
    tabUpload: document.getElementById("tabUpload"),
    panelYoutube: document.getElementById("panelYoutube"),
    panelUpload: document.getElementById("panelUpload"),
    youtubeForm: document.getElementById("youtubeForm"),
    youtubeUrlInput: document.getElementById("youtubeUrlInput"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("fileInput"),
    presetSelect: document.getElementById("presetSelect"),
    maxClipsRange: document.getElementById("maxClipsRange"),
    maxClipsValue: document.getElementById("maxClipsValue"),
    clipDurationRange: document.getElementById("clipDurationRange"),
    clipDurationValue: document.getElementById("clipDurationValue"),
    runDemoBtn: document.getElementById("runDemoBtn"),
    intakeError: document.getElementById("intakeError"),
    intakeErrorText: document.getElementById("intakeErrorText"),
    closeIntakeError: document.getElementById("closeIntakeError"),

    progressSection: document.getElementById("progressSection"),
    progressTitle: document.getElementById("progressTitle"),
    progressMsg: document.getElementById("progressMsg"),
    progressFill: document.getElementById("progressFill"),
    progressStatus: document.getElementById("progressStatus"),
    progressPct: document.getElementById("progressPct"),

    studioSection: document.getElementById("studioSection"),
    studioTitle: document.getElementById("studioTitle"),
    studioDuration: document.getElementById("studioDuration"),
    studioResolution: document.getElementById("studioResolution"),
    savingsTag: document.getElementById("savingsTag"),
    studioAnalysisNote: document.getElementById("studioAnalysisNote"),
    studioError: document.getElementById("studioError"),
    studioErrorText: document.getElementById("studioErrorText"),
    closeStudioError: document.getElementById("closeStudioError"),

    modeSourceBtn: document.getElementById("modeSourceBtn"),
    modeOutputBtn: document.getElementById("modeOutputBtn"),
    currentTimeDisplay: document.getElementById("currentTimeDisplay"),
    videoPlayer: document.getElementById("videoPlayer"),
    previewPill: document.getElementById("previewPill"),
    verticalGuide: document.getElementById("verticalGuide"),
    verticalGuideBox: document.getElementById("verticalGuideBox"),
    verticalGuideLabel: document.getElementById("verticalGuideLabel"),
    clipProgressBar: document.getElementById("clipProgressBar"),
    clipProgressFill: document.getElementById("clipProgressFill"),
    timelineBlock: document.getElementById("timelineBlock"),
    timelineCanvas: document.getElementById("timelineCanvas"),

    transitionSelect: document.getElementById("transitionSelect"),
    aspectSelect: document.getElementById("aspectSelect"),
    stitchBtn: document.getElementById("stitchBtn"),
    downloadBtn: document.getElementById("downloadBtn"),

    clipsSummary: document.getElementById("clipsSummary"),
    clipsList: document.getElementById("clipsList"),
    reanalyzeBtn: document.getElementById("reanalyzeBtn"),
    selectAllClipsBtn: document.getElementById("selectAllClipsBtn"),
    selectTop3ClipsBtn: document.getElementById("selectTop3ClipsBtn"),
    reverseClipsBtn: document.getElementById("reverseClipsBtn"),

    settingsModal: document.getElementById("settingsModal"),
    closeSettingsBtn: document.getElementById("closeSettingsBtn"),
    cancelSettingsBtn: document.getElementById("cancelSettingsBtn"),
    saveSettingsBtn: document.getElementById("saveSettingsBtn"),
    aiProviderSelect: document.getElementById("aiProviderSelect"),
    apiKeyGroup: document.getElementById("apiKeyGroup"),
    aiApiKeyInput: document.getElementById("aiApiKeyInput"),
    aiPromptGroup: document.getElementById("aiPromptGroup"),
    aiPromptInput: document.getElementById("aiPromptInput"),
    youtubeCookiesInput: document.getElementById("youtubeCookiesInput"),

    shareModal: document.getElementById("shareModal"),
    closeShareBtn: document.getElementById("closeShareBtn"),
    shareUrlInput: document.getElementById("shareUrlInput"),
    copyShareUrlBtn: document.getElementById("copyShareUrlBtn"),
    shareTelegram: document.getElementById("shareTelegram"),
    shareWhatsapp: document.getElementById("shareWhatsapp"),
    shareTwitter: document.getElementById("shareTwitter"),
    shareNativeBtn: document.getElementById("shareNativeBtn"),
    shareLocalHint: document.getElementById("shareLocalHint"),

    toastStack: document.getElementById("toastStack"),
  };

  function showToast(text) {
    const node = document.createElement("div");
    node.className = "toast";
    node.textContent = text;
    els.toastStack.appendChild(node);
    setTimeout(() => {
      node.style.opacity = "0";
      node.style.transition = "opacity 0.25s ease";
      setTimeout(() => node.remove(), 260);
    }, 2600);
  }

  function applyTheme(theme) {
    const valid = ["popart", "tropic", "sunny"].includes(theme) ? theme : "popart";
    document.documentElement.setAttribute("data-theme", valid);
    try {
      localStorage.setItem(THEME_KEY, valid);
    } catch (_) {}
    document.querySelectorAll("[data-theme-set]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.themeSet === valid);
    });
    requestAnimationFrame(drawTimeline);
  }

  document.querySelectorAll("[data-theme-set]").forEach((btn) => {
    btn.addEventListener("click", () => applyTheme(btn.dataset.themeSet));
  });

  function loadSettings() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        return {
          ai_provider: "local",
          ai_api_key: "",
          ai_prompt: "",
          youtube_cookies: "",
          ...JSON.parse(raw),
        };
      }
    } catch (_) {}
    return { ai_provider: "local", ai_api_key: "", ai_prompt: "", youtube_cookies: "" };
  }

  function saveSettingsToStorage() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state.settings));
    } catch (_) {}
  }

  function updateEngineBadge() {
    const p = state.settings.ai_provider;
    const hasKey = Boolean((state.settings.ai_api_key || "").trim());
    if (p === "openai" && hasKey) {
      els.engineDot.classList.add("ai");
      els.engineLabel.textContent = "Гибрид · OpenAI";
    } else if (p === "gemini" && hasKey) {
      els.engineDot.classList.add("ai");
      els.engineLabel.textContent = "Гибрид · Gemini";
    } else {
      els.engineDot.classList.remove("ai");
      els.engineLabel.textContent = "Локальный движок";
    }
  }

  function buildAnalysisConfig() {
    return {
      preset: els.presetSelect.value,
      max_clips: parseInt(els.maxClipsRange.value, 10),
      clip_duration: parseInt(els.clipDurationRange.value, 10),
      ai_provider: state.settings.ai_provider || "local",
      ai_api_key: state.settings.ai_api_key || null,
      ai_prompt: state.settings.ai_prompt || null,
    };
  }

  function formatTime(sec, withTenths = false) {
    const safe = Math.max(0, Number(sec) || 0);
    const m = Math.floor(safe / 60);
    const s = Math.floor(safe % 60);
    const tenths = Math.floor((safe - Math.floor(safe)) * 10);
    const base = `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    return withTenths ? `${base}.${tenths}` : base;
  }

  function showView(view) {
    els.intakeSection.classList.toggle("hidden", view !== "intake");
    els.progressSection.classList.toggle("hidden", view !== "progress");
    els.studioSection.classList.toggle("hidden", view !== "studio");
    els.newVideoBtn.classList.toggle("hidden", view === "intake");
  }

  function showIntakeError(msg) {
    els.intakeErrorText.textContent = msg;
    els.intakeError.classList.remove("hidden");
  }

  function clearIntakeError() {
    els.intakeError.classList.add("hidden");
  }

  function showStudioError(msg) {
    els.studioErrorText.textContent = msg;
    els.studioError.classList.remove("hidden");
  }

  function clearStudioError() {
    els.studioError.classList.add("hidden");
  }

  function stopPolling() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function startPolling(jobId) {
    stopPolling();
    const poll = async () => {
      try {
        const res = await fetch(`/api/jobs/${jobId}`);
        if (!res.ok) throw new Error("Не удалось получить статус задачи");
        const job = await res.json();
        handleJobUpdate(job);
      } catch (err) {
        stopPolling();
        showView("intake");
        showIntakeError(err.message || "Ошибка соединения с сервером");
      }
    };
    poll();
    state.pollTimer = setInterval(poll, 750);
  }

  function handleJobUpdate(job) {
    const prevStatus = state.job ? state.job.status : null;
    state.job = job;

    if (["queued", "downloading", "analyzing", "stitching"].includes(job.status)) {
      showView("progress");
      els.progressTitle.textContent =
        job.status === "stitching" ? "Склеиваю выбранные хайлайты…" : job.title || "Обработка видео…";
      els.progressMsg.textContent = job.message || "Подождите немного…";
      els.progressFill.style.width = `${job.progress || 5}%`;
      els.progressStatus.textContent = job.status.toUpperCase();
      els.progressPct.textContent = `${job.progress || 0}%`;
      return;
    }

    stopPolling();

    if (job.status === "error") {
      if (job.video_url && state.segments.length > 0) {
        showView("studio");
        showStudioError(job.error || job.message || "Произошла ошибка");
      } else {
        showView("intake");
        showIntakeError(job.error || job.message || "Не удалось обработать видео");
      }
      return;
    }

    if (job.status === "ready" || job.status === "done") {
      clearStudioError();
      if (prevStatus !== "stitching" || state.segments.length === 0) {
        state.segments = (job.segments || []).map((s) => ({ ...s }));
      }
      renderStudio(job);
      showView("studio");

      if (job.status === "done" && job.output_url) {
        switchPlayerMode("output");
        if (prevStatus === "stitching") {
          showToast("Готово! Нарезка склеена в Full HD и готова к скачиванию.");
        }
      } else if (prevStatus !== "ready") {
        switchPlayerMode("source");
        showToast(`Найдено ${state.segments.length} лучших моментов!`);
      }
      requestAnimationFrame(drawTimeline);
    }
  }

  function updateSavingsBadge() {
    if (!state.job || !state.job.duration) {
      els.savingsTag.classList.add("hidden");
      return;
    }
    const totalSel = state.segments
      .filter((s) => s.enabled)
      .reduce((acc, s) => acc + Math.max(0, s.end - s.start), 0);
    if (totalSel > 0 && state.job.duration > totalSel) {
      const savedPct = Math.round((1 - totalSel / state.job.duration) * 100);
      els.savingsTag.textContent = `Сжато на ${savedPct}% (${formatTime(totalSel)} вместо ${formatTime(state.job.duration)})`;
      els.savingsTag.classList.remove("hidden");
    } else {
      els.savingsTag.classList.add("hidden");
    }
  }

  function renderStudio(job) {
    els.studioTitle.textContent = job.title || "Видео";
    els.studioDuration.textContent = formatTime(job.duration);
    els.studioResolution.textContent =
      job.width && job.height ? `${job.width}×${job.height}` : "Видео";
    els.studioAnalysisNote.textContent = job.analysis_note || "Анализ завершён";

    const hasOutput = Boolean(job.output_url);
    els.modeOutputBtn.disabled = !hasOutput;
    if (hasOutput) {
      els.downloadBtn.classList.remove("hidden");
      const sep = job.output_url.includes("?") ? "&" : "?";
      els.downloadBtn.href = `${job.output_url}${sep}download=true`;
      els.modeOutputBtn.textContent = job.output_duration
        ? `Готовая нарезка (${formatTime(job.output_duration)})`
        : "Готовая нарезка";
    } else {
      els.downloadBtn.classList.add("hidden");
      els.modeOutputBtn.textContent = "Готовая нарезка";
    }

    renderClipsList();
  }

  function updateVerticalGuide(focusMode) {
    const isVertical = els.aspectSelect.value === "vertical" && state.playerMode === "source";
    els.verticalGuide.classList.toggle("hidden", !isVertical);
    if (!isVertical) return;

    const mode = focusMode || "auto";
    if (mode === "left") {
      els.verticalGuideBox.style.left = "5%";
      els.verticalGuideLabel.textContent = "9:16 Слева";
    } else if (mode === "right") {
      els.verticalGuideBox.style.left = "63.36%";
      els.verticalGuideLabel.textContent = "9:16 Справа";
    } else if (mode === "center") {
      els.verticalGuideBox.style.left = "34.18%";
      els.verticalGuideLabel.textContent = "9:16 Центр";
    } else {
      els.verticalGuideBox.style.left = "34.18%";
      els.verticalGuideLabel.textContent = "9:16 Авто-слежение";
    }
  }

  function switchPlayerMode(mode) {
    if (!state.job) return;
    state.playerMode = mode;
    state.previewSegmentStart = null;
    state.previewSegmentEnd = null;
    state.activeSegmentId = null;
    els.previewPill.classList.add("hidden");
    els.clipProgressBar.classList.add("hidden");

    els.modeSourceBtn.classList.toggle("active", mode === "source");
    els.modeOutputBtn.classList.toggle("active", mode === "output");
    els.timelineBlock.classList.toggle("hidden", mode === "output");
    updateVerticalGuide("auto");

    const targetUrl = mode === "output" ? state.job.output_url : state.job.video_url;
    if (targetUrl && els.videoPlayer.getAttribute("data-src") !== targetUrl) {
      els.videoPlayer.setAttribute("data-src", targetUrl);
      els.videoPlayer.src = targetUrl;
      els.videoPlayer.load();
    }
    if (mode === "source") {
      requestAnimationFrame(drawTimeline);
    }
    highlightActiveClipCard();
  }

  function renderClipsList() {
    const enabled = state.segments.filter((s) => s.enabled);
    const totalSec = enabled.reduce((acc, s) => acc + Math.max(0, s.end - s.start), 0);
    els.clipsSummary.textContent = `${enabled.length} из ${state.segments.length} · ${totalSec.toFixed(1)} сек`;
    els.stitchBtn.disabled = enabled.length === 0;
    updateSavingsBadge();

    const isVertical = els.aspectSelect.value === "vertical";
    els.clipsList.innerHTML = "";
    state.segments.forEach((seg, idx) => {
      if (!seg.focus_mode) seg.focus_mode = "auto";
      const card = document.createElement("div");
      card.className = `clip-item${seg.enabled ? "" : " disabled"}${
        state.activeSegmentId === seg.id ? " active-playing" : ""
      }`;
      card.dataset.id = seg.id;

      const scoreClass = seg.source === "ai" ? "score-badge ai" : "score-badge";
      const dur = Math.max(0, seg.end - seg.start).toFixed(1);

      const focusRowHtml = isVertical
        ? `
        <div class="focus-row">
          <span>Камера для Shorts (9:16):</span>
          <select class="focus-select" data-focus-select>
            <option value="auto" ${seg.focus_mode === "auto" ? "selected" : ""}>Авто-слежение (плавно)</option>
            <option value="left" ${seg.focus_mode === "left" ? "selected" : ""}>Фокус слева</option>
            <option value="center" ${seg.focus_mode === "center" ? "selected" : ""}>Фокус по центру</option>
            <option value="right" ${seg.focus_mode === "right" ? "selected" : ""}>Фокус справа</option>
          </select>
        </div>`
        : "";

      card.innerHTML = `
        <div class="clip-top">
          <div class="clip-check-title">
            <input type="checkbox" class="clip-checkbox" ${seg.enabled ? "checked" : ""} aria-label="Включить фрагмент" />
            <button type="button" class="clip-title-btn" data-action="play" title="Нажми, чтобы посмотреть этот момент">
              <div class="clip-title">${escapeHtml(seg.title)}</div>
              <div class="clip-reason">${escapeHtml(seg.reason)}</div>
            </button>
          </div>
          <span class="${scoreClass}">${Math.round(seg.score)}%</span>
        </div>
        ${focusRowHtml}
        <div class="clip-controls">
          <div class="trim-group">
            <button type="button" class="trim-btn" data-trim="start-minus" title="Начать раньше на 1с">-1с</button>
            <span>${formatTime(seg.start)}</span>
            <button type="button" class="trim-btn" data-trim="start-plus" title="Начать позже на 1с">+1с</button>
            <span>→</span>
            <button type="button" class="trim-btn" data-trim="end-minus" title="Закончить раньше на 1с">-1с</button>
            <span>${formatTime(seg.end)}</span>
            <button type="button" class="trim-btn" data-trim="end-plus" title="Закончить позже на 1с">+1с</button>
            <span style="color: var(--text-muted);">(${dur}с)</span>
          </div>
          <div class="clip-actions">
            <button type="button" class="btn-icon" data-action="play" title="Предпросмотр момента">▶</button>
            <button type="button" class="btn-icon" data-action="up" ${idx === 0 ? "disabled" : ""} title="Выше">↑</button>
            <button type="button" class="btn-icon" data-action="down" ${
              idx === state.segments.length - 1 ? "disabled" : ""
            } title="Ниже">↓</button>
          </div>
        </div>
      `;

      card.querySelector(".clip-checkbox").addEventListener("change", (e) => {
        seg.enabled = e.target.checked;
        renderClipsList();
        drawTimeline();
      });

      const focusSel = card.querySelector("[data-focus-select]");
      if (focusSel) {
        focusSel.addEventListener("change", (e) => {
          seg.focus_mode = e.target.value;
          updateVerticalGuide(seg.focus_mode);
        });
      }

      card.querySelectorAll(".trim-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const maxDur = state.job ? state.job.duration : seg.end + 10;
          const kind = btn.dataset.trim;
          if (kind === "start-minus") seg.start = Math.max(0, +(seg.start - 1).toFixed(2));
          if (kind === "start-plus") seg.start = Math.min(seg.end - 1.5, +(seg.start + 1).toFixed(2));
          if (kind === "end-minus") seg.end = Math.max(seg.start + 1.5, +(seg.end - 1).toFixed(2));
          if (kind === "end-plus") seg.end = Math.min(maxDur, +(seg.end + 1).toFixed(2));
          renderClipsList();
          drawTimeline();
        });
      });

      card.querySelectorAll('[data-action="play"]').forEach((btn) => {
        btn.addEventListener("click", () => {
          playSegmentPreview(seg);
        });
      });

      card.querySelector('[data-action="up"]').addEventListener("click", () => {
        if (idx > 0) {
          [state.segments[idx - 1], state.segments[idx]] = [state.segments[idx], state.segments[idx - 1]];
          renderClipsList();
          drawTimeline();
        }
      });

      card.querySelector('[data-action="down"]').addEventListener("click", () => {
        if (idx < state.segments.length - 1) {
          [state.segments[idx + 1], state.segments[idx]] = [state.segments[idx], state.segments[idx + 1]];
          renderClipsList();
          drawTimeline();
        }
      });

      els.clipsList.appendChild(card);
    });
  }

  function highlightActiveClipCard() {
    els.clipsList.querySelectorAll(".clip-item").forEach((node) => {
      node.classList.toggle("active-playing", node.dataset.id === state.activeSegmentId);
    });
  }

  function playSegmentPreview(seg) {
    if (state.playerMode !== "source") {
      switchPlayerMode("source");
    }
    state.activeSegmentId = seg.id;
    state.previewSegmentStart = seg.start;
    state.previewSegmentEnd = seg.end;
    els.previewPill.textContent = `${seg.title} · ${formatTime(seg.start)} → ${formatTime(seg.end)}`;
    els.previewPill.classList.remove("hidden");
    els.clipProgressBar.classList.remove("hidden");
    els.clipProgressFill.style.width = "0%";
    updateVerticalGuide(seg.focus_mode || "auto");
    highlightActiveClipCard();
    drawTimeline();

    els.videoPlayer.currentTime = seg.start;
    els.videoPlayer.play().catch(() => {});
  }

  function drawTimeline() {
    const canvas = els.timelineCanvas;
    if (!canvas || !state.job || state.playerMode !== "source") return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;

    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);

    const style = getComputedStyle(document.documentElement);
    const accent = style.getPropertyValue("--accent").trim() || "#ff2e88";
    const amber = style.getPropertyValue("--amber").trim() || "#ffd60a";
    const isLight = document.documentElement.getAttribute("data-theme") === "sunny";

    const w = rect.width;
    const h = rect.height;
    const dur = Math.max(0.1, state.job.duration || 1);
    const scores = state.job.timeline_scores || [];

    ctx.fillStyle = isLight ? "#f7e8ef" : "#110d18";
    ctx.fillRect(0, 0, w, h);

    ctx.strokeStyle = isLight ? "rgba(0,0,0,0.06)" : "rgba(255,255,255,0.06)";
    ctx.lineWidth = 1;
    [0.25, 0.5, 0.75].forEach((frac) => {
      const y = Math.round(h * frac) + 0.5;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    });

    state.segments.forEach((seg) => {
      if (!seg.enabled) return;
      const x1 = (seg.start / dur) * w;
      const x2 = (seg.end / dur) * w;
      ctx.save();
      ctx.globalAlpha = state.activeSegmentId === seg.id ? 0.38 : 0.22;
      ctx.fillStyle = accent;
      ctx.fillRect(x1, 0, Math.max(2, x2 - x1), h);
      ctx.restore();

      ctx.fillStyle = accent;
      ctx.fillRect(x1, 0, Math.max(2, x2 - x1), 3.5);
    });

    if (scores.length > 1) {
      ctx.beginPath();
      scores.forEach((val, idx) => {
        const x = (idx / (scores.length - 1)) * w;
        const y = h - 8 - (Math.max(0, Math.min(100, val)) / 100) * (h - 20);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = amber;
      ctx.lineWidth = 2.2;
      ctx.stroke();
    }

    const curr = els.videoPlayer.currentTime || 0;
    const px = Math.max(0, Math.min(w, (curr / dur) * w));
    ctx.strokeStyle = isLight ? "#1a1325" : "#ffffff";
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.moveTo(px, 0);
    ctx.lineTo(px, h);
    ctx.stroke();
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  els.selectAllClipsBtn.addEventListener("click", () => {
    state.segments.forEach((s) => (s.enabled = true));
    renderClipsList();
    drawTimeline();
    showToast("Выбраны все моменты");
  });

  els.selectTop3ClipsBtn.addEventListener("click", () => {
    const topIds = new Set(
      [...state.segments]
        .sort((a, b) => b.score - a.score)
        .slice(0, 3)
        .map((s) => s.id)
    );
    state.segments.forEach((s) => (s.enabled = topIds.has(s.id)));
    renderClipsList();
    drawTimeline();
    showToast("Оставлены только Топ-3 момента");
  });

  els.reverseClipsBtn.addEventListener("click", () => {
    state.segments.reverse();
    renderClipsList();
    drawTimeline();
    showToast("Порядок клипов перевёрнут");
  });

  document.addEventListener("keydown", (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    if (els.studioSection.classList.contains("hidden")) return;
    if (e.code === "Space") {
      e.preventDefault();
      if (els.videoPlayer.paused) els.videoPlayer.play().catch(() => {});
      else els.videoPlayer.pause();
    } else if (e.code === "ArrowRight") {
      els.videoPlayer.currentTime = Math.min(els.videoPlayer.duration || 0, els.videoPlayer.currentTime + 5);
    } else if (e.code === "ArrowLeft") {
      els.videoPlayer.currentTime = Math.max(0, els.videoPlayer.currentTime - 5);
    }
  });

  els.tabYoutube.addEventListener("click", () => {
    els.tabYoutube.classList.add("active");
    els.tabUpload.classList.remove("active");
    els.panelYoutube.classList.remove("hidden");
    els.panelUpload.classList.add("hidden");
  });

  els.tabUpload.addEventListener("click", () => {
    els.tabUpload.classList.add("active");
    els.tabYoutube.classList.remove("active");
    els.panelUpload.classList.remove("hidden");
    els.panelYoutube.classList.add("hidden");
  });

  els.maxClipsRange.addEventListener("input", () => {
    els.maxClipsValue.textContent = els.maxClipsRange.value;
  });

  els.clipDurationRange.addEventListener("input", () => {
    els.clipDurationValue.textContent = `${els.clipDurationRange.value} сек`;
  });

  els.closeIntakeError.addEventListener("click", clearIntakeError);
  els.closeStudioError.addEventListener("click", clearStudioError);

  els.youtubeForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearIntakeError();
    const url = els.youtubeUrlInput.value.trim();
    if (!url) return;

    try {
      const res = await fetch("/api/jobs/youtube", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url,
          config: buildAnalysisConfig(),
          youtube_cookies: state.settings.youtube_cookies || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Ошибка запуска обработки");
      state.segments = [];
      startPolling(data.job_id);
    } catch (err) {
      showIntakeError(err.message);
    }
  });

  async function uploadFile(file) {
    if (!file) return;
    clearIntakeError();
    const formData = new FormData();
    formData.append("file", file);
    formData.append("config_json", JSON.stringify(buildAnalysisConfig()));

    showView("progress");
    els.progressTitle.textContent = file.name;
    els.progressMsg.textContent = "Загружаю файл на сервер…";
    els.progressFill.style.width = "10%";
    els.progressStatus.textContent = "UPLOADING";
    els.progressPct.textContent = "10%";

    try {
      const res = await fetch("/api/jobs/upload", {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Ошибка загрузки файла");
      state.segments = [];
      startPolling(data.job_id);
    } catch (err) {
      showView("intake");
      showIntakeError(err.message);
    }
  }

  els.dropzone.addEventListener("click", () => els.fileInput.click());
  els.fileInput.addEventListener("change", () => {
    if (els.fileInput.files && els.fileInput.files[0]) {
      uploadFile(els.fileInput.files[0]);
      els.fileInput.value = "";
    }
  });

  els.dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    els.dropzone.classList.add("dragover");
  });
  els.dropzone.addEventListener("dragleave", () => {
    els.dropzone.classList.remove("dragover");
  });
  els.dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    els.dropzone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      uploadFile(e.dataTransfer.files[0]);
    }
  });

  els.runDemoBtn.addEventListener("click", async () => {
    clearIntakeError();
    try {
      const res = await fetch("/api/jobs/demo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ config: buildAnalysisConfig() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Ошибка запуска демо");
      state.segments = [];
      startPolling(data.job_id);
    } catch (err) {
      showIntakeError(err.message);
    }
  });

  els.newVideoBtn.addEventListener("click", () => {
    stopPolling();
    els.videoPlayer.pause();
    state.job = null;
    state.segments = [];
    showView("intake");
  });

  els.brandHomeBtn.addEventListener("click", (e) => {
    e.preventDefault();
    stopPolling();
    els.videoPlayer.pause();
    showView("intake");
  });

  els.modeSourceBtn.addEventListener("click", () => switchPlayerMode("source"));
  els.modeOutputBtn.addEventListener("click", () => switchPlayerMode("output"));

  els.aspectSelect.addEventListener("change", () => {
    renderClipsList();
    const active = state.segments.find((s) => s.id === state.activeSegmentId);
    updateVerticalGuide(active ? active.focus_mode : "auto");
  });

  els.videoPlayer.addEventListener("timeupdate", () => {
    const t = els.videoPlayer.currentTime || 0;
    els.currentTimeDisplay.textContent = formatTime(t, true);
    if (state.previewSegmentEnd !== null && state.previewSegmentStart !== null) {
      const span = Math.max(0.1, state.previewSegmentEnd - state.previewSegmentStart);
      const pct = Math.max(0, Math.min(100, ((t - state.previewSegmentStart) / span) * 100));
      els.clipProgressFill.style.width = `${pct.toFixed(1)}%`;
      if (t >= state.previewSegmentEnd) {
        els.videoPlayer.pause();
        state.previewSegmentStart = null;
        state.previewSegmentEnd = null;
        els.previewPill.classList.add("hidden");
        els.clipProgressBar.classList.add("hidden");
      }
    }
    if (state.playerMode === "source") {
      drawTimeline();
    }
  });

  els.timelineCanvas.addEventListener("click", (e) => {
    if (!state.job || state.playerMode !== "source") return;
    const rect = els.timelineCanvas.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    state.previewSegmentStart = null;
    state.previewSegmentEnd = null;
    els.previewPill.classList.add("hidden");
    els.clipProgressBar.classList.add("hidden");
    els.videoPlayer.currentTime = frac * state.job.duration;
    drawTimeline();
  });

  window.addEventListener("resize", () => {
    if (state.playerMode === "source" && state.job) {
      drawTimeline();
    }
  });

  els.reanalyzeBtn.addEventListener("click", async () => {
    if (!state.job) return;
    clearStudioError();
    try {
      const res = await fetch(`/api/jobs/${state.job.job_id}/reanalyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildAnalysisConfig()),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Ошибка повторного анализа");
      state.segments = [];
      startPolling(data.job_id);
    } catch (err) {
      showStudioError(err.message);
    }
  });

  els.stitchBtn.addEventListener("click", async () => {
    if (!state.job) return;
    const selected = state.segments
      .filter((s) => s.enabled)
      .map((s) => ({
        start: s.start,
        end: s.end,
        title: s.title,
        focus_mode: s.focus_mode || "auto",
      }));
    if (selected.length === 0) return;

    clearStudioError();
    els.videoPlayer.pause();

    try {
      const res = await fetch(`/api/jobs/${state.job.job_id}/stitch`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          segments: selected,
          transition: els.transitionSelect.value,
          aspect_ratio: els.aspectSelect.value,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Ошибка запуска склейки");
      startPolling(data.job_id);
    } catch (err) {
      showStudioError(err.message);
    }
  });

  function syncSettingsModalVisibility() {
    const isAi = els.aiProviderSelect.value !== "local";
    els.apiKeyGroup.classList.toggle("hidden", !isAi);
    els.aiPromptGroup.classList.toggle("hidden", !isAi);
  }

  function openSettingsModal() {
    els.aiProviderSelect.value = state.settings.ai_provider || "local";
    els.aiApiKeyInput.value = state.settings.ai_api_key || "";
    els.aiPromptInput.value = state.settings.ai_prompt || "";
    els.youtubeCookiesInput.value = state.settings.youtube_cookies || "";
    syncSettingsModalVisibility();
    els.settingsModal.classList.remove("hidden");
  }

  function closeSettingsModal() {
    els.settingsModal.classList.add("hidden");
  }

  els.openSettingsBtn.addEventListener("click", openSettingsModal);
  els.closeSettingsBtn.addEventListener("click", closeSettingsModal);
  els.cancelSettingsBtn.addEventListener("click", closeSettingsModal);
  els.aiProviderSelect.addEventListener("change", syncSettingsModalVisibility);
  els.settingsModal.addEventListener("click", (e) => {
    if (e.target === els.settingsModal) closeSettingsModal();
  });

  els.saveSettingsBtn.addEventListener("click", () => {
    state.settings = {
      ai_provider: els.aiProviderSelect.value,
      ai_api_key: els.aiApiKeyInput.value.trim(),
      ai_prompt: els.aiPromptInput.value.trim(),
      youtube_cookies: els.youtubeCookiesInput.value.trim(),
    };
    saveSettingsToStorage();
    updateEngineBadge();
    closeSettingsModal();
    showToast("Настройки сохранены");
  });

  function openShareModal() {
    const shareUrl = window.location.origin;
    const shareText = "ClipCut AI — умная нарезка лучших моментов из видео и YouTube в Full HD!";
    els.shareUrlInput.value = shareUrl;
    els.shareTelegram.href = `https://t.me/share/url?url=${encodeURIComponent(shareUrl)}&text=${encodeURIComponent(shareText)}`;
    els.shareWhatsapp.href = `https://wa.me/?text=${encodeURIComponent(shareText + " " + shareUrl)}`;
    els.shareTwitter.href = `https://twitter.com/intent/tweet?text=${encodeURIComponent(shareText)}&url=${encodeURIComponent(shareUrl)}`;

    const isLocal = shareUrl.includes("127.0.0.1") || shareUrl.includes("localhost");
    els.shareLocalHint.classList.toggle("hidden", !isLocal);
    els.shareNativeBtn.classList.toggle("hidden", !navigator.share);
    els.shareModal.classList.remove("hidden");
  }

  function closeShareModal() {
    els.shareModal.classList.add("hidden");
  }

  els.openShareBtn.addEventListener("click", openShareModal);
  els.closeShareBtn.addEventListener("click", closeShareModal);
  els.shareModal.addEventListener("click", (e) => {
    if (e.target === els.shareModal) closeShareModal();
  });

  els.copyShareUrlBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(els.shareUrlInput.value);
      showToast("Ссылка скопирована!");
    } catch (_) {
      els.shareUrlInput.select();
      document.execCommand("copy");
      showToast("Ссылка скопирована!");
    }
  });

  els.shareNativeBtn.addEventListener("click", async () => {
    if (!navigator.share) return;
    try {
      await navigator.share({
        title: "ClipCut AI",
        text: "Умная нарезка лучших моментов из видео и YouTube в Full HD",
        url: window.location.origin,
      });
    } catch (_) {}
  });

  const LANG_KEY = "clipcut_ai_lang_v1";
  const I18N = {
    ru: {
      theme_popart: "Поп-арт",
      theme_tropic: "Тропик",
      theme_sunny: "Солнце",
      share: "Поделиться",
      settings: "Настройки AI",
      newVideo: "+ Новое видео",
      heroTitle: "Вырезай только самые сочные моменты из видео",
      heroSub: "Кидай ссылку на YouTube или загружай ролик с телефона — ClipCut найдёт пики эмоций, плавно наведёт камеру для Shorts 9:16 и склеит всё в Full HD!",
      tabYt: "Ссылка на YouTube",
      tabUp: "Загрузить с ПК / телефона",
      findBtn: "Найти хайлайты ✦",
      urlHint: "Скачивание в 1080p Full HD · анализ звука, динамики сцен и карты «Самые пересматриваемые моменты» YouTube.",
      dropTitle: "Перетащи видео сюда или нажми для выбора",
      dropSub: "MP4, MOV, WebM, MKV · подходит видео прямо из галереи телефона или с ПК",
      presetLabel: "Стиль нарезки",
      clipsCountLabel: "Количество моментов",
      clipLenLabel: "Длина одного клипа",
      demoCallout: "Хочешь сразу проверить магию склейки без ссылки?",
      demoBtn: "Запустить демо-видео",
      f1Title: "Умная плавная камера",
      f1Text: "Камера сама плавно следует за лицами и действием в кадре, либо фиксируется слева, справа и по центру.",
      f2Title: "Максимальное качество",
      f2Text: "Загрузка в 1080p и экспорт через ffmpeg с профилем High (CRF 17) и чистым звуком 192 kbps.",
      f3Title: "Бесплатно + OpenAI / Gemini",
      f3Text: "Находит хайлайты бесплатно локально, а в настройках можно подключить нейросеть по смыслу речи.",
      modeSource: "Исходное видео",
      modeOutput: "Готовая нарезка",
      stitchBtn: "Склеить хайлайты ✦",
      downloadBtn: "Скачать MP4",
      foundTitle: "Найденные моменты",
      reanalyzeBtn: "Пересчитать",
      allBtn: "Все",
      top3Btn: "Только Топ-3",
      reverseBtn: "Перевернуть порядок",
      settingsTitle: "Настройки движка анализа",
      shareTitle: "Поделиться ClipCut AI",
      copyBtn: "Копировать",
      saveBtn: "Сохранить",
      cancelBtn: "Отмена",
      closeBtn: "Закрыть",
    },
    uk: {
      theme_popart: "Поп-арт",
      theme_tropic: "Тропік",
      theme_sunny: "Сонце",
      share: "Поділитися",
      settings: "Налаштування AI",
      newVideo: "+ Нове відео",
      heroTitle: "Вирізай лише найсоковитіші моменти з відео",
      heroSub: "Кидай посилання на YouTube або завантажуй ролик з телефону — ClipCut знайде піки емоцій, плавно наведе камеру для Shorts 9:16 та склеїть усе у Full HD!",
      tabYt: "Посилання на YouTube",
      tabUp: "Завантажити з ПК / телефону",
      findBtn: "Знайти хайлайти ✦",
      urlHint: "Завантаження у 1080p Full HD · аналіз звуку, динаміки сцен та карти «Найпопулярніші моменти» YouTube.",
      dropTitle: "Перетягни відео сюди або натисни для вибору",
      dropSub: "MP4, MOV, WebM, MKV · підходить відео прямо з галереї телефону або з ПК",
      presetLabel: "Стиль нарізки",
      clipsCountLabel: "Кількість моментів",
      clipLenLabel: "Довжина одного кліпу",
      demoCallout: "Хочеш одразу перевірити магію склейки без посилання?",
      demoBtn: "Запустити демо-відео",
      f1Title: "Розумна плавна камера",
      f1Text: "Камера сама плавно стежить за обличчями та дією в кадрі, або фіксується зліва, справа чи по центру.",
      f2Title: "Максимальна якість",
      f2Text: "Завантаження у 1080p та експорт через ffmpeg із профілем High (CRF 17) і чистим звуком 192 kbps.",
      f3Title: "Безкоштовно + OpenAI / Gemini",
      f3Text: "Знаходить хайлайти безкоштовно локально, а в налаштуваннях можна підключити нейромережу.",
      modeSource: "Оригінальне відео",
      modeOutput: "Готова нарізка",
      stitchBtn: "Склеїти хайлайти ✦",
      downloadBtn: "Завантажити MP4",
      foundTitle: "Знайдені моменти",
      reanalyzeBtn: "Перерахувати",
      allBtn: "Усі",
      top3Btn: "Лише Топ-3",
      reverseBtn: "Перевернути порядок",
      settingsTitle: "Налаштування движка аналізу",
      shareTitle: "Поділитися ClipCut AI",
      copyBtn: "Копіювати",
      saveBtn: "Зберегти",
      cancelBtn: "Скасувати",
      closeBtn: "Закрити",
    },
    en: {
      theme_popart: "Pop-Art",
      theme_tropic: "Tropic",
      theme_sunny: "Sunny",
      share: "Share",
      settings: "AI Settings",
      newVideo: "+ New Video",
      heroTitle: "Cut only the juiciest moments from any video",
      heroSub: "Drop a YouTube link or upload from your phone — ClipCut finds peak moments, smoothly reframes for 9:16 Shorts, and exports in Full HD!",
      tabYt: "YouTube Link",
      tabUp: "Upload from PC / Phone",
      findBtn: "Find Highlights ✦",
      urlHint: "Downloads in 1080p Full HD · analyzes audio peaks, scene motion & YouTube Most Replayed heatmap.",
      dropTitle: "Drag & drop your video here or click to browse",
      dropSub: "MP4, MOV, WebM, MKV · works with phone gallery or desktop videos",
      presetLabel: "Editing Style",
      clipsCountLabel: "Number of Clips",
      clipLenLabel: "Clip Duration",
      demoCallout: "Want to test the highlight magic right now without a link?",
      demoBtn: "Try Demo Video",
      f1Title: "Smart Smooth 9:16 Camera",
      f1Text: "Automatically pans smoothly toward faces and action in Shorts mode, or locks left, center, or right.",
      f2Title: "Maximum Full HD Quality",
      f2Text: "1080p download and ffmpeg High-profile export (CRF 17) with crisp 192 kbps audio.",
      f3Title: "Free Local + OpenAI / Gemini",
      f3Text: "Works free out of the box, with optional OpenAI or Gemini semantic selection in settings.",
      modeSource: "Source Video",
      modeOutput: "Highlight Reel",
      stitchBtn: "Stitch Highlights ✦",
      downloadBtn: "Download MP4",
      foundTitle: "Detected Highlights",
      reanalyzeBtn: "Re-analyze",
      allBtn: "All",
      top3Btn: "Top 3 Only",
      reverseBtn: "Reverse Order",
      settingsTitle: "Analysis Engine Settings",
      shareTitle: "Share ClipCut AI",
      copyBtn: "Copy",
      saveBtn: "Save",
      cancelBtn: "Cancel",
      closeBtn: "Close",
    },
  };

  function applyLanguage(lang) {
    const code = I18N[lang] ? lang : "ru";
    const t = I18N[code];
    document.documentElement.lang = code;
    try {
      localStorage.setItem(LANG_KEY, code);
    } catch (_) {}

    document.querySelectorAll("[data-lang-set]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.langSet === code);
    });

    const setText = (sel, val) => {
      const el = document.querySelector(sel);
      if (el && val) el.textContent = val;
    };

    setText('[data-theme-set="popart"]', t.theme_popart);
    setText('[data-theme-set="tropic"]', t.theme_tropic);
    setText('[data-theme-set="sunny"]', t.theme_sunny);
    setText("#openShareBtn", t.share);
    setText("#openSettingsBtn", t.settings);
    setText("#newVideoBtn", t.newVideo);
    setText(".hero-header h1", t.heroTitle);
    setText(".hero-header p", t.heroSub);
    setText("#tabYoutube", t.tabYt);
    setText("#tabUpload", t.tabUp);
    setText("#startYoutubeBtn", t.findBtn);
    setText(".url-hint", t.urlHint);
    setText(".dropzone-title", t.dropTitle);
    setText(".dropzone-sub", t.dropSub);
    setText('label[for="presetSelect"]', t.presetLabel);
    setText('label[for="maxClipsRange"] span:first-child', t.clipsCountLabel);
    setText('label[for="clipDurationRange"] span:first-child', t.clipLenLabel);
    setText(".demo-callout", t.demoCallout);
    setText("#runDemoBtn", t.demoBtn);
    setText(".card-pink h3", t.f1Title);
    setText(".card-pink p", t.f1Text);
    setText(".card-cyan h3", t.f2Title);
    setText(".card-cyan p", t.f2Text);
    setText(".card-yellow h3", t.f3Title);
    setText(".card-yellow p", t.f3Text);
    setText("#modeSourceBtn", t.modeSource);
    if (!state.job?.output_duration) setText("#modeOutputBtn", t.modeOutput);
    setText("#stitchBtn", t.stitchBtn);
    setText("#downloadBtn", t.downloadBtn);
    setText(".clips-header h3", t.foundTitle);
    setText("#reanalyzeBtn", t.reanalyzeBtn);
    setText("#selectAllClipsBtn", t.allBtn);
    setText("#selectTop3ClipsBtn", t.top3Btn);
    setText("#reverseClipsBtn", t.reverseBtn);
    setText("#settingsModalTitle", t.settingsTitle);
    setText("#shareModalTitle", t.shareTitle);
    setText("#copyShareUrlBtn", t.copyBtn);
    setText("#saveSettingsBtn", t.saveBtn);
    setText("#cancelSettingsBtn", t.cancelBtn);
    setText("#closeSettingsBtn", t.closeBtn);
    setText("#closeShareBtn", t.closeBtn);
  }

  document.querySelectorAll("[data-lang-set]").forEach((btn) => {
    btn.addEventListener("click", () => applyLanguage(btn.dataset.langSet));
  });

  applyTheme(localStorage.getItem(THEME_KEY) || "popart");
  applyLanguage(localStorage.getItem(LANG_KEY) || "ru");
  updateEngineBadge();
})();

/**
 * Popup Capture tab: diagram clip steps, and a lesson plan from a page video.
 */
(function (global) {
  "use strict";

  const MindGraphCapturePanel = global.MindGraphCapturePanel || {};

  /**
   * @param {object} opts
   * @param {(key: string, substitutions?: string[]) => string} opts.t
   * @param {HTMLButtonElement} opts.btnStart
   * @param {HTMLElement} opts.statusEl
   * @param {HTMLAnchorElement} opts.linkEl
   * @param {() => Promise<chrome.tabs.Tab | undefined>} opts.getActiveTab
   * @param {() => void} [opts.onCaptureActive]
   * @returns {{ onTabShown: () => void, captureIsActive: () => Promise<boolean> }}
   */
  function initCapturePanel(opts) {
    const { t, btnStart, statusEl, linkEl, getActiveTab, onCaptureActive } = opts;
    const geometry = global.MindGraphCaptureGeometry;
    const progressKey = geometry.CAPTURE_PROGRESS_STORAGE_KEY;
    const progressWrap = document.getElementById("capture-progress-wrap");
    const progressFill = document.getElementById("capture-progress-fill");
    const stepsEl = document.getElementById("capture-steps");
    const videoEl = document.getElementById("capture-video");
    const videoTitleEl = document.getElementById("capture-video-title");
    const videoStatusEl = document.getElementById("capture-video-status");
    const btnVideo = document.getElementById("btn-video-lesson");
    const btnVideoMp4 = document.getElementById("btn-video-mp4");
    const downloadVideoEl = document.getElementById("download-video");
    const downloadVideoTitleEl = document.getElementById("download-video-title");
    const downloadVideoStatusEl = document.getElementById("download-video-status");
    const videoSessionKey = "mindgraphVideoLesson";
    let detectedVideo = null;
    let videoPollTimer = 0;

    function clearLink() {
      linkEl.hidden = true;
      linkEl.removeAttribute("href");
      linkEl.textContent = "";
    }

    /**
     * @param {string} text
     * @param {"ok" | "err" | ""} kind
     */
    function setStatus(text, kind) {
      statusEl.textContent = text;
      statusEl.classList.remove("ok", "err");
      if (kind) {
        statusEl.classList.add(kind);
      }
    }

    /**
     * @param {object | null | undefined} progress
     */
    function renderProgress(progress) {
      if (!progressWrap || !progressFill || !stepsEl) {
        return;
      }
      const stage = progress && typeof progress.stage === "string" ? progress.stage : "";
      const stages = geometry.CAPTURE_PROGRESS_STAGES;
      const known = stages.indexOf(stage) >= 0 || stage === "done";
      if (!progress || !known) {
        progressWrap.hidden = true;
        progressFill.style.width = "0%";
        progressFill.classList.remove("is-active");
        stepsEl.replaceChildren();
        return;
      }
      const outcome = progress.outcome === "ok" || progress.outcome === "error" ? progress.outcome : "";
      const currentIndex = stages.indexOf(stage);
      progressWrap.hidden = false;
      stepsEl.replaceChildren();
      stages.forEach((name, index) => {
        const item = document.createElement("li");
        const messageKey = geometry.CAPTURE_STAGE_MESSAGE_KEYS[name];
        item.textContent = messageKey ? t(messageKey) : name;
        if (stage === "done" || outcome === "ok" || (currentIndex >= 0 && index < currentIndex)) {
          item.className = "is-done";
        } else if (outcome === "error" && index === currentIndex) {
          item.className = "is-error";
        } else if (index === currentIndex && progress.active === true) {
          item.className = "is-current";
        }
        stepsEl.appendChild(item);
      });
      progressFill.style.width = `${geometry.captureStagePercent(stage === "done" ? "done" : stage)}%`;
      progressFill.classList.toggle("is-active", progress.active === true);
      btnStart.disabled = progress.active === true;
      if (outcome === "ok" && progress.url) {
        const topic = progress.topic || "Diagram";
        setStatus(progress.message || t("captureSaved", [topic]), "ok");
        linkEl.hidden = false;
        linkEl.href = progress.url;
        linkEl.textContent = t("linkOpenCapturedDiagram");
        return;
      }
      clearLink();
      if (outcome === "error") {
        setStatus(progress.message || t(progress.error || "captureFailed"), "err");
        return;
      }
      if (progress.active === true) {
        const messageKey = geometry.CAPTURE_STAGE_MESSAGE_KEYS[stage];
        setStatus(messageKey ? t(messageKey) : "", "");
      }
    }

    async function readProgress() {
      if (!chrome.storage || !chrome.storage.session) {
        return null;
      }
      const stored = await chrome.storage.session.get(progressKey);
      const progress = stored[progressKey];
      if (!progress || typeof progress !== "object") {
        return null;
      }
      return progress;
    }

    async function refreshResult() {
      renderProgress(await readProgress());
    }

    /**
     * @param {string} text
     * @param {"ok" | "err" | "is-loading" | ""} kind
     */
    function setVideoStatus(text, kind) {
      if (!videoStatusEl) {
        return;
      }
      videoStatusEl.textContent = text;
      videoStatusEl.classList.remove("ok", "err", "is-loading");
      if (kind) {
        videoStatusEl.classList.add(kind);
      }
    }

    /**
     * @returns {Promise<object | null>}
     */
    async function readVideo() {
      if (!chrome.storage || !chrome.storage.session) {
        return null;
      }
      const stored = await chrome.storage.session.get(videoSessionKey);
      const record = stored[videoSessionKey];
      return record && typeof record === "object" ? record : null;
    }

    /**
     * @param {object | null | undefined} record
     * @returns {boolean}
     */
    function sameVideoPage(record) {
      if (!record || !detectedVideo) {
        return false;
      }
      return Boolean(record.pageUrl && detectedVideo.pageUrl && record.pageUrl === detectedVideo.pageUrl);
    }

    const VIDEO_STEPS = [
      ["reading", "videoLessonReading"],
      ["downloading", "videoLessonDownloading"],
      ["extracting", "videoLessonExtracting"],
      ["uploading", "videoLessonUploading"],
      ["transcribing", "videoLessonTranscribing"],
      ["writing", "videoLessonWriting"],
      ["saving", "videoLessonSaving"],
    ];

    /**
     * @param {string} stage
     * @returns {string}
     */
    function videoStepText(stage, record) {
      const total = VIDEO_STEPS.length;
      if (stage === "done") {
        return `${t("videoLessonComplete")} ${total}/${total}`;
      }
      const index = VIDEO_STEPS.findIndex((item) => item[0] === stage);
      if (index < 0) {
        return "";
      }
      let text = `${t(VIDEO_STEPS[index][1])} ${index + 1}/${total}`;
      if (stage === "downloading" && record && record.received > 0) {
        const parts = [];
        const rate = Number(record.speed) || 0;
        if (rate > 0) {
          const kb = rate / 1024;
          parts.push(kb >= 1024 ? `${(kb / 1024).toFixed(1)} MB/s` : `${Math.max(1, Math.round(kb))} KB/s`);
        }
        if (record.total > 0) {
          parts.push(`${Math.min(100, Math.round((record.received / record.total) * 100))}%`);
        }
        if (parts.length) {
          text += ` ${parts.join(", ")}`;
        }
      }
      return text;
    }

    /**
     * @param {object | null | undefined} record
     */
    function applyVideoStage(record) {
      if (!record || !record.stage) {
        setVideoStatus("", "");
        return;
      }
      if (record.stage === "error" || (record.stage === "done" && record.error)) {
        setVideoStatus(t(record.error || "videoLessonFailed"), "err");
        return;
      }
      if (record.stage === "done" && record.downloaded === true) {
        setVideoStatus(videoStepText("done"), "ok");
        return;
      }
      const text = videoStepText(record.stage, record);
      setVideoStatus(text, text ? "is-loading" : "");
    }

    /**
     * @param {object | null | undefined} record
     */
    function renderVideo(record) {
      if (!videoEl) {
        return;
      }
      const pinned = new URLSearchParams(location.search).get("capture") === "1";
      const active = Boolean(record && record.active === true);
      const showRecord = Boolean(record && (pinned || active || sameVideoPage(record)));
      const showDetected = Boolean(detectedVideo && detectedVideo.found);
      if (!showRecord && !showDetected) {
        videoEl.hidden = true;
        if (btnVideo) {
          btnVideo.disabled = false;
        }
        return;
      }
      videoEl.hidden = false;
      const title =
        (active && record && record.title) ||
        (detectedVideo && detectedVideo.title) ||
        (record && record.title) ||
        "";
      if (videoTitleEl) {
        videoTitleEl.textContent = title;
      }
      if (btnVideo) {
        btnVideo.disabled = active;
      }
      if (active || pinned || sameVideoPage(record)) {
        applyVideoStage(record);
        return;
      }
      setVideoStatus("", "");
    }

    function setDownloadStatus(text, kind) {
      if (!downloadVideoStatusEl) {
        return;
      }
      downloadVideoStatusEl.textContent = text;
      downloadVideoStatusEl.className = kind ? `status ${kind}` : "status";
    }

    function renderDownloadVideo() {
      if (!downloadVideoEl) {
        return;
      }
      const show = Boolean(detectedVideo && detectedVideo.downloadable);
      const pageUrl = show ? detectedVideo.pageUrl || "" : "";
      if (downloadVideoEl.dataset.page !== pageUrl) {
        setDownloadStatus("", "");
        downloadVideoEl.dataset.page = pageUrl;
      }
      downloadVideoEl.hidden = !show;
      const unsupported = document.getElementById("download-unsupported");
      if (unsupported && show) {
        unsupported.hidden = true;
      }
      if (downloadVideoTitleEl) {
        downloadVideoTitleEl.textContent = show ? detectedVideo.title || "" : "";
      }
    }

    function stopVideoPoll() {
      if (!videoPollTimer) {
        return;
      }
      window.clearInterval(videoPollTimer);
      videoPollTimer = 0;
    }

    async function pollVideoOnce() {
      let response;
      try {
        response = await chrome.runtime.sendMessage({ type: "POLL_VIDEO_LESSON" });
      } catch (err) {
        console.info("[MindGraph] video poll", err && err.message);
        return;
      }
      if (!response) {
        return;
      }
      renderVideo(response);
      if (response.active !== true) {
        stopVideoPoll();
      }
    }

    function ensureVideoPoll() {
      if (videoPollTimer) {
        return;
      }
      videoPollTimer = window.setInterval(() => {
        void pollVideoOnce();
      }, 2000);
    }

    async function detectVideo() {
      const record = await readVideo();
      if (record && record.active === true) {
        ensureVideoPoll();
      }
      let tab;
      try {
        tab = await getActiveTab();
      } catch (err) {
        console.info("[MindGraph] video tab", err && err.message);
        detectedVideo = null;
        renderVideo(record);
        renderDownloadVideo();
        return;
      }
      if (!tab || !tab.id || global.MindGraphShared.isRestrictedTabUrl(tab.url)) {
        detectedVideo = null;
        renderVideo(record);
        renderDownloadVideo();
        return;
      }
      let response;
      try {
        response = await chrome.runtime.sendMessage({ type: "DETECT_PAGE_VIDEO", tabId: tab.id });
      } catch (err) {
        console.info("[MindGraph] video detect", err && err.message);
        renderVideo(record);
        renderDownloadVideo();
        return;
      }
      if (response && (response.found || response.downloadable)) {
        detectedVideo = {
          found: Boolean(response.found),
          downloadable: Boolean(response.downloadable),
          title: response.title || "",
          pageUrl: tab.url || response.pageUrl || "",
        };
      } else {
        detectedVideo = null;
      }
      renderVideo(record);
      renderDownloadVideo();
    }

    if (chrome.storage && chrome.storage.onChanged) {
      chrome.storage.onChanged.addListener((changes, area) => {
        if (area !== "session") {
          return;
        }
        if (changes[progressKey]) {
          const progress = changes[progressKey].newValue;
          renderProgress(progress);
          if (progress && progress.active === true && progress.stage === "selected" && onCaptureActive) {
            onCaptureActive();
          }
        }
        if (changes[videoSessionKey]) {
          const record = changes[videoSessionKey].newValue;
          renderVideo(record && typeof record === "object" ? record : null);
          if (record && record.active === true) {
            ensureVideoPoll();
          }
        }
      });
    }

    linkEl.addEventListener("click", (event) => {
      event.preventDefault();
      const url = linkEl.href || "";
      if (url.startsWith("http://") || url.startsWith("https://")) {
        void chrome.tabs.create({ url, active: true });
      }
    });

    btnStart.addEventListener("click", () => {
      void (async () => {
        btnStart.disabled = true;
        clearLink();
        setStatus("", "");
        let tab;
        try {
          tab = await getActiveTab();
        } catch (err) {
          console.error("[MindGraph] capture tab", err);
          setStatus(t("errNoTab"), "err");
          btnStart.disabled = false;
          return;
        }
        if (!tab || !tab.id) {
          setStatus(t("errNoTab"), "err");
          btnStart.disabled = false;
          return;
        }
        if (global.MindGraphShared.isRestrictedTabUrl(tab.url)) {
          setStatus(t("captureRestricted"), "err");
          btnStart.disabled = false;
          return;
        }
        await global.MindGraphShared.pingServiceWorker();
        let response;
        try {
          response = await chrome.runtime.sendMessage({
            type: "START_DIAGRAM_CAPTURE",
            tabId: tab.id,
          });
        } catch (err) {
          console.error("[MindGraph] capture start", err);
          setStatus(t("captureFailed"), "err");
          btnStart.disabled = false;
          return;
        }
        if (!response || !response.ok) {
          const key = response && response.error ? response.error : "captureFailed";
          setStatus(t(key), "err");
          btnStart.disabled = false;
          return;
        }
        window.close();
      })();
    });

    if (btnVideoMp4) {
      btnVideoMp4.addEventListener("click", () => {
        void (async () => {
          btnVideoMp4.disabled = true;
          setDownloadStatus(t("videoMp4Reading"), "is-loading");
          let tab;
          try {
            tab = await getActiveTab();
          } catch (err) {
            console.error("[MindGraph] video mp4 tab", err);
            setDownloadStatus(t("errNoTab"), "err");
            btnVideoMp4.disabled = false;
            return;
          }
          if (!tab || !tab.id) {
            setDownloadStatus(t("errNoTab"), "err");
            btnVideoMp4.disabled = false;
            return;
          }
          await global.MindGraphShared.pingServiceWorker();
          let response;
          try {
            response = await chrome.runtime.sendMessage({
              type: "SAVE_PAGE_VIDEO",
              tabId: tab.id,
            });
          } catch (err) {
            console.error("[MindGraph] video mp4", err);
            setDownloadStatus(t("videoMp4Failed"), "err");
            btnVideoMp4.disabled = false;
            return;
          }
          if (!response || !response.ok) {
            const key = response && response.error ? response.error : "videoMp4Failed";
            setDownloadStatus(t(key), "err");
            btnVideoMp4.disabled = false;
            return;
          }
          setDownloadStatus(t("videoMp4Saved"), "ok");
          btnVideoMp4.disabled = false;
        })();
      });
    }

    if (btnVideo) {
      btnVideo.addEventListener("click", () => {
        void (async () => {
          btnVideo.disabled = true;
          applyVideoStage({ active: true, stage: "reading", step: "reading", error: "" });
          let tab;
          try {
            if (new URLSearchParams(location.search).get("capture") === "1") {
              const tabs = await chrome.tabs.query({ active: true, windowType: "normal" });
              const record = await readVideo();
              tab =
                tabs.find((item) => record && record.pageUrl && item.url === record.pageUrl) ||
                tabs[0] ||
                null;
            } else {
              tab = await getActiveTab();
            }
          } catch (err) {
            console.error("[MindGraph] video tab", err);
            setVideoStatus(t("errNoTab"), "err");
            btnVideo.disabled = false;
            return;
          }
          if (!tab || !tab.id) {
            setVideoStatus(t("errNoTab"), "err");
            btnVideo.disabled = false;
            return;
          }
          await global.MindGraphShared.pingServiceWorker();
          let response;
          try {
            response = await chrome.runtime.sendMessage({
              type: "START_VIDEO_LESSON",
              tabId: tab.id,
            });
          } catch (err) {
            console.error("[MindGraph] video lesson", err);
            const record = await readVideo();
            if (record && record.stage) {
              applyVideoStage(record);
            } else {
              setVideoStatus(t("videoLessonFailed"), "err");
            }
            btnVideo.disabled = Boolean(record && record.active === true);
            return;
          }
          if (!response || !response.ok) {
            const key = response && response.error ? response.error : "videoLessonFailed";
            const record = await readVideo();
            if (record && (record.stage || record.error)) {
              applyVideoStage(record);
              if (!record.error) {
                setVideoStatus(t(key), "err");
              }
            } else {
              setVideoStatus(t(key), "err");
            }
            btnVideo.disabled = key === "errJobAlreadyRunning" || Boolean(record && record.active === true);
            if (key === "errJobAlreadyRunning") {
              ensureVideoPoll();
            }
            return;
          }
          ensureVideoPoll();
          void pollVideoOnce();
        })();
      });
    }

    void (async () => {
      const record = await readVideo();
      if (record && record.active === true && onCaptureActive) {
        onCaptureActive();
        ensureVideoPoll();
      }
    })();

    return {
      onTabShown() {
        void refreshResult();
        void detectVideo();
      },
      onDownloadShown() {
        void detectVideo();
      },
      async captureIsActive() {
        const progress = await readProgress();
        return geometry.shouldFocusCaptureTab(progress, false);
      },
    };
  }

  MindGraphCapturePanel.initCapturePanel = initCapturePanel;
  global.MindGraphCapturePanel = MindGraphCapturePanel;
})(typeof self !== "undefined" ? self : globalThis);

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
    const clipStatus = global.MindGraphVideoDownloadStatus;
    const clipKey = clipStatus ? clipStatus.STORAGE_KEY : "mindgraphVideoMp4";
    let detectedVideo = null;
    let videoPollTimer = 0;
    let mp4Active = false;
    let clipWatch = false;
    let clipSawActive = false;
    let clipView = 0;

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
      if (progress && progress.purpose === "seminar") {
        progressWrap.hidden = true;
        progressFill.style.width = "0%";
        progressFill.classList.remove("is-active");
        stepsEl.replaceChildren();
        btnStart.disabled = progress.active === true;
        const outcome = progress.outcome === "ok" || progress.outcome === "error" ? progress.outcome : "";
        if (outcome === "error") {
          clearLink();
          setStatus(t(progress.error || "seminarSendFailed"), "err");
          return;
        }
        if (outcome === "ok") {
          clearLink();
          setStatus(progress.message || t("seminarSendDone"), "ok");
          return;
        }
        if (progress.active === true) {
          clearLink();
          setStatus(t("seminarSendWorking"), "");
        }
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
        const topic = typeof progress.topic === "string" ? progress.topic.trim() : "";
        setStatus(t("captureSaved", [topic || "…"]), "ok");
        linkEl.hidden = false;
        linkEl.href = progress.url;
        linkEl.textContent = t("linkOpenCapturedDiagram");
        return;
      }
      if (outcome === "ok" && progress.message) {
        clearLink();
        setStatus(progress.message, "ok");
        return;
      }
      clearLink();
      if (outcome === "error") {
        setStatus(t(progress.error || "captureFailed"), "err");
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
      if (stage === "downloading" && record && clipStatus) {
        const extra = clipStatus.formatClipProgress({
          active: true,
          received: record.received,
          total: record.total,
          speed: record.speed,
        });
        if (extra) {
          text += ` ${extra}`;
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
      const show = Boolean((detectedVideo && detectedVideo.downloadable) || mp4Active);
      const pageUrl = detectedVideo && detectedVideo.pageUrl ? detectedVideo.pageUrl : "";
      if (downloadVideoEl.dataset.page !== pageUrl) {
        if (!mp4Active) {
          setDownloadStatus("", "");
        }
        downloadVideoEl.dataset.page = pageUrl;
      }
      downloadVideoEl.hidden = !show;
      const unsupported = document.getElementById("download-unsupported");
      if (unsupported && show) {
        unsupported.hidden = true;
      }
      if (downloadVideoTitleEl && (!show || (detectedVideo && detectedVideo.title))) {
        downloadVideoTitleEl.textContent = show && detectedVideo ? detectedVideo.title || "" : "";
      }
      void syncClipProgress();
    }

    /**
     * @param {object | null | undefined} record
     * @param {boolean} [fromSync]
     */
    function applyClipRecord(record, fromSync) {
      if (!clipStatus || !record || typeof record !== "object") {
        return;
      }
      if (record.active === true) {
        const at = Number(record.at) || 0;
        if (!at || Date.now() - at > 10 * 60 * 1000) {
          return;
        }
        if (!fromSync && !clipWatch && !mp4Active) {
          return;
        }
        mp4Active = true;
        clipWatch = true;
        clipSawActive = true;
        if (btnVideoMp4) {
          btnVideoMp4.disabled = true;
        }
        const text = clipStatus.formatClipProgress(record);
        if (text) {
          setDownloadStatus(text, "is-loading");
        }
        return;
      }
      if (record.done === true) {
        const finishedAt = Number(record.at) || 0;
        if (!finishedAt || Date.now() - finishedAt > 30 * 60 * 1000) {
          return;
        }
        mp4Active = false;
        clipWatch = false;
        clipSawActive = false;
        if (btnVideoMp4) {
          btnVideoMp4.disabled = false;
        }
        setDownloadStatus(t("videoMp4Saved"), "ok");
      }
    }

    let clipPrime = null;

    function primeClip() {
      if (!clipPrime) {
        clipPrime = (async () => {
          if (!chrome.storage || !chrome.storage.session) {
            return;
          }
          try {
            const stored = await chrome.storage.session.get(clipKey);
            const record = stored[clipKey];
            if (record && typeof record === "object") {
              applyClipRecord(record, true);
            }
          } catch (err) {
            console.info("[MindGraph] video mp4 progress", err && err.message);
          }
        })();
      }
      return clipPrime;
    }

    async function syncClipProgress() {
      const view = clipView;
      if (!chrome.storage || !chrome.storage.session) {
        return;
      }
      let stored;
      try {
        stored = await chrome.storage.session.get(clipKey);
      } catch (err) {
        console.info("[MindGraph] video mp4 progress", err && err.message);
        return;
      }
      if (view !== clipView) {
        return;
      }
      const record = stored[clipKey];
      if (record && typeof record === "object") {
        applyClipRecord(record, true);
      }
    }

    /**
     * @param {string} text
     * @param {"ok" | "err" | "is-loading" | ""} kind
     */
    function finishClipClick(text, kind) {
      clipView += 1;
      clipWatch = false;
      mp4Active = false;
      clipSawActive = false;
      if (btnVideoMp4) {
        btnVideoMp4.disabled = false;
      }
      setDownloadStatus(text, kind);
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
      await primeClip();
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
        if (changes[clipKey]) {
          const clip = changes[clipKey].newValue;
          if (clip && typeof clip === "object") {
            applyClipRecord(clip, false);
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
          clipView += 1;
          clipWatch = true;
          clipSawActive = false;
          mp4Active = true;
          setDownloadStatus(t("videoMp4Reading"), "is-loading");
          let tab;
          try {
            tab = await getActiveTab();
          } catch (err) {
            console.error("[MindGraph] video mp4 tab", err);
            finishClipClick(t("errNoTab"), "err");
            return;
          }
          if (!tab || !tab.id) {
            finishClipClick(t("errNoTab"), "err");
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
            finishClipClick(t("videoMp4Failed"), "err");
            return;
          }
          if (!response || !response.ok) {
            const key = response && response.error ? response.error : "videoMp4Failed";
            finishClipClick(t(key), "err");
            return;
          }
          finishClipClick(t("videoMp4Saved"), "ok");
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
        if (global.MindGraphSeminarSend && typeof global.MindGraphSeminarSend.onTabShown === "function") {
          global.MindGraphSeminarSend.onTabShown();
        }
      },
      onDownloadShown() {
        void detectVideo();
      },
      async captureIsActive() {
        const progress = await readProgress();
        return geometry.shouldFocusCaptureTab(progress, false);
      },
      async lessonIsActive() {
        const record = await readVideo();
        return Boolean(record && record.active === true);
      },
      async clipIsActive() {
        await primeClip();
        return mp4Active;
      },
    };
  }

  MindGraphCapturePanel.initCapturePanel = initCapturePanel;
  global.MindGraphCapturePanel = MindGraphCapturePanel;
})(typeof self !== "undefined" ? self : globalThis);

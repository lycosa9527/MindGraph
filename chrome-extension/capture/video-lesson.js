/** Capture-tab video lesson: download the audio, upload it, and save the docx. */
(function (global) {
  "use strict";

  const MindGraphVideoLesson = global.MindGraphVideoLesson || {};
  const STORAGE_KEY = "mindgraphVideoLesson";
  const STALE_MS = {
    reading: 3 * 60 * 1000,
    downloading: 10 * 60 * 1000,
    extracting: 3 * 60 * 1000,
    uploading: 3 * 60 * 1000,
    transcribing: 35 * 60 * 1000,
    writing: 5 * 60 * 1000,
    saving: 2 * 60 * 1000,
    done: 3 * 60 * 1000,
  };
  let pollInFlight = false;
  let lessonRunning = false;

  /**
   * @param {unknown} value
   * @returns {string}
   */
  function acceptedAudioUrl(value) {
    if (typeof value !== "string") {
      return "";
    }
    const text = value.trim();
    if (!text || text.length > 20000) {
      return "";
    }
    if (text.startsWith("https://") || text.startsWith("http://")) {
      return text;
    }
    return "";
  }

  /**
   * @param {string} detail
   * @param {number} status
   * @returns {string}
   */
  function errorKeyForVideo(detail, status) {
    const code = String(detail || "").trim();
    const known = {
      ffmpeg_required: "videoLessonFfmpeg",
      ffmpeg_failed: "videoLessonUnreadable",
      not_audio: "videoLessonUnreadable",
      audio_unreadable: "videoLessonUnreadable",
      empty_audio: "videoLessonNoAudio",
      audio_too_large: "videoLessonTooLarge",
      asr_failed: "videoLessonTranscribeFailed",
      empty_transcript: "videoLessonTranscribeFailed",
      redis_unavailable: "errServiceUnavailable",
      save_failed: "errServiceUnavailable",
    };
    if (known[code]) {
      return known[code];
    }
    if (status === 429) {
      return "errRateLimit";
    }
    if (status === 401 || status === 403) {
      return "errSettingsIncomplete";
    }
    if (status === 413) {
      return "videoLessonTooLarge";
    }
    if (status === 503) {
      return "errServiceUnavailable";
    }
    return "videoLessonFailed";
  }

  /**
   * @param {object} session
   * @returns {string}
   */
  function staleError(session) {
    if (session.stage === "done") {
      return session.error || "errDownloadPrepare";
    }
    return "videoLessonTimeout";
  }

  /**
   * @param {string} title
   * @returns {string}
   */
  function lessonFilename(title) {
    const cleaned = String(title || "lesson")
      .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_")
      .trim();
    const base = cleaned.slice(0, 60) || "lesson";
    return `${base}.docx`;
  }

  /**
   * @returns {Promise<object | null>}
   */
  async function readSession() {
    const stored = await chrome.storage.session.get(STORAGE_KEY);
    const value = stored[STORAGE_KEY];
    return value && typeof value === "object" ? value : null;
  }

  /**
   * @param {object} patch
   * @returns {Promise<object>}
   */
  async function publish(patch) {
    const current = (await readSession()) || {};
    const next = {
      active: current.active === true,
      stage: current.stage || "",
      error: current.error || "",
      jobId: current.jobId || "",
      title: current.title || "",
      pageUrl: current.pageUrl || "",
      downloaded: current.downloaded === true,
      step: current.step || "",
      at: current.at || Date.now(),
    };
    Object.keys(patch).forEach((key) => {
      next[key] = patch[key];
    });
    if (next.stage === "done") {
      next.step = "saving";
    } else if (next.stage === "error") {
      next.step = next.step || "reading";
    } else if (next.stage) {
      next.step = next.stage;
    }
    if (patch.stage && patch.stage !== current.stage) {
      next.at = Date.now();
    }
    await chrome.storage.session.set({ [STORAGE_KEY]: next });
    if (global.MindGraphVideoNotify) {
      await global.MindGraphVideoNotify.notify(current, next);
    }
    return next;
  }

  /**
   * @param {object | null} session
   * @returns {boolean}
   */
  function isStale(session) {
    if (!session || session.active !== true) {
      return false;
    }
    const limit = STALE_MS[session.stage] || STALE_MS.reading;
    const at = Number(session.at) || 0;
    return at > 0 && Date.now() - at > limit;
  }

  /**
   * @returns {Promise<object | null>}
   */
  async function loadSettings() {
    const settings = await chrome.storage.local.get([
      "baseUrl",
      "baseUrlPresetId",
      "account",
      "token",
      "saveAs",
    ]);
    const resolved = global.MindGraphShared.resolveMindGraphSettings(settings);
    const account = (settings.account || "").trim();
    const token = (settings.token || "").trim();
    if (!resolved.baseUrl || !account || !token) {
      return null;
    }
    return {
      baseUrl: resolved.baseUrl,
      account,
      token,
      saveAs: Boolean(settings.saveAs),
    };
  }

  /**
   * @returns {Promise<string>}
   */
  async function promptLanguage() {
    if (global.MindGraphCapture && global.MindGraphCapture.resolvePromptLanguage) {
      return global.MindGraphCapture.resolvePromptLanguage();
    }
    return "zh";
  }

  /**
   * @param {number} tabId
   * @param {boolean} [refreshAudio]
   * @returns {Promise<object | null>}
   */
  async function probeTab(tabId, refreshAudio = false) {
    try {
      await chrome.scripting.executeScript({
        target: { tabId },
        world: "MAIN",
        files: [
          "capture/video-platform-url.js",
          "capture/video-youtube.js",
          "capture/video-byte.js",
          "capture/video-bilibili.js",
          "capture/video-platforms.js",
          "capture/video-common.js",
          "capture/video-media.js",
          "capture/video-codec.js",
          "capture/video-probe.js",
        ],
      });
      const injected = await chrome.scripting.executeScript({
        target: { tabId },
        world: "MAIN",
        args: [refreshAudio],
        func: async (refresh) => {
          const api = globalThis.MindGraphVideoProbe;
          const root = document.documentElement;
          if (api && typeof api.collectPageVideoAsync === "function") {
            const payload = await api.collectPageVideoAsync(refresh);
            if (root) {
              root.removeAttribute("data-mg-video");
            }
            return JSON.stringify(payload || "");
          }
          const raw = root ? root.getAttribute("data-mg-video") || "" : "";
          if (root) {
            root.removeAttribute("data-mg-video");
          }
          return raw;
        },
      });
      const raw = injected && injected[0] ? injected[0].result : "";
      const parsed = JSON.parse(String(raw || ""));
      if (!parsed || typeof parsed !== "object") {
        return null;
      }
      const ready = {
        found: Boolean(parsed.found),
        title: typeof parsed.title === "string" ? parsed.title.slice(0, 200) : "",
        audioUrl: acceptedAudioUrl(parsed.audioUrl),
        pageUrl: typeof parsed.pageUrl === "string" ? parsed.pageUrl.slice(0, 2000) : "",
        saveKind: parsed.saveKind === "dash" || parsed.saveKind === "hls" || parsed.saveKind === "file" ? parsed.saveKind : "",
        saveVideoUrl: acceptedAudioUrl(parsed.saveVideoUrl),
        saveAudioUrl: acceptedAudioUrl(parsed.saveAudioUrl),
        downloadable: Boolean(parsed.downloadable),
        codecCandidates: (Array.isArray(parsed.codecCandidates) ? parsed.codecCandidates : [])
          .map((item) => acceptedAudioUrl(item))
          .filter(Boolean)
          .slice(0, 6),
      };
      if (parsed.separateTracks === true) {
        // Never promote an isolated DASH video or a generic codec match to audio.
        ready.audioCandidates = (Array.isArray(parsed.audioCandidates) ? parsed.audioCandidates : [])
          .slice(0, 6)
          .map(acceptedAudioUrl)
          .filter(Boolean);
        return ready;
      }
      if (!ready.saveVideoUrl && global.MindGraphVideoCommon) {
        const extra = await global.MindGraphVideoCommon.collectFromPage(ready.pageUrl);
        if (extra && extra.saveVideoUrl) {
          ready.saveVideoUrl = acceptedAudioUrl(extra.saveVideoUrl);
          ready.saveKind = extra.saveKind === "hls" ? "hls" : "file";
          ready.found = true;
        }
      }
      if (!ready.saveVideoUrl && global.MindGraphVideoCodec) {
        const picked = await global.MindGraphVideoCodec.resolveCandidates(ready.codecCandidates, ready.pageUrl);
        if (picked) {
          ready.saveVideoUrl = acceptedAudioUrl(picked.url);
          ready.saveKind = picked.saveKind === "hls" ? "hls" : "file";
          ready.found = true;
        }
      }
      let result = ready;
      if (typeof global.MindGraphVideoProbe.resolveLessonMedia === "function") {
        result = await global.MindGraphVideoProbe.resolveLessonMedia(ready);
      }
      if (result) {
        if (!result.audioUrl) {
          result.audioUrl = result.saveAudioUrl || result.saveVideoUrl || "";
        }
        if (result.audioUrl) {
          result.found = true;
        }
        result.downloadable = Boolean(result.saveVideoUrl);
      }
      return result;
    } catch (err) {
      console.info("[MindGraph] video probe", err && err.message);
      return null;
    }
  }

  /**
   * @param {Blob} blob
   * @param {string} title
   * @param {string} language
   * @param {object} settings
   * @param {"transcript" | undefined} [purpose]
   * @returns {Promise<{ ok: boolean, error?: string, jobId?: string }>}
   */
  async function uploadAudio(blob, title, language, settings, purpose) {
    const form = new FormData();
    form.append("file", blob, "lesson-audio.bin");
    form.append("language", language || "zh");
    form.append("page_title", title.slice(0, 200));
    if (purpose === "transcript") {
      form.append("purpose", "transcript");
    }
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), global.MindGraphShared.FETCH_TIMEOUT_MS);
    try {
      const res = await fetch(
        `${settings.baseUrl}/api/extension/video_teaching_design`,
        global.MindGraphShared.mgatFetchInit({
          method: "POST",
          signal: controller.signal,
          headers: {
            Authorization: `Bearer ${settings.token}`,
            "X-MG-Account": settings.account,
            "X-MG-Client": global.MindGraphShared.mgClientHeader(),
            "X-Request-Id": global.MindGraphShared.newRequestId(),
          },
          body: form,
        }),
      );
      if (!res.ok) {
        const detail = await global.MindGraphShared.parseErrorDetailFromResponse(res);
        return { ok: false, error: errorKeyForVideo(detail, res.status) };
      }
      const body = await res.json();
      const jobId = body && typeof body.job_id === "string" ? body.job_id : "";
      if (!jobId) {
        return { ok: false, error: "videoLessonFailed" };
      }
      return { ok: true, jobId };
    } catch (err) {
      if (err && err.name === "AbortError") {
        return { ok: false, error: "errFetchTimeout" };
      }
      console.error("[MindGraph] video upload", err);
      return { ok: false, error: "videoLessonFailed" };
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * @param {object} settings
   * @param {string} jobId
   * @param {string} title
   * @returns {Promise<boolean>}
   */
  async function downloadDocx(settings, jobId, title) {
    const res = await fetch(
      `${settings.baseUrl}/api/extension/video_teaching_design/${jobId}/docx`,
      global.MindGraphShared.mgatFetchInit({
        method: "GET",
        headers: {
          Authorization: `Bearer ${settings.token}`,
          "X-MG-Account": settings.account,
          "X-MG-Client": global.MindGraphShared.mgClientHeader(),
        },
      }),
    );
    if (!res.ok) {
      return false;
    }
    const blob = await res.blob();
    const prepared = await global.MindGraphOffscreenBlobs.prepareDownloadUrlFromBlob(blob);
    await chrome.downloads.download({
      url: prepared.href,
      filename: lessonFilename(title),
      saveAs: settings.saveAs,
    });
    global.MindGraphOffscreenBlobs.scheduleDownloadUrlRevoke(prepared.href, prepared.revokeMode);
    return true;
  }

  /**
   * @param {object} settings
   * @param {object} session
   * @returns {Promise<object>}
   */
  async function pollJob(settings, session) {
    let res;
    try {
      res = await fetch(
        `${settings.baseUrl}/api/extension/video_teaching_design/${session.jobId}`,
        global.MindGraphShared.mgatFetchInit({
          method: "GET",
          headers: {
            Authorization: `Bearer ${settings.token}`,
            "X-MG-Account": settings.account,
            "X-MG-Client": global.MindGraphShared.mgClientHeader(),
          },
        }),
      );
    } catch (err) {
      console.info("[MindGraph] video status", err && err.message);
      return session;
    }
    if (res.status === 401 || res.status === 403) {
      return publish({ active: false, stage: "error", error: "errSettingsIncomplete" });
    }
    if (res.status === 404) {
      return publish({ active: false, stage: "error", error: "videoLessonFailed" });
    }
    if (!res.ok) {
      return session;
    }
    const body = await res.json();
    const stage = body && typeof body.stage === "string" ? body.stage : "";
    if (stage === "error") {
      return publish({
        active: false,
        stage: "error",
        error: errorKeyForVideo(body.error, 0),
      });
    }
    if (stage === "done") {
      if (session.downloaded === true) {
        return publish({ active: false, stage: "done", downloaded: true, error: "" });
      }
      await publish({ active: true, stage: "saving", error: "" });
      try {
        const saved = await downloadDocx(settings, session.jobId, body.title || session.title);
        if (!saved) {
          return publish({
            active: true,
            stage: "done",
            downloaded: false,
            error: "errDownloadPrepare",
          });
        }
      } catch (err) {
        console.error("[MindGraph] video docx", err);
        return publish({
          active: true,
          stage: "done",
          downloaded: false,
          error: "errDownloadPrepare",
        });
      }
      return publish({ active: false, stage: "done", downloaded: true, error: "" });
    }
    if (stage === "writing" || stage === "transcribing") {
      if (session.stage === stage) {
        return session;
      }
      return publish({ active: true, stage, error: "" });
    }
    return session;
  }

  /**
   * @returns {Promise<object | null>}
   */
  async function pollVideoLesson() {
    if (pollInFlight) {
      return readSession();
    }
    pollInFlight = true;
    try {
      const session = await readSession();
      if (!session || session.active !== true) {
        return session;
      }
      if (isStale(session)) {
        return publish({ active: false, stage: "error", error: staleError(session) });
      }
      if (!session.jobId) {
        return lessonRunning ? session : publish({ active: false, stage: "error", error: "videoLessonFailed" });
      }
      const settings = await loadSettings();
      if (!settings) {
        return publish({ active: false, stage: "error", error: "errSettingsIncomplete" });
      }
      return pollJob(settings, session);
    } finally {
      pollInFlight = false;
    }
  }

  async function failActive(error) {
    await publish({ active: false, stage: "error", error });
    return { ok: false, error };
  }

  /**
   * Read a stored soundtrack or download and validate one candidate.
   * @param {string} pageUrl
   * @param {string} audioUrl
   * @param {(stage: string, extra?: object) => void} [onStage]
   * @returns {Promise<{ ok: true, blob: Blob } | { ok: false, error: string }>}
   */
  async function readSoundtrack(pageUrl, audioUrl, onStage) {
    const report = (stage, extra) => {
      if (typeof onStage === "function") {
        onStage(stage, extra);
      }
    };
    const store = global.MindGraphVideoStore;
    let blob = null;
    try {
      const stored = store ? await store.readCurrent() : null;
      if (stored && stored.audioUrl === audioUrl && stored.blob) {
        blob = stored.blob;
      }
    } catch (err) {
      console.info("[MindGraph] video store read", err && err.message);
    }
    if (!blob) {
      report("downloading");
      try {
        blob = await global.MindGraphVideoFetch.downloadAudio(pageUrl, audioUrl, (received, total, speed) => {
          report("downloading", { received, total, speed });
        });
      } catch (err) {
        if (err && err.name === "AbortError") {
          return { ok: false, error: "errFetchTimeout" };
        }
        if (err && err.code === "audio_too_large") {
          return { ok: false, error: "videoLessonTooLarge" };
        }
        return { ok: false, error: "videoLessonUnreadable" };
      }
    }
    if (!blob) {
      return { ok: false, error: "videoLessonUnreadable" };
    }
    report("extracting");
    try {
      blob = await global.MindGraphVideoFetch.keepSoundtrack(blob);
    } catch (err) {
      const key = err && err.code === "audio_too_large" ? "videoLessonTooLarge" : "videoLessonUnreadable";
      return { ok: false, error: key };
    }
    if (!blob?.size) {
      return { ok: false, error: "videoLessonUnreadable" };
    }
    return { ok: true, blob };
  }

  /**
   * Only the open Bilibili tab can supply extra mirrors. Do not let page data
   * redirect retries to unrelated hosts or turn a partial URL into a full one.
   * @param {string} pageUrl
   * @param {object} probed
   * @param {string} title
   * @param {(stage: string, extra?: object) => void} [onStage]
   * @returns {Promise<{ ok: true, blob: Blob } | { ok: false, error: string }>}
   */
  async function soundtrackForAudio(pageUrl, probed, title, onStage) {
    const sources = new Set([probed.audioUrl]);
    if (/^https:\/\/(?:[\w-]+\.)*bilibili\.com\//i.test(pageUrl)) {
      for (const url of probed.audioCandidates || []) {
        if (/^https:\/\/(?:[\w-]+\.)*(?:bilivideo\.(?:com|cn|net)|hdslb\.com|bilibili\.com)\//i.test(url)
            && !/[?&]range=/i.test(url) && url !== probed.saveVideoUrl) {
          sources.add(url);
        }
      }
    }
    let failure = "videoLessonNoAudio";
    for (const audioUrl of sources) {
      if (!audioUrl) {
        continue;
      }
      const result = await readSoundtrack(pageUrl, audioUrl, onStage);
      if (!result.ok) {
        failure = result.error;
        if (failure === "videoLessonTooLarge") {
          break;
        }
        continue;
      }
      const store = global.MindGraphVideoStore;
      if (store) {
        try {
          await store.saveCurrent({
            title,
            pageUrl: probed.pageUrl || pageUrl,
            audioUrl,
            blob: result.blob,
            mime: result.blob.type || "",
            at: Date.now(),
          });
        } catch (err) {
          console.info("[MindGraph] video store", err && err.message);
        }
      }
      return result;
    }
    return { ok: false, error: failure };
  }

  async function beginVideoLesson(tabId) {
    const session = await readSession();
    if (session && session.active === true && session.jobId && !isStale(session)) {
      return { ok: false, error: "errJobAlreadyRunning" };
    }
    let tab;
    try {
      tab = await chrome.tabs.get(tabId);
    } catch (err) {
      console.info("[MindGraph] video tab", err && err.message);
      return { ok: false, error: "errNoTab" };
    }
    if (!tab || !tab.url || global.MindGraphShared.isRestrictedTabUrl(tab.url)) {
      return { ok: false, error: "captureRestricted" };
    }
    const settings = await loadSettings();
    if (!settings) {
      return { ok: false, error: "errSettingsIncomplete" };
    }
    await publish({
      active: true, stage: "reading", error: "", jobId: "",
      title: tab.title || "", pageUrl: tab.url, downloaded: false,
    });
    const probed = await probeTab(tabId, true);
    if (!probed) {
      return failActive("videoLessonFailed");
    }
    if (!probed.found || !probed.audioUrl) {
      return failActive("videoLessonNoAudio");
    }
    const title = probed.title || tab.title || "";
    await publish({ title, pageUrl: tab.url });
    const soundtrack = await soundtrackForAudio(
      tab.url,
      probed,
      title,
      (stage, extra) => {
        if (stage === "downloading") {
          void publish({ active: true, stage: "downloading", error: "", ...(extra || {}) });
          return;
        }
        if (stage === "extracting") {
          void publish({ active: true, stage: "extracting", error: "" });
        }
      },
    );
    if (!soundtrack.ok || !soundtrack.blob) {
      return failActive(soundtrack.error || "videoLessonNoAudio");
    }
    const blob = soundtrack.blob;
    const store = global.MindGraphVideoStore;
    await publish({ active: true, stage: "uploading" });
    const language = await promptLanguage();
    const uploaded = await uploadAudio(blob, title, language, settings);
    if (!uploaded.ok || !uploaded.jobId) {
      return failActive(uploaded.error || "videoLessonFailed");
    }
    if (store) {
      try {
        await store.forgetCurrent();
      } catch (err) {
        console.info("[MindGraph] video store clear", err && err.message);
      }
    }
    await publish({ active: true, stage: "transcribing", jobId: uploaded.jobId, error: "" });
    return { ok: true, jobId: uploaded.jobId };
  }

  async function startVideoLesson(tabId) {
    if (lessonRunning) {
      return { ok: false, error: "errJobAlreadyRunning" };
    }
    lessonRunning = true;
    try {
      const jobs = global.MindGraphExtensionJobs;
      if (jobs && typeof jobs.withServiceWorkerKeepAlive === "function") {
        return await jobs.withServiceWorkerKeepAlive(() => beginVideoLesson(tabId));
      }
      return await beginVideoLesson(tabId);
    } finally {
      lessonRunning = false;
    }
  }

  /**
   * @param {object} msg
   * @param {chrome.runtime.MessageSender} sender
   * @param {(response: object) => void} sendResponse
   * @returns {boolean}
   */
  function handleRuntimeMessage(msg, sender, sendResponse) {
    void sender;
    if (!msg || typeof msg.type !== "string") {
      return false;
    }
    if (msg.type === "DETECT_PAGE_VIDEO" && typeof msg.tabId === "number") {
      probeTab(msg.tabId)
        .then((probed) => {
          sendResponse({
            ok: true,
            found: Boolean(probed && probed.found),
            downloadable: Boolean(probed && probed.downloadable),
            transcribable: Boolean(probed && probed.audioUrl),
            title: probed && probed.title ? probed.title : "",
            pageUrl: probed && probed.pageUrl ? probed.pageUrl : "",
          });
        })
        .catch((err) => {
          console.info("[MindGraph] video detect", err && err.message);
          sendResponse({ ok: true, found: false, title: "", pageUrl: "" });
        });
      return true;
    }
    if (msg.type === "START_VIDEO_LESSON" && typeof msg.tabId === "number") {
      startVideoLesson(msg.tabId)
        .then(sendResponse)
        .catch((err) => {
          console.error("[MindGraph] video lesson", err);
          sendResponse({ ok: false, error: "videoLessonFailed" });
        });
      return true;
    }
    if (msg.type === "POLL_VIDEO_LESSON") {
      pollVideoLesson()
        .then(sendResponse)
        .catch((err) => {
          console.info("[MindGraph] video poll", err && err.message);
          sendResponse(null);
        });
      return true;
    }
    return false;
  }

  MindGraphVideoLesson.probeTab = probeTab;
  MindGraphVideoLesson.loadSettings = loadSettings;
  MindGraphVideoLesson.promptLanguage = promptLanguage;
  MindGraphVideoLesson.soundtrackForAudio = soundtrackForAudio;
  MindGraphVideoLesson.uploadAudio = uploadAudio;
  MindGraphVideoLesson.handleRuntimeMessage = handleRuntimeMessage;
  MindGraphVideoLesson.errorKeyForVideo = errorKeyForVideo;
  global.MindGraphVideoLesson = MindGraphVideoLesson;
})(typeof self !== "undefined" ? self : globalThis);

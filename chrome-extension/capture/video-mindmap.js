/**
 * Mind map tab: download a page video's audio and wait for the transcript.
 * The lesson-plan export uses the same download and speech steps, then writes
 * a document. This path stops at the transcript so the mind map can use it.
 */
(function (global) {
  "use strict";

  const MindGraphVideoMindmap = global.MindGraphVideoMindmap || {};
  const POLL_MS = 2000;
  const TRANSCRIBE_MS = 35 * 60 * 1000;

  /**
   * @param {number} ms
   * @returns {Promise<void>}
   */
  function wait(ms) {
    return new Promise((resolve) => {
      setTimeout(resolve, ms);
    });
  }

  /**
   * @param {unknown} err
   * @returns {string}
   */
  function downloadError(err) {
    if (err && err.name === "AbortError") {
      return "errFetchTimeout";
    }
    if (err && err.code === "audio_too_large") {
      return "videoLessonTooLarge";
    }
    return "videoLessonFailed";
  }

  /**
   * @param {object} settings
   * @param {string} jobId
   * @returns {Promise<{ ok: true, pending: true } | { ok: true, done: true, transcript: string, title: string } | { ok: false, error: string }>}
   */
  async function readTranscriptStatus(settings, jobId) {
    const lesson = global.MindGraphVideoLesson;
    let res;
    try {
      res = await fetch(
        `${settings.baseUrl}/api/extension/video_teaching_design/${jobId}`,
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
      console.info("[MindGraph] video transcript", err && err.message);
      return { ok: true, pending: true };
    }
    if (res.status === 401 || res.status === 403) {
      return { ok: false, error: "errSettingsIncomplete" };
    }
    if (res.status === 404) {
      return { ok: false, error: "videoLessonFailed" };
    }
    if (!res.ok) {
      return { ok: true, pending: true };
    }
    const body = await res.json();
    const stage = body && typeof body.stage === "string" ? body.stage : "";
    if (stage === "error") {
      const detail = body && typeof body.error === "string" ? body.error : "";
      return { ok: false, error: lesson.errorKeyForVideo(detail, 0) };
    }
    if (stage === "done") {
      const transcript = body && typeof body.transcript === "string" ? body.transcript.trim() : "";
      const title = body && typeof body.title === "string" ? body.title : "";
      if (!transcript) {
        return { ok: false, error: "videoLessonTranscribeFailed" };
      }
      return { ok: true, done: true, transcript, title };
    }
    return { ok: true, pending: true };
  }

  /**
   * @param {object} settings
   * @param {string} jobId
   * @returns {Promise<{ ok: true, transcript: string, title: string } | { ok: false, error: string }>}
   */
  async function awaitTranscript(settings, jobId) {
    const started = Date.now();
    while (Date.now() - started < TRANSCRIBE_MS) {
      const status = await readTranscriptStatus(settings, jobId);
      if (!status.ok) {
        return status;
      }
      if (status.done === true) {
        return { ok: true, transcript: status.transcript, title: status.title };
      }
      await wait(POLL_MS);
    }
    return { ok: false, error: "videoLessonTimeout" };
  }

  /**
   * @param {number} tabId
   * @param {(stage: string, extra?: object) => void} onStage
   * @returns {Promise<{ ok: true, transcript: string, title: string, pageUrl: string } | { ok: false, error: string }>}
   */
  async function transcriptForTab(tabId, onStage) {
    const lesson = global.MindGraphVideoLesson;
    const report = (stage, extra) => {
      if (typeof onStage === "function") {
        onStage(stage, extra);
      }
    };
    report("reading");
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
    const settings = await lesson.loadSettings();
    if (!settings) {
      return { ok: false, error: "errSettingsIncomplete" };
    }
    const probed = await lesson.probeTab(tabId);
    if (!probed || !probed.found || !probed.audioUrl) {
      return { ok: false, error: "videoLessonNoAudio" };
    }
    const title = probed.title || tab.title || "";
    const store = global.MindGraphVideoStore;
    let blob = null;
    try {
      const stored = store ? await store.readCurrent() : null;
      if (stored && stored.audioUrl === probed.audioUrl && stored.blob) {
        blob = stored.blob;
      }
    } catch (err) {
      console.info("[MindGraph] video store read", err && err.message);
    }
    if (!blob) {
      report("downloading");
      try {
        blob = await global.MindGraphVideoFetch.downloadAudio(
          tab.url,
          probed.audioUrl,
          (received, total, speed) => {
            report("downloading", { received, total, speed });
          },
        );
      } catch (err) {
        return { ok: false, error: downloadError(err) };
      }
    }
    if (!blob) {
      return { ok: false, error: "videoLessonNoAudio" };
    }
    report("extracting");
    try {
      blob = await global.MindGraphVideoFetch.keepSoundtrack(blob);
    } catch (err) {
      const key = err && err.code === "audio_too_large" ? "videoLessonTooLarge" : "videoLessonUnreadable";
      return { ok: false, error: key };
    }
    if (store) {
      try {
        await store.saveCurrent({
          title,
          pageUrl: probed.pageUrl || tab.url,
          audioUrl: probed.audioUrl,
          blob,
          mime: blob.type || "",
          at: Date.now(),
        });
      } catch (err) {
        console.info("[MindGraph] video store", err && err.message);
      }
    }
    report("uploading");
    const language = await lesson.promptLanguage();
    const uploaded = await lesson.uploadAudio(blob, title, language, settings, "transcript");
    if (!uploaded.ok || !uploaded.jobId) {
      return { ok: false, error: uploaded.error || "videoLessonFailed" };
    }
    if (store) {
      try {
        await store.forgetCurrent();
      } catch (err) {
        console.info("[MindGraph] video store clear", err && err.message);
      }
    }
    report("transcribing");
    const ready = await awaitTranscript(settings, uploaded.jobId);
    if (!ready.ok) {
      return ready;
    }
    const limit = global.MindGraphShared.MAX_PAGE_CHARS || 900000;
    return {
      ok: true,
      transcript: ready.transcript.slice(0, limit),
      title: ready.title || title,
      pageUrl: probed.pageUrl || tab.url,
    };
  }

  MindGraphVideoMindmap.transcriptForTab = transcriptForTab;
  global.MindGraphVideoMindmap = MindGraphVideoMindmap;
})(typeof self !== "undefined" ? self : globalThis);

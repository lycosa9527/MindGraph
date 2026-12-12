/**
 * Clip a hovered element and import it with the canvas image/diagram reader.
 */
(function (global) {
  "use strict";

  const MindGraphCapture = global.MindGraphCapture || {};
  const geometry = global.MindGraphCaptureGeometry;
  /** Standalone popup used when the toolbar popup cannot be opened. */
  let captureWindowId = 0;
  /** True after the capture tab was shown for this clip. */
  let captureUiOpen = false;

  /**
   * @param {string} key
   * @param {string | string[] | undefined} substitutions
   * @returns {string}
   */
  function extMsg(key, substitutions) {
    if (global.MindGraphExtensionLocales && global.MindGraphExtensionLocales.message) {
      return global.MindGraphExtensionLocales.message(key, substitutions);
    }
    return key;
  }

  /**
   * Capture copy follows the language chosen in the extension, not the browser UI language.
   * @returns {Promise<void>}
   */
  async function loadInterfaceLanguage() {
    const locales = global.MindGraphExtensionLocales;
    if (locales && typeof locales.ensureLoaded === "function") {
      await locales.ensureLoaded();
    }
  }

  /**
   * @param {string} code
   * @param {string} [topic]
   * @returns {{ ok: false, error: string, message: string }}
   */
  function fail(code, topic) {
    const key = code || "captureFailed";
    return {
      ok: false,
      error: key,
      message: extMsg(key, topic ? [topic] : undefined),
    };
  }

  /**
   * @param {number} tabId
   * @param {object} pick
   * @returns {Promise<{ blob?: Blob, error?: string }>}
   */
  function acquireCaptureBlob(tabId, pick) {
    const bitmap = global.MindGraphCaptureBitmap;
    if (!bitmap || typeof bitmap.acquireCaptureBlob !== "function") {
      return Promise.resolve({ error: "captureNoImage" });
    }
    return bitmap.acquireCaptureBlob(tabId, pick);
  }

  /**
   * @param {string} detail
   * @param {number} status
   * @returns {string}
   */
  function errorKeyForResponse(detail, status) {
    const code = String(detail || "").trim();
    const known = {
      not_a_diagram: "captureNotDiagram",
      vision_failed: "captureVisionFailed",
      vision_unauthorized: "captureVisionFailed",
      library_full: "errLibraryFull",
      save_failed: "captureFailed",
      image_too_large: "captureNoImage",
      empty_image: "captureNoImage",
      unsupported_image: "captureNoImage",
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
    return "captureFailed";
  }

  /**
   * @param {number} tabId
   * @param {object} status
   * @returns {Promise<void>}
   */
  async function postPageStatus(tabId, status) {
    try {
      await chrome.tabs.sendMessage(tabId, {
        type: "MINDGRAPH_CAPTURE_STATUS",
        message: status.message,
        url: status.url || "",
        openLabel: status.openLabel || "",
      });
    } catch (err) {
      console.info("[MindGraph] capture status", err && err.message);
    }
  }

  /**
   * @param {object} stored
   * @returns {Promise<void>}
   */
  async function rememberResult(stored) {
    if (!chrome.storage || !chrome.storage.session) {
      return;
    }
    await chrome.storage.session.set({
      [geometry.CAPTURE_RESULT_STORAGE_KEY]: stored,
    });
  }

  /**
   * @param {object} partial
   * @returns {Promise<void>}
   */
  async function publishProgress(partial) {
    if (!chrome.storage || !chrome.storage.session) {
      return;
    }
    const key = geometry.CAPTURE_PROGRESS_STORAGE_KEY;
    const current = await chrome.storage.session.get(key);
    const prev = current[key] && typeof current[key] === "object" ? current[key] : {};
    await chrome.storage.session.set({
      [key]: Object.assign({}, prev, partial, { at: Date.now() }),
    });
  }

  /**
   * Open the toolbar popup on this window. If the browser blocks that, open
   * the same page as a small window so the capture steps are still visible.
   * @param {number | undefined} windowId
   * @returns {Promise<boolean>}
   */
  async function revealCapturePopup(windowId) {
    if (chrome.action && typeof chrome.action.openPopup === "function") {
      try {
        const options = {};
        if (windowId) {
          options.windowId = windowId;
        }
        await chrome.action.openPopup(options);
        captureUiOpen = true;
        return true;
      } catch (err) {
        console.info("[MindGraph] openPopup", err && err.message);
      }
    }
    if (captureWindowId) {
      try {
        await chrome.windows.update(captureWindowId, { focused: true });
        captureUiOpen = true;
        return true;
      } catch (err) {
        console.info("[MindGraph] focus capture window", err && err.message);
        captureWindowId = 0;
      }
    }
    try {
      const created = await chrome.windows.create({
        url: chrome.runtime.getURL("popup.html?capture=1"),
        type: "popup",
        width: 380,
        height: 560,
        focused: true,
      });
      captureWindowId = created && created.id ? created.id : 0;
      captureUiOpen = true;
      return true;
    } catch (err) {
      console.info("[MindGraph] capture window", err && err.message);
      captureUiOpen = false;
      return false;
    }
  }

  /**
   * @returns {Promise<boolean>}
   */
  async function capturePopupIsOpen() {
    if (captureWindowId) {
      return true;
    }
    if (chrome.runtime && typeof chrome.runtime.getContexts === "function") {
      try {
        const contexts = await chrome.runtime.getContexts({ contextTypes: ["POPUP"] });
        return Array.isArray(contexts) && contexts.length > 0;
      } catch (err) {
        console.info("[MindGraph] capture contexts", err && err.message);
      }
    }
    return captureUiOpen;
  }

  if (typeof chrome !== "undefined" && chrome.windows && chrome.windows.onRemoved) {
    chrome.windows.onRemoved.addListener((windowId) => {
      if (windowId === captureWindowId) {
        captureWindowId = 0;
        captureUiOpen = false;
      }
    });
  }

  /**
   * @param {number} tabId
   * @param {object} pick
   * @returns {Promise<{ ok: boolean, error?: string, message: string, url?: string }>}
   */
  async function importPickedElement(tabId, pick) {
    await loadInterfaceLanguage();
    const settings = await chrome.storage.local.get(["baseUrl", "baseUrlPresetId", "account", "token"]);
    const resolved = global.MindGraphShared.resolveMindGraphSettings(settings);
    const account = (settings.account || "").trim();
    const token = (settings.token || "").trim();
    if (!resolved.baseUrl || !account || !token) {
      return fail("errSettingsIncomplete");
    }
    await publishProgress({ active: true, stage: "reading", outcome: "" });
    let acquired;
    try {
      acquired = await acquireCaptureBlob(tabId, pick);
    } catch (err) {
      console.error("[MindGraph] capture bitmap", err);
      return fail("captureNoImage");
    }
    if (!acquired || !acquired.blob) {
      return fail(acquired && acquired.error ? acquired.error : "captureNoImage");
    }
    const blob = acquired.blob;
    if (!captureUiOpen) {
      await postPageStatus(tabId, { message: extMsg("captureImporting") });
    }

    const language = global.MindGraphCapture.resolvePromptLanguage
      ? await global.MindGraphCapture.resolvePromptLanguage()
      : "zh";
    const form = new FormData();
    const mime = blob.type || "image/png";
    const ext = mime.includes("jpeg") ? "jpg" : mime.includes("webp") ? "webp" : "png";
    form.append("file", blob, `capture.${ext}`);
    form.append("language", language || "zh");
    form.append("page_title", typeof pick.pageTitle === "string" ? pick.pageTitle.slice(0, 200) : "");
    form.append("page_url", typeof pick.pageUrl === "string" ? pick.pageUrl.slice(0, 2000) : "");

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), global.MindGraphShared.FETCH_TIMEOUT_MS);
    await publishProgress({ active: true, stage: "sending", outcome: "" });
    let res;
    try {
      const pending = fetch(
        `${resolved.baseUrl}/api/extension/import_captured_diagram`,
        global.MindGraphShared.mgatFetchInit({
          method: "POST",
          signal: controller.signal,
          headers: {
            Authorization: `Bearer ${token}`,
            "X-MG-Account": account,
            "X-MG-Client": global.MindGraphShared.mgClientHeader(),
            "X-Request-Id": global.MindGraphShared.newRequestId(),
          },
          body: form,
        }),
      );
      await publishProgress({ active: true, stage: "recognizing", outcome: "" });
      res = await pending;
    } catch (err) {
      clearTimeout(timer);
      if (err && err.name === "AbortError") {
        return fail("errFetchTimeout");
      }
      console.error("[MindGraph] capture import", err);
      return fail("captureFailed");
    }
    clearTimeout(timer);
    if (!res.ok) {
      const detail = await global.MindGraphShared.parseErrorDetailFromResponse(res);
      const key = errorKeyForResponse(detail, res.status);
      console.error("[MindGraph] capture import HTTP", res.status, detail);
      return fail(key);
    }
    const body = await res.json();
    const diagramId = body && typeof body.diagram_id === "string" ? body.diagram_id : "";
    const pageTitle = typeof pick.pageTitle === "string" ? pick.pageTitle.trim() : "";
    const topic =
      body && typeof body.topic === "string" && body.topic.trim() ? body.topic.trim() : pageTitle;
    const url = global.MindGraphShared.buildCanvasDiagramUrl(resolved.baseUrl, diagramId) || "";
    const message = extMsg("captureSaved", [topic]);
    return {
      ok: true,
      message,
      url,
      openLabel: extMsg("linkOpenCapturedDiagram"),
      diagramId,
      topic,
      baseUrl: resolved.baseUrl,
      presetId: resolved.presetId,
    };
  }

  /**
   * @param {number} tabId
   * @param {string} [seminarSessionId]
   * @returns {Promise<{ ok: boolean, error?: string }>}
   */
  async function startPicker(tabId, seminarSessionId) {
    await loadInterfaceLanguage();
    const tab = await chrome.tabs.get(tabId);
    if (global.MindGraphShared.isRestrictedTabUrl(tab.url)) {
      return { ok: false, error: "captureRestricted" };
    }
    const sessionId = String(seminarSessionId || "").trim();
    const seminar = global.MindGraphSeminarSend;
    if (seminar && typeof seminar.rememberSeminarTarget === "function") {
      await seminar.rememberSeminarTarget(sessionId);
    }
    try {
      await chrome.scripting.executeScript({
        target: { tabId },
        files: ["capture/seminar-target.js", "capture/capture-geometry.js", "capture/element-picker.js"],
      });
    } catch (err) {
      console.error("[MindGraph] capture inject", err);
      if (seminar && typeof seminar.rememberSeminarTarget === "function") {
        await seminar.rememberSeminarTarget("");
      }
      return { ok: false, error: "captureRestricted" };
    }
    try {
      await chrome.tabs.sendMessage(tabId, {
        type: "MINDGRAPH_CAPTURE_ARM",
        copy: {
          hint: sessionId ? extMsg("seminarSendPickerHint") : extMsg("capturePickerHint"),
          cancel: extMsg("capturePickerCancel"),
          importing: sessionId ? extMsg("seminarSendWorking") : extMsg("captureImporting"),
        },
      });
    } catch (err) {
      console.error("[MindGraph] capture arm", err);
      if (seminar && typeof seminar.rememberSeminarTarget === "function") {
        await seminar.rememberSeminarTarget("");
      }
      return { ok: false, error: "captureFailed" };
    }
    return { ok: true };
  }

  /**
   * @param {number} tabId
   * @param {object} pick
   * @returns {Promise<{ ok: boolean, error?: string, message: string, url?: string }>}
   */
  async function deliverPickedElement(tabId, pick) {
    const seminar = global.MindGraphSeminarSend;
    const sessionId = seminar && typeof seminar.takeSeminarTarget === "function"
      ? await seminar.takeSeminarTarget()
      : "";
    if (!sessionId) {
      return importPickedElement(tabId, pick);
    }
    await loadInterfaceLanguage();
    const topic = pick && typeof pick.pageTitle === "string" ? pick.pageTitle : "";
    /**
     * @param {{ ok?: boolean, error?: string } | null | undefined} sent
     * @returns {object}
     */
    function seminarOutcome(sent) {
      if (!sent || sent.ok !== true) {
        return Object.assign(fail(sent && sent.error ? sent.error : "seminarSendFailed"), { purpose: "seminar" });
      }
      return {
        ok: true,
        message: extMsg("seminarSendDone"),
        url: "",
        topic,
        purpose: "seminar",
      };
    }
    if (pick && pick.mediaKind === "question") {
      const sent = await seminar.sendPickedQuestion(sessionId, pick);
      return seminarOutcome(sent);
    }
    if (pick && pick.mediaKind === "video") {
      const sent = await seminar.sendVideoCard(sessionId, pick);
      return seminarOutcome(sent);
    }
    if (pick && pick.mediaKind === "document") {
      const sent = await seminar.sendPickedDocument(sessionId, tabId, pick);
      return seminarOutcome(sent);
    }
    let acquired;
    try {
      acquired = await acquireCaptureBlob(tabId, pick);
    } catch (err) {
      console.error("[MindGraph] seminar capture", err);
      return Object.assign(fail("captureNoImage"), { purpose: "seminar" });
    }
    if (!acquired || !acquired.blob) {
      return Object.assign(fail(acquired && acquired.error ? acquired.error : "captureNoImage"), {
        purpose: "seminar",
      });
    }
    const sent = await seminar.sendPickedImage(sessionId, acquired.blob, topic);
    return seminarOutcome(sent);
  }

  /**
   * @param {object} msg
   * @param {chrome.runtime.MessageSender} sender
   * @param {(response: object) => void} sendResponse
   * @returns {boolean}
   */
  function handleRuntimeMessage(msg, sender, sendResponse) {
    if (!msg || typeof msg.type !== "string") {
      return false;
    }
    if (msg.type === "START_DIAGRAM_CAPTURE") {
      const tabId = global.MindGraphExtensionSecurity.parsePositiveInt(msg.tabId);
      if (!tabId) {
        sendResponse({ ok: false, error: "errNoTab" });
        return true;
      }
      const sessionId = typeof msg.sessionId === "string" ? msg.sessionId : "";
      startPicker(tabId, sessionId).then(sendResponse, (err) => {
        console.error("[MindGraph] capture start", err);
        sendResponse({ ok: false, error: "captureFailed" });
      });
      return true;
    }
    if (msg.type !== "DIAGRAM_CAPTURE_PICKED") {
      return false;
    }
    const tabId = sender && sender.tab ? sender.tab.id : undefined;
    if (!tabId) {
      sendResponse(fail("captureFailed"));
      return true;
    }
    global.MindGraphExtensionJobs.withTabJobLock(tabId, async () => {
      const seminar = global.MindGraphSeminarSend;
      const seminarId = seminar && typeof seminar.peekSeminarTarget === "function"
        ? await seminar.peekSeminarTarget()
        : "";
      await publishProgress({
        active: true,
        stage: seminarId ? "seminar" : "selected",
        purpose: seminarId ? "seminar" : "",
        outcome: "",
        message: "",
        url: "",
        topic: "",
        error: "",
      });
      const windowId = sender.tab && sender.tab.windowId;
      await revealCapturePopup(windowId);
      return deliverPickedElement(tabId, msg);
    }).then(
      async (result) => {
        const status = result && result.ok !== undefined ? result : fail("captureFailed");
        if (status && status.error === "errJobAlreadyRunning") {
          status.message = extMsg("errJobAlreadyRunning");
        }
        const finished = {
          active: false,
          outcome: status.ok ? "ok" : "error",
          message: status.message || "",
          url: status.url || "",
          topic: status.topic || "",
          error: status.error || "",
          purpose: status.purpose || "",
        };
        if (status.ok) {
          finished.stage = "done";
        }
        if (!status.error || status.error !== "errJobAlreadyRunning") {
          await rememberResult({
            ok: Boolean(status.ok),
            error: status.error || "",
            message: status.message || "",
            url: status.url || "",
            diagramId: status.diagramId || "",
            topic: status.topic || "",
            at: Date.now(),
          });
          await publishProgress(finished);
        }
        const popupStillOpen = await capturePopupIsOpen();
        if (!popupStillOpen) {
          await postPageStatus(tabId, status);
          if (status.message) {
            chrome.notifications.create({
              type: "basic",
              iconUrl: "icons/icon128.png",
              title: extMsg("notificationTitle"),
              message: status.message,
            });
          }
        }
        try {
          sendResponse(status);
        } catch {
          /* The page may already have closed the channel. */
        }
      },
    ).catch((err) => {
      console.error("[MindGraph] capture import", err);
      const crashed = fail("captureFailed");
      publishProgress({
        active: false,
        outcome: "error",
        message: crashed.message,
        error: "captureFailed",
      }).catch((storeErr) => {
        console.info("[MindGraph] capture progress", storeErr && storeErr.message);
      });
      try {
        sendResponse(crashed);
      } catch {
        /* The page may already have closed the channel. */
      }
    });
    return true;
  }

  MindGraphCapture.handleRuntimeMessage = handleRuntimeMessage;
  MindGraphCapture.errorKeyForResponse = errorKeyForResponse;
  global.MindGraphCapture = MindGraphCapture;
})(typeof self !== "undefined" ? self : globalThis);

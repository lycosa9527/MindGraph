/**
 * Toolbar mind map: page text, or a ticked video's transcript, becomes a PNG.
 */
(function (global) {
  "use strict";

  const MindGraphGenerateMindmap = global.MindGraphGenerateMindmap || {};

  /**
   * @param {object} message
   * @param {object | undefined} extra
   * @param {string} key
   */
  function copyFinite(message, extra, key) {
    if (!extra || typeof extra[key] !== "number" || !Number.isFinite(extra[key])) {
      return;
    }
    message[key] = extra[key];
  }

  /**
   * @param {chrome.runtime.Port | undefined} port
   * @param {string} stage
   * @param {object | undefined} extra
   */
  function postProgress(port, stage, extra) {
    const video = Boolean(extra && extra.video === true);
    if (stage && global.MindGraphPopupJob) {
      global.MindGraphPopupJob.writeGenerate({
        active: true,
        stage,
        error: "",
        ok: false,
        video,
      });
    }
    if (!port) {
      return;
    }
    const message = { type: "progress", stage };
    if (video) {
      message.video = true;
    }
    copyFinite(message, extra, "received");
    copyFinite(message, extra, "total");
    copyFinite(message, extra, "speed");
    try {
      port.postMessage(message);
    } catch {
      /* Popup may have closed */
    }
  }

  /**
   * @param {object} result
   */
  function publishGenerateResult(result) {
    if (!global.MindGraphPopupJob || (result && result.error === "errJobAlreadyRunning")) {
      return;
    }
    const outcome = result || {};
    global.MindGraphPopupJob.writeGenerate({
      active: false,
      stage: "done",
      ok: outcome.ok === true,
      error: typeof outcome.error === "string" ? outcome.error : "",
      diagramId: outcome.diagramId || "",
      baseUrlPresetId: outcome.baseUrlPresetId || "",
      saveError: outcome.saveError || "",
    });
  }

  /**
   * @param {string | undefined} error
   * @returns {string}
   */
  function resolveNotifyError(error) {
    if (!error) {
      return extMsg("errFailed");
    }
    const text = extMsg(error);
    if (text && text !== error) {
      return text;
    }
    return error;
  }

  /**
   * @param {number} tabId
   * @param {{ progressPort?: chrome.runtime.Port, fromContextMenu?: boolean, fromPopup?: boolean, includeVideo?: boolean }} options
   */
  async function runGenerateMindmap(tabId, options) {
    const jobs = global.MindGraphExtensionJobs;
    if (jobs && typeof jobs.withServiceWorkerKeepAlive === "function") {
      return jobs.withServiceWorkerKeepAlive(() => runGenerateMindmapBody(tabId, options));
    }
    return runGenerateMindmapBody(tabId, options);
  }

  /**
   * @param {number} tabId
   * @param {{ progressPort?: chrome.runtime.Port, fromContextMenu?: boolean, fromPopup?: boolean, includeVideo?: boolean }} options
   */
  async function runGenerateMindmapBody(tabId, options) {
    await MindGraphExtensionLocales.ensureLoaded();
    const { progressPort, fromContextMenu, fromPopup } = options;
    const includeVideo = options.includeVideo === true;
    const note = (stage, extra) => {
      const detail = includeVideo ? { video: true, ...(extra || {}) } : extra;
      postProgress(progressPort, stage, detail);
    };

    let finished = false;
    const finish = (result) => {
      if (finished) {
        return;
      }
      finished = true;
      publishGenerateResult(result);
      let delivered = false;
      if (progressPort) {
        try {
          progressPort.postMessage({ type: "result", ...result });
          delivered = true;
        } catch {
          /* Port may be gone if the popup was closed. */
        }
      }
      if (fromContextMenu) {
        if (result.ok) {
          notifyUser(extMsg("statusDownloadStarted"));
        } else {
          notifyUser(resolveNotifyError(result.error));
        }
      } else if (fromPopup && !delivered) {
        if (result.ok) {
          notifyUser(extMsg("statusDownloadStarted"));
        } else {
          notifyUser(resolveNotifyError(result.error));
        }
      }
    };

    let apiUrl = "";
    const lockOutcome = await MindGraphExtensionJobs.withTabJobLock(tabId, async () => {
      try {
        const settings = await chrome.storage.local.get([
          "baseUrl",
          "baseUrlPresetId",
          "account",
          "token",
          "saveAs",
          "pngWidth",
          "pngHeight",
          MindGraphShared.AI_CONTENT_LEVEL_STORAGE_KEY,
        ]);
        const aiContentLevel = MindGraphShared.normalizeAiContentLevel(
          settings[MindGraphShared.AI_CONTENT_LEVEL_STORAGE_KEY],
        );
        const resolvedServer = MindGraphShared.resolveMindGraphSettings(settings);
        const baseUrl = resolvedServer.baseUrl;
        const baseUrlPresetId = resolvedServer.presetId;
        const account = (settings.account || "").trim();
        const token = (settings.token || "").trim();
        if (!baseUrl || !account || !token) {
          finish({ ok: false, error: "errSettingsIncomplete" });
          return;
        }

        const tab = await chrome.tabs.get(tabId);
        if (MindGraphShared.isRestrictedTabUrl(tab.url)) {
          console.error("[MindGraph] restricted tab URL", tab.url);
          finish({ ok: false, error: extMsg("errRestrictedPage") });
          return;
        }

        const resolvedLang = await getResolvedLanguageForCapture();
        let payload;
        if (includeVideo) {
          const spoken = await global.MindGraphVideoMindmap.transcriptForTab(tabId, (stage, extra) => {
            note(stage, extra);
          });
          if (!spoken || spoken.ok !== true) {
            finish({ ok: false, error: (spoken && spoken.error) || "videoLessonFailed" });
            return;
          }
          payload = {
            page_content: spoken.transcript,
            content_format: "text/markdown",
            page_title: spoken.title || tab.title || null,
            page_url: tab.url || spoken.pageUrl || null,
            language: resolvedLang,
            source_kind: "video",
          };
        } else {
          note("reading");
          const captureResult = await MindGraphDocExtract.capturePageContentMarkdown(
            tabId,
            MindGraphShared.MAX_PAGE_CHARS,
            { suppressMindMateUi: true },
          );
          payload = MindGraphDocExtract.captureResultToWebContentPayload(captureResult, resolvedLang);
          if (!payload) {
            finish({
              ok: false,
              error: MindGraphDocExtract.localizedCaptureErrorKey(captureResult),
            });
            return;
          }
        }
        payload.ai_content_level = aiContentLevel;

        const pngApiUrl = `${baseUrl}/api/web_content_mindmap_png`;
        apiUrl = pngApiUrl;
        console.info("[MindGraph] POST", pngApiUrl);
        const sizeOpts = {
          pngWidth: typeof settings.pngWidth === "number" ? settings.pngWidth : undefined,
          pngHeight: typeof settings.pngHeight === "number" ? settings.pngHeight : undefined,
        };
        const body = MindGraphShared.buildPngRequestBody(payload, sizeOpts);

        note("sending");
        const requestId = MindGraphShared.newRequestId();
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), MindGraphShared.FETCH_TIMEOUT_MS);
        let res;
        try {
          res = await fetch(pngApiUrl, MindGraphShared.mgatFetchInit({
            method: "POST",
            signal: controller.signal,
            headers: {
              "Content-Type": "application/json",
              Authorization: `Bearer ${token}`,
              "X-MG-Account": account,
              "X-MG-Client": MindGraphShared.mgClientHeader(),
              "X-Request-Id": requestId,
            },
            body: JSON.stringify(body),
          }));
        } catch (fetchErr) {
          clearTimeout(timeoutId);
          if (fetchErr && fetchErr.name === "AbortError") {
            console.error("[MindGraph] fetch timeout", MindGraphShared.FETCH_TIMEOUT_MS, "ms", pngApiUrl, requestId);
            finish({ ok: false, error: extMsg("errFetchTimeout") });
            return;
          }
          throw fetchErr;
        }
        clearTimeout(timeoutId);
        await Promise.resolve();
        note("serverProcessing");

        if (!res.ok) {
          if (res.status === 429) {
            finish({ ok: false, error: extMsg("errRateLimit") });
            return;
          }
          if (res.status === 503) {
            finish({ ok: false, error: extMsg("errServiceUnavailable") });
            return;
          }
          const detail = await MindGraphShared.parseErrorDetailFromResponse(res);
          console.error("[MindGraph] API HTTP error", res.status, pngApiUrl, detail);
          finish({
            ok: false,
            error: extMsg("errApi", [String(res.status), detail]),
          });
          return;
        }

        const contentType = (res.headers.get("Content-Type") || "").toLowerCase();
        if (!contentType.includes("image/png")) {
          let bodyPreview = "";
          try {
            bodyPreview = (await res.text()).slice(0, 500);
          } catch {
            bodyPreview = "";
          }
          console.error("[MindGraph] expected image/png, got", contentType, bodyPreview || "(empty body)");
          finish({ ok: false, error: extMsg("errNotPng") });
          return;
        }

        const savedDiagramId = MindGraphShared.parseDiagramIdFromPngResponse(res);
        const saveError = (res.headers.get("X-MG-Save-Error") || "").trim() || null;

        note("receiving");
        const blob = await res.blob();
        let prepared;
        try {
          prepared = await MindGraphOffscreenBlobs.prepareDownloadUrlFromBlob(blob);
        } catch (e) {
          console.error("[MindGraph] prepare download url", e);
          finish({ ok: false, error: extMsg("errDownloadPrepare") });
          return;
        }
        const { href: downloadHref, revokeMode } = prepared;
        const filename = sanitizeFilename(payload.page_title || tab.title || "mindmap");
        const saveAs = Boolean(settings.saveAs);
        note("saving");
        try {
          await chrome.downloads.download({
            url: downloadHref,
            filename,
            saveAs,
          });
        } catch (dlErr) {
          console.error("[MindGraph] downloads.download", dlErr);
          finish({ ok: false, error: dlErr?.message || String(dlErr) });
          return;
        }
        MindGraphOffscreenBlobs.scheduleDownloadUrlRevoke(downloadHref, revokeMode);
        if (savedDiagramId && tab.url && global.MindGraphPageDiagramLink) {
          try {
            await global.MindGraphPageDiagramLink.savePageDiagram(
              tab.url,
              savedDiagramId,
              baseUrlPresetId,
            );
          } catch (storeErr) {
            console.error("[MindGraph] save last page diagram", storeErr);
          }
        }
        finish({
          ok: true,
          ...(savedDiagramId
            ? {
                diagramId: savedDiagramId,
                baseUrlPresetId,
              }
            : {}),
          ...(saveError ? { saveError } : {}),
        });
      } catch (err) {
        console.error("[MindGraph] runGenerateMindmap", apiUrl || "(before URL)", err);
        finish({ ok: false, error: err?.message || String(err) });
      }
      return { lockComplete: true };
    });

    if (lockOutcome && lockOutcome.ok === false && lockOutcome.error === "errJobAlreadyRunning") {
      finish({ ok: false, error: "errJobAlreadyRunning" });
    }
  }

  /**
   * Start as soon as the port connects. The tab id and the video tick live in the port name.
   */
  function bindPort() {
    chrome.runtime.onConnect.addListener((port) => {
      const parsed = MindGraphShared.parseMindmapGeneratePort(port.name);
      if (!parsed) {
        return;
      }
      void runGenerateMindmap(parsed.tabId, {
        progressPort: port,
        fromContextMenu: false,
        fromPopup: true,
        includeVideo: parsed.includeVideo === true,
      });
    });
  }

  MindGraphGenerateMindmap.bindPort = bindPort;
  global.MindGraphGenerateMindmap = MindGraphGenerateMindmap;
  global.runGenerateMindmap = runGenerateMindmap;
})(typeof self !== "undefined" ? self : globalThis);

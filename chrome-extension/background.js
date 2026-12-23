/**
 * Service worker — MindGraph browser extension (Chrome & Edge).
 * Fetches PNG from /api/web_content_mindmap_png with mgat_ + X-MG-Account headers.
 * Page capture uses doc-extract/page-content-capture.js (file-first + shared DOM text).
 *
 * Download href: offscreen-blobs.js (offscreen BLOBS, data URL fallback).
 * Prompt output language codes: keep in sync with scripts/build_prompt_language_registry.py (_RAW).
 */

importScripts("extension-locales.js");
importScripts("shared-mindgraph.js");
importScripts("account-language.js");
importScripts("extension-storage.js");
importScripts("page-diagram-link.js");
importScripts("extension-security.js");
importScripts("extension-jobs.js");
importScripts("popup-job.js");
importScripts("capture/capture-geometry.js");
importScripts("capture/capture-bitmap.js");
importScripts("capture/capture-import.js");
importScripts("offscreen-blobs.js");
importScripts("capture/video-platform-url.js");
importScripts("capture/video-youtube.js");
importScripts("capture/video-byte.js");
importScripts("capture/video-bilibili.js");
importScripts("capture/video-platforms.js");
importScripts("capture/video-common.js");
importScripts("capture/video-media.js");
importScripts("capture/video-codec.js");
importScripts("capture/video-probe.js");
importScripts("capture/video-store.js");
importScripts("capture/video-fetch.js");
importScripts("capture/video-notify.js");
importScripts("capture/video-lesson.js");
importScripts("capture/video-mindmap.js");
importScripts("vendor/mp4box.all.js");
importScripts("capture/mp4-merge.js");
importScripts("capture/video-remux.js");
importScripts("capture/video-folder.js");
importScripts("capture/video-download-status.js");
importScripts("capture/video-mp4.js");
importScripts("capture/video-watch-register.js");
importScripts("vendor/jszip.min.js");
importScripts("doc-extract/smartedu/models.js");
importScripts("doc-extract/smartedu/url-parser.js");
importScripts("doc-extract/smartedu/token.js");
importScripts("doc-extract/smartedu/nd-auth.js");
importScripts("doc-extract/smartedu/metadata.js");
importScripts("vendor/mux.js");
importScripts("doc-extract/smartedu/hls-mp4.js");
importScripts("doc-extract/smartedu/page-zip.js");
importScripts("doc-extract/smartedu/downloader.js");
importScripts("capture/seminar-send.js");
importScripts("doc-extract/hosts.js");
importScripts("doc-extract/hosts/wenku.js");
importScripts("doc-extract/wenku/preview-notice.js");
importScripts("doc-extract/hosts/docin.js");
importScripts("doc-extract/hosts/smartedu.js");
importScripts("doc-extract/prepare-download.js");
importScripts("doc-extract/engines/jpeg-pdf.js");
importScripts("doc-extract/engines/canvas-pdf.js");
importScripts("doc-extract/engines/html2canvas-pdf.js");
importScripts("doc-extract/engines/dom-article.js");
importScripts("doc-extract/engines/api-binary.js");
importScripts("doc-extract/user-messages.js");
importScripts("doc-extract/cnki/url-parser.js");
importScripts("doc-extract/engines/cnki.js");
importScripts("doc-extract/extract-core.js");
importScripts("mindmate-capture-debug.js");
importScripts("mindmate-capture-progress.js");
importScripts("doc-extract/text/mixed-capture-merge.js");
importScripts("doc-extract/mixed-capture.js");
importScripts("doc-extract/extract-to-markdown.js");
importScripts("doc-extract/page-content-capture.js");
importScripts("doc-extract/text/blob-to-text.js");
importScripts("doc-extract/text/markdown-capture-policy.js");
importScripts("doc-extract/text/browser-pdf-fetch.js");
importScripts("doc-extract/text/pdf-extract-offscreen.js");
importScripts("doc-extract/text/pdf-classify.js");
importScripts("doc-extract/smartedu/pdf-ocr-client.js");
importScripts("doc-extract/smartedu/markdown-extract.js");
importScripts("mindmate-capture.js");
importScripts("generate-mindmap.js");

/**
 * Selected interface language, then the browser locale.
 * @param {string} key
 * @param {string | string[] | undefined} substitutions
 * @returns {string}
 */
function extMsg(key, substitutions) {
  return MindGraphExtensionLocales.message(key, substitutions);
}

/** @type {readonly string[]} */
const PROMPT_OUTPUT_LANGUAGE_CODES = Object.freeze([
  "zh",
  "zh-hant",
  "en",
  "fr",
  "es",
  "ar",
  "ru",
  "pt",
  "de",
  "it",
  "nl",
  "da",
  "ga",
  "cy",
  "fi",
  "is",
  "sv",
  "nn",
  "nb",
  "no",
  "ja",
  "ko",
  "vi",
  "th",
  "id",
  "ms",
  "my",
  "tl",
  "km",
  "lo",
  "hi",
  "bn",
  "ur",
  "ne",
  "he",
  "tr",
  "fa",
  "pl",
  "uk",
  "cs",
  "ro",
  "bg",
  "sk",
  "hu",
  "sl",
  "lv",
  "et",
  "lt",
  "be",
  "el",
  "hr",
  "mk",
  "mt",
  "sr",
  "bs",
  "ka",
  "hy",
  "az",
  "kk",
  "uz",
  "tg",
  "sw",
  "af",
  "yue",
  "lb",
  "li",
  "ca",
  "gl",
  "ast",
  "eu",
  "oc",
  "vec",
  "sc",
  "scn",
  "fur",
  "lmo",
  "lij",
  "fo",
  "sq",
  "szl",
  "ba",
  "tt",
  "acm",
  "ars",
  "arz",
  "apc",
  "acq",
  "prs",
  "aeb",
  "ary",
  "kea",
  "tpi",
  "ydd",
  "sd",
  "si",
  "te",
  "pa",
  "ta",
  "gu",
  "ml",
  "mr",
  "mag",
  "or",
  "awa",
  "mai",
  "as",
  "hne",
  "bho",
  "min",
  "ban",
  "jv",
  "bjn",
  "sun",
  "ceb",
  "pag",
  "ilo",
  "war",
  "ht",
  "pap",
  "br",
  "gd",
  "gv",
  "kw",
  "fy",
  "kn",
  "kok",
  "mni",
  "sat",
  "bo",
  "ug",
  "mn",
  "am",
  "so",
  "zu",
  "xh",
  "st",
  "ts",
  "tn",
  "ve",
  "ss",
  "nr",
  "nso",
  "qu",
  "gn",
  "ay",
  "wo",
  "ha",
  "yo",
  "ig",
]);

/**
 * @returns {Promise<string>}
 */
async function getResolvedLanguageForCapture() {
  try {
    const account = await MindGraphAccountLanguage.refresh();
    if (account && account.promptLanguage) {
      return account.promptLanguage;
    }
  } catch (err) {
    console.error("[MindGraph] account language", err);
  }
  const { uiLanguage } = await chrome.storage.local.get("uiLanguage");
  return MindGraphShared.resolvePromptLanguageFromUiMode(
    uiLanguage,
    chrome.i18n.getUILanguage(),
    Array.from(PROMPT_OUTPUT_LANGUAGE_CODES),
  );
}

MindGraphCapture.resolvePromptLanguage = getResolvedLanguageForCapture;

function normalizeBaseUrl(url) {
  return MindGraphShared.normalizeBaseUrl(url);
}

function sanitizeFilename(title) {
  return MindGraphShared.sanitizeFilename(title);
}

/**
 * @param {string} message
 */
function notifyUser(message) {
  chrome.notifications.create({
    type: "basic",
    iconUrl: "icons/icon128.png",
    title: extMsg("notificationTitle"),
    message,
  });
}

async function ensureContextMenu() {
  await MindGraphExtensionLocales.ensureLoaded();
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "mindgraph-generate",
      title: extMsg("contextMenuGenerate"),
      contexts: ["page"],
    });
    chrome.contextMenus.create({
      id: "mindgraph-extract-document",
      title: extMsg("contextMenuExtractDocument"),
      contexts: ["page"],
    });
  });
}

/**
 * @param {{ progressPort?: chrome.runtime.Port, fromContextMenu?: boolean, smarteduAssets?: Array<object>, smarteduToken?: string }} options
 * @param {number} tabId
 */
async function runExtractDocumentJob(tabId, options) {
  return MindGraphExtensionJobs.withServiceWorkerKeepAlive(() => runExtractDocumentJobBody(tabId, options));
}

/**
 * @param {{ progressPort?: chrome.runtime.Port, fromContextMenu?: boolean, smarteduAssets?: Array<object>, smarteduToken?: string }} options
 * @param {number} tabId
 */
async function runExtractDocumentJobBody(tabId, options) {
  await MindGraphExtensionLocales.ensureLoaded();
  const { progressPort, fromContextMenu, smarteduAssets, smarteduToken } = options;
  const lockOutcome = await MindGraphExtensionJobs.withTabJobLock(tabId, async () => {
  const settings = await chrome.storage.local.get(["saveAs"]);
  const result = await MindGraphDocExtract.runDocumentExtract(tabId, {
    progressPort,
    saveAs: Boolean(settings.saveAs),
    smarteduAssets,
    smarteduToken,
  });
  if (globalThis.MindGraphPopupJob && result) {
    globalThis.MindGraphPopupJob.writeExtract({
      active: false,
      stage: "done",
      ok: result.ok === true,
      error: typeof result.error === "string" ? result.error : "",
      notice: result.notice || "",
      noticeArgs: Array.isArray(result.noticeArgs) ? result.noticeArgs : [],
    });
  }
  if (progressPort) {
    try {
      progressPort.postMessage({ type: "extractResult", ...result });
    } catch {
      /* popup closed */
    }
  }
  if (fromContextMenu) {
    if (result.ok) {
      const noticeMsg = result.notice
        ? extMsg(result.notice, result.noticeArgs || [])
        : "";
      notifyUser(noticeMsg || extMsg("statusExtractDownloadStarted"));
    } else {
      const errKey =
        result.error && result.error.startsWith("err") ? result.error : "errExtractFailed";
      notifyUser(extMsg(errKey) || extMsg("errFailed"));
    }
  }
  return { lockComplete: true };
  });

  if (lockOutcome && lockOutcome.ok === false && lockOutcome.error === "errJobAlreadyRunning") {
    if (progressPort) {
      try {
        progressPort.postMessage({ type: "extractResult", ok: false, error: "errJobAlreadyRunning" });
      } catch {
        /* popup closed */
      }
    }
  }
}

/**
 * @param {chrome.runtime.Port} port
 */
function onDocExtractConnect(port) {
  const base = MindGraphDocExtract.DOC_EXTRACT_PORT;
  const prefix = `${base}-`;
  if (!port.name.startsWith(prefix)) {
    return;
  }
  const rest = port.name.slice(prefix.length);
  if (!/^\d+$/.test(rest)) {
    return;
  }
  const tabId = parseInt(rest, 10);
  if (tabId < 1) {
    return;
  }
  port.onMessage.addListener((msg) => {
    if (!msg || msg.type !== "start") {
      return;
    }
    void runExtractDocumentJob(tabId, {
      progressPort: port,
      fromContextMenu: false,
      smarteduAssets: Array.isArray(msg.smarteduAssets) ? msg.smarteduAssets : undefined,
      smarteduToken: typeof msg.smarteduToken === "string" ? msg.smarteduToken : undefined,
    });
  });
}

chrome.runtime.onInstalled.addListener(() => {
  void ensureContextMenu();
  void MindGraphExtensionStorage.pruneStaleExtensionStorage();
});

chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && (changes.uiLanguage || changes.allowsSimplifiedChinese)) {
    void ensureContextMenu();
  }
});

/**
 * PING: wake MV3 service worker (see popup for optional wake before actions).
 * PNG generation runs in this worker for toolbar, context menu, and keyboard
 * (popup connects with a port for progress; closing the popup does not cancel).
 */
/** @type {Promise<unknown>} */
let accountLanguageChain = Promise.resolve();

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!MindGraphExtensionSecurity.isExtensionSender(sender)) {
    return false;
  }
  if (msg && msg.type === "POPUP_JOB_SNAPSHOT") {
    sendResponse(globalThis.MindGraphPopupJob ? globalThis.MindGraphPopupJob.snapshot() : { ok: true, generate: null, extract: null });
    return false;
  }
  if (msg && msg.type === "ACCOUNT_LANGUAGE") {
    const pageUrl = (sender && sender.url) || (sender && sender.tab && sender.tab.url) || "";
    if (!MindGraphAccountLanguage.isMindGraphHost(pageUrl)) {
      sendResponse({ ok: false });
      return false;
    }
    accountLanguageChain = accountLanguageChain.then(() =>
      MindGraphAccountLanguage.remember(
        {
          ui_language: msg.ui_language,
          prompt_language: msg.prompt_language,
          match_prompt_to_ui: msg.match_prompt_to_ui,
          allows_simplified_chinese: msg.allows_simplified_chinese,
        },
        chrome.i18n.getUILanguage(),
        { source: "page" },
      ),
    ).then(
      () => {
        sendResponse({ ok: true });
      },
      () => {
        sendResponse({ ok: false });
      },
    );
    return true;
  }
  if (msg && msg.type === "PING") {
    setTimeout(() => {
      try {
        sendResponse({ ok: true });
      } catch {
        /* sendResponse may throw if channel already closed */
      }
    }, 0);
    return true;
  }
  if (msg && msg.type === "PREVIEW_EXTRACT" && typeof msg.tabId === "number") {
    const pageUrl = typeof msg.pageUrl === "string" ? msg.pageUrl : "";
    MindGraphDocExtract.previewExtractTarget(pageUrl, msg.tabId).then(sendResponse).catch(() => {
      try {
        sendResponse({ host: { id: "generic" }, pageUrl });
      } catch {
        /* sendResponse may throw if the channel already closed */
      }
    });
    return true;
  }
  if (msg && msg.type === "SAVE_SMARTEDU_TOKEN") {
    const token = MindGraphExtensionSecurity.parseSmartEduToken(msg.token);
    if (!token) {
      sendResponse({ ok: false, error: extMsg("errFailed") });
      return true;
    }
    const macKey = MindGraphExtensionSecurity.parseSmartEduToken(msg.macKey);
    const diffNum = Number(msg.diff);
    const persist = macKey && typeof MindGraphDocExtract.persistSmartEduAuthSession === "function"
      ? MindGraphDocExtract.persistSmartEduAuthSession({
        accessToken: token,
        macKey,
        diff: Number.isFinite(diffNum) ? diffNum : 0,
      })
      : MindGraphDocExtract.persistSmartEduToken(token);
    persist.then(() => {
      sendResponse({ ok: true });
    });
    return true;
  }
  if (msg && msg.type === "SYNC_SMARTEDU_TOKEN") {
    const tabId = typeof msg.tabId === "number" ? msg.tabId : undefined;
    MindGraphDocExtract.discoverSmartEduToken(tabId).then(async (token) => {
      if (token) {
        await MindGraphDocExtract.persistSmartEduToken(token);
        sendResponse({ ok: true, tokenSet: true });
        return;
      }
      sendResponse({ ok: true, tokenSet: false });
    });
    return true;
  }
  if (msg && msg.type === "CAPTURE_MINDMATE_PAGE" && typeof msg.tabId === "number" && msg.tabId > 0) {
    const maxChars = typeof msg.maxMarkdownChars === "number" ? msg.maxMarkdownChars : undefined;
    MindGraphExtensionJobs.withTabJobLock(msg.tabId, async () => {
      const captureOptions = {};
      if (Array.isArray(msg.smarteduAssets)) {
        captureOptions.smarteduAssets = msg.smarteduAssets;
      }
      const parsedToken = MindGraphExtensionSecurity.parseSmartEduToken(msg.smarteduToken);
      if (parsedToken) {
        captureOptions.smarteduToken = parsedToken;
      }
      return MindGraphMindMate.captureMindMatePageContext(msg.tabId, maxChars, captureOptions);
    }).then((result) => {
      const dbg = MindGraphMindMate.captureDebug;
      if (dbg) {
        dbg.log("panel.request", "CAPTURE_MINDMATE_PAGE completed", {
          ok: Boolean(result && result.ok),
          error: result && result.error,
          source: result && result.source,
          markdownLen: result && result.markdown ? result.markdown.length : 0,
        });
      }
      sendResponse(result);
    });
    return true;
  }
  if (MindGraphSeminarSend.handleRuntimeMessage(msg, sender, sendResponse)) {
    return true;
  }
  if (MindGraphCapture.handleRuntimeMessage(msg, sender, sendResponse)) {
    return true;
  }
  if (MindGraphVideoLesson.handleRuntimeMessage(msg, sender, sendResponse)) {
    return true;
  }
  if (MindGraphVideoMp4.handleRuntimeMessage(msg, sender, sendResponse)) {
    return true;
  }
  return false;
});

MindGraphGenerateMindmap.bindPort();
chrome.runtime.onConnect.addListener(onDocExtractConnect);

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (!tab?.id) {
    return;
  }
  if (info.menuItemId === "mindgraph-generate") {
    runGenerateMindmap(tab.id, { fromContextMenu: true });
    return;
  }
  if (info.menuItemId === "mindgraph-extract-document") {
    void runExtractDocumentJob(tab.id, { fromContextMenu: true });
  }
});

chrome.commands.onCommand.addListener((command) => {
  if (command !== "generate-mindmap") {
    return;
  }
  void chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    const tab = tabs[0];
    if (!tab?.id) {
      return;
    }
    runGenerateMindmap(tab.id, { fromContextMenu: true });
  });
});

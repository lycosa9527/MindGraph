/**
 * Shared helpers for MindGraph extension (service worker and popup).
 * @fileoverview URL normalization, PNG filename, HTTP error detail, and API body.
 */
(function (global) {
  "use strict";

  // Same ceiling as DOC_SUMMARY_MAX_INPUT_CHARS. Express accepts 1M input tokens.
  const MAX_PAGE_CHARS = 900000;
  /** MindMate page capture default when caller omits max length. */
  const DEFAULT_MINDMATE_CAPTURE_CHARS = 8000;
  /** Max composed user message length sent to MindMate (Dify). Matches the server message cap. */
  const MINDMATE_API_MESSAGE_MAX_LEN = 48000;
  const FETCH_TIMEOUT_MS = 180000;
  const VERIFY_TIMEOUT_MS = 60000;
  const DEFAULT_MINDGRAPH_BASE_URL = "https://www.mindspringedu.com";
  const MINDMAP_GENERATE_PORT = "mindmap-generate";
  const AI_CONTENT_LEVELS = Object.freeze([
    "general",
    "primary",
    "junior",
    "senior",
    "university",
    "adult",
    "expert",
  ]);
  const DEFAULT_AI_CONTENT_LEVEL = "general";
  const AI_CONTENT_LEVEL_STORAGE_KEY = "aiContentLevel";

  /** @type {readonly { id: string, url: string, labelKey: string }[]} */
  const BASE_URL_PRESETS = Object.freeze([
    { id: "production", url: "https://www.mindspringedu.com", labelKey: "baseUrlPresetProduction" },
    { id: "bayi", url: "https://bayi.mindspringedu.com", labelKey: "baseUrlPresetBayi" },
    { id: "test", url: "https://test.mindspringedu.com", labelKey: "baseUrlPresetTest" },
    { id: "local", url: "http://localhost:9527", labelKey: "baseUrlPresetLocal" },
  ]);

  /**
   * @returns {"edge" | "chrome" | "chromium"}
   */
  function detectExtensionBrowser() {
    const ua = (typeof navigator !== "undefined" && navigator.userAgent) || "";
    if (/Edg\//.test(ua)) {
      return "edge";
    }
    if (/Chrome\//.test(ua)) {
      return "chrome";
    }
    return "chromium";
  }

  /**
   * Server audit label — same extension build, Chrome or Edge host.
   * @returns {"chrome-extension" | "edge-extension"}
   */
  function mgClientHeader() {
    return detectExtensionBrowser() === "edge" ? "edge-extension" : "chrome-extension";
  }

  /**
   * Edge MV3: prefer offscreen blob URLs over service-worker createObjectURL.
   * @returns {boolean}
   */
  function preferOffscreenBlobUrls() {
    return detectExtensionBrowser() === "edge";
  }

  /**
   * @returns {boolean}
   */
  function offscreenApiAvailable() {
    if (typeof chrome !== "undefined" && chrome.offscreen && typeof chrome.offscreen.createDocument === "function") {
      return true;
    }
    if (global.browser && global.browser.offscreen && typeof global.browser.offscreen.createDocument === "function") {
      return true;
    }
    return false;
  }

  /**
   * @returns {boolean}
   */
  function isOffscreenDuplicateError(err) {
    const text = (err && err.message) || String(err || "");
    return /only a single|already exists|offscreen|OFFSCREEN|single offscreen/i.test(text);
  }

  function normalizeBaseUrl(url) {
    const trimmed = (url || "").trim().replace(/\/+$/, "");
    if (!trimmed) {
      return trimmed;
    }
    try {
      const withScheme = trimmed.includes("://") ? trimmed : `https://${trimmed}`;
      const parsed = new URL(withScheme);
      if (parsed.hostname === "mg.mindspringedu.com") {
        return DEFAULT_MINDGRAPH_BASE_URL;
      }
    } catch {
      return trimmed;
    }
    return trimmed;
  }

  /**
   * Resolve stored settings or preset id to the canonical API origin for one of the
   * MindGraph servers (production, Bayi, test, local).
   * @param {string | undefined} storedUrlOrPresetId
   * @returns {string}
   */
  function resolveMindGraphBaseUrl(storedUrlOrPresetId) {
    if (BASE_URL_PRESETS.some((entry) => entry.id === storedUrlOrPresetId)) {
      return baseUrlFromPresetId(storedUrlOrPresetId);
    }
    return baseUrlFromPresetId(resolveBaseUrlPresetId(storedUrlOrPresetId));
  }

  /**
   * @param {{ baseUrl?: string, baseUrlPresetId?: string } | null | undefined} settings
   * @returns {{ presetId: string, baseUrl: string }}
   */
  function resolveMindGraphSettings(settings) {
    const raw = settings && typeof settings === "object" ? settings : {};
    const presetFromStorage =
      typeof raw.baseUrlPresetId === "string" &&
      BASE_URL_PRESETS.some((entry) => entry.id === raw.baseUrlPresetId)
        ? raw.baseUrlPresetId
        : resolveBaseUrlPresetId(raw.baseUrl);
    return {
      presetId: presetFromStorage,
      baseUrl: baseUrlFromPresetId(presetFromStorage),
    };
  }

  /**
   * @param {string | undefined} baseUrl
   * @returns {string}
   */
  function ensureAbsoluteBaseUrl(baseUrl) {
    return resolveMindGraphBaseUrl(baseUrl);
  }

  /**
   * @param {Response} res
   * @returns {string | null}
   */
  function parseDiagramIdFromPngResponse(res) {
    const headerId = (res.headers.get("X-MG-Diagram-Id") || "").trim();
    if (headerId) {
      return headerId;
    }
    const disposition = res.headers.get("Content-Disposition") || "";
    const namedMatch = disposition.match(/filename="mindgraph-([^"]+)\.png"/i);
    if (namedMatch && namedMatch[1] && namedMatch[1] !== "web-content") {
      return namedMatch[1];
    }
    return null;
  }

  /**
   * @param {string | undefined} baseUrl
   * @param {string} diagramId
   * @returns {string | null}
   */
  function buildCanvasDiagramUrl(baseUrl, diagramId) {
    const id = (diagramId || "").trim();
    if (!id) {
      return null;
    }
    const origin = resolveMindGraphBaseUrl(baseUrl);
    return `${origin}/canvas?diagramId=${encodeURIComponent(id)}`;
  }

  /**
   * @param {string | undefined} baseUrl
   * @returns {string}
   */
  function buildLibraryUrl(baseUrl) {
    return `${resolveMindGraphBaseUrl(baseUrl)}/mindgraph`;
  }

  /**
   * @param {string | undefined} presetId
   * @returns {string}
   */
  function baseUrlFromPresetId(presetId) {
    const preset = BASE_URL_PRESETS.find((entry) => entry.id === presetId);
    return preset ? preset.url : DEFAULT_MINDGRAPH_BASE_URL;
  }

  /**
   * @param {string | undefined} storedUrl
   * @returns {string}
   */
  function resolveBaseUrlPresetId(storedUrl) {
    if (BASE_URL_PRESETS.some((entry) => entry.id === storedUrl)) {
      return storedUrl;
    }
    const normalized = normalizeBaseUrl(storedUrl);
    if (!normalized) {
      return "production";
    }
    for (const preset of BASE_URL_PRESETS) {
      if (normalizeBaseUrl(preset.url) === normalized) {
        return preset.id;
      }
    }
    try {
      const withScheme = normalized.includes("://") ? normalized : `https://${normalized}`;
      const parsed = new URL(withScheme);
      if (
        (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1") &&
        (parsed.port === "9527" || parsed.port === "")
      ) {
        return "local";
      }
      for (const preset of BASE_URL_PRESETS) {
        if (new URL(preset.url).host === parsed.host) {
          return preset.id;
        }
      }
    } catch {
      /* ignore invalid URL */
    }
    return "production";
  }

  function sanitizeFilename(title) {
    const base = (title || "mindgraph").replace(/[<>:"/\\|?*\x00-\x1f]/g, "_").slice(0, 80);
    return base.endsWith(".png") ? base : `${base}.png`;
  }

  /**
   * @param {unknown} raw
   * @returns {string}
   */
  function formatDetailValue(raw) {
    if (raw === null || raw === undefined) {
      return "";
    }
    if (typeof raw === "string") {
      return raw;
    }
    if (Array.isArray(raw)) {
      return raw
        .map((item) => {
          if (item && typeof item === "object" && item.msg) {
            const loc = item.loc;
            if (Array.isArray(loc) && loc.length) {
              return `${loc.join(".")}: ${item.msg}`;
            }
            return String(item.msg);
          }
          return formatDetailValue(item);
        })
        .filter(Boolean)
        .join("; ");
    }
    try {
      return JSON.stringify(raw);
    } catch {
      return String(raw);
    }
  }

  /**
   * @param {Response} res
   * @returns {Promise<string>}
   */
  async function parseErrorDetailFromResponse(res) {
    const text = await res.text();
    let detail = text || res.statusText;
    if (text) {
      try {
        const errJson = JSON.parse(text);
        if (errJson && (errJson.detail !== undefined || errJson.message !== undefined)) {
          const raw = errJson.detail !== undefined ? errJson.detail : errJson.message;
          detail = formatDetailValue(raw) || (typeof raw === "string" ? raw : String(raw));
        }
      } catch {
        detail = text.slice(0, 500);
      }
    }
    return detail;
  }

  /**
   * @param {string | undefined} url
   * @returns {boolean}
   */
  function isRestrictedTabUrl(url) {
    if (!url || typeof url !== "string") {
      return true;
    }
    try {
      const parsed = new URL(url);
      if (parsed.protocol === "file:") {
        return false;
      }
      return parsed.protocol !== "http:" && parsed.protocol !== "https:";
    } catch {
      return true;
    }
  }

  /**
   * Chrome/Edge built-in PDF tabs (https://…/file.pdf or file:///…/file.pdf).
   * @param {string | undefined} url
   * @returns {boolean}
   */
  function isBrowserPdfTabUrl(url) {
    if (!url || typeof url !== "string") {
      return false;
    }
    try {
      const parsed = new URL(url);
      if (parsed.protocol !== "http:" && parsed.protocol !== "https:" && parsed.protocol !== "file:") {
        return false;
      }
      if (/\.pdf(\?|#|$)/i.test(parsed.pathname)) {
        return true;
      }
      const hinted =
        parsed.searchParams.get("format") === "pdf" || parsed.searchParams.get("type") === "pdf";
      return hinted;
    } catch {
      return false;
    }
  }

  /**
   * @param {object} payload
   * @param {object} [sizeOpts]
   * @param {number} [sizeOpts.pngWidth]
   * @param {number} [sizeOpts.pngHeight]
   * @returns {object}
   */
  /**
   * Map a BCP-47 / browser UI string to a server prompt language code.
   * @param {string|undefined} raw
   * @param {string[]} allowedCodes
   * @returns {string|null}
   */
  function matchPromptLanguageCode(raw, allowedCodes) {
    const allowedSet = new Set(allowedCodes);
    if (!raw || typeof raw !== "string") {
      return null;
    }
    const s = raw.trim().toLowerCase().replace(/_/g, "-");
    if (!s) {
      return null;
    }
    if (s === "zh-tw" || s === "zh-hk" || s === "zh-hant" || s === "zh-mo") {
      if (allowedSet.has("zh-hant")) {
        return "zh-hant";
      }
      return allowedSet.has("zh") ? "zh" : null;
    }
    if (s === "zh-cn" || s === "zh-hans" || s === "zh-sg") {
      return "zh";
    }
    if (allowedSet.has(s)) {
      return s;
    }
    const primary = s.split("-")[0];
    if (allowedSet.has(primary)) {
      return primary;
    }
    if (s.length >= 2) {
      const two = s.slice(0, 2);
      if (allowedSet.has(two)) {
        return two;
      }
    }
    return null;
  }

  /**
   * Diagram output language. An explicit picker choice wins. Match browser maps the
   * browser UI language onto the prompt-output registry; unknown tags use English.
   * @param {string|undefined} uiMode
   * @param {string|undefined} browserUiLang
   * @param {string[]} allowedCodes
   * @returns {string}
   */
  function resolvePromptLanguageFromUiMode(uiMode, browserUiLang, allowedCodes) {
    const allowedSet = new Set(allowedCodes);
    const locales =
      typeof MindGraphExtensionLocales !== "undefined" ? MindGraphExtensionLocales : null;
    const mode = locales
      ? locales.normalizeUiLanguage(uiMode)
      : (uiMode || "auto").toString();
    if (mode !== "auto") {
      if (locales) {
        const prompt = locales.promptFor(mode);
        if (prompt && allowedSet.has(prompt)) {
          return prompt;
        }
      }
      if (mode === "en") {
        return allowedSet.has("en") ? "en" : "zh";
      }
      if (mode === "zh" || mode === "zh_CN") {
        return "zh";
      }
      if (mode === "zh-tw" || mode === "zh_TW") {
        return allowedSet.has("zh-hant") ? "zh-hant" : "zh";
      }
    }
    const fromBrowser = matchPromptLanguageCode(browserUiLang, allowedCodes);
    if (fromBrowser) {
      return fromBrowser;
    }
    return allowedSet.has("en") ? "en" : "zh";
  }

  /**
   * Fetch init for MindGraph mgat API calls — never attach site session cookies.
   * @param {RequestInit} [init]
   * @returns {RequestInit}
   */
  function mgatFetchInit(init) {
    const base = init && typeof init === "object" ? { ...init } : {};
    base.credentials = "omit";
    return base;
  }

  /**
   * Popup connects with the tab id in the port name so generation starts
   * before the first message. `-video` means the user ticked the video box.
   * @param {number} tabId
   * @param {boolean} includeVideo
   * @returns {string}
   */
  function mindmapGeneratePortName(tabId, includeVideo) {
    const name = `${MINDMAP_GENERATE_PORT}-${tabId}`;
    return includeVideo ? `${name}-video` : name;
  }

  /**
   * @param {string} portName
   * @returns {{ tabId: number, includeVideo: boolean } | null}
   */
  function parseMindmapGeneratePort(portName) {
    const prefix = `${MINDMAP_GENERATE_PORT}-`;
    if (typeof portName !== "string" || !portName.startsWith(prefix)) {
      return null;
    }
    let rest = portName.slice(prefix.length);
    let includeVideo = false;
    if (rest.endsWith("-video")) {
      includeVideo = true;
      rest = rest.slice(0, -"-video".length);
    }
    if (!/^\d+$/.test(rest)) {
      return null;
    }
    const tabId = parseInt(rest, 10);
    if (tabId < 1) {
      return null;
    }
    return { tabId, includeVideo };
  }

  /**
   * @param {unknown} value
   * @returns {string}
   */
  function normalizeAiContentLevel(value) {
    const key = typeof value === "string" ? value.trim().toLowerCase() : "";
    return AI_CONTENT_LEVELS.indexOf(key) >= 0 ? key : DEFAULT_AI_CONTENT_LEVEL;
  }

  function buildPngRequestBody(payload, sizeOpts) {
    const body = {
      page_content: payload.page_content,
      content_format: payload.content_format || "text/plain",
      page_title: payload.page_title || null,
      page_url: payload.page_url || null,
      language: payload.language || "zh",
      ai_content_level: normalizeAiContentLevel(payload.ai_content_level),
    };
    if (payload.source_kind === "video") {
      body.source_kind = "video";
    }
    if (!sizeOpts) {
      return body;
    }
    const w = sizeOpts.pngWidth;
    const h = sizeOpts.pngHeight;
    if (typeof w === "number" && w >= 400 && w <= 4000) {
      body.width = Math.round(w);
    }
    if (typeof h === "number" && h >= 300 && h <= 3000) {
      body.height = Math.round(h);
    }
    return body;
  }

  /**
   * @returns {string}
   */
  function newRequestId() {
    if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
      return crypto.randomUUID();
    }
    return `mg-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
  }

  /**
   * Wake the MV3 service worker before long connect/sendMessage calls.
   * @returns {Promise<boolean>}
   */
  function pingServiceWorker() {
    return new Promise((resolve) => {
      if (typeof chrome === "undefined" || !chrome.runtime || !chrome.runtime.sendMessage) {
        resolve(false);
        return;
      }
      chrome.runtime.sendMessage({ type: "PING" }, (res) => {
        void chrome.runtime.lastError;
        resolve(Boolean(res && res.ok));
      });
    });
  }

  const MindGraphShared = {
    MAX_PAGE_CHARS,
    DEFAULT_MINDMATE_CAPTURE_CHARS,
    MINDMATE_API_MESSAGE_MAX_LEN,
    FETCH_TIMEOUT_MS,
    VERIFY_TIMEOUT_MS,
    DEFAULT_MINDGRAPH_BASE_URL,
    BASE_URL_PRESETS,
    MINDMAP_GENERATE_PORT,
    AI_CONTENT_LEVELS,
    DEFAULT_AI_CONTENT_LEVEL,
    AI_CONTENT_LEVEL_STORAGE_KEY,
    normalizeAiContentLevel,
    normalizeBaseUrl,
    resolveMindGraphBaseUrl,
    resolveMindGraphSettings,
    ensureAbsoluteBaseUrl,
    parseDiagramIdFromPngResponse,
    buildCanvasDiagramUrl,
    buildLibraryUrl,
    baseUrlFromPresetId,
    resolveBaseUrlPresetId,
    sanitizeFilename,
    parseErrorDetailFromResponse,
    isRestrictedTabUrl,
    isBrowserPdfTabUrl,
    mindmapGeneratePortName,
    parseMindmapGeneratePort,
    buildPngRequestBody,
    newRequestId,
    pingServiceWorker,
    matchPromptLanguageCode,
    resolvePromptLanguageFromUiMode,
    detectExtensionBrowser,
    mgClientHeader,
    preferOffscreenBlobUrls,
    offscreenApiAvailable,
    isOffscreenDuplicateError,
    mgatFetchInit,
  };
  if (global && typeof global === "object") {
    global.MindGraphShared = MindGraphShared;
  }
})(typeof self !== "undefined" ? self : typeof globalThis !== "undefined" ? globalThis : this);

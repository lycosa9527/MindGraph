/**
 * Popup UI — i18n via extension-locales.js (43 picker languages).
 * After sign-in, the account language drives this panel, diagrams, and MindMate together.
 */

/* global MindGraphShared, MindGraphMindMate, MindGraphExtensionStorage, MindGraphExtensionLocales, MindGraphAccountLanguage, MindGraphCapturePanel, MindGraphPopupJob, MindGraphGenerateAudienceLevel */

const STAGE_I18N = {
  reading: "stageReadingPage",
  downloading: "videoLessonDownloading",
  extracting: "videoLessonExtracting",
  uploading: "videoLessonUploading",
  transcribing: "videoLessonTranscribing",
  sending: "stageSending",
  serverProcessing: "stageServerProcessing",
  receiving: "stageReceiving",
  saving: "stageSaving",
};

const VIDEO_STAGE_WIDTH_PCT = {
  reading: 8,
  downloading: 24,
  extracting: 36,
  uploading: 46,
  transcribing: 62,
  sending: 74,
  serverProcessing: 86,
  receiving: 94,
  saving: 100,
};

const VIDEO_PROGRESS_STAGES = {
  downloading: true,
  extracting: true,
  uploading: true,
  transcribing: true,
};

let generateFromVideo = false;

const EXTRACT_STAGE_I18N = {
  preparing: "extractStagePreparing",
  scrolling: "extractStageScrolling",
  collecting: "extractStageCollecting",
  assembling: "extractStageAssembling",
  downloading: "extractStageDownloading",
};

const EXTRACT_STAGE_WIDTH_PCT = {
  preparing: 15,
  scrolling: 35,
  collecting: 55,
  assembling: 75,
  downloading: 100,
};

const STAGE_WIDTH_PCT = {
  reading: 20,
  sending: 40,
  serverProcessing: 60,
  receiving: 80,
  saving: 100,
};

/** Effective picker code after Match browser is resolved. */
let i18nMode = "en";
/** False once /api/auth/me says this account cannot use Simplified Chinese. */
let allowSimplifiedChinese = true;

const VERIFY_TIMEOUT_MS = MindGraphShared.VERIFY_TIMEOUT_MS;

/**
 * @param {string} key
 * @param {string[] | undefined} substitutions
 * @returns {string}
 */
function t(key, substitutions) {
  return MindGraphExtensionLocales.message(key, substitutions);
}

/**
 * @param {string | undefined} code
 * @returns {string}
 */
function userFacingError(code) {
  if (!code) {
    return t("errExtractFailed");
  }
  const text = t(code);
  if (text && text !== code) {
    return text;
  }
  return code;
}

/**
 * @returns {Promise<boolean>}
 */
async function mindGraphCredentialsComplete() {
  const data = await chrome.storage.local.get(["baseUrl", "baseUrlPresetId", "account", "token"]);
  const resolved = MindGraphShared.resolveMindGraphSettings(data);
  const account = (data.account || "").trim();
  const token = (data.token || "").trim();
  return Boolean(resolved.baseUrl && account && token);
}

/**
 * Generate tab: inline status and a system notification.
 * @param {HTMLElement | null} statusElement
 * @param {string} messageKey
 */
function notifyGenerateError(statusElement, messageKey) {
  const text = t(messageKey);
  if (statusElement) {
    setStatus(statusElement, text, "err");
  }
  if (typeof chrome !== "undefined" && chrome.notifications && chrome.notifications.create) {
    chrome.notifications.create({
      type: "basic",
      iconUrl: "icons/icon128.png",
      title: t("notificationTitle"),
      message: text,
    });
  }
}

/**
 * Progress bar + label; used by the SW progress port while generating.
 * @param {string} stage
 */
function setProgressStage(stage, extra) {
  const fromVideo = (extra && extra.video === true) || VIDEO_PROGRESS_STAGES[stage] === true;
  if (fromVideo) {
    generateFromVideo = true;
  }
  const widths = generateFromVideo ? VIDEO_STAGE_WIDTH_PCT : STAGE_WIDTH_PCT;
  let key = STAGE_I18N[stage] || EXTRACT_STAGE_I18N[stage];
  if (stage === "reading" && extra && extra.video === true) {
    key = "videoLessonReading";
  }
  const pct = widths[stage] ?? EXTRACT_STAGE_WIDTH_PCT[stage];
  applyProgressStage(document.getElementById("progress-stage"), document.getElementById("progress-fill"), key, pct);
  if (stage !== "downloading" || !extra || !key) {
    return;
  }
  const clip = globalThis.MindGraphVideoDownloadStatus;
  const detail = clip
    ? clip.formatClipProgress({
        active: true,
        received: extra.received,
        total: extra.total,
        speed: extra.speed,
      })
    : "";
  const stageEl = document.getElementById("progress-stage");
  if (detail && stageEl) {
    stageEl.textContent = `${t(key)} ${detail}`;
  }
}

/**
 * @param {HTMLElement | null} elStage
 * @param {HTMLElement | null} elFill
 * @param {string | undefined} key
 * @param {number | undefined} pct
 */
function applyProgressStage(elStage, elFill, key, pct) {
  if (key && elStage) {
    elStage.textContent = t(key);
  }
  if (typeof pct === "number" && elFill) {
    elFill.style.width = `${pct}%`;
    elFill.classList.add("is-active");
  }
}

/**
 * Progress bar for the Download tab extract flow.
 * @param {string} stage
 */
function setDownloadExtractProgressStage(stage, detail) {
  const total = detail && typeof detail.total === "number" ? detail.total : 0;
  const done = detail && typeof detail.done === "number" ? detail.done : 0;
  if (total > 0) {
    const elStage = document.getElementById("download-progress-stage");
    const elFill = document.getElementById("download-progress-fill");
    if (elStage) {
      elStage.textContent = `${done}/${total}`;
    }
    if (elFill) {
      const pct = Math.max(0, Math.min(100, Math.round((done / total) * 100)));
      elFill.style.width = `${pct}%`;
      elFill.classList.add("is-active");
    }
    return;
  }
  const key = EXTRACT_STAGE_I18N[stage];
  const pct = EXTRACT_STAGE_WIDTH_PCT[stage];
  applyProgressStage(
    document.getElementById("download-progress-stage"),
    document.getElementById("download-progress-fill"),
    key,
    pct,
  );
}

/**
 * @returns {Promise<void>}
 */
async function initI18n() {
  await MindGraphExtensionLocales.ensureLoaded();
  i18nMode = MindGraphExtensionLocales.effectiveCode();
}

/**
 * BCP-47 for Intl
 * @returns {string}
 */
function getEffectiveBcpForIntl() {
  const entry = MindGraphExtensionLocales.entryFor(i18nMode);
  if (entry) {
    return entry.intl;
  }
  return chrome.i18n.getUILanguage() || "en";
}

/**
 * @param {HTMLSelectElement} selectEl
 * @param {string | undefined} selectedPresetId
 */
function populateBaseUrlSelect(selectEl, selectedPresetId) {
  if (!selectEl) {
    return;
  }
  const current = selectedPresetId || selectEl.value || "production";
  selectEl.textContent = "";
  for (const preset of MindGraphShared.BASE_URL_PRESETS) {
    const opt = document.createElement("option");
    opt.value = preset.id;
    opt.textContent = t(preset.labelKey);
    selectEl.appendChild(opt);
  }
  const resolved = MindGraphShared.resolveBaseUrlPresetId(current);
  selectEl.value = MindGraphShared.BASE_URL_PRESETS.some((entry) => entry.id === resolved)
    ? resolved
    : "production";
}

/**
 * @param {HTMLSelectElement} selectEl
 * @returns {string}
 */
function readBaseUrlFromSelect(selectEl) {
  return MindGraphShared.baseUrlFromPresetId(selectEl ? selectEl.value : "production");
}

/**
 * @param {HTMLSelectElement | null} selectEl
 * @param {HTMLElement | null} warningEl
 */
function updateLocalServerWarning(selectEl, warningEl) {
  if (!selectEl || !warningEl) {
    return;
  }
  warningEl.hidden = selectEl.value !== "local";
}

/**
 * @param {HTMLSelectElement} selectEl
 */
/**
 * @param {string | null | undefined} stored
 * @returns {string}
 */
function uiLanguageForAccount(stored) {
  const mode = MindGraphExtensionLocales.normalizeUiLanguage(stored);
  if (!allowSimplifiedChinese && mode === "zh") {
    return "en";
  }
  return mode;
}

function populateUiLanguageSelect(selectEl) {
  if (!selectEl) {
    return;
  }
  selectEl.textContent = "";
  const auto = document.createElement("option");
  auto.value = "auto";
  auto.textContent = t("optionLangAuto");
  selectEl.appendChild(auto);
  MindGraphExtensionLocales.pickerLocales(allowSimplifiedChinese).forEach((entry) => {
    const opt = document.createElement("option");
    opt.value = entry.code;
    opt.textContent = entry.nativeName;
    selectEl.appendChild(opt);
  });
}

function applyLocaleToDocument() {
  const entry = MindGraphExtensionLocales.entryFor(i18nMode);
  document.documentElement.lang = entry ? entry.intl : getEffectiveBcpForIntl();
  document.documentElement.dir = entry && entry.rtl ? "rtl" : "ltr";
  document.title = t("appTitle");
}

function applyI18n() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key) {
      el.textContent = t(key);
    }
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder");
    if (key) {
      el.placeholder = t(key);
    }
  });
  document.querySelectorAll("[data-i18n-aria-label]").forEach((el) => {
    const key = el.getAttribute("data-i18n-aria-label");
    if (key) {
      const label = t(key);
      el.setAttribute("aria-label", label);
      el.setAttribute("title", label);
    }
  });
  if (window.MindGraphGenerateAudienceLevel) {
    window.MindGraphGenerateAudienceLevel.refreshActive();
  }
}

/**
 * @param {HTMLElement} el
 * @param {string} text
 * @param {string} kind
 */
function setStatus(el, text, kind) {
  el.textContent = text || "";
  el.classList.remove("ok", "err", "is-loading");
  if (kind === "ok") {
    el.classList.add("ok");
  } else if (kind === "err") {
    el.classList.add("err");
  } else if (kind === "loading") {
    el.classList.add("is-loading");
  }
}

/**
 * @param {string} baseUrl
 * @param {string} account
 * @param {string} token
 * @returns {Promise<{ ok: true, allowsSimplifiedChinese: boolean, accountLanguage: { uiLanguage: string, promptLanguage: string, allowsSimplifiedChinese: boolean } | null } | { ok: false, error: string }>}
 */
async function verifyCredentials(baseUrl, account, token) {
  const origin = baseUrl.replace(/\/+$/, "");
  const url = `${origin}/api/auth/me`;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), VERIFY_TIMEOUT_MS);
  try {
    const res = await fetch(url, MindGraphShared.mgatFetchInit({
      method: "GET",
      signal: controller.signal,
      headers: {
        Authorization: `Bearer ${token}`,
        "X-MG-Account": account,
        "X-MG-Client": MindGraphShared.mgClientHeader(),
        "X-Request-Id": MindGraphShared.newRequestId(),
      },
    }));
    clearTimeout(timeoutId);
    if (res.ok) {
      let accountLanguage = null;
      try {
        const body = await res.json();
        if (body && typeof body === "object") {
          accountLanguage = await MindGraphAccountLanguage.remember(body, chrome.i18n.getUILanguage());
        }
      } catch (err) {
        console.error("[MindGraph] auth/me language policy", err);
      }
      return {
        ok: true,
        allowsSimplifiedChinese: accountLanguage ? accountLanguage.allowsSimplifiedChinese : true,
        accountLanguage,
      };
    }
    const detail = await MindGraphShared.parseErrorDetailFromResponse(res);
    return { ok: false, error: t("errApi", [String(res.status), detail]) };
  } catch (e) {
    clearTimeout(timeoutId);
    if (e && e.name === "AbortError") {
      console.error("[MindGraph] verifyCredentials timeout", VERIFY_TIMEOUT_MS, "ms", url);
      return { ok: false, error: t("errVerifyTimeout") };
    }
    const short = String(e?.message || e).slice(0, 200);
    console.error("[MindGraph] verifyCredentials", short);
    return { ok: false, error: t("errNetworkDetail", [short]) };
  }
}

/**
 * @param {HTMLInputElement} baseUrl
 * @param {HTMLInputElement} account
 * @param {HTMLInputElement} token
 * @param {HTMLElement} hint
 */
async function updateTokenExpiresHint(baseUrl, account, token, hint) {
  if (!hint) {
    return;
  }
  const origin = MindGraphShared.normalizeBaseUrl(baseUrl);
  const acc = (account || "").trim();
  const tok = (token || "").trim();
  if (!origin || !acc || !tok) {
    hint.textContent = "";
    return;
  }
  const url = `${origin}/api/auth/api-token`;
  try {
    const res = await fetch(url, MindGraphShared.mgatFetchInit({
      method: "GET",
      headers: {
        Authorization: `Bearer ${tok}`,
        "X-MG-Account": acc,
        "X-MG-Client": MindGraphShared.mgClientHeader(),
        "X-Request-Id": MindGraphShared.newRequestId(),
      },
    }));
    if (!res.ok) {
      hint.textContent = t("tokenStatusUnknown");
      return;
    }
    const j = await res.json();
    if (!j.exists || j.is_active === false) {
      hint.textContent = t("tokenStatusNoToken");
      return;
    }
    if (!j.expires_at) {
      hint.textContent = t("tokenStatusNoToken");
      return;
    }
    const exp = new Date(j.expires_at);
    if (Number.isNaN(exp.getTime())) {
      hint.textContent = t("tokenStatusUnknown");
      return;
    }
    if (exp.getTime() <= Date.now()) {
      hint.textContent = t("tokenStatusExpired");
      return;
    }
    const bcp = getEffectiveBcpForIntl();
    const formatted = exp.toLocaleString(bcp, { dateStyle: "short", timeStyle: "short" });
    hint.textContent = t("tokenStatusValid", [formatted]);
  } catch (e) {
    console.error("[MindGraph] api-token", e);
    hint.textContent = t("tokenStatusUnknown");
  }
}

async function startPopup() {
  await initI18n();
  const generateView = document.getElementById("generate-view");
  const captureView = document.getElementById("capture-view");
  const mindmateView = document.getElementById("mindmate-view");
  const downloadView = document.getElementById("download-view");
  const settingsView = document.getElementById("settings-view");
  const tabGenerate = document.getElementById("tab-generate");
  const tabCapture = document.getElementById("tab-capture");
  const tabMindmate = document.getElementById("tab-mindmate");
  const tabDownload = document.getElementById("tab-download");
  const tabSettings = document.getElementById("tab-settings");
  const mainView = generateView;
  const btnGenerate = document.getElementById("btn-generate");
  const btnSave = document.getElementById("btn-save");
  const statusEl = document.getElementById("status");
  const settingsStatus = document.getElementById("settings-status");
  const fieldBaseUrl = document.getElementById("field-base-url");
  const fieldAccount = document.getElementById("field-account");
  const fieldToken = document.getElementById("field-token");
  const fieldSaveAs = document.getElementById("field-save-as");
  const fieldPngWidth = document.getElementById("field-png-width");
  const fieldPngHeight = document.getElementById("field-png-height");
  const fieldUiLanguage = document.getElementById("field-ui-language");
  const fieldTokenExpires = document.getElementById("field-token-expires");
  const fieldLocalServerWarning = document.getElementById("field-local-server-warning");
  const progressWrap = document.getElementById("progress-wrap");
  const progressFill = document.getElementById("progress-fill");
  const progressStage = document.getElementById("progress-stage");
  const linkViewDiagram = document.getElementById("link-view-diagram");
  const libraryFullNote = document.getElementById("library-full-note");

  if (
    !generateView ||
    !captureView ||
    !mindmateView ||
    !downloadView ||
    !settingsView ||
    !tabGenerate ||
    !tabCapture ||
    !tabMindmate ||
    !tabDownload ||
    !tabSettings ||
    !mainView ||
    !btnGenerate ||
    !btnSave ||
    !fieldBaseUrl ||
    !fieldAccount ||
    !fieldToken ||
    !fieldSaveAs ||
    !fieldPngWidth ||
    !fieldPngHeight ||
    !fieldUiLanguage
  ) {
    console.error("[MindGraph] popup DOM missing");
    return;
  }

  /** @type {Array<HTMLButtonElement>} */
  const mainTabButtons = [tabGenerate, tabCapture, tabMindmate, tabDownload, tabSettings];

  /**
   * @param {boolean} disabled
   */
  function setMainTabsDisabled(disabled) {
    for (const btn of mainTabButtons) {
      btn.disabled = disabled;
    }
  }

  /** @type {"generate" | "capture" | "mindmate" | "download" | "settings"} */
  let activeMainTab = "generate";

  /** @type {{ onTabShown?: () => void } | null} */
  let mindmatePanel = null;
  /** @type {{ onTabShown?: () => void } | null} */
  let capturePanel = null;
  /** @type {{ refresh: () => Promise<void>, includeVideo: () => boolean, setBusy: (busy: boolean) => void } | null} */
  let generateVideo = null;
  /** @type {{ refreshLabels: () => void, setBusy: (busy: boolean) => void, persistCurrent: () => Promise<string> } | null} */
  let generateLevel = null;

  function loadSettingsFields() {
    setStatus(settingsStatus, "", "");
    chrome.storage.local.get(
      [
        "baseUrl",
        "baseUrlPresetId",
        "account",
        "token",
        "saveAs",
        "uiLanguage",
        "languageFromAccount",
        "pngWidth",
        "pngHeight",
      ],
      (data) => {
        populateBaseUrlSelect(
          fieldBaseUrl,
          data.baseUrlPresetId ||
            MindGraphShared.resolveBaseUrlPresetId(
              data.baseUrl || MindGraphShared.DEFAULT_MINDGRAPH_BASE_URL,
            ),
        );
        updateLocalServerWarning(fieldBaseUrl, fieldLocalServerWarning);
        fieldAccount.value = data.account || "";
        fieldToken.value = data.token || "";
        fieldSaveAs.checked = Boolean(data.saveAs);
        fieldUiLanguage.value = uiLanguageForAccount(data.uiLanguage);
        fieldUiLanguage.disabled = data.languageFromAccount === true;
        const languageHint = document.getElementById("field-ui-language-hint");
        if (languageHint) {
          languageHint.hidden = data.languageFromAccount !== true;
        }
        if (typeof data.pngWidth === "number") {
          fieldPngWidth.value = String(data.pngWidth);
        } else {
          fieldPngWidth.value = "";
        }
        if (typeof data.pngHeight === "number") {
          fieldPngHeight.value = String(data.pngHeight);
        } else {
          fieldPngHeight.value = "";
        }
        void updateTokenExpiresHint(
          readBaseUrlFromSelect(fieldBaseUrl),
          fieldAccount.value,
          fieldToken.value,
          fieldTokenExpires,
        );
      },
    );
  }

  /**
   * @param {"generate" | "capture" | "mindmate" | "download" | "settings"} tab
   * @returns {Promise<void>}
   */
  async function switchMainTab(tab) {
    activeMainTab = tab;
    generateView.hidden = tab !== "generate";
    captureView.hidden = tab !== "capture";
    mindmateView.hidden = tab !== "mindmate";
    downloadView.hidden = tab !== "download";
    settingsView.hidden = tab !== "settings";
    tabGenerate.classList.toggle("is-active", tab === "generate");
    tabCapture.classList.toggle("is-active", tab === "capture");
    tabMindmate.classList.toggle("is-active", tab === "mindmate");
    tabDownload.classList.toggle("is-active", tab === "download");
    tabSettings.classList.toggle("is-active", tab === "settings");
    tabGenerate.setAttribute("aria-selected", tab === "generate" ? "true" : "false");
    tabCapture.setAttribute("aria-selected", tab === "capture" ? "true" : "false");
    tabMindmate.setAttribute("aria-selected", tab === "mindmate" ? "true" : "false");
    tabDownload.setAttribute("aria-selected", tab === "download" ? "true" : "false");
    tabSettings.setAttribute("aria-selected", tab === "settings" ? "true" : "false");
    if (tab === "generate") {
      await refreshLibraryLinkForActiveTab();
      if (generateVideo) {
        void generateVideo.refresh();
      }
    }
    if (window.MindGraphPopupJob) {
      void window.MindGraphPopupJob.saveTab(tab);
    }
    if (tab === "download") {
      await loadExtractPreview();
      if (capturePanel && capturePanel.onDownloadShown) {
        capturePanel.onDownloadShown();
      }
    }
    if (tab === "settings") {
      loadSettingsFields();
    }
    if (tab === "mindmate" && mindmatePanel && mindmatePanel.onTabShown) {
      mindmatePanel.onTabShown();
    }
    if (tab === "capture" && capturePanel && capturePanel.onTabShown) {
      capturePanel.onTabShown();
    }
  }

  tabGenerate.addEventListener("click", () => {
    void switchMainTab("generate");
  });
  tabCapture.addEventListener("click", () => {
    void switchMainTab("capture");
  });
  tabMindmate.addEventListener("click", () => {
    void switchMainTab("mindmate");
  });
  tabDownload.addEventListener("click", () => {
    void switchMainTab("download");
  });
  tabSettings.addEventListener("click", () => {
    void switchMainTab("settings");
  });

  mindmatePanel = MindGraphMindMate.initMindMatePanel({
    t,
    newRequestId: MindGraphShared.newRequestId,
    getCredentials: async () => {
      const data = await chrome.storage.local.get(["baseUrl", "baseUrlPresetId", "account", "token"]);
      const resolvedServer = MindGraphShared.resolveMindGraphSettings(data);
      return {
        baseUrl: resolvedServer.baseUrl,
        account: data.account || "",
        token: data.token || "",
      };
    },
    getActiveTabId: async () => {
      let tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
      if (tabs[0]?.id) {
        return tabs[0].id;
      }
      tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      return tabs[0]?.id ?? null;
    },
    setMainTabsDisabled,
    switchMainTab,
    view: mindmateView,
    setupHint: document.getElementById("mindmate-setup-hint"),
    chatWrap: document.getElementById("mindmate-chat-wrap"),
    messagesEl: document.getElementById("mindmate-messages"),
    inputEl: document.getElementById("mindmate-input"),
    btnSend: document.getElementById("btn-mindmate-send"),
    btnStop: document.getElementById("btn-mindmate-stop"),
    btnNew: document.getElementById("btn-mindmate-new"),
    linkWeb: document.getElementById("link-mindmate-web"),
    statusEl: document.getElementById("mindmate-status"),
    pageContextNoticeEl: document.getElementById("mindmate-page-context-notice"),
    btnGoSettings: document.getElementById("btn-mindmate-go-settings"),
    includePageCheckbox: document.getElementById("mindmate-include-page"),
    historyListEl: document.getElementById("mindmate-history-list"),
  });

  if (window.MindGraphSeminarSendPanel) {
    window.MindGraphSeminarSendPanel.init({
      t,
      statusEl: document.getElementById("capture-status"),
      getActiveTab: async () => {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        return tab;
      },
    });
  }

  const btnStartCapture = document.getElementById("btn-start-capture");
  const captureStatus = document.getElementById("capture-status");
  const linkCapturedDiagram = document.getElementById("link-captured-diagram");
  if (btnStartCapture && captureStatus && linkCapturedDiagram) {
    capturePanel = MindGraphCapturePanel.initCapturePanel({
      t,
      btnStart: btnStartCapture,
      statusEl: captureStatus,
      linkEl: linkCapturedDiagram,
      getActiveTab: async () => {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        return tab;
      },
      onCaptureActive: () => {
        void switchMainTab("capture");
      },
    });
  }

  const popupJobs = window.MindGraphPopupJob
    ? window.MindGraphPopupJob.bindPopup({
        t,
        setStatus,
        setProgressStage,
        setDownloadExtractProgressStage,
        setProgressVisible,
        setDownloadProgressVisible,
        setMainTabsDisabled,
        showDiagram: showGeneratedDiagramLink,
        userFacingError,
      })
    : null;

  generateVideo = window.MindGraphGenerateVideo ? window.MindGraphGenerateVideo.init() : null;
  generateLevel = window.MindGraphGenerateAudienceLevel
    ? window.MindGraphGenerateAudienceLevel.init({ t })
    : null;

  const openedForCapture = new URLSearchParams(window.location.search).get("capture") === "1";
  const captureOn = Boolean(capturePanel && (openedForCapture || (await capturePanel.captureIsActive())));
  const lessonOn = Boolean(capturePanel && (await capturePanel.lessonIsActive()));
  const clipOn = Boolean(capturePanel && (await capturePanel.clipIsActive()));
  let jobSnap = null;
  try {
    jobSnap = await chrome.runtime.sendMessage({ type: "POPUP_JOB_SNAPSHOT" });
  } catch (err) {
    console.info("[MindGraph] popup job", err && err.message);
  }
  const generateOn = Boolean(jobSnap && jobSnap.ok === true && jobSnap.generate && jobSnap.generate.active === true);
  const extractOn = Boolean(jobSnap && jobSnap.ok === true && jobSnap.extract && jobSnap.extract.active === true);
  if (captureOn || lessonOn) {
    await switchMainTab("capture");
  } else if (generateVideo) {
    void generateVideo.refresh();
  }

  /**
   * @param {string | undefined} baseUrl
   * @param {string | undefined} account
   * @param {string | undefined} token
   * @returns {Promise<void>}
   */
  /**
   * @param {{ uiLanguage: string, promptLanguage: string, allowsSimplifiedChinese: boolean } | null} accountLanguage
   * @returns {Promise<void>}
   */
  async function showSyncedLanguage(accountLanguage) {
    if (!accountLanguage) {
      return;
    }
    allowSimplifiedChinese = accountLanguage.allowsSimplifiedChinese !== false;
    const next = uiLanguageForAccount(accountLanguage.uiLanguage);
    fieldUiLanguage.disabled = true;
    const languageHint = document.getElementById("field-ui-language-hint");
    if (languageHint) {
      languageHint.hidden = false;
    }
    if (fieldUiLanguage.value === next && i18nMode === next) {
      return;
    }
    await initI18n();
    applyLocaleToDocument();
    populateBaseUrlSelect(fieldBaseUrl, fieldBaseUrl.value);
    updateLocalServerWarning(fieldBaseUrl, fieldLocalServerWarning);
    fieldUiLanguage.disabled = true;
    populateUiLanguageSelect(fieldUiLanguage);
    fieldUiLanguage.value = next;
    fieldUiLanguage.disabled = true;
    applyI18n();
    if (capturePanel && capturePanel.onTabShown) {
      capturePanel.onTabShown();
    }
    await updateTokenExpiresHint(
      readBaseUrlFromSelect(fieldBaseUrl),
      fieldAccount.value,
      fieldToken.value,
      fieldTokenExpires,
    );
  }

  async function refreshSimplifiedChinesePolicy(baseUrl, account, token) {
    const origin = MindGraphShared.normalizeBaseUrl(baseUrl || "");
    const acc = (account || "").trim();
    const tok = (token || "").trim();
    if (!origin || !acc || !tok) {
      return;
    }
    const verified = await verifyCredentials(origin, acc, tok);
    if (!verified.ok) {
      return;
    }
    await showSyncedLanguage(verified.accountLanguage);
  }

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== "local") {
      return;
    }
    if (!changes.uiLanguage && !changes.languageFromAccount && !changes.allowsSimplifiedChinese) {
      return;
    }
    chrome.storage.local.get(
      ["uiLanguage", "promptLanguage", "allowsSimplifiedChinese", "languageFromAccount"],
      (data) => {
        if (!data || data.languageFromAccount !== true) {
          return;
        }
        void showSyncedLanguage({
          uiLanguage: typeof data.uiLanguage === "string" ? data.uiLanguage : "en",
          promptLanguage: typeof data.promptLanguage === "string" ? data.promptLanguage : "en",
          allowsSimplifiedChinese: data.allowsSimplifiedChinese !== false,
        });
      },
    );
  });

  const storedLanguage = await chrome.storage.local.get([
    "uiLanguage",
    "allowsSimplifiedChinese",
    "languageFromAccount",
    "baseUrl",
    "account",
    "token",
  ]);
  allowSimplifiedChinese = storedLanguage.allowsSimplifiedChinese !== false;
  if (!allowSimplifiedChinese && MindGraphExtensionLocales.normalizeUiLanguage(storedLanguage.uiLanguage) === "zh") {
    await chrome.storage.local.set({ uiLanguage: "en" });
    await initI18n();
  }
  applyLocaleToDocument();
  populateBaseUrlSelect(fieldBaseUrl);
  updateLocalServerWarning(fieldBaseUrl, fieldLocalServerWarning);
  populateUiLanguageSelect(fieldUiLanguage);
  fieldUiLanguage.value = uiLanguageForAccount(storedLanguage.uiLanguage);
  fieldUiLanguage.disabled = storedLanguage.languageFromAccount === true;
  const storedLanguageHint = document.getElementById("field-ui-language-hint");
  if (storedLanguageHint) {
    storedLanguageHint.hidden = storedLanguage.languageFromAccount !== true;
  }
  applyI18n();
  void refreshSimplifiedChinesePolicy(storedLanguage.baseUrl, storedLanguage.account, storedLanguage.token);
  void MindGraphExtensionStorage.pruneStaleExtensionStorage();

  /**
   * @param {boolean} visible
   */
  function setProgressVisible(visible) {
    if (!visible) {
      generateFromVideo = false;
    }
    if (!progressWrap) {
      return;
    }
    progressWrap.hidden = !visible;
    if (!visible && progressFill) {
      progressFill.style.width = "0%";
      progressFill.classList.remove("is-active");
    }
  }

  function closePopup() {
    window.close();
  }

  document.getElementById("btn-close-main")?.addEventListener("click", closePopup);
  document.getElementById("btn-close-capture")?.addEventListener("click", closePopup);
  document.getElementById("btn-close-mindmate")?.addEventListener("click", closePopup);
  document.getElementById("btn-close-download")?.addEventListener("click", closePopup);
  document.getElementById("btn-close-settings")?.addEventListener("click", closePopup);

  fieldBaseUrl.addEventListener("change", () => {
    updateLocalServerWarning(fieldBaseUrl, fieldLocalServerWarning);
  });

  fieldUiLanguage.addEventListener("change", async () => {
    if (fieldUiLanguage.disabled) {
      return;
    }
    const v = fieldUiLanguage.value;
    await chrome.storage.local.set({ uiLanguage: v });
    await initI18n();
    applyLocaleToDocument();
    populateBaseUrlSelect(fieldBaseUrl, fieldBaseUrl.value);
    updateLocalServerWarning(fieldBaseUrl, fieldLocalServerWarning);
    populateUiLanguageSelect(fieldUiLanguage);
    fieldUiLanguage.value = v;
    applyI18n();
    if (capturePanel && capturePanel.onTabShown) {
      capturePanel.onTabShown();
    }
    await updateTokenExpiresHint(
      readBaseUrlFromSelect(fieldBaseUrl),
      fieldAccount.value,
      fieldToken.value,
      fieldTokenExpires,
    );
  });

  btnSave.addEventListener("click", async () => {
    const baseUrl = readBaseUrlFromSelect(fieldBaseUrl);
    const account = fieldAccount.value.trim();
    const token = fieldToken.value.trim();
    if (!baseUrl || !account || !token) {
      setStatus(settingsStatus, t("errFillAll"), "err");
      return;
    }

    setStatus(settingsStatus, t("statusVerifying"), "loading");
    btnSave.disabled = true;
    setMainTabsDisabled(true);
    try {
      const previous = await chrome.storage.local.get(["baseUrl", "account"]);
      const previousAuthKey = MindGraphExtensionStorage.buildMindGraphAuthKey(
        previous.baseUrl,
        previous.account,
      );
      const nextAuthKey = MindGraphExtensionStorage.buildMindGraphAuthKey(baseUrl, account);
      const verified = await verifyCredentials(baseUrl, account, token);
      if (!verified.ok) {
        console.error("[MindGraph] settings verify failed", verified.error);
        setStatus(settingsStatus, verified.error, "err");
        return;
      }

      if (previousAuthKey !== nextAuthKey) {
        await MindGraphExtensionStorage.clearMindMateThread();
      }

      allowSimplifiedChinese = verified.allowsSimplifiedChinese !== false;
      const accountLanguage = verified.accountLanguage;
      const wn = fieldPngWidth.value.trim() === "" ? Number.NaN : parseInt(fieldPngWidth.value, 10);
      const hn = fieldPngHeight.value.trim() === "" ? Number.NaN : parseInt(fieldPngHeight.value, 10);
      const payload = {
        baseUrl,
        baseUrlPresetId: fieldBaseUrl.value,
        account,
        token,
        saveAs: fieldSaveAs.checked,
        uiLanguage: accountLanguage
          ? accountLanguage.uiLanguage
          : uiLanguageForAccount(fieldUiLanguage.value),
        allowsSimplifiedChinese: allowSimplifiedChinese,
      };
      if (accountLanguage) {
        payload.promptLanguage = accountLanguage.promptLanguage;
        payload.languageFromAccount = true;
      }
      if (Number.isFinite(wn) && wn >= 400 && wn <= 4000) {
        payload.pngWidth = wn;
      }
      if (Number.isFinite(hn) && hn >= 300 && hn <= 3000) {
        payload.pngHeight = hn;
      }

      await new Promise((resolve, reject) => {
        chrome.storage.local.set(payload, () => {
          const err = chrome.runtime.lastError;
          if (err) {
            reject(new Error(err.message));
            return;
          }
          const toRemove = [];
          if (!Number.isFinite(wn) || wn < 400 || wn > 4000) {
            toRemove.push("pngWidth");
          }
          if (!Number.isFinite(hn) || hn < 300 || hn > 3000) {
            toRemove.push("pngHeight");
          }
          if (toRemove.length === 0) {
            resolve(undefined);
            return;
          }
          chrome.storage.local.remove(toRemove, () => {
            const e2 = chrome.runtime.lastError;
            if (e2) {
              reject(new Error(e2.message));
            } else {
              resolve(undefined);
            }
          });
        });
      });
      setStatus(settingsStatus, t("statusSaved"), "ok");
      if (mindmatePanel && mindmatePanel.onTabShown) {
        mindmatePanel.onTabShown();
      }
      await initI18n();
      applyLocaleToDocument();
      populateBaseUrlSelect(fieldBaseUrl, MindGraphShared.resolveBaseUrlPresetId(baseUrl));
      updateLocalServerWarning(fieldBaseUrl, fieldLocalServerWarning);
      fieldUiLanguage.disabled = Boolean(accountLanguage);
      populateUiLanguageSelect(fieldUiLanguage);
      fieldUiLanguage.value = String(payload.uiLanguage);
      fieldUiLanguage.disabled = Boolean(accountLanguage);
      const savedLanguageHint = document.getElementById("field-ui-language-hint");
      if (savedLanguageHint) {
        savedLanguageHint.hidden = !accountLanguage;
      }
      applyI18n();
      if (capturePanel && capturePanel.onTabShown) {
        capturePanel.onTabShown();
      }
      if (linkViewDiagram && !linkViewDiagram.getAttribute("data-diagram-id")) {
        await showPersonalLibraryLink();
      }
      await updateTokenExpiresHint(baseUrl, account, token, fieldTokenExpires);
    } catch (e) {
      console.error("[MindGraph] settings save error", e);
      setStatus(settingsStatus, t("errNetwork"), "err");
    } finally {
      btnSave.disabled = false;
      setMainTabsDisabled(false);
    }
  });

  /**
   * @returns {Promise<{ baseUrl: string, presetId: string }>}
   */
  async function resolvePopupServer() {
    const data = await chrome.storage.local.get(["baseUrl", "baseUrlPresetId"]);
    return MindGraphShared.resolveMindGraphSettings(data);
  }

  /**
   * Personal library, until this page's diagram has been saved.
   * @returns {Promise<void>}
   */
  async function showPersonalLibraryLink() {
    if (!linkViewDiagram) {
      return;
    }
    const resolved = await resolvePopupServer();
    const url = MindGraphShared.buildLibraryUrl(resolved.baseUrl);
    linkViewDiagram.href = url;
    linkViewDiagram.setAttribute("data-href", url);
    linkViewDiagram.removeAttribute("data-diagram-id");
    linkViewDiagram.removeAttribute("data-base-url-preset");
    linkViewDiagram.setAttribute("data-i18n", "linkOpenLibrary");
    linkViewDiagram.textContent = t("linkOpenLibrary");
  }

  /**
   * @param {string} diagramId
   * @param {string} [presetId]
   */
  function showGeneratedDiagramLink(diagramId, presetId) {
    if (!linkViewDiagram) {
      return;
    }
    const resolved = MindGraphShared.resolveMindGraphSettings({
      baseUrlPresetId: presetId || undefined,
    });
    const url = MindGraphShared.buildCanvasDiagramUrl(resolved.baseUrl, diagramId);
    if (!url) {
      return;
    }
    linkViewDiagram.href = url;
    linkViewDiagram.setAttribute("data-href", url);
    linkViewDiagram.setAttribute("data-diagram-id", diagramId);
    linkViewDiagram.setAttribute("data-base-url-preset", resolved.presetId);
    linkViewDiagram.setAttribute("data-i18n", "linkOpenThisDiagram");
    linkViewDiagram.textContent = t("linkOpenThisDiagram");
  }

  if (linkViewDiagram) {
    linkViewDiagram.addEventListener("click", (e) => {
      e.preventDefault();
      void (async () => {
        if (!(await mindGraphCredentialsComplete())) {
          notifyGenerateError(statusEl, "errSettingsIncomplete");
          return;
        }
        const url = linkViewDiagram.getAttribute("data-href") || "";
        if (url.startsWith("http://") || url.startsWith("https://")) {
          await chrome.tabs.create({ url, active: true });
        }
      })();
    });
  }

  /**
   * Active page tab for Generate — lastFocusedWindow avoids stale window on Edge/Chrome.
   * @returns {Promise<chrome.tabs.Tab | undefined>}
   */
  async function getActiveContentTab() {
    let tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    if (tabs[0]?.id) {
      return tabs[0];
    }
    tabs = await chrome.tabs.query({ active: true, currentWindow: true });
    return tabs[0];
  }

  /**
   * Library link follows the active page: its diagram when one was saved, otherwise the library.
   * @returns {Promise<void>}
   */
  async function refreshLibraryLinkForActiveTab() {
    const tab = await getActiveContentTab();
    const pageUrl = tab && tab.url ? tab.url : "";
    const store = window.MindGraphPageDiagramLink;
    const saved = store && pageUrl ? await store.loadPageDiagram(pageUrl) : null;
    if (saved && saved.diagramId) {
      showGeneratedDiagramLink(saved.diagramId, saved.presetId);
      return;
    }
    await showPersonalLibraryLink();
  }

  void refreshLibraryLinkForActiveTab();


  const docExtractSection = document.getElementById("doc-extract-section");
  const downloadUnsupported = document.getElementById("download-unsupported");
  const docExtractDetected = document.getElementById("doc-extract-detected");
  const docExtractActiveTab = document.getElementById("doc-extract-active-tab");
  const docExtractTitle = document.getElementById("doc-extract-title");
  const docExtractPages = document.getElementById("doc-extract-pages");
  const smarteduPanel = document.getElementById("smartedu-extract-panel");
  const smarteduTokenStatus = document.getElementById("smartedu-token-status");
  const smarteduAssetList = document.getElementById("smartedu-asset-list");
  const btnSyncSmartEduToken = document.getElementById("btn-sync-smartedu-token");
  const btnPasteSmartEduToken = document.getElementById("btn-paste-smartedu-token");
  const btnExtractDocument = document.getElementById("btn-extract-document");
  const downloadStatusEl = document.getElementById("download-status");
  const downloadProgressWrap = document.getElementById("download-progress-wrap");
  const downloadProgressFill = document.getElementById("download-progress-fill");
  const downloadProgressStage = document.getElementById("download-progress-stage");

  if (activeMainTab !== "capture") {
    if (clipOn || extractOn) {
      await switchMainTab("download");
    } else if (generateOn) {
      await switchMainTab("generate");
    } else if (window.MindGraphPopupJob) {
      await switchMainTab(await window.MindGraphPopupJob.readTab());
    }
  }
  if (popupJobs) {
    await popupJobs.paint();
  }

  /** @type {Array<object>} */
  let previewSmartEduAssets = [];

  /** @type {ReturnType<typeof setTimeout> | null} */
  let extractPreviewRefreshTimer = null;

  /** Monotonic guard so overlapping preview fetches do not append the checklist twice. */
  let extractPreviewGeneration = 0;

  let extractPreviewCacheKey = "";
  /** @type {object | null} */
  let extractPreviewCache = null;

  /**
   * @param {object} preview
   * @param {chrome.tabs.Tab} tab
   */
  function applyExtractPreview(preview, tab) {
    const host = preview.host || { id: "generic", label: "网页", engine: "dom-article" };
    const resolvedPageUrl = preview.pageUrl || tab.url || "";
    if (host.id === "generic") {
      docExtractSection.hidden = true;
      const videoBlock = document.getElementById("download-video");
      if (downloadUnsupported && (!videoBlock || videoBlock.hidden)) {
        downloadUnsupported.hidden = false;
      }
      return;
    }
    docExtractDetected.textContent = t("docExtractDetectedSite", [host.label]);
    if (docExtractActiveTab) {
      docExtractActiveTab.textContent = t("docExtractActiveTab", [hostnameFromUrl(resolvedPageUrl)]);
    }
    if (docExtractTitle) {
      docExtractTitle.textContent = preview.title || tab.title || "";
    }
    if (
      docExtractPages &&
      typeof preview.pageCount === "number" &&
      preview.pageCount > 0 &&
      (host.engine === "canvas-pdf" || host.engine === "html2canvas-pdf")
    ) {
      docExtractPages.textContent = t("docExtractPageCount", [String(preview.pageCount)]);
      docExtractPages.hidden = false;
    } else if (docExtractPages && host.prep && host.prep.includes("autoscroll")) {
      docExtractPages.textContent = t("docExtractScrollHint");
      docExtractPages.hidden = false;
    }
    if (host.id === "smartedu" && smarteduPanel) {
      smarteduPanel.hidden = false;
      if (smarteduTokenStatus) {
        smarteduTokenStatus.textContent = preview.smarteduTokenSet
          ? t("smarteduTokenConnected")
          : t("smarteduTokenMissing");
      }
      const docAssets = Array.isArray(preview.assets) ? preview.assets : [];
      if (docAssets.length) {
        renderSmartEduAssetChecklist(docAssets);
      } else if (smarteduAssetList) {
        smarteduAssetList.textContent = "";
        previewSmartEduAssets = [];
      }
    }
    docExtractSection.hidden = false;
  }

  /**
   * @param {string | undefined} url
   * @returns {string}
   */
  function hostnameFromUrl(url) {
    if (!url) {
      return "";
    }
    try {
      return new URL(url).hostname;
    } catch {
      return url;
    }
  }

  /**
   * Debounced refresh when the user switches tabs while the Download panel is open.
   */
  function scheduleExtractPreviewRefresh() {
    if (activeMainTab === "generate") {
      void refreshLibraryLinkForActiveTab();
      if (generateVideo) {
        void generateVideo.refresh();
      }
    }
    if (activeMainTab !== "download") {
      return;
    }
    if (extractPreviewRefreshTimer) {
      clearTimeout(extractPreviewRefreshTimer);
    }
    extractPreviewRefreshTimer = setTimeout(() => {
      extractPreviewRefreshTimer = null;
      void loadExtractPreview();
      if (capturePanel && capturePanel.onDownloadShown) {
        capturePanel.onDownloadShown();
      }
    }, 120);
  }

  chrome.tabs.onActivated.addListener(scheduleExtractPreviewRefresh);
  chrome.tabs.onUpdated.addListener((_tabId, changeInfo) => {
    if (changeInfo.url) {
      scheduleExtractPreviewRefresh();
    }
  });

  /**
   * @param {Array<object>} assets
   */
  function renderSmartEduAssetChecklist(assets) {
    if (!smarteduAssetList) {
      return;
    }
    smarteduAssetList.textContent = "";
    previewSmartEduAssets = assets.map((a) => ({ ...a, selected: a.selected !== false }));
    previewSmartEduAssets.forEach((asset, idx) => {
      const label = document.createElement("label");
      label.className = "field-row-checkbox";
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = asset.selected !== false;
      box.dataset.assetIndex = String(idx);
      box.addEventListener("change", () => {
        previewSmartEduAssets[idx].selected = box.checked;
      });
      const span = document.createElement("span");
      span.className = "field-row-label";
      const name = asset.title || asset.alias || `Asset ${idx + 1}`;
      const kindSuffix = asset.localKind === "m3u8" ? " · MP4" : asset.localKind === "page-images" ? " · ZIP" : "";
      span.textContent = `${name}${kindSuffix}`;
      label.appendChild(box);
      label.appendChild(span);
      smarteduAssetList.appendChild(label);
    });
  }

  /**
   * @param {boolean} visible
   */
  function setDownloadProgressVisible(visible) {
    if (!downloadProgressWrap) {
      return;
    }
    downloadProgressWrap.hidden = !visible;
    if (!visible && downloadProgressFill) {
      downloadProgressFill.style.width = "0%";
      downloadProgressFill.classList.remove("is-active");
    }
  }

  /**
   * @param {string | undefined} url
   * @returns {boolean}
   */
  function isSmartEduPageUrl(url) {
    try {
      const host = new URL(url || "").hostname.toLowerCase();
      return host === "smartedu.cn" || host.endsWith(".smartedu.cn");
    } catch {
      return false;
    }
  }

  /**
   * @param {chrome.tabs.Tab} tab
   * @returns {object}
   */
  function smartEduFallbackPreview(tab) {
    return {
      host: { id: "smartedu", label: "国家智慧教育", engine: "api-binary", prep: [] },
      title: tab.title || "",
      assets: [],
      smarteduTokenSet: false,
      pageUrl: tab.url || "",
    };
  }

  /**
   * @param {chrome.tabs.Tab} tab
   * @returns {Promise<object | null>}
   */
  function requestExtractPreview(tab) {
    return new Promise((resolve) => {
      const timer = setTimeout(() => resolve(null), 12000);
      chrome.runtime.sendMessage(
        { type: "PREVIEW_EXTRACT", pageUrl: tab.url, tabId: tab.id },
        (res) => {
          clearTimeout(timer);
          void chrome.runtime.lastError;
          resolve(res || null);
        },
      );
    });
  }

  /**
   * Show extract UI when the active tab matches a known host (not generic-only).
   * SmartEdu paints immediately; the asset list fills when preview returns.
   * @returns {Promise<void>}
   */
  async function loadExtractPreview() {
    if (!docExtractSection || !docExtractDetected || !btnExtractDocument) {
      return;
    }
    const generation = extractPreviewGeneration + 1;
    extractPreviewGeneration = generation;
    if (docExtractPages) {
      docExtractPages.hidden = true;
    }
    if (downloadUnsupported) {
      downloadUnsupported.hidden = true;
    }
    const tab = await getActiveContentTab();
    if (generation !== extractPreviewGeneration) {
      return;
    }
    if (!tab?.id || !tab.url || MindGraphShared.isRestrictedTabUrl(tab.url)) {
      docExtractSection.hidden = true;
      if (downloadUnsupported) {
        downloadUnsupported.hidden = false;
      }
      return;
    }
    const cacheKey = `${tab.id}:${tab.url}`;
    if (cacheKey === extractPreviewCacheKey && extractPreviewCache) {
      applyExtractPreview(extractPreviewCache, tab);
      return;
    }
    if (isSmartEduPageUrl(tab.url)) {
      docExtractSection.hidden = false;
      if (smarteduPanel) {
        smarteduPanel.hidden = false;
      }
      docExtractDetected.textContent = t("statusWorking");
      if (docExtractTitle) {
        docExtractTitle.textContent = tab.title || "";
      }
    } else {
      docExtractSection.hidden = true;
    }
    const preview = await requestExtractPreview(tab);
    if (generation !== extractPreviewGeneration) {
      return;
    }
    const resolved = preview && preview.host
      ? preview
      : isSmartEduPageUrl(tab.url)
        ? smartEduFallbackPreview(tab)
        : { host: { id: "generic" }, pageUrl: tab.url };
    extractPreviewCacheKey = cacheKey;
    extractPreviewCache = resolved;
    applyExtractPreview(resolved, tab);
  }

  if (btnSyncSmartEduToken) {
    btnSyncSmartEduToken.addEventListener("click", () => {
      void (async () => {
        const tab = await getActiveContentTab();
        if (smarteduTokenStatus) {
          smarteduTokenStatus.textContent = t("smarteduTokenSyncing");
        }
        const response = await new Promise((resolve) => {
          chrome.runtime.sendMessage(
            { type: "SYNC_SMARTEDU_TOKEN", tabId: tab?.id },
            (res) => {
              void chrome.runtime.lastError;
              resolve(res || { ok: false, tokenSet: false });
            },
          );
        });
        if (response.tokenSet) {
          extractPreviewCacheKey = "";
          extractPreviewCache = null;
          await loadExtractPreview();
          return;
        }
        if (smarteduTokenStatus) {
          smarteduTokenStatus.textContent = t("smarteduTokenMissing");
        }
      })();
    });
  }

  if (btnPasteSmartEduToken) {
    btnPasteSmartEduToken.addEventListener("click", () => {
      void (async () => {
        const token = window.prompt(t("smarteduPasteTokenPrompt"), "");
        if (!token || !token.trim()) {
          return;
        }
        await new Promise((resolve) => {
          chrome.runtime.sendMessage({ type: "SAVE_SMARTEDU_TOKEN", token: token.trim() }, (res) => {
            void chrome.runtime.lastError;
            resolve(res);
          });
        });
        extractPreviewCacheKey = "";
        extractPreviewCache = null;
        await loadExtractPreview();
      })();
    });
  }

  if (btnExtractDocument) {
    btnExtractDocument.addEventListener("click", () => {
      void (async () => {
        if (downloadStatusEl) {
          setStatus(downloadStatusEl, "", "");
        }
        setDownloadProgressVisible(true);
        if (downloadProgressStage) {
          downloadProgressStage.textContent = t("statusWorking");
        }
        btnExtractDocument.disabled = true;
        setMainTabsDisabled(true);

        const tab = await getActiveContentTab();
        if (!tab?.id) {
          if (downloadStatusEl) {
            setStatus(downloadStatusEl, t("errNoTab"), "err");
          }
          setDownloadProgressVisible(false);
          btnExtractDocument.disabled = false;
          setMainTabsDisabled(false);
          return;
        }

        const stored = await MindGraphExtensionStorage.getSmartEduTokenIfFresh();
        const portName = `doc-extract-${tab.id}`;
        let port;
        let completed = false;
        try {
          await MindGraphShared.pingServiceWorker();
          port = chrome.runtime.connect({ name: portName });
        } catch (e) {
          if (downloadStatusEl) {
            setStatus(downloadStatusEl, t("errPortDisconnected"), "err");
          }
          setDownloadProgressVisible(false);
          btnExtractDocument.disabled = false;
          setMainTabsDisabled(false);
          return;
        }

        const finish = (result) => {
          if (completed) {
            return;
          }
          completed = true;
          setDownloadProgressVisible(false);
          if (downloadStatusEl) {
            if (result.ok) {
              const noticeText =
                result.notice && t(result.notice, result.noticeArgs || [])
                  ? t(result.notice, result.noticeArgs || [])
                  : null;
              setStatus(downloadStatusEl, noticeText || t("statusExtractDownloadStarted"), "ok");
            } else {
              setStatus(downloadStatusEl, userFacingError(result.error), "err");
            }
          }
          btnExtractDocument.disabled = false;
          setMainTabsDisabled(false);
        };

        port.onMessage.addListener((msg) => {
          if (!msg) {
            return;
          }
          if (msg.type === "extractProgress" && typeof msg.stage === "string") {
            const detail = typeof msg.total === "number" ? { done: msg.done, total: msg.total } : undefined;
            setDownloadExtractProgressStage(msg.stage, detail);
          } else if (msg.type === "extractResult") {
            finish(msg);
          }
        });
        port.onDisconnect.addListener(() => {
          if (!completed) {
            finish({ ok: false, error: "errPortDisconnected" });
          }
        });

        const startPayload = {
          type: "start",
          smarteduToken: stored || "",
        };
        if (previewSmartEduAssets.length) {
          startPayload.smarteduAssets = previewSmartEduAssets.filter((a) => a.selected !== false);
        }
        port.postMessage(startPayload);
      })();
    });
  }


  btnGenerate.addEventListener("click", () => {
    void (async () => {
      setStatus(statusEl, "", "");
      if (libraryFullNote) {
        libraryFullNote.hidden = true;
        libraryFullNote.textContent = "";
      }
      if (!(await mindGraphCredentialsComplete())) {
        notifyGenerateError(statusEl, "errSettingsIncomplete");
        return;
      }
      generateFromVideo = false;
      setProgressVisible(true);
      if (progressFill) {
        progressFill.style.width = "0%";
        progressFill.classList.add("is-active");
      }
      if (progressStage) {
        progressStage.textContent = t("statusWorking");
      }
      const setGenerateBusy = (busy) => {
        btnGenerate.disabled = busy;
        if (generateVideo) {
          generateVideo.setBusy(busy);
        }
        if (generateLevel) {
          generateLevel.setBusy(busy);
        }
      };
      setGenerateBusy(true);
      setMainTabsDisabled(true);

      let port;
      let completed = false;
      let cleaned = false;
      const cleanup = () => {
        if (cleaned) {
          return;
        }
        cleaned = true;
        if (port) {
          try {
            port.onMessage.removeListener(onMsg);
          } catch {
            /* ignore */
          }
          try {
            port.onDisconnect.removeListener(onDisc);
          } catch {
            /* ignore */
          }
        }
      };
      const onMsg = async (msg) => {
        if (!msg) {
          return;
        }
        if (msg.type === "progress" && typeof msg.stage === "string" && STAGE_I18N[msg.stage]) {
          setProgressStage(msg.stage, msg);
        } else if (msg.type === "result") {
          completed = true;
          cleanup();
          setProgressVisible(false);
          if (msg.ok) {
            setStatus(statusEl, t("statusDownloadStarted"), "ok");
            if (msg.diagramId && typeof msg.diagramId === "string") {
              const presetId =
                typeof msg.baseUrlPresetId === "string" ? msg.baseUrlPresetId : fieldBaseUrl.value;
              showGeneratedDiagramLink(msg.diagramId, presetId);
            } else if (libraryFullNote && msg.saveError === "limit_reached") {
              libraryFullNote.textContent = t("errLibraryFull");
              libraryFullNote.hidden = false;
            }
          } else {
            console.error("[MindGraph] generate failed", msg.error);
            setStatus(statusEl, userFacingError(msg.error), "err");
          }
          setGenerateBusy(false);
          setMainTabsDisabled(false);
        }
      };
      const onDisc = () => {
        const disconnectErr = chrome.runtime.lastError;
        if (completed) {
          return;
        }
        cleanup();
        setProgressVisible(false);
        const reason = disconnectErr && disconnectErr.message;
        setStatus(
          statusEl,
          reason
            ? `${t("errGeneratePortDisconnected")} (${reason})`
            : t("errGeneratePortDisconnected"),
          "err",
        );
        setGenerateBusy(false);
        setMainTabsDisabled(false);
      };

      let tab;
      try {
        [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      } catch (e) {
        console.error("[MindGraph] tabs.query", e);
        setProgressVisible(false);
        setStatus(statusEl, e?.message || String(e), "err");
        setGenerateBusy(false);
        setMainTabsDisabled(false);
        return;
      }
      if (!tab?.id) {
        setProgressVisible(false);
        setStatus(statusEl, t("errNoTab"), "err");
        setGenerateBusy(false);
        setMainTabsDisabled(false);
        return;
      }

      if (generateLevel) {
        await generateLevel.persistCurrent();
      }
      await MindGraphShared.pingServiceWorker();

      const connectName = MindGraphShared.mindmapGeneratePortName(
        tab.id,
        Boolean(generateVideo && generateVideo.includeVideo()),
      );
      try {
        port = chrome.runtime.connect({ name: connectName });
      } catch (e) {
        setProgressVisible(false);
        setStatus(
          statusEl,
          e?.message ? `${t("errGeneratePortDisconnected")} (${e.message})` : t("errGeneratePortDisconnected"),
          "err",
        );
        setGenerateBusy(false);
        setMainTabsDisabled(false);
        return;
      }

      port.onMessage.addListener(onMsg);
      port.onDisconnect.addListener(onDisc);
    })();
  });
}

void startPopup().catch((e) => {
  console.error("[MindGraph] startPopup", e);
});

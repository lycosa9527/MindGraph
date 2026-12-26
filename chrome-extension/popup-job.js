/**
 * Popup tab and in-progress jobs survive the popup closing.
 * Clicking the page destroys the popup document. Session storage and the
 * service worker keep the tab and the running work so the next open resumes.
 */
(function (global) {
  "use strict";

  const MindGraphPopupJob = global.MindGraphPopupJob || {};
  const POPUP_TAB_KEY = "mindgraphPopupTab";
  const GENERATE_KEY = "mindgraphGenerateJob";
  const EXTRACT_KEY = "mindgraphExtractJob";
  const TABS = ["generate", "capture", "mindmate", "download", "settings"];
  const FRESH_MS = 30 * 60 * 1000;

  const memory = {
    generate: null,
    extract: null,
  };

  /**
   * @param {unknown} tab
   * @returns {"generate" | "capture" | "mindmate" | "download" | "settings"}
   */
  function acceptedTab(tab) {
    return TABS.indexOf(tab) >= 0 ? /** @type {"generate" | "capture" | "mindmate" | "download" | "settings"} */ (tab) : "generate";
  }

  /**
   * @param {object | null | undefined} record
   * @returns {boolean}
   */
  function fresh(record) {
    const at = Number(record && record.at) || 0;
    return Boolean(record && at && Date.now() - at < FRESH_MS);
  }

  /**
   * The service worker copy wins. A stored "still running" record with no live
   * copy means the worker restarted and the work is gone.
   * @param {object | null | undefined} live
   * @param {object | null | undefined} stored
   * @returns {object | null}
   */
  function resolveJob(live, stored) {
    if (fresh(live)) {
      return live;
    }
    if (!fresh(stored)) {
      return null;
    }
    if (stored.active === true) {
      return null;
    }
    return stored;
  }

  /**
   * @returns {boolean}
   */
  function canStore() {
    return typeof chrome !== "undefined" && Boolean(chrome.storage) && Boolean(chrome.storage.session);
  }

  /**
   * @param {"generate" | "extract"} slot
   * @param {string} key
   * @param {object} patch
   */
  function writeRecord(slot, key, patch) {
    const current = memory[slot] && typeof memory[slot] === "object" ? memory[slot] : {};
    const next = {
      active: current.active === true,
      stage: current.stage || "",
      ok: current.ok === true,
      error: current.error || "",
      diagramId: current.diagramId || "",
      baseUrlPresetId: current.baseUrlPresetId || "",
      saveError: current.saveError || "",
      notice: current.notice || "",
      noticeArgs: Array.isArray(current.noticeArgs) ? current.noticeArgs : [],
      video: current.video === true,
    };
    Object.keys(patch || {}).forEach((name) => {
      next[name] = patch[name];
    });
    next.at = Date.now();
    memory[slot] = next;
    if (canStore()) {
      void chrome.storage.session.set({ [key]: next }).catch((err) => {
        console.info("[MindGraph] popup job", err && err.message);
      });
    }
  }

  /**
   * @param {string} tab
   * @returns {Promise<void>}
   */
  async function saveTab(tab) {
    const accepted = acceptedTab(tab);
    if (!canStore() || accepted !== tab) {
      return;
    }
    await chrome.storage.session.set({ [POPUP_TAB_KEY]: accepted });
  }

  /**
   * @returns {Promise<string>}
   */
  async function readTab() {
    if (!canStore()) {
      return "generate";
    }
    try {
      const stored = await chrome.storage.session.get(POPUP_TAB_KEY);
      return acceptedTab(stored[POPUP_TAB_KEY]);
    } catch (err) {
      console.info("[MindGraph] popup tab", err && err.message);
      return "generate";
    }
  }

  /**
   * @param {string} key
   * @returns {Promise<object | null>}
   */
  async function readStored(key) {
    if (!canStore()) {
      return null;
    }
    try {
      const stored = await chrome.storage.session.get(key);
      const record = stored[key];
      return record && typeof record === "object" ? record : null;
    } catch (err) {
      console.info("[MindGraph] popup job", err && err.message);
      return null;
    }
  }

  /**
   * @returns {{ ok: true, generate: object | null, extract: object | null }}
   */
  function snapshot() {
    return {
      ok: true,
      generate: memory.generate,
      extract: memory.extract,
    };
  }

  /**
   * @param {object} deps
   * @returns {{ paint: () => Promise<void> }}
   */
  function bindPopup(deps) {
    const statusEl = () => document.getElementById("status");
    const downloadStatusEl = () => document.getElementById("download-status");
    const generateButton = () => document.getElementById("btn-generate");
    const extractButton = () => document.getElementById("btn-extract-document");
    let generateActive = false;
    let extractActive = false;

    function syncTabs() {
      deps.setMainTabsDisabled(generateActive || extractActive);
    }

    /**
     * @param {object | null} record
     */
    function applyGenerate(record) {
      const button = generateButton();
      const status = statusEl();
      if (!record) {
        return;
      }
      if (record.active === true) {
        generateActive = true;
        deps.setProgressVisible(true);
        deps.setProgressStage(record.stage || "reading", record.video === true ? { video: true } : undefined);
        if (button) {
          button.disabled = true;
        }
        const videoInput = document.getElementById("generate-include-video");
        if (videoInput) {
          videoInput.disabled = true;
        }
        if (global.MindGraphGenerateAudienceLevel) {
          global.MindGraphGenerateAudienceLevel.setBusy(true);
        }
        syncTabs();
        return;
      }
      generateActive = false;
      deps.setProgressVisible(false);
      if (button) {
        button.disabled = false;
      }
      const videoInput = document.getElementById("generate-include-video");
      if (videoInput) {
        videoInput.disabled = false;
      }
      if (global.MindGraphGenerateAudienceLevel) {
        global.MindGraphGenerateAudienceLevel.setBusy(false);
      }
      syncTabs();
      if (!status) {
        return;
      }
      if (record.ok === true) {
        deps.setStatus(status, deps.t("statusDownloadStarted"), "ok");
        if (record.diagramId) {
          deps.showDiagram(record.diagramId, record.baseUrlPresetId || "");
        } else if (record.saveError === "limit_reached") {
          const note = document.getElementById("library-full-note");
          if (note) {
            note.textContent = deps.t("errLibraryFull");
            note.hidden = false;
          }
        }
        return;
      }
      if (record.error) {
        deps.setStatus(status, deps.userFacingError(record.error), "err");
      }
    }

    /**
     * @param {object | null} record
     */
    function applyExtract(record) {
      const button = extractButton();
      const status = downloadStatusEl();
      if (!record) {
        return;
      }
      if (record.active === true) {
        extractActive = true;
        deps.setDownloadProgressVisible(true);
        const detail = typeof record.total === "number" ? { done: record.done, total: record.total } : undefined;
        deps.setDownloadExtractProgressStage(record.stage || "preparing", detail);
        if (button) {
          button.disabled = true;
        }
        syncTabs();
        return;
      }
      extractActive = false;
      deps.setDownloadProgressVisible(false);
      if (button) {
        button.disabled = false;
      }
      syncTabs();
      if (!status) {
        return;
      }
      if (record.ok === true) {
        const args = Array.isArray(record.noticeArgs) ? record.noticeArgs : [];
        const notice = record.notice ? deps.t(record.notice, args) : "";
        deps.setStatus(status, notice || deps.t("statusExtractDownloadStarted"), "ok");
        return;
      }
      if (record.error) {
        deps.setStatus(status, deps.userFacingError(record.error), "err");
      }
    }

    /**
     * @param {object | null | undefined} live
     * @param {string} key
     * @param {(record: object | null) => void} apply
     * @returns {Promise<object | null>}
     */
    /**
     * @param {boolean} trusted
     */
    async function paintOne(live, key, apply, trusted) {
      const stored = await readStored(key);
      if (trusted && stored && stored.active === true && !fresh(live)) {
        try {
          await chrome.storage.session.remove(key);
        } catch (err) {
          console.info("[MindGraph] popup job", err && err.message);
        }
      }
      const record = trusted ? resolveJob(live, stored) : (fresh(stored) ? stored : null);
      apply(record);
      return record;
    }

    if (chrome.storage && chrome.storage.onChanged) {
      chrome.storage.onChanged.addListener((changes, area) => {
        if (area !== "session") {
          return;
        }
        if (changes[GENERATE_KEY]) {
          const next = changes[GENERATE_KEY].newValue;
          applyGenerate(next && typeof next === "object" ? next : null);
        }
        if (changes[EXTRACT_KEY]) {
          const next = changes[EXTRACT_KEY].newValue;
          applyExtract(next && typeof next === "object" ? next : null);
        }
      });
    }

    return {
      async paint() {
        let live = null;
        try {
          live = await chrome.runtime.sendMessage({ type: "POPUP_JOB_SNAPSHOT" });
        } catch (err) {
          console.info("[MindGraph] popup job", err && err.message);
        }
        const trusted = Boolean(live && live.ok === true);
        await paintOne(trusted ? live.generate : null, GENERATE_KEY, applyGenerate, trusted);
        await paintOne(trusted ? live.extract : null, EXTRACT_KEY, applyExtract, trusted);
      },
    };
  }

  MindGraphPopupJob.POPUP_TAB_KEY = POPUP_TAB_KEY;
  MindGraphPopupJob.GENERATE_KEY = GENERATE_KEY;
  MindGraphPopupJob.EXTRACT_KEY = EXTRACT_KEY;
  MindGraphPopupJob.acceptedTab = acceptedTab;
  MindGraphPopupJob.fresh = fresh;
  MindGraphPopupJob.resolveJob = resolveJob;
  MindGraphPopupJob.saveTab = saveTab;
  MindGraphPopupJob.readTab = readTab;
  MindGraphPopupJob.snapshot = snapshot;
  MindGraphPopupJob.bindPopup = bindPopup;
  MindGraphPopupJob.writeGenerate = (patch) => writeRecord("generate", GENERATE_KEY, patch);
  MindGraphPopupJob.writeExtract = (patch) => writeRecord("extract", EXTRACT_KEY, patch);
  global.MindGraphPopupJob = MindGraphPopupJob;
})(typeof globalThis !== "undefined" ? globalThis : self);

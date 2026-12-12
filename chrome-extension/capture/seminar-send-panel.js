/**
 * Capture tab: pick a joined seminar, then send the open SmartEdu lesson.
 */
(function (global) {
  "use strict";

  const MindGraphSeminarSendPanel = global.MindGraphSeminarSendPanel || {};

  /**
   * @param {object} opts
   * @param {(key: string) => string} opts.t
   * @param {HTMLElement} opts.statusEl
   * @param {() => Promise<chrome.tabs.Tab | undefined>} opts.getActiveTab
   */
  function initSeminarSendPanel(opts) {
    const { t, statusEl, getActiveTab } = opts;
    const select = document.getElementById("capture-seminar");
    const button = document.getElementById("btn-send-seminar");
    if (!select || !button) {
      return;
    }
    let sending = false;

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
     * @param {string} value
     * @param {string} label
     */
    function addOption(value, label) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      select.appendChild(option);
    }

    function syncButton() {
      button.disabled = sending || !select.value;
    }

    /**
     * @returns {Promise<{ baseUrl: string, account: string, token: string } | null>}
     */
    async function readSettings() {
      const stored = await chrome.storage.local.get(["baseUrl", "account", "token"]);
      const baseUrl = global.MindGraphShared.normalizeBaseUrl(stored.baseUrl || "");
      const account = typeof stored.account === "string" ? stored.account.trim() : "";
      const token = typeof stored.token === "string" ? stored.token.trim() : "";
      if (!baseUrl || !account || !token) {
        return null;
      }
      return { baseUrl, account, token };
    }

    async function loadSeminars() {
      const previous = select.value;
      select.replaceChildren();
      const settings = await readSettings();
      if (!settings) {
        addOption("", t("seminarSendNeedAccount"));
        select.disabled = true;
        syncButton();
        return;
      }
      try {
        const response = await fetch(
          `${settings.baseUrl}/api/mindmate/seminar/my/hosted`,
          global.MindGraphShared.mgatFetchInit({
            method: "GET",
            headers: {
              Authorization: `Bearer ${settings.token}`,
              "X-MG-Account": settings.account,
              "X-MG-Client": global.MindGraphShared.mgClientHeader(),
              "X-Request-Id": global.MindGraphShared.newRequestId(),
            },
          }),
        );
        if (!response.ok) {
          throw new Error(String(response.status));
        }
        const data = await response.json();
        const sessions = data && Array.isArray(data.sessions) ? data.sessions : [];
        if (!sessions.length) {
          addOption("", t("seminarSendEmpty"));
          select.disabled = true;
          syncButton();
          return;
        }
        sessions.forEach((session) => {
          const sessionId = session && typeof session.session_id === "string" ? session.session_id : "";
          if (!sessionId) {
            return;
          }
          const title = String((session && (session.title || session.code)) || sessionId);
          addOption(sessionId, title);
        });
        if (!select.options.length) {
          addOption("", t("seminarSendEmpty"));
          select.disabled = true;
          syncButton();
          return;
        }
        select.disabled = false;
        const stillThere = Array.from(select.options).some((option) => option.value === previous);
        if (stillThere) {
          select.value = previous;
        }
      } catch (err) {
        console.info("[MindGraph] seminar list", err && err.message);
        addOption("", t("seminarSendEmpty"));
        select.disabled = true;
      }
      syncButton();
    }

    async function sendToSeminar() {
      if (sending || !select.value) {
        if (!select.value) {
          setStatus(t("seminarSendNeedSeminar"), "err");
        }
        return;
      }
      sending = true;
      syncButton();
      setStatus(t("seminarSendWorking"), "");
      try {
        const tab = await getActiveTab();
        if (!tab || typeof tab.id !== "number") {
          setStatus(t("errNoTab"), "err");
          return;
        }
        if (global.MindGraphShared.isRestrictedTabUrl(tab.url)) {
          setStatus(t("captureRestricted"), "err");
          return;
        }
        await global.MindGraphShared.pingServiceWorker();
        const response = await chrome.runtime.sendMessage({
          type: "START_DIAGRAM_CAPTURE",
          tabId: tab.id,
          sessionId: select.value,
        });
        if (!response || response.ok !== true) {
          const key = response && response.error ? response.error : "seminarSendFailed";
          setStatus(t(key), "err");
          return;
        }
        window.close();
      } catch (err) {
        console.info("[MindGraph] seminar send", err && err.message);
        setStatus(t("seminarSendFailed"), "err");
      } finally {
        sending = false;
        syncButton();
      }
    }

    select.addEventListener("change", syncButton);
    button.addEventListener("click", () => {
      void sendToSeminar();
    });
    syncButton();

    global.MindGraphSeminarSend = global.MindGraphSeminarSend || {};
    global.MindGraphSeminarSend.onTabShown = () => {
      void loadSeminars();
    };
  }

  MindGraphSeminarSendPanel.init = initSeminarSendPanel;
  global.MindGraphSeminarSendPanel = MindGraphSeminarSendPanel;
})(typeof self !== "undefined" ? self : globalThis);

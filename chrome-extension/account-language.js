/**
 * Account language for the extension.
 * /api/auth/me is the source: interface, diagrams, and MindMate use that choice together.
 * Output language follows the interface unless the account turned that off.
 * Overseas accounts never keep Simplified Chinese (`zh` becomes `zh-hant`).
 */
(function (global) {
  "use strict";

  const REFRESH_TIMEOUT_MS = 8000;
  /** A language the open site just sent wins over a slower /api/auth/me read. */
  const PAGE_LANGUAGE_FRESH_MS = 15000;

  /** @type {Promise<object | null> | null} */
  let inflight = null;

  /**
   * @returns {string}
   */
  function browserUiLanguage() {
    if (typeof chrome !== "undefined" && chrome.i18n && typeof chrome.i18n.getUILanguage === "function") {
      return chrome.i18n.getUILanguage() || "en";
    }
    return "en";
  }

  /**
   * Prompt-output code for a site locale or a saved prompt language.
   * Traditional Chinese tags become `zh-hant` before the UI catalog maps them to `zh`.
   * @param {string} raw
   * @returns {string}
   */
  function promptCodeFor(raw) {
    const key = String(raw || "").trim().toLowerCase().replace(/_/g, "-");
    if (!key) {
      return "";
    }
    if (key === "zh-tw" || key === "zh-hk" || key === "zh-mo" || key === "zh-hant") {
      return "zh-hant";
    }
    if (key === "zh" || key === "zh-cn" || key === "zh-hans" || key === "zh-sg") {
      return "zh";
    }
    const locales = global.MindGraphExtensionLocales;
    if (locales) {
      const normalized = locales.normalizeUiLanguage(key);
      if (normalized !== "auto") {
        const prompt = locales.promptFor(normalized);
        if (prompt) {
          return prompt;
        }
      }
    }
    if (/^[a-z]{2,8}(-[a-z0-9]{2,12})?$/.test(key)) {
      return key;
    }
    return "";
  }

  /**
   * @param {Record<string, unknown> | null | undefined} body
   * @param {string | null | undefined} browserLanguage
   * @returns {{ uiLanguage: string, promptLanguage: string, allowsSimplifiedChinese: boolean }}
   */
  function languagesFromAccount(body, browserLanguage) {
    const allow = !(body && body.allows_simplified_chinese === false);
    const match = !(body && body.match_prompt_to_ui === false);
    const uiRaw = body && typeof body.ui_language === "string" ? body.ui_language : "";
    const promptRaw = body && typeof body.prompt_language === "string" ? body.prompt_language : "";
    const locales = global.MindGraphExtensionLocales;
    const uiLanguage = locales
      ? locales.interfaceCodeFor(uiRaw || "auto", browserLanguage, allow)
      : "en";
    let prompt = "";
    if (match && uiRaw.trim()) {
      prompt = promptCodeFor(uiRaw);
    }
    if (!prompt && promptRaw.trim()) {
      prompt = promptCodeFor(promptRaw);
    }
    if (!prompt) {
      prompt = allow ? "zh" : "zh-hant";
    }
    if (!allow && prompt === "zh") {
      prompt = "zh-hant";
    }
    return {
      uiLanguage,
      promptLanguage: prompt,
      allowsSimplifiedChinese: allow,
    };
  }

  /**
   * @param {string[]} keys
   * @returns {Promise<Record<string, unknown>>}
   */
  function storageGet(keys) {
    return new Promise((resolve) => {
      chrome.storage.local.get(keys, (data) => {
        void chrome.runtime.lastError;
        resolve(data || {});
      });
    });
  }

  /**
   * @param {Record<string, unknown>} patch
   * @returns {Promise<void>}
   */
  function storageSet(patch) {
    return new Promise((resolve, reject) => {
      chrome.storage.local.set(patch, () => {
        const err = chrome.runtime.lastError;
        if (err) {
          reject(new Error(err.message));
          return;
        }
        resolve();
      });
    });
  }

  /**
   * @param {string | null | undefined} url
   * @returns {boolean}
   */
  function isMindGraphHost(url) {
    if (!url || typeof url !== "string") {
      return false;
    }
    let parsed;
    try {
      parsed = new URL(url);
    } catch (err) {
      console.error("[MindGraph] account language host", err);
      return false;
    }
    const host = parsed.hostname;
    if (
      host === "www.mindspringedu.com" ||
      host === "mg.mindspringedu.com" ||
      host === "bayi.mindspringedu.com" ||
      host === "test.mindspringedu.com" ||
      host.endsWith(".mindspringedu.com")
    ) {
      return true;
    }
    return (host === "localhost" || host === "127.0.0.1") && parsed.port === "9527";
  }

  /**
   * @param {Record<string, unknown> | null | undefined} stored
   * @param {number} now
   * @returns {boolean}
   */
  function pageLanguageIsFresh(stored, now) {
    if (!stored || stored.languageSyncSource !== "page") {
      return false;
    }
    const at = Number(stored.languageSyncedAt);
    if (!Number.isFinite(at)) {
      return false;
    }
    const age = now - at;
    return age >= 0 && age < PAGE_LANGUAGE_FRESH_MS;
  }

  /**
   * @param {Record<string, unknown>} body
   * @param {string | null | undefined} browserLanguage
   * @param {{ source?: string }} [options]
   * @returns {Promise<{ uiLanguage: string, promptLanguage: string, allowsSimplifiedChinese: boolean } | null>}
   */
  function remember(body, browserLanguage, options) {
    const source = options && options.source === "page" ? "page" : "account";
    return storageGet([
      "uiLanguage",
      "promptLanguage",
      "allowsSimplifiedChinese",
      "languageFromAccount",
      "languageSyncedAt",
      "languageSyncSource",
    ]).then((stored) => {
      if (source !== "page" && pageLanguageIsFresh(stored, Date.now())) {
        const fresh = storedAccount(stored);
        if (fresh) {
          return fresh;
        }
      }
      const resolved = languagesFromAccount(body, browserLanguage);
      return storageSet({
        uiLanguage: resolved.uiLanguage,
        promptLanguage: resolved.promptLanguage,
        allowsSimplifiedChinese: resolved.allowsSimplifiedChinese,
        languageFromAccount: true,
        languageSyncedAt: Date.now(),
        languageSyncSource: source,
      }).then(() => resolved);
    });
  }

  const LANGUAGE_STORAGE_KEYS = [
    "uiLanguage",
    "promptLanguage",
    "allowsSimplifiedChinese",
    "languageFromAccount",
    "languageSyncedAt",
    "languageSyncSource",
  ];

  /**
   * Prompt code saved for diagrams and MindMate, or "" when the account has not synced.
   * @param {Record<string, unknown> | null | undefined} stored
   * @returns {string}
   */
  function promptLanguageFromStored(stored) {
    const account = storedAccount(stored || {});
    return account ? account.promptLanguage : "";
  }

  /**
   * Prompt code the open site published moments ago, or "" when that write is stale.
   * @param {Record<string, unknown> | null | undefined} stored
   * @param {number} [now]
   * @returns {string}
   */
  function freshPagePromptLanguage(stored, now) {
    if (!pageLanguageIsFresh(stored, now == null ? Date.now() : now)) {
      return "";
    }
    return promptLanguageFromStored(stored);
  }

  /**
   * @param {Record<string, unknown>} stored
   * @returns {{ uiLanguage: string, promptLanguage: string, allowsSimplifiedChinese: boolean } | null}
   */
  function storedAccount(stored) {
    if (stored.languageFromAccount !== true || typeof stored.promptLanguage !== "string" || !stored.promptLanguage) {
      return null;
    }
    const allow = stored.allowsSimplifiedChinese !== false;
    const locales = global.MindGraphExtensionLocales;
    const uiLanguage = locales
      ? locales.interfaceCodeFor(stored.uiLanguage, browserUiLanguage(), allow)
      : "en";
    return {
      uiLanguage,
      promptLanguage: stored.promptLanguage,
      allowsSimplifiedChinese: allow,
    };
  }

  /**
   * Read the signed-in account and store the languages the extension should use.
   * A failed read keeps the last account languages.
   * @returns {Promise<{ uiLanguage: string, promptLanguage: string, allowsSimplifiedChinese: boolean } | null>}
   */
  function readStoredAccount() {
    return storageGet(LANGUAGE_STORAGE_KEYS).then((latest) => storedAccount(latest));
  }

  function pullAccountLanguage() {
    return storageGet(["baseUrl", "account", "token"].concat(LANGUAGE_STORAGE_KEYS)).then((stored) => {
      const fresh = storedAccount(stored);
      if (fresh && freshPagePromptLanguage(stored)) {
        return fresh;
      }
      const settings = global.MindGraphShared.resolveMindGraphSettings(stored);
      const account = typeof stored.account === "string" ? stored.account.trim() : "";
      const token = typeof stored.token === "string" ? stored.token.trim() : "";
      if (!settings.baseUrl || !account || !token) {
        return fresh;
      }
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), REFRESH_TIMEOUT_MS);
      const url = `${settings.baseUrl}/api/auth/me`;
      return fetch(url, global.MindGraphShared.mgatFetchInit({
        method: "GET",
        signal: controller.signal,
        headers: {
          Authorization: `Bearer ${token}`,
          "X-MG-Account": account,
          "X-MG-Client": global.MindGraphShared.mgClientHeader(),
          "X-Request-Id": global.MindGraphShared.newRequestId(),
        },
      })).then((res) => {
        if (!res.ok) {
          return readStoredAccount();
        }
        return res.json().then((body) => remember(body, browserUiLanguage()));
      }).catch((err) => {
        console.error("[MindGraph] account language", err);
        return readStoredAccount();
      }).finally(() => {
        clearTimeout(timer);
      });
    });
  }

  /**
   * Prompt code for the next MindMate turn. The open site wins for a few seconds.
   * Otherwise the last account language is read again after refresh, so a failed
   * /api/auth/me does not drop the variable.
   * @returns {Promise<string>}
   */
  function mindMateLanguage() {
    return storageGet(LANGUAGE_STORAGE_KEYS).then((stored) => {
      const fresh = freshPagePromptLanguage(stored);
      if (fresh) {
        return fresh;
      }
      return refresh().then(() => storageGet(LANGUAGE_STORAGE_KEYS)).then((latest) => promptLanguageFromStored(latest));
    });
  }

  /**
   * @returns {Promise<{ uiLanguage: string, promptLanguage: string, allowsSimplifiedChinese: boolean } | null>}
   */
  function refresh() {
    if (inflight) {
      return inflight;
    }
    inflight = pullAccountLanguage().finally(() => {
      inflight = null;
    });
    return inflight;
  }

  const MindGraphAccountLanguage = {
    languagesFromAccount,
    isMindGraphHost,
    pageLanguageIsFresh,
    promptLanguageFromStored,
    freshPagePromptLanguage,
    mindMateLanguage,
    remember,
    refresh,
  };

  if (global && typeof global === "object") {
    global.MindGraphAccountLanguage = MindGraphAccountLanguage;
  }
})(typeof self !== "undefined" ? self : typeof globalThis !== "undefined" ? globalThis : this);

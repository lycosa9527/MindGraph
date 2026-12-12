/**
 * Lesson-platform auth token helpers — mirrors file_reader/smartedu/token_store.py.
 * Keep X-ND-AUTH header shape in sync with the file-reader lesson-platform tab.
 */
(function (global) {
  "use strict";

  const MindGraphDocExtract = global.MindGraphDocExtract || {};
  const MindGraphExtensionStorage = global.MindGraphExtensionStorage;
  const MindGraphExtensionSecurity = global.MindGraphExtensionSecurity;
  const TOKEN_READ_PAGE = "doc-extract/smartedu/token-read-page.js";
  const SMARTEDU_HOST_SUFFIX = "smartedu.cn";

  /**
   * @param {object | null} obj
   * @returns {{ accessToken: string, macKey: string, diff: number } | null}
   */
  function sessionFromAuthObject(obj) {
    if (!obj || typeof obj !== "object") {
      return null;
    }
    const accessToken = typeof obj.access_token === "string" ? obj.access_token.trim() : "";
    if (!accessToken) {
      return null;
    }
    const macRaw = typeof obj.mac_key === "string" ? obj.mac_key : obj.macKey;
    const macKey = typeof macRaw === "string" ? macRaw.trim() : "";
    const diffNum = Number(obj.diff);
    return {
      accessToken,
      macKey,
      diff: Number.isFinite(diffNum) ? diffNum : 0,
    };
  }

  /**
   * Login copies are sometimes Base64(JSON) rather than raw JSON.
   * @param {string} raw
   * @returns {{ accessToken: string, macKey: string, diff: number } | null}
   */
  function sessionFromBase64(raw) {
    const text = String(raw || "").trim();
    if (!text || text.length < 16 || /[^A-Za-z0-9+/=_-]/.test(text)) {
      return null;
    }
    const normalized = text.replace(/-/g, "+").replace(/_/g, "/");
    const pad = normalized.length % 4 === 0 ? "" : "=".repeat(4 - (normalized.length % 4));
    try {
      const decoded = atob(normalized + pad);
      const bytes = Uint8Array.from(decoded, (ch) => ch.charCodeAt(0));
      return sessionFromAuthObject(JSON.parse(new TextDecoder().decode(bytes)));
    } catch {
      return null;
    }
  }

  /**
   * @param {string} raw
   * @returns {{ accessToken: string, macKey: string, diff: number } | null}
   */
  function sessionFromStoredString(raw) {
    const text = String(raw || "").trim();
    if (!text) {
      return null;
    }
    try {
      const parsed = sessionFromAuthObject(JSON.parse(text));
      if (parsed && parsed.macKey) {
        return parsed;
      }
      const encoded = sessionFromBase64(text);
      return encoded || parsed;
    } catch {
      return sessionFromBase64(text);
    }
  }

  /**
   * The signing key lives on the `&ncet-xedu&token` entry. Other ND_UC_AUTH
   * keys, such as the SDK cache, can carry an access token and no mac_key.
   * @param {string | null | undefined} key
   * @returns {boolean}
   */
  function isSmartEduAuthTokenKey(key) {
    const text = String(key || "");
    if (!/^ND_UC_AUTH-/i.test(text) || !/&token$/i.test(text)) {
      return false;
    }
    return !/sdk_cache/i.test(text);
  }

  /**
   * Parse one ND_UC_AUTH entry into the access token plus the signing key.
   * @param {string | null | undefined} raw
   * @returns {{ accessToken: string, macKey: string, diff: number } | null}
   */
  function parseSmartEduAuthRecord(raw) {
    if (!raw || typeof raw !== "string") {
      return null;
    }
    const trimmed = raw.trim();
    if (!trimmed) {
      return null;
    }
    try {
      const outer = JSON.parse(trimmed);
      if (!outer || typeof outer !== "object") {
        return sessionFromBase64(trimmed);
      }
      const direct = sessionFromAuthObject(outer);
      if (direct && direct.macKey) {
        return direct;
      }
      if (typeof outer.value === "string" && outer.value.trim()) {
        const nested = sessionFromStoredString(outer.value);
        if (nested) {
          return nested;
        }
      }
      if (outer.value && typeof outer.value === "object") {
        const nested = sessionFromAuthObject(outer.value);
        if (nested) {
          return nested;
        }
      }
      return direct;
    } catch {
      return sessionFromBase64(trimmed) || sessionFromAuthObject({ access_token: trimmed });
    }
  }

  /**
   * Parse one ND_UC_AUTH localStorage / sessionStorage entry (nested JSON shape).
   * @param {string | null | undefined} raw
   * @returns {string | null}
   */
  function parseSmartEduAuthStorageValue(raw) {
    const record = parseSmartEduAuthRecord(raw);
    return record ? record.accessToken : null;
  }

  /**
   * Injected into lesson-platform tab — reads ND_UC_AUTH storage keys.
   * @returns {{ accessToken: string | null, macKey: string, diff: number, rawKey: string | null }}
   */
  function readSmartEduTokenFromPage() {
    let rawKey = null;
    let accessToken = null;
    let macKey = "";
    let diff = 0;
    const storages = [];
    if (typeof localStorage !== "undefined") {
      storages.push(localStorage);
    }
    if (typeof sessionStorage !== "undefined") {
      storages.push(sessionStorage);
    }
    for (const storage of storages) {
      try {
        for (let i = 0; i < storage.length; i += 1) {
          const key = storage.key(i);
          if (!key || !key.toUpperCase().includes("ND_UC_AUTH")) {
            continue;
          }
          if (!isSmartEduAuthTokenKey(key)) {
            continue;
          }
          rawKey = key;
          const record = parseSmartEduAuthRecord(storage.getItem(key));
          if (!record) {
            continue;
          }
          accessToken = record.accessToken;
          macKey = record.macKey;
          diff = record.diff;
          if (macKey) {
            break;
          }
        }
      } catch {
        /* storage blocked */
      }
      if (macKey) {
        break;
      }
    }
    return { accessToken, macKey, diff, rawKey };
  }

  /**
   * @param {string} hostname
   * @returns {boolean}
   */
  function isSmartEduHostname(hostname) {
    const host = (hostname || "").toLowerCase();
    return host === SMARTEDU_HOST_SUFFIX || host.endsWith(`.${SMARTEDU_HOST_SUFFIX}`);
  }

  /**
   * @param {number} tabId
   * @returns {Promise<{ accessToken: string | null, rawKey: string | null } | null>}
   */
  async function readSmartEduTokenFromTabId(tabId) {
    await chrome.scripting.executeScript({
      target: { tabId },
      world: "MAIN",
      files: [TOKEN_READ_PAGE],
    });
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      world: "MAIN",
      func: () => {
        if (globalThis.__MGSmartEduTokenRead) {
          return globalThis.__MGSmartEduTokenRead();
        }
        return { accessToken: null, rawKey: null };
      },
    });
    return results && results[0] ? results[0].result : null;
  }

  /**
   * Scan the active tab first, then any open lesson-platform tab.
   * @param {number | undefined} preferredTabId
   * @returns {Promise<string | null>}
   */
  async function discoverSmartEduToken(preferredTabId) {
    let fallbackToken = null;
    const tabIds = [];
    if (typeof preferredTabId === "number" && preferredTabId > 0) {
      tabIds.push(preferredTabId);
    }
    const tabs = await chrome.tabs.query({});
    for (const tab of tabs) {
      if (!tab.id || !tab.url || tabIds.includes(tab.id)) {
        continue;
      }
      try {
        const parsed = new URL(tab.url);
        if (isSmartEduHostname(parsed.hostname)) {
          tabIds.push(tab.id);
        }
      } catch {
        /* ignore bad URLs */
      }
    }
    for (const tabId of tabIds) {
      try {
        const result = await readSmartEduTokenFromTabId(tabId);
        if (result && result.macKey && result.accessToken) {
          await persistSmartEduAuthSession(result);
          return result.accessToken;
        }
        if (result && result.accessToken && !fallbackToken) {
          fallbackToken = result.accessToken;
        }
      } catch {
        /* restricted tab or injection blocked */
      }
    }
    return fallbackToken;
  }

  /**
   * Read the signing key from an open lesson tab when storage only has the access token.
   * @param {number | undefined} tabId
   * @param {string | null | undefined} accessToken
   * @returns {Promise<{ accessToken: string, macKey: string, diff: number } | null>}
   */
  async function ensureSmartEduSigningSession(tabId, accessToken) {
    const storage = MindGraphExtensionStorage;
    const wanted = (accessToken || "").trim();
    if (storage && typeof storage.getSmartEduAuthSession === "function") {
      const existing = await storage.getSmartEduAuthSession();
      if (existing && existing.macKey && (!wanted || existing.accessToken === wanted)) {
        return existing;
      }
    }
    const preferred = typeof tabId === "number" ? tabId : undefined;
    await discoverSmartEduToken(preferred);
    if (storage && typeof storage.getSmartEduAuthSession === "function") {
      return storage.getSmartEduAuthSession();
    }
    return null;
  }

  /**
   * @param {string} token
   * @returns {Promise<void>}
   */
  async function persistSmartEduToken(token) {
    let parsed = null;
    if (MindGraphExtensionSecurity && typeof MindGraphExtensionSecurity.parseSmartEduToken === "function") {
      parsed = MindGraphExtensionSecurity.parseSmartEduToken(token);
    } else {
      parsed = typeof token === "string" ? token.trim() : "";
      if (!parsed) {
        parsed = null;
      }
    }
    if (!parsed) {
      return;
    }
    if (MindGraphExtensionStorage && typeof MindGraphExtensionStorage.persistSmartEduToken === "function") {
      await MindGraphExtensionStorage.persistSmartEduToken(parsed);
      return;
    }
    await chrome.storage.local.set({
      smarteduAccessToken: parsed,
      smarteduAccessTokenSyncedAt: Date.now(),
    });
  }

  /**
   * @param {{ accessToken?: string, macKey?: string, diff?: number }} session
   * @returns {Promise<void>}
   */
  async function persistSmartEduAuthSession(session) {
    const parse = MindGraphExtensionSecurity && typeof MindGraphExtensionSecurity.parseSmartEduToken === "function"
      ? MindGraphExtensionSecurity.parseSmartEduToken
      : (value) => (typeof value === "string" && value.trim() ? value.trim() : null);
    const accessToken = parse(session && session.accessToken);
    const macKey = parse(session && session.macKey);
    if (!accessToken || !macKey) {
      return;
    }
    const diffNum = Number(session && session.diff);
    const diff = Number.isFinite(diffNum) ? diffNum : 0;
    if (MindGraphExtensionStorage && typeof MindGraphExtensionStorage.persistSmartEduAuthSession === "function") {
      await MindGraphExtensionStorage.persistSmartEduAuthSession({ accessToken, macKey, diff });
      return;
    }
    await chrome.storage.local.set({
      smarteduAccessToken: accessToken,
      smarteduMacKey: macKey,
      smarteduAuthDiff: diff,
      smarteduAccessTokenSyncedAt: Date.now(),
    });
  }

  /**
   * @returns {Promise<void>}
   */
  async function clearSmartEduToken() {
    if (MindGraphExtensionStorage && typeof MindGraphExtensionStorage.clearSmartEduToken === "function") {
      await MindGraphExtensionStorage.clearSmartEduToken();
      return;
    }
    await chrome.storage.local.remove([
      "smarteduAccessToken",
      "smarteduAccessTokenSyncedAt",
      "smarteduMacKey",
      "smarteduAuthDiff",
    ]);
  }

  /**
   * @param {string | null | undefined} accessToken
   * @returns {Record<string, string>}
   */
  function buildSmartEduAuthHeaders(accessToken) {
    const token = (accessToken || "").trim();
    if (!token) {
      return {};
    }
    return {
      "X-ND-AUTH": `MAC id="${token}",nonce="0",mac="0"`,
    };
  }

  /**
   * Append accessToken query suffix for CDN download URLs.
   * @param {string} url
   * @param {string | null | undefined} accessToken
   * @returns {string}
   */
  function appendAccessTokenQuery(url, accessToken) {
    const token = (accessToken || "").trim();
    if (!token) {
      return url;
    }
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}accessToken=${encodeURIComponent(token)}`;
  }

  MindGraphDocExtract.isSmartEduAuthTokenKey = isSmartEduAuthTokenKey;
  MindGraphDocExtract.parseSmartEduAuthRecord = parseSmartEduAuthRecord;
  MindGraphDocExtract.parseSmartEduAuthStorageValue = parseSmartEduAuthStorageValue;
  MindGraphDocExtract.ensureSmartEduSigningSession = ensureSmartEduSigningSession;
  MindGraphDocExtract.persistSmartEduAuthSession = persistSmartEduAuthSession;
  MindGraphDocExtract.readSmartEduTokenFromPage = readSmartEduTokenFromPage;
  MindGraphDocExtract.readSmartEduTokenFromTabId = readSmartEduTokenFromTabId;
  MindGraphDocExtract.discoverSmartEduToken = discoverSmartEduToken;
  MindGraphDocExtract.persistSmartEduToken = persistSmartEduToken;
  MindGraphDocExtract.clearSmartEduToken = clearSmartEduToken;
  MindGraphDocExtract.buildSmartEduAuthHeaders = buildSmartEduAuthHeaders;
  MindGraphDocExtract.appendAccessTokenQuery = appendAccessTokenQuery;
  global.MindGraphDocExtract = MindGraphDocExtract;
})(typeof self !== "undefined" ? self : globalThis);

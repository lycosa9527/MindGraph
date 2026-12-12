/**
 * Page-context lesson auth token reader + passive sync to extension storage.
 * Keep parse logic in sync with doc-extract/smartedu/token.js (parseSmartEduAuthRecord).
 */
(function (global) {
  "use strict";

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
   * Keep this in sync with doc-extract/smartedu/token.js parseSmartEduAuthRecord.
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
    if (!macKey) {
      const fromCookie = readUcTokenCookie();
      if (fromCookie && fromCookie.accessToken) {
        return {
          accessToken: fromCookie.accessToken,
          macKey: fromCookie.macKey,
          diff: fromCookie.diff,
          rawKey: "UC_TOKEN",
        };
      }
    }
    return { accessToken, macKey, diff, rawKey };
  }

  /**
   * @returns {{ accessToken: string, macKey: string, diff: number } | null}
   */
  function readUcTokenCookie() {
    if (typeof document === "undefined" || !document.cookie) {
      return null;
    }
    const parts = document.cookie.split(";");
    for (let i = 0; i < parts.length; i += 1) {
      const part = parts[i];
      const idx = part.indexOf("=");
      if (idx < 0) {
        continue;
      }
      const name = part.slice(0, idx).trim();
      if (!/^UC_TOKEN/i.test(name)) {
        continue;
      }
      let value = part.slice(idx + 1).trim();
      try {
        value = decodeURIComponent(value);
      } catch {
        /* keep the raw cookie value */
      }
      const record = parseSmartEduAuthRecord(value);
      if (record && record.macKey) {
        return record;
      }
    }
    return null;
  }

  /**
   * @returns {{ accessToken: string | null, rawKey: string | null }}
   */
  function syncTokenToExtension() {
    const result = readSmartEduTokenFromPage();
    if (
      result.accessToken &&
      typeof chrome !== "undefined" &&
      chrome.runtime &&
      typeof chrome.runtime.sendMessage === "function"
    ) {
      chrome.runtime.sendMessage({
        type: "SAVE_SMARTEDU_TOKEN",
        token: result.accessToken,
        macKey: result.macKey,
        diff: result.diff,
      });
    }
    return result;
  }

  global.__MGSmartEduTokenRead = readSmartEduTokenFromPage;

  if (typeof window !== "undefined" && typeof localStorage !== "undefined") {
    syncTokenToExtension();
    window.addEventListener("storage", (event) => {
      if (event.key && event.key.toUpperCase().includes("ND_UC_AUTH")) {
        syncTokenToExtension();
      }
    });
  }
})(typeof globalThis !== "undefined" ? globalThis : window);

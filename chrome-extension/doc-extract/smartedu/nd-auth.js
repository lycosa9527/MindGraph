/**
 * Per-URL X-ND-AUTH for the lesson CDN.
 * Nonce is milliseconds plus the login clock skew, then an 8-character salt.
 * The MAC is HMAC-SHA256 over nonce, method, path, and host, Base64-encoded.
 */
(function (global) {
  "use strict";

  const MindGraphDocExtract = global.MindGraphDocExtract || {};
  const ND_AUTH_SALT_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";

  /**
   * @param {number} [length]
   * @returns {string}
   */
  function ndAuthSalt(length) {
    const size = length || 8;
    const bytes = new Uint8Array(size);
    crypto.getRandomValues(bytes);
    let out = "";
    for (let i = 0; i < size; i += 1) {
      out += ND_AUTH_SALT_ALPHABET[bytes[i] % ND_AUTH_SALT_ALPHABET.length];
    }
    return out;
  }

  /**
   * @param {number} diff
   * @param {number} [nowMs]
   * @param {string} [salt]
   * @returns {string}
   */
  function ndAuthNonce(diff, nowMs, salt, unit) {
    const skew = Number(diff);
    const safeSkew = Number.isFinite(skew) ? skew : 0;
    const now = typeof nowMs === "number" ? nowMs : Date.now();
    const stamp = unit === "s" ? Math.floor((now + safeSkew) / 1000) : Math.trunc(now + safeSkew);
    return `${stamp}:${salt || ndAuthSalt(8)}`;
  }

  /**
   * @param {string} url
   * @param {string} method
   * @param {string} nonce
   * @returns {string}
   */
  function ndAuthSigningString(url, method, nonce) {
    const parsed = new URL(url);
    const path = parsed.pathname || "/";
    const verb = (method || "GET").toUpperCase();
    return `${nonce}\n${verb}\n${path}\n${parsed.hostname}\n`;
  }

  /**
   * @param {string} message
   * @param {string} macKey
   * @returns {Promise<string>}
   */
  async function ndAuthMac(message, macKey) {
    const encoder = new TextEncoder();
    const cryptoKey = await crypto.subtle.importKey(
      "raw",
      encoder.encode(macKey),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["sign"],
    );
    const signature = await crypto.subtle.sign("HMAC", cryptoKey, encoder.encode(message));
    const bytes = new Uint8Array(signature);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 1) {
      binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary);
  }

  /**
   * @param {string} url
   * @param {string} method
   * @param {{ accessToken: string, macKey: string, diff?: number }} session
   * @param {{ nowMs?: number, salt?: string, nonceUnit?: string }} [options]
   * @returns {Promise<string>}
   */
  async function buildNdAuthHeader(url, method, session, options) {
    const accessToken = session && typeof session.accessToken === "string" ? session.accessToken.trim() : "";
    const macKey = session && typeof session.macKey === "string" ? session.macKey.trim() : "";
    if (!accessToken || !macKey || /[\r\n"]/.test(accessToken)) {
      return "";
    }
    const opts = options || {};
    const nonce = ndAuthNonce(session.diff, opts.nowMs, opts.salt, opts.nonceUnit);
    const mac = await ndAuthMac(ndAuthSigningString(url, method, nonce), macKey);
    return `MAC id="${accessToken}",nonce="${nonce}",mac="${mac}"`;
  }

  MindGraphDocExtract.ndAuthNonce = ndAuthNonce;
  MindGraphDocExtract.ndAuthSigningString = ndAuthSigningString;
  MindGraphDocExtract.buildNdAuthHeader = buildNdAuthHeader;
  global.MindGraphDocExtract = MindGraphDocExtract;
})(typeof self !== "undefined" ? self : globalThis);

/**
 * H.264 and AV1 file detection for any page.
 * A codec name in the address is enough. A plain file is checked by its header.
 */
(function (global) {
  "use strict";

  /**
   * @param {unknown} value
   * @returns {"h264" | "av1" | ""}
   */
  function kindFromText(value) {
    let text = String(value || "").toLowerCase();
    try {
      text = decodeURIComponent(text);
    } catch {
      /* keep the raw text */
    }
    if (/avc1|avc3|\bh264\b/.test(text)) {
      return "h264";
    }
    if (/av01|\bav1\b/.test(text)) {
      return "av1";
    }
    return "";
  }

  /**
   * @param {Uint8Array | null | undefined} bytes
   * @returns {"h264" | "av1" | ""}
   */
  function kindFromBytes(bytes) {
    if (!bytes || !bytes.length) {
      return "";
    }
    const size = Math.min(bytes.length, 65536);
    let text = "";
    for (let index = 0; index < size; index += 1) {
      text += String.fromCharCode(bytes[index]);
    }
    const folded = text.toLowerCase();
    if (folded.includes("#extm3u")) {
      return kindFromText(folded);
    }
    if (folded.includes("avc1") || folded.includes("avc3")) {
      return "h264";
    }
    if (folded.includes("av01")) {
      return "av1";
    }
    return "";
  }

  /**
   * @param {unknown} value
   * @returns {string}
   */
  function httpUrl(value) {
    const text = String(value || "").trim();
    if (!text || text.length > 20000) {
      return "";
    }
    if (text.startsWith("https://") || text.startsWith("http://")) {
      return text;
    }
    return "";
  }

  /**
   * @param {string} url
   * @returns {boolean}
   */
  function looksMedia(url) {
    const lower = url.toLowerCase();
    const path = lower.split("?")[0];
    if (/\.(mp4|m4s|webm|mov|m3u8)$/.test(path)) {
      return true;
    }
    return /avc1|avc3|av01|h264|mime_type=video/.test(lower);
  }

  /**
   * @param {string} url
   * @returns {"hls" | "file"}
   */
  function saveKindFor(url) {
    return url.toLowerCase().split("?")[0].endsWith(".m3u8") ? "hls" : "file";
  }

  /**
   * @param {Array<string>} urls
   * @returns {{ url: string, kind: "h264" | "av1", saveKind: "hls" | "file" } | null}
   */
  function pickCoded(urls) {
    let av1 = "";
    const list = Array.isArray(urls) ? urls : [];
    for (let index = 0; index < list.length; index += 1) {
      const url = httpUrl(list[index]);
      const kind = kindFromText(url);
      if (kind === "h264") {
        return { url, kind, saveKind: saveKindFor(url) };
      }
      if (kind === "av1" && !av1) {
        av1 = url;
      }
    }
    if (!av1) {
      return null;
    }
    return { url: av1, kind: "av1", saveKind: saveKindFor(av1) };
  }

  /**
   * Direct player addresses, then media requests the page already made.
   * @param {Window | null} page
   * @returns {Array<string>}
   */
  function collectCandidates(page) {
    const found = [];
    const push = (value, requireMedia) => {
      const url = httpUrl(value);
      if (!url || found.indexOf(url) !== -1 || found.length >= 6) {
        return;
      }
      if (requireMedia && !looksMedia(url)) {
        return;
      }
      found.push(url);
    };
    const doc = page && page.document
      ? page.document
      : (typeof document !== "undefined" ? document : null);
    if (doc && typeof doc.querySelectorAll === "function") {
      doc.querySelectorAll("video, video source").forEach((node) => {
        push(node.currentSrc || node.src || "", false);
      });
    }
    const performanceApi = page && page.performance
      ? page.performance
      : (typeof performance !== "undefined" ? performance : null);
    if (performanceApi && typeof performanceApi.getEntriesByType === "function") {
      const entries = performanceApi.getEntriesByType("resource") || [];
      entries.forEach((entry) => {
        push(entry && entry.name, true);
      });
    }
    return found;
  }

  /**
   * @param {string} url
   * @param {string} pageUrl
   * @returns {Promise<{ url: string, kind: "h264" | "av1", saveKind: "hls" | "file" } | null>}
   */
  async function sniff(url, pageUrl) {
    const target = httpUrl(url);
    if (!target || typeof fetch !== "function") {
      return null;
    }
    const known = pickCoded([target]);
    if (known) {
      return known;
    }
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 3000) : 0;
    try {
      const headers = { Range: "bytes=0-65535" };
      if (pageUrl) {
        headers.Referer = pageUrl;
      }
      const response = await fetch(target, {
        credentials: "include",
        headers,
        signal: controller ? controller.signal : undefined,
      });
      if (!response || (response.status !== 200 && response.status !== 206)) {
        return null;
      }
      const reader = response.body && response.body.getReader ? response.body.getReader() : null;
      const chunk = reader ? (await reader.read()).value : new Uint8Array(await response.arrayBuffer());
      if (reader) {
        await reader.cancel();
      }
      const kind = kindFromBytes(chunk || new Uint8Array());
      if (!kind) {
        return null;
      }
      return { url: target, kind, saveKind: saveKindFor(target) };
    } catch {
      return null;
    } finally {
      if (timer) {
        clearTimeout(timer);
      }
    }
  }

  /**
   * @param {Array<string>} urls
   * @param {string} pageUrl
   * @returns {Promise<{ url: string, kind: "h264" | "av1", saveKind: "hls" | "file" } | null>}
   */
  async function resolveCandidates(urls, pageUrl) {
    const known = pickCoded(urls);
    if (known) {
      return known;
    }
    const list = Array.isArray(urls) ? urls.slice(0, 2) : [];
    for (let index = 0; index < list.length; index += 1) {
      const sniffed = await sniff(list[index], pageUrl || "");
      if (sniffed) {
        return sniffed;
      }
    }
    return null;
  }

  global.MindGraphVideoCodec = {
    kindFromText,
    kindFromBytes,
    collectCandidates,
    pickCoded,
    sniff,
    resolveCandidates,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

/**
 * Shared URL helpers for the platform film readers.
 * Loaded before video-youtube.js, video-byte.js, and video-platforms.js.
 */
(function (global) {
  "use strict";

  const MAX_URL_LENGTH = 20000;

  /**
   * @param {unknown} value
   * @returns {string}
   */
  function httpMediaUrl(value) {
    if (typeof value !== "string") {
      return "";
    }
    const text = value.trim();
    if (!text || text.length > MAX_URL_LENGTH) {
      return "";
    }
    if (text.startsWith("https://") || text.startsWith("http://")) {
      return text;
    }
    return "";
  }

  /**
   * @param {unknown} value
   * @returns {unknown}
   */
  function asObject(value) {
    if (typeof value === "string") {
      const text = value.trim();
      if (!text) {
        return null;
      }
      try {
        return JSON.parse(text);
      } catch {
        try {
          return JSON.parse(decodeURIComponent(text));
        } catch {
          return null;
        }
      }
    }
    return value && typeof value === "object" ? value : null;
  }

  /**
   * @param {string} url
   * @param {string} key
   * @returns {string}
   */
  function stripParam(url, key) {
    return String(url || "").replace(new RegExp(`([?&])${key}=[^&#]*`, "g"), "$1");
  }

  /**
   * Drop playback range markers without re-encoding the signed query.
   * @param {string} url
   * @returns {string}
   */
  function stripPlayback(url) {
    let text = stripParam(stripParam(stripParam(url, "range"), "rn"), "rbuf");
    text = text.replace(/\?&+/g, "?").replace(/&&+/g, "&").replace(/[?&]$/, "");
    return text;
  }

  /**
   * @param {string} url
   * @returns {URL | null}
   */
  function parsedUrl(url) {
    try {
      return new URL(url);
    } catch {
      return null;
    }
  }

  /**
   * @param {string} host
   * @returns {string}
   */
  function hostKind(host) {
    const name = String(host || "").toLowerCase();
    if (
      name === "youtu.be"
      || name === "youtube.com"
      || name.endsWith(".youtube.com")
      || name === "youtube-nocookie.com"
      || name.endsWith(".youtube-nocookie.com")
    ) {
      return "youtube";
    }
    if (name === "tiktok.com" || name.endsWith(".tiktok.com")) {
      return "tiktok";
    }
    if (
      name === "douyin.com"
      || name.endsWith(".douyin.com")
      || name === "iesdouyin.com"
      || name.endsWith(".iesdouyin.com")
    ) {
      return "douyin";
    }
    if (name === "vimeo.com" || name.endsWith(".vimeo.com")) {
      return "vimeo";
    }
    if (name === "dailymotion.com" || name.endsWith(".dailymotion.com") || name === "dai.ly") {
      return "dailymotion";
    }
    if (name === "reddit.com" || name.endsWith(".reddit.com") || name === "v.redd.it") {
      return "reddit";
    }
    if (
      name === "instagram.com"
      || name.endsWith(".instagram.com")
      || name === "twitter.com"
      || name.endsWith(".twitter.com")
      || name === "x.com"
      || name.endsWith(".x.com")
      || name === "facebook.com"
      || name.endsWith(".facebook.com")
      ||       name === "fb.watch"
      || name.endsWith(".fb.watch")
    ) {
      return "meta";
    }
    if (name === "streamable.com" || name.endsWith(".streamable.com")) {
      return "streamable";
    }
    if (name === "twitch.tv" || name.endsWith(".twitch.tv")) {
      return "twitch";
    }
    if (name === "loom.com" || name.endsWith(".loom.com")) {
      return "loom";
    }
    if (
      name === "pinterest.com"
      || name.endsWith(".pinterest.com")
      || name === "pin.it"
    ) {
      return "pinterest";
    }
    if (name === "bsky.app" || name.endsWith(".bsky.app")) {
      return "bsky";
    }
    return "";
  }

  /**
   * @param {Window | null} page
   * @returns {{ win: Window | null, doc: Document | null, host: string, href: string }}
   */
  function contextOf(page) {
    const win = page || (typeof window === "undefined" ? null : window);
    let host = "";
    let href = "";
    try {
      const loc = (win && win.location) || (typeof location !== "undefined" ? location : null);
      host = loc && loc.hostname ? String(loc.hostname) : "";
      href = loc && loc.href ? String(loc.href) : "";
    } catch {
      host = "";
      href = "";
    }
    const doc = (win && win.document) || (typeof document !== "undefined" ? document : null);
    return { win, doc, host, href };
  }

  /**
   * @param {Window | null} win
   * @param {string} key
   * @returns {unknown}
   */
  function readWindow(win, key) {
    if (!win) {
      return null;
    }
    try {
      return win[key];
    } catch {
      return null;
    }
  }

  /**
   * @param {Document | null} doc
   * @param {string} id
   * @returns {unknown}
   */
  function readScript(doc, id) {
    if (!doc || typeof doc.getElementById !== "function") {
      return null;
    }
    const node = doc.getElementById(id);
    return node ? asObject(node.textContent || "") : null;
  }

  /**
   * @param {string} url
   * @returns {boolean}
   */
  function isImage(url) {
    return /\.(jpg|jpeg|png|webp|gif)$/i.test(String(url || "").split("?")[0]);
  }

  /**
   * @param {string} url
   * @returns {boolean}
   */
  function isPlaylist(url) {
    return String(url || "").toLowerCase().split("?")[0].endsWith(".m3u8");
  }

  /**
   * @param {unknown} value
   * @returns {string}
   */
  function firstHttp(value) {
    if (typeof value === "string") {
      return httpMediaUrl(value);
    }
    if (Array.isArray(value)) {
      for (let index = 0; index < value.length; index += 1) {
        const nested = firstHttp(value[index]);
        if (nested) {
          return nested;
        }
      }
      return "";
    }
    if (value && typeof value === "object") {
      const lists = [value.UrlList, value.urlList, value.url_list];
      for (let index = 0; index < lists.length; index += 1) {
        const nested = firstHttp(lists[index]);
        if (nested) {
          return nested;
        }
      }
      return httpMediaUrl(value.src) || httpMediaUrl(value.url) || "";
    }
    return "";
  }

  /**
   * @param {object | null} film
   * @returns {object | null}
   */
  function publish(film) {
    if (!film || !film.saveVideoUrl) {
      return null;
    }
    return {
      saveKind: film.saveKind || "file",
      saveVideoUrl: film.saveVideoUrl,
      saveAudioUrl: film.saveAudioUrl || "",
    };
  }

  /**
   * @param {string} url
   * @returns {object | null}
   */
  function fileTarget(url) {
    if (!url) {
      return null;
    }
    return {
      saveKind: isPlaylist(url) ? "hls" : "file",
      saveVideoUrl: url,
      saveAudioUrl: "",
    };
  }

  global.MindGraphVideoPlatformUrl = {
    httpMediaUrl,
    asObject,
    stripPlayback,
    parsedUrl,
    hostKind,
    contextOf,
    readWindow,
    readScript,
    isImage,
    isPlaylist,
    firstHttp,
    publish,
    fileTarget,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

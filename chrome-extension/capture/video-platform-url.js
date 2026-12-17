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
   * A watch URL is a video page even before the player inserts a tag or a file.
   * Homepages and ordinary posts stay out.
   * @param {string} host
   * @param {string} href
   * @returns {boolean}
   */
  function isWatchHref(host, href) {
    const name = String(host || "").toLowerCase();
    let path = "";
    let search = "";
    try {
      const url = new URL(String(href || ""));
      path = url.pathname;
      search = url.search;
    } catch {
      return false;
    }
    if (name === "youtu.be") {
      return /^\/[\w-]{6,}/.test(path);
    }
    if (name === "youtube.com" || name.endsWith(".youtube.com") || name.endsWith("youtube-nocookie.com")) {
      return path === "/watch" || path.startsWith("/shorts/") || path.startsWith("/embed/");
    }
    if (name.endsWith("tiktok.com")) {
      return /\/video\/\d+/.test(path);
    }
    if (name.endsWith("douyin.com") || name.endsWith("iesdouyin.com")) {
      return /\/video\/\d+/.test(path) || /[?&]modal_id=\d+/.test(search);
    }
    if (name.endsWith("vimeo.com")) {
      return /^\/(?:video\/)?\d{5,}/.test(path);
    }
    if (name.endsWith("dailymotion.com")) {
      return /^\/video\/[a-z0-9]+/i.test(path);
    }
    if (name === "dai.ly") {
      return /^\/[a-z0-9]+/i.test(path);
    }
    if (name.endsWith("bilibili.com")) {
      return /\/video\/(?:BV[0-9A-Za-z]+|av\d+)/.test(path);
    }
    if (name === "v.qq.com") {
      return /^\/x\/(?:cover|page)\//.test(path);
    }
    if (name.endsWith("youku.com")) {
      return path.includes("/v_show/id_") || path.startsWith("/video/");
    }
    if (name.endsWith("iqiyi.com")) {
      return /^\/[vwa]_/.test(path);
    }
    if (name === "haokan.baidu.com") {
      return path === "/v" || path.startsWith("/v/");
    }
    if (name.endsWith("acfun.cn")) {
      return path.startsWith("/v/");
    }
    if (name.endsWith("mgtv.com")) {
      return path.startsWith("/b/");
    }
    if (name.endsWith("kuaishou.com")) {
      return path.startsWith("/short-video/") || path.startsWith("/fw/photo/");
    }
    if (name.endsWith("ixigua.com")) {
      return /^\/\d{6,}/.test(path);
    }
    if (name.endsWith("weibo.com") && (name.startsWith("video.") || path.startsWith("/tv/"))) {
      return true;
    }
    if (name === "v.redd.it") {
      return path.length > 1;
    }
    if (name.endsWith("twitch.tv")) {
      return /\/videos\/\d+/.test(path) || /\/clip\/[^/]+/.test(path) || name.startsWith("clips.");
    }
    if (name.endsWith("loom.com")) {
      return path.startsWith("/share/");
    }
    if (name.endsWith("streamable.com")) {
      return /^\/[a-z0-9]{4,}$/i.test(path);
    }
    if (name.endsWith("instagram.com")) {
      return /^\/(?:reel|reels|tv)\//.test(path);
    }
    if (name.endsWith("facebook.com") || name === "fb.watch" || name.endsWith(".fb.watch")) {
      return name === "fb.watch" || name.endsWith(".fb.watch") || /^\/(?:reel|watch|videos)\//.test(path);
    }
    return false;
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
    isWatchHref,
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

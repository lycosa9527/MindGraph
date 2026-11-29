/**
 * Read a page's video title and audio address from the page's own JS.
 * Injected into the page's main world so player state is visible.
 * The service worker also loads this file; it only publishes when it is in the page.
 */
(function (global) {
  "use strict";

  const MAX_URL_LENGTH = 8000;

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
   * @param {string} url
   * @param {boolean} highest
   * @returns {number}
   */
  function playlistRank(url, highest) {
    const path = url.toLowerCase();
    if (!path.includes(".m3u8")) {
      return -1;
    }
    const order = highest
      ? [["1080", 40], ["x720", 30], ["720p", 30], ["x480", 20], ["480p", 20], ["x360", 10], ["360p", 10]]
      : [["x360", 40], ["360p", 40], ["x480", 30], ["480p", 30], ["x720", 20], ["720p", 20], ["1080", 10]];
    for (let index = 0; index < order.length; index += 1) {
      if (path.includes(order[index][0])) {
        return order[index][1];
      }
    }
    return 5;
  }

  /**
   * @param {unknown} detail
   * @param {boolean} highest
   * @returns {string}
   */
  function walkSmartEduPlaylists(detail, highest) {
    const stack = [detail];
    const seen = new Set();
    let best = "";
    let bestRank = -1;
    let visits = 0;
    while (stack.length && visits < 8000) {
      const node = stack.pop();
      visits += 1;
      if (!node || typeof node !== "object") {
        continue;
      }
      if (seen.has(node)) {
        continue;
      }
      seen.add(node);
      const values = Array.isArray(node) ? node : Object.values(node);
      const limit = Math.min(values.length, 80);
      for (let index = 0; index < limit; index += 1) {
        const value = values[index];
        if (typeof value === "string") {
          const rank = playlistRank(value, highest);
          const url = httpMediaUrl(value);
          if (url && rank > bestRank) {
            best = url;
            bestRank = rank;
          }
          continue;
        }
        if (value && typeof value === "object") {
          stack.push(value);
        }
      }
    }
    return best;
  }

  /**
   * SmartEdu keeps the classroom film as HLS. The lesson soundtrack uses
   * the smaller rendition. The saved MP4 uses the largest.
   * @param {unknown} detail
   * @returns {string}
   */
  function pickSmartEduPlaylist(detail) {
    return walkSmartEduPlaylists(detail, false);
  }

  /**
   * @param {unknown} detail
   * @returns {string}
   */
  function pickSmartEduFilm(detail) {
    return walkSmartEduPlaylists(detail, true);
  }

  /**
   * @param {unknown} detail
   * @returns {string}
   */
  function smartEduTitle(detail) {
    if (!detail || typeof detail !== "object") {
      return "";
    }
    const title = detail.global_title;
    if (typeof title === "string") {
      return cleanVideoTitle(title);
    }
    if (title && typeof title === "object") {
      return cleanVideoTitle(title["zh-CN"] || title.zh_cn || "");
    }
    return "";
  }

  /**
   * @param {string} playlistUrl
   * @returns {Promise<string>}
   */
  async function withLessonToken(playlistUrl) {
    const docs = global.MindGraphDocExtract;
    if (!playlistUrl || !docs || typeof docs.appendAccessTokenQuery !== "function") {
      return playlistUrl;
    }
    if (!playlistUrl.includes("ndr-private")) {
      return playlistUrl;
    }
    if (typeof chrome === "undefined" || !chrome.storage || !chrome.storage.local) {
      return playlistUrl;
    }
    try {
      const stored = await chrome.storage.local.get("smarteduAccessToken");
      const token = stored && stored.smarteduAccessToken ? String(stored.smarteduAccessToken) : "";
      return token ? docs.appendAccessTokenQuery(playlistUrl, token) : playlistUrl;
    } catch {
      return playlistUrl;
    }
  }

  /**
   * Fill a SmartEdu soundtrack when the player only exposes a blob address.
   * Other sites keep the address the page probe already found.
   * @param {object | null} probed
   * @returns {Promise<object | null>}
   */
  async function resolveLessonMedia(probed) {
    if (!probed || probed.audioUrl) {
      return probed;
    }
    const docs = global.MindGraphDocExtract;
    if (!docs || typeof docs.parseSmartEduUrl !== "function") {
      return probed;
    }
    const parsed = docs.parseSmartEduUrl(probed.pageUrl || "");
    if (!parsed || !parsed.detailUrl) {
      return probed;
    }
    try {
      const res = await fetch(parsed.detailUrl);
      if (!res.ok) {
        return probed;
      }
      const detail = await res.json();
      const playlist = pickSmartEduPlaylist(detail);
      const film = pickSmartEduFilm(detail);
      if (!playlist && !film) {
        return probed;
      }
      if (playlist) {
        probed.audioUrl = await withLessonToken(playlist);
      }
      if (film) {
        probed.saveKind = "hls";
        probed.saveVideoUrl = await withLessonToken(film);
      }
      probed.found = true;
      if (!probed.title) {
        probed.title = smartEduTitle(detail);
      }
      return probed;
    } catch {
      return probed;
    }
  }

  /**
   * @param {unknown} title
   * @returns {string}
   */
  function cleanVideoTitle(title) {
    return String(title || "")
      .replace(/\s*[-_|｜]\s*哔哩哔哩[\s\S]*$/, "")
      .replace(/\s*[-_|｜]\s*bilibili[\s\S]*$/i, "")
      .replace(/\s*[-_|｜]\s*小红书[\s\S]*$/, "")
      .replace(/\s*[-_|｜]\s*国家中小学智慧教育平台[\s\S]*$/, "")
      .replace(/\s*[-_|｜]\s*智慧教育平台[\s\S]*$/, "")
      .replace(/\s*[-_|｜]\s*微信公众号[\s\S]*$/, "")
      .replace(/\s*[-_|｜]\s*腾讯视频[\s\S]*$/, "")
      .replace(/\s*[-_|｜]\s*优酷[\s\S]*$/, "")
      .replace(/\s*[-_|｜]\s*爱奇艺[\s\S]*$/, "")
      .replace(/\s*[-_|｜]\s*抖音[\s\S]*$/, "")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 200);
  }

  /**
   * @returns {string}
   */
  function elementAudioUrl() {
    if (typeof document === "undefined" || !document.querySelectorAll) {
      return "";
    }
    const videos = document.querySelectorAll("video");
    for (let index = 0; index < videos.length; index += 1) {
      const video = videos[index];
      const url = httpMediaUrl(video.currentSrc || video.src || "");
      if (url) {
        return url;
      }
    }
    return "";
  }

  /**
   * @returns {string}
   */
  function pageTitle() {
    if (typeof document === "undefined") {
      return "";
    }
    const heading = document.querySelector("h1.video-title, .video-title, #detail-title");
    const fromHeading = heading && heading.textContent ? heading.textContent : "";
    const meta = document.querySelector('meta[property="og:title"]');
    const fromMeta = meta ? meta.getAttribute("content") || "" : "";
    return cleanVideoTitle(fromHeading || fromMeta || document.title || "");
  }

  /**
   * @returns {{ found: boolean, title: string, audioUrl: string, pageUrl: string }}
   */
  function collectPageVideo() {
    const page = typeof window === "undefined" ? null : window;
    const mediaApi = global.MindGraphVideoMedia || global.__mgVideoMedia || null;
    if (global.__mgVideoMedia) {
      try {
        delete global.__mgVideoMedia;
      } catch {
        global.__mgVideoMedia = undefined;
      }
    }
    const save = mediaApi && mediaApi.collectSaveTarget
      ? mediaApi.collectSaveTarget(page)
      : { saveKind: "", saveVideoUrl: "", saveAudioUrl: "" };
    const lessonUrl = mediaApi && typeof mediaApi.collectLessonTarget === "function"
      ? mediaApi.collectLessonTarget(page)
      : "";
    const audioUrl = lessonUrl || elementAudioUrl();
    const hasTag =
      typeof document !== "undefined" &&
      typeof document.querySelector === "function" &&
      Boolean(document.querySelector("video"));
    const pageUrl =
      typeof location !== "undefined" && location.href ? String(location.href).slice(0, 2000) : "";
    return {
      found: Boolean(audioUrl) || hasTag,
      title: pageTitle(),
      audioUrl: audioUrl.slice(0, MAX_URL_LENGTH),
      pageUrl,
      saveKind: save.saveKind || "",
      saveVideoUrl: (save.saveVideoUrl || "").slice(0, MAX_URL_LENGTH),
      saveAudioUrl: (save.saveAudioUrl || "").slice(0, MAX_URL_LENGTH),
    };
  }

  function publishPageVideo() {
    if (typeof document === "undefined" || !document.documentElement) {
      return;
    }
    let payload;
    try {
      payload = collectPageVideo();
    } catch {
      payload = { found: false, title: "", audioUrl: "", pageUrl: "", saveKind: "", saveVideoUrl: "", saveAudioUrl: "" };
    }
    document.documentElement.setAttribute("data-mg-video", JSON.stringify(payload));
  }

  const api = {
    collectPageVideo,
    pickSmartEduPlaylist,
    pickSmartEduFilm,
    cleanVideoTitle,
    httpMediaUrl,
    resolveLessonMedia,
  };
  const inExtension = typeof chrome !== "undefined" && chrome.runtime;
  const inTest = typeof document === "undefined";
  if (inExtension || inTest) {
    global.MindGraphVideoProbe = api;
  }
  if (!inExtension) {
    publishPageVideo();
  }
})(typeof globalThis !== "undefined" ? globalThis : self);

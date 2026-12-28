/**
 * Read a page's video title and audio address from the page's own JS.
 * Injected into the page's main world so player state is visible.
 * The service worker also loads this file; it only publishes when it is in the page.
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
  function walkSmartEduPlaylists(detail, highest, directory) {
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
          if (directory && !value.includes(directory)) {
            continue;
          }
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
  function pickSmartEduPlaylist(detail, directory) {
    return walkSmartEduPlaylists(detail, false, directory || "");
  }

  /**
   * Directory of one rendition, so the soundtrack stays on that same film.
   * @param {string} url
   * @returns {string}
   */
  function filmDirectory(url) {
    try {
      const path = new URL(url).pathname;
      const slash = path.lastIndexOf("/");
      return slash > 0 ? path.slice(0, slash + 1) : "";
    } catch {
      return "";
    }
  }

  /**
   * Same file the download checklist saves as MP4: this class hour, highest rendition.
   * @param {unknown} detail
   * @param {string} [classHourId]
   * @returns {string}
   */
  function lessonFilmUrl(detail, classHourId) {
    const docs = global.MindGraphDocExtract;
    if (docs && typeof docs.extractAssetsFromDetailJson === "function") {
      const assets = docs.extractAssetsFromDetailJson(detail, classHourId);
      const video = (assets || []).find((asset) => asset && asset.localKind === "m3u8" && asset.downloadUrl);
      if (video) {
        return String(video.downloadUrl);
      }
    }
    return pickSmartEduFilm(detail);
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
   * @returns {Promise<string>}
   */
  async function readStoredLessonToken() {
    const storage = global.MindGraphExtensionStorage;
    if (storage && typeof storage.getSmartEduTokenIfFresh === "function") {
      try {
        return String((await storage.getSmartEduTokenIfFresh()) || "");
      } catch {
        return "";
      }
    }
    if (typeof chrome === "undefined" || !chrome.storage || !chrome.storage.local) {
      return "";
    }
    try {
      const stored = await chrome.storage.local.get("smarteduAccessToken");
      return stored && stored.smarteduAccessToken ? String(stored.smarteduAccessToken) : "";
    } catch {
      return "";
    }
  }

  async function withLessonToken(playlistUrl) {
    const docs = global.MindGraphDocExtract;
    if (!playlistUrl || !docs || typeof docs.appendAccessTokenQuery !== "function") {
      return playlistUrl;
    }
    if (!playlistUrl.includes("ndr-private")) {
      return playlistUrl;
    }
    let token = await readStoredLessonToken();
    if (!token && global.chrome && chrome.tabs && typeof docs.discoverSmartEduToken === "function") {
      try {
        token = String((await docs.discoverSmartEduToken()) || "");
        if (token && typeof docs.persistSmartEduToken === "function") {
          await docs.persistSmartEduToken(token);
        }
      } catch {
        token = "";
      }
    }
    return token ? docs.appendAccessTokenQuery(playlistUrl, token) : playlistUrl;
  }

  /**
   * Fill a SmartEdu soundtrack when the player only exposes a blob address.
   * Other sites keep the address the page probe already found.
   * @param {object | null} probed
   * @returns {Promise<object | null>}
   */
  async function resolveLessonMedia(probed) {
    if (!probed) {
      return probed;
    }
    const needsSound = !probed.audioUrl;
    const needsFilm = !probed.saveVideoUrl;
    if (!needsSound && !needsFilm) {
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
      const film = lessonFilmUrl(detail, parsed.classHourId);
      const directory = filmDirectory(film);
      let playlist = directory ? pickSmartEduPlaylist(detail, directory) : "";
      if (!playlist) {
        playlist = pickSmartEduPlaylist(detail);
      }
      if (!playlist && !film) {
        return probed;
      }
      if (needsSound && playlist) {
        probed.audioUrl = await withLessonToken(playlist);
      }
      if (needsFilm && film) {
        probed.saveKind = probed.saveKind || "hls";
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
      .replace(/\s*[-_|｜]\s*YouTube[\s\S]*$/i, "")
      .replace(/\s*[-_|｜]\s*TikTok[\s\S]*$/i, "")
      .replace(/\s*[-_|｜]\s*Vimeo[\s\S]*$/i, "")
      .replace(/\s*[-_|｜]\s*Dailymotion[\s\S]*$/i, "")
      .replace(/\s*[-_|｜]\s*Reddit[\s\S]*$/i, "")
      .replace(/\s*[-_|｜]\s*Instagram[\s\S]*$/i, "")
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
    const codecApi = global.MindGraphVideoCodec;
    const codecCandidates = codecApi ? codecApi.collectCandidates(page) : [];
    let film = save;
    if ((!film || !film.saveVideoUrl) && codecApi) {
      const coded = codecApi.pickCoded(codecCandidates);
      if (coded) {
        film = { saveKind: coded.saveKind, saveVideoUrl: coded.url, saveAudioUrl: "" };
      }
    }
    const hasTag =
      typeof document !== "undefined" &&
      typeof document.querySelector === "function" &&
      Boolean(document.querySelector("video"));
    const bili = global.MindGraphVideoBilibili;
    const urlApi = global.MindGraphVideoPlatformUrl;
    const ctx = urlApi && typeof urlApi.contextOf === "function" ? urlApi.contextOf(page) : { host: "", href: "" };
    const watchHref = urlApi && typeof urlApi.isWatchHref === "function" ? urlApi.isWatchHref(ctx.host, ctx.href) : false;
    const watchState = bili && typeof bili.watchFrom === "function" ? bili.watchFrom(page) : false;
    const watch = watchHref || watchState;
    const pageUrl =
      typeof location !== "undefined" && location.href ? String(location.href).slice(0, 2000) : "";
    return {
      found: Boolean(audioUrl) || hasTag || watch,
      title: pageTitle(),
      audioUrl: audioUrl.slice(0, MAX_URL_LENGTH),
      pageUrl,
      saveKind: film.saveKind || "",
      saveVideoUrl: (film.saveVideoUrl || "").slice(0, MAX_URL_LENGTH),
      saveAudioUrl: (film.saveAudioUrl || "").slice(0, MAX_URL_LENGTH),
      downloadable: Boolean(film.saveVideoUrl),
      codecCandidates,
    };
  }

  /**
   * Resolve Bilibili before the generic file shortcut: a DASH picture has no sound.
   * @param {boolean} [refreshAudio]
   * @returns {Promise<object>}
   */
  async function collectPageVideoAsync(refreshAudio = false) {
    const page = typeof window === "undefined" ? null : window;
    const bili = global.MindGraphVideoBilibili;
    if (bili?.watchFrom(page)) {
      const film = await bili.collectFilm(page, refreshAudio);
      const direct = elementAudioUrl();
      const muxed = /\.(mp4|m3u8)(?:\?|$)/i.test(direct) ? direct : "";
      const saveVideoUrl = film?.saveVideoUrl || muxed;
      return {
        found: true,
        title: pageTitle(),
        pageUrl: page.location.href.slice(0, 2000),
        separateTracks: true,
        audioUrl: film?.saveAudioUrl || muxed,
        audioCandidates: film?.audioCandidates || [],
        saveKind: film?.saveKind || (muxed ? (/\.m3u8(?:\?|$)/i.test(muxed) ? "hls" : "file") : ""),
        saveVideoUrl,
        saveAudioUrl: film?.saveAudioUrl || "",
        downloadable: Boolean(saveVideoUrl),
      };
    }
    const ready = collectPageVideo();
    if (ready.saveVideoUrl) {
      if (!ready.audioUrl) {
        ready.audioUrl = ready.saveAudioUrl || ready.saveVideoUrl;
        ready.found = true;
      }
      return ready;
    }
    const platforms = global.MindGraphVideoPlatforms;
    if (!platforms || typeof platforms.collectSaveAsync !== "function") {
      return ready;
    }
    let extra = null;
    try {
      extra = await platforms.collectSaveAsync(page);
    } catch {
      extra = null;
    }
    if (!extra || !extra.saveVideoUrl) {
      return ready;
    }
    return {
      found: true,
      title: ready.title,
      audioUrl: ready.audioUrl || extra.saveAudioUrl || extra.saveVideoUrl,
      pageUrl: ready.pageUrl,
      saveKind: extra.saveKind || "file",
      saveVideoUrl: extra.saveVideoUrl,
      saveAudioUrl: extra.saveAudioUrl || "",
      downloadable: true,
      codecCandidates: ready.codecCandidates || [],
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
      payload = {
        found: false,
        title: "",
        audioUrl: "",
        pageUrl: "",
        saveKind: "",
        saveVideoUrl: "",
        saveAudioUrl: "",
        downloadable: false,
        codecCandidates: [],
      };
    }
    document.documentElement.setAttribute("data-mg-video", JSON.stringify(payload));
  }

  const api = {
    collectPageVideo,
    collectPageVideoAsync,
    pickSmartEduPlaylist,
    pickSmartEduFilm,
    lessonFilmUrl,
    cleanVideoTitle,
    httpMediaUrl,
    resolveLessonMedia,
  };
  const inExtension = typeof chrome !== "undefined" && chrome.runtime;
  global.MindGraphVideoProbe = api;
  if (typeof document !== "undefined" && !inExtension) {
    publishPageVideo();
  }
})(typeof globalThis !== "undefined" ? globalThis : self);

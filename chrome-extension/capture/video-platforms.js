/**
 * Film address for players that keep the URL in page state.
 * Injected after the URL, YouTube, and TikTok/Douyin readers.
 */
(function (global) {
  "use strict";

  const shared = global.MindGraphVideoPlatformUrl;
  const httpMediaUrl = shared.httpMediaUrl;
  const asObject = shared.asObject;
  const parsedUrl = shared.parsedUrl;
  const hostKind = shared.hostKind;
  const contextOf = shared.contextOf;
  const readWindow = shared.readWindow;
  const isImage = shared.isImage;
  const isPlaylist = shared.isPlaylist;
  const fileTarget = shared.fileTarget;

  /**
   * @param {unknown} config
   * @returns {Array<{ url: string, height: number, kind: string }>}
   */
  function vimeoFiles(config) {
    const parsed = asObject(config);
    const request = parsed && (parsed.request || (parsed.player && parsed.player.request));
    const files = request && request.files;
    const found = [];
    if (!files) {
      return found;
    }
    const progressive = Array.isArray(files.progressive) ? files.progressive : [];
    progressive.forEach((item) => {
      const url = httpMediaUrl(item && item.url);
      const mime = String((item && item.mime) || "");
      if (!url || isImage(url) || (mime && !mime.includes("mp4"))) {
        return;
      }
      found.push({ url, height: Number(item.height || item.width) || 0, kind: "file" });
    });
    if (found.length) {
      return found;
    }
    const cdns = files.hls && files.hls.cdns;
    if (cdns && typeof cdns === "object") {
      Object.values(cdns).forEach((cdn) => {
        const candidates = cdn ? [cdn.avc_url, cdn.url, cdn.fallback_url] : [];
        let playlist = "";
        candidates.forEach((candidate) => {
          const url = httpMediaUrl(candidate);
          if (!playlist && url && isPlaylist(url) && !url.includes("/drm/")) {
            playlist = url;
          }
        });
        if (playlist) {
          found.push({ url: playlist, height: 0, kind: "hls" });
        }
      });
    }
    return found;
  }

  /**
   * @param {Array<{ url: string, height: number, kind: string }>} files
   * @param {boolean} smallest
   * @returns {object | null}
   */
  function pickVimeoList(files, smallest) {
    const playable = files.filter((item) => item.kind === "file");
    const pool = playable.length ? playable : files;
    let chosen = null;
    pool.forEach((item) => {
      if (!chosen) {
        chosen = item;
        return;
      }
      const better = smallest ? item.height < chosen.height : item.height >= chosen.height;
      if (better) {
        chosen = item;
      }
    });
    if (!chosen) {
      return null;
    }
    return { saveKind: chosen.kind, saveVideoUrl: chosen.url, saveAudioUrl: "" };
  }

  /**
   * @param {unknown} config
   * @returns {object | null}
   */
  function pickVimeoFilm(config) {
    return pickVimeoList(vimeoFiles(config), false);
  }

  /**
   * @param {object} ctx
   * @returns {object | null}
   */
  function collectVimeo(ctx) {
    const config = readWindow(ctx.win, "playerConfig") || readWindow(ctx.win, "vimeoPlayerConfig");
    return pickVimeoFilm(config);
  }

  /**
   * @param {unknown} config
   * @returns {object | null}
   */
  function pickDailymotionFilm(config) {
    const parsed = asObject(config);
    const qualities = parsed && parsed.metadata && parsed.metadata.qualities;
    if (!qualities || typeof qualities !== "object") {
      return null;
    }
    let bestUrl = "";
    let bestHeight = -1;
    let hls = "";
    Object.keys(qualities).forEach((key) => {
      const list = Array.isArray(qualities[key]) ? qualities[key] : [];
      list.forEach((item) => {
        const url = httpMediaUrl(item && item.url);
        const type = String((item && item.type) || "");
        if (!url || isImage(url)) {
          return;
        }
        if (type.includes("mpegURL") || isPlaylist(url)) {
          hls = hls || url;
          return;
        }
        if (type && !type.includes("mp4")) {
          return;
        }
        const height = Number(key) || 0;
        if (height >= bestHeight) {
          bestUrl = url;
          bestHeight = height;
        }
      });
    });
    return fileTarget(bestUrl || hls);
  }

  /**
   * @param {unknown} payload
   * @returns {object | null}
   */
  function pickRedditFilm(payload) {
    const parsed = asObject(payload);
    if (!parsed) {
      return null;
    }
    const perms = parsed.playbackMp4s && Array.isArray(parsed.playbackMp4s.permutations)
      ? parsed.playbackMp4s.permutations
      : [];
    let videoUrl = "";
    let audioUrl = "";
    let size = -1;
    perms.forEach((item) => {
      const source = item && item.source;
      const url = httpMediaUrl(source && source.url);
      const dimensions = source && source.dimensions;
      const edge = Number(dimensions && (dimensions.width || dimensions.height)) || 0;
      if (!url || edge < size) {
        return;
      }
      videoUrl = url;
      size = edge;
      audioUrl = httpMediaUrl(item.audio && item.audio.url) || "";
    });
    if (videoUrl) {
      return { saveKind: audioUrl ? "dash" : "file", saveVideoUrl: videoUrl, saveAudioUrl: audioUrl };
    }
    const video = parsed.reddit_video || (parsed.media && parsed.media.reddit_video) || null;
    const fallback = httpMediaUrl(video && (video.fallback_url || video.fallbackUrl));
    if (fallback && !isImage(fallback)) {
      return fileTarget(fallback);
    }
    const hls = httpMediaUrl(video && video.hls_url);
    return hls ? fileTarget(hls) : null;
  }

  /**
   * @param {Document | null} doc
   * @returns {object | null}
   */
  function pickRedditElement(doc) {
    if (!doc || typeof doc.querySelector !== "function") {
      return null;
    }
    const node = doc.querySelector("shreddit-player, [packaged-media-json]");
    if (!node || typeof node.getAttribute !== "function") {
      return null;
    }
    return pickRedditFilm(node.getAttribute("packaged-media-json") || "");
  }

  /**
   * @param {string} url
   * @returns {boolean}
   */
  function isDirectMedia(url) {
    const parsed = parsedUrl(url);
    if (!parsed) {
      return false;
    }
    const path = parsed.pathname.toLowerCase();
    const host = parsed.hostname.toLowerCase();
    if (/\.(mp4|m3u8|webm|mov)$/.test(path)) {
      return true;
    }
    if (host.endsWith("video.twimg.com")) {
      return true;
    }
    if (host.endsWith("cdninstagram.com") || host.endsWith("fbcdn.net")) {
      return path.includes(".mp4") || url.toLowerCase().includes("mime=video");
    }
    return false;
  }

  /**
   * @param {Document | null} doc
   * @returns {object | null}
   */
  function pickMetaFilm(doc) {
    if (!doc || typeof doc.querySelector !== "function") {
      return null;
    }
    const selectors = [
      'meta[property="og:video:secure_url"]',
      'meta[property="og:video:url"]',
      'meta[property="og:video"]',
      'meta[name="twitter:player:stream"]',
    ];
    for (let index = 0; index < selectors.length; index += 1) {
      const node = doc.querySelector(selectors[index]);
      const content = node && typeof node.getAttribute === "function" ? node.getAttribute("content") || "" : "";
      const url = httpMediaUrl(content);
      if (url && isDirectMedia(url)) {
        return fileTarget(url);
      }
    }
    return null;
  }

  /**
   * @param {Window | null} page
   * @returns {object | null}
   */
  function collectSave(page) {
    const ctx = contextOf(page);
    const kind = hostKind(ctx.host);
    if (kind === "youtube") {
      const youtube = global.MindGraphVideoYouTube;
      return youtube ? youtube.collectYouTube(ctx) : null;
    }
    if (kind === "tiktok" || kind === "douyin") {
      const byte = global.MindGraphVideoByte;
      return byte ? byte.collectFilm(ctx, kind) : null;
    }
    if (kind === "vimeo") {
      return collectVimeo(ctx);
    }
    if (kind === "dailymotion") {
      return pickDailymotionFilm(readWindow(ctx.win, "__PLAYER_CONFIG__"));
    }
    if (kind === "reddit") {
      return pickRedditElement(ctx.doc);
    }
    if (kind === "meta") {
      return pickMetaFilm(ctx.doc);
    }
    if (kind === "pinterest") {
      const common = global.MindGraphVideoCommon;
      return common ? common.pickPinterest(ctx.doc) : null;
    }
    return null;
  }

  /**
   * @param {object} ctx
   * @returns {Promise<object | null>}
   */
  async function collectVimeoAsync(ctx) {
    const match = String(ctx.href || "").match(/vimeo\.com\/(?:video\/)?(\d{5,})/);
    if (!match) {
      return null;
    }
    const res = await fetch(`https://player.vimeo.com/video/${match[1]}/config`, { credentials: "omit" });
    if (!res || !res.ok) {
      return null;
    }
    return pickVimeoFilm(await res.json());
  }

  /**
   * @param {object} ctx
   * @returns {Promise<object | null>}
   */
  async function collectDailymotionAsync(ctx) {
    const match = String(ctx.href || "").match(/dailymotion\.com\/video\/([a-z0-9]+)|dai\.ly\/([a-z0-9]+)/i);
    const id = match ? match[1] || match[2] : "";
    if (!id) {
      return null;
    }
    const res = await fetch(`https://www.dailymotion.com/player/metadata/video/${id}`, { credentials: "omit" });
    if (!res || !res.ok) {
      return null;
    }
    const body = await res.json();
    return pickDailymotionFilm(body && body.metadata ? body : { metadata: body });
  }

  /**
   * Douyin detail API when the open page has not published a file yet.
   * @param {Window | null} page
   * @returns {Promise<object | null>}
   */
  async function collectSaveAsync(page) {
    const ready = collectSave(page);
    if (ready && ready.saveVideoUrl) {
      return ready;
    }
    const ctx = contextOf(page);
    if (String(ctx.host || "").includes("bilibili.com")) {
      const bili = global.MindGraphVideoBilibili;
      if (bili && typeof bili.collectFilm === "function") {
        try {
          const film = await bili.collectFilm(ctx.win);
          if (film && film.saveVideoUrl) {
            return film;
          }
        } catch {
          /* the watch page still counts as a video */
        }
      }
    }
    const kind = hostKind(ctx.host);
    if (kind === "vimeo") {
      try {
        const film = await collectVimeoAsync(ctx);
        if (film && film.saveVideoUrl) {
          return film;
        }
      } catch {
        /* the watch page still counts as a video */
      }
    }
    if (kind === "dailymotion") {
      try {
        const film = await collectDailymotionAsync(ctx);
        if (film && film.saveVideoUrl) {
          return film;
        }
      } catch {
        /* the watch page still counts as a video */
      }
    }
    if (kind === "douyin") {
      const byte = global.MindGraphVideoByte;
      const path = String(ctx.href || "").match(/\/video\/(\d{6,})/);
      const modal = String(ctx.href || "").match(/[?&]modal_id=(\d{6,})/);
      const videoId = path ? path[1] : (modal ? modal[1] : "");
      if (byte && videoId && typeof byte.loadDetailFilm === "function") {
        try {
          const film = await byte.loadDetailFilm(videoId);
          if (film && film.saveVideoUrl) {
            return film;
          }
        } catch {
          /* the public-player fallback still runs */
        }
      }
    }
    return collectCommon(ctx.href);
  }

  /**
   * Streamable, Twitch clips, Loom, and Bluesky publish a file through their own API.
   * @param {string} href
   * @returns {Promise<object | null>}
   */
  async function collectCommon(href) {
    const common = global.MindGraphVideoCommon;
    if (!common || typeof common.collectFromPage !== "function") {
      return null;
    }
    try {
      return await common.collectFromPage(href);
    } catch {
      return null;
    }
  }

  /**
   * Teaching-plan audio prefers the separate soundtrack, then the smallest file.
   * @param {Window | null} page
   * @returns {string}
   */
  function collectLesson(page) {
    const ctx = contextOf(page);
    const kind = hostKind(ctx.host);
    if (kind === "youtube") {
      const youtube = global.MindGraphVideoYouTube;
      const film = youtube ? youtube.collectYouTube(ctx) : null;
      return film ? film.saveAudioUrl || film.saveVideoUrl : "";
    }
    if (kind === "tiktok" || kind === "douyin") {
      const byte = global.MindGraphVideoByte;
      return byte ? byte.collectLessonUrl(ctx, kind) : "";
    }
    if (kind === "vimeo") {
      const config = readWindow(ctx.win, "playerConfig") || readWindow(ctx.win, "vimeoPlayerConfig");
      const film = pickVimeoList(vimeoFiles(config), true);
      return film ? film.saveVideoUrl : "";
    }
    const saved = collectSave(page);
    return saved ? saved.saveAudioUrl || saved.saveVideoUrl : "";
  }

  /**
   * @param {object | null} response
   * @param {Array<{ name?: string }> | null} entries
   * @returns {object | null}
   */
  function pickYouTubeFilm(response, entries) {
    const youtube = global.MindGraphVideoYouTube;
    return youtube ? youtube.pickYouTubeFilm(response, entries) : null;
  }

  /**
   * @param {unknown} state
   * @param {string} href
   * @returns {object | null}
   */
  function pickByteFilm(state, href) {
    const byte = global.MindGraphVideoByte;
    return byte ? byte.pickByteFilm(state, href) : null;
  }

  /**
   * @param {unknown} state
   * @param {string} href
   * @returns {string}
   */
  function smallestByteFilm(state, href) {
    const byte = global.MindGraphVideoByte;
    return byte ? byte.smallestByteFilm(state, href) : "";
  }

  global.MindGraphVideoPlatforms = {
    collectSave,
    collectSaveAsync,
    collectLesson,
    pickYouTubeFilm,
    pickByteFilm,
    smallestByteFilm,
    pickVimeoFilm,
    pickDailymotionFilm,
    pickRedditFilm,
    pickMetaFilm,
    stripPlayback: shared.stripPlayback,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

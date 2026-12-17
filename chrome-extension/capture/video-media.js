/**
 * Highest-quality video address for the major players.
 * Injected into the page before video-probe.js. The service worker loads it too.
 */
(function (global) {
  "use strict";

  const MAX_URL_LENGTH = 20000;
  const BILI_HEIGHT = {
    16: 360,
    32: 480,
    64: 720,
    74: 720,
    80: 1080,
    112: 1080,
    116: 1080,
    120: 2160,
    125: 2160,
    126: 2160,
    127: 4320,
  };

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
   * @returns {boolean}
   */
  function isMediaUrl(url) {
    const path = url.toLowerCase().split("?")[0];
    if (/\.(mp4|m3u8|m4s|webm|flv|mov|m4a|mp3|aac|wav|ogg|flac)$/.test(path)) {
      return true;
    }
    const lower = url.toLowerCase();
    return path.includes("mpvideo.qpic.cn")
      || path.includes("googlevideo.com/videoplayback")
      || lower.includes("douyinvod.com")
      || lower.includes("bytecdntp.com")
      || lower.includes("mime_type=video_mp4");
  }

  /**
   * @param {string} url
   * @returns {number}
   */
  function resolutionHint(url) {
    const match = String(url || "").toLowerCase().match(/(?:^|[^\d])(4320|2160|1440|1080|720|480|360)(?:p)?/);
    return match ? Number(match[1]) : 0;
  }

  /**
   * @param {string} url
   * @returns {"hls" | "file" | ""}
   */
  function kindForUrl(url) {
    if (!url) {
      return "";
    }
    return url.toLowerCase().split("?")[0].endsWith(".m3u8") ? "hls" : "file";
  }

  /**
   * @param {string} url
   * @param {number} width
   * @param {number} bitrate
   * @returns {number}
   */
  function mediaScore(url, width, bitrate) {
    const hint = width || resolutionHint(url);
    const playable = kindForUrl(url) === "hls" ? 2 : 3;
    return playable * 1e12 + hint * 1e6 + (bitrate || 0);
  }

  /**
   * @param {Array<{ url: string, width: number, bitrate: number }>} found
   * @returns {string}
   */
  function bestUrl(found) {
    const pictures = found.filter((item) => !/\.(m4a|mp3|aac|wav|ogg|flac)(\?|$)/i.test(item.url));
    const pool = pictures.length ? pictures : found;
    let best = "";
    let bestScore = -1;
    pool.forEach((item) => {
      const score = mediaScore(item.url, item.width, item.bitrate);
      if (item.url && score >= bestScore) {
        best = item.url;
        bestScore = score;
      }
    });
    return best;
  }

  /**
   * @param {unknown} value
   * @returns {unknown}
   */
  function asObject(value) {
    if (typeof value === "string") {
      try {
        return JSON.parse(value);
      } catch {
        try {
          return JSON.parse(decodeURIComponent(value));
        } catch {
          return null;
        }
      }
    }
    return value && typeof value === "object" ? value : null;
  }

  /**
   * @param {object} item
   * @returns {string}
   */
  function itemUrl(item) {
    const keys = [
      "baseUrl", "base_url", "masterUrl", "master_url", "playAddr", "play_addr",
      "url", "src", "playurl", "playUrl", "play_url",
    ];
    const found = [];
    /**
     * @param {unknown} value
     */
    function consider(value) {
      const direct = httpMediaUrl(value);
      if (direct) {
        found.push(direct);
        return;
      }
      if (Array.isArray(value)) {
        value.forEach((entry) => {
          const nested = httpMediaUrl(entry)
            || (entry && (httpMediaUrl(entry.url) || httpMediaUrl(entry.src) || httpMediaUrl(entry.playurl)));
          if (nested) {
            found.push(nested);
          }
        });
        return;
      }
      if (value && typeof value === "object") {
        const urlList = value.url_list || value.urlList;
        if (Array.isArray(urlList)) {
          urlList.forEach((entry) => {
            const nested = httpMediaUrl(entry);
            if (nested) {
              found.push(nested);
            }
          });
        }
      }
    }
    keys.forEach((key) => consider(item[key]));
    consider(item.backupUrl || item.backup_url || item.backupUrls || item.backup_urls);
    return found.find((url) => isMediaUrl(url)) || found[0] || "";
  }

  /**
   * @param {unknown} playinfo
   * @returns {{ videoUrl: string, audioUrl: string }}
   */
  function pickDashFilm(playinfo) {
    const parsed = asObject(playinfo);
    const empty = { videoUrl: "", audioUrl: "" };
    if (!parsed) {
      return empty;
    }
    const data = parsed.data && parsed.data.dash ? parsed.data : parsed;
    const dash = data.dash;
    if (!dash || typeof dash !== "object") {
      return empty;
    }
    const videos = Array.isArray(dash.video) ? dash.video : [];
    let videoUrl = "";
    let videoScore = -1;
    videos.forEach((item) => {
      if (!item || typeof item !== "object") {
        return;
      }
      const url = itemUrl(item);
      const codec = String(item.codecs || item.mime_type || item.mimeType || "");
      if (!url || (codec && !/avc1|hvc1|hev1/.test(codec))) {
        return;
      }
      const height = Number(item.height) || BILI_HEIGHT[Number(item.id)] || resolutionHint(url);
      const score = height * 1e9 + (Number(item.bandwidth) || 0);
      if (score >= videoScore) {
        videoUrl = url;
        videoScore = score;
      }
    });
    const audios = Array.isArray(dash.audio) ? dash.audio : [];
    let audioUrl = "";
    let audioBandwidth = -1;
    audios.forEach((item) => {
      if (!item || typeof item !== "object") {
        return;
      }
      const url = itemUrl(item);
      const bandwidth = Number(item.bandwidth) || 0;
      if (url && bandwidth >= audioBandwidth) {
        audioUrl = url;
        audioBandwidth = bandwidth;
      }
    });
    return { videoUrl, audioUrl };
  }

  /**
   * @param {unknown} root
   * @param {number} visitLimit
   * @returns {Array<{ url: string, width: number, bitrate: number }>}
   */
  function collectMedia(root, visitLimit) {
    const found = [];
    const stack = [root];
    const seen = new Set();
    const parsedJson = { n: 0 };
    let visits = 0;
    while (stack.length && visits < visitLimit) {
      const node = stack.pop();
      visits += 1;
      if (!node || typeof node !== "object" || seen.has(node)) {
        continue;
      }
      seen.add(node);
      const values = Array.isArray(node) ? node : Object.values(node);
      const limit = Math.min(values.length, 40);
      const width = Number(node.width || node.videoWidth || node.height || 0) || 0;
      const bitrate = Number(node.videoBitrate || node.avgBitrate || node.bandwidth || node.bitrate || node.filesize || 0) || 0;
      const url = itemUrl(node);
      if (url && isMediaUrl(url) && !/avatar|cover|poster|thumb|qrcode|\.(jpg|png|webp|gif)(\?|$)/i.test(url)) {
        found.push({ url, width: width || resolutionHint(url), bitrate });
      }
      for (let index = 0; index < limit; index += 1) {
        const value = values[index];
        if (value && typeof value === "object") {
          stack.push(value);
        } else if (typeof value === "string" && parsedJson.n < 8 && value.length > 1 && value.length < 400000) {
          const head = value[0];
          if ((head === "{" || head === "[") && /m3u8|\.mp4|\.m4s|playurl/i.test(value)) {
            try {
              const parsed = JSON.parse(value);
              parsedJson.n += 1;
              if (parsed && typeof parsed === "object") {
                stack.push(parsed);
              }
            } catch {
              /* player config was not JSON */
            }
          }
        }
      }
    }
    return found;
  }

  /**
   * @param {unknown} state
   * @returns {string}
   */
  function pickNoteFilm(state) {
    const parsed = asObject(state);
    if (!parsed || !parsed.note || typeof parsed.note !== "object") {
      return "";
    }
    return bestUrl(collectMedia(parsed.note.noteDetailMap || parsed.note, 4000));
  }

  /**
   * @param {unknown} root
   * @returns {string}
   */
  function pickStateFilm(root) {
    return bestUrl(collectMedia(root, 5000));
  }

  /**
   * @returns {string}
   */
  function pickDomFilm() {
    if (typeof document === "undefined" || !document.querySelectorAll) {
      return "";
    }
    const found = [];
    const attrs = ["currentSrc", "src", "data-src", "data-mp4", "data-url", "data-video-url"];
    document.querySelectorAll("video, video source").forEach((node) => {
      attrs.forEach((attr) => {
        const raw = attr === "currentSrc" || attr === "src" ? node[attr] : node.getAttribute(attr);
        const url = httpMediaUrl(raw || "");
        if (url && isMediaUrl(url)) {
          found.push({ url, width: resolutionHint(url), bitrate: 0 });
        }
      });
    });
    return bestUrl(found);
  }

  /**
   * @param {Window | null} page
   * @returns {string}
   */
  function pickWatchedFilm(page) {
    const doc = page && page.document
      ? page.document
      : (typeof document !== "undefined" ? document : null);
    const root = doc && doc.documentElement;
    const raw = root && root.dataset ? root.dataset.mgWatched || "" : "";
    let list = [];
    try {
      list = JSON.parse(raw);
    } catch {
      list = [];
    }
    if (!Array.isArray(list)) {
      return "";
    }
    for (let index = list.length - 1; index >= 0; index -= 1) {
      const url = httpMediaUrl(String(list[index] || "").replace(/\/playwm\//g, "/play/"));
      if (url && isMediaUrl(url)) {
        return url;
      }
    }
    return "";
  }

  function pickPerformanceFilm() {
    if (typeof performance === "undefined" || !performance.getEntriesByType) {
      return "";
    }
    const found = [];
    performance.getEntriesByType("resource").forEach((entry) => {
      const url = httpMediaUrl(entry && entry.name);
      if (!url || !isMediaUrl(url) || url.includes("&range=")) {
        return;
      }
      const size = Number(entry.decodedBodySize || entry.transferSize || 0) || 0;
      found.push({ url, width: resolutionHint(url), bitrate: size });
    });
    const playlists = found.filter((item) => kindForUrl(item.url) === "hls");
    const files = found.filter((item) => kindForUrl(item.url) !== "hls" && !item.url.toLowerCase().includes(".m4s"));
    return bestUrl(playlists.length ? playlists : files);
  }

  /**
   * @param {string} id
   * @returns {unknown}
   */
  function readJsonScript(id) {
    if (typeof document === "undefined" || !document.getElementById) {
      return null;
    }
    const node = document.getElementById(id);
    return node ? asObject(node.textContent || "") : null;
  }

  /**
   * @param {Window | null} page
   * @param {string[]} keys
   * @returns {string}
   */
  function pickWindowKeys(page, keys) {
    const roots = [];
    keys.forEach((key) => {
      if (page) {
        try {
          roots.push(page[key]);
        } catch {
          /* page getter threw */
        }
      }
      const scripted = readJsonScript(key);
      if (scripted) {
        roots.push(scripted);
      }
    });
    return pickStateFilm(roots);
  }

  /**
   * @param {Array<{ url: string, width: number, bitrate: number }>} found
   * @returns {string}
   */
  function smallestUrl(found) {
    let best = "";
    let bestScore = Number.POSITIVE_INFINITY;
    found.forEach((item) => {
      if (!item.url) {
        return;
      }
      const hint = item.width || resolutionHint(item.url);
      const score = hint ? hint * 1e9 + (item.bitrate || 0) : 1e15 + (item.bitrate || 0);
      if (score < bestScore) {
        best = item.url;
        bestScore = score;
      }
    });
    return best;
  }

  /**
   * @param {string} url
   * @returns {boolean}
   */
  function isAudioFile(url) {
    return /\.(m4a|mp3|aac|wav|ogg|flac)(\?|$)/i.test(url);
  }

  /**
   * Speech uses a direct audio file when the page has one.
   * Otherwise the smallest film is enough, because the picture is discarded.
   * @param {string} host
   * @param {unknown} root
   * @returns {string}
   */
  function lessonFromHost(host, root) {
    const name = String(host || "");
    if (name.includes("bilibili.com")) {
      const dash = pickDashFilm(root);
      return dash.audioUrl || dash.videoUrl || "";
    }
    if (name.includes("xiaohongshu.com") || name.includes("xhslink.com")) {
      const parsed = asObject(root);
      const note = parsed && parsed.note && typeof parsed.note === "object" ? parsed.note.noteDetailMap || parsed.note : null;
      return smallestUrl(collectMedia(note, 4000));
    }
    const found = collectMedia(root, 5000);
    const audio = found.filter((item) => isAudioFile(item.url));
    if (audio.length) {
      return smallestUrl(audio);
    }
    const playlists = found.filter((item) => kindForUrl(item.url) === "hls");
    if (playlists.length) {
      return playlists[0].url;
    }
    return smallestUrl(found);
  }

  /**
   * @param {Window | null} page
   * @param {string} method
   * @returns {object | string | null}
   */
  function fromPlatforms(page, method) {
    const platforms = global.MindGraphVideoPlatforms;
    if (!platforms || typeof platforms[method] !== "function") {
      return null;
    }
    try {
      return platforms[method](page);
    } catch {
      return null;
    }
  }

  /**
   * @param {Window | null} page
   * @returns {string}
   */
  function pageHost(page) {
    try {
      if (page && page.location && page.location.hostname) {
        return String(page.location.hostname);
      }
    } catch {
      /* location getter threw */
    }
    try {
      return typeof location !== "undefined" && location.hostname ? String(location.hostname) : "";
    } catch {
      return "";
    }
  }

  /**
   * Globals each player actually publishes. A missing name means the soundtrack
   * is on the page and the reader never sees it.
   * @param {string} host
   * @returns {string[]}
   */
  function stateKeys(host) {
    const name = String(host || "");
    if (name.includes("weixin.qq.com")) {
      return ["cgiDataNew", "cgiData", "videoPageInfos", "__QMTPL_SSR_DATA__"];
    }
    if (name.includes("v.qq.com")) {
      return ["__VINFO_DATA__", "VIDEO_INFO", "COVER_INFO", "__PINIA__"];
    }
    if (name.includes("youku.com")) {
      return ["__INITIAL_DATA__"];
    }
    if (name.includes("iqiyi.com")) {
      return ["QiyiPlayerProphetData", "__PAGE_DATA__", "playbackPageStageStatus"];
    }
    if (name.includes("douyin.com") || name.includes("iesdouyin.com")) {
      return ["RENDER_DATA", "_ROUTER_DATA"];
    }
    if (name.includes("weibo.com")) {
      return ["$render_data"];
    }
    if (name.includes("acfun.cn")) {
      return ["videoInfo", "videoResource", "pageInfo"];
    }
    if (name.includes("haokan.baidu.com")) {
      return ["__PRELOADED_STATE__"];
    }
    if (name.includes("mgtv.com")) {
      return ["VIDEOINFO", "__NUXT__", "__INITIAL_STATE__"];
    }
    if (name.includes("kuaishou.com")) {
      return ["__APOLLO_STATE__", "__INITIAL_STATE__", "INIT_STATE"];
    }
    if (name.includes("ixigua.com")) {
      return ["RENDER_DATA", "__INITIAL_STATE__", "__PRELOADED_STATE__"];
    }
    return ["__INITIAL_STATE__", "__PRELOADED_STATE__", "INIT_STATE"];
  }

  function collectLessonTarget(page) {
    const host = pageHost(page);
    const win = page || (typeof window === "undefined" ? null : window);
    if (!win) {
      return "";
    }
    const platformLesson = fromPlatforms(win, "collectLesson");
    if (platformLesson) {
      return platformLesson;
    }
    if (host.includes("bilibili.com")) {
      let fromInfo = "";
      try {
        fromInfo = lessonFromHost(host, win.__playinfo__);
      } catch {
        fromInfo = "";
      }
      if (fromInfo) {
        return fromInfo;
      }
      const bili = global.MindGraphVideoBilibili;
      const played = bili && typeof bili.playedDash === "function" ? bili.playedDash(win) : null;
      return (played && played.audioUrl) || pickDomFilm();
    }
    if (host.includes("xiaohongshu.com") || host.includes("xhslink.com")) {
      try {
        return lessonFromHost(host, win.__INITIAL_STATE__);
      } catch {
        return "";
      }
    }
    const keys = stateKeys(host);
    const roots = [];
    keys.forEach((key) => {
      try {
        roots.push(win[key]);
      } catch {
        /* page getter threw */
      }
      const scripted = readJsonScript(key);
      if (scripted) {
        roots.push(scripted);
      }
    });
    const fromState = lessonFromHost(host, roots);
    return fromState || pickDomFilm();
  }

  function collectSaveTarget(page) {
    const empty = { saveKind: "", saveVideoUrl: "", saveAudioUrl: "" };
    const host = pageHost(page);
    const win = page || (typeof window === "undefined" ? null : window);
    const platformSave = fromPlatforms(win, "collectSave");
    if (platformSave && platformSave.saveVideoUrl) {
      return platformSave;
    }
    if (host.includes("bilibili.com") && win) {
      let playinfo = null;
      try {
        playinfo = win.__playinfo__;
      } catch {
        playinfo = null;
      }
      const dash = pickDashFilm(playinfo);
      if (dash.videoUrl || dash.audioUrl) {
        return {
          saveKind: dash.audioUrl && dash.videoUrl ? "dash" : "file",
          saveVideoUrl: dash.videoUrl || dash.audioUrl,
          saveAudioUrl: dash.audioUrl && dash.audioUrl !== dash.videoUrl ? dash.audioUrl : "",
        };
      }
      const bili = global.MindGraphVideoBilibili;
      const played = bili && typeof bili.playedDash === "function" ? bili.playedDash(win) : null;
      if (played && (played.videoUrl || played.audioUrl)) {
        const videoUrl = played.videoUrl || played.audioUrl;
        const audioUrl = played.audioUrl && played.audioUrl !== videoUrl ? played.audioUrl : "";
        return {
          saveKind: audioUrl ? "dash" : "file",
          saveVideoUrl: videoUrl,
          saveAudioUrl: audioUrl,
        };
      }
      return empty;
    }
    let url = "";
    if (host.includes("xiaohongshu.com") || host.includes("xhslink.com")) {
      try {
        url = pickNoteFilm(win && win.__INITIAL_STATE__);
      } catch {
        url = "";
      }
    }
    if (!url) {
      url = pickWindowKeys(win, stateKeys(host));
    }
    if (!url) {
      const dom = pickDomFilm();
      const sniffed = pickPerformanceFilm();
      const watched = pickWatchedFilm(win);
      const picked = bestUrl([
        { url: dom, width: resolutionHint(dom), bitrate: 0 },
        { url: sniffed, width: resolutionHint(sniffed), bitrate: kindForUrl(sniffed) === "hls" ? 1e7 : 0 },
        { url: watched, width: resolutionHint(watched), bitrate: 0 },
      ]);
      url = picked;
    }
    if (!url) {
      return empty;
    }
    return { saveKind: kindForUrl(url), saveVideoUrl: url, saveAudioUrl: "" };
  }

  const api = {
    pickDashFilm,
    pickNoteFilm,
    pickStateFilm,
    pickDomFilm,
    resolutionHint,
    lessonFromHost,
    collectLessonTarget,
    collectSaveTarget,
  };
  const inExtension = typeof chrome !== "undefined" && chrome.runtime;
  global.MindGraphVideoMedia = api;
  if (!inExtension) {
    global.__mgVideoMedia = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : self);

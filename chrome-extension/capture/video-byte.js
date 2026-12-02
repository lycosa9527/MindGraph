/**
 * TikTok and Douyin film address from the page's own player state.
 * H.264 wins over HEVC. The open video wins over recommended clips.
 */
(function (global) {
  "use strict";

  const shared = global.MindGraphVideoPlatformUrl;
  const asObject = shared.asObject;
  const readWindow = shared.readWindow;
  const readScript = shared.readScript;
  const isImage = shared.isImage;
  const isPlaylist = shared.isPlaylist;
  const firstHttp = shared.firstHttp;
  const fileTarget = shared.fileTarget;

  /**
   * @param {object} item
   * @returns {number}
   */
  function codecRank(item) {
    const text = String(item.CodecType || item.codecType || item.codec_type || "");
    const flag = item.isH265 !== undefined ? item.isH265 : item.is_h265;
    if (/h265|hevc|bytevc1/i.test(text) || flag === 1 || flag === "1") {
      return 0;
    }
    if (/h264|avc/i.test(text) || flag === 0 || flag === "0") {
      return 2;
    }
    return 1;
  }

  /**
   * Douyin share pages publish a watermarked playwm address. The same path
   * without "wm" is the file the player uses.
   * @param {string} url
   * @returns {string}
   */
  function cleanByteUrl(url) {
    return String(url || "").replace(/\/playwm\//g, "/play/");
  }

  /**
   * @param {object} item
   * @param {Array<object>} found
   */
  function scoreByteItem(item, found) {
    if (!item || typeof item !== "object") {
      return;
    }
    const box = item.PlayAddr || item.playAddr || item.play_addr;
    const url = cleanByteUrl(firstHttp(box) || firstHttp(item.playApi || item.play_api));
    if (!url || isImage(url)) {
      return;
    }
    const height = Number(item.Height || item.height || (box && (box.Height || box.height)) || 0) || 0;
    const width = Number(item.Width || item.width || (box && (box.Width || box.width)) || 0) || 0;
    found.push({
      url,
      size: Math.max(height, width),
      bitrate: Number(item.Bitrate || item.bitRate || item.bitrate || 0) || 0,
      codecRank: codecRank(item),
    });
  }

  /**
   * @param {object | null} video
   * @returns {Array<object>}
   */
  function byteCandidates(video) {
    const found = [];
    if (!video || typeof video !== "object") {
      return found;
    }
    const lists = [
      video.bitrateInfo,
      video.bitRateInfo,
      video.bit_rate,
      video.bitRateList,
      video.bit_rate_list,
    ];
    lists.forEach((list) => {
      if (!Array.isArray(list)) {
        return;
      }
      list.forEach((item) => scoreByteItem(item, found));
    });
    const addresses = [
      ["play_addr_h264", 3],
      ["playAddrH264", 3],
      ["download_addr", 2],
      ["play_addr_lowbr", 2],
      ["playAddr", 1],
      ["PlayAddr", 1],
      ["play_addr", 1],
    ];
    addresses.forEach((pair) => {
      const url = cleanByteUrl(firstHttp(video[pair[0]]));
      if (!url || isImage(url)) {
        return;
      }
      found.push({
        url,
        size: Number(video.height || video.width) || 0,
        bitrate: 0,
        codecRank: pair[1],
      });
    });
    return found;
  }

  /**
   * @param {Array<object>} found
   * @returns {string}
   */
  function bestByte(found) {
    let best = "";
    let score = -1;
    found.forEach((item) => {
      const container = isPlaylist(item.url) ? 0 : 1;
      const value = container * 1e16 + item.codecRank * 1e15 + item.size * 1e9 + item.bitrate;
      if (value >= score) {
        best = item.url;
        score = value;
      }
    });
    return best;
  }

  /**
   * @param {Array<object>} found
   * @returns {string}
   */
  function smallestByte(found) {
    const h264 = found.filter((item) => item.codecRank >= 2 && !isPlaylist(item.url));
    const files = found.filter((item) => !isPlaylist(item.url));
    const pool = h264.length ? h264 : files;
    let best = "";
    let score = Number.POSITIVE_INFINITY;
    pool.forEach((item) => {
      const value = (item.size || 1e6) * 1e9 + (item.bitrate || 0);
      if (value < score) {
        best = item.url;
        score = value;
      }
    });
    return best;
  }

  /**
   * @param {object | null} node
   * @returns {object | null}
   */
  function childVideo(node) {
    if (!node || typeof node !== "object") {
      return null;
    }
    const video = node.video && typeof node.video === "object" ? node.video : null;
    if (
      video
      && (
        video.bitRateList
        || video.bitrateInfo
        || video.bit_rate
        || video.playAddr
        || video.PlayAddr
        || video.play_addr
        || video.play_addr_h264
        || video.downloadAddr
        || video.download_addr
      )
    ) {
      return video;
    }
    return null;
  }

  /**
   * @param {unknown} state
   * @returns {object | null}
   */
  function tiktokCurrent(state) {
    const parsed = asObject(state);
    if (!parsed) {
      return null;
    }
    if (parsed.bitrateInfo || parsed.bitRateList || parsed.playAddr || parsed.PlayAddr) {
      return parsed;
    }
    const scope = parsed.__DEFAULT_SCOPE__ || parsed;
    const detail = scope["webapp.video-detail"] || scope["webapp.reflow.video.detail"];
    const item = detail && detail.itemInfo && detail.itemInfo.itemStruct;
    const video = childVideo(item);
    if (video) {
      return video;
    }
    const module = parsed.ItemModule;
    const current = parsed.VideoPage && (parsed.VideoPage.videoId || parsed.VideoPage.vid);
    if (module && current && module[current]) {
      return childVideo(module[current]);
    }
    return null;
  }

  /**
   * @param {unknown} node
   * @param {string[]} names
   * @returns {unknown}
   */
  function dig(node, names) {
    let current = node;
    for (let index = 0; index < names.length; index += 1) {
      if (!current || typeof current !== "object") {
        return null;
      }
      current = current[names[index]];
    }
    return current;
  }

  /**
   * @param {unknown} state
   * @returns {object | null}
   */
  function douyinCurrent(state) {
    const parsed = asObject(state);
    if (!parsed) {
      return null;
    }
    if (parsed.bitRateList || parsed.bitrateInfo || parsed.playAddr) {
      return parsed;
    }
    const named = [
      dig(parsed, ["aweme", "detail", "video"]),
      dig(parsed, ["awemeDetail", "video"]),
      dig(parsed, ["aweme_detail", "video"]),
      dig(parsed, ["videoDetail", "video"]),
    ];
    for (let index = 0; index < named.length; index += 1) {
      if (named[index] && typeof named[index] === "object") {
        return named[index];
      }
    }
    const values = Array.isArray(parsed) ? parsed : Object.values(parsed);
    const limit = Math.min(values.length, 30);
    for (let index = 0; index < limit; index += 1) {
      const value = values[index];
      const nested = dig(value, ["aweme", "detail", "video"]) || dig(value, ["awemeDetail", "video"]) || childVideo(value);
      if (nested) {
        return nested;
      }
    }
    return null;
  }

  /**
   * @param {string} href
   * @returns {string}
   */
  function pageVideoId(href) {
    const text = String(href || "");
    const path = text.match(/\/video\/(\d+)/);
    if (path) {
      return path[1];
    }
    const modal = text.match(/[?&]modal_id=(\d+)/);
    return modal ? modal[1] : "";
  }

  /**
   * @param {object} node
   * @returns {string}
   */
  function idOf(node) {
    const raw = node.id || node.awemeId || node.aweme_id || node.videoId || node.video_id || "";
    return raw ? String(raw) : "";
  }

  /**
   * @param {unknown} root
   * @param {string} videoId
   * @returns {object | null}
   */
  function findById(root, videoId) {
    const parsed = asObject(root);
    if (!parsed || !videoId) {
      return null;
    }
    const stack = [parsed];
    const seen = new Set();
    let visits = 0;
    while (stack.length && visits < 6000) {
      const node = stack.pop();
      visits += 1;
      if (!node || typeof node !== "object" || seen.has(node)) {
        continue;
      }
      seen.add(node);
      if (idOf(node) === videoId) {
        const video = childVideo(node);
        if (video) {
          return video;
        }
        if (node.bitRateList || node.bitrateInfo || node.playAddr || node.play_addr || node.play_addr_h264) {
          return node;
        }
      }
      const values = Array.isArray(node) ? node : Object.values(node);
      const limit = Math.min(values.length, 40);
      for (let index = 0; index < limit; index += 1) {
        if (values[index] && typeof values[index] === "object") {
          stack.push(values[index]);
        }
      }
    }
    return null;
  }

  /**
   * @param {unknown[]} states
   * @param {string} href
   * @returns {object | null}
   */
  function byteVideo(states, href) {
    for (let index = 0; index < states.length; index += 1) {
      const current = tiktokCurrent(states[index]) || douyinCurrent(states[index]);
      if (current) {
        return current;
      }
    }
    const videoId = pageVideoId(href);
    if (!videoId) {
      return null;
    }
    for (let index = 0; index < states.length; index += 1) {
      const matched = findById(states[index], videoId);
      if (matched) {
        return matched;
      }
    }
    return null;
  }

  /**
   * @param {object} ctx
   * @param {string} kind
   * @returns {unknown[]}
   */
  function byteStates(ctx, kind) {
    const keys = kind === "tiktok"
      ? ["__UNIVERSAL_DATA_FOR_REHYDRATION__", "SIGI_STATE"]
      : ["RENDER_DATA", "_ROUTER_DATA"];
    const states = [];
    keys.forEach((key) => {
      states.push(readWindow(ctx.win, key));
      states.push(readScript(ctx.doc, key));
    });
    return states;
  }

  /**
   * @param {unknown} state
   * @param {string} href
   * @returns {object | null}
   */
  function pickByteFilm(state, href) {
    const video = byteVideo([state], href || "");
    return fileTarget(bestByte(byteCandidates(video)));
  }

  /**
   * @param {unknown} state
   * @param {string} href
   * @returns {string}
   */
  function smallestByteFilm(state, href) {
    const video = byteVideo([state], href || "");
    return smallestByte(byteCandidates(video));
  }

  /**
   * Files remembered by the page hook in capture/video-watch.js.
   * @param {Document | null} doc
   * @returns {string}
   */
  function watchedFilm(doc) {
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
    let best = "";
    let score = 0;
    let seen = -1;
    list.forEach((item, index) => {
      const url = cleanByteUrl(firstHttp(item));
      if (!url || isImage(url)) {
        return;
      }
      const lower = url.toLowerCase();
      let host = "";
      try {
        host = new URL(url).hostname.toLowerCase();
      } catch {
        host = "";
      }
      let rank = 0;
      if (host.startsWith("mon.") || host.startsWith("log.")) {
        rank = 0;
      } else if (lower.includes("douyinvod.com") || lower.includes("bytecdntp.com")) {
        rank = 4;
      } else if (/\.mp4(?:$|\?)/.test(lower) || lower.includes("mime_type=video_mp4")) {
        rank = 3;
      } else if (lower.includes("/aweme/v1/play/")) {
        rank = 2;
      }
      if (rank > score || (rank === score && rank > 0 && index >= seen)) {
        best = url;
        score = rank;
        seen = index;
      }
    });
    return score > 0 ? best : "";
  }

  /**
   * @param {object} ctx
   * @param {string} kind
   * @returns {object | null}
   */
  function collectFilm(ctx, kind) {
    const fromState = bestByte(byteCandidates(byteVideo(byteStates(ctx, kind), ctx.href)));
    return fileTarget(fromState || watchedFilm(ctx.doc));
  }

  /**
   * @param {object} ctx
   * @param {string} kind
   * @returns {string}
   */
  function collectLessonUrl(ctx, kind) {
    const found = byteCandidates(byteVideo(byteStates(ctx, kind), ctx.href));
    return smallestByte(found) || watchedFilm(ctx.doc);
  }

  /**
   * @param {string} text
   * @param {string} videoId
   * @returns {object | null}
   */
  function filmFromDetailText(text, videoId) {
    const href = `https://www.douyin.com/video/${videoId}`;
    const parsed = asObject(text);
    if (parsed) {
      return fileTarget(bestByte(byteCandidates(byteVideo([parsed], href))));
    }
    const flat = String(text || "").replace(/\\u002F/g, "/").replace(/\\\//g, "/");
    const matches = flat.match(/https:\/\/[^"'\\\s<>]+/g) || [];
    for (let index = 0; index < matches.length && index < 80; index += 1) {
      const url = cleanByteUrl(matches[index]);
      if (/douyinvod\.com|bytecdntp\.com|\/aweme\/v1\/play\//.test(url) && !isImage(url)) {
        return fileTarget(url);
      }
    }
    return null;
  }

  /**
   * Page-context detail call. copyvideo uses this when the shell has no play address.
   * The browser sends the viewer's Douyin cookies. No third-party parser.
   * @param {string} videoId
   * @returns {Promise<object | null>}
   */
  async function loadDetailFilm(videoId) {
    const id = String(videoId || "");
    if (!/^\d{6,}$/.test(id) || typeof fetch !== "function") {
      return null;
    }
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 8000) : 0;
    const signal = controller ? controller.signal : undefined;
    const detail = "https://www.douyin.com/aweme/v1/web/aweme/detail/?device_platform=webapp&aid=6383"
      + "&channel=channel_pc_web&aweme_id=" + encodeURIComponent(id)
      + "&pc_client_type=1&version_code=190500&version_name=19.5.0&cookie_enabled=true"
      + "&browser_language=zh-CN&browser_platform=Win32&browser_name=Chrome&browser_online=true"
      + "&engine_name=Blink&os_name=Windows&os_version=10&platform=PC";
    const share = `https://www.iesdouyin.com/share/video/${encodeURIComponent(id)}/`;
    let film = null;
    try {
      const first = await fetch(detail, { credentials: "include", headers: { Accept: "application/json" }, signal });
      if (first && first.ok) {
        film = filmFromDetailText(await first.text(), id);
      }
    } catch {
      film = null;
    }
    if (!film) {
      try {
        const second = await fetch(share, { credentials: "include", headers: { Accept: "text/html" }, signal });
        if (second && second.ok) {
          film = filmFromDetailText(await second.text(), id);
        }
      } catch {
        film = null;
      }
    }
    if (timer) {
      clearTimeout(timer);
    }
    return film;
  }

  global.MindGraphVideoByte = {
    pickByteFilm,
    smallestByteFilm,
    collectFilm,
    collectLessonUrl,
    loadDetailFilm,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

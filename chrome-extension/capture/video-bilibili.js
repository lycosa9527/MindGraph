/**
 * Bilibili watch pages. The nano player no longer leaves __playinfo__ on the page.
 * A BV id is enough to show the mind-map checkbox. The soundtrack comes from the
 * playurl the player is allowed to call, or from a .m4s it has already requested.
 */
(function (global) {
  "use strict";

  const MIXIN = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
    33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
    61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
    36, 20, 34, 44, 52,
  ];
  const AUDIO_FLOOR = 30200;
  const AUDIO_CEIL = 30300;

  /**
   * @param {number} x
   * @param {number} y
   * @returns {number}
   */
  function add(x, y) {
    const low = (x & 0xffff) + (y & 0xffff);
    return (((x >> 16) + (y >> 16) + (low >> 16)) << 16) | (low & 0xffff);
  }

  /**
   * @param {number} value
   * @param {number} bits
   * @returns {number}
   */
  function rol(value, bits) {
    return (value << bits) | (value >>> (32 - bits));
  }

  /**
   * @param {number} q
   * @param {number} a
   * @param {number} b
   * @param {number} x
   * @param {number} s
   * @param {number} t
   * @returns {number}
   */
  function cmn(q, a, b, x, s, t) {
    return add(rol(add(add(a, q), add(x, t)), s), b);
  }

  /**
   * @param {string} text
   * @returns {Uint8Array}
   */
  function utf8(text) {
    if (typeof TextEncoder === "function") {
      return new TextEncoder().encode(String(text));
    }
    const encoded = unescape(encodeURIComponent(String(text)));
    const out = new Uint8Array(encoded.length);
    for (let index = 0; index < encoded.length; index += 1) {
      out[index] = encoded.charCodeAt(index);
    }
    return out;
  }

  /**
   * @param {string} text
   * @returns {string}
   */
  function md5(text) {
    const bytes = utf8(text);
    const bitLength = bytes.length * 8;
    const withPad = bytes.length + 1;
    const blockBytes = Math.ceil((withPad + 8) / 64) * 64;
    const data = new Uint8Array(blockBytes);
    data.set(bytes);
    data[bytes.length] = 0x80;
    data[blockBytes - 8] = bitLength & 0xff;
    data[blockBytes - 7] = (bitLength >>> 8) & 0xff;
    data[blockBytes - 6] = (bitLength >>> 16) & 0xff;
    data[blockBytes - 5] = (bitLength >>> 24) & 0xff;
    const words = new Array(blockBytes / 4);
    for (let index = 0; index < words.length; index += 1) {
      const offset = index * 4;
      words[index] = data[offset] | (data[offset + 1] << 8) | (data[offset + 2] << 16) | (data[offset + 3] << 24);
    }
    let a = 1732584193;
    let b = -271733879;
    let c = -1732584194;
    let d = 271733878;
    for (let index = 0; index < words.length; index += 16) {
      const aa = a;
      const bb = b;
      const cc = c;
      const dd = d;
      a = cmn((b & c) | (~b & d), a, b, words[index], 7, -680876936);
      d = cmn((a & b) | (~a & c), d, a, words[index + 1], 12, -389564586);
      c = cmn((d & a) | (~d & b), c, d, words[index + 2], 17, 606105819);
      b = cmn((c & d) | (~c & a), b, c, words[index + 3], 22, -1044525330);
      a = cmn((b & c) | (~b & d), a, b, words[index + 4], 7, -176418897);
      d = cmn((a & b) | (~a & c), d, a, words[index + 5], 12, 1200080426);
      c = cmn((d & a) | (~d & b), c, d, words[index + 6], 17, -1473231341);
      b = cmn((c & d) | (~c & a), b, c, words[index + 7], 22, -45705983);
      a = cmn((b & c) | (~b & d), a, b, words[index + 8], 7, 1770035416);
      d = cmn((a & b) | (~a & c), d, a, words[index + 9], 12, -1958414417);
      c = cmn((d & a) | (~d & b), c, d, words[index + 10], 17, -42063);
      b = cmn((c & d) | (~c & a), b, c, words[index + 11], 22, -1990404162);
      a = cmn((b & c) | (~b & d), a, b, words[index + 12], 7, 1804603682);
      d = cmn((a & b) | (~a & c), d, a, words[index + 13], 12, -40341101);
      c = cmn((d & a) | (~d & b), c, d, words[index + 14], 17, -1502002290);
      b = cmn((c & d) | (~c & a), b, c, words[index + 15], 22, 1236535329);
      a = cmn((b & d) | (c & ~d), a, b, words[index + 1], 5, -165796510);
      d = cmn((a & c) | (b & ~c), d, a, words[index + 6], 9, -1069501632);
      c = cmn((d & b) | (a & ~b), c, d, words[index + 11], 14, 643717713);
      b = cmn((c & a) | (d & ~a), b, c, words[index], 20, -373897302);
      a = cmn((b & d) | (c & ~d), a, b, words[index + 5], 5, -701558691);
      d = cmn((a & c) | (b & ~c), d, a, words[index + 10], 9, 38016083);
      c = cmn((d & b) | (a & ~b), c, d, words[index + 15], 14, -660478335);
      b = cmn((c & a) | (d & ~a), b, c, words[index + 4], 20, -405537848);
      a = cmn((b & d) | (c & ~d), a, b, words[index + 9], 5, 568446438);
      d = cmn((a & c) | (b & ~c), d, a, words[index + 14], 9, -1019803690);
      c = cmn((d & b) | (a & ~b), c, d, words[index + 3], 14, -187363961);
      b = cmn((c & a) | (d & ~a), b, c, words[index + 8], 20, 1163531501);
      a = cmn((b & d) | (c & ~d), a, b, words[index + 13], 5, -1444681467);
      d = cmn((a & c) | (b & ~c), d, a, words[index + 2], 9, -51403784);
      c = cmn((d & b) | (a & ~b), c, d, words[index + 7], 14, 1735328473);
      b = cmn((c & a) | (d & ~a), b, c, words[index + 12], 20, -1926607734);
      a = cmn(b ^ c ^ d, a, b, words[index + 5], 4, -378558);
      d = cmn(a ^ b ^ c, d, a, words[index + 8], 11, -2022574463);
      c = cmn(d ^ a ^ b, c, d, words[index + 11], 16, 1839030562);
      b = cmn(c ^ d ^ a, b, c, words[index + 14], 23, -35309556);
      a = cmn(b ^ c ^ d, a, b, words[index + 1], 4, -1530992060);
      d = cmn(a ^ b ^ c, d, a, words[index + 4], 11, 1272893353);
      c = cmn(d ^ a ^ b, c, d, words[index + 7], 16, -155497632);
      b = cmn(c ^ d ^ a, b, c, words[index + 10], 23, -1094730640);
      a = cmn(b ^ c ^ d, a, b, words[index + 13], 4, 681279174);
      d = cmn(a ^ b ^ c, d, a, words[index], 11, -358537222);
      c = cmn(d ^ a ^ b, c, d, words[index + 3], 16, -722521979);
      b = cmn(c ^ d ^ a, b, c, words[index + 6], 23, 76029189);
      a = cmn(b ^ c ^ d, a, b, words[index + 9], 4, -640364487);
      d = cmn(a ^ b ^ c, d, a, words[index + 12], 11, -421815835);
      c = cmn(d ^ a ^ b, c, d, words[index + 15], 16, 530742520);
      b = cmn(c ^ d ^ a, b, c, words[index + 2], 23, -995338651);
      a = cmn(c ^ (b | ~d), a, b, words[index], 6, -198630844);
      d = cmn(b ^ (a | ~c), d, a, words[index + 7], 10, 1126891415);
      c = cmn(a ^ (d | ~b), c, d, words[index + 14], 15, -1416354905);
      b = cmn(d ^ (c | ~a), b, c, words[index + 5], 21, -57434055);
      a = cmn(c ^ (b | ~d), a, b, words[index + 12], 6, 1700485571);
      d = cmn(b ^ (a | ~c), d, a, words[index + 3], 10, -1894986606);
      c = cmn(a ^ (d | ~b), c, d, words[index + 10], 15, -1051523);
      b = cmn(d ^ (c | ~a), b, c, words[index + 1], 21, -2054922799);
      a = cmn(c ^ (b | ~d), a, b, words[index + 8], 6, 1873313359);
      d = cmn(b ^ (a | ~c), d, a, words[index + 15], 10, -30611744);
      c = cmn(a ^ (d | ~b), c, d, words[index + 6], 15, -1560198380);
      b = cmn(d ^ (c | ~a), b, c, words[index + 13], 21, 1309151649);
      a = cmn(c ^ (b | ~d), a, b, words[index + 4], 6, -145523070);
      d = cmn(b ^ (a | ~c), d, a, words[index + 11], 10, -1120210379);
      c = cmn(a ^ (d | ~b), c, d, words[index + 2], 15, 718787259);
      b = cmn(d ^ (c | ~a), b, c, words[index + 9], 21, -343485551);
      a = add(a, aa);
      b = add(b, bb);
      c = add(c, cc);
      d = add(d, dd);
    }
    /**
     * @param {number} value
     * @returns {string}
     */
    function hex(value) {
      let out = "";
      for (let index = 0; index < 4; index += 1) {
        out += ((value >> (index * 8)) & 0xff).toString(16).padStart(2, "0");
      }
      return out;
    }
    return hex(a) + hex(b) + hex(c) + hex(d);
  }

  /**
   * @param {string} raw
   * @returns {string}
   */
  function mixinKey(raw) {
    let out = "";
    const text = String(raw || "");
    for (let index = 0; index < MIXIN.length; index += 1) {
      out += text.charAt(MIXIN[index]);
    }
    return out.slice(0, 32);
  }

  /**
   * @param {Record<string, string | number>} params
   * @param {string} imgKey
   * @param {string} subKey
   * @param {number} [now]
   * @returns {string}
   */
  function signQuery(params, imgKey, subKey, now) {
    const mixin = mixinKey(String(imgKey || "") + String(subKey || ""));
    const query = { wts: now || Math.round(Date.now() / 1000) };
    Object.keys(params || {}).forEach((key) => {
      query[key] = params[key];
    });
    const joined = Object.keys(query).sort().map((key) => {
      const value = String(query[key]).replace(/[!'()*]/g, "");
      return `${encodeURIComponent(key)}=${encodeURIComponent(value)}`;
    }).join("&");
    return `${joined}&w_rid=${md5(joined + mixin)}`;
  }

  /**
   * @param {string} url
   * @returns {number}
   */
  function dashId(url) {
    const match = String(url || "").split("?")[0].match(/-(\d+)\.m4s$/i);
    return match ? Number(match[1]) : 0;
  }

  function fullTrack(url) {
    return /^https?:\/\//i.test(url) && url.length <= 20000 && !/[?&]range=/i.test(url);
  }

  function playerValue(page, key) {
    try {
      return page?.[key];
    } catch {
      return null;
    }
  }

  /**
   * @param {string[]} urls
   * @param {number | string} [cid]
   * @returns {{ audioUrl: string, videoUrl: string, audioCandidates: string[] }}
   */
  function pickPlayedDash(urls, cid) {
    let audioUrl = "";
    let audioId = -1;
    const audioUrls = [];
    let videoUrl = "";
    let videoId = -1;
    (Array.isArray(urls) ? urls : []).forEach((value) => {
      const url = String(value || "");
      if (!fullTrack(url) || !/\.m4s(\?|$)/i.test(url)) {
        return;
      }
      // Resource timing survives navigation between episodes in the same tab.
      const part = url.split("?")[0].match(/\/(\d+)(?:_[\w]+)?-\d+-\d+\.m4s$/i);
      if (cid && part && part[1] !== String(cid)) {
        return;
      }
      const id = dashId(url);
      if (id >= AUDIO_FLOOR && id < AUDIO_CEIL) {
        audioUrls.push(url);
        if (id >= audioId) {
          audioUrl = url;
          audioId = id;
        }
        return;
      }
      if (id >= videoId) {
        videoUrl = url;
        videoId = id;
      }
    });
    // Without player metadata, only retry mirrors of the same media file.
    const filename = audioUrl.split("?")[0].split("/").pop();
    const mirrors = audioUrls.reverse().filter((url) => url.split("?")[0].endsWith(`/${filename}`));
    return { audioUrl, videoUrl, audioCandidates: [...new Set(mirrors)].slice(0, 6) };
  }

  /**
   * @param {Window | null} page
   * @returns {string[]}
   */
  function resourceUrls(page) {
    const perf = page && page.performance
      ? page.performance
      : (typeof performance !== "undefined" ? performance : null);
    if (!perf || typeof perf.getEntriesByType !== "function") {
      return [];
    }
    const urls = [];
    perf.getEntriesByType("resource").forEach((entry) => {
      if (entry && entry.name) {
        urls.push(String(entry.name));
      }
    });
    return urls;
  }

  /**
   * @param {Window | null} page
   * @returns {{ audioUrl: string, videoUrl: string, audioCandidates: string[] }}
   */
  function playedDash(page) {
    return pickPlayedDash(resourceUrls(page), playerValue(page, "__INITIAL_STATE__")?.cid);
  }

  /**
   * @param {string} host
   * @param {object | null} state
   * @param {string} pathname
   * @returns {boolean}
   */
  function isWatchPage(host, state, pathname) {
    if (!/(^|\.)bilibili\.com$/i.test(String(host || ""))) {
      return false;
    }
    if (state && state.bvid && state.cid) {
      return true;
    }
    return /\/video\/(?:BV[0-9A-Za-z]+|av\d+)/.test(String(pathname || ""));
  }

  /**
   * @param {Window | null} page
   * @returns {boolean}
   */
  function watchFrom(page) {
    const win = page || (typeof window === "undefined" ? null : window);
    if (!win) {
      return false;
    }
    let host = "";
    let pathname = "";
    try {
      host = win.location && win.location.hostname ? String(win.location.hostname) : "";
      pathname = win.location && win.location.pathname ? String(win.location.pathname) : "";
    } catch {
      host = "";
    }
    return isWatchPage(host, playerValue(win, "__INITIAL_STATE__"), pathname);
  }

  /**
   * @param {object | null} state
   * @returns {Promise<object | null>}
   */
  async function requestDash(state) {
    const keys = state && state.defaultWbiKey;
    const img = keys && keys.wbiImgKey;
    const sub = keys && keys.wbiSubKey;
    if (state && state.bvid && state.cid && img && sub) {
      try {
        const query = signQuery({
          bvid: state.bvid,
          cid: state.cid,
          qn: 80,
          fnver: 0,
          fnval: 4048,
          fourk: 1,
        }, img, sub);
        const res = await fetch(`https://api.bilibili.com/x/player/wbi/playurl?${query}`, {
          credentials: "include",
          signal: AbortSignal.timeout(6000),
        });
        if (res && res.ok) {
          const body = await res.json();
          const media = global.MindGraphVideoMedia;
          if (media && body?.code === 0) {
            return media.pickDashFilm(body);
          }
        }
      } catch {
        /* a segment the player already requested is still usable */
      }
    }
    return null;
  }

  /**
   * A played URL may be stale or partial. On export prefer the player's current
   * manifest, preserving its complete audio mirrors and lower bitrate tracks.
   * @param {Window | null} page
   * @param {boolean} [refreshAudio]
   * @returns {Promise<object | null>}
   */
  async function collectFilm(page, refreshAudio = false) {
    const win = page || (typeof window === "undefined" ? null : window);
    if (!win) {
      return null;
    }
    const state = playerValue(win, "__INITIAL_STATE__");
    const current = win.location?.pathname?.match(/\/video\/(BV[0-9A-Za-z]+)/)?.[1];
    if (current && state?.bvid && current !== state.bvid) {
      return null;
    }
    const inline = global.MindGraphVideoMedia?.pickDashFilm(playerValue(win, "__playinfo__"));
    const played = playedDash(win);
    const hasAudio = inline?.audioCandidates.some(fullTrack) || played.audioUrl;
    const fresh = refreshAudio || !hasAudio || !(inline?.videoUrl || played.videoUrl)
      ? await requestDash(state) : null;
    const videoUrl = fresh?.videoUrl || inline?.videoUrl || played.videoUrl;
    const audioCandidates = [...new Set([
      ...(fresh?.audioCandidates || []),
      ...(inline?.audioCandidates || []),
      ...played.audioCandidates,
    ])].filter((url) => fullTrack(url) && url !== videoUrl).slice(0, 6);
    if (!videoUrl && !audioCandidates.length) {
      return null;
    }
    return {
      saveKind: videoUrl ? (audioCandidates.length ? "dash" : "file") : "",
      saveVideoUrl: videoUrl,
      saveAudioUrl: audioCandidates[0] || "",
      audioCandidates,
    };
  }

  global.MindGraphVideoBilibili = {
    md5,
    signQuery,
    pickPlayedDash,
    playedDash,
    isWatchPage,
    watchFrom,
    collectFilm,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

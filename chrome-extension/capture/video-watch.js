/**
 * MAIN-world observer for Douyin, TikTok, and a few social players.
 * Registered at document_start. It records media addresses the page
 * already requested. It does not change the request.
 */
(function (global) {
  "use strict";

  if (!global || global.__mgVideoWatch) {
    return;
  }
  global.__mgVideoWatch = true;

  const KEY = "mgWatched";
  const VIDEO_HOST = /douyinvod\.com|bytecdntp\.com|video\.twimg\.com|v\.redd\.it|mime_type=video_mp4|\/aweme\/v1\/play\//i;

  /**
   * @param {string} url
   * @returns {string}
   */
  function useful(url) {
    const text = String(url || "").replace(/\\u002F/g, "/").replace(/\\\//g, "/").replace(/\/playwm\//g, "/play/");
    if (!/^https?:\/\//.test(text) || text.length > 20000) {
      return "";
    }
    const path = text.split("?")[0];
    if (/\.(jpg|jpeg|png|webp|gif|css|js|woff2?|vtt|srt|m3u8)$/i.test(path)) {
      return "";
    }
    if (/\/media-/i.test(path)) {
      return "";
    }
    let host = "";
    try {
      host = new URL(text).hostname.toLowerCase();
    } catch {
      return "";
    }
    if (host.startsWith("mon.") || host.startsWith("log.")) {
      return "";
    }
    if (VIDEO_HOST.test(text) || /\.mp4(\?|$)/i.test(text)) {
      return text;
    }
    return "";
  }

  /**
   * @param {string} url
   * @returns {boolean}
   */
  function interested(url) {
    try {
      const host = new URL(url, global.location && global.location.href).hostname;
      return /(^|\.)(douyin|iesdouyin|tiktok|twitter|x|instagram|facebook|reddit|streamable|twitch|loom|pinterest)\.com$|(^|\.)bsky\.app$/i.test(host);
    } catch {
      return false;
    }
  }

  /**
   * @param {string} url
   */
  function remember(url) {
    const text = useful(url);
    const root = global.document && global.document.documentElement;
    if (!text || !root) {
      return;
    }
    let list = [];
    try {
      list = JSON.parse(root.dataset[KEY] || "[]");
    } catch {
      list = [];
    }
    if (!Array.isArray(list)) {
      list = [];
    }
    if (list.indexOf(text) !== -1) {
      return;
    }
    list.push(text);
    if (list.length > 16) {
      list = list.slice(list.length - 16);
    }
    root.dataset[KEY] = JSON.stringify(list);
  }

  /**
   * @param {unknown} node
   * @param {number} depth
   * @param {{ left: number }} budget
   */
  function pull(node, depth, budget) {
    if (!node || depth > 7 || budget.left <= 0) {
      return;
    }
    budget.left -= 1;
    if (typeof node === "string") {
      remember(node);
      return;
    }
    if (typeof node !== "object") {
      return;
    }
    const record = /** @type {Record<string, unknown>} */ (node);
    const names = [
      "play_addr_h264",
      "playAddrH264",
      "download_addr",
      "downloadAddr",
      "play_addr",
      "playAddr",
      "PlayAddr",
      "play_addr_lowbr",
    ];
    names.forEach((name) => {
      const box = record[name];
      if (Array.isArray(box)) {
        box.forEach((item) => {
          if (typeof item === "string") {
            remember(item);
          } else if (item && typeof item === "object") {
            remember(typeof item.src === "string" ? item.src : "");
            remember(typeof item.url === "string" ? item.url : "");
          }
        });
        return;
      }
      if (!box || typeof box !== "object") {
        remember(typeof box === "string" ? box : "");
        return;
      }
      const lists = box.UrlList || box.url_list || box.urlList;
      if (Array.isArray(lists)) {
        lists.forEach((item) => remember(typeof item === "string" ? item : ""));
      }
      remember(typeof box.url === "string" ? box.url : "");
      remember(typeof box.src === "string" ? box.src : "");
    });
    const variants = Array.isArray(record.variants)
      ? record.variants
      : (record.video_info && Array.isArray(record.video_info.variants) ? record.video_info.variants : null);
    if (variants) {
      variants.forEach((item) => remember(item && typeof item.url === "string" ? item.url : ""));
    }
    const preferred = ["aweme_detail", "aweme", "video", "data", "itemInfo", "itemStruct", "aweme_list"];
    const keys = Array.isArray(record) ? [] : Object.keys(record);
    const ordered = preferred.filter((key) => keys.indexOf(key) !== -1).concat(keys.filter((key) => preferred.indexOf(key) === -1));
    const values = Array.isArray(record) ? record : ordered.slice(0, 24).map((key) => record[key]);
    const cap = Math.min(values.length, 24);
    for (let index = 0; index < cap; index += 1) {
      if (values[index] && typeof values[index] === "object") {
        pull(values[index], depth + 1, budget);
      }
    }
  }

  /**
   * @param {unknown} data
   */
  function noteJson(data) {
    try {
      pull(data, 0, { left: 800 });
    } catch {
      /* the page request must still finish */
    }
  }

  /**
   * @param {unknown} input
   * @returns {string}
   */
  function requestUrl(input) {
    if (typeof input === "string") {
      return input;
    }
    if (input instanceof URL) {
      return input.href;
    }
    if (input && typeof input.url === "string") {
      return input.url;
    }
    return "";
  }

  const origFetch = global.fetch;
  if (typeof origFetch === "function") {
    global.fetch = function patchedFetch(...args) {
      const pending = Reflect.apply(origFetch, global, args);
      try {
        const reqUrl = requestUrl(args[0]);
        remember(reqUrl);
        if (interested(reqUrl)) {
          Promise.resolve(pending).then((response) => {
            const type = response && response.headers && response.headers.get
              ? String(response.headers.get("content-type") || "")
              : "";
            if (!type.toLowerCase().includes("json") || !response.clone) {
              return;
            }
            response.clone().json().then(noteJson, () => {});
          }, () => {});
        }
      } catch {
        /* observer must not change the call */
      }
      return pending;
    };
  }

  if (global.XMLHttpRequest && global.XMLHttpRequest.prototype) {
    const origOpen = global.XMLHttpRequest.prototype.open;
    const origSend = global.XMLHttpRequest.prototype.send;
    const xhrUrl = new WeakMap();
    global.XMLHttpRequest.prototype.open = function patchedOpen(...args) {
      try {
        const raw = args[1];
        const url = typeof raw === "string" ? raw : (raw instanceof URL ? raw.href : "");
        if (url) {
          xhrUrl.set(this, url);
          remember(url);
        }
      } catch {
        /* observer must not change the call */
      }
      return Reflect.apply(origOpen, this, args);
    };
    global.XMLHttpRequest.prototype.send = function patchedSend(...args) {
      try {
        const url = xhrUrl.get(this) || "";
        if (interested(url)) {
          this.addEventListener("load", () => {
            try {
              const kind = this.responseType;
              if (kind === "json") {
                noteJson(this.response);
              } else if (!kind || kind === "text") {
                const text = this.responseText || "";
                if (text.charAt(0) === "{") {
                  noteJson(JSON.parse(text));
                }
              }
            } catch {
              /* ignore a body that is not JSON */
            }
          });
        }
      } catch {
        /* observer must not change the call */
      }
      return Reflect.apply(origSend, this, args);
    };
  }
})(typeof globalThis !== "undefined" ? globalThis : self);

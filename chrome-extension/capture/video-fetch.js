/**
 * Download a page soundtrack from the service worker.
 * A one-shot Referer rule is added for CDNs that reject an extension origin,
 * then removed. The bytes stay in the caller; this file does not store them.
 */
(function (global) {
  "use strict";

  const AUDIO_REFERER_RULE_ID = 91021;
  const MAX_UPLOAD_BYTES = 128 * 1024 * 1024;
  const MAX_SOURCE_BYTES = 512 * 1024 * 1024;
  const STALL_MS = 25000;

  /**
   * @param {Response} res
   * @returns {number}
   */
  function declaredSize(res) {
    const range = res.headers.get("content-range") || "";
    const match = /\/(\d+)\s*$/.exec(range);
    if (match) {
      return Number(match[1]);
    }
    return Number(res.headers.get("content-length") || "0");
  }

  /**
   * @param {Error} error
   * @param {string} code
   * @returns {Error}
   */
  function withCode(error, code) {
    error.code = code;
    return error;
  }

  /**
   * @param {string} audioUrl
   * @param {boolean} withRange
   * @param {(received: number, total: number, speed: number) => void} [onProgress]
   * @returns {Promise<Blob | null>}
   */
  async function fetchAudio(audioUrl, withRange, onProgress) {
    const controller = new AbortController();
    let timer = 0;
    const arm = () => {
      clearTimeout(timer);
      timer = setTimeout(() => controller.abort(), STALL_MS);
    };
    arm();
    try {
      const init = {
        method: "GET",
        signal: controller.signal,
        cache: "no-store",
      };
      if (withRange) {
        init.headers = { Range: "bytes=0-" };
      }
      // Page CDN, not the MindGraph API. Send the viewer's cookies for this host.
      init.credentials = "include";
      const res = await fetch(audioUrl, init);
      if (!res.ok || !res.body) {
        await res.body?.cancel();
        console.info("[MindGraph] audio download rejected", res.status);
        return null;
      }
      const declared = declaredSize(res);
      if (Number.isFinite(declared) && declared > MAX_SOURCE_BYTES) {
        await res.body.cancel();
        throw withCode(new Error("audio_too_large"), "audio_too_large");
      }
      const type = (res.headers.get("content-type") || "application/octet-stream").split(";")[0].trim();
      const range = /^bytes\s+0-(\d+)\/(\d+)$/i.exec(res.headers.get("content-range") || "");
      if (/^(text\/html|application\/json)$/i.test(type)
          || (res.status === 206 && (!range || Number(range[1]) + 1 !== declared))) {
        await res.body.cancel();
        console.info("[MindGraph] invalid audio response", res.status);
        return null;
      }
      const reader = res.body.getReader();
      const chunks = [];
      let total = 0;
      let notedAt = 0;
      let speed = 0;
      let stamp = Date.now();
      let stampBytes = 0;
      const note = (force) => {
        if (typeof onProgress !== "function") {
          return;
        }
        const now = Date.now();
        if (!force && now - notedAt < 800) {
          return;
        }
        const elapsed = now - stamp;
        if (elapsed > 0 && total > stampBytes) {
          const sample = ((total - stampBytes) * 1000) / elapsed;
          speed = speed > 0 ? Math.round(speed * 0.6 + sample * 0.4) : Math.round(sample);
        }
        stamp = now;
        stampBytes = total;
        notedAt = now;
        onProgress(total, declared, speed);
      };
      while (true) {
        const step = await reader.read();
        arm();
        if (step.done) {
          break;
        }
        total += step.value.byteLength;
        if (total > MAX_SOURCE_BYTES) {
          await reader.cancel();
          throw withCode(new Error("audio_too_large"), "audio_too_large");
        }
        chunks.push(step.value);
        note(false);
      }
      if (!total || (declared > 0 && !res.headers.has("content-encoding") && total !== declared)) {
        console.info("[MindGraph] incomplete audio response", total, declared);
        return null;
      }
      note(true);
      return new Blob(chunks, { type: type || "application/octet-stream" });
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * @param {string} pageUrl
   * @param {string} audioUrl
   * @param {() => Promise<Blob | null>} task
   * @returns {Promise<Blob | null>}
   */
  async function withPageReferer(pageUrl, audioUrl, task) {
    const dnr = chrome.declarativeNetRequest;
    let hostname = "";
    let referer = "";
    try {
      hostname = new URL(audioUrl).hostname;
      const page = new URL(pageUrl);
      if (page.protocol === "https:" || page.protocol === "http:") {
        referer = /(^|\.)bilibili\.com$/i.test(page.hostname) ? `${page.origin}/` : page.href.slice(0, 2000);
      }
    } catch (err) {
      hostname = "";
      referer = "";
    }
    const canRule = Boolean(dnr && hostname && referer && typeof dnr.updateSessionRules === "function");
    if (canRule) {
      try {
        await dnr.updateSessionRules({
          removeRuleIds: [AUDIO_REFERER_RULE_ID],
          addRules: [
            {
              id: AUDIO_REFERER_RULE_ID,
              priority: 1,
              action: {
                type: "modifyHeaders",
                requestHeaders: [{ header: "Referer", operation: "set", value: referer }],
              },
              condition: {
                requestDomains: [hostname],
                resourceTypes: ["xmlhttprequest", "other"],
                tabIds: [-1],
              },
            },
          ],
        });
      } catch (err) {
        console.info("[MindGraph] video referer", err && err.message);
      }
    }
    try {
      return await task();
    } finally {
      if (canRule) {
        try {
          await dnr.updateSessionRules({ removeRuleIds: [AUDIO_REFERER_RULE_ID] });
        } catch (err) {
          console.info("[MindGraph] video referer clear", err && err.message);
        }
      }
    }
  }

  /**
   * @param {string} audioUrl
   * @returns {boolean}
   */
  /**
   * @param {string} url
   * @returns {string}
   */
  function accessTokenFromUrl(url) {
    try {
      return new URL(url).searchParams.get("accessToken") || "";
    } catch {
      return "";
    }
  }

  /**
   * Private lesson segments do not inherit the playlist query string.
   * @param {string} url
   * @param {string} token
   * @returns {string}
   */
  function signLessonUrl(url, token) {
    const auth = String(token || "").trim();
    if (!auth || !url || !String(url).includes("ndr-private")) {
      return url;
    }
    try {
      if (new URL(url).searchParams.get("accessToken")) {
        return url;
      }
    } catch {
      return url;
    }
    const docs = global.MindGraphDocExtract;
    if (docs && typeof docs.appendAccessTokenQuery === "function") {
      return docs.appendAccessTokenQuery(url, auth);
    }
    const sep = url.includes("?") ? "&" : "?";
    return `${url}${sep}accessToken=${encodeURIComponent(auth)}`;
  }

  function isPlaylistUrl(audioUrl) {
    try {
      return new URL(audioUrl).pathname.toLowerCase().endsWith(".m3u8");
    } catch {
      return false;
    }
  }

  /**
   * @param {string} text
   * @returns {string[]}
   */
  function playlistLines(text) {
    return String(text || "")
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
  }

  /**
   * Speech does not need the largest rendition.
   * @param {string} text
   * @param {string} playlistUrl
   * @returns {string}
   */
  function lowestVariantUrl(text, playlistUrl) {
    const lines = playlistLines(text);
    let best = "";
    let bestBandwidth = Number.POSITIVE_INFINITY;
    let pending = false;
    let bandwidth = Number.POSITIVE_INFINITY;
    lines.forEach((line) => {
      if (line.startsWith("#EXT-X-STREAM-INF")) {
        const match = /BANDWIDTH=(\d+)/.exec(line);
        bandwidth = match ? Number(match[1]) : Number.POSITIVE_INFINITY;
        pending = true;
        return;
      }
      if (line.startsWith("#") || !pending) {
        return;
      }
      pending = false;
      if (bandwidth < bestBandwidth) {
        bestBandwidth = bandwidth;
        best = new URL(line, playlistUrl).href;
      }
    });
    return best;
  }

  /**
   * Encrypted playlists cannot be joined in the browser.
   * @param {string} text
   * @param {string} playlistUrl
   * @returns {string[] | null}
   */
  function mediaSegmentUrls(text, playlistUrl) {
    if (text.includes("#EXT-X-KEY") && !/METHOD=NONE/.test(text)) {
      return null;
    }
    const segments = [];
    playlistLines(text).forEach((line) => {
      if (line.startsWith("#")) {
        return;
      }
      segments.push(new URL(line, playlistUrl).href);
    });
    return segments;
  }

  /**
   * @param {string} audioUrl
   * @returns {Promise<Blob | null>}
   */
  async function downloadDirect(audioUrl) {
    const ranged = await fetchAudio(audioUrl, true);
    if (ranged) {
      return ranged;
    }
    return fetchAudio(audioUrl, false);
  }

  /**
   * A master playlist can publish the speech on its own.
   * @param {string} text
   * @param {string} playlistUrl
   * @returns {string}
   */
  function audioRenditionUrl(text, playlistUrl) {
    const lines = playlistLines(text);
    let fallback = "";
    for (let index = 0; index < lines.length; index += 1) {
      const line = lines[index];
      if (!line.startsWith("#EXT-X-MEDIA") || !/TYPE=AUDIO/i.test(line)) {
        continue;
      }
      const uri = /URI="([^"]+)"/.exec(line);
      if (!uri) {
        continue;
      }
      const href = new URL(uri[1], playlistUrl).href;
      if (/DEFAULT=YES/i.test(line)) {
        return href;
      }
      if (!fallback) {
        fallback = href;
      }
    }
    return fallback;
  }
  async function downloadPlaylist(playlistUrl, depth, token) {
    const auth = token || accessTokenFromUrl(playlistUrl);
    const playlist = await downloadDirect(signLessonUrl(playlistUrl, auth));
    if (!playlist) {
      return null;
    }
    const text = await playlist.text();
    if (!text.includes("#EXTM3U")) {
      return null;
    }
    if (depth < 1) {
      const audioOnly = audioRenditionUrl(text, playlistUrl);
      if (audioOnly) {
        return downloadPlaylist(audioOnly, depth + 1, auth);
      }
      const variant = lowestVariantUrl(text, playlistUrl);
      if (variant) {
        return downloadPlaylist(variant, depth + 1, auth);
      }
    }
    const segments = mediaSegmentUrls(text, playlistUrl);
    if (!segments || !segments.length) {
      return null;
    }
    const parts = [];
    let total = 0;
    for (let index = 0; index < segments.length; index += 1) {
      const piece = await downloadDirect(signLessonUrl(segments[index], auth));
      if (!piece) {
        return null;
      }
      total += piece.size;
      if (total > MAX_SOURCE_BYTES) {
        throw withCode(new Error("audio_too_large"), "audio_too_large");
      }
      parts.push(piece);
    }
    return new Blob(parts, { type: "video/mp2t" });
  }

  /**
   * @param {Uint8Array} header
   * @returns {boolean}
   */
  function isPlainAudio(header) {
    if (header.length >= 3 && header[0] === 0x49 && header[1] === 0x44 && header[2] === 0x33) {
      return true;
    }
    if (
      header.length >= 2 &&
      header[0] === 0xff &&
      (header[1] === 0xfb || header[1] === 0xf3 || header[1] === 0xf2 || header[1] === 0xf1 || header[1] === 0xf9)
    ) {
      return true;
    }
    if (
      header.length >= 12 &&
      header[0] === 0x52 &&
      header[1] === 0x49 &&
      header[2] === 0x46 &&
      header[3] === 0x46 &&
      header[8] === 0x57 &&
      header[9] === 0x41 &&
      header[10] === 0x56 &&
      header[11] === 0x45
    ) {
      return true;
    }
    if (header.length >= 4 && header[0] === 0x4f && header[1] === 0x67 && header[2] === 0x67 && header[3] === 0x53) {
      return true;
    }
    if (header.length >= 4 && header[0] === 0x66 && header[1] === 0x4c && header[2] === 0x61 && header[3] === 0x43) {
      return true;
    }
    if (header.length >= 12 && header[4] === 0x66 && header[5] === 0x74 && header[6] === 0x79 && header[7] === 0x70) {
      const brand = String.fromCharCode(header[8], header[9], header[10], header[11]);
      return brand === "M4A " || brand === "M4B ";
    }
    return false;
  }

  /**
   * Copy the speech track out of a downloaded film. The picture is not returned.
   * @param {Blob | null} blob
   * @returns {Promise<Blob | null>}
   */
  async function keepSoundtrack(blob) {
    if (!blob) {
      return null;
    }
    const header = new Uint8Array(await blob.slice(0, 12).arrayBuffer());
    if (isPlainAudio(header)) {
      if (blob.size > MAX_UPLOAD_BYTES) {
        throw withCode(new Error("audio_too_large"), "audio_too_large");
      }
      return blob;
    }
    let isoBytes = new Uint8Array(await blob.arrayBuffer());
    const transport = header[0] === 0x47;
    const iso = header.length >= 8 && header[4] === 0x66 && header[5] === 0x74 && header[6] === 0x79 && header[7] === 0x70;
    if (transport) {
      const docs = global.MindGraphDocExtract;
      if (!docs || typeof docs.transmuxTransportStream !== "function") {
        throw withCode(new Error("audio_unreadable"), "audio_unreadable");
      }
      try {
        const mp4 = docs.transmuxTransportStream([isoBytes]);
        isoBytes = new Uint8Array(await mp4.arrayBuffer());
      } catch {
        throw withCode(new Error("audio_unreadable"), "audio_unreadable");
      }
    } else if (!iso) {
      throw withCode(new Error("audio_unreadable"), "audio_unreadable");
    }
    const merge = global.MindGraphMp4Merge;
    if (!merge || typeof merge.extractAudioTrack !== "function") {
      throw withCode(new Error("audio_unreadable"), "audio_unreadable");
    }
    let audio;
    try {
      audio = await merge.extractAudioTrack(isoBytes);
    } catch {
      throw withCode(new Error("audio_unreadable"), "audio_unreadable");
    }
    if (!audio.byteLength) {
      throw withCode(new Error("audio_unreadable"), "audio_unreadable");
    }
    if (audio.byteLength > MAX_UPLOAD_BYTES) {
      throw withCode(new Error("audio_too_large"), "audio_too_large");
    }
    return new Blob([audio], { type: "audio/mp4" });
  }

  /**
   * Prefer the page Referer. A playlist is joined into one media file.
   * The lesson upload removes the picture before the bytes leave the browser.
   * @param {string} pageUrl
   * @param {string} audioUrl
   * @returns {Promise<Blob | null>}
   */
  async function downloadAudio(pageUrl, audioUrl, onProgress) {
    if (isPlaylistUrl(audioUrl)) {
      return withPageReferer(pageUrl, audioUrl, () => downloadPlaylist(audioUrl, 0));
    }
    const once = (withRange) => withPageReferer(pageUrl, audioUrl, () => fetchAudio(audioUrl, withRange, onProgress));
    try {
      const direct = await once(false);
      if (direct) {
        return direct;
      }
    } catch (err) {
      if (!err || err.code === "audio_too_large" || err.name !== "AbortError") {
        throw err;
      }
    }
    return once(true);
  }

  global.MindGraphVideoFetch = {
    downloadAudio,
    keepSoundtrack,
    lowestVariantUrl,
    audioRenditionUrl,
    mediaSegmentUrls,
    signLessonUrl,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

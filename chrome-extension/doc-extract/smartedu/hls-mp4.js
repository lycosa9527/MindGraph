/**
 * Classroom HLS → MP4. The film is already H.264/AAC, so this remuxes
 * the transport stream into an MP4 container. It does not re-encode.
 */
(function (global) {
  "use strict";

  const MindGraphDocExtract = global.MindGraphDocExtract || {};
  const MAX_VIDEO_BYTES = 512 * 1024 * 1024;
  const REFERER_RULE_ID = 91022;
  const PAGE_REFERER = "https://basic.smartedu.cn/";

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
   * The saved file uses the highest bandwidth rendition.
   * @param {string} text
   * @param {string} playlistUrl
   * @returns {string}
   */
  function highestVariantUrl(text, playlistUrl) {
    const lines = playlistLines(text);
    let best = "";
    let bestBandwidth = -1;
    let pending = false;
    let bandwidth = 0;
    lines.forEach((line) => {
      if (line.startsWith("#EXT-X-STREAM-INF")) {
        const match = /BANDWIDTH=(\d+)/.exec(line);
        bandwidth = match ? Number(match[1]) : 0;
        pending = true;
        return;
      }
      if (line.startsWith("#") || !pending) {
        return;
      }
      pending = false;
      if (bandwidth >= bestBandwidth) {
        bestBandwidth = bandwidth;
        best = new URL(line, playlistUrl).href;
      }
    });
    return best;
  }

  /**
   * @param {string} text
   * @param {string} playlistUrl
   * @returns {{ kind: string, mapUrl: string, segments: string[] }}
   */
  function readMediaPlaylist(text, playlistUrl) {
    const empty = { kind: "invalid", mapUrl: "", segments: [] };
    if (!String(text || "").includes("#EXTM3U")) {
      return empty;
    }
    if (text.includes("#EXT-X-STREAM-INF")) {
      return { kind: "master", mapUrl: "", segments: [] };
    }
    if (text.includes("#EXT-X-KEY") && !/METHOD=NONE/.test(text)) {
      return { kind: "encrypted", mapUrl: "", segments: [] };
    }
    const mapMatch = /#EXT-X-MAP:[^\n]*URI="([^"]+)"/.exec(text);
    const mapUrl = mapMatch ? new URL(mapMatch[1], playlistUrl).href : "";
    const segments = [];
    playlistLines(text).forEach((line) => {
      if (line.startsWith("#")) {
        return;
      }
      segments.push(new URL(line, playlistUrl).href);
    });
    if (!segments.length) {
      return empty;
    }
    return { kind: mapUrl ? "fmp4" : "ts", mapUrl, segments };
  }

  /**
   * @param {Uint8Array[]} chunks
   * @returns {Blob}
   */
  function transmuxTransportStream(chunks) {
    const muxjs = global.muxjs;
    if (!muxjs || !muxjs.mp4 || typeof muxjs.mp4.Transmuxer !== "function") {
      throw new Error("SMARTEDU_VIDEO_UNREADABLE");
    }
    const transmuxer = new muxjs.mp4.Transmuxer();
    const parts = [];
    let sawMedia = false;
    transmuxer.on("data", (segment) => {
      if (segment && segment.initSegment && segment.initSegment.byteLength) {
        parts.push(segment.initSegment);
      }
      if (segment && segment.data && segment.data.byteLength) {
        parts.push(segment.data);
        sawMedia = true;
      }
    });
    try {
      chunks.forEach((chunk) => {
        transmuxer.push(chunk);
      });
      transmuxer.flush();
    } catch (err) {
      console.info("[MindGraph] smartedu mp4", err && err.message);
      throw new Error("SMARTEDU_VIDEO_UNREADABLE");
    }
    if (!sawMedia) {
      throw new Error("SMARTEDU_VIDEO_UNREADABLE");
    }
    return new Blob(parts, { type: "video/mp4" });
  }

  /**
   * @param {string} url
   * @returns {string}
   */
  function hostOf(url) {
    try {
      return new URL(url).hostname;
    } catch {
      return "";
    }
  }

  /**
   * @param {string[]} hosts
   * @param {() => Promise<unknown>} task
   * @returns {Promise<unknown>}
   */
  async function withLessonReferer(hosts, task) {
    const dnr = global.chrome && global.chrome.declarativeNetRequest;
    const domains = [...new Set(hosts.filter(Boolean))];
    if (!dnr || !domains.length) {
      return task();
    }
    try {
      await dnr.updateSessionRules({
        removeRuleIds: [REFERER_RULE_ID],
        addRules: [
          {
            id: REFERER_RULE_ID,
            action: {
              type: "modifyHeaders",
              requestHeaders: [{ header: "Referer", operation: "set", value: PAGE_REFERER }],
            },
            condition: {
              requestDomains: domains,
              resourceTypes: ["xmlhttprequest", "other"],
              tabIds: [-1],
            },
          },
        ],
      });
    } catch (err) {
      console.info("[MindGraph] smartedu video referer", err && err.message);
    }
    try {
      return await task();
    } finally {
      try {
        await dnr.updateSessionRules({ removeRuleIds: [REFERER_RULE_ID] });
      } catch (err) {
        console.info("[MindGraph] smartedu video referer clear", err && err.message);
      }
    }
  }

  /**
   * @param {string} url
   * @param {{ used: number }} budget
   * @param {{ onBytes?: (count: number, received: number, declared: number) => void }} [hooks]
   * @returns {Promise<Uint8Array>}
   */
  async function fetchBounded(url, budget, hooks) {
    const note = hooks || {};
    const res = await fetch(url, { method: "GET", cache: "no-store" });
    if (!res.ok || !res.body) {
      if (res.status === 401 || res.status === 403) {
        await MindGraphDocExtract.clearSmartEduToken();
      }
      throw new Error(`SmartEdu download HTTP ${res.status}`);
    }
    const declared = Number(res.headers.get("content-length") || "0");
    const known = Number.isFinite(declared) && declared > 0 ? declared : 0;
    if (known && budget.used + known > MAX_VIDEO_BYTES) {
      await res.body.cancel();
      throw new Error("SMARTEDU_VIDEO_TOO_LARGE");
    }
    const reader = res.body.getReader();
    const chunks = [];
    let total = 0;
    while (true) {
      const step = await reader.read();
      if (step.done) {
        break;
      }
      total += step.value.byteLength;
      if (budget.used + total > MAX_VIDEO_BYTES) {
        await reader.cancel();
        throw new Error("SMARTEDU_VIDEO_TOO_LARGE");
      }
      chunks.push(step.value);
      if (typeof note.onBytes === "function") {
        note.onBytes(step.value.byteLength, total, known);
      }
    }
    budget.used += total;
    const out = new Uint8Array(total);
    let offset = 0;
    chunks.forEach((chunk) => {
      out.set(chunk, offset);
      offset += chunk.byteLength;
    });
    return out;
  }

  /**
   * @param {string[]} urls
   * @param {{ used: number }} budget
   * @param {(event: { bytes: number, received: number, declared: number, done: number, count: number }) => void} [onPiece]
   * @returns {Promise<Uint8Array[]>}
   */
  async function fetchPieces(urls, budget, onPiece) {
    const count = urls.length;
    const parts = [];
    for (let done = 0; done < urls.length; done += 1) {
      const part = await fetchBounded(urls[done], budget, {
        onBytes(countBytes, received, declared) {
          if (typeof onPiece === "function") {
            onPiece({ bytes: countBytes, received, declared, done, count });
          }
        },
      });
      parts.push(part);
      if (typeof onPiece === "function") {
        onPiece({ bytes: 0, received: 0, declared: 0, done: done + 1, count });
      }
    }
    return parts;
  }

  /**
   * @param {string} playlistUrl
   * @param {string | null | undefined} accessToken
   * @param {(event: { bytes: number, received: number, declared: number, done: number, count: number }) => void} [onPiece]
   * @returns {Promise<Blob>}
   */
  async function downloadHlsAsMp4(playlistUrl, accessToken, onPiece) {
    const budget = { used: 0 };
    const signed = (url) => MindGraphDocExtract.appendAccessTokenQuery(url, accessToken);
    const playlistBytes = await withLessonReferer([hostOf(playlistUrl)], () =>
      fetchBounded(signed(playlistUrl), budget),
    );
    let mediaUrl = playlistUrl;
    let text = new TextDecoder().decode(playlistBytes);
    if (text.includes("#EXT-X-STREAM-INF")) {
      const variant = highestVariantUrl(text, playlistUrl);
      if (!variant) {
        throw new Error("SMARTEDU_VIDEO_UNREADABLE");
      }
      mediaUrl = variant;
      const variantBytes = await withLessonReferer([hostOf(variant)], () =>
        fetchBounded(signed(variant), budget),
      );
      text = new TextDecoder().decode(variantBytes);
    }
    const parsed = readMediaPlaylist(text, mediaUrl);
    if (parsed.kind === "encrypted") {
      throw new Error("SMARTEDU_VIDEO_ENCRYPTED");
    }
    if (parsed.kind !== "ts" && parsed.kind !== "fmp4") {
      throw new Error("SMARTEDU_VIDEO_UNREADABLE");
    }
    const urls = [];
    if (parsed.mapUrl) {
      urls.push(signed(parsed.mapUrl));
    }
    parsed.segments.forEach((segment) => {
      urls.push(signed(segment));
    });
    const hosts = [hostOf(mediaUrl), hostOf(parsed.mapUrl), hostOf(parsed.segments[0] || "")];
    const chunks = await withLessonReferer(hosts, () => fetchPieces(urls, budget, onPiece));
    if (parsed.kind === "fmp4") {
      return new Blob(chunks, { type: "video/mp4" });
    }
    return transmuxTransportStream(chunks);
  }

  MindGraphDocExtract.highestVariantUrl = highestVariantUrl;
  MindGraphDocExtract.readMediaPlaylist = readMediaPlaylist;
  MindGraphDocExtract.transmuxTransportStream = transmuxTransportStream;
  MindGraphDocExtract.downloadHlsAsMp4 = downloadHlsAsMp4;
  global.MindGraphDocExtract = MindGraphDocExtract;
})(typeof self !== "undefined" ? self : globalThis);

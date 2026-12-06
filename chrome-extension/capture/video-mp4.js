/**
 * Save the page video as one MP4. Small files are joined in memory.
 * Anything larger is fetched and joined on disk, then saved to the download folder.
 */
(function (global) {
  "use strict";

  const MindGraphVideoMp4 = global.MindGraphVideoMp4 || {};
  const MAX_VIDEO_BYTES = 512 * 1024 * 1024;
  const REFERER_RULE_ID = 91023;
  let mp4Running = false;

  /**
   * @param {string} title
   * @returns {string}
   */
  function mp4Name(title) {
    const base = String(title || "video")
      .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 80) || "video";
    return base.toLowerCase().endsWith(".mp4") ? base : `${base}.mp4`;
  }

  /**
   * @returns {Promise<boolean>}
   */
  async function readSaveAs() {
    try {
      const stored = await chrome.storage.local.get("saveAs");
      return Boolean(stored && stored.saveAs);
    } catch {
      return false;
    }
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
   * @param {string} pageUrl
   * @param {string[]} hosts
   * @param {() => Promise<unknown>} task
   * @returns {Promise<unknown>}
   */
  async function withReferer(pageUrl, hosts, task) {
    const dnr = global.chrome && global.chrome.declarativeNetRequest;
    const domains = [...new Set(hosts.filter(Boolean))];
    let referer = "";
    try {
      referer = pageUrl ? new URL(pageUrl).href.slice(0, 2000) : "";
    } catch {
      referer = "";
    }
    if (!dnr || !domains.length || !referer) {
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
              requestHeaders: [{ header: "Referer", operation: "set", value: referer }],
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
      console.info("[MindGraph] video mp4 referer", err && err.message);
    }
    try {
      return await task();
    } finally {
      try {
        await dnr.updateSessionRules({ removeRuleIds: [REFERER_RULE_ID] });
      } catch (err) {
        console.info("[MindGraph] video mp4 referer clear", err && err.message);
      }
    }
  }

  /**
   * @param {string} url
   * @param {{ used: number }} budget
   * @param {{ onFile?: (declared: number) => void, onBytes?: (count: number, received: number, declared: number) => void }} [hooks]
   * @returns {Promise<Uint8Array>}
   */
  async function fetchBounded(url, budget, hooks) {
    const note = hooks || {};
    const res = await fetch(url, { method: "GET", cache: "no-store", credentials: "include" });
    if (!res.ok || !res.body) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const declared = Number(res.headers.get("content-length") || "0");
    const known = Number.isFinite(declared) && declared > 0 ? declared : 0;
    if (known && budget.used + known > MAX_VIDEO_BYTES) {
      await res.body.cancel();
      throw new Error("VIDEO_MP4_TOO_LARGE");
    }
    if (typeof note.onFile === "function") {
      note.onFile(known);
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
        throw new Error("VIDEO_MP4_TOO_LARGE");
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
   * @param {object | null | undefined} sink
   * @param {{ bytes: number, received: number, declared: number, done: number, count: number }} event
   */
  function notePiece(sink, event) {
    if (!sink || !event) {
      return;
    }
    const status = global.MindGraphVideoDownloadStatus;
    if (status && typeof status.hlsPercent === "function") {
      const percent = status.hlsPercent(event.done, event.count, event.received, event.declared);
      if (percent >= 0) {
        sink.onPercent(percent);
      }
    }
    if (event.bytes > 0) {
      sink.onBytes(event.bytes);
    }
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
   * Private lesson CDN. Segment URLs in the playlist are unsigned, so this
   * uses the same signer as the checklist MP4 download.
   * @param {string} url
   * @returns {boolean}
   */
  function lessonCdnPlaylist(url) {
    return String(url || "").includes("ndr-private");
  }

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
   * @param {string} url
   * @returns {string}
   */
  function withoutAccessToken(url) {
    try {
      const parsed = new URL(url);
      parsed.searchParams.delete("accessToken");
      return parsed.toString();
    } catch {
      return url;
    }
  }

  /**
   * @returns {Promise<string>}
   */
  async function storedLessonToken() {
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

  /**
   * @param {string} playlistUrl
   * @param {string} pageUrl
   * @param {{ used: number }} budget
   * @param {(event: { bytes: number, received: number, declared: number, done: number, count: number }) => void} [onPiece]
   * @returns {Promise<Blob>}
   */
  async function downloadHls(playlistUrl, pageUrl, budget, onPiece) {
    const docs = global.MindGraphDocExtract;
    if (lessonCdnPlaylist(playlistUrl) && docs && typeof docs.downloadHlsAsMp4 === "function") {
      const token = accessTokenFromUrl(playlistUrl) || (await storedLessonToken());
      return docs.downloadHlsAsMp4(withoutAccessToken(playlistUrl), token, onPiece);
    }
    if (!docs || typeof docs.readMediaPlaylist !== "function" || typeof docs.highestVariantUrl !== "function") {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const playlistBytes = await withReferer(pageUrl, [hostOf(playlistUrl)], () => fetchBounded(playlistUrl, budget));
    let mediaUrl = playlistUrl;
    let text = new TextDecoder().decode(playlistBytes);
    if (text.includes("#EXT-X-STREAM-INF")) {
      const variant = docs.highestVariantUrl(text, playlistUrl);
      if (!variant) {
        throw new Error("VIDEO_MP4_FAILED");
      }
      mediaUrl = variant;
      const variantBytes = await withReferer(pageUrl, [hostOf(variant)], () => fetchBounded(variant, budget));
      text = new TextDecoder().decode(variantBytes);
    }
    const parsed = docs.readMediaPlaylist(text, mediaUrl);
    if (parsed.kind === "encrypted") {
      throw new Error("VIDEO_MP4_ENCRYPTED");
    }
    if (parsed.kind !== "ts" && parsed.kind !== "fmp4") {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const urls = [];
    if (parsed.mapUrl) {
      urls.push(parsed.mapUrl);
    }
    parsed.segments.forEach((segment) => {
      urls.push(segment);
    });
    const hosts = [hostOf(mediaUrl), hostOf(parsed.mapUrl), hostOf(parsed.segments[0] || "")];
    const chunks = await withReferer(pageUrl, hosts, () => fetchPieces(urls, budget, onPiece));
    if (parsed.kind === "fmp4") {
      return new Blob(chunks, { type: "video/mp4" });
    }
    return docs.transmuxTransportStream(chunks);
  }

  /**
   * @param {object | null | undefined} sink
   * @param {boolean} single
   * @returns {{ onFile: (declared: number) => void, onBytes: (count: number) => void }}
   */
  function fileHooks(sink, single) {
    return {
      onFile(declared) {
        if (single && sink) {
          sink.onFile(declared);
        }
      },
      onBytes(count) {
        if (sink) {
          sink.onBytes(count);
        }
      },
    };
  }

  /**
   * @param {object} probed
   * @param {object | null} [sink]
   * @returns {Promise<Blob>}
   */
  async function buildMp4(probed, sink) {
    const budget = { used: 0 };
    const pageUrl = probed.pageUrl || "";
    const videoUrl = probed.saveVideoUrl || "";
    const kind = probed.saveKind || (videoUrl.toLowerCase().includes(".m3u8") ? "hls" : "file");
    if (kind === "hls") {
      return downloadHls(videoUrl, pageUrl, budget, (event) => notePiece(sink, event));
    }
    if (kind === "dash") {
      const hosts = [hostOf(videoUrl), hostOf(probed.saveAudioUrl || "")];
      const hooks = fileHooks(sink, false);
      const parts = await withReferer(pageUrl, hosts, async () => {
        const picture = await fetchBounded(videoUrl, budget, hooks);
        const sound = probed.saveAudioUrl ? await fetchBounded(probed.saveAudioUrl, budget, hooks) : null;
        return { picture, sound };
      });
      if (!parts.sound || !global.MindGraphMp4Merge) {
        return new Blob([parts.picture], { type: "video/mp4" });
      }
      const merged = await global.MindGraphMp4Merge.mergeIsoTracks(parts.picture, parts.sound);
      return new Blob([merged], { type: "video/mp4" });
    }
    const bytes = await withReferer(pageUrl, [hostOf(videoUrl)], () => fetchBounded(videoUrl, budget, fileHooks(sink, true)));
    if (bytes[0] === 0x47 && global.MindGraphDocExtract && global.MindGraphDocExtract.transmuxTransportStream) {
      return global.MindGraphDocExtract.transmuxTransportStream([bytes]);
    }
    return new Blob([bytes], { type: "video/mp4" });
  }

  /**
   * @param {Blob} blob
   * @param {string} filename
   * @returns {Promise<void>}
   */
  async function downloadBlob(blob, filename) {
    const blobs = global.MindGraphOffscreenBlobs;
    if (!blobs || typeof blobs.prepareDownloadUrlFromBlob !== "function") {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const prepared = await blobs.prepareDownloadUrlFromBlob(blob);
    const saveAs = await readSaveAs();
    await chrome.downloads.download({
      url: prepared.href,
      filename,
      saveAs,
    });
    if (typeof blobs.scheduleDownloadUrlRevoke === "function") {
      blobs.scheduleDownloadUrlRevoke(prepared.href, prepared.revokeMode);
    }
  }

  /**
   * @param {object} probed
   * @returns {boolean}
   */
  function isPlaylist(probed) {
    return probed.saveKind === "hls" || String(probed.saveVideoUrl || "").toLowerCase().includes(".m3u8");
  }

  /**
   * @param {object} probed
   * @returns {string[]}
   */
  function sourceUrls(probed) {
    const urls = [probed.saveVideoUrl];
    if (probed.saveKind === "dash" && probed.saveAudioUrl) {
      urls.push(probed.saveAudioUrl);
    }
    return urls;
  }

  /**
   * @param {object} probed
   * @returns {Promise<number>}
   */
  async function measuredTotal(probed) {
    const folder = global.MindGraphVideoFolder;
    if (!folder || typeof folder.declaredTotal !== "function") {
      return 0;
    }
    const urls = sourceUrls(probed);
    return withReferer(probed.pageUrl || "", urls.map(hostOf), async () => {
      let sum = 0;
      for (let index = 0; index < urls.length; index += 1) {
        sum += await folder.declaredTotal(urls[index]);
      }
      return sum;
    });
  }

  /**
   * @param {object} probed
   * @param {object | null} sink
   * @returns {Promise<void>}
   */
  async function saveToFolder(probed, sink) {
    const folder = global.MindGraphVideoFolder;
    if (!folder || typeof folder.saveCombined !== "function") {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const urls = sourceUrls(probed);
    const saveAs = await readSaveAs();
    const audioUrl = urls.length > 1 ? urls[1] : "";
    await withReferer(probed.pageUrl || "", urls.map(hostOf), () => folder.saveCombined(
      urls[0],
      audioUrl,
      mp4Name(probed.title),
      saveAs,
      {
        onFile(declared) {
          if (sink && !audioUrl) {
            sink.onFile(declared);
          }
        },
        onBytes(count) {
          if (sink) {
            sink.onBytes(count);
          }
        },
      },
    ));
  }

  /**
   * @param {Error | null | undefined} err
   * @returns {{ ok: false, error: string }}
   */
  function failureResult(err) {
    const message = err && err.message ? err.message : "";
    if (message === "VIDEO_MP4_TOO_LARGE" || message === "SMARTEDU_VIDEO_TOO_LARGE") {
      return { ok: false, error: "videoMp4TooLarge" };
    }
    if (message === "VIDEO_MP4_ENCRYPTED" || message === "SMARTEDU_VIDEO_ENCRYPTED") {
      return { ok: false, error: "videoMp4Encrypted" };
    }
    console.info("[MindGraph] video mp4", message);
    return { ok: false, error: "videoMp4Failed" };
  }

  /**
   * @param {object} probed
   * @param {object} sink
   * @returns {Promise<void>}
   */
  async function runDownload(probed, sink) {
    const playlist = isPlaylist(probed);
    if (!playlist) {
      try {
        const known = await measuredTotal(probed);
        if (known > 0) {
          sink.lockTotal(known);
        }
        if (known > MAX_VIDEO_BYTES) {
          await saveToFolder(probed, sink);
          return;
        }
      } catch (err) {
        console.info("[MindGraph] video mp4 size", err && err.message);
      }
    }
    try {
      const blob = await buildMp4(probed, sink);
      await downloadBlob(blob, mp4Name(probed.title));
    } catch (err) {
      const message = err && err.message ? err.message : "";
      const tooLarge = message === "VIDEO_MP4_TOO_LARGE" || message === "SMARTEDU_VIDEO_TOO_LARGE";
      if (tooLarge && !playlist) {
        sink.resetReceived();
        await saveToFolder(probed, sink);
        return;
      }
      throw err;
    }
  }

  /**
   * @param {string} pageUrl
   * @returns {Promise<object>}
   */
  async function startSink(pageUrl) {
    const api = global.MindGraphVideoDownloadStatus;
    const progress = api && typeof api.createClipProgress === "function" ? api.createClipProgress(pageUrl) : null;
    if (progress) {
      await progress.open();
    }
    let locked = false;
    return {
      /**
       * @param {number} declared
       */
      onFile(declared) {
        if (!progress || locked) {
          return;
        }
        const size = Number(declared) || 0;
        if (size > 0) {
          progress.setTotal(size);
          locked = true;
        }
      },
      /**
       * @param {number} size
       */
      lockTotal(size) {
        if (!progress) {
          return;
        }
        const next = Number(size) || 0;
        if (next > 0) {
          progress.setTotal(next);
          locked = true;
        }
      },
      /**
       * @param {number} count
       */
      onBytes(count) {
        if (progress) {
          progress.addBytes(count);
        }
      },
      /**
       * @param {number} value
       */
      onPercent(value) {
        if (progress) {
          progress.setPercent(value);
        }
      },
      resetReceived() {
        if (progress) {
          progress.resetReceived();
        }
      },
      finish() {
        return progress ? progress.finish() : Promise.resolve();
      },
      clear() {
        return progress ? progress.clear() : Promise.resolve();
      },
    };
  }

  /**
   * @param {number} tabId
   * @returns {Promise<{ ok: boolean, error?: string, filename?: string }>}
   */
  async function savePageVideo(tabId) {
    if (mp4Running) {
      return { ok: false, error: "errJobAlreadyRunning" };
    }
    const lesson = global.MindGraphVideoLesson;
    if (!lesson || typeof lesson.probeTab !== "function") {
      return { ok: false, error: "videoMp4Failed" };
    }
    mp4Running = true;
    let sink = null;
    try {
      let pageUrl = "";
      try {
        const tab = await chrome.tabs.get(tabId);
        pageUrl = tab && typeof tab.url === "string" ? tab.url : "";
      } catch (err) {
        console.info("[MindGraph] video mp4 tab", err && err.message);
      }
      sink = await startSink(pageUrl);
      const probed = await lesson.probeTab(tabId);
      if (!probed || !probed.saveVideoUrl) {
        await sink.clear();
        return { ok: false, error: "videoMp4NoVideo" };
      }
      await runDownload(probed, sink);
      await sink.finish();
      return { ok: true, filename: mp4Name(probed.title) };
    } catch (err) {
      if (sink) {
        await sink.clear();
      }
      return failureResult(err);
    } finally {
      mp4Running = false;
    }
  }

  /**
   * @param {object} msg
   * @param {chrome.runtime.MessageSender} sender
   * @param {(response: object) => void} sendResponse
   * @returns {boolean}
   */
  function handleRuntimeMessage(msg, sender, sendResponse) {
    void sender;
    if (!msg || msg.type !== "SAVE_PAGE_VIDEO" || typeof msg.tabId !== "number") {
      return false;
    }
    savePageVideo(msg.tabId)
      .then(sendResponse)
      .catch((err) => {
        console.info("[MindGraph] video mp4", err && err.message);
        sendResponse({ ok: false, error: "videoMp4Failed" });
      });
    return true;
  }

  MindGraphVideoMp4.lessonCdnPlaylist = lessonCdnPlaylist;
  MindGraphVideoMp4.withoutAccessToken = withoutAccessToken;
  MindGraphVideoMp4.handleRuntimeMessage = handleRuntimeMessage;
  global.MindGraphVideoMp4 = MindGraphVideoMp4;
})(typeof globalThis !== "undefined" ? globalThis : self);

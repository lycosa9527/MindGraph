/**
 * Save the page video as one MP4. Small files are joined in memory.
 * Anything larger is fetched and joined on disk, then saved to the download folder.
 */
(function (global) {
  "use strict";

  const MindGraphVideoMp4 = global.MindGraphVideoMp4 || {};
  const MAX_VIDEO_BYTES = 512 * 1024 * 1024;
  const REFERER_RULE_ID = 91023;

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
   * @returns {Promise<Uint8Array>}
   */
  async function fetchBounded(url, budget) {
    const res = await fetch(url, { method: "GET", cache: "no-store", credentials: "include" });
    if (!res.ok || !res.body) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const declared = Number(res.headers.get("content-length") || "0");
    if (Number.isFinite(declared) && declared > 0 && budget.used + declared > MAX_VIDEO_BYTES) {
      await res.body.cancel();
      throw new Error("VIDEO_MP4_TOO_LARGE");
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
   * @returns {Promise<Blob>}
   */
  async function downloadHls(playlistUrl, pageUrl, budget) {
    const docs = global.MindGraphDocExtract;
    if (lessonCdnPlaylist(playlistUrl) && docs && typeof docs.downloadHlsAsMp4 === "function") {
      const token = accessTokenFromUrl(playlistUrl) || (await storedLessonToken());
      return docs.downloadHlsAsMp4(withoutAccessToken(playlistUrl), token);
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
    const hosts = [hostOf(mediaUrl), hostOf(parsed.mapUrl), hostOf(parsed.segments[0] || "")];
    const chunks = await withReferer(pageUrl, hosts, async () => {
      const parts = [];
      if (parsed.mapUrl) {
        parts.push(await fetchBounded(parsed.mapUrl, budget));
      }
      for (let index = 0; index < parsed.segments.length; index += 1) {
        parts.push(await fetchBounded(parsed.segments[index], budget));
      }
      return parts;
    });
    if (parsed.kind === "fmp4") {
      return new Blob(chunks, { type: "video/mp4" });
    }
    return docs.transmuxTransportStream(chunks);
  }

  /**
   * @param {object} probed
   * @returns {Promise<Blob>}
   */
  async function buildMp4(probed) {
    const budget = { used: 0 };
    const pageUrl = probed.pageUrl || "";
    const videoUrl = probed.saveVideoUrl || "";
    const kind = probed.saveKind || (videoUrl.toLowerCase().includes(".m3u8") ? "hls" : "file");
    if (kind === "hls") {
      return downloadHls(videoUrl, pageUrl, budget);
    }
    if (kind === "dash") {
      const hosts = [hostOf(videoUrl), hostOf(probed.saveAudioUrl || "")];
      const parts = await withReferer(pageUrl, hosts, async () => {
        const picture = await fetchBounded(videoUrl, budget);
        const sound = probed.saveAudioUrl ? await fetchBounded(probed.saveAudioUrl, budget) : null;
        return { picture, sound };
      });
      if (!parts.sound || !global.MindGraphMp4Merge) {
        return new Blob([parts.picture], { type: "video/mp4" });
      }
      const merged = await global.MindGraphMp4Merge.mergeIsoTracks(parts.picture, parts.sound);
      return new Blob([merged], { type: "video/mp4" });
    }
    const bytes = await withReferer(pageUrl, [hostOf(videoUrl)], () => fetchBounded(videoUrl, budget));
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
   * @returns {Promise<boolean>}
   */
  async function fileExceedsCap(probed) {
    const folder = global.MindGraphVideoFolder;
    if (!folder || typeof folder.declaredTotal !== "function") {
      return false;
    }
    const urls = sourceUrls(probed);
    const total = await withReferer(probed.pageUrl || "", urls.map(hostOf), async () => {
      let sum = 0;
      for (let index = 0; index < urls.length; index += 1) {
        sum += await folder.declaredTotal(urls[index]);
      }
      return sum;
    });
    return total > MAX_VIDEO_BYTES;
  }

  /**
   * @param {object} probed
   * @returns {Promise<void>}
   */
  async function saveToFolder(probed) {
    const folder = global.MindGraphVideoFolder;
    if (!folder || typeof folder.saveCombined !== "function") {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const urls = sourceUrls(probed);
    const saveAs = await readSaveAs();
    const audioUrl = urls.length > 1 ? urls[1] : "";
    await withReferer(probed.pageUrl || "", urls.map(hostOf), () => folder.saveCombined(urls[0], audioUrl, mp4Name(probed.title), saveAs));
  }

  /**
   * @param {object} probed
   * @returns {Promise<{ ok: boolean, error?: string, filename?: string }>}
   */
  async function saveKnownLarge(probed) {
    try {
      await saveToFolder(probed);
      return { ok: true, filename: mp4Name(probed.title) };
    } catch (err) {
      console.info("[MindGraph] video mp4", err && err.message);
      return { ok: false, error: "videoMp4Failed" };
    }
  }

  /**
   * @param {number} tabId
   * @returns {Promise<{ ok: boolean, error?: string, filename?: string }>}
   */
  async function savePageVideo(tabId) {
    const lesson = global.MindGraphVideoLesson;
    if (!lesson || typeof lesson.probeTab !== "function") {
      return { ok: false, error: "videoMp4Failed" };
    }
    const probed = await lesson.probeTab(tabId);
    if (!probed || !probed.saveVideoUrl) {
      return { ok: false, error: "videoMp4NoVideo" };
    }
    const playlist = isPlaylist(probed);
    if (!playlist) {
      try {
        if (await fileExceedsCap(probed)) {
          return saveKnownLarge(probed);
        }
      } catch (err) {
        console.info("[MindGraph] video mp4 size", err && err.message);
      }
    }
    try {
      const blob = await buildMp4(probed);
      const filename = mp4Name(probed.title);
      await downloadBlob(blob, filename);
      return { ok: true, filename };
    } catch (err) {
      const message = err && err.message ? err.message : "";
      const tooLarge = message === "VIDEO_MP4_TOO_LARGE" || message === "SMARTEDU_VIDEO_TOO_LARGE";
      if (tooLarge && !playlist) {
        return saveKnownLarge(probed);
      }
      if (tooLarge) {
        return { ok: false, error: "videoMp4TooLarge" };
      }
      if (message === "VIDEO_MP4_ENCRYPTED" || message === "SMARTEDU_VIDEO_ENCRYPTED") {
        return { ok: false, error: "videoMp4Encrypted" };
      }
      console.info("[MindGraph] video mp4", message);
      return { ok: false, error: "videoMp4Failed" };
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

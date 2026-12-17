/**
 * Stream a media URL into the download folder.
 * chrome.downloads cannot send the page Referer, so the CDN returns an HTML error.
 * The extension fetches the bytes, writes them to disk, then hands that file to Chrome.
 */
(function (global) {
  "use strict";

  const MindGraphVideoFolder = global.MindGraphVideoFolder || {};
  const STALL_MS = 25000;
  const NAME_PATTERN = /^mg-video-\d+-\d+$/;

  /** @type {Map<string, File>} */
  const liveFiles = new Map();

  /**
   * @param {string} name
   * @returns {Promise<FileSystemDirectoryHandle>}
   */
  async function opfsRoot() {
    if (!navigator.storage || typeof navigator.storage.getDirectory !== "function") {
      throw new Error("VIDEO_MP4_FAILED");
    }
    return navigator.storage.getDirectory();
  }

  /**
   * @param {string} name
   * @returns {Promise<void>}
   */
  async function removeOpfs(name) {
    try {
      const root = await opfsRoot();
      await root.removeEntry(name);
    } catch (err) {
      console.info("[MindGraph] video folder remove", err && err.message);
    }
  }

  /**
   * @param {Uint8Array} chunk
   * @returns {boolean}
   */
  function isErrorDocument(chunk) {
    const limit = Math.min(chunk.length, 12);
    let text = "";
    for (let index = 0; index < limit; index += 1) {
      text += String.fromCharCode(chunk[index]);
    }
    const trimmed = text.trim().toLowerCase();
    return trimmed.startsWith("<") || trimmed.startsWith("{");
  }

  /**
   * @param {string} url
   * @returns {Promise<number>}
   */
  async function declaredTotal(url) {
    const res = await fetch(url, {
      method: "GET",
      headers: { Range: "bytes=0-0" },
      cache: "no-store",
      credentials: "include",
    });
    try {
      if (!res.ok) {
        return 0;
      }
      const match = /\/(\d+)\s*$/.exec(res.headers.get("content-range") || "");
      if (match) {
        return Number(match[1]);
      }
      const length = Number(res.headers.get("content-length") || "0");
      return Number.isFinite(length) ? length : 0;
    } finally {
      if (res.body) {
        try {
          await res.body.cancel();
        } catch (err) {
          console.info("[MindGraph] video folder probe", err && err.message);
        }
      }
    }
  }

  /**
   * @param {string} url
   * @param {string} name
   * @param {{ onFile?: (declared: number) => void, onBytes?: (count: number) => void }} [hooks]
   * @returns {Promise<void>}
   */
  async function streamUrl(url, name, hooks) {
    const note = hooks || {};
    const controller = new AbortController();
    let timer = setTimeout(() => controller.abort(), STALL_MS);
    const arm = () => {
      clearTimeout(timer);
      timer = setTimeout(() => controller.abort(), STALL_MS);
    };
    /** @type {FileSystemWritableFileStream | null} */
    let writable = null;
    let closed = false;
    try {
      const root = await opfsRoot();
      const handle = await root.getFileHandle(name, { create: true });
      writable = await handle.createWritable();
      const res = await fetch(url, {
        method: "GET",
        cache: "no-store",
        credentials: "include",
        signal: controller.signal,
      });
      if (!res.ok || !res.body) {
        if (res.body) {
          await res.body.cancel();
        }
        throw new Error("VIDEO_MP4_FAILED");
      }
      const contentType = (res.headers.get("content-type") || "").toLowerCase();
      if (contentType.startsWith("text/") || contentType.includes("json") || contentType.includes("xml")) {
        await res.body.cancel();
        throw new Error("VIDEO_MP4_FAILED");
      }
      const declared = Number(res.headers.get("content-length") || "0");
      const known = Number.isFinite(declared) && declared > 0 ? declared : 0;
      const reader = res.body.getReader();
      let checked = false;
      while (true) {
        const step = await reader.read();
        if (step.done) {
          break;
        }
        arm();
        if (!checked) {
          checked = true;
          if (isErrorDocument(step.value)) {
            await reader.cancel();
            throw new Error("VIDEO_MP4_FAILED");
          }
          if (typeof note.onFile === "function") {
            note.onFile(known);
          }
        }
        await writable.write(step.value);
        if (typeof note.onBytes === "function") {
          note.onBytes(step.value.byteLength);
        }
      }
      if (!checked) {
        throw new Error("VIDEO_MP4_FAILED");
      }
      await writable.close();
      closed = true;
    } catch (err) {
      if (writable && !closed) {
        try {
          await writable.abort();
        } catch (abortErr) {
          console.info("[MindGraph] video folder abort", abortErr && abortErr.message);
        }
      }
      await removeOpfs(name);
      if (err && err.message === "VIDEO_MP4_FAILED") {
        throw err;
      }
      console.info("[MindGraph] video folder stream", err && err.message);
      throw new Error("VIDEO_MP4_FAILED");
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * @param {string} name
   * @returns {boolean}
   */
  function canUseServiceWorkerBlob() {
    const shared = global.MindGraphShared;
    if (shared && typeof shared.preferOffscreenBlobUrls === "function" && shared.preferOffscreenBlobUrls()) {
      return false;
    }
    return typeof URL !== "undefined" && typeof URL.createObjectURL === "function";
  }

  /**
   * @param {string} name
   * @returns {Promise<string>}
   */
  function requestOffscreenHref(name) {
    return new Promise((resolve, reject) => {
      chrome.runtime.sendMessage({ type: "MINDGRAPH_OPFS_BLOB_URL", name }, (response) => {
        const last = chrome.runtime.lastError;
        if (last) {
          reject(new Error(last.message));
          return;
        }
        if (response && response.ok && typeof response.href === "string") {
          resolve(response.href);
          return;
        }
        reject(new Error((response && response.error) || "VIDEO_MP4_FAILED"));
      });
    });
  }

  /**
   * @param {string} href
   * @param {"sw" | "offscreen"} revokeMode
   */
  function revokeHref(href, revokeMode) {
    liveFiles.delete(href);
    if (revokeMode === "sw") {
      try {
        URL.revokeObjectURL(href);
      } catch (err) {
        console.info("[MindGraph] video folder revoke", err && err.message);
      }
      return;
    }
    chrome.runtime.sendMessage({ type: "MINDGRAPH_REVOKE_BLOB_URL", href }, () => {
      void chrome.runtime.lastError;
    });
  }

  /**
   * @param {number} id
   * @param {string} href
   * @param {string} name
   * @param {"sw" | "offscreen"} revokeMode
   */
  function releaseWhenDone(id, href, name, revokeMode) {
    const onChanged = (delta) => {
      if (!delta || delta.id !== id || !delta.state) {
        return;
      }
      const state = delta.state.current;
      if (state !== "complete" && state !== "interrupted") {
        return;
      }
      chrome.downloads.onChanged.removeListener(onChanged);
      revokeHref(href, revokeMode);
      void removeOpfs(name);
    };
    chrome.downloads.onChanged.addListener(onChanged);
  }

  /**
   * @param {string} name
   * @param {string} filename
   * @param {boolean} saveAs
   * @returns {Promise<void>}
   */
  async function publishFile(name, filename, saveAs) {
    let href = "";
    /** @type {"sw" | "offscreen"} */
    let revokeMode = "offscreen";
    if (canUseServiceWorkerBlob()) {
      try {
        const root = await opfsRoot();
        const handle = await root.getFileHandle(name);
        const file = await handle.getFile();
        href = URL.createObjectURL(file);
        revokeMode = "sw";
        liveFiles.set(href, file);
      } catch (err) {
        console.info("[MindGraph] video folder blob", err && err.message);
        href = "";
      }
    }
    if (!href) {
      const blobs = global.MindGraphOffscreenBlobs;
      if (!blobs || typeof blobs.ensureOffscreenDocumentReady !== "function") {
        throw new Error("VIDEO_MP4_FAILED");
      }
      await blobs.ensureOffscreenDocumentReady();
      href = await requestOffscreenHref(name);
      revokeMode = "offscreen";
    }
    try {
      const id = await chrome.downloads.download({
        url: href,
        filename,
        saveAs,
        conflictAction: "uniquify",
      });
      releaseWhenDone(id, href, name, revokeMode);
    } catch (err) {
      revokeHref(href, revokeMode);
      await removeOpfs(name);
      console.info("[MindGraph] video folder publish", err && err.message);
      throw new Error("VIDEO_MP4_FAILED");
    }
  }

  /**
   * @param {string} videoName
   * @param {string} audioName
   * @param {string} outName
   * @returns {Promise<void>}
   */
  async function muxStored(videoName, audioName, outName) {
    const remux = global.MindGraphVideoRemux;
    if (!remux || typeof remux.remuxFiles !== "function") {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const root = await opfsRoot();
    const videoFile = await (await root.getFileHandle(videoName)).getFile();
    const audioFile = await (await root.getFileHandle(audioName)).getFile();
    const outHandle = await root.getFileHandle(outName, { create: true });
    const writable = await outHandle.createWritable();
    try {
      await remux.remuxFiles(videoFile, audioFile, writable);
      await writable.close();
    } catch (err) {
      try {
        await writable.abort();
      } catch (abortErr) {
        console.info("[MindGraph] video folder mux", abortErr && abortErr.message);
      }
      throw err;
    }
  }

  /**
   * Fetch the picture and, when it is separate, the sound. Save one MP4.
   * Caller keeps the page Referer rule active for the fetch.
   * @param {string} videoUrl
   * @param {string} audioUrl
   * @param {string} filename
   * @param {boolean} saveAs
   * @param {{ onFile?: (declared: number) => void, onBytes?: (count: number) => void }} [hooks]
   * @returns {Promise<void>}
   */
  async function saveCombined(videoUrl, audioUrl, filename, saveAs, hooks) {
    const stamp = Date.now();
    const videoName = `mg-video-${stamp}-0`;
    const audioName = audioUrl ? `mg-video-${stamp}-1` : "";
    const outName = `mg-video-${stamp}-2`;
    if (!NAME_PATTERN.test(videoName) || (audioName && !NAME_PATTERN.test(audioName)) || !NAME_PATTERN.test(outName)) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    try {
      await streamUrl(videoUrl, videoName, hooks);
      if (!audioUrl) {
        await publishFile(videoName, filename, saveAs);
        return;
      }
      await streamUrl(audioUrl, audioName, hooks);
      await muxStored(videoName, audioName, outName);
      await removeOpfs(videoName);
      await removeOpfs(audioName);
      await publishFile(outName, filename, saveAs);
    } catch (err) {
      await removeOpfs(videoName);
      if (audioName) {
        await removeOpfs(audioName);
      }
      await removeOpfs(outName);
      throw err;
    }
  }

  MindGraphVideoFolder.declaredTotal = declaredTotal;
  MindGraphVideoFolder.saveCombined = saveCombined;
  global.MindGraphVideoFolder = MindGraphVideoFolder;
})(typeof globalThis !== "undefined" ? globalThis : self);

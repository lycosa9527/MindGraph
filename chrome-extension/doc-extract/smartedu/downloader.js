/**
 * Lesson-platform binary download — mirrors file_reader/smartedu/downloader.py.
 * Keep auth headers and URL suffix rules in sync with the file-reader lesson-platform tab.
 */
(function (global) {
  "use strict";

  const MindGraphDocExtract = global.MindGraphDocExtract || {};
  const appendAccessTokenQuery = MindGraphDocExtract.appendAccessTokenQuery;

  /**
   * @param {string} title
   * @param {string} ext
   * @returns {string}
   */
  function sanitizeDownloadBasename(title, ext) {
    const base = (title || "smartedu")
      .replace(/[<>:"/\\|?*\x00-\x1f]/g, "_")
      .slice(0, 80);
    const suffix = ext.startsWith(".") ? ext : `.${ext}`;
    return base.toLowerCase().endsWith(suffix.toLowerCase()) ? base : `${base}${suffix}`;
  }

  /**
   * @param {object} asset
   * @returns {string}
   */
  function guessAssetExtension(asset) {
    if (asset.localKind === "pdf" || asset.format === "pdf") {
      return ".pdf";
    }
    const url = asset.downloadUrl || "";
    const m = url.match(/\.([a-z0-9]{2,5})(?:\?|$)/i);
    if (m) {
      return `.${m[1].toLowerCase()}`;
    }
    return ".bin";
  }

  /**
   * Sign the file URL when the login record includes mac_key. Otherwise keep the
   * placeholder header plus accessToken query used by older lesson downloads.
   * @param {string} url
   * @param {string | null | undefined} accessToken
   * @param {Record<string, string>} authHeaders
   * @param {string} [nonceUnit]
   * @returns {Promise<{ url: string, headers: Record<string, string>, signed: boolean }>}
   */
  async function authorizeSmartEduGet(url, accessToken, authHeaders, nonceUnit) {
    const storage = global.MindGraphExtensionStorage;
    const session = storage && typeof storage.getSmartEduAuthSession === "function"
      ? await storage.getSmartEduAuthSession()
      : null;
    const token = (accessToken || "").trim();
    const sameLogin = session && session.macKey && (!token || session.accessToken === token);
    if (sameLogin && typeof MindGraphDocExtract.buildNdAuthHeader === "function") {
      const header = await MindGraphDocExtract.buildNdAuthHeader(url, "GET", session, {
        nonceUnit: nonceUnit || "ms",
      });
      if (header) {
        return { url, headers: { "X-ND-AUTH": header }, signed: true };
      }
    }
    return {
      url: appendAccessTokenQuery(url, accessToken),
      headers: { ...authHeaders },
      signed: false,
    };
  }

  /**
   * The textbook CDN accepts the signed header from the lesson page. A service-worker
   * fetch is a different origin and is refused even when the signature is valid.
   * @param {number} tabId
   * @param {string} url
   * @param {string} header
   * @param {string} credentialsMode
   * @returns {Promise<{ status: number, bytes?: ArrayBuffer } | null>}
   */
  async function fetchSmartEduFileInPage(tabId, url, header, credentialsMode) {
    const scripting = global.chrome && global.chrome.scripting;
    if (!scripting || typeof tabId !== "number" || tabId <= 0) {
      return null;
    }
    const results = await scripting.executeScript({
      target: { tabId },
      world: "MAIN",
      args: [url, header, credentialsMode === "include" ? "include" : "omit"],
      func: async (fileUrl, auth, credentials) => {
        try {
          const res = await fetch(fileUrl, {
            method: "GET",
            headers: { "X-ND-AUTH": auth },
            credentials,
            cache: "no-store",
            referrer: "https://basic.smartedu.cn/",
            referrerPolicy: "strict-origin-when-cross-origin",
          });
          if (!res.ok) {
            return { status: res.status };
          }
          return { status: res.status, bytes: await res.arrayBuffer() };
        } catch (err) {
          return { status: 0, error: err && err.message ? String(err.message) : "fetch failed" };
        }
      },
    });
    return results && results[0] ? results[0].result : null;
  }

  /**
   * Save from the lesson page when the file is too large to pass back to the worker.
   * @param {number} tabId
   * @param {string} url
   * @param {string} header
   * @param {string} filename
   * @returns {Promise<boolean>}
   */
  async function saveSmartEduFileFromPage(tabId, url, header, filename) {
    const scripting = global.chrome && global.chrome.scripting;
    if (!scripting || typeof tabId !== "number" || tabId <= 0) {
      return false;
    }
    try {
      const results = await scripting.executeScript({
        target: { tabId },
        world: "MAIN",
        args: [url, header, filename],
        func: async (fileUrl, auth, name) => {
          const res = await fetch(fileUrl, {
            method: "GET",
            headers: { "X-ND-AUTH": auth },
            credentials: "omit",
            cache: "no-store",
            referrer: "https://basic.smartedu.cn/",
            referrerPolicy: "strict-origin-when-cross-origin",
          });
          if (!res.ok) {
            return { status: res.status, started: false };
          }
          const blob = await res.blob();
          const href = URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = href;
          link.download = name || "textbook.pdf";
          document.body.appendChild(link);
          link.click();
          link.remove();
          return { status: res.status, started: true };
        },
      });
      const payload = results && results[0] ? results[0].result : null;
      return Boolean(payload && payload.started);
    } catch {
      return false;
    }
  }

  /**
   * The same page exists on r1, r2, and r3. Private hosts are not used.
   * @param {string} folderUrl
   * @param {number} page
   * @returns {string[]}
   */
  function pageImageMirrors(folderUrl, page) {
    let parsed;
    try {
      parsed = new URL(String(folderUrl || "").replace(/\/+$/, ""));
    } catch {
      return [];
    }
    const host = parsed.hostname.replace("-private", "");
    let stem = host;
    if (/^r[123]-/.test(host)) {
      stem = host.slice(3);
    }
    const path = `${parsed.pathname}/${page}.jpg`;
    return ["r1-", "r2-", "r3-"].map((prefix) => `${parsed.protocol}//${prefix}${stem}${path}`);
  }

  /**
   * @param {string} url
   * @returns {Promise<boolean>}
   */
  async function publicPageImageExists(url) {
    try {
      const head = await fetch(url, { method: "HEAD", cache: "no-store" });
      if (head.ok) {
        return true;
      }
    } catch {
      /* some mirrors reject HEAD and still serve GET */
    }
    try {
      const res = await fetch(url, {
        method: "GET",
        headers: { Range: "bytes=0-0" },
        cache: "no-store",
      });
      if (res.ok || res.status === 206) {
        await res.arrayBuffer();
        return true;
      }
    } catch {
      return false;
    }
    return false;
  }

  /**
   * @param {string} folderUrl
   * @param {number} page
   * @returns {Promise<ArrayBuffer | null>}
   */
  async function fetchPublicPageImage(folderUrl, page) {
    const mirrors = pageImageMirrors(folderUrl, page);
    for (let i = 0; i < mirrors.length; i += 1) {
      try {
        const res = await fetch(mirrors[i], { method: "GET", cache: "force-cache" });
        if (!res.ok) {
          continue;
        }
        const bytes = await res.arrayBuffer();
        if (bytes.byteLength > 100) {
          return bytes;
        }
      } catch {
        /* try the next mirror */
      }
    }
    return null;
  }

  /**
   * Walk page numbers until three mirrors in a row are missing.
   * @param {string} folderUrl
   * @returns {Promise<number>}
   */
  async function countPublicPageImages(folderUrl) {
    let last = 0;
    let misses = 0;
    const pageLimit = 400;
    for (let n = 1; n <= pageLimit; n += 1) {
      const mirrors = pageImageMirrors(folderUrl, n);
      let found = false;
      for (let i = 0; i < mirrors.length && !found; i += 1) {
        found = await publicPageImageExists(mirrors[i]);
      }
      if (!found) {
        misses += 1;
        if (misses >= 3) {
          break;
        }
        continue;
      }
      misses = 0;
      last = n;
    }
    return last;
  }

  /** Keep OPFS File objects alive until Chrome finishes the download. */
  const heldZipFiles = new Map();

  /**
   * @returns {Promise<FileSystemDirectoryHandle>}
   */
  function opfsRoot() {
    if (!navigator.storage || typeof navigator.storage.getDirectory !== "function") {
      return Promise.reject(new Error("SMARTEDU_NO_ASSETS"));
    }
    return navigator.storage.getDirectory();
  }

  /**
   * @param {string} name
   * @returns {Promise<string>}
   */
  function requestBookZipHref(name) {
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
        reject(new Error((response && response.error) || "SMARTEDU_NO_ASSETS"));
      });
    });
  }

  /**
   * @param {number} downloadId
   * @param {string} href
   * @param {"sw" | "offscreen"} revokeMode
   * @param {FileSystemDirectoryHandle} root
   * @param {string} opfsName
   */
  function releaseZipWhenDownloaded(downloadId, href, revokeMode, root, opfsName) {
    const onChanged = (delta) => {
      if (!delta || delta.id !== downloadId || !delta.state) {
        return;
      }
      const state = delta.state.current;
      if (state !== "complete" && state !== "interrupted") {
        return;
      }
      chrome.downloads.onChanged.removeListener(onChanged);
      heldZipFiles.delete(href);
      if (revokeMode === "sw") {
        try {
          URL.revokeObjectURL(href);
        } catch {
          /* already revoked */
        }
      } else {
        chrome.runtime.sendMessage({ type: "MINDGRAPH_REVOKE_BLOB_URL", href }, () => {
          void chrome.runtime.lastError;
        });
      }
      root.removeEntry(opfsName).catch(() => {
        /* temporary zip already gone */
      });
    };
    chrome.downloads.onChanged.addListener(onChanged);
  }

  /**
   * @param {FileSystemDirectoryHandle} root
   * @param {string} opfsName
   * @param {string} filename
   * @returns {Promise<void>}
   */
  async function downloadOpfsZip(root, opfsName, filename) {
    const handle = await root.getFileHandle(opfsName);
    const stored = await handle.getFile();
    const file = new File([stored], filename, { type: "application/zip" });
    let href = "";
    /** @type {"sw" | "offscreen"} */
    let revokeMode = "sw";
    if (typeof URL !== "undefined" && typeof URL.createObjectURL === "function") {
      try {
        href = URL.createObjectURL(file);
        heldZipFiles.set(href, file);
      } catch {
        href = "";
      }
    }
    if (!href) {
      const blobs = global.MindGraphOffscreenBlobs;
      if (!blobs || typeof blobs.ensureOffscreenDocumentReady !== "function") {
        throw new Error("SMARTEDU_NO_ASSETS");
      }
      await blobs.ensureOffscreenDocumentReady();
      href = await requestBookZipHref(opfsName);
      revokeMode = "offscreen";
    }
    let downloadId = 0;
    try {
      downloadId = await chrome.downloads.download({
        url: href,
        filename,
        saveAs: false,
        conflictAction: "uniquify",
      });
    } catch (err) {
      heldZipFiles.delete(href);
      if (revokeMode === "sw") {
        try {
          URL.revokeObjectURL(href);
        } catch {
          /* already revoked */
        }
      }
      throw err;
    }
    releaseZipWhenDownloaded(downloadId, href, revokeMode, root, opfsName);
  }

  /**
   * Pack the public page images into one zip on disk, then hand that file to Chrome.
   * @param {object} asset
   * @param {(done: number, total: number, label: string) => void} [onProgress]
   * @returns {Promise<{ blob: Blob, filename: string, alreadySaved: boolean }>}
   */
  async function downloadLoadedPageImages(asset, onProgress) {
    if (typeof MindGraphDocExtract.writeStoredZip !== "function") {
      throw new Error("SMARTEDU_NO_ASSETS");
    }
    let total = Number(asset.pageCount) || 0;
    if (!(total > 0)) {
      total = await countPublicPageImages(asset.downloadUrl);
    }
    if (!(total > 0)) {
      throw new Error("SMARTEDU_NO_ASSETS");
    }
    const root = await opfsRoot();
    const opfsName = `mg-book-${Date.now()}`;
    const handle = await root.getFileHandle(opfsName, { create: true });
    const writable = await handle.createWritable();
    let closed = false;
    try {
      if (onProgress) {
        onProgress(0, total, "page");
      }
      const saved = await MindGraphDocExtract.writeStoredZip(
        writable,
        total,
        async (page) => {
          const buffer = await fetchPublicPageImage(asset.downloadUrl, page);
          if (!buffer) {
            return null;
          }
          return {
            name: `page-${String(page).padStart(3, "0")}.jpg`,
            bytes: new Uint8Array(buffer),
          };
        },
        (done) => {
          if (onProgress) {
            onProgress(done, total, "page");
          }
        },
      );
      await writable.close();
      closed = true;
      if (!saved) {
        await root.removeEntry(opfsName);
        throw new Error("SMARTEDU_NO_ASSETS");
      }
      const filename = sanitizeDownloadBasename(asset.title || "pages", ".zip");
      await downloadOpfsZip(root, opfsName, filename);
      return {
        blob: new Blob([]),
        filename,
        alreadySaved: true,
      };
    } catch (err) {
      if (!closed) {
        try {
          await writable.abort();
        } catch {
          try {
            await writable.close();
          } catch {
            /* stream already closed */
          }
        }
      }
      await root.removeEntry(opfsName).catch(() => {
        /* nothing stored */
      });
      throw err;
    }
  }

  async function downloadSmartEduAsset(asset, accessToken, authHeaders, tabId, onProgress) {
    if (asset.localKind === "page-images") {
      return downloadLoadedPageImages(asset, onProgress);
    }
    if (asset.localKind === "m3u8") {
      const blob = await MindGraphDocExtract.downloadHlsAsMp4(asset.downloadUrl, accessToken);
      return {
        blob,
        filename: sanitizeDownloadBasename(asset.title, ".mp4"),
      };
    }
    const attempts = [
      { unit: "ms", credentials: "omit" },
      { unit: "s", credentials: "omit" },
      { unit: "ms", credentials: "include" },
    ];
    let lastStatus = 0;
    let sawSigned = false;
    for (let i = 0; i < attempts.length; i += 1) {
      const attempt = attempts[i];
      const request = await authorizeSmartEduGet(
        asset.downloadUrl,
        accessToken,
        authHeaders,
        attempt.unit,
      );
      if (!request.signed) {
        break;
      }
      sawSigned = true;
      const filename = sanitizeDownloadBasename(asset.title, guessAssetExtension(asset));
      let payload = null;
      try {
        payload = await fetchSmartEduFileInPage(
          tabId,
          request.url,
          request.headers["X-ND-AUTH"],
          attempt.credentials,
        );
      } catch {
        const started = await saveSmartEduFileFromPage(
          tabId,
          request.url,
          request.headers["X-ND-AUTH"],
          filename,
        );
        if (started) {
          return { blob: new Blob([]), filename, alreadySaved: true };
        }
      }
      if (!payload) {
        const res = await fetch(request.url, {
          method: "GET",
          headers: request.headers,
          cache: "no-store",
        });
        if (res.ok) {
          const ext = guessAssetExtension(asset);
          return {
            blob: await res.blob(),
            filename: sanitizeDownloadBasename(asset.title, ext),
          };
        }
        lastStatus = res.status;
        if (lastStatus !== 400 && lastStatus !== 401 && lastStatus !== 403) {
          break;
        }
        continue;
      }
      if (payload && payload.bytes) {
        const ext = guessAssetExtension(asset);
        return {
          blob: new Blob([payload.bytes], { type: "application/pdf" }),
          filename: sanitizeDownloadBasename(asset.title, ext),
        };
      }
      lastStatus = payload && typeof payload.status === "number" ? payload.status : lastStatus;
      if (lastStatus && lastStatus !== 400 && lastStatus !== 401 && lastStatus !== 403) {
        break;
      }
    }
    if (!sawSigned) {
      const request = await authorizeSmartEduGet(asset.downloadUrl, accessToken, authHeaders);
      const res = await fetch(request.url, {
        method: "GET",
        headers: request.headers,
        cache: "no-store",
      });
      if (!res.ok) {
        if (res.status === 401 || res.status === 403) {
          await MindGraphDocExtract.clearSmartEduToken();
        }
        throw new Error(`SmartEdu download HTTP ${res.status} (${asset.title})`);
      }
      const ext = guessAssetExtension(asset);
      return {
        blob: await res.blob(),
        filename: sanitizeDownloadBasename(asset.title, ext),
      };
    }
    if (lastStatus === 401 || lastStatus === 403) {
      await MindGraphDocExtract.clearSmartEduToken();
    }
    throw new Error(`SmartEdu download HTTP ${lastStatus || 403} (${asset.title})`);
  }

  /**
   * @param {Array<object>} assets
   * @param {string | null | undefined} accessToken
   * @param {(done: number, total: number, label: string) => void} [onProgress]
   * @param {number} [tabId]
   * @returns {Promise<Array<{ blob: Blob, filename: string, m3u8Url?: string }>>}
   */
  async function downloadSmartEduAssets(assets, accessToken, onProgress, tabId) {
    const selected = assets.filter((asset) => asset.selected !== false);
    let token = accessToken;
    const needsToken = selected.some((asset) => asset.localKind !== "page-images");
    if (needsToken && typeof MindGraphDocExtract.ensureSmartEduSigningSession === "function") {
      const session = await MindGraphDocExtract.ensureSmartEduSigningSession(tabId, accessToken);
      if (session && session.macKey) {
        token = session.accessToken;
      }
    }
    const authHeaders = MindGraphDocExtract.buildSmartEduAuthHeaders(token);
    const out = [];
    for (let i = 0; i < selected.length; i += 1) {
      const asset = selected[i];
      if (onProgress) {
        onProgress(i, selected.length, asset.title);
      }
      out.push(await downloadSmartEduAsset(asset, token, authHeaders, tabId, onProgress));
    }
    if (onProgress) {
      onProgress(selected.length, selected.length, "done");
    }
    return out;
  }

  MindGraphDocExtract.sanitizeDownloadBasename = sanitizeDownloadBasename;
  MindGraphDocExtract.downloadSmartEduAsset = downloadSmartEduAsset;
  MindGraphDocExtract.downloadSmartEduAssets = downloadSmartEduAssets;
  global.MindGraphDocExtract = MindGraphDocExtract;
})(typeof self !== "undefined" ? self : globalThis);

/**
 * Turn a picked element into an image blob the diagram reader can accept.
 */
(function (global) {
  "use strict";

  const MindGraphCaptureBitmap = global.MindGraphCaptureBitmap || {};
  const geometry = global.MindGraphCaptureGeometry;
  const VISION_MAX_EDGE = 1600;
  const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

  /**
   * @param {Blob} blob
   * @returns {Promise<Blob | null>}
   */
  async function prepareVisionBlob(blob) {
    if (!blob || !blob.size || blob.size > MAX_UPLOAD_BYTES * 2) {
      return null;
    }
    if (typeof createImageBitmap !== "function" || typeof OffscreenCanvas !== "function") {
      return blob.size <= MAX_UPLOAD_BYTES ? blob : null;
    }
    let bitmap;
    try {
      bitmap = await createImageBitmap(blob);
    } catch (err) {
      console.info("[MindGraph] capture decode", err && err.name);
      return blob.size <= MAX_UPLOAD_BYTES ? blob : null;
    }
    try {
      const longEdge = Math.max(bitmap.width, bitmap.height);
      let width = bitmap.width;
      let height = bitmap.height;
      if (longEdge > VISION_MAX_EDGE) {
        if (width >= height) {
          width = VISION_MAX_EDGE;
          height = Math.max(1, Math.round((bitmap.height * VISION_MAX_EDGE) / bitmap.width));
        } else {
          height = VISION_MAX_EDGE;
          width = Math.max(1, Math.round((bitmap.width * VISION_MAX_EDGE) / bitmap.height));
        }
      }
      const canvas = new OffscreenCanvas(width, height);
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        return blob.size <= MAX_UPLOAD_BYTES ? blob : null;
      }
      ctx.drawImage(bitmap, 0, 0, width, height);
      const shrunk = longEdge > VISION_MAX_EDGE;
      const type = !shrunk && blob.type === "image/png" ? "image/png" : "image/jpeg";
      /** @type {{ type: string, quality?: number }} */
      const encoded = { type };
      if (type === "image/jpeg") {
        encoded.quality = 0.85;
      }
      const out = await canvas.convertToBlob(encoded);
      if (!out || !out.size || out.size > MAX_UPLOAD_BYTES) {
        return null;
      }
      return out;
    } finally {
      bitmap.close();
    }
  }

  /**
   * @param {string} dataUrl
   * @returns {Blob | null}
   */
  function dataUrlToBlob(dataUrl) {
    const comma = dataUrl.indexOf(",");
    if (comma < 0) {
      return null;
    }
    const header = dataUrl.slice(0, comma);
    const mimeMatch = /data:(image\/(?:png|jpeg|webp));base64/i.exec(header);
    if (!mimeMatch) {
      return null;
    }
    const binary = atob(dataUrl.slice(comma + 1).replace(/\s/g, ""));
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    return new Blob([bytes], { type: mimeMatch[1].toLowerCase() });
  }

  /**
   * @param {string} url
   * @returns {Promise<Blob | null>}
   */
  async function fetchRemoteImage(url) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const init = global.MindGraphShared.mgatFetchInit({
        method: "GET",
        signal: controller.signal,
        referrerPolicy: "no-referrer",
      });
      const res = await fetch(url, init);
      if (!res.ok) {
        return null;
      }
      const type = (res.headers.get("content-type") || "").split(";")[0].trim().toLowerCase();
      const blob = await res.blob();
      if (!blob.size) {
        return null;
      }
      if (type === "image/jpeg" || type === "image/jpg" || type === "image/png" || type === "image/webp") {
        return blob;
      }
      if (type && type !== "application/octet-stream" && type !== "binary/octet-stream") {
        return null;
      }
      const header = new Uint8Array(await blob.slice(0, 16).arrayBuffer());
      const sniffed = geometry.sniffedImageMime(header);
      if (!sniffed) {
        return null;
      }
      return new Blob([await blob.arrayBuffer()], { type: sniffed });
    } catch (err) {
      console.info("[MindGraph] capture image fetch failed", err && err.name);
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * @param {number} tabId
   * @param {{ x: number, y: number, width: number, height: number }} visible
   * @param {{ width: number, height: number }} viewport
   * @returns {Promise<Blob | null>}
   */
  async function cropVisibleTab(tabId, visible, viewport) {
    const tab = await chrome.tabs.get(tabId);
    const dataUrl = await chrome.tabs.captureVisibleTab(tab.windowId, { format: "png" });
    const blob = await (await fetch(dataUrl)).blob();
    const bitmap = await createImageBitmap(blob);
    try {
      const crop = geometry.cropSourceRect(
        visible,
        bitmap.width,
        bitmap.height,
        viewport.width,
        viewport.height,
      );
      if (!crop) {
        return null;
      }
      const canvas = new OffscreenCanvas(crop.sw, crop.sh);
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        return null;
      }
      ctx.drawImage(bitmap, crop.sx, crop.sy, crop.sw, crop.sh, 0, 0, crop.sw, crop.sh);
      return await canvas.convertToBlob({ type: "image/png" });
    } finally {
      bitmap.close();
    }
  }

  /**
   * @param {string} url
   * @param {{ width?: number, height?: number } | null | undefined} box
   * @returns {Promise<Blob | null>}
   */
  async function preparedRemoteImage(url, box) {
    const fetched = await fetchRemoteImage(url);
    if (!fetched || !geometry.remoteImageCoversBox(fetched.size, box && box.width, box && box.height)) {
      return null;
    }
    return prepareVisionBlob(fetched);
  }

  /**
   * Avatars stay on the file the page loaded. A diagram-sized box may ask for the original.
   * @param {{ width?: number, height?: number } | null | undefined} box
   * @returns {boolean}
   */
  function boxWantsOriginal(box) {
    if (!box) {
      return true;
    }
    const width = Number(box.width);
    const height = Number(box.height);
    if (!Number.isFinite(width) || !Number.isFinite(height)) {
      return true;
    }
    return width >= 80 || height >= 80;
  }

  /**
   * @param {number} tabId
   * @param {object} pick
   * @returns {Promise<{ blob?: Blob, error?: string }>}
   */
  async function acquireCaptureBlob(tabId, pick) {
    const remote = geometry.acceptedRemoteImageUrl(pick.imageUrl);
    const box = pick && pick.rect;
    if (remote) {
      const upgraded = boxWantsOriginal(box) ? geometry.upgradeCaptureImageUrl(remote) : remote;
      const primary = upgraded || remote;
      let prepared = await preparedRemoteImage(primary, box);
      if (!prepared && primary !== remote) {
        prepared = await preparedRemoteImage(remote, box);
      }
      if (prepared) {
        return { blob: prepared };
      }
    }
    const dataUrl = geometry.acceptedImageDataUrl(pick.imageDataUrl);
    if (dataUrl) {
      const decoded = dataUrlToBlob(dataUrl);
      if (decoded) {
        const prepared = await prepareVisionBlob(decoded);
        if (prepared) {
          return { blob: prepared };
        }
      }
    }
    const rect = geometry.finiteBox(pick.rect);
    const viewport = geometry.finiteViewport(pick.viewport);
    if (!rect || !viewport) {
      return { error: "captureElementTooSmall" };
    }
    const visible = geometry.intersectViewport(rect, viewport);
    if (!visible) {
      return { error: "captureElementTooSmall" };
    }
    const cropped = await cropVisibleTab(tabId, visible, viewport);
    if (!cropped) {
      return { error: "captureNoImage" };
    }
    const prepared = await prepareVisionBlob(cropped);
    if (!prepared) {
      return { error: "captureNoImage" };
    }
    return { blob: prepared };
  }


  MindGraphCaptureBitmap.acquireCaptureBlob = acquireCaptureBlob;
  global.MindGraphCaptureBitmap = MindGraphCaptureBitmap;
})(typeof self !== "undefined" ? self : globalThis);

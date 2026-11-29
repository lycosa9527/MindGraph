/**
 * Pure helpers for the page-diagram clipper.
 * The blue box is viewport CSS pixels. The screenshot is device pixels.
 */
(function (global) {
  "use strict";

  const MindGraphCaptureGeometry = global.MindGraphCaptureGeometry || {};

  const MIN_VISIBLE_PX = 8;
  const MAX_BOX_PX = 20000;
  const MAX_IMAGE_URL_LEN = 4096;

  /**
   * @param {unknown} value
   * @returns {number | null}
   */
  function finiteNumber(value) {
    const number = typeof value === "number" ? value : Number(value);
    if (!Number.isFinite(number)) {
      return null;
    }
    return number;
  }

  /**
   * @param {unknown} raw
   * @returns {{ x: number, y: number, width: number, height: number } | null}
   */
  function finiteBox(raw) {
    if (!raw || typeof raw !== "object") {
      return null;
    }
    const box = /** @type {{ x?: unknown, y?: unknown, width?: unknown, height?: unknown }} */ (raw);
    const x = finiteNumber(box.x);
    const y = finiteNumber(box.y);
    const width = finiteNumber(box.width);
    const height = finiteNumber(box.height);
    if (x == null || y == null || width == null || height == null) {
      return null;
    }
    if (width < MIN_VISIBLE_PX || height < MIN_VISIBLE_PX) {
      return null;
    }
    if (width > MAX_BOX_PX || height > MAX_BOX_PX) {
      return null;
    }
    return { x, y, width, height };
  }

  /**
   * @param {unknown} raw
   * @returns {{ width: number, height: number } | null}
   */
  function finiteViewport(raw) {
    if (!raw || typeof raw !== "object") {
      return null;
    }
    const viewport = /** @type {{ width?: unknown, height?: unknown }} */ (raw);
    const width = finiteNumber(viewport.width);
    const height = finiteNumber(viewport.height);
    if (width == null || height == null) {
      return null;
    }
    if (width < 1 || height < 1 || width > MAX_BOX_PX || height > MAX_BOX_PX) {
      return null;
    }
    return { width, height };
  }

  /**
   * Visible part of a CSS box inside the viewport.
   * @param {{ x: number, y: number, width: number, height: number }} rect
   * @param {{ width: number, height: number }} viewport
   * @returns {{ x: number, y: number, width: number, height: number } | null}
   */
  function intersectViewport(rect, viewport) {
    const x1 = Math.max(0, rect.x);
    const y1 = Math.max(0, rect.y);
    const x2 = Math.min(viewport.width, rect.x + rect.width);
    const y2 = Math.min(viewport.height, rect.y + rect.height);
    const width = x2 - x1;
    const height = y2 - y1;
    if (width < MIN_VISIBLE_PX || height < MIN_VISIBLE_PX) {
      return null;
    }
    return { x: x1, y: y1, width, height };
  }

  /**
   * Map a viewport CSS box onto screenshot pixels.
   * @param {{ x: number, y: number, width: number, height: number }} visible
   * @param {number} bitmapWidth
   * @param {number} bitmapHeight
   * @param {number} viewportWidth
   * @param {number} viewportHeight
   * @returns {{ sx: number, sy: number, sw: number, sh: number } | null}
   */
  function cropSourceRect(visible, bitmapWidth, bitmapHeight, viewportWidth, viewportHeight) {
    if (viewportWidth < 1 || viewportHeight < 1 || bitmapWidth < 1 || bitmapHeight < 1) {
      return null;
    }
    const scaleX = bitmapWidth / viewportWidth;
    const scaleY = bitmapHeight / viewportHeight;
    const sx = Math.max(0, Math.round(visible.x * scaleX));
    const sy = Math.max(0, Math.round(visible.y * scaleY));
    const sw = Math.min(bitmapWidth - sx, Math.max(1, Math.round(visible.width * scaleX)));
    const sh = Math.min(bitmapHeight - sy, Math.max(1, Math.round(visible.height * scaleY)));
    if (sw < MIN_VISIBLE_PX || sh < MIN_VISIBLE_PX) {
      return null;
    }
    return { sx, sy, sw, sh };
  }

  /**
   * A few-kilobyte download is not the diagram when the clicked box is large.
   * WeChat's hotlink stand-in is about 2KB for a full-width picture.
   * @param {unknown} byteSize
   * @param {unknown} width
   * @param {unknown} height
   * @returns {boolean}
   */
  function remoteImageCoversBox(byteSize, width, height) {
    const size = finiteNumber(byteSize);
    if (size == null || size < 1) {
      return false;
    }
    if (size >= 4096) {
      return true;
    }
    const boxWidth = finiteNumber(width);
    const boxHeight = finiteNumber(height);
    if (boxWidth == null || boxHeight == null) {
      return size >= 256;
    }
    return boxWidth * boxHeight <= 40000;
  }

  /**
   * http(s) image address the service worker may fetch. Anything else is ignored.
   * @param {unknown} raw
   * @returns {string | null}
   */
  function acceptedRemoteImageUrl(raw) {
    if (typeof raw !== "string") {
      return null;
    }
    const text = raw.trim();
    if (!text || text.length > MAX_IMAGE_URL_LEN) {
      return null;
    }
    let url;
    try {
      url = new URL(text);
    } catch {
      return null;
    }
    if (url.protocol !== "http:" && url.protocol !== "https:") {
      return null;
    }
    return url.href;
  }

  /**
   * @param {string} host
   * @param {string} suffix
   * @returns {boolean}
   */
  function hostEndsWith(host, suffix) {
    return host === suffix || host.endsWith(`.${suffix}`);
  }

  /**
   * Ask the CDN for the original file when the page only exposed a resized one.
   * The same address comes back unchanged, so applying this twice is safe.
   * @param {unknown} raw
   * @returns {string}
   */
  function upgradeCaptureImageUrl(raw) {
    const accepted = acceptedRemoteImageUrl(raw);
    if (!accepted) {
      return "";
    }
    const url = new URL(accepted);
    const host = url.hostname.toLowerCase();
    if (hostEndsWith(host, "zhimg.com")) {
      const nextPath = url.pathname.replace(
        /((?:v2-)?[0-9a-f]{8,})_[0-9a-z]+\.(jpe?g|png|webp|gif)$/i,
        "$1_r.$2",
      );
      if (nextPath !== url.pathname) {
        url.pathname = nextPath;
        url.search = "";
        return url.href;
      }
      return accepted;
    }
    if (hostEndsWith(host, "mmbiz.qpic.cn") || hostEndsWith(host, "mmbiz.qlogo.cn")) {
      const fmt = (url.searchParams.get("wx_fmt") || "").toLowerCase();
      url.search = "";
      if (/^(png|jpe?g|webp|gif)$/.test(fmt)) {
        url.searchParams.set("wx_fmt", fmt);
      }
      return url.href;
    }
    if (hostEndsWith(host, "xhscdn.com") || hostEndsWith(host, "xiaohongshu.com")) {
      if (/imageView2/i.test(url.search)) {
        url.search = "";
        return url.href;
      }
    }
    return accepted;
  }

  /**
   * Largest http(s) candidate in a srcset. Width descriptors beat density ones.
   * Commas inside a URL are kept; only a comma before the next http URL splits.
   * @param {unknown} srcset
   * @returns {string}
   */
  function largestSrcsetUrl(srcset) {
    if (typeof srcset !== "string" || !srcset.trim()) {
      return "";
    }
    let bestWidthUrl = "";
    let bestWidth = -1;
    let bestDensityUrl = "";
    let bestDensity = -1;
    const chunks = srcset.split(/,(?=\s*https?:)/);
    for (const chunk of chunks) {
      const match = /^(https?:\/\/\S+?)(?:\s+(\d+(?:\.\d+)?)([wx]))?\s*$/i.exec(chunk.trim());
      if (!match) {
        continue;
      }
      const candidate = acceptedRemoteImageUrl(match[1]);
      if (!candidate) {
        continue;
      }
      if (!match[2]) {
        if (bestDensity < 1) {
          bestDensity = 1;
          bestDensityUrl = candidate;
        }
        continue;
      }
      const amount = Number(match[2]);
      if (match[3].toLowerCase() === "w") {
        if (amount > bestWidth) {
          bestWidth = amount;
          bestWidthUrl = candidate;
        }
      } else if (amount > bestDensity) {
        bestDensity = amount;
        bestDensityUrl = candidate;
      }
    }
    return bestWidthUrl || bestDensityUrl;
  }

  /**
   * @param {Uint8Array | ArrayLike<number> | null | undefined} bytes
   * @returns {string}
   */
  function sniffedImageMime(bytes) {
    if (!bytes || bytes.length < 12) {
      return "";
    }
    if (bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) {
      return "image/png";
    }
    if (bytes[0] === 0xff && bytes[1] === 0xd8) {
      return "image/jpeg";
    }
    if (
      bytes[0] === 0x52 &&
      bytes[1] === 0x49 &&
      bytes[2] === 0x46 &&
      bytes[3] === 0x46 &&
      bytes[8] === 0x57 &&
      bytes[9] === 0x45 &&
      bytes[10] === 0x42 &&
      bytes[11] === 0x50
    ) {
      return "image/webp";
    }
    return "";
  }

  /**
   * Small canvas export. Large data URLs fall back to a tab screenshot.
   * @param {unknown} raw
   * @returns {string | null}
   */
  function acceptedImageDataUrl(raw) {
    if (typeof raw !== "string") {
      return null;
    }
    if (!raw || raw.length > 6 * 1024 * 1024) {
      return null;
    }
    if (!/^data:image\/(png|jpeg|webp);base64,[a-z0-9+/=\s]+$/i.test(raw)) {
      return null;
    }
    return raw;
  }

  /** Ordered labels shown in the capture tab while an import is running. */
  const CAPTURE_PROGRESS_STAGES = ["selected", "reading", "sending", "recognizing"];

  const CAPTURE_STAGE_MESSAGE_KEYS = {
    selected: "captureStageSelected",
    reading: "captureStageReading",
    sending: "captureStageSending",
    recognizing: "captureStageRecognizing",
  };

  const CAPTURE_STAGE_PERCENT = {
    selected: 18,
    reading: 42,
    sending: 68,
    recognizing: 88,
    done: 100,
    error: 100,
  };

  /**
   * @param {unknown} stage
   * @returns {number}
   */
  function captureStagePercent(stage) {
    if (typeof stage !== "string" || !Object.prototype.hasOwnProperty.call(CAPTURE_STAGE_PERCENT, stage)) {
      return 0;
    }
    return CAPTURE_STAGE_PERCENT[stage];
  }

  /**
   * The popup should open on Capture while a clip is in progress, or when the
   * fallback window was opened with ?capture=1.
   * @param {unknown} progress
   * @param {boolean} queryCapture
   * @returns {boolean}
   */
  function shouldFocusCaptureTab(progress, queryCapture) {
    if (queryCapture) {
      return true;
    }
    if (!progress || typeof progress !== "object") {
      return false;
    }
    return /** @type {{ active?: unknown }} */ (progress).active === true;
  }

  MindGraphCaptureGeometry.CAPTURE_PROGRESS_STORAGE_KEY = "mindgraphCaptureProgress";
  MindGraphCaptureGeometry.CAPTURE_PROGRESS_STAGES = CAPTURE_PROGRESS_STAGES;
  MindGraphCaptureGeometry.CAPTURE_STAGE_MESSAGE_KEYS = CAPTURE_STAGE_MESSAGE_KEYS;
  MindGraphCaptureGeometry.captureStagePercent = captureStagePercent;
  MindGraphCaptureGeometry.shouldFocusCaptureTab = shouldFocusCaptureTab;
  MindGraphCaptureGeometry.finiteBox = finiteBox;
  MindGraphCaptureGeometry.finiteViewport = finiteViewport;
  MindGraphCaptureGeometry.intersectViewport = intersectViewport;
  MindGraphCaptureGeometry.cropSourceRect = cropSourceRect;
  MindGraphCaptureGeometry.remoteImageCoversBox = remoteImageCoversBox;
  MindGraphCaptureGeometry.acceptedRemoteImageUrl = acceptedRemoteImageUrl;
  MindGraphCaptureGeometry.upgradeCaptureImageUrl = upgradeCaptureImageUrl;
  MindGraphCaptureGeometry.largestSrcsetUrl = largestSrcsetUrl;
  MindGraphCaptureGeometry.sniffedImageMime = sniffedImageMime;
  MindGraphCaptureGeometry.acceptedImageDataUrl = acceptedImageDataUrl;
  MindGraphCaptureGeometry.CAPTURE_RESULT_STORAGE_KEY = "mindgraphCaptureResult";
  global.MindGraphCaptureGeometry = MindGraphCaptureGeometry;
})(typeof self !== "undefined" ? self : globalThis);

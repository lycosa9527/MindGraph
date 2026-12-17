/**
 * On-page element picker. Injected on demand.
 * A red box follows the element under the cursor. A click is the clip source.
 */
(function () {
  "use strict";

  if (globalThis.__mindgraphCaptureInstalled) {
    return;
  }
  globalThis.__mindgraphCaptureInstalled = true;

  const HOST_ID = "mindgraph-capture-host";
  const INK = "#0a0a0a";
  const SURFACE = "#ffffff";
  const ACCENT = "#b91c1c";
  const FONT = '"Helvetica Neue", Helvetica, Arial, sans-serif';

  /**
   * Black pill used by the capture bar and the result toast.
   * @param {string} selector
   * @returns {string}
   */
  function pillCss(selector) {
    return [
      `${selector} {`,
      "  position: fixed; top: 12px; left: 50%; transform: translateX(-50%);",
      "  max-width: min(440px, calc(100vw - 24px));",
      "  display: flex; align-items: center; gap: 10px;",
      `  background: ${INK}; color: ${SURFACE};`,
      `  font: 13px/1.4 ${FONT};`,
      "  padding: 8px 8px 8px 14px; border-radius: 999px;",
      "  box-shadow: 0 8px 24px rgba(10, 10, 10, 0.18);",
      "}",
    ].join("");
  }

  /** @type {HTMLElement | null} */
  let host = null;
  /** @type {ShadowRoot | null} */
  let shadow = null;
  let session = 0;
  /** @type {{ hint: string, cancel: string, importing: string }} */
  let copy = {
    hint: "Click a mind map, or a picture with text. Esc cancels.",
    cancel: "Cancel",
    importing: "Importing into your library…",
  };

  function removeHost() {
    session += 1;
    if (host && host.parentNode) {
      host.parentNode.removeChild(host);
    }
    host = null;
    shadow = null;
    document.removeEventListener("keydown", onKeyDown, true);
  }

  /**
   * @param {KeyboardEvent} event
   */
  function onKeyDown(event) {
    if (event.key !== "Escape") {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    removeHost();
  }

  /**
   * @param {number} x
   * @param {number} y
   * @returns {Element | null}
   */
  function elementAt(x, y) {
    if (!host) {
      return null;
    }
    host.style.pointerEvents = "none";
    const stack = document.elementsFromPoint(x, y);
    host.style.pointerEvents = "auto";
    for (const node of stack) {
      if (node === host || node.nodeType !== 1) {
        continue;
      }
      return /** @type {Element} */ (node);
    }
    return null;
  }

  const LAZY_IMAGE_ATTRS = ["data-src", "data-original", "data-actualsrc", "data-lazy-src", "data-url"];

  /**
   * @param {string | null | undefined} value
   * @returns {string}
   */
  function httpImageUrl(value) {
    if (typeof value !== "string") {
      return "";
    }
    const text = value.trim();
    if (!text.startsWith("http://") && !text.startsWith("https://")) {
      return "";
    }
    if (text.length > 4096) {
      return "";
    }
    return text;
  }

  /**
   * @param {HTMLImageElement} img
   * @returns {string}
   */
  function lazyImageUrl(img) {
    for (const name of LAZY_IMAGE_ATTRS) {
      const url = httpImageUrl(img.getAttribute(name));
      if (url) {
        return url;
      }
    }
    return "";
  }

  /**
   * @param {Element} el
   * @param {number} x
   * @param {number} y
   * @returns {boolean}
   */
  function mediaContainsPoint(el, x, y) {
    const rect = el.getBoundingClientRect();
    if (rect.width < 32 || rect.height < 32) {
      return false;
    }
    return x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom;
  }

  /**
   * @param {Element} el
   * @returns {boolean}
   */
  function isMediaElement(el) {
    return el instanceof HTMLImageElement || el instanceof HTMLCanvasElement || el instanceof SVGElement;
  }

  /**
   * Prefer the picture under the cursor when the hit target is a wrapper.
   * Stop before a full-article container, so a text click stays on that text.
   * @param {Element | null} el
   * @param {number} x
   * @param {number} y
   * @returns {Element | null}
   */
  function clipElement(el, x, y) {
    let node = el;
    for (let depth = 0; depth < 8 && node && node !== document.body && node !== document.documentElement; depth += 1) {
      if (isMediaElement(node) && mediaContainsPoint(node, x, y)) {
        return node;
      }
      const nested = node.querySelectorAll("img, canvas, svg");
      for (const media of nested) {
        if (mediaContainsPoint(media, x, y)) {
          return media;
        }
      }
      const rect = node.getBoundingClientRect();
      if (rect.height > window.innerHeight * 2 && rect.width > window.innerWidth * 0.7) {
        break;
      }
      node = node.parentElement;
    }
    return el;
  }

  /**
   * @param {Element} el
   * @returns {{ imageUrl?: string, imageDataUrl?: string }}
   */
  function imageSource(el) {
    if (el instanceof HTMLImageElement) {
      const lazy = lazyImageUrl(el);
      const current = httpImageUrl(el.currentSrc || "");
      const src = httpImageUrl(el.src || "");
      const geometryApi = globalThis.MindGraphCaptureGeometry;
      const fromSet =
        geometryApi && typeof geometryApi.largestSrcsetUrl === "function"
          ? httpImageUrl(geometryApi.largestSrcsetUrl(el.getAttribute("srcset") || ""))
          : "";
      const paintedTiny = el.naturalWidth > 0 && el.naturalWidth <= 2 && el.naturalHeight <= 2;
      if (lazy && (paintedTiny || !current)) {
        return { imageUrl: lazy };
      }
      if (fromSet) {
        return { imageUrl: fromSet };
      }
      if (current) {
        return { imageUrl: current };
      }
      if (src) {
        return { imageUrl: src };
      }
      return {};
    }
    if (el instanceof HTMLCanvasElement) {
      try {
        const data = el.toDataURL("image/png");
        if (data && data.startsWith("data:image/png") && data.length < 6 * 1024 * 1024) {
          return { imageDataUrl: data };
        }
      } catch {
        /* Tainted canvas: the screenshot of the box is the source. */
      }
      return {};
    }
    const bg = window.getComputedStyle(el).backgroundImage || "";
    const match = /url\((['"]?)(https?:\/\/[^'")]+)\1\)/.exec(bg);
    if (match && match[2]) {
      return { imageUrl: match[2] };
    }
    return {};
  }

  /**
   * @param {string} value
   * @returns {string}
   */
  function httpUrl(value) {
    const text = typeof value === "string" ? value.trim() : "";
    if (text.startsWith("https://") || text.startsWith("http://")) {
      return text.slice(0, 2000);
    }
    return "";
  }

  /**
   * @param {Element} el
   * @returns {{ kind: string, poster: string, resourceKey: string, frameUrl: string }}
   */
  function viewOf(el) {
    const target = globalThis.MindGraphSeminarTarget;
    if (
      !target
      || typeof target.classifySeminarView !== "function"
      || typeof target.collectSeminarViewFacts !== "function"
    ) {
      return { kind: "", poster: "", resourceKey: "", frameUrl: "" };
    }
    return target.classifySeminarView(target.collectSeminarViewFacts(el));
  }

  /**
   * @returns {string}
   */
  function exerciseTitle() {
    try {
      const params = new URL(location.href).searchParams;
      const topic = params.get("topicName") || "";
      const paper = params.get("title") || "";
      if (topic && paper) {
        return `${paper} · ${topic}`.slice(0, 200);
      }
      return (topic || paper || lessonHeading()).slice(0, 200);
    } catch {
      return lessonHeading();
    }
  }

  function lessonHeading() {
    const headings = document.querySelectorAll("h1");
    for (let index = 0; index < headings.length; index += 1) {
      const text = headings[index].textContent ? headings[index].textContent.replace(/\s+/g, " ").trim() : "";
      if (text && text.length <= 80 && !text.includes("智慧教育平台")) {
        return text;
      }
    }
    return (document.title || "").trim().slice(0, 200);
  }

  /**
   * @param {Element} el
   * @returns {object | null}
   */
  function buildPayload(el) {
    const rect = el.getBoundingClientRect();
    if (rect.width < 8 || rect.height < 8) {
      return null;
    }
    const source = imageSource(el);
    const media = viewOf(el);
    const pageUrl = String(location.href || "").slice(0, 2000);
    let title = (document.title || "").trim().slice(0, 200);
    if (media.kind === "video") {
      title = lessonHeading();
    } else if (media.kind === "question") {
      title = exerciseTitle();
    }
    const poster = media.kind === "video" ? (media.poster || httpUrl(source.imageUrl || "")) : "";
    return {
      type: "DIAGRAM_CAPTURE_PICKED",
      rect: { x: rect.x, y: rect.y, width: rect.width, height: rect.height },
      viewport: { width: window.innerWidth, height: window.innerHeight },
      imageUrl: source.imageUrl || "",
      imageDataUrl: source.imageDataUrl || "",
      pageUrl,
      pageTitle: title,
      tagName: (el.tagName || "").toLowerCase().slice(0, 32),
      mediaKind: media.kind,
      posterUrl: poster,
      resourceKey: media.resourceKey || "",
      frameUrl: String(media.frameUrl || "").slice(0, 2000),
      questionId: media.kind === "question" ? String(media.resourceKey || "") : "",
      questionText: media.kind === "question" ? String(media.questionText || "").slice(0, 8000) : "",
    };
  }

  /**
   * @param {string} text
   * @param {string} url
   * @param {string} openLabel
   */
  function showToast(text, url, openLabel) {
    removeHost();
    const toastHost = document.createElement("div");
    toastHost.id = HOST_ID;
    toastHost.style.cssText = "all: initial; position: fixed; z-index: 2147483646;";
    const root = toastHost.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = [
      pillCss(".toast"),
      "a { color: #fff; font-weight: 600; text-decoration: underline; text-underline-offset: 2px; }",
    ].join("");
    const bar = document.createElement("div");
    bar.className = "toast";
    bar.textContent = text;
    if (url && openLabel) {
      const link = document.createElement("a");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = openLabel;
      bar.appendChild(link);
    }
    root.appendChild(style);
    root.appendChild(bar);
    document.documentElement.appendChild(toastHost);
    host = toastHost;
    const mine = session;
    window.setTimeout(() => {
      if (mine === session) {
        removeHost();
      }
    }, url ? 8000 : 5000);
  }

  /**
   * @param {Element | null} node
   * @returns {Element | null}
   */
  function scrollableAncestor(node) {
    let current = node instanceof Element ? node : null;
    while (current && current !== document.body && current !== document.documentElement) {
      const style = window.getComputedStyle(current);
      const overflow = `${style.overflow}${style.overflowY}${style.overflowX}`;
      const canScroll =
        (overflow.includes("auto") || overflow.includes("scroll")) &&
        (current.scrollHeight > current.clientHeight + 1 || current.scrollWidth > current.clientWidth + 1);
      if (canScroll) {
        return current;
      }
      current = current.parentElement;
    }
    return document.scrollingElement;
  }

  /**
   * @param {Element} el
   * @param {HTMLElement} box
   * @param {HTMLElement} tag
   */
  function placeBox(el, box, tag) {
    const rect = el.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) {
      box.style.display = "none";
      return;
    }
    box.style.display = "block";
    box.style.left = `${rect.left}px`;
    box.style.top = `${rect.top}px`;
    box.style.width = `${rect.width}px`;
    box.style.height = `${rect.height}px`;
    tag.textContent = (el.tagName || "").toLowerCase();
  }

  /**
   * @param {{ hint?: string, cancel?: string, importing?: string }} next
   */
  function arm(next) {
    removeHost();
    copy = {
      hint: next && next.hint ? String(next.hint) : copy.hint,
      cancel: next && next.cancel ? String(next.cancel) : copy.cancel,
      importing: next && next.importing ? String(next.importing) : copy.importing,
    };
    host = document.createElement("div");
    host.id = HOST_ID;
    host.style.cssText = "all: initial; position: fixed; inset: 0; z-index: 2147483646;";
    shadow = host.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = [
      ".overlay { position: fixed; inset: 0; cursor: crosshair; }",
      ".box {",
      "  position: absolute; display: none; box-sizing: border-box; pointer-events: none;",
      `  border: 2px solid ${ACCENT}; background: rgba(185, 28, 28, 0.12);`,
      "}",
      ".tag {",
      "  position: absolute; left: 0; top: 0; transform: translateY(-100%);",
      `  background: ${ACCENT}; color: ${SURFACE}; font: 11px/1.3 ${FONT};`,
      "  padding: 1px 5px;",
      "}",
      pillCss(".bar"),
      ".bar { z-index: 2; }",
      "button {",
      `  border: 0; border-radius: 999px; background: ${SURFACE}; color: ${INK};`,
      "  font: inherit; font-weight: 600; padding: 4px 12px; cursor: pointer;",
      "}",
    ].join("");
    const overlay = document.createElement("div");
    overlay.className = "overlay";
    const box = document.createElement("div");
    box.className = "box";
    const tag = document.createElement("div");
    tag.className = "tag";
    box.appendChild(tag);
    const bar = document.createElement("div");
    bar.className = "bar";
    const hint = document.createElement("span");
    hint.textContent = copy.hint;
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.textContent = copy.cancel;
    cancel.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      removeHost();
    });
    bar.appendChild(hint);
    bar.appendChild(cancel);
    shadow.appendChild(style);
    shadow.appendChild(overlay);
    shadow.appendChild(box);
    shadow.appendChild(bar);
    document.documentElement.appendChild(host);
    document.addEventListener("keydown", onKeyDown, true);

    overlay.addEventListener("pointermove", (event) => {
      const el = elementAt(event.clientX, event.clientY);
      if (!el) {
        box.style.display = "none";
        return;
      }
      placeBox(el, box, tag);
    });
    overlay.addEventListener(
      "wheel",
      (event) => {
        const el = elementAt(event.clientX, event.clientY);
        const scroller = scrollableAncestor(el);
        if (scroller) {
          scroller.scrollBy({ left: event.deltaX, top: event.deltaY });
        }
        event.preventDefault();
      },
      { passive: false },
    );
    overlay.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      const el = clipElement(elementAt(event.clientX, event.clientY), event.clientX, event.clientY);
      if (!el) {
        return;
      }
      const payload = buildPayload(el);
      if (!payload) {
        return;
      }
      removeHost();
      window.requestAnimationFrame(() => {
        window.requestAnimationFrame(() => {
          chrome.runtime.sendMessage(payload, () => {
            void chrome.runtime.lastError;
          });
        });
      });
    });
  }

  chrome.runtime.onMessage.addListener((msg) => {
    if (!msg || typeof msg.type !== "string") {
      return;
    }
    if (msg.type === "MINDGRAPH_CAPTURE_ARM") {
      arm(msg.copy || {});
      return;
    }
    if (msg.type === "MINDGRAPH_CAPTURE_STATUS") {
      const text = typeof msg.message === "string" ? msg.message : copy.importing;
      const url = typeof msg.url === "string" ? msg.url : "";
      const openLabel = typeof msg.openLabel === "string" ? msg.openLabel : "";
      showToast(text, url, openLabel);
    }
  });
})();

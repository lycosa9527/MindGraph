/**
 * Decide what a seminar pick is: a lesson film, or one courseware file.
 * The page picker collects URLs and labels. This file makes the decision.
 */
(function (global) {
  "use strict";

  const MindGraphSeminarTarget = global.MindGraphSeminarTarget || {};
  const DOCUMENT_KEYS = {
    coursewares: true,
    lesson_plandesign: true,
    learning_task: true,
  };

  /**
   * @param {string} url
   * @returns {string}
   */
  function unfolded(url) {
    let text = String(url || "").trim();
    for (let pass = 0; pass < 2 && text; pass += 1) {
      try {
        const next = decodeURIComponent(text);
        if (next === text) {
          break;
        }
        text = next;
      } catch {
        break;
      }
    }
    return text.toLowerCase();
  }

  /**
   * @param {string} url
   * @returns {"coursewares" | "lesson_plandesign" | "learning_task" | "video" | "document" | ""}
   */
  function resourceKeyFromUrl(url) {
    const text = unfolded(url);
    if (!text) {
      return "";
    }
    if (text.includes("/coursewares/")) {
      return "coursewares";
    }
    if (text.includes("/lesson_plandesign/")) {
      return "lesson_plandesign";
    }
    if (text.includes("/task_list/")) {
      return "learning_task";
    }
    if (text.includes("/video_courses/") || text.includes("/videos/")) {
      return "video";
    }
    if (/\.pdf(?:$|\?)/.test(text) || text.includes("pdf.pdf") || text.includes("viewer.html")) {
      return "document";
    }
    if (/\.(?:pptx?|docx?|xlsx?)(?:$|\?)/.test(text)) {
      return "document";
    }
    return "";
  }

  /**
   * @param {string} text
   * @returns {"coursewares" | "lesson_plandesign" | "learning_task" | "video" | ""}
   */
  function labelResourceKey(text) {
    const value = String(text || "").replace(/\s+/g, "");
    if (!value || value.length > 12) {
      return "";
    }
    if (value === "课件" || value === "教学课件") {
      return "coursewares";
    }
    if (value === "教学设计" || value === "教案") {
      return "lesson_plandesign";
    }
    if (value === "学习任务单" || value === "任务单") {
      return "learning_task";
    }
    if (value === "视频" || value === "视频课程" || value === "微课") {
      return "video";
    }
    return "";
  }

  /**
   * @param {string[]} urls
   * @returns {{ resourceKey: string, frameUrl: string } | null}
   */
  function documentFromUrls(urls) {
    const list = Array.isArray(urls) ? urls : [];
    for (let index = 0; index < list.length; index += 1) {
      const key = resourceKeyFromUrl(list[index]);
      if (DOCUMENT_KEYS[key]) {
        return { resourceKey: key, frameUrl: String(list[index] || "") };
      }
    }
    for (let index = 0; index < list.length; index += 1) {
      if (resourceKeyFromUrl(list[index]) === "document") {
        return { resourceKey: "", frameUrl: String(list[index] || "") };
      }
    }
    return null;
  }

  /**
   * One viewer shell should name a single courseware file, not the whole lesson.
   * @param {string[]} urls
   * @returns {{ resourceKey: string, frameUrl: string } | null}
   */
  function documentFromShell(urls) {
    const list = Array.isArray(urls) ? urls : [];
    let key = "";
    let frameUrl = "";
    for (let index = 0; index < list.length; index += 1) {
      const found = resourceKeyFromUrl(list[index]);
      if (!found || found === "video") {
        continue;
      }
      const normalized = found === "document" ? "document" : found;
      if (key && key !== normalized) {
        return null;
      }
      key = normalized;
      frameUrl = frameUrl || String(list[index] || "");
    }
    if (!key) {
      return null;
    }
    return { resourceKey: key === "document" ? "" : key, frameUrl };
  }

  /**
   * @param {string[]} labels
   * @returns {string}
   */
  function keyFromLabels(labels) {
    const list = Array.isArray(labels) ? labels : [];
    for (let index = 0; index < list.length; index += 1) {
      const key = labelResourceKey(list[index]);
      if (DOCUMENT_KEYS[key]) {
        return key;
      }
    }
    return "";
  }

  /**
   * @param {object | null | undefined} facts
   * @returns {{ kind: string, poster: string, resourceKey: string, frameUrl: string }}
   */
  /**
   * @param {Element} el
   * @returns {{ questionId: string, questionText: string }}
   */
  function questionOnElement(el) {
    const found = { questionId: "", questionText: "" };
    let node = el;
    for (let depth = 0; depth < 10 && node && node !== document.body; depth += 1) {
      const className = typeof node.className === "string" ? node.className : "";
      const marked = /question_player-container|question_item|question-item/.test(className);
      if (marked) {
        const rawId = String(node.id || "").trim();
        const questionId = /^[0-9a-f]{8}-[0-9a-f-]{8,}$/i.test(rawId) ? rawId : "";
        const text = node.innerText ? node.innerText.replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim() : "";
        if (/question_player-container/.test(className)) {
          return { questionId, questionText: text.slice(0, 8000) };
        }
        if (text.length > found.questionText.length) {
          found.questionId = questionId || found.questionId;
          found.questionText = text.slice(0, 8000);
        }
      }
      node = node.parentElement;
    }
    return found;
  }

  function classifySeminarView(facts) {
    const empty = { kind: "", poster: "", resourceKey: "", frameUrl: "", questionText: "" };
    const source = facts || {};
    const questionText = String(source.questionText || "").trim();
    const questionId = String(source.questionId || "").trim();
    if (questionId || questionText.length >= 12) {
      return { kind: "question", poster: "", resourceKey: questionId, frameUrl: "", questionText: questionText.slice(0, 8000) };
    }
    const poster = String(source.poster || "");
    const covering = documentFromUrls(source.urls);
    if (covering) {
      return { kind: "document", poster: "", resourceKey: covering.resourceKey, frameUrl: covering.frameUrl };
    }
    const urls = Array.isArray(source.urls) ? source.urls : [];
    for (let index = 0; index < urls.length; index += 1) {
      if (resourceKeyFromUrl(urls[index]) === "video") {
        return { kind: "video", poster, resourceKey: "", frameUrl: "" };
      }
    }
    const shell = documentFromShell(source.shellUrls);
    if (shell) {
      return { kind: "document", poster: "", resourceKey: shell.resourceKey, frameUrl: shell.frameUrl };
    }
    const labeled = keyFromLabels(source.labels);
    if (labeled) {
      return { kind: "document", poster: "", resourceKey: labeled, frameUrl: "" };
    }
    const selected = labelResourceKey(source.selectedLabel || "");
    if (DOCUMENT_KEYS[selected]) {
      return { kind: "document", poster: "", resourceKey: selected, frameUrl: "" };
    }
    const labels = Array.isArray(source.labels) ? source.labels : [];
    const videoLabel = labels.some((label) => labelResourceKey(label) === "video");
    if (videoLabel || source.coversVideo === true || source.player === true) {
      return { kind: "video", poster, resourceKey: "", frameUrl: "" };
    }
    if (source.largePoster === true) {
      const posterKey = resourceKeyFromUrl(poster);
      if (DOCUMENT_KEYS[posterKey] || posterKey === "document") {
        return {
          kind: "document",
          poster: "",
          resourceKey: DOCUMENT_KEYS[posterKey] ? posterKey : "",
          frameUrl: poster,
        };
      }
      const host = String(source.host || "").toLowerCase();
      if (host.endsWith("smartedu.cn")) {
        return { kind: "video", poster, resourceKey: "", frameUrl: "" };
      }
    }
    return empty;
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
   * @param {Element} node
   * @returns {string}
   */
  function mediaUrl(node) {
    if (!node || !node.tagName) {
      return "";
    }
    if (node.tagName === "IMG") {
      return httpUrl(node.currentSrc || node.src || "");
    }
    if (node.tagName === "IFRAME" || node.tagName === "EMBED" || node.tagName === "SOURCE") {
      return httpUrl(node.src || "");
    }
    if (node.tagName === "OBJECT") {
      return httpUrl(node.getAttribute("data") || "");
    }
    if (node.tagName === "VIDEO") {
      return httpUrl(node.getAttribute("poster") || node.currentSrc || "");
    }
    return "";
  }

  /**
   * @param {Element} node
   * @returns {string}
   */
  function backgroundUrl(node) {
    let image = "";
    try {
      image = window.getComputedStyle(node).backgroundImage || "";
    } catch {
      return "";
    }
    const match = /url\((['"]?)(https?:\/\/[^'")]+)\1\)/.exec(image);
    return match ? httpUrl(match[2]) : "";
  }

  /**
   * @param {string[]} list
   * @param {string} url
   */
  function pushUrl(list, url) {
    if (url && list.length < 8 && list.indexOf(url) < 0) {
      list.push(url);
    }
  }

  /**
   * @param {DOMRect} box
   * @param {number} x
   * @param {number} y
   * @returns {boolean}
   */
  function centerInside(box, x, y) {
    return x >= box.left && x <= box.right && y >= box.top && y <= box.bottom;
  }

  /**
   * @param {Element} node
   * @returns {boolean}
   */
  function pageWide(node) {
    const box = node.getBoundingClientRect();
    return box.width > window.innerWidth * 0.92 && box.height > window.innerHeight * 0.85;
  }

  /**
   * @param {Element | null | undefined} node
   * @returns {string}
   */
  function compactText(node) {
    return node && node.textContent ? node.textContent.replace(/\s+/g, "") : "";
  }

  /**
   * The highlighted resource row, even when the active node wraps a short title.
   * @returns {string}
   */
  function selectedResourceLabel() {
    if (!document.querySelectorAll) {
      return "";
    }
    const nodes = document.querySelectorAll("button, a, li, div, span, [role='tab']");
    const limit = Math.min(nodes.length, 800);
    let found = "";
    for (let index = 0; index < limit; index += 1) {
      const node = nodes[index];
      const className = typeof node.className === "string" ? node.className : "";
      const marked = /(?:^|[\s_-])(active|selected|current|checked)(?:$|[\s_-])/i.test(
        ` ${className} ${node.id || ""} `,
      );
      const active = marked
        || node.getAttribute("aria-selected") === "true"
        || node.getAttribute("aria-current") === "true";
      if (!active || pageWide(node)) {
        continue;
      }
      const own = compactText(node);
      if (own.length <= 12 && labelResourceKey(own)) {
        found = own;
        continue;
      }
      if (!node.querySelectorAll) {
        continue;
      }
      const bits = node.querySelectorAll("span, a, div, li");
      const seen = [];
      const bitLimit = Math.min(bits.length, 24);
      for (let bit = 0; bit < bitLimit; bit += 1) {
        const text = compactText(bits[bit]);
        if (text.length > 12 || !labelResourceKey(text) || bits[bit].children.length) {
          continue;
        }
        if (seen.indexOf(text) < 0) {
          seen.push(text);
        }
      }
      if (seen.length === 1) {
        found = seen[0];
      }
    }
    return found;
  }

  /**
   * URLs and labels around the click. classifySeminarView decides the kind.
   * @param {Element} el
   * @returns {object}
   */
  function collectSeminarViewFacts(el) {
    const click = el.getBoundingClientRect();
    const x = click.left + click.width / 2;
    const y = click.top + click.height / 2;
    const urls = [];
    const labels = [];
    const shellUrls = [];
    pushUrl(urls, httpUrl(location.href));
    let coversVideo = false;
    let player = false;
    let poster = "";
    let largePoster = false;
    let shellFound = false;
    let node = el;
    for (let depth = 0; depth < 8 && node && node !== document.body; depth += 1) {
      pushUrl(urls, mediaUrl(node));
      if (depth === 0) {
        pushUrl(urls, backgroundUrl(node));
      }
      const text = compactText(node);
      if (text && text.length <= 12 && labels.length < 6 && labels.indexOf(text) < 0) {
        labels.push(text);
      }
      let sibling = node.previousElementSibling;
      for (let step = 0; step < 4 && sibling && labels.length < 6; step += 1) {
        const heading = compactText(sibling);
        if (heading && heading.length <= 12 && labels.indexOf(heading) < 0) {
          labels.push(heading);
        }
        sibling = sibling.previousElementSibling;
      }
      if (node.tagName === "VIDEO") {
        coversVideo = true;
        poster = poster || httpUrl(node.getAttribute("poster") || "");
      }
      const className = typeof node.className === "string" ? node.className : "";
      const marked = /player|xgplayer|prism-player|vjs-/i.test(`${node.id || ""} ${className}`);
      const box = node.getBoundingClientRect();
      if (marked && !pageWide(node) && box.width >= 180 && box.height >= 100 && centerInside(box, x, y)) {
        player = true;
      }
      if (!shellFound && box.width >= 240 && box.height >= 120 && !pageWide(node)) {
        shellFound = true;
        const media = node.querySelectorAll("img, iframe, embed, object, video");
        const limit = Math.min(media.length, 40);
        for (let index = 0; index < limit; index += 1) {
          const item = media[index];
          const itemBox = item.getBoundingClientRect();
          if (itemBox.width < 8 || itemBox.height < 8) {
            continue;
          }
          pushUrl(shellUrls, mediaUrl(item));
          if (centerInside(itemBox, x, y)) {
            pushUrl(urls, mediaUrl(item));
            if (item.tagName === "VIDEO") {
              coversVideo = true;
              poster = poster || httpUrl(item.getAttribute("poster") || "");
            }
            if (item.tagName === "IMG" && !poster) {
              poster = httpUrl(item.currentSrc || item.src || "");
            }
          }
        }
      }
      node = node.parentElement;
    }
    node = el;
    const host = location.hostname.toLowerCase();
    if (host.endsWith("smartedu.cn")) {
      for (let depth = 0; depth < 6 && node && node !== document.body; depth += 1) {
        const box = node.getBoundingClientRect();
        const img = node.tagName === "IMG" ? node : node.querySelector("img");
        const imgBox = img ? img.getBoundingClientRect() : null;
        if (
          img &&
          imgBox &&
          box.width >= 240 &&
          box.height >= 120 &&
          imgBox.width >= box.width * 0.5 &&
          imgBox.height >= 80 &&
          centerInside(imgBox, x, y)
        ) {
          largePoster = true;
          poster = poster || httpUrl(img.currentSrc || img.src || "");
          break;
        }
        node = node.parentElement;
      }
    }
    const question = questionOnElement(el);
    return {
      host,
      urls,
      shellUrls,
      labels,
      selectedLabel: selectedResourceLabel(),
      coversVideo,
      player,
      poster,
      largePoster,
      questionId: question.questionId,
      questionText: question.questionText,
    };
  }

  MindGraphSeminarTarget.resourceKeyFromUrl = resourceKeyFromUrl;
  MindGraphSeminarTarget.labelResourceKey = labelResourceKey;
  MindGraphSeminarTarget.classifySeminarView = classifySeminarView;
  MindGraphSeminarTarget.collectSeminarViewFacts = collectSeminarViewFacts;
  global.MindGraphSeminarTarget = MindGraphSeminarTarget;
})(typeof self !== "undefined" ? self : globalThis);

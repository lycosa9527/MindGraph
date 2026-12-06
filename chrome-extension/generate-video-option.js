/**
 * Mind map tab: a video checkbox, shown only when the page has a soundtrack.
 * The user ticks it to transcribe that soundtrack instead of the page.
 */
(function (global) {
  "use strict";

  const MindGraphGenerateVideo = global.MindGraphGenerateVideo || {};

  /**
   * @returns {{ refresh: () => Promise<void>, includeVideo: () => boolean, setBusy: (busy: boolean) => void }}
   */
  function init() {
    const box = document.getElementById("generate-video");
    const input = document.getElementById("generate-include-video");
    const titleEl = document.getElementById("generate-video-title");
    let pageUrl = "";

    function clearTick() {
      if (input) {
        input.checked = false;
      }
    }

    function hide() {
      pageUrl = "";
      clearTick();
      if (titleEl) {
        titleEl.textContent = "";
      }
      if (box) {
        box.hidden = true;
      }
    }

    async function refresh() {
      if (!box || !input) {
        return;
      }
      let tab;
      try {
        [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      } catch (err) {
        console.info("[MindGraph] video option", err && err.message);
        hide();
        return;
      }
      if (!tab || !tab.id || global.MindGraphShared.isRestrictedTabUrl(tab.url)) {
        hide();
        return;
      }
      let response;
      try {
        response = await chrome.runtime.sendMessage({ type: "DETECT_PAGE_VIDEO", tabId: tab.id });
      } catch (err) {
        console.info("[MindGraph] video option", err && err.message);
        hide();
        return;
      }
      const page = (response && response.pageUrl) || tab.url || "";
      if (!response || response.transcribable !== true) {
        hide();
        return;
      }
      if (pageUrl && pageUrl !== page) {
        clearTick();
      }
      pageUrl = page;
      box.hidden = false;
      if (titleEl) {
        titleEl.textContent = response.title || "";
      }
    }

    function includeVideo() {
      return Boolean(box && !box.hidden && input && input.checked);
    }

    /**
     * @param {boolean} busy
     */
    function setBusy(busy) {
      if (input) {
        input.disabled = busy === true;
      }
    }

    return { refresh, includeVideo, setBusy };
  }

  MindGraphGenerateVideo.init = init;
  global.MindGraphGenerateVideo = MindGraphGenerateVideo;
})(typeof self !== "undefined" ? self : globalThis);

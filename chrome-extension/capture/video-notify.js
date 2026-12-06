/**
 * System notification when a video lesson finishes and the popup is closed.
 * The open Capture tab already shows the same sentence.
 */
(function (global) {
  "use strict";

  /**
   * @param {string} key
   * @returns {string}
   */
  function extMsg(key) {
    if (global.MindGraphExtensionLocales && global.MindGraphExtensionLocales.message) {
      return global.MindGraphExtensionLocales.message(key);
    }
    return key;
  }

  /**
   * @returns {Promise<boolean>}
   */
  async function popupIsOpen() {
    if (typeof chrome === "undefined" || !chrome.runtime || typeof chrome.runtime.getContexts !== "function") {
      return true;
    }
    try {
      const contexts = await chrome.runtime.getContexts({ contextTypes: ["POPUP"] });
      return Array.isArray(contexts) && contexts.length > 0;
    } catch (err) {
      console.info("[MindGraph] video popup", err && err.message);
      return true;
    }
  }

  /**
   * @param {object} previous
   * @param {object} next
   * @returns {Promise<void>}
   */
  async function notify(previous, next) {
    const before = previous && typeof previous === "object" ? previous : {};
    const after = next && typeof next === "object" ? next : {};
    const becameError = after.stage === "error" && (before.stage !== "error" || before.error !== after.error);
    const becameSaved = after.downloaded === true && before.downloaded !== true;
    if (!becameError && !becameSaved) {
      return;
    }
    if (await popupIsOpen()) {
      return;
    }
    const locales = global.MindGraphExtensionLocales;
    if (locales && typeof locales.ensureLoaded === "function") {
      await locales.ensureLoaded();
    }
    const key = becameSaved ? "videoLessonSaved" : after.error || "videoLessonFailed";
    const message = extMsg(key);
    if (!message || message === key || typeof chrome === "undefined" || !chrome.notifications) {
      return;
    }
    const created = chrome.notifications.create({
      type: "basic",
      iconUrl: "icons/icon128.png",
      title: extMsg("notificationTitle"),
      message,
    });
    if (created && typeof created.then === "function") {
      created.catch((err) => {
        console.info("[MindGraph] video notify", err && err.message);
      });
    }
  }

  global.MindGraphVideoNotify = { notify };
})(typeof globalThis !== "undefined" ? globalThis : self);

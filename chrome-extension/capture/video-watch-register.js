/**
 * Install the page observer before Douyin or TikTok script runs.
 * Chrome 102+ accepts world MAIN here. A failed register leaves the
 * click-time detail API in place.
 */
(function (global) {
  "use strict";

  const ID = "mg-video-watch";

  async function registerVideoWatch() {
    const scripting = global.chrome && global.chrome.scripting;
    if (!scripting || typeof scripting.registerContentScripts !== "function") {
      return;
    }
    try {
      await scripting.unregisterContentScripts({ ids: [ID] });
    } catch {
      /* not registered yet */
    }
    try {
      await scripting.registerContentScripts([
        {
          id: ID,
          matches: [
            "*://douyin.com/*",
            "*://*.douyin.com/*",
            "*://iesdouyin.com/*",
            "*://*.iesdouyin.com/*",
            "*://tiktok.com/*",
            "*://*.tiktok.com/*",
            "*://twitter.com/*",
            "*://*.twitter.com/*",
            "*://x.com/*",
            "*://*.x.com/*",
            "*://instagram.com/*",
            "*://*.instagram.com/*",
            "*://facebook.com/*",
            "*://*.facebook.com/*",
            "*://reddit.com/*",
            "*://*.reddit.com/*",
            "*://streamable.com/*",
            "*://*.streamable.com/*",
            "*://twitch.tv/*",
            "*://*.twitch.tv/*",
            "*://loom.com/*",
            "*://*.loom.com/*",
            "*://pinterest.com/*",
            "*://*.pinterest.com/*",
            "*://bsky.app/*",
            "*://*.bsky.app/*",
          ],
          js: ["capture/video-watch.js"],
          runAt: "document_start",
          world: "MAIN",
          persistAcrossSessions: true,
        },
      ]);
    } catch (err) {
      console.info("[MindGraph] video watch", err && err.message);
    }
  }

  void registerVideoWatch();
})(typeof self !== "undefined" ? self : globalThis);

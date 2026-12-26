/**
 * Per-tab job lock for MV3 service worker — prevents overlapping capture/download work.
 */
(function (global) {
  "use strict";

  const MindGraphExtensionJobs = global.MindGraphExtensionJobs || {};
  /** Chrome 114+ drops an idle MV3 worker after 30s. Port open alone does not count. */
  const KEEP_ALIVE_MS = 20000;

  /** @type {Map<string, true>} */
  const tabLocks = new Map();
  let keepAliveCount = 0;
  /** @type {ReturnType<typeof setInterval> | 0} */
  let keepAliveTimer = 0;

  /**
   * Extension API calls reset the MV3 idle timer. fetch() and setTimeout do not.
   * @returns {void}
   */
  function pingServiceWorkerAlive() {
    if (typeof chrome === "undefined" || !chrome.runtime || typeof chrome.runtime.getPlatformInfo !== "function") {
      return;
    }
    chrome.runtime.getPlatformInfo(() => {
      void chrome.runtime.lastError;
    });
  }

  /**
   * Hold the service worker until the matching release runs.
   * Nested jobs share one timer.
   * @returns {() => void}
   */
  function startServiceWorkerKeepAlive() {
    keepAliveCount += 1;
    pingServiceWorkerAlive();
    if (!keepAliveTimer) {
      keepAliveTimer = setInterval(pingServiceWorkerAlive, KEEP_ALIVE_MS);
    }
    let released = false;
    return () => {
      if (released) {
        return;
      }
      released = true;
      keepAliveCount = Math.max(0, keepAliveCount - 1);
      if (keepAliveCount === 0 && keepAliveTimer) {
        clearInterval(keepAliveTimer);
        keepAliveTimer = 0;
      }
    };
  }

  /**
   * @template T
   * @param {() => Promise<T>} fn
   * @returns {Promise<T>}
   */
  async function withServiceWorkerKeepAlive(fn) {
    const release = startServiceWorkerKeepAlive();
    try {
      return await fn();
    } finally {
      release();
    }
  }

  /**
   * @param {number} tabId
   * @returns {boolean}
   */
  function isTabJobLocked(tabId) {
    if (!Number.isInteger(tabId) || tabId < 1) {
      return false;
    }
    return tabLocks.has(String(tabId));
  }

  /**
   * Run one async job per tab. Returns `{ ok: false, error: "errJobAlreadyRunning" }` when busy.
   * @template T
   * @param {number} tabId
   * @param {() => Promise<T>} fn
   * @returns {Promise<T | { ok: false, error: string }>}
   */
  async function withTabJobLock(tabId, fn) {
    if (!Number.isInteger(tabId) || tabId < 1) {
      return fn();
    }
    const key = String(tabId);
    if (tabLocks.has(key)) {
      return { ok: false, error: "errJobAlreadyRunning" };
    }
    tabLocks.set(key, true);
    try {
      return await fn();
    } finally {
      tabLocks.delete(key);
    }
  }

  /**
   * Test-only reset.
   * @returns {void}
   */
  function resetTabLocksForTests() {
    tabLocks.clear();
  }

  /**
   * Test-only reset.
   * @returns {void}
   */
  function resetKeepAliveForTests() {
    keepAliveCount = 0;
    if (keepAliveTimer) {
      clearInterval(keepAliveTimer);
      keepAliveTimer = 0;
    }
  }

  MindGraphExtensionJobs.KEEP_ALIVE_MS = KEEP_ALIVE_MS;
  MindGraphExtensionJobs.isTabJobLocked = isTabJobLocked;
  MindGraphExtensionJobs.withTabJobLock = withTabJobLock;
  MindGraphExtensionJobs.startServiceWorkerKeepAlive = startServiceWorkerKeepAlive;
  MindGraphExtensionJobs.withServiceWorkerKeepAlive = withServiceWorkerKeepAlive;
  MindGraphExtensionJobs.resetTabLocksForTests = resetTabLocksForTests;
  MindGraphExtensionJobs.resetKeepAliveForTests = resetKeepAliveForTests;
  global.MindGraphExtensionJobs = MindGraphExtensionJobs;
})(typeof self !== "undefined" ? self : globalThis);

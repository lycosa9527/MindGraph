/**
 * Live status for a page-video MP4 save.
 * The popup reads session storage and shows percent and speed, such as "15% 500 KB/s".
 */
(function (global) {
  "use strict";

  const MindGraphVideoDownloadStatus = global.MindGraphVideoDownloadStatus || {};
  const STORAGE_KEY = "mindgraphVideoMp4";
  const NOTE_MS = 500;

  /**
   * @param {number} previous
   * @param {number} byteDelta
   * @param {number} elapsedMs
   * @returns {number}
   */
  function nextSpeed(previous, byteDelta, elapsedMs) {
    const delta = Number(byteDelta) || 0;
    const elapsed = Number(elapsedMs) || 0;
    if (delta <= 0 || elapsed <= 0) {
      return Number(previous) || 0;
    }
    const sample = (delta * 1000) / elapsed;
    const prior = Number(previous) || 0;
    if (prior <= 0) {
      return Math.round(sample);
    }
    return Math.round(prior * 0.6 + sample * 0.4);
  }

  /**
   * @param {number} bytesPerSecond
   * @returns {string}
   */
  function formatRate(bytesPerSecond) {
    const rate = Number(bytesPerSecond);
    if (!Number.isFinite(rate) || rate <= 0) {
      return "";
    }
    const kb = rate / 1024;
    if (kb >= 1024) {
      const mb = kb / 1024;
      const text = mb >= 10 ? String(Math.round(mb)) : mb.toFixed(1);
      return `${text} MB/s`;
    }
    return `${Math.max(1, Math.round(kb))} KB/s`;
  }

  /**
   * Segment fraction for a playlist save. `done` is how many pieces have finished.
   * @param {number} done
   * @param {number} count
   * @param {number} received
   * @param {number} declared
   * @returns {number}
   */
  function hlsPercent(done, count, received, declared) {
    const pieces = Number(count) || 0;
    if (pieces <= 0) {
      return -1;
    }
    const length = Number(declared) || 0;
    const got = Number(received) || 0;
    const frac = length > 0 ? Math.min(1, got / length) : 0;
    const complete = Math.max(0, Number(done) || 0) + frac;
    return Math.min(100, (complete / pieces) * 100);
  }

  /**
   * @param {object | null | undefined} record
   * @returns {string}
   */
  function formatClipProgress(record) {
    if (!record || record.active !== true) {
      return "";
    }
    let percent = -1;
    const explicit = Number(record.percent);
    if (Number.isFinite(explicit) && explicit >= 0) {
      percent = Math.min(100, Math.round(explicit));
    } else if (Number(record.total) > 0 && Number.isFinite(Number(record.received))) {
      percent = Math.min(100, Math.round((Number(record.received) / Number(record.total)) * 100));
    }
    const rate = formatRate(record.speed);
    const parts = [];
    const started = Number(record.received) > 0 || percent > 0;
    if (percent >= 0 && started) {
      parts.push(`${percent}%`);
    }
    if (rate) {
      parts.push(rate);
    }
    return parts.join(" ");
  }

  /**
   * @returns {boolean}
   */
  function canStore() {
    return typeof chrome !== "undefined" && Boolean(chrome.storage) && Boolean(chrome.storage.session);
  }

  /**
   * @param {string} pageUrl
   * @returns {{
   *   setTotal: (bytes: number) => void,
   *   addBytes: (count: number) => void,
   *   setPercent: (value: number) => void,
   *   resetReceived: () => void,
   *   open: () => Promise<void>,
   *   finish: () => Promise<void>,
   *   clear: () => Promise<void>,
   * }}
   */
  function createClipProgress(pageUrl) {
    const page = String(pageUrl || "");
    let received = 0;
    let total = 0;
    let percent = -1;
    let speed = 0;
    let stamp = Date.now();
    let stampBytes = 0;
    let timer = 0;
    let closed = false;
    let announced = false;
    let chain = Promise.resolve();

    /**
     * @param {boolean} active
     * @param {boolean} done
     * @returns {object}
     */
    function snapshot(active, done) {
      return {
        active,
        done,
        pageUrl: page,
        received,
        total,
        percent,
        speed,
        at: Date.now(),
      };
    }

    /**
     * @param {object} record
     * @returns {Promise<void>}
     */
    function enqueue(record) {
      if (!canStore()) {
        return chain;
      }
      chain = chain.then(() => chrome.storage.session.set({ [STORAGE_KEY]: record })).catch((err) => {
        console.info("[MindGraph] video mp4 progress", err && err.message);
      });
      return chain;
    }

    function sampleSpeed(now) {
      if (received <= stampBytes) {
        stamp = now;
        return;
      }
      const elapsed = now - stamp;
      if (elapsed < 200) {
        return;
      }
      speed = nextSpeed(speed, received - stampBytes, elapsed);
      stamp = now;
      stampBytes = received;
    }

    function schedule() {
      if (closed || timer) {
        return;
      }
      timer = setTimeout(() => {
        timer = 0;
        if (closed) {
          return;
        }
        sampleSpeed(Date.now());
        void enqueue(snapshot(true, false));
      }, NOTE_MS);
    }

    return {
      /**
       * @param {number} bytes
       */
      setTotal(bytes) {
        const next = Number(bytes) || 0;
        if (next > 0) {
          total = next;
        }
      },
      /**
       * @param {number} count
       */
      addBytes(count) {
        const n = Number(count) || 0;
        if (n > 0) {
          if (received === 0) {
            stamp = Date.now();
            stampBytes = 0;
          }
          received += n;
        }
        if (!announced && received > 0 && !closed) {
          announced = true;
          if (timer) {
            clearTimeout(timer);
            timer = 0;
          }
          void enqueue(snapshot(true, false));
        }
        schedule();
      },
      /**
       * @param {number} value
       */
      setPercent(value) {
        const n = Number(value);
        percent = Number.isFinite(n) ? Math.max(0, Math.min(100, n)) : -1;
        schedule();
      },
      resetReceived() {
        received = 0;
        percent = -1;
        speed = 0;
        stamp = Date.now();
        stampBytes = 0;
        announced = false;
        schedule();
      },
      async open() {
        if (closed) {
          return;
        }
        await enqueue(snapshot(true, false));
      },
      async finish() {
        closed = true;
        if (timer) {
          clearTimeout(timer);
          timer = 0;
        }
        await chain;
        if (!canStore()) {
          return;
        }
        await chrome.storage.session.set({
          [STORAGE_KEY]: snapshot(false, true),
        });
      },
      async clear() {
        closed = true;
        if (timer) {
          clearTimeout(timer);
          timer = 0;
        }
        await chain;
        if (!canStore()) {
          return;
        }
        await chrome.storage.session.remove(STORAGE_KEY);
      },
    };
  }

  MindGraphVideoDownloadStatus.STORAGE_KEY = STORAGE_KEY;
  MindGraphVideoDownloadStatus.nextSpeed = nextSpeed;
  MindGraphVideoDownloadStatus.hlsPercent = hlsPercent;
  MindGraphVideoDownloadStatus.formatClipProgress = formatClipProgress;
  MindGraphVideoDownloadStatus.createClipProgress = createClipProgress;
  global.MindGraphVideoDownloadStatus = MindGraphVideoDownloadStatus;
})(typeof globalThis !== "undefined" ? globalThis : self);

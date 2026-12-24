/**
 * Mind map tab: compact 专业程度 picker left of Generate.
 * Same catalog as canvas; default 通用. Choice is stored for the next generate.
 */
(function (global) {
  "use strict";

  const MindGraphGenerateAudienceLevel = global.MindGraphGenerateAudienceLevel || {};

  const LEVEL_I18N = {
    general: "generateLevelGeneral",
    primary: "generateLevelPrimary",
    junior: "generateLevelJunior",
    senior: "generateLevelSenior",
    university: "generateLevelUniversity",
    adult: "generateLevelAdult",
    expert: "generateLevelExpert",
  };

  /** @type {{ refreshLabels: () => void, setBusy: (busy: boolean) => void, persistCurrent: () => Promise<string> } | null} */
  let activePicker = null;

  /**
   * @param {{ t: (key: string, substitutions?: string[]) => string }} deps
   * @returns {{ refreshLabels: () => void, setBusy: (busy: boolean) => void, persistCurrent: () => Promise<string> }}
   */
  function init(deps) {
    const t = deps && typeof deps.t === "function" ? deps.t : (key) => key;
    const shared = global.MindGraphShared;
    if (!shared) {
      const fallback = {
        refreshLabels() {},
        setBusy() {},
        persistCurrent() {
          return Promise.resolve("general");
        },
      };
      activePicker = fallback;
      return fallback;
    }
    const root = document.getElementById("generate-level");
    const trigger = document.getElementById("generate-level-trigger");
    const label = document.getElementById("generate-level-label");
    const list = document.getElementById("generate-level-list");
    const levels = shared.AI_CONTENT_LEVELS;
    const storageKey = shared.AI_CONTENT_LEVEL_STORAGE_KEY;
    let current = shared.DEFAULT_AI_CONTENT_LEVEL;
    let open = false;
    let userChose = false;

    const hydrated = new Promise((resolve) => {
      if (typeof chrome === "undefined" || !chrome.storage || !chrome.storage.local) {
        resolve();
        return;
      }
      chrome.storage.local.get([storageKey], (data) => {
        void chrome.runtime.lastError;
        if (!userChose) {
          current = shared.normalizeAiContentLevel(data && data[storageKey]);
          paintTrigger();
          paintList();
        }
        resolve();
      });
    });
    let writes = hydrated;

    function titleFor(level) {
      return t(LEVEL_I18N[level] || LEVEL_I18N.general);
    }

    function paintTrigger() {
      if (label) {
        label.textContent = t("generateLevelTrigger", [titleFor(current)]);
      }
      if (trigger) {
        trigger.setAttribute("aria-label", t("generateLevelAria"));
        trigger.setAttribute("title", t("generateLevelAria"));
      }
    }

    function paintList() {
      if (!list) {
        return;
      }
      list.textContent = "";
      levels.forEach((level) => {
        const item = document.createElement("li");
        item.setAttribute("role", "none");
        const option = document.createElement("button");
        option.type = "button";
        option.className = "generate-level-option";
        option.setAttribute("role", "option");
        option.setAttribute("data-level", level);
        option.setAttribute("aria-selected", level === current ? "true" : "false");
        if (level === current) {
          option.classList.add("is-active");
        }
        option.textContent = titleFor(level);
        option.addEventListener("click", () => {
          choose(level);
        });
        item.appendChild(option);
        list.appendChild(item);
      });
    }

    function setOpen(next) {
      open = next === true && !(trigger && trigger.disabled);
      if (list) {
        list.hidden = !open;
      }
      if (trigger) {
        trigger.setAttribute("aria-expanded", open ? "true" : "false");
      }
    }

    /**
     * @param {string} level
     * @returns {Promise<void>}
     */
    function writeStorage(level) {
      return new Promise((resolve) => {
        if (typeof chrome === "undefined" || !chrome.storage || !chrome.storage.local) {
          resolve();
          return;
        }
        chrome.storage.local.set({ [storageKey]: level }, () => {
          void chrome.runtime.lastError;
          resolve();
        });
      });
    }

    /**
     * @param {string} level
     * @returns {Promise<void>}
     */
    function persist(level) {
      writes = writes.then(() => writeStorage(level));
      return writes;
    }

    /**
     * Wait for the stored choice, then write the live value before generate.
     * @returns {Promise<string>}
     */
    function persistCurrent() {
      return persist(current).then(() => current);
    }

    function choose(level) {
      userChose = true;
      current = shared.normalizeAiContentLevel(level);
      void persist(current);
      paintTrigger();
      paintList();
      setOpen(false);
    }

    function refreshLabels() {
      paintTrigger();
      paintList();
    }

    /**
     * @param {boolean} busy
     */
    function setBusy(busy) {
      if (trigger) {
        trigger.disabled = busy === true;
      }
      if (busy) {
        setOpen(false);
      }
    }

    if (trigger) {
      trigger.addEventListener("click", (event) => {
        event.preventDefault();
        setOpen(!open);
      });
    }

    document.addEventListener("click", (event) => {
      if (!open || !root) {
        return;
      }
      if (event.target instanceof Node && root.contains(event.target)) {
        return;
      }
      setOpen(false);
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && open) {
        setOpen(false);
      }
    });

    paintTrigger();
    paintList();

    const api = { refreshLabels, setBusy, persistCurrent };
    activePicker = api;
    return api;
  }

  function refreshActive() {
    if (activePicker) {
      activePicker.refreshLabels();
    }
  }

  /**
   * @param {boolean} busy
   */
  function setBusy(busy) {
    if (activePicker) {
      activePicker.setBusy(busy);
    }
  }

  MindGraphGenerateAudienceLevel.init = init;
  MindGraphGenerateAudienceLevel.refreshActive = refreshActive;
  MindGraphGenerateAudienceLevel.setBusy = setBusy;
  global.MindGraphGenerateAudienceLevel = MindGraphGenerateAudienceLevel;
})(typeof self !== "undefined" ? self : globalThis);

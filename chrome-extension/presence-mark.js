/**
 * Tell a MindGraph page that this extension is installed.
 * The attribute lives on the shared DOM. A window flag would stay in the
 * isolated content-script world and the page would never see it.
 * Keep the names in sync with frontend/src/composables/browserPluginPresence.ts.
 */
(function () {
  "use strict";

  const ATTR = "data-mindgraph-extension";
  const EVENT = "mindgraph-extension-installed";

  function mark() {
    const root = document.documentElement;
    if (!root) {
      return false;
    }
    if (root.getAttribute(ATTR) === "1") {
      return true;
    }
    root.setAttribute(ATTR, "1");
    document.dispatchEvent(new CustomEvent(EVENT));
    return true;
  }

  if (!mark() && document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mark, { once: true });
  }

  const LANGUAGE_ATTR = "data-mindgraph-account-language";
  const LANGUAGE_EVENT = "mindgraph-account-language";
  let forwarded = "";

  function forwardAccountLanguage() {
    const root = document.documentElement;
    if (!root) {
      return;
    }
    const raw = root.getAttribute(LANGUAGE_ATTR);
    if (!raw || raw === forwarded) {
      return;
    }
    let body;
    try {
      body = JSON.parse(raw);
    } catch (err) {
      console.error("[MindGraph] account language page payload", err);
      return;
    }
    if (!body || typeof body !== "object") {
      return;
    }
    if (typeof chrome === "undefined" || !chrome.runtime || !chrome.runtime.sendMessage) {
      return;
    }
    forwarded = raw;
    chrome.runtime.sendMessage({
      type: "ACCOUNT_LANGUAGE",
      ui_language: body.ui_language,
      prompt_language: body.prompt_language,
      match_prompt_to_ui: body.match_prompt_to_ui,
      allows_simplified_chinese: body.allows_simplified_chinese,
    });
  }

  document.addEventListener(LANGUAGE_EVENT, forwardAccountLanguage);
  if (typeof MutationObserver === "function" && document.documentElement) {
    const observer = new MutationObserver(forwardAccountLanguage);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: [LANGUAGE_ATTR],
    });
  }
  forwardAccountLanguage();
})();

/**
 * Account language: one site choice drives the extension UI, diagrams, and MindMate.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const extensionRoot = path.resolve(__dirname, "..");

/**
 * @param {string} relPath
 * @param {string} exportName
 */
function loadModule(relPath, exportName) {
  const abs = path.resolve(extensionRoot, relPath);
  const code = fs.readFileSync(abs, "utf8");
  const fn = new Function("globalThis", "self", `${code}\nreturn globalThis.${exportName};`);
  return fn(globalThis, globalThis);
}

describe("account language", () => {
  loadModule("extension-locales.js", "MindGraphExtensionLocales");
  const account = loadModule("account-language.js", "MindGraphAccountLanguage");

  it("uses the interface language for the panel and the same language for output", () => {
    const synced = account.languagesFromAccount(
      {
        ui_language: "ja",
        prompt_language: "en",
        match_prompt_to_ui: true,
        allows_simplified_chinese: true,
      },
      "en",
    );
    expect(synced).toEqual({
      uiLanguage: "ja",
      promptLanguage: "ja",
      allowsSimplifiedChinese: true,
    });
  });

  it("keeps a separate output language when the account turned matching off", () => {
    const synced = account.languagesFromAccount(
      {
        ui_language: "en",
        prompt_language: "fr",
        match_prompt_to_ui: false,
        allows_simplified_chinese: true,
      },
      "zh-CN",
    );
    expect(synced.uiLanguage).toBe("en");
    expect(synced.promptLanguage).toBe("fr");
  });

  it("maps Traditional Chinese output and blocks Simplified Chinese overseas", () => {
    const traditional = account.languagesFromAccount(
      {
        ui_language: "zh-tw",
        prompt_language: "en",
        match_prompt_to_ui: true,
        allows_simplified_chinese: false,
      },
      "zh-TW",
    );
    expect(traditional.uiLanguage).toBe("en");
    expect(traditional.promptLanguage).toBe("zh-hant");
    expect(traditional.allowsSimplifiedChinese).toBe(false);

    const explicit = account.languagesFromAccount(
      {
        ui_language: "en",
        prompt_language: "zh",
        match_prompt_to_ui: false,
        allows_simplified_chinese: false,
      },
      "en",
    );
    expect(explicit.promptLanguage).toBe("zh-hant");
  });

  it("accepts MindGraph pages and a language the open site just sent", () => {
    expect(account.isMindGraphHost("https://www.mindspringedu.com/canvas")).toBe(true);
    expect(account.isMindGraphHost("https://yannan.mindspringedu.com/canvas")).toBe(true);
    expect(account.isMindGraphHost("https://bayi.mindspringedu.com/library")).toBe(true);
    expect(account.isMindGraphHost("http://localhost:9527/library")).toBe(true);
    expect(account.isMindGraphHost("https://example.com/")).toBe(false);
    expect(account.isMindGraphHost("http://localhost:3000/")).toBe(false);
    const now = 1_000_000;
    expect(
      account.pageLanguageIsFresh({ languageSyncSource: "page", languageSyncedAt: now - 1000 }, now),
    ).toBe(true);
    expect(
      account.pageLanguageIsFresh({ languageSyncSource: "account", languageSyncedAt: now - 1000 }, now),
    ).toBe(false);
    expect(
      account.pageLanguageIsFresh({ languageSyncSource: "page", languageSyncedAt: now - 20000 }, now),
    ).toBe(false);
  });

  it("keeps a saved output language for MindMate when the site write is stale", () => {
    const now = 1_000_000;
    const stored = {
      languageFromAccount: true,
      promptLanguage: "fr",
      languageSyncSource: "account",
      languageSyncedAt: now - 60_000,
      allowsSimplifiedChinese: true,
      uiLanguage: "en",
    };
    expect(account.promptLanguageFromStored(stored)).toBe("fr");
    expect(account.freshPagePromptLanguage(stored, now)).toBe("");
    expect(
      account.freshPagePromptLanguage(
        { ...stored, languageSyncSource: "page", languageSyncedAt: now - 1000 },
        now,
      ),
    ).toBe("fr");
    expect(account.promptLanguageFromStored({ languageFromAccount: false, promptLanguage: "ja" })).toBe("");
  });

  it("passes the output language on a MindMate turn", async () => {
    loadModule("shared-mindgraph.js", "MindGraphShared");
    loadModule("mindmate-sse.js", "MindGraphMindMate");
    loadModule("mindmate-api.js", "MindGraphMindMate");
    const originalFetch = globalThis.fetch;
    /** @type {string} */
    let sent = "";
    globalThis.fetch = async (_url, init) => {
      sent = String(init && init.body);
      return {
        ok: true,
        status: 200,
        body: {
          getReader() {
            return {
              read: async () => ({ done: true, value: undefined }),
              releaseLock: () => {},
            };
          },
        },
      };
    };
    try {
      await globalThis.MindGraphMindMate.streamMessage(
        {
          baseUrl: "https://example.com",
          account: "13800000000",
          token: "tok",
          requestId: "req-1",
        },
        {
          message: "hi",
          userId: "u1",
          conversationId: null,
          language: "ja",
          signal: new AbortController().signal,
        },
      );
      expect(JSON.parse(sent).language).toBe("ja");
    } finally {
      globalThis.fetch = originalFetch;
    }
  });
});

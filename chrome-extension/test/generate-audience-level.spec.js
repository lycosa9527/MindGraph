/**
 * Mind map tab: audience-level dropdown matches canvas 专业程度.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const extensionRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

/**
 * @param {string} relPath
 * @param {string} exportName
 */
function loadModule(relPath, exportName) {
  const code = fs.readFileSync(path.resolve(extensionRoot, relPath), "utf8");
  const fn = new Function("globalThis", "self", `${code}\nreturn globalThis.${exportName};`);
  return fn(globalThis, globalThis);
}

describe("mind map audience level", () => {
  const shared = loadModule("shared-mindgraph.js", "MindGraphShared");

  it("defaults unknown values to general and keeps the canvas catalog", () => {
    expect(shared.DEFAULT_AI_CONTENT_LEVEL).toBe("general");
    expect(shared.AI_CONTENT_LEVELS).toEqual([
      "general",
      "primary",
      "junior",
      "senior",
      "university",
      "adult",
      "expert",
    ]);
    expect(shared.normalizeAiContentLevel(undefined)).toBe("general");
    expect(shared.normalizeAiContentLevel("")).toBe("general");
    expect(shared.normalizeAiContentLevel("Primary")).toBe("primary");
    expect(shared.normalizeAiContentLevel("toddler")).toBe("general");
  });

  it("puts the chosen audience level on the PNG request body", () => {
    const payload = {
      page_content: "page",
      content_format: "text/markdown",
      page_title: "Title",
      page_url: "https://example.com",
      language: "zh",
    };
    expect(shared.buildPngRequestBody(payload).ai_content_level).toBe("general");
    expect(
      shared.buildPngRequestBody({ ...payload, ai_content_level: "expert" }).ai_content_level,
    ).toBe("expert");
  });

  it("places a compact audience dropdown left of Generate", () => {
    const html = fs.readFileSync(path.join(extensionRoot, "popup.html"), "utf8");
    const css = fs.readFileSync(path.join(extensionRoot, "popup.css"), "utf8");
    const popup = fs.readFileSync(path.join(extensionRoot, "popup.js"), "utf8");
    const generate = fs.readFileSync(path.join(extensionRoot, "generate-mindmap.js"), "utf8");
    const zh = JSON.parse(fs.readFileSync(path.join(extensionRoot, "_locales/zh_CN/messages.json"), "utf8"));
    const actions = html.slice(html.indexOf('class="actions generate-actions"'), html.indexOf('id="generate-video"'));
    expect(actions.indexOf('id="generate-level-trigger"')).toBeGreaterThan(-1);
    expect(actions.indexOf('id="btn-generate"')).toBeGreaterThan(actions.indexOf('id="generate-level-trigger"'));
    expect(html).toContain("generate-audience-level.js");
    expect(css).toContain(".generate-level-trigger");
    expect(css).toContain("inset-inline-start: 0");
    expect(popup).toContain("MindGraphGenerateAudienceLevel.init");
    expect(popup).toContain("persistCurrent");
    expect(generate).toContain("aiContentLevel");
    expect(generate).toContain("payload.ai_content_level = aiContentLevel");
    expect(popup).toContain("MindGraphGenerateAudienceLevel.refreshActive");
    const picker = fs.readFileSync(path.join(extensionRoot, "generate-audience-level.js"), "utf8");
    expect(picker).toContain("persistCurrent");
    expect(picker).toContain("writes.then");
    expect(zh.generateLevelTrigger.message).toBe("面向对象：$1");
    expect(zh.generateLevelGeneral.message).toBe("通用");
    expect(zh.generateLevelPrimary.message).toBe("小学");
    expect(zh.generateLevelExpert.message).toBe("专家");
  });
});

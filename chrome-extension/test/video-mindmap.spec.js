/**
 * Mind map tab: the video box is manual, and the port name carries that choice.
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

describe("mind map video option", () => {
  const shared = loadModule("shared-mindgraph.js", "MindGraphShared");

  it("puts a ticked video on the generate port and leaves an unticked page alone", () => {
    expect(shared.mindmapGeneratePortName(4, false)).toBe("mindmap-generate-4");
    expect(shared.mindmapGeneratePortName(4, true)).toBe("mindmap-generate-4-video");
    expect(shared.parseMindmapGeneratePort("mindmap-generate-4")).toEqual({
      tabId: 4,
      includeVideo: false,
    });
    expect(shared.parseMindmapGeneratePort("mindmap-generate-4-video")).toEqual({
      tabId: 4,
      includeVideo: true,
    });
    expect(shared.parseMindmapGeneratePort("mindmap-generate")).toBeNull();
    expect(shared.parseMindmapGeneratePort("mindmap-generate-0")).toBeNull();
    expect(shared.parseMindmapGeneratePort("mindmap-generate-video")).toBeNull();
    expect(shared.parseMindmapGeneratePort("doc-extract-3")).toBeNull();
  });

  it("shows an unticked checkbox only as markup the popup can reveal", () => {
    const html = fs.readFileSync(path.join(extensionRoot, "popup.html"), "utf8");
    const css = fs.readFileSync(path.join(extensionRoot, "popup.css"), "utf8");
    const background = fs.readFileSync(path.join(extensionRoot, "background.js"), "utf8");
    const lesson = fs.readFileSync(path.join(extensionRoot, "capture/video-lesson.js"), "utf8");
    const option = fs.readFileSync(path.join(extensionRoot, "generate-video-option.js"), "utf8");
    const label = html.slice(html.indexOf('id="generate-video"'), html.indexOf('id="generate-include-video"'));
    expect(label).toContain("hidden");
    expect(css).toContain(".generate-video[hidden]");
    expect(css).toMatch(/\.generate-video\[hidden\]\s*\{\s*display:\s*none;\s*\}/);
    expect(html).toContain('id="generate-include-video"');
    expect(html).not.toMatch(/id="generate-include-video"[^>]*\bchecked\b/);
    expect(html).toContain("generate-video-option.js");
    expect(background).toContain('importScripts("capture/video-mindmap.js")');
    expect(background).toContain('importScripts("generate-mindmap.js")');
    expect(lesson).toContain("transcribable");
    expect(option).toContain("response.found === true");
    expect(option).toContain("response.downloadable === true");
    expect(option).toContain("response.transcribable === true");
    expect(lesson).toContain("result.saveAudioUrl || result.saveVideoUrl");
    expect(lesson).toContain('form.append("purpose", "transcript")');
    const mindmap = fs.readFileSync(path.join(extensionRoot, "capture/video-mindmap.js"), "utf8");
    expect(mindmap).toContain("lesson.soundtrackForAudio");
    expect(lesson).toContain("soundtrackForAudio");
    const generate = fs.readFileSync(path.join(extensionRoot, "generate-mindmap.js"), "utf8");
    const sharedSrc = fs.readFileSync(path.join(extensionRoot, "shared-mindgraph.js"), "utf8");
    expect(generate).toContain('source_kind: "video"');
    expect(sharedSrc).toContain('body.source_kind = "video"');
    expect(generate).toContain("withServiceWorkerKeepAlive");
    const popup = fs.readFileSync(path.join(extensionRoot, "popup.js"), "utf8");
    expect(popup).toContain("errGeneratePortDisconnected");
    expect(background).toContain("withServiceWorkerKeepAlive");
    expect(lesson).toContain("withServiceWorkerKeepAlive");
  });
});

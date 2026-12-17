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

describe("video clip download status", () => {
  const status = loadModule("capture/video-download-status.js", "MindGraphVideoDownloadStatus");

  it("shows percent then speed", () => {
    expect(status.formatClipProgress({
      active: true,
      received: 15 * 1024,
      total: 100 * 1024,
      speed: 500 * 1024,
    })).toBe("15% 500 KB/s");
    expect(status.formatClipProgress({
      active: true,
      received: 1024,
      percent: 15.4,
      speed: 500 * 1024,
    })).toBe("15% 500 KB/s");
    expect(status.formatClipProgress({
      active: true,
      received: 1024,
      speed: 2.5 * 1024 * 1024,
    })).toBe("2.5 MB/s");
  });

  it("hides a download that has not started", () => {
    expect(status.formatClipProgress({ active: true, received: 0, total: 100, speed: 0 })).toBe("");
    expect(status.formatClipProgress({ active: false, received: 50, total: 100, speed: 1024 })).toBe("");
    expect(status.formatClipProgress(null)).toBe("");
  });

  it("counts playlist pieces toward the percent", () => {
    expect(status.hlsPercent(0, 10, 500, 1000)).toBe(5);
    expect(status.hlsPercent(1, 10, 0, 0)).toBe(10);
    expect(status.hlsPercent(0, 0, 10, 10)).toBe(-1);
  });

  it("smooths the transfer rate", () => {
    expect(status.nextSpeed(0, 500 * 1024, 1000)).toBe(500 * 1024);
    expect(status.nextSpeed(1000, 0, 1000)).toBe(1000);
  });
});

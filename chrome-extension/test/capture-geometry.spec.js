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

describe("capture geometry", () => {
  const geometry = loadModule("capture/capture-geometry.js", "MindGraphCaptureGeometry");

  it("keeps the part of the box that is on screen", () => {
    expect(
      geometry.intersectViewport({ x: -10, y: 10, width: 30, height: 40 }, { width: 100, height: 100 }),
    ).toEqual({ x: 0, y: 10, width: 20, height: 40 });
  });

  it("drops a box that is off screen", () => {
    expect(
      geometry.intersectViewport({ x: -100, y: 0, width: 20, height: 20 }, { width: 100, height: 100 }),
    ).toBeNull();
  });

  it("maps CSS pixels onto the screenshot bitmap", () => {
    expect(geometry.cropSourceRect({ x: 10, y: 20, width: 100, height: 50 }, 2000, 1600, 1000, 800)).toEqual({
      sx: 20,
      sy: 40,
      sw: 200,
      sh: 100,
    });
  });

  it("rejects a tiny download of a large picture", () => {
    expect(geometry.remoteImageCoversBox(2090, 561, 343)).toBe(false);
    expect(geometry.remoteImageCoversBox(113683, 561, 343)).toBe(true);
    expect(geometry.remoteImageCoversBox(3697, 48, 48)).toBe(true);
  });

  it("asks image CDNs for the original file", () => {
    const zhihu = geometry.upgradeCaptureImageUrl(
      "https://picx.zhimg.com/50/v2-20d08549e105af4ac0156e16ff1144d7_720w.jpg?source=d16d100b",
    );
    expect(zhihu).toBe("https://picx.zhimg.com/50/v2-20d08549e105af4ac0156e16ff1144d7_r.jpg");
    expect(geometry.upgradeCaptureImageUrl(zhihu)).toBe(zhihu);
    const wechat =
      "https://mmbiz.qpic.cn/mmbiz_png/abc/640?wx_fmt=png&tp=webp&wxfrom=5&wx_lazy=1";
    expect(geometry.upgradeCaptureImageUrl(wechat)).toBe(
      "https://mmbiz.qpic.cn/mmbiz_png/abc/640?wx_fmt=png",
    );
    const xhs =
      "https://sns-img-bd.xhscdn.com/1040g008317hv54argq4g5n252fdhkc66m6n6tf0?imageView2/2/w/1080/format/jpg";
    expect(geometry.upgradeCaptureImageUrl(xhs)).toBe(
      "https://sns-img-bd.xhscdn.com/1040g008317hv54argq4g5n252fdhkc66m6n6tf0",
    );
    expect(geometry.upgradeCaptureImageUrl("https://cdn.example/a.png")).toBe("https://cdn.example/a.png");
  });

  it("picks the widest srcset candidate", () => {
    const srcset =
      "https://cdn.example/a.jpg?x-oss-process=image/resize,w_400 400w, https://cdn.example/a.jpg 1600w";
    expect(geometry.largestSrcsetUrl(srcset)).toBe("https://cdn.example/a.jpg");
    expect(geometry.sniffedImageMime([0xff, 0xd8, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])).toBe("image/jpeg");
  });

  it("accepts only http(s) image addresses", () => {
    expect(geometry.acceptedRemoteImageUrl("https://cdn.example/a.png")).toBe("https://cdn.example/a.png");
    expect(geometry.acceptedRemoteImageUrl("javascript:alert(1)")).toBeNull();
    expect(geometry.acceptedRemoteImageUrl("data:image/png;base64,aaaa")).toBeNull();
    expect(geometry.acceptedRemoteImageUrl("blob:https://example/1")).toBeNull();
  });

  it("focuses the capture tab while a clip is running", () => {
    expect(geometry.shouldFocusCaptureTab({ active: true, stage: "sending" }, false)).toBe(true);
    expect(geometry.shouldFocusCaptureTab({ active: false, stage: "done" }, false)).toBe(false);
    expect(geometry.shouldFocusCaptureTab(null, true)).toBe(true);
    expect(geometry.captureStagePercent("selected")).toBe(18);
    expect(geometry.captureStagePercent("recognizing")).toBe(88);
    expect(geometry.captureStagePercent("done")).toBe(100);
  });

  it("accepts a short canvas data URL", () => {
    const dataUrl = "data:image/png;base64,aaaa";
    expect(geometry.acceptedImageDataUrl(dataUrl)).toBe(dataUrl);
    expect(geometry.acceptedImageDataUrl("data:text/html;base64,aaaa")).toBeNull();
  });
});

describe("capture import errors", () => {
  const capture = loadModule("capture/capture-import.js", "MindGraphCapture");

  it("maps vision and library failures onto popup strings", () => {
    expect(capture.errorKeyForResponse("not_a_diagram", 422)).toBe("captureNotDiagram");
    expect(capture.errorKeyForResponse("library_full", 409)).toBe("errLibraryFull");
    expect(capture.errorKeyForResponse("vision_unauthorized", 502)).toBe("captureVisionFailed");
    expect(capture.errorKeyForResponse("other", 429)).toBe("errRateLimit");
    expect(capture.errorKeyForResponse("other", 500)).toBe("captureFailed");
  });
});

describe("capture tab markup", () => {
  const html = fs.readFileSync(path.join(extensionRoot, "popup.html"), "utf8");

  it("adds a capture tab and injects the picker from the service worker", () => {
    expect(html).toContain('id="tab-capture"');
    expect(html).toContain('id="btn-start-capture"');
    expect(html).toContain('id="btn-video-lesson"');
    expect(html).toContain("capture/capture-geometry.js");
    const importer = fs.readFileSync(path.join(extensionRoot, "capture/capture-import.js"), "utf8");
    const background = fs.readFileSync(path.join(extensionRoot, "background.js"), "utf8");
    expect(importer).toContain(
      'files: ["capture/seminar-target.js", "capture/capture-geometry.js", "capture/element-picker.js"]',
    );
    expect(importer).toContain("loadInterfaceLanguage");
    expect(background).toContain('importScripts("capture/capture-bitmap.js")');
    const picker = fs.readFileSync(path.join(extensionRoot, "capture/element-picker.js"), "utf8");
    expect(picker).not.toContain("#1a73e8");
    expect(picker).toContain("#0a0a0a");
    expect(picker).toContain("#b91c1c");
  });
});

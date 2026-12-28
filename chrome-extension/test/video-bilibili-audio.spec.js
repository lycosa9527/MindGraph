import fs from "node:fs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const watch = "https://www.bilibili.com/video/BV1v2Sxz6EJk/?spm_id_from=search";
const picture = "https://upos.bilivideo.com/98765-1-80.m4s";
const primary = "https://upos.bilivideo.com/98765-1-30280.m4s?source=primary";
const mirror = "https://backup.bilivideo.com/98765-1-30280.m4s?source=backup";
const played = "https://upos.bilivideo.com/98765-1-30232.m4s?source=played";
const sample = fs.readFileSync(new URL("./fixtures/tiny-audio.m4a", import.meta.url));

function load(script) {
  const code = fs.readFileSync(new URL(`../${script}`, import.meta.url), "utf8");
  new Function("globalThis", "self", code)(globalThis, globalThis);
}

function manifest(audio = []) {
  return {
    code: 0,
    data: {
      dash: {
        video: [{ id: 80, codecs: "avc1", baseUrl: picture }],
        audio,
      },
    },
  };
}

function respondWithAudio() {
  return new Response(sample, {
    status: 206,
    headers: { "Content-Range": `bytes 0-${sample.length - 1}/${sample.length}` },
  });
}

describe("Bilibili soundtrack from page probe through download", () => {
  let lesson;
  let resources;
  let rules;

  beforeEach(() => {
    resources = [picture];
    rules = vi.fn();
    vi.stubGlobal("window", {
      location: new URL(watch),
      __INITIAL_STATE__: {
        bvid: "BV1v2Sxz6EJk",
        cid: 98765,
        defaultWbiKey: { wbiImgKey: "a".repeat(32), wbiSubKey: "b".repeat(32) },
      },
      performance: { getEntriesByType: () => resources.map((name) => ({ name })) },
    });
    vi.stubGlobal("document", {
      title: "Bilibili video",
      querySelector: () => null,
      querySelectorAll: () => [],
      documentElement: { removeAttribute: vi.fn() },
    });
    vi.stubGlobal("chrome", {
      runtime: {},
      tabs: { get: async () => ({ url: watch }) },
      declarativeNetRequest: { updateSessionRules: rules },
      scripting: {
        executeScript: async ({ func, args }) => func ? [{ result: await func(...args) }] : [],
      },
    });
    vi.stubGlobal("MindGraphShared", { isRestrictedTabUrl: () => false });
    vi.stubGlobal("MindGraphVideoStore", {
      readCurrent: async () => null,
      saveCurrent: vi.fn(),
      forgetCurrent: vi.fn(),
    });
    load("vendor/mp4box.all.js");
    load("capture/mp4-merge.js");
    for (const name of ["bilibili", "media", "probe", "fetch", "lesson", "mindmap"]) {
      load(`capture/video-${name}.js`);
    }
    lesson = globalThis.MindGraphVideoLesson;
    vi.spyOn(lesson, "loadSettings").mockResolvedValue({ baseUrl: "https://example.test" });
    vi.spyOn(lesson, "uploadAudio").mockResolvedValue({ ok: true, jobId: "test-job" });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("refreshes a played URL on export and transcribes the working mirror after a rejected primary", async () => {
    resources.push(played);
    const calls = [];
    vi.stubGlobal("fetch", async (url) => {
      calls.push(url);
      if (url.startsWith("https://api.bilibili.com/")) {
        return Response.json(manifest([
          { bandwidth: 64, baseUrl: played },
          { bandwidth: 192, base_url: primary, backup_url: [primary, mirror] },
        ]));
      }
      if (url === primary) {
        return new Response(null, { status: 403 });
      }
      if (url === mirror) {
        return respondWithAudio();
      }
      if (url.endsWith("/test-job")) {
        return Response.json({ stage: "done", transcript: "sample transcript" });
      }
      throw new Error("Unexpected download");
    });
    globalThis.MindGraphShared.mgatFetchInit = (init) => init;
    globalThis.MindGraphShared.mgClientHeader = () => "test";
    expect((await lesson.probeTab(42)).audioUrl).toBe(played);
    expect(calls).toEqual([]);
    const stages = [];
    const result = await globalThis.MindGraphVideoMindmap.transcriptForTab(42, (stage) => stages.push(stage));
    expect(result).toMatchObject({ ok: true, transcript: "sample transcript" });
    expect(calls).toEqual([
      expect.stringContaining("bvid=BV1v2Sxz6EJk"), primary, primary, mirror, expect.stringContaining("/test-job"),
    ]);
    expect(stages).toContain("extracting");
    expect(lesson.uploadAudio).toHaveBeenCalledOnce();
    const blob = lesson.uploadAudio.mock.calls[0][0];
    expect(Buffer.from(await blob.arrayBuffer())).toEqual(sample);
    expect(globalThis.MindGraphVideoStore.saveCurrent).toHaveBeenCalledWith(expect.objectContaining({ audioUrl: mirror }));
    expect(rules.mock.calls[0][0].addRules[0].action.requestHeaders[0].value).toBe("https://www.bilibili.com/");
    expect(rules.mock.lastCall[0]).toEqual({ removeRuleIds: [91021] });
  });

  it("does not use a picture, byte slice or previous episode as audio when player metadata fails", async () => {
    resources.push(`${primary}&range=0-30`, `${mirror.split("?")[0]}?range=32-64`, played.replace("98765", "12345"));
    window.__playinfo__ = manifest();
    const request = vi.fn(async () => new Response(null, { status: 412 }));
    vi.stubGlobal("fetch", request);
    const result = await globalThis.MindGraphVideoMindmap.transcriptForTab(42);
    expect(result).toEqual({ ok: false, error: "videoLessonNoAudio" });
    expect(request).toHaveBeenCalledOnce();
    expect(request.mock.calls[0][0]).toContain("api.bilibili.com");
    expect(lesson.uploadAudio).not.toHaveBeenCalled();
  });

  it("retries only mirrors of the same played track when player metadata is unavailable", async () => {
    Object.defineProperty(window, "__INITIAL_STATE__", { get() { throw new Error("unavailable"); } });
    resources.push(mirror, primary.replace("98765", "12345"), primary);
    const request = vi.fn(async (url) => url === mirror ? respondWithAudio() : new Response(null, { status: 403 }));
    vi.stubGlobal("fetch", request);
    const probed = await lesson.probeTab(42, true);
    expect(probed.audioCandidates).toEqual([primary, mirror]);
    const result = await lesson.soundtrackForAudio(watch, probed, "Video");
    expect(result.ok).toBe(true);
    expect(request.mock.calls.map(([url]) => url)).toEqual([primary, primary, mirror]);
  });

  it("uses the page manifest when only a ranged audio resource was observed", async () => {
    resources.push(`${played}&range=0-30`);
    vi.stubGlobal("fetch", async () => Response.json(manifest([{ baseUrl: primary, backupUrl: [mirror] }])));
    expect(await lesson.probeTab(42, true)).toMatchObject({
      audioUrl: primary, saveVideoUrl: picture, saveKind: "dash", audioCandidates: [primary, mirror],
    });
  });

  it.each([
    ["empty", () => new Response(new Uint8Array())],
    ["partial", () => new Response(sample, { status: 206, headers: { "Content-Range": "bytes 0-99/5000" } })],
    ["unreadable", () => new Response("not a soundtrack")],
    ["network error", () => { throw new TypeError("Network error"); }],
  ])("recovers from %s responses without uploading the broken bytes", async (_, badResponse) => {
    window.__INITIAL_STATE__ = null;
    window.__playinfo__ = manifest([{ baseUrl: primary, backupUrl: [mirror] }]);
    vi.stubGlobal("fetch", async (url) => url === mirror ? respondWithAudio() : badResponse());
    const probed = await lesson.probeTab(42, true);
    const result = await lesson.soundtrackForAudio(watch, probed, "Video");
    expect(result.ok).toBe(true);
    expect(Buffer.from(await result.blob.arrayBuffer())).toEqual(sample);
    expect(globalThis.MindGraphVideoStore.saveCurrent).toHaveBeenCalledOnce();
  });

  it("reports failed downloads separately from missing audio and limits retries to trusted mirrors", async () => {
    window.__INITIAL_STATE__ = null;
    window.__playinfo__ = manifest([{ baseUrl: primary, backupUrl: [primary, "https://bilivideo.com.invalid/a.m4s"] }]);
    const request = vi.fn(async () => new Response(null, { status: 403 }));
    vi.stubGlobal("fetch", request);
    const stages = [];
    const result = await globalThis.MindGraphVideoMindmap.transcriptForTab(42, (stage) => stages.push(stage));
    expect(stages).toContain("downloading");
    expect(result).toEqual({ ok: false, error: "videoLessonUnreadable" });
    expect(request.mock.calls.map(([url]) => url)).toEqual([primary, primary]);
    expect(lesson.uploadAudio).not.toHaveBeenCalled();
  });
});

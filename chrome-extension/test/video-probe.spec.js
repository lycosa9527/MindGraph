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

describe("video probe", () => {
  const probe = loadModule("capture/video-probe.js", "MindGraphVideoProbe");

  it("keeps the lesson soundtrack separate from an unrelated page file", () => {
    const media = loadModule("capture/video-media.js", "MindGraphVideoMedia");
    expect(media.lessonFromHost("www.bilibili.com", { data: { dash: { audio: [] } } })).toBe("");
    expect(probe.httpMediaUrl("blob:https://www.bilibili.com/abc")).toBe("");
    const note = media.lessonFromHost("www.xiaohongshu.com", {
      note: {
        noteDetailMap: {
          abc: {
            note: {
              video: { media: { stream: { h264: [{ masterUrl: "https://cdn.example/note.mp4", width: 720 }] } } },
            },
          },
        },
      },
      other: { masterUrl: "https://cdn.example/not-the-video.mp4" },
    });
    expect(note).toBe("https://cdn.example/note.mp4");
    expect(media.lessonFromHost("www.xiaohongshu.com", { user: { masterUrl: "https://cdn.example/avatar.mp4" } })).toBe("");
  });

  it("maps each server failure onto a popup string", () => {
    const lesson = loadModule("capture/video-lesson.js", "MindGraphVideoLesson");
    expect(lesson.errorKeyForVideo("ffmpeg_required", 503)).toBe("videoLessonFfmpeg");
    expect(lesson.errorKeyForVideo("ffmpeg_failed", 502)).toBe("videoLessonUnreadable");
    expect(lesson.errorKeyForVideo("not_audio", 400)).toBe("videoLessonUnreadable");
    expect(lesson.errorKeyForVideo("audio_unreadable", 400)).toBe("videoLessonUnreadable");
    expect(lesson.errorKeyForVideo("audio_too_large", 413)).toBe("videoLessonTooLarge");
    expect(lesson.errorKeyForVideo("asr_failed", 502)).toBe("videoLessonTranscribeFailed");
    expect(lesson.errorKeyForVideo("empty_transcript", 502)).toBe("videoLessonTranscribeFailed");
    expect(lesson.errorKeyForVideo("redis_unavailable", 503)).toBe("errServiceUnavailable");
    expect(lesson.errorKeyForVideo("llm_failed", 502)).toBe("videoLessonFailed");
    expect(lesson.errorKeyForVideo("docx_failed", 502)).toBe("videoLessonFailed");
    expect(lesson.errorKeyForVideo("other", 429)).toBe("errRateLimit");
    expect(lesson.errorKeyForVideo("other", 401)).toBe("errSettingsIncomplete");
    expect(lesson.errorKeyForVideo("", 413)).toBe("videoLessonTooLarge");
  });

  it("drops the site name from the video title", () => {
    expect(probe.cleanVideoTitle("睡眠课_哔哩哔哩_bilibili")).toBe("睡眠课");
    expect(probe.cleanVideoTitle("  笔记 - 小红书  ")).toBe("笔记");
    expect(probe.cleanVideoTitle("拆装玩具_国家中小学智慧教育平台")).toBe("拆装玩具");
    expect(probe.cleanVideoTitle("课堂 - YouTube")).toBe("课堂");
    expect(probe.cleanVideoTitle("笔记 | TikTok")).toBe("笔记");
    const longUrl = `https://cdn.example/${"a".repeat(9000)}`;
    expect(probe.httpMediaUrl(longUrl)).toBe(longUrl);
    expect(probe.httpMediaUrl(`https://cdn.example/${"a".repeat(21000)}`)).toBe("");
  });

  it("picks the SmartEdu 360p playlist and ignores documents", () => {
    const fixturePath = path.join(
      extensionRoot,
      "../tests/fixtures/doc-extract/smartedu/class_activity_b45c766e.json",
    );
    const detail = JSON.parse(fs.readFileSync(fixturePath, "utf8"));
    const url = probe.pickSmartEduPlaylist(detail);
    expect(url).toContain("x360");
    expect(url.endsWith(".m3u8")).toBe(true);
    expect(probe.pickSmartEduPlaylist({ relations: { pdf: "https://cdn.example/a.pdf" } })).toBe("");
    expect(probe.pickSmartEduFilm(detail)).toContain("1080");
  });

  it("uses the same film as the checklist, limited to the open class hour", () => {
    loadModule("doc-extract/smartedu/models.js", "MindGraphDocExtract");
    loadModule("doc-extract/smartedu/metadata.js", "MindGraphDocExtract");
    const fixturePath = path.join(
      extensionRoot,
      "../tests/fixtures/doc-extract/smartedu/class_activity_b45c766e.json",
    );
    const detail = JSON.parse(fs.readFileSync(fixturePath, "utf8"));
    const checklist = globalThis.MindGraphDocExtract.extractAssetsFromDetailJson(detail).find(
      (asset) => asset.localKind === "m3u8",
    );
    expect(probe.lessonFilmUrl(detail)).toBe(checklist.downloadUrl);
    const folder = new URL(checklist.downloadUrl).pathname.replace(/[^/]+$/, "");
    const sound = probe.pickSmartEduPlaylist(detail, folder);
    expect(sound).toContain("640x360");
    expect(new URL(sound).pathname.startsWith(folder)).toBe(true);

    const quality = {
      relations: {
        course_resource: [
          {
            id: "hour-1",
            title: "微课视频",
            resource_type_code: "micro_lesson_video",
            ti_items: [
              {
                ti_file_flag: "href-360p-m3u8",
                ti_storages: ["https://r1-ndr-private.ykt.cbern.com.cn/hour-1/640x360.m3u8"],
              },
              {
                ti_file_flag: "href-m3u8",
                ti_storages: ["https://r1-ndr-private.ykt.cbern.com.cn/hour-1/1920x1080.m3u8"],
              },
            ],
          },
          {
            id: "hour-2",
            title: "微课视频",
            resource_type_code: "micro_lesson_video",
            ti_items: [
              {
                ti_file_flag: "href-360p-m3u8",
                ti_storages: ["https://r1-ndr-private.ykt.cbern.com.cn/hour-2/640x360.m3u8"],
              },
              {
                ti_file_flag: "href-m3u8",
                ti_storages: ["https://r1-ndr-private.ykt.cbern.com.cn/hour-2/1920x1080.m3u8"],
              },
            ],
          },
        ],
      },
      resource_structure: {
        relations: [
          { id: "lesson_1", title: "第一课时", res_ref: ["$.relations.course_resource[0]"] },
          { id: "lesson_2", title: "第二课时", res_ref: ["$.relations.course_resource[1]"] },
        ],
      },
    };
    expect(probe.lessonFilmUrl(quality, "lesson_2")).toBe(
      "https://r1-ndr-private.ykt.cbern.com.cn/hour-2/1920x1080.m3u8",
    );
  });
});

describe("lesson mp4 signer", () => {
  const mp4 = loadModule("capture/video-mp4.js", "MindGraphVideoMp4");

  it("sends private lesson playlists through the checklist downloader", () => {
    const signed = "https://r1-ndr-private.ykt.cbern.com.cn/hour-1/1920x1080.m3u8?accessToken=abc";
    expect(mp4.lessonCdnPlaylist(signed)).toBe(true);
    expect(mp4.lessonCdnPlaylist("https://cdn.example/film.m3u8")).toBe(false);
    expect(mp4.withoutAccessToken(signed)).toBe(
      "https://r1-ndr-private.ykt.cbern.com.cn/hour-1/1920x1080.m3u8",
    );
  });
});

describe("highest quality media", () => {
  const media = loadModule("capture/video-media.js", "MindGraphVideoMedia");

  it("picks the tallest Bilibili picture and the richest audio", () => {
    const film = media.pickDashFilm({
      data: {
        dash: {
          video: [
            { id: 64, height: 720, bandwidth: 1000, codecs: "avc1.64001f", baseUrl: "https://cdn.example/720.m4s" },
            { id: 80, height: 1080, bandwidth: 2000, codecs: "avc1.640032", baseUrl: "https://cdn.example/1080.m4s" },
            { id: 120, height: 2160, bandwidth: 9000, codecs: "av01.0.13M.08", baseUrl: "https://cdn.example/av1.m4s" },
          ],
          audio: [
            { bandwidth: 64, baseUrl: "https://cdn.example/low.m4s" },
            { bandwidth: 192, baseUrl: "https://cdn.example/high.m4s" },
          ],
        },
      },
    });
    expect(film.videoUrl).toBe("https://cdn.example/1080.m4s");
    expect(film.audioUrl).toBe("https://cdn.example/high.m4s");
  });

  it("picks the widest Xiaohongshu stream inside the note", () => {
    const url = media.pickNoteFilm({
      note: {
        noteDetailMap: {
          abc: {
            note: {
              video: {
                media: {
                  stream: {
                    h264: [
                      { masterUrl: "https://cdn.example/720.mp4", width: 720, videoBitrate: 800 },
                      { masterUrl: "https://cdn.example/1080.mp4", width: 1080, videoBitrate: 2000 },
                    ],
                  },
                },
              },
            },
          },
        },
      },
      other: { masterUrl: "https://cdn.example/not-the-video.mp4", width: 4000 },
    });
    expect(url).toBe("https://cdn.example/1080.mp4");
  });

  it("picks the largest WeChat transcode", () => {
    const url = media.pickStateFilm({
      video_page_infos: [
        {
          mp_video_trans_info: [
            { url: "https://mpvideo.qpic.cn/low.mp4", width: 640 },
            { url: "https://mpvideo.qpic.cn/high.mp4", width: 1920 },
          ],
        },
      ],
    });
    expect(url).toBe("https://mpvideo.qpic.cn/high.mp4");
  });

  it("uses direct audio for the lesson and the smallest film otherwise", () => {
    const bili = media.lessonFromHost("www.bilibili.com", {
      data: {
        dash: {
          video: [
            { id: 80, height: 1080, bandwidth: 2000, codecs: "avc1.640032", baseUrl: "https://cdn.example/1080.m4s" },
          ],
          audio: [
            { bandwidth: 64, baseUrl: "https://cdn.example/speech.m4s" },
            { bandwidth: 192, baseUrl: "https://cdn.example/high.m4s" },
          ],
        },
      },
    });
    expect(bili).toBe("https://cdn.example/high.m4s");
    const note = media.lessonFromHost("www.xiaohongshu.com", {
      note: {
        noteDetailMap: {
          abc: {
            note: {
              video: {
                media: {
                  stream: {
                    h264: [
                      { masterUrl: "https://cdn.example/1080.mp4", width: 1080 },
                      { masterUrl: "https://cdn.example/360.mp4", width: 360 },
                    ],
                  },
                },
              },
            },
          },
        },
      },
    });
    expect(note).toBe("https://cdn.example/360.mp4");
    const wechat = media.lessonFromHost("mp.weixin.qq.com", {
      mp_video_trans_info: [
        { url: "https://mpvideo.qpic.cn/high.mp4", width: 1920 },
        { url: "https://mpvideo.qpic.cn/low.mp4", width: 640 },
      ],
    });
    expect(wechat).toBe("https://mpvideo.qpic.cn/low.mp4");
    const voiced = media.lessonFromHost("v.qq.com", {
      playlists: [
        { url: "https://cdn.example/film.mp4", width: 1080 },
        { url: "https://cdn.example/speech.m4a" },
      ],
    });
    expect(voiced).toBe("https://cdn.example/speech.m4a");
  });
});

describe("hls playlist", () => {
  const fetcher = loadModule("capture/video-fetch.js", "MindGraphVideoFetch");

  it("keeps the smaller rendition and the segment list", () => {
    const master = [
      "#EXTM3U",
      "#EXT-X-STREAM-INF:BANDWIDTH=800000",
      "360.m3u8",
      "#EXT-X-STREAM-INF:BANDWIDTH=2000000",
      "1080.m3u8",
    ].join("\n");
    expect(fetcher.lowestVariantUrl(master, "https://cdn.example/master.m3u8")).toBe(
      "https://cdn.example/360.m3u8",
    );
    const voiced = [
      "#EXTM3U",
      '#EXT-X-MEDIA:TYPE=AUDIO,URI="https://cdn.example/audio.m3u8",DEFAULT=YES',
      "#EXT-X-STREAM-INF:BANDWIDTH=800000",
      "360.m3u8",
    ].join("\n");
    expect(fetcher.audioRenditionUrl(voiced, "https://cdn.example/master.m3u8")).toBe(
      "https://cdn.example/audio.m3u8",
    );
    const media = ["#EXTM3U", "#EXTINF:6,", "seg0.ts", "#EXTINF:6,", "https://cdn.example/seg1.ts"].join("\n");
    expect(fetcher.mediaSegmentUrls(media, "https://cdn.example/a.m3u8")).toEqual([
      "https://cdn.example/seg0.ts",
      "https://cdn.example/seg1.ts",
    ]);
    expect(fetcher.mediaSegmentUrls('#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="k"\nseg.ts\n', "https://cdn.example/a.m3u8")).toBe(
      null,
    );
  });

  it("signs private lesson segments with the playlist token", () => {
    const segment = "https://r1-ndr-private.ykt.cbern.com.cn/hour-1/seg0.ts";
    expect(fetcher.signLessonUrl(segment, "abc")).toBe(`${segment}?accessToken=abc`);
    expect(fetcher.signLessonUrl(`${segment}?accessToken=abc`, "abc")).toBe(`${segment}?accessToken=abc`);
    expect(fetcher.signLessonUrl("https://cdn.example/seg0.ts", "abc")).toBe("https://cdn.example/seg0.ts");
  });
});

describe("video lesson wiring", () => {
  it("holds the soundtrack in IndexedDB and the job id in session", () => {
    const store = fs.readFileSync(path.join(extensionRoot, "capture/video-store.js"), "utf8");
    const lesson = fs.readFileSync(path.join(extensionRoot, "capture/video-lesson.js"), "utf8");
    const panel = fs.readFileSync(path.join(extensionRoot, "capture-panel.js"), "utf8");
    const background = fs.readFileSync(path.join(extensionRoot, "background.js"), "utf8");
    const manifest = fs.readFileSync(path.join(extensionRoot, "manifest.json"), "utf8");
    const html = fs.readFileSync(path.join(extensionRoot, "popup.html"), "utf8");
    expect(store).toContain('const DB_NAME = "mindgraph-capture"');
    expect(store).toContain('const STORE_NAME = "video-audio"');
    expect(store).toContain("indexedDB.open(DB_NAME, 1)");
    expect(lesson).toContain("keepSoundtrack");
    expect(panel).toContain("mindgraphVideoLesson");
    expect(lesson).not.toContain("chrome.storage.local.set");
    expect(background).toContain('importScripts("capture/video-notify.js")');
    expect(background).toContain('importScripts("capture/video-fetch.js")');
    expect(background).toContain('importScripts("capture/video-lesson.js")');
    const fetcher = fs.readFileSync(path.join(extensionRoot, "capture/video-fetch.js"), "utf8");
    expect(fetcher).toContain("declarativeNetRequest");
    expect(fetcher).toContain("tabIds: [-1]");
    expect(manifest).toContain("declarativeNetRequestWithHostAccess");
    expect(background).toContain('importScripts("capture/video-platform-url.js")');
    expect(background).toContain('importScripts("capture/video-youtube.js")');
    expect(background).toContain('importScripts("capture/video-byte.js")');
    expect(background).toContain('importScripts("capture/video-platforms.js")');
    expect(background).toContain('importScripts("capture/video-common.js")');
    expect(background).toContain('importScripts("capture/video-media.js")');
    expect(background).toContain('importScripts("capture/video-codec.js")');
    expect(lesson).toContain('"capture/video-codec.js"');
    expect(panel).toContain("downloadable");
    expect(lesson).toContain('"capture/video-platform-url.js"');
    expect(lesson).toContain('"capture/video-youtube.js"');
    expect(lesson).toContain('"capture/video-byte.js"');
    expect(lesson).toContain('"capture/video-bilibili.js"');
    expect(background).toContain('importScripts("capture/video-bilibili.js")');
    expect(lesson).toContain('"capture/video-platforms.js"');
    expect(lesson).toContain("text.length > 20000");
    expect(background).toContain('importScripts("popup-job.js")');
    expect(background).toContain('importScripts("capture/video-download-status.js")');
    expect(background).toContain('importScripts("capture/video-mp4.js")');
    expect(background).toContain('importScripts("capture/video-watch-register.js")');
    expect(lesson).toContain("collectPageVideoAsync");
    const mp4 = fs.readFileSync(path.join(extensionRoot, "capture/video-mp4.js"), "utf8");
    expect(mp4).toContain("saveToFolder");
    expect(mp4).toContain("downloadHlsAsMp4");
    expect(mp4).toContain("createClipProgress");
    expect(panel).toContain("formatClipProgress");
    expect(html).toContain("capture/video-download-status.js");
    expect(html).toContain('src="popup-job.js"');
    expect(panel).toContain("clipIsActive");
    expect(panel).toContain("lessonIsActive");
    expect(background).toContain('importScripts("capture/video-remux.js")');
    expect(background).toContain('importScripts("capture/video-folder.js")');
    const folder = fs.readFileSync(path.join(extensionRoot, "capture/video-folder.js"), "utf8");
    expect(folder).toContain("saveCombined");
    expect(folder).toContain("onBytes");
    expect(folder).toContain("url: href");
    expect(mp4).not.toContain("downloadToFolder");
    expect(mp4).not.toContain(".m4a");
    expect(background).toContain('importScripts("capture/mp4-merge.js")');
    expect(html).toContain('id="btn-video-mp4"');
    expect(html).toContain('id="download-video"');
    expect(html).toContain('id="btn-video-lesson"');
    expect(html).toContain('id="capture-video"');
    expect(html).not.toContain('id="capture-video-steps"');
    expect(panel).toContain("videoLessonDownloading");
    expect(panel).toContain("videoLessonComplete");
    expect(lesson).toContain('stage: "downloading"');
    expect(lesson).toContain('stage: "extracting"');
    expect(lesson).toContain('stage: "saving"');
    const notify = fs.readFileSync(path.join(extensionRoot, "capture/video-notify.js"), "utf8");
    expect(notify).not.toContain("windows.create");
    expect(lesson).not.toContain("ensureVisible");
  });
});

describe("mp4 merge", () => {
  it("joins a video track and an audio track", async () => {
    loadModule("vendor/mp4box.all.js", "MP4Box");
    const merge = loadModule("capture/mp4-merge.js", "MindGraphMp4Merge");
    const video = fs.readFileSync(path.join(extensionRoot, "test/fixtures/tiny-video.mp4"));
    const audio = fs.readFileSync(path.join(extensionRoot, "test/fixtures/tiny-audio.m4a"));
    const out = await merge.mergeIsoTracks(video, audio);
    const text = Buffer.from(out).toString("latin1");
    expect(text.includes("ftyp")).toBe(true);
    expect(text.includes("vide")).toBe(true);
    expect(text.includes("soun")).toBe(true);
    const sound = await merge.extractAudioTrack(out);
    const soundText = Buffer.from(sound).toString("latin1");
    expect(soundText.includes("ftyp")).toBe(true);
    expect(soundText.includes("soun")).toBe(true);
    expect(soundText.includes("vide")).toBe(false);
    expect(sound.byteLength).toBeLessThan(out.byteLength);
    loadModule("vendor/mux.js", "muxjs");
    const hls = loadModule("doc-extract/smartedu/hls-mp4.js", "MindGraphDocExtract");
    const ts = fs.readFileSync(path.join(extensionRoot, "test/fixtures/tiny-lesson.ts"));
    const film = await hls.transmuxTransportStream([ts]).arrayBuffer();
    const fromTs = await merge.extractAudioTrack(new Uint8Array(film));
    const fromTsText = Buffer.from(fromTs).toString("latin1");
    expect(fromTsText.includes("soun")).toBe(true);
    expect(fromTsText.includes("vide")).toBe(false);
    const fetchApi = loadModule("capture/video-fetch.js", "MindGraphVideoFetch");
    const filmBlob = new Blob([out], { type: "video/mp4" });
    const soundtrack = await fetchApi.keepSoundtrack(filmBlob);
    const sent = Buffer.from(await soundtrack.arrayBuffer());
    expect(sent.toString("latin1").includes("vide")).toBe(false);
    expect(sent.length).toBeLessThan(out.byteLength);
    const picture = new Blob([video], { type: "video/mp4" });
    await expect(fetchApi.keepSoundtrack(picture)).rejects.toMatchObject({ code: "audio_unreadable" });
  });

  it("joins a large pair on disk into one mp4", async () => {
    loadModule("vendor/mp4box.all.js", "MP4Box");
    const remux = loadModule("capture/video-remux.js", "MindGraphVideoRemux");
    const merge = loadModule("capture/mp4-merge.js", "MindGraphMp4Merge");
    const video = fs.readFileSync(path.join(extensionRoot, "test/fixtures/tiny-video.mp4"));
    const audio = fs.readFileSync(path.join(extensionRoot, "test/fixtures/tiny-audio.m4a"));

    /**
     * @param {Buffer} bytes
     * @returns {{ size: number, slice: (start: number, end: number) => { arrayBuffer: () => Promise<ArrayBuffer> } }}
     */
    function asFile(bytes) {
      return {
        size: bytes.length,
        slice(start, end) {
          const part = bytes.subarray(start, end);
          return {
            arrayBuffer() {
              return Promise.resolve(Uint8Array.from(part).buffer);
            },
          };
        },
      };
    }

    const chunks = [];
    await remux.remuxFiles(asFile(video), asFile(audio), {
      write(chunk) {
        chunks.push(Uint8Array.from(chunk));
        return Promise.resolve();
      },
    });
    const out = Buffer.concat(chunks);
    const text = out.toString("latin1");
    expect(text.includes("ftyp")).toBe(true);
    expect(text.includes("vide")).toBe(true);
    expect(text.includes("soun")).toBe(true);
    const sound = await merge.extractAudioTrack(out);
    const soundText = Buffer.from(sound).toString("latin1");
    expect(soundText.includes("soun")).toBe(true);
    expect(soundText.includes("vide")).toBe(false);
    expect(sound.byteLength).toBeGreaterThan(32);
    const kept = await merge.mergeIsoTracks(out, new Uint8Array());
    expect(kept.byteLength).toBe(out.length);
    const payloadAt = out.indexOf(Buffer.from("mdat")) + 4;
    expect(out.subarray(payloadAt, payloadAt + 16)).toEqual(video.subarray(48, 64));
  });
});

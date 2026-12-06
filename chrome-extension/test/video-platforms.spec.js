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

describe("platform films", () => {
  loadModule("capture/video-platform-url.js", "MindGraphVideoPlatformUrl");
  loadModule("capture/video-youtube.js", "MindGraphVideoYouTube");
  loadModule("capture/video-byte.js", "MindGraphVideoByte");
  const platforms = loadModule("capture/video-platforms.js", "MindGraphVideoPlatforms");
  const media = loadModule("capture/video-media.js", "MindGraphVideoMedia");

  const youtube = {
    videoDetails: { isLive: false },
    streamingData: {
      formats: [
        {
          itag: 18,
          height: 360,
          mimeType: "video/mp4; codecs=\"avc1.42001E, mp4a.40.2\"",
          url: "https://rr.googlevideo.com/videoplayback?itag=18&sig=prog",
        },
      ],
      adaptiveFormats: [
        {
          itag: 137,
          height: 1080,
          bitrate: 4000000,
          mimeType: "video/mp4; codecs=\"avc1.640028\"",
          url: "https://rr.googlevideo.com/videoplayback?itag=137&sig=v",
        },
        {
          itag: 248,
          height: 1080,
          mimeType: "video/webm; codecs=\"vp9\"",
          url: "https://rr.googlevideo.com/videoplayback?itag=248&sig=webm",
        },
        {
          itag: 140,
          bitrate: 128000,
          mimeType: "audio/mp4; codecs=\"mp4a.40.2\"",
          url: "https://rr.googlevideo.com/videoplayback?itag=140&sig=a",
        },
        {
          itag: 251,
          bitrate: 160000,
          mimeType: "audio/webm; codecs=\"opus\"",
          url: "https://rr.googlevideo.com/videoplayback?itag=251&sig=opus",
        },
        {
          itag: 136,
          height: 720,
          mimeType: "video/mp4; codecs=\"avc1.4d401f\"",
          signatureCipher: "s=abc&sp=sig&url=https%3A%2F%2Frr.googlevideo.com%2Fvideoplayback",
        },
      ],
    },
  };

  it("keeps the tallest YouTube H.264 picture and the AAC sound", () => {
    const film = platforms.pickYouTubeFilm(youtube, []);
    expect(film.saveKind).toBe("dash");
    expect(film.saveVideoUrl).toContain("itag=137");
    expect(film.saveAudioUrl).toContain("itag=140");
    expect(film.saveVideoUrl).not.toContain("itag=248");
    const playing = "https://rr.googlevideo.com/videoplayback?itag=299&mime=video%2Fmp4&n=transformed&range=0-999&sig=keep";
    const heard = "https://rr.googlevideo.com/videoplayback?itag=140&mime=audio%2Fmp4&n=transformed&range=0-10&sig=keep";
    const live = platforms.pickYouTubeFilm(youtube, [{ name: playing }, { name: heard }]);
    expect(live.saveVideoUrl).toBe(platforms.stripPlayback(playing));
    expect(live.saveVideoUrl).not.toContain("range=");
    expect(live.saveVideoUrl).toContain("sig=keep");
    expect(live.saveAudioUrl).not.toContain("range=");
    expect(platforms.pickYouTubeFilm({ videoDetails: { isLive: true }, streamingData: youtube.streamingData }, [])).toBe(
      null,
    );
  });

  it("saves the current TikTok and Douyin film, preferring H.264", () => {
    const tiktok = {
      __DEFAULT_SCOPE__: {
        "webapp.video-detail": {
          itemInfo: {
            itemStruct: {
              video: {
                bitrateInfo: [
                  {
                    Bitrate: 800000,
                    CodecType: "h264",
                    PlayAddr: { UrlList: ["https://v16.tiktokcdn.com/low.mp4"], Width: 576, Height: 1024 },
                  },
                  {
                    Bitrate: 2500000,
                    CodecType: "h265",
                    PlayAddr: { UrlList: ["https://v16.tiktokcdn.com/hevc.mp4"], Width: 1080, Height: 1920 },
                  },
                  {
                    Bitrate: 2000000,
                    CodecType: "h264",
                    PlayAddr: { UrlList: ["https://v16.tiktokcdn.com/high.mp4"], Width: 1080, Height: 1920 },
                  },
                ],
              },
            },
          },
        },
      },
    };
    expect(platforms.pickByteFilm(tiktok, "https://www.tiktok.com/@name/video/1").saveVideoUrl).toBe(
      "https://v16.tiktokcdn.com/high.mp4",
    );
    expect(platforms.smallestByteFilm(tiktok, "")).toBe("https://v16.tiktokcdn.com/low.mp4");
    const watermark = {
      __DEFAULT_SCOPE__: {
        "webapp.video-detail": {
          itemInfo: {
            itemStruct: {
              video: {
                playAddr: "https://v16.tiktokcdn.com/clean.mp4",
                downloadAddr: "https://v16.tiktokcdn.com/wm.mp4",
              },
            },
          },
        },
      },
    };
    expect(platforms.pickByteFilm(watermark, "https://www.tiktok.com/@name/video/1").saveVideoUrl).toBe(
      "https://v16.tiktokcdn.com/clean.mp4",
    );
    const hevcLesson = {
      aweme_detail: {
        video: {
          bit_rate: [
            { bit_rate: 100, isH265: 1, height: 320, play_addr: { url_list: ["https://v3.douyinvod.com/tiny-hevc"] } },
          ],
          play_addr_h264: { url_list: ["https://v3.douyinvod.com/only-h264.mp4"] },
        },
      },
    };
    expect(platforms.smallestByteFilm(hevcLesson, "")).toBe("https://v3.douyinvod.com/only-h264.mp4");
    const douyin = {
      21: {
        aweme: {
          detail: {
            video: {
              bitRateList: [
                { bitRate: 1000, isH265: 1, width: 1080, height: 1920, playAddr: [{ src: "https://v3.douyinvod.com/hevc" }] },
                { bitRate: 900, isH265: 0, width: 720, height: 1280, playAddr: [{ src: "https://v3.douyinvod.com/low" }] },
                { bitRate: 2000, isH265: 0, width: 1080, height: 1920, playAddr: [{ src: "https://v3.douyinvod.com/high" }] },
              ],
            },
          },
        },
      },
    };
    expect(platforms.pickByteFilm(douyin, "").saveVideoUrl).toBe("https://v3.douyinvod.com/high");
    const feed = {
      aweme_list: [
        { aweme_id: "111", video: { playAddr: "https://v3.douyinvod.com/other" } },
        { aweme_id: "222", video: { playAddr: "https://v3.douyinvod.com/this" } },
      ],
    };
    expect(platforms.pickByteFilm(feed, "https://www.douyin.com/video/222").saveVideoUrl).toBe(
      "https://v3.douyinvod.com/this",
    );
    const hevcOnly = {
      aweme_detail: {
        video: {
          bit_rate: [
            { bit_rate: 4000000, isH265: 1, play_addr: { url_list: ["https://v3.douyinvod.com/hevc-only"] } },
          ],
          play_addr_h264: { url_list: ["https://v3.douyinvod.com/h264.mp4"] },
        },
      },
    };
    expect(platforms.pickByteFilm(hevcOnly, "").saveVideoUrl).toBe("https://v3.douyinvod.com/h264.mp4");
    const watermarked = {
      aweme_detail: {
        video: { play_addr: { url_list: ["https://www.iesdouyin.com/aweme/v1/playwm/abc/?video_id=1"] } },
      },
    };
    expect(platforms.pickByteFilm(watermarked, "").saveVideoUrl).toBe(
      "https://www.iesdouyin.com/aweme/v1/play/abc/?video_id=1",
    );
    const playing = {
      location: { hostname: "www.douyin.com", href: "https://www.douyin.com/jingxuan" },
      document: {
        getElementById() {
          return null;
        },
        documentElement: { dataset: { mgWatched: JSON.stringify(["https://v3.douyinvod.com/from-player"]) } },
      },
    };
    expect(platforms.collectSave(playing).saveVideoUrl).toBe("https://v3.douyinvod.com/from-player");
    const mixed = {
      location: { hostname: "www.douyin.com", href: "https://www.douyin.com/jingxuan" },
      document: {
        getElementById() {
          return null;
        },
        documentElement: {
          dataset: {
            mgWatched: JSON.stringify([
              "https://v26-web.douyinvod.com/film",
              "https://www.douyin.com/aweme/v1/play/?video_id=1",
              "https://mon.tiktokv.com/monitor",
            ]),
          },
        },
      },
    };
    expect(platforms.collectSave(mixed).saveVideoUrl).toBe("https://v26-web.douyinvod.com/film");
    const monitor = {
      location: { hostname: "www.tiktok.com", href: "https://www.tiktok.com/foryou" },
      document: {
        getElementById() {
          return null;
        },
        documentElement: { dataset: { mgWatched: JSON.stringify(["https://mon.tiktokv.com/monitor"]) } },
      },
    };
    expect(platforms.collectSave(monitor)).toBe(null);
  });

  it("asks Douyin for the H.264 file when the page has none", async () => {
    const previous = globalThis.fetch;
    globalThis.fetch = async (url) => {
      if (String(url).includes("/aweme/detail/")) {
        return {
          ok: true,
          text: async () => JSON.stringify({
            aweme_detail: { video: { play_addr_h264: { url_list: ["https://v3.douyinvod.com/detail.mp4"] } } },
          }),
        };
      }
      return { ok: false, text: async () => "" };
    };
    try {
      const film = await platforms.collectSaveAsync({
        location: { hostname: "www.douyin.com", href: "https://www.douyin.com/video/123456789012" },
        document: { getElementById() { return null; }, documentElement: { dataset: {} } },
      });
      expect(film.saveVideoUrl).toBe("https://v3.douyinvod.com/detail.mp4");
    } finally {
      globalThis.fetch = previous;
    }
  });

  it("saves Vimeo, Dailymotion, Reddit, and a direct social MP4", () => {
    const vimeo = platforms.pickVimeoFilm({
      request: {
        files: {
          progressive: [
            { mime: "video/mp4", height: 720, url: "https://vod.akamaized.net/720.mp4" },
            { mime: "video/mp4", height: 1080, url: "https://vod.akamaized.net/1080.mp4" },
          ],
        },
      },
    });
    expect(vimeo.saveVideoUrl).toBe("https://vod.akamaized.net/1080.mp4");
    const clear = platforms.pickVimeoFilm({
      request: {
        files: {
          progressive: [],
          hls: {
            cdns: {
              fastly: {
                avc_url: "https://cdn.example/drm/master.m3u8",
                url: "https://cdn.example/clear/master.m3u8",
              },
            },
          },
        },
      },
    });
    expect(clear.saveVideoUrl).toBe("https://cdn.example/clear/master.m3u8");
    expect(platforms.pickVimeoFilm({
      request: {
        files: {
          hls: { cdns: { fastly: { url: "https://cdn.example/drm/master.m3u8" } } },
        },
      },
    })).toBe(null);
    const motion = platforms.pickDailymotionFilm({
      metadata: {
        qualities: {
          auto: [{ type: "application/x-mpegURL", url: "https://cdn.example/auto.m3u8" }],
          380: [{ type: "video/mp4", url: "https://cdn.example/380.mp4" }],
          720: [{ type: "video/mp4", url: "https://cdn.example/720.mp4" }],
        },
      },
    });
    expect(motion.saveKind).toBe("file");
    expect(motion.saveVideoUrl).toBe("https://cdn.example/720.mp4");
    const reddit = platforms.pickRedditFilm({
      playbackMp4s: {
        permutations: [
          {
            source: { url: "https://v.redd.it/abc/DASH_720.mp4", dimensions: { width: 720, height: 1280 } },
            audio: { url: "https://v.redd.it/abc/DASH_AUDIO.mp4" },
          },
          {
            source: { url: "https://v.redd.it/abc/DASH_1080.mp4", dimensions: { width: 1080, height: 1920 } },
            audio: { url: "https://v.redd.it/abc/DASH_AUDIO.mp4" },
          },
        ],
      },
    });
    expect(reddit.saveKind).toBe("dash");
    expect(reddit.saveVideoUrl).toContain("DASH_1080.mp4");
    expect(reddit.saveAudioUrl).toContain("DASH_AUDIO.mp4");
    const page = {
      location: { hostname: "www.instagram.com", href: "https://www.instagram.com/reel/abc/" },
      document: {
        querySelector(selector) {
          if (selector.includes("og:video:secure_url")) {
            return { getAttribute: () => "https://scontent.cdninstagram.com/o1/v/t2/clip.mp4?token=1" };
          }
          return null;
        },
      },
    };
    expect(platforms.collectSave(page).saveVideoUrl).toContain("clip.mp4");
    const saved = media.collectSaveTarget({
      location: { hostname: "www.youtube.com", href: "https://www.youtube.com/watch?v=abc" },
      document: { getElementById() { return null; } },
      ytInitialPlayerResponse: youtube,
      performance: { getEntriesByType() { return []; } },
    });
    expect(saved.saveVideoUrl).toContain("itag=137");
    expect(media.collectLessonTarget({
      location: { hostname: "www.youtube.com", href: "https://www.youtube.com/watch?v=abc" },
      document: { getElementById() { return null; } },
      ytInitialPlayerResponse: youtube,
      performance: { getEntriesByType() { return []; } },
    })).toContain("itag=140");
  });

  it("reads the soundtrack field each Chinese player actually publishes", () => {
    const haokan = media.collectLessonTarget({
      location: { hostname: "haokan.baidu.com", href: "https://haokan.baidu.com/v?vid=1" },
      __PRELOADED_STATE__: {
        curVideoMeta: {
          html5_playurl: "https://baijiahao.baidu.com/s?id=1",
          playurl: "https://vdept3.bdstatic.com/clip.mp4?auth_key=1",
        },
      },
    });
    expect(haokan).toBe("https://vdept3.bdstatic.com/clip.mp4?auth_key=1");
    const acfun = media.collectLessonTarget({
      location: { hostname: "www.acfun.cn", href: "https://www.acfun.cn/v/ac1" },
      videoInfo: {
        currentVideoInfo: {
          ksPlayJson: JSON.stringify({
            adaptationSet: [{ representation: [{ url: "https://tx-safety-video.acfun.cn/film.m3u8?pkey=1" }] }],
          }),
        },
      },
    });
    expect(acfun).toBe("https://tx-safety-video.acfun.cn/film.m3u8?pkey=1");
    const qq = media.collectLessonTarget({
      location: { hostname: "v.qq.com", href: "https://v.qq.com/x/page/abc.html" },
      __VINFO_DATA__: { playInfo: { url: "https://video.qq.com/clip.mp4" } },
    });
    expect(qq).toBe("https://video.qq.com/clip.mp4");
    const mango = media.collectSaveTarget({
      location: { hostname: "www.mgtv.com", href: "https://www.mgtv.com/b/1/2.html" },
      VIDEOINFO: { stream: { url: "https://cdn.mgtv.com/clip.m3u8" } },
    });
    expect(mango.saveKind).toBe("hls");
    expect(mango.saveVideoUrl).toBe("https://cdn.mgtv.com/clip.m3u8");
    const kuaishou = media.collectLessonTarget({
      location: { hostname: "www.kuaishou.com", href: "https://www.kuaishou.com/short-video/abc" },
      __APOLLO_STATE__: { photo: { playurl: "https://v.kuaishou.com/clip.mp4" } },
    });
    expect(kuaishou).toBe("https://v.kuaishou.com/clip.mp4");
    const iqiyi = media.collectLessonTarget({
      location: { hostname: "www.iqiyi.com", href: "https://www.iqiyi.com/v_1.html" },
      QiyiPlayerProphetData: { video: { url: "https://cache.video.iqiyi.com/clip.mp4" } },
    });
    expect(iqiyi).toBe("https://cache.video.iqiyi.com/clip.mp4");
  });
});

describe("h264 and av1 on any page", () => {
  const codec = loadModule("capture/video-codec.js", "MindGraphVideoCodec");

  it("prefers an H.264 file and still accepts AV1", () => {
    expect(codec.kindFromText('video/mp4; codecs="avc1.640028"')).toBe("h264");
    expect(codec.kindFromText("https://cdn.example/master.m3u8?codecs=av01.0.05M.08")).toBe("av1");
    expect(codec.kindFromText("hvc1.1.6.L93.B0")).toBe("");
    const h264 = new Uint8Array([0, 0, 0, 32, 102, 116, 121, 112, 97, 118, 99, 49]);
    expect(codec.kindFromBytes(h264)).toBe("h264");
    const av1 = codec.kindFromBytes(new TextEncoder().encode("....av01...."));
    expect(av1).toBe("av1");
    const page = {
      document: {
        querySelectorAll() {
          return [{ currentSrc: "https://cdn.example/film.mp4?codecs=av01.0.05M.08", src: "" }];
        },
      },
      performance: {
        getEntriesByType() {
          return [{ name: "https://cdn.example/high.mp4?codecs=avc1.4d401f" }];
        },
      },
    };
    const picked = codec.pickCoded(codec.collectCandidates(page));
    expect(picked.kind).toBe("h264");
    expect(picked.url).toContain("avc1.4d401f");
  });
});

describe("common player APIs", () => {
  const common = loadModule("capture/video-common.js", "MindGraphVideoCommon");

  it("reads Streamable, Twitch clips, Loom, Pinterest, and Bluesky", async () => {
    const previous = globalThis.fetch;
    globalThis.fetch = async (url, init) => {
      const target = String(url);
      if (target.includes("api.streamable.com")) {
        return {
          ok: true,
          json: async () => ({
            files: {
              "mp4-mobile": { url: "https://cdn.streamable.com/mobile.mp4" },
              mp4: { url: "https://cdn.streamable.com/full.mp4" },
            },
          }),
        };
      }
      if (target.includes("gql.twitch.tv") && init && String(init.body).includes("videoQualities")) {
        return {
          ok: true,
          json: async () => ({
            data: { clip: { videoQualities: [
              { quality: "360", sourceURL: "https://clips-media.twitch.tv/low.mp4" },
              { quality: "1080", sourceURL: "https://clips-media.twitch.tv/high.mp4" },
            ] } },
          }),
        };
      }
      if (target.includes("gql.twitch.tv")) {
        return {
          ok: true,
          json: async () => ([{
            data: { clip: { playbackAccessToken: { signature: "sig", value: "tok" } } },
          }]),
        };
      }
      if (target.includes("transcoded-url")) {
        return { ok: true, json: async () => ({ url: "https://cdn.loom.com/session.mp4?id=1" }) };
      }
      if (target.includes("getPostThread")) {
        return {
          ok: true,
          json: async () => ({
            thread: { post: { embed: { playlist: "https://video.bsky.app/watch/abc/playlist.m3u8" } } },
          }),
        };
      }
      return { ok: false, json: async () => null };
    };
    try {
      const streamable = await common.collectFromPage("https://streamable.com/abc123");
      expect(streamable.saveVideoUrl).toBe("https://cdn.streamable.com/full.mp4");
      const clip = await common.collectFromPage("https://www.twitch.tv/name/clip/FunnyClip");
      expect(clip.saveVideoUrl).toContain("https://clips-media.twitch.tv/high.mp4");
      expect(clip.saveVideoUrl).toContain("sig=sig");
      const loom = await common.collectFromPage("https://www.loom.com/share/abcdef");
      expect(loom.saveVideoUrl).toContain("cdn.loom.com/session.mp4");
      const sky = await common.collectFromPage("https://bsky.app/profile/user.bsky.social/post/xyz");
      expect(sky.saveKind).toBe("hls");
      expect(sky.saveVideoUrl).toBe("https://video.cdn.bsky.app/hls/abc/playlist.m3u8");
      const pin = common.pickPinterestHtml(
        '<script>"url":"https:\\/\\/v1.pinimg.com\\/videos\\/720p\\/clip.mp4"</script>',
      );
      expect(pin.saveVideoUrl).toBe("https://v1.pinimg.com/videos/720p/clip.mp4");
    } finally {
      globalThis.fetch = previous;
    }
  });
});

describe("watch pages", () => {
  const urls = loadModule("capture/video-platform-url.js", "MindGraphVideoPlatformUrl");

  it("counts a player page as a video and leaves the homepage alone", () => {
    const pages = [
      ["youtube.com", "https://www.youtube.com/watch?v=jNQXAC9IVRw", true],
      ["youtube.com", "https://www.youtube.com/", false],
      ["youtu.be", "https://youtu.be/jNQXAC9IVRw", true],
      ["www.tiktok.com", "https://www.tiktok.com/@name/video/123456789012345", true],
      ["www.douyin.com", "https://www.douyin.com/video/123456789012", true],
      ["vimeo.com", "https://vimeo.com/76979871", true],
      ["www.dailymotion.com", "https://www.dailymotion.com/video/x8k1k0a", true],
      ["www.bilibili.com", "https://www.bilibili.com/video/BV1eJs86MEnX/", true],
      ["v.qq.com", "https://v.qq.com/x/cover/abc/def.html", true],
      ["v.youku.com", "https://v.youku.com/v_show/id_XMz.html", true],
      ["www.iqiyi.com", "https://www.iqiyi.com/v_abc.html", true],
      ["haokan.baidu.com", "https://haokan.baidu.com/v?vid=1", true],
      ["www.acfun.cn", "https://www.acfun.cn/v/ac1", true],
      ["www.mgtv.com", "https://www.mgtv.com/b/1/2.html", true],
      ["www.kuaishou.com", "https://www.kuaishou.com/short-video/abc", true],
      ["www.ixigua.com", "https://www.ixigua.com/7123456789012345678", true],
      ["weibo.com", "https://weibo.com/tv/show/1", true],
      ["v.redd.it", "https://v.redd.it/abc123", true],
      ["www.reddit.com", "https://www.reddit.com/r/videos/comments/abc", false],
      ["www.twitch.tv", "https://www.twitch.tv/name/clip/FunnyClip", true],
      ["www.twitch.tv", "https://www.twitch.tv/name", false],
      ["www.loom.com", "https://www.loom.com/share/abcdef", true],
      ["streamable.com", "https://streamable.com/abc123", true],
      ["www.instagram.com", "https://www.instagram.com/reel/abc/", true],
      ["www.instagram.com", "https://www.instagram.com/", false],
    ];
    pages.forEach((item) => {
      expect(urls.isWatchHref(item[0], item[1]), item[1]).toBe(item[2]);
    });
  });
});

describe("bilibili nano player", () => {
  const bili = loadModule("capture/video-bilibili.js", "MindGraphVideoBilibili");
  loadModule("capture/video-media.js", "MindGraphVideoMedia");

  it("hashes the playurl signature", () => {
    expect(bili.md5("abc")).toBe("900150983cd24fb0d6963f7d28e17f72");
    const signed = bili.signQuery(
      { bvid: "BV1eJs86MEnX", cid: 43743119654, qn: 80, fnver: 0, fnval: 4048, fourk: 1 },
      "2590160e9f5142d4a501feda0490f3bd",
      "34ba9c5c4a824b368e9c053be34016bd",
      1796571572,
    );
    expect(signed).toContain("bvid=BV1eJs86MEnX");
    expect(signed).toContain("wts=1796571572");
    expect(signed).toMatch(/w_rid=[0-9a-f]{32}$/);
  });

  it("treats a BV watch page as a video when the player has not published a soundtrack", () => {
    expect(bili.isWatchPage("www.bilibili.com", { bvid: "BV1eJs86MEnX", cid: 43743119654 }, "/video/BV1eJs86MEnX/")).toBe(true);
    expect(bili.isWatchPage("www.bilibili.com", null, "/video/BV1eJs86MEnX/")).toBe(true);
    expect(bili.isWatchPage("example.com", { bvid: "BV1eJs86MEnX", cid: 1 }, "/video/BV1eJs86MEnX/")).toBe(false);
  });

  it("keeps the audio segment the player already requested", () => {
    const played = bili.pickPlayedDash([
      "https://upos.bilivideo.com/a-1-80.m4s?deadline=1",
      "https://upos.bilivideo.com/a-1-30232.m4s?deadline=1",
      "https://upos.bilivideo.com/a-1-30280.m4s?deadline=1",
      "https://upos.bilivideo.com/a-1-80.m4s?deadline=1&range=0-100",
    ]);
    expect(played.audioUrl).toBe("https://upos.bilivideo.com/a-1-30280.m4s?deadline=1");
    expect(played.videoUrl).toBe("https://upos.bilivideo.com/a-1-80.m4s?deadline=1");
  });

  it("loads a Vimeo or Dailymotion film when the page has not published one", async () => {
    const platforms = loadModule("capture/video-platforms.js", "MindGraphVideoPlatforms");
    const previous = globalThis.fetch;
    globalThis.fetch = async (url) => {
      const text = String(url);
      if (text.includes("player.vimeo.com")) {
        return {
          ok: true,
          json: async () => ({
            request: {
              files: {
                progressive: [{ url: "https://vod.akamaized.net/720.mp4", height: 720, mime: "video/mp4" }],
              },
            },
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          qualities: {
            380: [{ type: "video/mp4", url: "https://cdn.example/380.mp4" }],
            720: [{ type: "video/mp4", url: "https://cdn.example/720.mp4" }],
          },
        }),
      };
    };
    try {
      const vimeo = await platforms.collectSaveAsync({
        location: { hostname: "vimeo.com", href: "https://vimeo.com/76979871" },
      });
      expect(vimeo.saveVideoUrl).toBe("https://vod.akamaized.net/720.mp4");
      const daily = await platforms.collectSaveAsync({
        location: { hostname: "www.dailymotion.com", href: "https://www.dailymotion.com/video/x8k1k0a" },
      });
      expect(daily.saveVideoUrl).toBe("https://cdn.example/720.mp4");
    } finally {
      globalThis.fetch = previous;
    }
  });

  it("asks Bilibili for the soundtrack when the page has no __playinfo__", async () => {
    const previous = globalThis.fetch;
    globalThis.fetch = async (url) => {
      expect(String(url)).toContain("https://api.bilibili.com/x/player/wbi/playurl?");
      expect(String(url)).toContain("bvid=BV1eJs86MEnX");
      expect(String(url)).toContain("w_rid=");
      return {
        ok: true,
        json: async () => ({
          code: 0,
          data: {
            dash: {
              video: [{ id: 80, height: 1080, bandwidth: 2000, codecs: "avc1.640032", baseUrl: "https://cdn.example/1080.m4s" }],
              audio: [{ id: 30280, bandwidth: 192, baseUrl: "https://cdn.example/high.m4s" }],
            },
          },
        }),
      };
    };
    try {
      const film = await bili.collectFilm({
        __INITIAL_STATE__: {
          bvid: "BV1eJs86MEnX",
          cid: 43743119654,
          defaultWbiKey: {
            wbiImgKey: "2590160e9f5142d4a501feda0490f3bd",
            wbiSubKey: "34ba9c5c4a824b368e9c053be34016bd",
          },
        },
        performance: { getEntriesByType: () => [] },
      });
      expect(film.saveKind).toBe("dash");
      expect(film.saveAudioUrl).toBe("https://cdn.example/high.m4s");
      expect(film.saveVideoUrl).toBe("https://cdn.example/1080.m4s");
    } finally {
      globalThis.fetch = previous;
    }
  });
});


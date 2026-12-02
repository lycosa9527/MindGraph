/**
 * YouTube film address from the player response and the requests it already made.
 * Playback URLs keep the player's query. Range is removed without re-encoding.
 */
(function (global) {
  "use strict";

  const shared = global.MindGraphVideoPlatformUrl;
  const httpMediaUrl = shared.httpMediaUrl;
  const asObject = shared.asObject;
  const stripPlayback = shared.stripPlayback;
  const parsedUrl = shared.parsedUrl;
  const publish = shared.publish;
  const readWindow = shared.readWindow;

  const PROGRESSIVE_HEIGHT = { 18: 360, 22: 720 };
  const AVC_HEIGHT = {
    160: 144,
    133: 240,
    134: 360,
    135: 480,
    136: 720,
    137: 1080,
    264: 1440,
    266: 2160,
    298: 720,
    299: 1080,
    304: 1440,
    305: 2160,
  };
  const AAC_SCORE = { 139: 48, 140: 128, 141: 256, 256: 192, 258: 384 };

  /**
   * @param {string} progressive
   * @param {number} progressiveHeight
   * @param {string} videoUrl
   * @param {number} videoHeight
   * @param {string} audioUrl
   * @returns {object | null}
   */
  function filmFromParts(progressive, progressiveHeight, videoUrl, videoHeight, audioUrl) {
    if (videoUrl && audioUrl && videoHeight >= progressiveHeight) {
      return { saveKind: "dash", saveVideoUrl: videoUrl, saveAudioUrl: audioUrl, muxed: false };
    }
    if (progressive) {
      return { saveKind: "file", saveVideoUrl: progressive, saveAudioUrl: "", muxed: true };
    }
    if (videoUrl && audioUrl) {
      return { saveKind: "dash", saveVideoUrl: videoUrl, saveAudioUrl: audioUrl, muxed: false };
    }
    if (videoUrl) {
      return { saveKind: "file", saveVideoUrl: videoUrl, saveAudioUrl: "", muxed: false };
    }
    return null;
  }

  /**
   * @param {object} format
   * @returns {string}
   */
  function formatUrl(format) {
    const direct = httpMediaUrl(format && format.url);
    return direct ? stripPlayback(direct) : "";
  }

  /**
   * @param {object} format
   * @returns {string}
   */
  function mimeOf(format) {
    return String((format && (format.mimeType || format.type)) || "").toLowerCase();
  }

  /**
   * @param {object | null} streaming
   * @returns {object | null}
   */
  function fromStreaming(streaming) {
    const formats = streaming && Array.isArray(streaming.formats) ? streaming.formats : [];
    const adaptive = streaming && Array.isArray(streaming.adaptiveFormats) ? streaming.adaptiveFormats : [];
    let progressive = "";
    let progressiveHeight = -1;
    let videoUrl = "";
    let videoHeight = -1;
    let audioUrl = "";
    let audioScore = -1;
    formats.forEach((format) => {
      const url = formatUrl(format);
      const itag = Number(format && format.itag) || 0;
      const mime = mimeOf(format);
      const muxed = Boolean(PROGRESSIVE_HEIGHT[itag] || mime.includes("video/mp4"));
      if (!url || !muxed || (mime && !mime.includes("video/mp4")) || mime.includes("webm")) {
        return;
      }
      const height = Number(format.height) || PROGRESSIVE_HEIGHT[itag] || 0;
      if (height >= progressiveHeight) {
        progressive = url;
        progressiveHeight = height;
      }
    });
    adaptive.forEach((format) => {
      const url = formatUrl(format);
      if (!url) {
        return;
      }
      const mime = mimeOf(format);
      const itag = Number(format.itag) || 0;
      if (mime.includes("webm") || mime.includes("vp9") || mime.includes("av01") || mime.includes("opus")) {
        return;
      }
      if ((mime.includes("video/mp4") && mime.includes("avc1")) || AVC_HEIGHT[itag]) {
        const height = Number(format.height) || AVC_HEIGHT[itag] || 0;
        if (height >= videoHeight) {
          videoUrl = url;
          videoHeight = height;
        }
        return;
      }
      if (mime.includes("audio/mp4") || mime.includes("mp4a") || AAC_SCORE[itag]) {
        const score = Number(format.bitrate) || AAC_SCORE[itag] || 0;
        if (score >= audioScore) {
          audioUrl = url;
          audioScore = score;
        }
      }
    });
    return filmFromParts(progressive, progressiveHeight, videoUrl, videoHeight, audioUrl);
  }

  /**
   * @param {string} url
   * @returns {number}
   */
  function itagOf(url) {
    const parsed = parsedUrl(url);
    return parsed ? Number(parsed.searchParams.get("itag")) || 0 : 0;
  }

  /**
   * @param {string} url
   * @returns {string}
   */
  function mimeParam(url) {
    const parsed = parsedUrl(url);
    if (!parsed) {
      return "";
    }
    return String(parsed.searchParams.get("mime") || "").toLowerCase();
  }

  /**
   * @param {Array<{ name?: string }> | null} entries
   * @returns {object | null}
   */
  function fromEntries(entries) {
    const list = Array.isArray(entries) ? entries : [];
    let progressive = "";
    let progressiveHeight = -1;
    let videoUrl = "";
    let videoHeight = -1;
    let audioUrl = "";
    let audioScore = -1;
    list.forEach((entry) => {
      const raw = httpMediaUrl(entry && entry.name);
      if (!raw || !raw.toLowerCase().includes("googlevideo.com/videoplayback")) {
        return;
      }
      const url = stripPlayback(raw);
      const itag = itagOf(url);
      const mime = mimeParam(raw);
      if (mime.includes("webm")) {
        return;
      }
      if (PROGRESSIVE_HEIGHT[itag]) {
        const height = PROGRESSIVE_HEIGHT[itag];
        if (height >= progressiveHeight) {
          progressive = url;
          progressiveHeight = height;
        }
        return;
      }
      if (AVC_HEIGHT[itag]) {
        const height = AVC_HEIGHT[itag];
        if (height >= videoHeight) {
          videoUrl = url;
          videoHeight = height;
        }
        return;
      }
      if (AAC_SCORE[itag]) {
        const score = AAC_SCORE[itag];
        if (score >= audioScore) {
          audioUrl = url;
          audioScore = score;
        }
      }
    });
    return filmFromParts(progressive, progressiveHeight, videoUrl, videoHeight, audioUrl);
  }

  /**
   * The player request already carries the transformed throttle token.
   * A deciphered player response is the fallback before playback starts.
   * @param {object | null} network
   * @param {object | null} player
   * @returns {object | null}
   */
  function preferYouTube(network, player) {
    if (network && (network.saveKind === "dash" || network.muxed)) {
      return network;
    }
    if (player && (player.saveKind === "dash" || player.muxed)) {
      return player;
    }
    return network || player;
  }

  /**
   * @param {object} ctx
   * @returns {object | null}
   */
  function readYouTubeResponse(ctx) {
    const doc = ctx.doc;
    if (doc && typeof doc.getElementById === "function") {
      const player = doc.getElementById("movie_player");
      if (player && typeof player.getPlayerResponse === "function") {
        try {
          const live = player.getPlayerResponse();
          if (live && live.streamingData) {
            return live;
          }
        } catch {
          /* player threw */
        }
      }
    }
    const initial = asObject(readWindow(ctx.win, "ytInitialPlayerResponse"));
    if (initial && initial.streamingData) {
      return initial;
    }
    const config = readWindow(ctx.win, "ytplayer");
    const args = config && config.config && config.config.args;
    const parsed = args ? asObject(args.player_response) : null;
    if (parsed && parsed.streamingData) {
      return parsed;
    }
    return null;
  }

  /**
   * @param {object | null} response
   * @param {Array<{ name?: string }> | null} entries
   * @returns {object | null}
   */
  function pickYouTubeFilm(response, entries) {
    const parsed = asObject(response);
    const details = parsed && parsed.videoDetails;
    if (details && details.isLive === true) {
      return null;
    }
    const network = fromEntries(entries);
    const player = fromStreaming(parsed && parsed.streamingData);
    return publish(preferYouTube(network, player));
  }

  /**
   * @param {object} ctx
   * @returns {object | null}
   */
  function collectYouTube(ctx) {
    const performance = ctx.win && ctx.win.performance;
    const entries = performance && typeof performance.getEntriesByType === "function"
      ? performance.getEntriesByType("resource")
      : [];
    return pickYouTubeFilm(readYouTubeResponse(ctx), entries);
  }

  global.MindGraphVideoYouTube = {
    pickYouTubeFilm,
    collectYouTube,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

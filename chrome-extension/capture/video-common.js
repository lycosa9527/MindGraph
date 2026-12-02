/**
 * Public player APIs used by the common site downloaders.
 * Streamable, Twitch clips, Loom, Pinterest, and Bluesky.
 * Each call uses the page the viewer already opened.
 */
(function (global) {
  "use strict";

  const TWITCH_CLIENT = "kimne78kx3ncx6brgo4mv6wki5h1ko";

  /**
   * @param {string} href
   * @returns {URL | null}
   */
  function parsed(href) {
    try {
      return new URL(String(href || ""));
    } catch {
      return null;
    }
  }

  /**
   * @param {string} url
   * @returns {object | null}
   */
  function fileTarget(url) {
    const text = String(url || "");
    if (!text.startsWith("http") || text.length > 20000) {
      return null;
    }
    const kind = text.toLowerCase().split("?")[0].endsWith(".m3u8") ? "hls" : "file";
    return { saveKind: kind, saveVideoUrl: text, saveAudioUrl: "" };
  }

  /**
   * @param {string} url
   * @param {RequestInit} init
   * @returns {Promise<unknown>}
   */
  async function fetchJson(url, init) {
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 8000) : 0;
    try {
      const response = await fetch(url, {
        credentials: "include",
        signal: controller ? controller.signal : undefined,
        ...init,
      });
      if (!response || !response.ok) {
        return null;
      }
      return await response.json();
    } catch {
      return null;
    } finally {
      if (timer) {
        clearTimeout(timer);
      }
    }
  }

  /**
   * @param {string} html
   * @returns {object | null}
   */
  function pickPinterestHtml(html) {
    const flat = String(html || "").replace(/\\\//g, "/");
    const matches = flat.match(/https:\/\/v\d*\.pinimg\.com\/videos\/[^"'\\\s]+\.mp4/g) || [];
    return fileTarget(matches[matches.length - 1] || "");
  }

  /**
   * @param {Document | null} doc
   * @returns {object | null}
   */
  function pickPinterest(doc) {
    const html = doc && doc.documentElement ? String(doc.documentElement.innerHTML || "") : "";
    return pickPinterestHtml(html);
  }

  /**
   * @param {string} href
   * @returns {Promise<object | null>}
   */
  async function streamableFilm(href) {
    const url = parsed(href);
    const id = url && url.hostname.endsWith("streamable.com")
      ? (url.pathname.split("/").filter(Boolean)[0] || "")
      : "";
    if (!id || id.length > 32) {
      return null;
    }
    const body = await fetchJson(`https://api.streamable.com/videos/${encodeURIComponent(id)}`);
    const files = body && body.files;
    const best = files && (files.mp4 || files["mp4-mobile"]);
    return fileTarget(best && best.url);
  }

  /**
   * @param {string} href
   * @returns {string}
   */
  function twitchSlug(href) {
    const url = parsed(href);
    if (!url) {
      return "";
    }
    const parts = url.pathname.split("/").filter(Boolean);
    const clipAt = parts.indexOf("clip");
    if (clipAt >= 0 && parts[clipAt + 1]) {
      return parts[clipAt + 1];
    }
    if (url.hostname === "clips.twitch.tv" && parts[0]) {
      return parts[0];
    }
    return "";
  }

  /**
   * @param {string} href
   * @returns {Promise<object | null>}
   */
  async function twitchClip(href) {
    const slug = twitchSlug(href).replace(/[^A-Za-z0-9_-]/g, "");
    if (!slug) {
      return null;
    }
    const meta = await fetchJson("https://gql.twitch.tv/gql", {
      method: "POST",
      headers: { "Client-Id": TWITCH_CLIENT, "Content-Type": "application/json" },
      body: JSON.stringify({
        query: `{ clip(slug: "${slug}") { videoQualities { quality sourceURL } } }`,
      }),
    });
    const qualities = meta && meta.data && meta.data.clip && meta.data.clip.videoQualities;
    if (!Array.isArray(qualities) || !qualities.length) {
      return null;
    }
    let source = "";
    let height = -1;
    qualities.forEach((item) => {
      const edge = Number(item && item.quality) || 0;
      const url = item && item.sourceURL;
      if (url && edge >= height) {
        source = url;
        height = edge;
      }
    });
    if (!source) {
      return null;
    }
    const tokenBody = await fetchJson("https://gql.twitch.tv/gql", {
      method: "POST",
      headers: { "Client-Id": TWITCH_CLIENT, "Content-Type": "application/json" },
      body: JSON.stringify([{
        operationName: "VideoAccessToken_Clip",
        variables: { slug },
        extensions: {
          persistedQuery: {
            version: 1,
            sha256Hash: "36b89d2507fce29e5ca551df756d27c1cfe079e2609642b4390aa4c35796eb11",
          },
        },
      }]),
    });
    const token = tokenBody && tokenBody[0] && tokenBody[0].data && tokenBody[0].data.clip
      && tokenBody[0].data.clip.playbackAccessToken;
    if (!token || !token.signature || !token.value) {
      return null;
    }
    const joiner = source.includes("?") ? "&" : "?";
    return fileTarget(
      `${source}${joiner}sig=${encodeURIComponent(token.signature)}&token=${encodeURIComponent(token.value)}`,
    );
  }

  /**
   * @param {string} href
   * @returns {Promise<object | null>}
   */
  async function loomFilm(href) {
    const url = parsed(href);
    const match = url && String(url.pathname).match(/\/(?:share|embed)\/([A-Za-z0-9]+)/);
    const id = match ? match[1] : "";
    if (!id) {
      return null;
    }
    const headers = {
      "Content-Type": "application/json",
      Referer: `https://www.loom.com/share/${id}`,
    };
    const transcoded = await fetchJson(
      `https://www.loom.com/api/campaigns/sessions/${id}/transcoded-url`,
      { method: "POST", headers, body: JSON.stringify({ force_original: false, password: null }) },
    );
    if (transcoded && String(transcoded.url || "").includes(".mp4")) {
      return fileTarget(transcoded.url);
    }
    const raw = await fetchJson(
      `https://www.loom.com/api/campaigns/sessions/${id}/raw-url`,
      {
        method: "POST",
        headers,
        body: JSON.stringify({
          client_name: "web",
          force_original: false,
          password: null,
          supported_mime_types: ["video/mp4"],
        }),
      },
    );
    if (raw && String(raw.url || "").includes(".mp4")) {
      return fileTarget(raw.url);
    }
    return null;
  }

  /**
   * @param {string} href
   * @returns {Promise<object | null>}
   */
  async function blueskyFilm(href) {
    const url = parsed(href);
    const match = url && String(url.pathname).match(/\/profile\/([^/]+)\/post\/([^/?#]+)/);
    if (!match || !url.hostname.endsWith("bsky.app")) {
      return null;
    }
    const uri = `at://${decodeURIComponent(match[1])}/app.bsky.feed.post/${match[2]}`;
    const endpoint = "https://public.api.bsky.app/xrpc/app.bsky.feed.getPostThread?depth=0&parentHeight=0&uri="
      + encodeURIComponent(uri);
    const body = await fetchJson(endpoint);
    const embed = body && body.thread && body.thread.post && body.thread.post.embed;
    const media = embed && embed.playlist ? embed : (embed && embed.media);
    const playlist = media && media.playlist;
    if (!playlist || !String(playlist).startsWith("https://video.bsky.app/")) {
      return null;
    }
    return fileTarget(String(playlist).replace("video.bsky.app/watch/", "video.cdn.bsky.app/hls/"));
  }

  /**
   * @param {string} href
   * @returns {Promise<object | null>}
   */
  async function collectFromPage(href) {
    const url = parsed(href);
    const host = url ? url.hostname.toLowerCase() : "";
    if (host.endsWith("streamable.com")) {
      return streamableFilm(href);
    }
    if (host.endsWith("twitch.tv")) {
      return twitchClip(href);
    }
    if (host.endsWith("loom.com")) {
      return loomFilm(href);
    }
    if (host.endsWith("bsky.app")) {
      return blueskyFilm(href);
    }
    return null;
  }

  global.MindGraphVideoCommon = {
    pickPinterestHtml,
    pickPinterest,
    collectFromPage,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

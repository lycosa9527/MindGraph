/**
 * Send a picked SmartEdu item into a seminar the teacher has joined.
 * A film becomes a chat card. A document viewer uploads that lesson file.
 */
(function (global) {
  "use strict";

  const MindGraphSeminarSend = global.MindGraphSeminarSend || {};
  const DOCUMENT_EXTENSIONS = new Set(["pdf", "ppt", "pptx", "doc", "docx", "xls", "xlsx"]);
  const VIDEO_EXTENSIONS = new Set(["mp4", "m3u8", "m4v", "webm"]);
  const SUBTITLE_EXTENSIONS = new Set(["vtt", "srt", "ass"]);
  const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;
  const SEMINAR_TARGET_KEY = "mindgraphSeminarSendTarget";
  const MAX_MESSAGE_CHARS = 60000;
  const MAX_SUBTITLE_SEGMENTS = 40;

  /**
   * @param {object | null | undefined} asset
   * @returns {string}
   */
  function assetExtension(asset) {
    const format = String((asset && asset.format) || "").toLowerCase();
    if (format.includes("m3u8")) {
      return "m3u8";
    }
    const cleaned = format.replace(/^href-/, "");
    if (DOCUMENT_EXTENSIONS.has(cleaned) || VIDEO_EXTENSIONS.has(cleaned) || SUBTITLE_EXTENSIONS.has(cleaned)) {
      return cleaned;
    }
    const url = String((asset && asset.downloadUrl) || "");
    const match = /\.([a-z0-9]{2,5})(?:\?|$)/i.exec(url);
    return match ? match[1].toLowerCase() : "";
  }

  /**
   * @param {object | null | undefined} asset
   * @returns {"document" | "video" | "subtitle" | "skip"}
   */
  function classifySmartEduSendAsset(asset) {
    if (!asset || !asset.downloadUrl) {
      return "skip";
    }
    const extension = assetExtension(asset);
    if (asset.localKind === "m3u8" || VIDEO_EXTENSIONS.has(extension)) {
      return "video";
    }
    const label = `${asset.alias || ""} ${asset.title || ""}`.toLowerCase();
    if (SUBTITLE_EXTENSIONS.has(extension) || label.includes("字幕") || label.includes("subtitle")) {
      return "subtitle";
    }
    if (asset.localKind === "pdf" || DOCUMENT_EXTENSIONS.has(extension)) {
      return "document";
    }
    return "skip";
  }

  /**
   * @param {string} raw
   * @returns {string}
   */
  function plainTextFromSubtitle(raw) {
    const lines = String(raw || "").replace(/^\uFEFF/, "").split(/\r?\n/);
    const kept = [];
    lines.forEach((line) => {
      const text = line.trim();
      if (!text || text === "WEBVTT" || text.startsWith("NOTE") || text.startsWith("STYLE")) {
        return;
      }
      if (text.startsWith("REGION") || text.startsWith("Kind:") || text.startsWith("Language:")) {
        return;
      }
      if (/^\d+$/.test(text) || text.includes("-->")) {
        return;
      }
      kept.push(text.replace(/<[^>]+>/g, ""));
    });
    return kept.join("\n").trim();
  }

  /**
   * @param {string} playlist
   * @param {string} playlistUrl
   * @returns {string[]}
   */
  function subtitlePlaylistUrls(playlist, playlistUrl) {
    const urls = [];
    const pattern = /#EXT-X-MEDIA:(?=[^\n]*TYPE=SUBTITLES)[^\n]*URI="([^"]+)"/gi;
    let match = pattern.exec(playlist || "");
    while (match) {
      try {
        urls.push(new URL(match[1], playlistUrl).href);
      } catch {
        /* ignore a relative URI with no playlist base */
      }
      match = pattern.exec(playlist || "");
    }
    return urls;
  }

  /**
   * A seminar chat card: lesson title, watch link, and an optional poster.
   * @param {string} title
   * @param {string} pageUrl
   * @param {string} thumbnail
   * @returns {string}
   */
  function buildSeminarVideoCard(title, pageUrl, thumbnail) {
    const url = String(pageUrl || "").trim();
    if (!/^https?:\/\//i.test(url)) {
      return "";
    }
    const thumb = String(thumbnail || "").trim();
    const payload = {
      title: String(title || "").trim().slice(0, 200),
      url: url.slice(0, 2000),
      thumbnail: /^https?:\/\//i.test(thumb) ? thumb.slice(0, 2000) : "",
    };
    return `[[seminar-video]]\n${JSON.stringify(payload)}`;
  }

  /**
   * @param {string} html
   * @returns {string}
   */
  function questionHtmlToText(html) {
    const raw = String(html || "");
    const images = [];
    raw.replace(/<img[^>]+src=["']([^"']+)["']/gi, (_match, src) => {
      if (images.length < 4) {
        images.push(String(src));
      }
      return "";
    });
    const text = raw
      .replace(/<br\s*\/?>/gi, "\n")
      .replace(/<\/(p|div|li|tr|h[1-6])>/gi, "\n")
      .replace(/<[^>]+>/g, "")
      .replace(/&nbsp;/g, " ")
      .replace(/&amp;/g, "&")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/[ \t]+\n/g, "\n")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
    if (text.length >= 8) {
      return text;
    }
    return images.join("\n");
  }

  /**
   * @param {object | null | undefined} data
   * @returns {string}
   */
  function questionPlainText(data) {
    const items = data && data.content && Array.isArray(data.content.items) ? data.content.items : [];
    const chunks = [];
    items.forEach((item, index) => {
      const prompt = questionHtmlToText(item && (item.prompt || item.content));
      if (!prompt) {
        return;
      }
      chunks.push(items.length > 1 ? `${index + 1}. ${prompt}` : prompt);
    });
    return chunks.join("\n\n").trim().slice(0, 8000);
  }

  /**
   * @param {string} title
   * @param {string} body
   * @param {string} pageUrl
   * @returns {string}
   */
  function buildSeminarQuestionMessage(title, body, pageUrl) {
    const parts = [];
    const name = String(title || "").trim();
    const text = String(body || "").trim();
    const link = String(pageUrl || "").trim();
    if (name) {
      parts.push(name);
    }
    if (text) {
      parts.push(text);
    }
    if (link && /^https?:\/\//i.test(link)) {
      parts.push(link);
    }
    return parts.join("\n\n").trim().slice(0, MAX_MESSAGE_CHARS);
  }

  function buildSeminarVideoMessage(title, pageUrl, subtitle) {
    const parts = [];
    const name = String(title || "").trim();
    const link = String(pageUrl || "").trim();
    if (name) {
      parts.push(name);
    }
    if (link) {
      parts.push(link);
    }
    const text = plainTextFromSubtitle(subtitle);
    if (text) {
      parts.push("");
      parts.push(text);
    }
    return parts.join("\n").trim().slice(0, MAX_MESSAGE_CHARS);
  }

  /**
   * @param {string} url
   * @param {string} accessToken
   * @param {Record<string, string>} authHeaders
   * @returns {Promise<string>}
   */
  async function fetchSmartEduText(url, accessToken, authHeaders) {
    const href = global.MindGraphDocExtract.appendAccessTokenQuery(url, accessToken);
    const response = await fetch(href, { method: "GET", headers: { ...authHeaders } });
    if (!response.ok) {
      return "";
    }
    return (await response.text()).slice(0, 500000);
  }

  /**
   * @param {string} body
   * @param {string} url
   * @param {string} accessToken
   * @param {Record<string, string>} authHeaders
   * @returns {Promise<string>}
   */
  async function expandSubtitleBody(body, url, accessToken, authHeaders) {
    if (body.includes("-->") || body.includes("WEBVTT") || !body.includes("#EXTM3U")) {
      return body;
    }
    const segments = body
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line && !line.startsWith("#"));
    let merged = "";
    const limited = segments.slice(0, MAX_SUBTITLE_SEGMENTS);
    for (let index = 0; index < limited.length; index += 1) {
      let segmentUrl = limited[index];
      try {
        segmentUrl = new URL(segmentUrl, url).href;
      } catch {
        continue;
      }
      merged += `\n${await fetchSmartEduText(segmentUrl, accessToken, authHeaders)}`;
      if (merged.length > MAX_MESSAGE_CHARS) {
        break;
      }
    }
    return merged;
  }

  /**
   * @param {object} asset
   * @param {string} accessToken
   * @param {Record<string, string>} authHeaders
   * @returns {Promise<string>}
   */
  async function subtitleFromVideoAsset(asset, accessToken, authHeaders) {
    const playlist = await fetchSmartEduText(asset.downloadUrl, accessToken, authHeaders);
    const urls = subtitlePlaylistUrls(playlist, asset.downloadUrl);
    let text = "";
    const limited = urls.slice(0, 4);
    for (let index = 0; index < limited.length; index += 1) {
      const body = await fetchSmartEduText(limited[index], accessToken, authHeaders);
      text += `\n${await expandSubtitleBody(body, limited[index], accessToken, authHeaders)}`;
      if (text.length > MAX_MESSAGE_CHARS) {
        break;
      }
    }
    return plainTextFromSubtitle(text);
  }

  /**
   * @param {{ baseUrl: string, account: string, token: string }} settings
   * @returns {Record<string, string>}
   */
  function mindgraphHeaders(settings) {
    return {
      Authorization: `Bearer ${settings.token}`,
      "X-MG-Account": settings.account,
      "X-MG-Client": global.MindGraphShared.mgClientHeader(),
      "X-Request-Id": global.MindGraphShared.newRequestId(),
    };
  }

  /**
   * @returns {Promise<{ baseUrl: string, account: string, token: string } | null>}
   */
  async function readMindGraphSettings() {
    const stored = await chrome.storage.local.get(["baseUrl", "account", "token"]);
    const baseUrl = global.MindGraphShared.normalizeBaseUrl(stored.baseUrl || "");
    const account = typeof stored.account === "string" ? stored.account.trim() : "";
    const token = typeof stored.token === "string" ? stored.token.trim() : "";
    if (!baseUrl || !account || !token) {
      return null;
    }
    return { baseUrl, account, token };
  }

  /**
   * @param {{ baseUrl: string, account: string, token: string }} settings
   * @param {string} sessionId
   * @param {Blob} blob
   * @param {string} filename
   * @returns {Promise<void>}
   */
  async function uploadSeminarFile(settings, sessionId, blob, filename) {
    const form = new FormData();
    form.append("session_id", sessionId);
    form.append("file", blob, filename);
    form.append("listed", "true");
    const response = await fetch(
      `${settings.baseUrl}/api/mindmate/seminar/background-files`,
      global.MindGraphShared.mgatFetchInit({
        method: "POST",
        headers: mindgraphHeaders(settings),
        body: form,
      }),
    );
    if (!response.ok) {
      throw new Error("seminarSendFailed");
    }
  }

  /**
   * @param {{ baseUrl: string, account: string, token: string }} settings
   * @param {string} sessionId
   * @param {string} content
   * @returns {Promise<void>}
   */
  async function postSeminarMessage(settings, sessionId, content) {
    const response = await fetch(
      `${settings.baseUrl}/api/mindmate/seminar/${encodeURIComponent(sessionId)}/messages`,
      global.MindGraphShared.mgatFetchInit({
        method: "POST",
        headers: {
          ...mindgraphHeaders(settings),
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ content, to_mindmate: false, kind: "chat" }),
      }),
    );
    if (!response.ok) {
      throw new Error("seminarSendFailed");
    }
  }

  /**
   * The courseware file the teacher pointed at, when the lesson has more than one.
   * @param {Array<object>} assets
   * @param {{ resourceKey?: string, frameUrl?: string } | null | undefined} hint
   * @returns {object | null}
   */
  function matchSeminarDocument(assets, hint) {
    const documents = (Array.isArray(assets) ? assets : []).filter(
      (asset) => classifySmartEduSendAsset(asset) === "document",
    );
    const key = String((hint && hint.resourceKey) || "");
    if (key) {
      const byAlias = documents.find((asset) => asset.alias === key);
      if (byAlias) {
        return byAlias;
      }
      const needle = key === "learning_task" ? "/task_list/" : `/${key}/`;
      const byPath = documents.find((asset) => String(asset.downloadUrl || "").toLowerCase().includes(needle));
      if (byPath) {
        return byPath;
      }
    }
    const frame = String((hint && hint.frameUrl) || "");
    const idMatch = /([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/i.exec(frame);
    if (idMatch) {
      const token = idMatch[1].toLowerCase();
      const byId = documents.find((asset) => String(asset.downloadUrl || "").toLowerCase().includes(token));
      if (byId) {
        return byId;
      }
    }
    return documents.length === 1 ? documents[0] : null;
  }

  /**
   * @param {number} tabId
   * @returns {Promise<{ error?: string, pageUrl?: string, accessToken?: string, authHeaders?: Record<string, string>, assets?: Array<object> }>}
   */
  async function lessonMaterial(tabId) {
    const tab = await chrome.tabs.get(tabId);
    const pageUrl = tab && tab.url ? tab.url : "";
    const parsed = global.MindGraphDocExtract.parseSmartEduUrl(pageUrl);
    if (!parsed) {
      return { error: "seminarSendNotLesson" };
    }
    let accessToken = await global.MindGraphDocExtract.discoverSmartEduToken(tabId);
    if (accessToken) {
      await global.MindGraphDocExtract.persistSmartEduToken(accessToken);
    } else {
      const stored = await chrome.storage.local.get("smarteduAccessToken");
      accessToken = stored && stored.smarteduAccessToken ? String(stored.smarteduAccessToken) : "";
    }
    if (!accessToken) {
      return { error: "smarteduTokenMissing" };
    }
    const authHeaders = global.MindGraphDocExtract.buildSmartEduAuthHeaders(accessToken);
    const meta = await global.MindGraphDocExtract.fetchSmartEduMetadata(
      parsed.detailUrl,
      authHeaders,
      parsed.classHourId,
    );
    return {
      pageUrl,
      accessToken,
      authHeaders,
      title: meta && meta.title ? String(meta.title) : "",
      assets: meta && Array.isArray(meta.assets) ? meta.assets : [],
    };
  }

  /**
   * @param {number} tabId
   * @param {string} sessionId
   * @returns {Promise<{ ok: true, documents: number, video: boolean } | { ok: false, error: string }>}
   */
  async function sendSmartEduToSeminar(tabId, sessionId) {
    const settings = await readMindGraphSettings();
    if (!settings) {
      return { ok: false, error: "seminarSendNeedAccount" };
    }
    const roomId = String(sessionId || "").trim();
    if (roomId.length < 8 || roomId.length > 36) {
      return { ok: false, error: "seminarSendNeedSeminar" };
    }
    const lesson = await lessonMaterial(tabId);
    if (lesson.error) {
      return { ok: false, error: lesson.error };
    }
    const pageUrl = lesson.pageUrl || "";
    const accessToken = lesson.accessToken;
    const authHeaders = lesson.authHeaders;
    const assets = lesson.assets || [];
    const documents = [];
    const videos = [];
    const subtitles = [];
    assets.forEach((asset) => {
      const kind = classifySmartEduSendAsset(asset);
      if (kind === "document") {
        documents.push(asset);
      } else if (kind === "video") {
        videos.push(asset);
      } else if (kind === "subtitle") {
        subtitles.push(asset);
      }
    });
    if (!documents.length && !videos.length) {
      return { ok: false, error: "seminarSendNoMaterial" };
    }
    let uploaded = 0;
    for (let index = 0; index < documents.length; index += 1) {
      const file = await global.MindGraphDocExtract.downloadSmartEduAsset(
        documents[index],
        accessToken,
        authHeaders,
      );
      if (!file || !file.blob || file.blob.size > MAX_UPLOAD_BYTES) {
        throw new Error("seminarSendFailed");
      }
      await uploadSeminarFile(settings, roomId, file.blob, file.filename);
      uploaded += 1;
    }
    if (videos.length) {
      let subtitle = "";
      for (let index = 0; index < subtitles.length; index += 1) {
        subtitle += `\n${await fetchSmartEduText(subtitles[index].downloadUrl, accessToken, authHeaders)}`;
      }
      if (!plainTextFromSubtitle(subtitle)) {
        subtitle = await subtitleFromVideoAsset(videos[0], accessToken, authHeaders);
      }
      const content = buildSeminarVideoMessage(lesson.title, pageUrl, subtitle);
      if (content) {
        await postSeminarMessage(settings, roomId, content);
      }
    }
    return { ok: true, documents: uploaded, video: videos.length > 0 };
  }

  /**
   * @returns {Promise<string>}
   */
  async function peekSeminarTarget() {
    if (!chrome.storage || !chrome.storage.session) {
      return "";
    }
    const stored = await chrome.storage.session.get(SEMINAR_TARGET_KEY);
    const roomId = stored[SEMINAR_TARGET_KEY];
    return typeof roomId === "string" ? roomId : "";
  }

  /**
   * @param {string} sessionId
   * @param {{ pageTitle?: string, pageUrl?: string, posterUrl?: string, imageUrl?: string }} pick
   * @returns {Promise<{ ok: true } | { ok: false, error: string }>}
   */
  async function sendVideoCard(sessionId, pick) {
    const settings = await readMindGraphSettings();
    if (!settings) {
      return { ok: false, error: "seminarSendNeedAccount" };
    }
    const roomId = String(sessionId || "").trim();
    if (roomId.length < 8 || roomId.length > 36) {
      return { ok: false, error: "seminarSendNeedSeminar" };
    }
    const thumbnail = (pick && (pick.posterUrl || pick.imageUrl)) || "";
    const content = buildSeminarVideoCard(pick && pick.pageTitle, pick && pick.pageUrl, thumbnail);
    if (!content) {
      return { ok: false, error: "seminarSendFailed" };
    }
    try {
      await postSeminarMessage(settings, roomId, content);
    } catch (err) {
      console.info("[MindGraph] seminar video", err && err.message);
      return { ok: false, error: "seminarSendFailed" };
    }
    return { ok: true };
  }

  /**
   * @param {string} questionId
   * @returns {Promise<string>}
   */
  async function fetchQuestionText(questionId) {
    const id = String(questionId || "").trim();
    if (!/^[0-9a-f]{8}-[0-9a-f-]{8,}$/i.test(id)) {
      return "";
    }
    const urls = [
      `https://bdcs-file-1.ykt.cbern.com.cn/zxx/api_static/questions/${encodeURIComponent(id)}/data.json`,
      `https://s-file-2.ykt.cbern.com.cn/zxx/ndrs/questions/resources/details/${encodeURIComponent(id)}.json`,
    ];
    for (let index = 0; index < urls.length; index += 1) {
      try {
        const response = await fetch(urls[index], { method: "GET" });
        if (!response.ok) {
          continue;
        }
        const text = questionPlainText(await response.json());
        if (text) {
          return text;
        }
      } catch {
        /* the other host may still have this question */
      }
    }
    return "";
  }

  /**
   * Post the exercise the teacher clicked, as the question text and the page link.
   * @param {string} sessionId
   * @param {{ pageTitle?: string, pageUrl?: string, questionId?: string, questionText?: string }} pick
   * @returns {Promise<{ ok: true } | { ok: false, error: string }>}
   */
  async function sendPickedQuestion(sessionId, pick) {
    const settings = await readMindGraphSettings();
    if (!settings) {
      return { ok: false, error: "seminarSendNeedAccount" };
    }
    const roomId = String(sessionId || "").trim();
    if (roomId.length < 8 || roomId.length > 36) {
      return { ok: false, error: "seminarSendNeedSeminar" };
    }
    let body = String((pick && pick.questionText) || "").trim();
    if (body.length < 12) {
      try {
        body = await fetchQuestionText(pick && pick.questionId);
      } catch (err) {
        console.info("[MindGraph] seminar question", err && err.message);
        body = "";
      }
    }
    const content = buildSeminarQuestionMessage(pick && pick.pageTitle, body, pick && pick.pageUrl);
    if (!content || !body) {
      return { ok: false, error: "seminarSendNoQuestion" };
    }
    try {
      await postSeminarMessage(settings, roomId, content);
    } catch (err) {
      console.info("[MindGraph] seminar question", err && err.message);
      return { ok: false, error: "seminarSendFailed" };
    }
    return { ok: true };
  }

  /**
   * Upload the courseware file behind the viewer the teacher clicked.
   * @param {string} sessionId
   * @param {number} tabId
   * @param {{ resourceKey?: string, frameUrl?: string }} pick
   * @returns {Promise<{ ok: true } | { ok: false, error: string }>}
   */
  async function sendPickedDocument(sessionId, tabId, pick) {
    const settings = await readMindGraphSettings();
    if (!settings) {
      return { ok: false, error: "seminarSendNeedAccount" };
    }
    const roomId = String(sessionId || "").trim();
    if (roomId.length < 8 || roomId.length > 36) {
      return { ok: false, error: "seminarSendNeedSeminar" };
    }
    let lesson;
    try {
      lesson = await lessonMaterial(tabId);
    } catch (err) {
      console.info("[MindGraph] seminar document", err && err.message);
      return { ok: false, error: "seminarSendFailed" };
    }
    if (lesson.error) {
      return { ok: false, error: lesson.error };
    }
    const asset = matchSeminarDocument(lesson.assets, pick);
    if (!asset) {
      return { ok: false, error: "seminarSendNoMatch" };
    }
    let file;
    try {
      if (typeof global.MindGraphDocExtract.ensureSmartEduSigningSession === "function") {
        await global.MindGraphDocExtract.ensureSmartEduSigningSession(tabId, lesson.accessToken);
      }
      file = await global.MindGraphDocExtract.downloadSmartEduAsset(
        asset,
        lesson.accessToken,
        lesson.authHeaders,
        tabId,
      );
    } catch (err) {
      console.info("[MindGraph] seminar document", err && err.message);
      return { ok: false, error: "seminarSendFailed" };
    }
    if (!file || !file.blob || file.blob.size > MAX_UPLOAD_BYTES) {
      return { ok: false, error: "seminarSendFailed" };
    }
    try {
      await uploadSeminarFile(settings, roomId, file.blob, file.filename);
    } catch (err) {
      console.info("[MindGraph] seminar document", err && err.message);
      return { ok: false, error: "seminarSendFailed" };
    }
    return { ok: true };
  }

  async function rememberSeminarTarget(sessionId) {
    if (!chrome.storage || !chrome.storage.session) {
      return;
    }
    const roomId = String(sessionId || "").trim();
    if (roomId.length < 8) {
      await chrome.storage.session.remove(SEMINAR_TARGET_KEY);
      return;
    }
    await chrome.storage.session.set({ [SEMINAR_TARGET_KEY]: roomId });
  }

  /**
   * @returns {Promise<string>}
   */
  async function takeSeminarTarget() {
    if (!chrome.storage || !chrome.storage.session) {
      return "";
    }
    const stored = await chrome.storage.session.get(SEMINAR_TARGET_KEY);
    await chrome.storage.session.remove(SEMINAR_TARGET_KEY);
    const roomId = stored[SEMINAR_TARGET_KEY];
    return typeof roomId === "string" ? roomId : "";
  }

  /**
   * @param {string} title
   * @param {Blob} blob
   * @returns {string}
   */
  function pickedImageFilename(title, blob) {
    const mime = blob && blob.type ? blob.type : "image/png";
    const ext = mime.includes("jpeg") ? ".jpg" : mime.includes("webp") ? ".webp" : ".png";
    const base = String(title || "capture")
      .replace(/[<>:"/\\|?*\x00-\x1f]/g, "_")
      .trim()
      .slice(0, 80) || "capture";
    return base.toLowerCase().endsWith(ext) ? base : `${base}${ext}`;
  }

  /**
   * @param {string} sessionId
   * @param {Blob} blob
   * @param {string} [title]
   * @returns {Promise<{ ok: true } | { ok: false, error: string }>}
   */
  async function sendPickedImage(sessionId, blob, title) {
    const settings = await readMindGraphSettings();
    if (!settings) {
      return { ok: false, error: "seminarSendNeedAccount" };
    }
    const roomId = String(sessionId || "").trim();
    if (roomId.length < 8 || roomId.length > 36) {
      return { ok: false, error: "seminarSendNeedSeminar" };
    }
    if (!blob || blob.size > MAX_UPLOAD_BYTES) {
      return { ok: false, error: "seminarSendFailed" };
    }
    try {
      await uploadSeminarFile(settings, roomId, blob, pickedImageFilename(title, blob));
    } catch (err) {
      console.info("[MindGraph] seminar image", err && err.message);
      return { ok: false, error: "seminarSendFailed" };
    }
    return { ok: true };
  }

  function handleRuntimeMessage(msg, sender, sendResponse) {
    void sender;
    if (!msg || msg.type !== "SEND_SMARTEDU_TO_SEMINAR" || typeof msg.tabId !== "number") {
      return false;
    }
    sendSmartEduToSeminar(msg.tabId, msg.sessionId)
      .then(sendResponse)
      .catch((err) => {
        console.info("[MindGraph] seminar send", err && err.message);
        sendResponse({ ok: false, error: "seminarSendFailed" });
      });
    return true;
  }

  MindGraphSeminarSend.buildSeminarVideoCard = buildSeminarVideoCard;
  MindGraphSeminarSend.peekSeminarTarget = peekSeminarTarget;
  MindGraphSeminarSend.sendVideoCard = sendVideoCard;
  MindGraphSeminarSend.sendPickedQuestion = sendPickedQuestion;
  MindGraphSeminarSend.questionPlainText = questionPlainText;
  MindGraphSeminarSend.buildSeminarQuestionMessage = buildSeminarQuestionMessage;
  MindGraphSeminarSend.sendPickedDocument = sendPickedDocument;
  MindGraphSeminarSend.matchSeminarDocument = matchSeminarDocument;
  MindGraphSeminarSend.rememberSeminarTarget = rememberSeminarTarget;
  MindGraphSeminarSend.takeSeminarTarget = takeSeminarTarget;
  MindGraphSeminarSend.sendPickedImage = sendPickedImage;
  MindGraphSeminarSend.classifySmartEduSendAsset = classifySmartEduSendAsset;
  MindGraphSeminarSend.plainTextFromSubtitle = plainTextFromSubtitle;
  MindGraphSeminarSend.subtitlePlaylistUrls = subtitlePlaylistUrls;
  MindGraphSeminarSend.buildSeminarVideoMessage = buildSeminarVideoMessage;
  MindGraphSeminarSend.handleRuntimeMessage = handleRuntimeMessage;
  global.MindGraphSeminarSend = MindGraphSeminarSend;
})(typeof self !== "undefined" ? self : globalThis);

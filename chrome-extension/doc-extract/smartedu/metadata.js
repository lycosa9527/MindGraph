/**
 * Lesson metadata fetch + ti_items walk — mirrors file_reader/smartedu/metadata.py.
 * Keep ti_items walk rules in sync with the file-reader lesson-platform tab.
 * @fileoverview Flatten lesson assets from detail JSON.
 */
(function (global) {
  "use strict";

  const MindGraphDocExtract = global.MindGraphDocExtract || {};
  const createSmartEduAsset = MindGraphDocExtract.createSmartEduAsset;

  const ALIAS_LABELS = {
    coursewares: "课件",
    lesson_plandesign: "教学设计",
    learning_task: "学习任务单",
  };

  /**
   * Documents and the classroom film both belong on the download list.
   * Markdown capture still keeps PDFs only.
   * @param {{ url?: string }} picked
   * @returns {boolean}
   */
  function isListedAsset(picked) {
    return Boolean(picked && picked.url);
  }

  /**
   * Pick best download URL from one ti_item (storages may be URL strings or objects).
   * @param {object} item
   * @returns {{ url: string, format: string, localKind: string, rank: number }}
   */
  function pickDownloadFromTiItem(item) {
    const storages = Array.isArray(item.ti_storages) ? item.ti_storages : [];
    const files = Array.isArray(item.ti_files) ? item.ti_files : [];
    const candidates = [];
    const itemFlag = String(item.ti_file_flag || item.ti_format || "").toLowerCase();

    storages.forEach((s) => {
      if (typeof s === "string" && s.trim()) {
        const href = s.trim();
        const flag = itemFlag || (href.includes(".m3u8") ? "m3u8" : "");
        const candidate = buildCandidate(href, flag);
        candidate.pageCount = pageCountFromTiItem(item);
        candidates.push(candidate);
        return;
      }
      if (!s || typeof s !== "object") {
        return;
      }
      const href = s["href-m3u8"] || s.href || s.url || "";
      if (!href) {
        return;
      }
      const flag = String(s.ti_file_flag || s.format || itemFlag || "").toLowerCase();
      const candidate = buildCandidate(String(href), flag);
      candidate.pageCount = pageCountFromTiItem(item);
      candidates.push(candidate);
    });

    files.forEach((f) => {
      if (!f || typeof f !== "object") {
        return;
      }
      const href = f.href || f.url || "";
      if (!href) {
        return;
      }
      const flag = String(f.ti_file_flag || f.format || itemFlag || "").toLowerCase();
      const candidate = buildCandidate(String(href), flag);
      candidate.pageCount = pageCountFromTiItem(item);
      candidates.push(candidate);
    });

    if (!candidates.length) {
      return { url: "", format: "", localKind: "file", rank: 0 };
    }
    candidates.sort((a, b) => b.rank - a.rank);
    return candidates[0];
  }

  /**
   * @param {object} item
   * @returns {number}
   */
  function pageCountFromTiItem(item) {
    const reqs = item && item.custom_properties && item.custom_properties.requirements;
    if (!Array.isArray(reqs)) {
      return 0;
    }
    const hit = reqs.find((row) => row && row.name === "pagesize");
    const count = hit ? Number(hit.value) : 0;
    return Number.isFinite(count) && count > 0 ? count : 0;
  }

  function buildCandidate(href, flag) {
    const lowerFlag = (flag || "").toLowerCase();
    let localKind = "file";
    let rank = 1;
    if (lowerFlag === "pdf" || href.toLowerCase().includes(".pdf")) {
      localKind = "pdf";
      rank = 100;
    } else if (lowerFlag.includes("m3u8") || href.toLowerCase().includes(".m3u8")) {
      localKind = "m3u8";
      const path = `${lowerFlag} ${href.toLowerCase()}`;
      if (path.includes("1080") || lowerFlag === "href-m3u8") {
        rank = 96;
      } else if (path.includes("720")) {
        rank = 80;
      } else if (path.includes("480")) {
        rank = 70;
      } else if (path.includes("360")) {
        rank = 60;
      } else {
        rank = 50;
      }
    }
    return {
      url: href,
      format: lowerFlag || localKind,
      localKind,
      rank,
    };
  }

  /**
   * Pick one asset URL from a national_course_resource block (all ti_items).
   * @param {object} block
   * @returns {{ url: string, format: string, localKind: string }}
   */
  function pickBestFromResourceBlock(block) {
    const tiItems = block && Array.isArray(block.ti_items) ? block.ti_items : [];
    let best = { url: "", format: "", localKind: "file", rank: 0 };
    tiItems.forEach((item) => {
      if (!item || typeof item !== "object") {
        return;
      }
      const picked = pickDownloadFromTiItem(item);
      if (picked.url && picked.rank >= best.rank) {
        best = picked;
      }
    });
    return best;
  }

  /**
   * @param {object} block
   * @returns {string}
   */
  function blockTitle(block) {
    if (block.title) {
      return String(block.title);
    }
    const gt = block.global_title;
    if (gt && typeof gt === "object") {
      return String(gt["zh-CN"] || gt.zh_cn || gt.en || Object.values(gt)[0] || "");
    }
    return "";
  }

  /**
   * @param {object} block
   * @returns {string}
   */
  function blockAlias(block) {
    if (block.resource_type_code) {
      return String(block.resource_type_code);
    }
    if (block.custom_properties && block.custom_properties.alias_name) {
      return String(block.custom_properties.alias_name);
    }
    return "asset";
  }

  /**
   * Stable resource id for dedup when the same block appears under multiple relation keys.
   * @param {object} block
   * @returns {string}
   */
  function blockResourceId(block) {
    if (block.id) {
      return String(block.id);
    }
    if (block.version_id) {
      return String(block.version_id);
    }
    return globalResourceId(block);
  }

  /**
   * @param {object} block
   * @returns {string}
   */
  function globalResourceId(block) {
    const globalId = block.custom_properties && block.custom_properties.global_resource_id;
    return globalId ? String(globalId) : "";
  }

  /**
   * Period name lives on global_title; block.title is only the file type (课件, 教学设计).
   * @param {object} block
   * @returns {string}
   */
  function blockGlobalTitle(block) {
    const gt = block.global_title;
    if (typeof gt === "string") {
      return gt.trim();
    }
    if (gt && typeof gt === "object") {
      return String(gt["zh-CN"] || gt.zh_cn || gt.en || "").trim();
    }
    return "";
  }

  /**
   * Normalize download URL to a path-only key (CDN host may differ for the same file).
   * @param {string} url
   * @returns {string}
   */
  function downloadUrlDedupeKey(url) {
    if (!url) {
      return "";
    }
    try {
      return new URL(url).pathname.toLowerCase();
    } catch {
      return url.trim().toLowerCase();
    }
  }

  /**
   * Same file can show up under a second relation key with a different block id.
   * Match on resource id, global id, or download path.
   * @param {Set<string>} seenKeys
   * @param {string} resourceId
   * @param {string} globalId
   * @param {string} downloadUrl
   * @returns {boolean} true when this asset should be skipped as a duplicate
   */
  function claimDuplicateAsset(seenKeys, resourceId, globalId, downloadUrl) {
    const keys = [];
    if (resourceId) {
      keys.push(`id:${resourceId}`);
    }
    if (globalId && globalId !== resourceId) {
      keys.push(`gid:${globalId}`);
    }
    const urlKey = downloadUrlDedupeKey(downloadUrl);
    if (urlKey) {
      keys.push(`url:${urlKey}`);
    }
    if (!keys.length) {
      return false;
    }
    if (keys.some((key) => seenKeys.has(key))) {
      return true;
    }
    keys.forEach((key) => seenKeys.add(key));
    return false;
  }

  /**
   * @param {string} ref
   * @returns {{ relKey: string, indexes: number[] | null } | null}
   */
  function parseRelationRef(ref) {
    const match = /^\$\.relations\.([A-Za-z0-9_.]+)\[(\*|[\d,\s]+)\]$/.exec(String(ref || ""));
    if (!match) {
      return null;
    }
    if (match[2] === "*") {
      return { relKey: match[1], indexes: null };
    }
    const indexes = match[2]
      .split(",")
      .map((part) => Number(part.trim()))
      .filter((num) => Number.isInteger(num) && num >= 0);
    return { relKey: match[1], indexes };
  }

  /**
   * Map relation-array indexes to 第一课时 / 第二课时 from resource_structure.
   * @param {object} detailJson
   * @returns {{ byIndex: Map<string, string>, wildcard: Map<string, string> }}
   */
  function lessonGroupIndex(detailJson) {
    const groups =
      detailJson &&
      detailJson.resource_structure &&
      Array.isArray(detailJson.resource_structure.relations)
        ? detailJson.resource_structure.relations
        : [];
    const byIndex = new Map();
    const wildcard = new Map();
    groups.forEach((group) => {
      const title = group && group.title ? String(group.title).trim() : "";
      if (!title) {
        return;
      }
      const refs = Array.isArray(group.res_ref) ? group.res_ref : [];
      refs.forEach((ref) => {
        const parsed = parseRelationRef(ref);
        if (!parsed) {
          return;
        }
        if (parsed.indexes === null) {
          wildcard.set(parsed.relKey, title);
          return;
        }
        parsed.indexes.forEach((index) => {
          byIndex.set(`${parsed.relKey}:${index}`, title);
        });
      });
    });
    return { byIndex, wildcard };
  }

  /**
   * @param {{ byIndex: Map<string, string>, wildcard: Map<string, string> }} groups
   * @param {string} relKey
   * @param {number} index
   * @returns {string}
   */
  function groupTitleFor(groups, relKey, index) {
    const exact = groups.byIndex.get(`${relKey}:${index}`);
    if (exact) {
      return exact;
    }
    return groups.wildcard.get(relKey) || "";
  }

  /**
   * Two class hours reuse the same type name (课件). Prefix the hour so the
   * checklist and download names stay distinct.
   * @param {Array<{ shortTitle: string, globalTitle: string, groupTitle: string, asset: object }>} rows
   * @returns {Array<object>}
   */
  function labelRepeatedAssets(rows) {
    const groupTitles = new Set(rows.map((row) => row.groupTitle).filter(Boolean));
    const globalsByShort = new Map();
    rows.forEach((row) => {
      const bucket = globalsByShort.get(row.shortTitle) || [];
      bucket.push(row.globalTitle);
      globalsByShort.set(row.shortTitle, bucket);
    });
    return rows.map((row) => {
      let title = row.shortTitle;
      if (groupTitles.size > 1 && row.groupTitle) {
        title = `${row.groupTitle} · ${row.shortTitle}`;
      } else {
        const variants = new Set((globalsByShort.get(row.shortTitle) || []).filter(Boolean));
        if (variants.size > 1 && row.globalTitle && row.globalTitle !== row.shortTitle) {
          title = `${row.globalTitle} · ${row.shortTitle}`;
        }
      }
      return createSmartEduAsset({ ...row.asset, title });
    });
  }

  /**
   * Indexes of relation blocks that belong to one class hour.
   * Null means the page did not name an hour, or the hour is missing from the tree.
   * A null set for a relation key means every index of that key.
   * @param {object} detailJson
   * @param {string} [classHourId]
   * @returns {Map<string, Set<number> | null> | null}
   */
  function hourIndexAllowlist(detailJson, classHourId) {
    const hour = String(classHourId || "").trim();
    if (!hour) {
      return null;
    }
    const groups =
      detailJson &&
      detailJson.resource_structure &&
      Array.isArray(detailJson.resource_structure.relations)
        ? detailJson.resource_structure.relations
        : [];
    const group = groups.find((row) => row && String(row.id || "") === hour);
    if (!group) {
      return null;
    }
    const allow = new Map();
    const refs = Array.isArray(group.res_ref) ? group.res_ref : [];
    refs.forEach((ref) => {
      const parsed = parseRelationRef(ref);
      if (!parsed) {
        return;
      }
      if (parsed.indexes === null) {
        allow.set(parsed.relKey, null);
        return;
      }
      const existing = allow.get(parsed.relKey);
      if (existing === null) {
        return;
      }
      const indexes = existing || new Set();
      parsed.indexes.forEach((index) => indexes.add(index));
      allow.set(parsed.relKey, indexes);
    });
    return allow.size ? allow : null;
  }

  /**
   * @param {string} key
   * @returns {number}
   */
  function previewSlideNumber(key) {
    const match = /(\d+)/.exec(String(key || ""));
    return match ? Number(match[1]) : 1000000000;
  }

  /**
   * Public page images live on r1/r2/r3-ndr. Preview URLs name that directory.
   * Private ti_storages are the same path on ndr-private and are not fetched.
   * @param {string} raw
   * @returns {string}
   */
  function publicImageFolderUrl(raw) {
    let parsed;
    try {
      parsed = new URL(String(raw || ""));
    } catch {
      return "";
    }
    let host = parsed.hostname.replace("-private", "");
    if (/^r[23]-/.test(host)) {
      host = `r1-${host.slice(3)}`;
    }
    const path = parsed.pathname.replace(/\/\d+\.(?:jpe?g|png|webp)$/i, "").replace(/\/+$/, "");
    if (!/\/transcode\/image$/i.test(path)) {
      return "";
    }
    return `${parsed.protocol}//${host}${path}`;
  }

  /**
   * @param {object} detailJson
   * @returns {string}
   */
  function publicPageImageFolder(detailJson) {
    const preview = detailJson && detailJson.custom_properties && detailJson.custom_properties.preview;
    if (!preview || typeof preview !== "object") {
      return "";
    }
    const keys = Object.keys(preview).sort((a, b) => previewSlideNumber(a) - previewSlideNumber(b));
    for (let i = 0; i < keys.length; i += 1) {
      const folder = publicImageFolderUrl(preview[keys[i]]);
      if (folder) {
        return folder;
      }
    }
    return "";
  }

  /**
   * Page count from the image folder, not the short preview slide list.
   * @param {Array<object>} tiItems
   * @returns {number}
   */
  function textbookImagePageCount(tiItems) {
    let count = 0;
    (tiItems || []).forEach((item) => {
      const flag = String((item && item.ti_file_flag) || "").toLowerCase();
      const format = String((item && item.ti_format) || "").toLowerCase();
      if (flag.startsWith("thumbnail") || (flag !== "image" && format !== "folder")) {
        return;
      }
      const pages = pageCountFromTiItem(item);
      if (pages > count) {
        count = pages;
      }
    });
    return count;
  }

  /**
   * Textbook readers show page images. The source PDF is a separate file.
   * @param {Array<object>} tiItems
   * @returns {string}
   */
  function textbookImageFolder(tiItems) {
    let folder = "";
    tiItems.forEach((item) => {
      const picked = pickDownloadFromTiItem(item);
      const url = String((picked && picked.url) || "").replace(/\/+$/, "");
      const flag = String((item && item.ti_file_flag) || "").toLowerCase();
      if (!url || flag.startsWith("thumbnail")) {
        return;
      }
      if (flag === "image" || /\/transcode\/image$/i.test(url)) {
        folder = url;
      }
    });
    return folder;
  }

  /**
   * Source files listed when a textbook has no public page-image folder.
   * @param {object} item
   * @param {{ url?: string, format?: string, localKind?: string }} picked
   * @returns {boolean}
   */
  function isRootFileAsset(item, picked) {
    if (!isListedAsset(picked)) {
      return false;
    }
    const format = String((item && item.ti_format) || (picked && picked.format) || "").toLowerCase();
    const flag = String((item && item.ti_file_flag) || "").toLowerCase();
    if (format === "folder" || flag === "image" || flag.startsWith("thumbnail")) {
      return false;
    }
    if ((picked && picked.localKind) === "pdf" || format === "pdf") {
      return true;
    }
    return /\.(?:pdf|pptx?|docx?|xlsx?)(?:$|\?)/i.test(String((picked && picked.url) || ""));
  }

  /**
   * @param {object} detailJson
   * @param {string} [classHourId]
   * @returns {Array<object>}
   */
  function extractAssetsFromDetailJson(detailJson, classHourId) {
    const rows = [];
    const seenKeys = new Set();
    const relations = detailJson && detailJson.relations ? detailJson.relations : {};
    const groups = lessonGroupIndex(detailJson);
    const hourAllow = hourIndexAllowlist(detailJson, classHourId);

    /**
     * @param {object} fields
     * @param {string} shortTitle
     * @param {string} globalTitle
     * @param {string} groupTitle
     */
    function pushRow(fields, shortTitle, globalTitle, groupTitle) {
      rows.push({
        shortTitle,
        globalTitle,
        groupTitle,
        asset: fields,
      });
    }

    Object.keys(relations).forEach((relKey) => {
      if (hourAllow && !hourAllow.has(relKey)) {
        return;
      }
      const allowedIndexes = hourAllow ? hourAllow.get(relKey) : null;
      const bucket = relations[relKey];
      const items = Array.isArray(bucket) ? bucket : bucket && typeof bucket === "object" ? [bucket] : [];
      items.forEach((block, index) => {
        if (allowedIndexes && !allowedIndexes.has(index)) {
          return;
        }
        if (!block || typeof block !== "object") {
          return;
        }
        const alias = blockAlias(block);
        const picked = pickBestFromResourceBlock(block);
        if (!isListedAsset(picked)) {
          return;
        }
        if (claimDuplicateAsset(seenKeys, blockResourceId(block), globalResourceId(block), picked.url)) {
          return;
        }
        const label = blockTitle(block) || ALIAS_LABELS[alias] || alias;
        pushRow(
          {
            id: String(block.id || block.version_id || `${alias}-${rows.length}`),
            alias,
            format: picked.format,
            downloadUrl: picked.url,
            localKind: picked.localKind,
            pageCount: picked.pageCount || 0,
            selected: picked.localKind !== "m3u8",
          },
          label,
          blockGlobalTitle(block),
          groupTitleFor(groups, relKey, index),
        );
      });
    });

    if (!rows.length && !hourAllow && detailJson && detailJson.ti_items) {
      const tiItems = Array.isArray(detailJson.ti_items) ? detailJson.ti_items : [];
      const bookTitle = blockTitle(detailJson);
      const fromItems = textbookImageFolder(tiItems);
      const imageFolder = publicPageImageFolder(detailJson) || publicImageFolderUrl(fromItems) || fromItems;
      if (imageFolder) {
        pushRow(
          {
            id: "page-images",
            alias: "page-images",
            format: "jpg",
            downloadUrl: imageFolder,
            localKind: "page-images",
            pageCount: textbookImagePageCount(tiItems),
            selected: true,
          },
          bookTitle || "page images",
          "",
          "",
        );
      }
      const downloadable = [];
      if (!imageFolder) {
        tiItems.forEach((item, idx) => {
          const picked = pickDownloadFromTiItem(item);
          if (!isRootFileAsset(item, picked)) {
            return;
          }
          downloadable.push({ item, idx, picked });
        });
      }
      const sourceFile = downloadable.find((row) => row.item && row.item.ti_is_source_file === true);
      const chosen = sourceFile ? [sourceFile] : downloadable;
      chosen.forEach((row) => {
        const alias = String(row.item.alias || row.item.ti_file_flag || `item_${row.idx}`);
        const itemId = row.item.id ? String(row.item.id) : "";
        if (claimDuplicateAsset(seenKeys, itemId, "", row.picked.url)) {
          return;
        }
        const label = String(row.item.title || bookTitle || ALIAS_LABELS[alias] || alias);
        pushRow(
          {
            id: String(row.item.id || `root-${row.idx}`),
            alias,
            format: row.picked.format,
            downloadUrl: row.picked.url,
            localKind: row.picked.localKind,
            pageCount: row.picked.pageCount || 0,
            selected: true,
          },
          label,
          "",
          "",
        );
      });
    }

    return labelRepeatedAssets(rows);
  }

  /**
   * @param {string} detailUrl
   * @param {Record<string, string>} headers
   * @param {string} [classHourId]
   * @returns {Promise<{ title: string, assets: Array<object> }>}
   */
  async function fetchSmartEduMetadata(detailUrl, headers, classHourId) {
    const res = await fetch(detailUrl, {
      method: "GET",
      headers: {
        Accept: "application/json",
        ...headers,
      },
      signal: AbortSignal.timeout(12000),
    });
    if (!res.ok) {
      throw new Error(`SmartEdu metadata HTTP ${res.status}`);
    }
    const detailJson = await res.json();
    const title =
      (detailJson && (detailJson.title || detailJson.global_title?.["zh-CN"] ||
        detailJson.global_title?.zh_cn)) || "SmartEdu lesson";
    return {
      title: String(title),
      assets: extractAssetsFromDetailJson(detailJson, classHourId),
    };
  }

  MindGraphDocExtract.extractAssetsFromDetailJson = extractAssetsFromDetailJson;
  MindGraphDocExtract.fetchSmartEduMetadata = fetchSmartEduMetadata;
  MindGraphDocExtract.SMARTEDU_ALIAS_LABELS = ALIAS_LABELS;
  global.MindGraphDocExtract = MindGraphDocExtract;
})(typeof self !== "undefined" ? self : globalThis);

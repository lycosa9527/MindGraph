/**
 * Join a picture-only MP4 and a sound-only MP4 into one file on disk.
 * Sample tables stay in memory. The media bytes are copied through in small pieces.
 */
(function (global) {
  "use strict";

  const MindGraphVideoRemux = global.MindGraphVideoRemux || {};
  const CONTAINERS = new Set(["trak", "mdia", "minf", "stbl", "edts", "dinf"]);
  const COPY_CHUNK = 1024 * 1024;

  /**
   * @param {Uint8Array} bytes
   * @param {number} offset
   * @returns {number}
   */
  function u32(bytes, offset) {
    return new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength).getUint32(offset);
  }

  /**
   * @param {Uint8Array} bytes
   * @param {number} offset
   * @returns {number}
   */
  function u64(bytes, offset) {
    return Number(new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength).getBigUint64(offset));
  }

  /**
   * @param {Uint8Array} bytes
   * @param {number} offset
   * @param {number} value
   */
  function setU32(bytes, offset, value) {
    new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength).setUint32(offset, value);
  }

  /**
   * @param {Uint8Array} bytes
   * @param {number} offset
   * @param {number} value
   */
  function setU64(bytes, offset, value) {
    new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength).setBigUint64(offset, BigInt(value));
  }

  /**
   * @param {Uint8Array} bytes
   * @returns {string}
   */
  function typeOf(bytes) {
    return String.fromCharCode(bytes[4], bytes[5], bytes[6], bytes[7]);
  }

  /**
   * @param {Uint8Array} bytes
   * @returns {number}
   */
  function headerLen(bytes) {
    return u32(bytes, 0) === 1 ? 16 : 8;
  }

  /**
   * @param {Uint8Array[]} parts
   * @returns {Uint8Array}
   */
  function concat(parts) {
    let total = 0;
    for (let index = 0; index < parts.length; index += 1) {
      total += parts[index].length;
    }
    const out = new Uint8Array(total);
    let offset = 0;
    for (let index = 0; index < parts.length; index += 1) {
      out.set(parts[index], offset);
      offset += parts[index].length;
    }
    return out;
  }

  /**
   * @param {string} type
   * @param {Uint8Array} body
   * @returns {Uint8Array}
   */
  function box(type, body) {
    const out = new Uint8Array(8 + body.length);
    setU32(out, 0, out.length);
    out[4] = type.charCodeAt(0);
    out[5] = type.charCodeAt(1);
    out[6] = type.charCodeAt(2);
    out[7] = type.charCodeAt(3);
    out.set(body, 8);
    return out;
  }

  /**
   * @param {Uint8Array} boxBytes
   * @returns {Uint8Array[]}
   */
  function childrenOf(boxBytes) {
    /** @type {Uint8Array[]} */
    const list = [];
    let offset = headerLen(boxBytes);
    while (offset + 8 <= boxBytes.length) {
      const size32 = u32(boxBytes, offset);
      let size = size32;
      if (size32 === 1) {
        size = u64(boxBytes, offset + 8);
      } else if (size32 === 0) {
        size = boxBytes.length - offset;
      }
      if (size < 8 || offset + size > boxBytes.length) {
        break;
      }
      list.push(boxBytes.subarray(offset, offset + size));
      offset += size;
    }
    return list;
  }

  /**
   * @param {Uint8Array[]} boxes
   * @param {string} type
   * @returns {Uint8Array | null}
   */
  function findBox(boxes, type) {
    for (let index = 0; index < boxes.length; index += 1) {
      if (typeOf(boxes[index]) === type) {
        return boxes[index];
      }
    }
    return null;
  }

  /**
   * @param {{ slice: (start: number, end: number) => { arrayBuffer: () => Promise<ArrayBuffer> }, size: number }} file
   * @param {number} offset
   * @param {number} length
   * @returns {Promise<Uint8Array>}
   */
  async function readAt(file, offset, length) {
    const buf = await file.slice(offset, offset + length).arrayBuffer();
    return new Uint8Array(buf);
  }

  /**
   * @param {{ slice: (start: number, end: number) => { arrayBuffer: () => Promise<ArrayBuffer> }, size: number }} file
   * @returns {Promise<Array<{ type: string, offset: number, size: number, headerLen: number }>>}
   */
  async function topLevel(file) {
    /** @type {Array<{ type: string, offset: number, size: number, headerLen: number }>} */
    const boxes = [];
    let offset = 0;
    while (offset + 8 <= file.size) {
      const header = await readAt(file, offset, Math.min(16, file.size - offset));
      const size32 = u32(header, 0);
      const type = String.fromCharCode(header[4], header[5], header[6], header[7]);
      let size = size32;
      let head = 8;
      if (size32 === 1) {
        size = u64(header, 8);
        head = 16;
      } else if (size32 === 0) {
        size = file.size - offset;
      }
      if (size < head) {
        throw new Error("VIDEO_MP4_FAILED");
      }
      boxes.push({ type, offset, size, headerLen: head });
      offset += size;
    }
    return boxes;
  }

  /**
   * @param {Uint8Array} mvhd
   * @returns {{ timescale: number, duration: number }}
   */
  function mvhdInfo(mvhd) {
    if (mvhd[8] === 1) {
      return { timescale: u32(mvhd, 28), duration: u64(mvhd, 32) };
    }
    return { timescale: u32(mvhd, 20), duration: u32(mvhd, 24) };
  }

  /**
   * @param {Uint8Array} mvhd
   * @param {number} duration
   * @returns {Uint8Array}
   */
  function withMvhdDuration(mvhd, duration) {
    const copy = mvhd.slice();
    if (copy[8] === 1) {
      setU64(copy, 32, duration);
    } else {
      setU32(copy, 24, duration);
    }
    return copy;
  }

  /**
   * @param {Uint8Array} trak
   * @returns {number}
   */
  function trackIdOf(trak) {
    const tkhd = findBox(childrenOf(trak), "tkhd");
    if (!tkhd) {
      return 0;
    }
    return tkhd[8] === 1 ? u32(tkhd, 28) : u32(tkhd, 20);
  }

  /**
   * @param {Uint8Array} trak
   * @returns {number}
   */
  function tkhdDuration(trak) {
    const tkhd = findBox(childrenOf(trak), "tkhd");
    if (!tkhd) {
      return 0;
    }
    return tkhd[8] === 1 ? u64(tkhd, 36) : u32(tkhd, 28);
  }

  /**
   * @param {Uint8Array} tkhd
   * @param {number} trackId
   * @param {number} duration
   * @returns {Uint8Array}
   */
  function patchTkhd(tkhd, trackId, duration) {
    const copy = tkhd.slice();
    if (copy[8] === 1) {
      setU32(copy, 28, trackId);
      setU64(copy, 36, duration);
    } else {
      setU32(copy, 20, trackId);
      setU32(copy, 28, duration);
    }
    return copy;
  }

  /**
   * @param {Uint8Array} table
   * @param {number} delta
   * @param {boolean} force64
   * @returns {Uint8Array}
   */
  function patchOffsets(table, delta, force64) {
    const count = u32(table, 12);
    if (!count) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const wide = force64 || typeOf(table) === "co64";
    if (!wide) {
      const copy = table.slice();
      for (let index = 0; index < count; index += 1) {
        const pos = 16 + index * 4;
        const next = u32(copy, pos) + delta;
        if (next < 0 || next > 0xffffffff) {
          throw new Error("VIDEO_MP4_FAILED");
        }
        setU32(copy, pos, next);
      }
      return copy;
    }
    const body = new Uint8Array(8 + count * 8);
    body[0] = table[8];
    setU32(body, 4, count);
    for (let index = 0; index < count; index += 1) {
      const value = typeOf(table) === "co64" ? u64(table, 16 + index * 8) : u32(table, 16 + index * 4);
      setU64(body, 8 + index * 8, value + delta);
    }
    return box("co64", body);
  }

  /**
   * @param {Uint8Array} boxBytes
   * @param {number} delta
   * @param {boolean} force64
   * @param {{ id: number, duration: number } | null} trackPatch
   * @param {{ tables: number }} seen
   * @returns {Uint8Array}
   */
  function rewrite(boxBytes, delta, force64, trackPatch, seen) {
    const type = typeOf(boxBytes);
    if (type === "stco" || type === "co64") {
      seen.tables += 1;
      return patchOffsets(boxBytes, delta, force64);
    }
    if (type === "tkhd" && trackPatch) {
      return patchTkhd(boxBytes, trackPatch.id, trackPatch.duration);
    }
    if (!CONTAINERS.has(type)) {
      return boxBytes;
    }
    const kids = childrenOf(boxBytes).map((child) => rewrite(child, delta, force64, trackPatch, seen));
    return box(type, concat(kids));
  }

  /**
   * @param {Uint8Array} moov
   * @param {number} delta
   * @param {boolean} force64
   * @param {Array<{ id: number, duration: number }> | null} patches
   * @returns {Uint8Array[]}
   */
  function rewriteTraks(moov, delta, force64, patches) {
    const traks = childrenOf(moov).filter((child) => typeOf(child) === "trak");
    const seen = { tables: 0 };
    const rewritten = traks.map((trak, index) => rewrite(trak, delta, force64, patches ? patches[index] : null, seen));
    if (!rewritten.length || seen.tables < rewritten.length) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    return rewritten;
  }

  /**
   * @param {number} payloadLen
   * @returns {Uint8Array}
   */
  function mdatHeader(payloadLen) {
    if (payloadLen + 8 <= 0xffffffff) {
      const header = new Uint8Array(8);
      setU32(header, 0, payloadLen + 8);
      header[4] = 0x6d;
      header[5] = 0x64;
      header[6] = 0x61;
      header[7] = 0x74;
      return header;
    }
    const header = new Uint8Array(16);
    setU32(header, 0, 1);
    header[4] = 0x6d;
    header[5] = 0x64;
    header[6] = 0x61;
    header[7] = 0x74;
    setU64(header, 8, payloadLen + 16);
    return header;
  }

  /**
   * @param {{ slice: (start: number, end: number) => { arrayBuffer: () => Promise<ArrayBuffer> }, size: number }} file
   * @param {number} start
   * @param {number} length
   * @param {{ write: (chunk: Uint8Array) => Promise<void> }} writable
   * @returns {Promise<void>}
   */
  async function copyRange(file, start, length, writable) {
    let offset = 0;
    while (offset < length) {
      const size = Math.min(COPY_CHUNK, length - offset);
      const chunk = await readAt(file, start + offset, size);
      await writable.write(chunk);
      offset += size;
    }
  }

  /**
   * @param {{ slice: (start: number, end: number) => { arrayBuffer: () => Promise<ArrayBuffer> }, size: number }} videoFile
   * @param {{ slice: (start: number, end: number) => { arrayBuffer: () => Promise<ArrayBuffer> }, size: number }} audioFile
   * @param {{ write: (chunk: Uint8Array) => Promise<void> }} writable
   * @returns {Promise<void>}
   */
  async function remuxFiles(videoFile, audioFile, writable) {
    const videoBoxes = await topLevel(videoFile);
    const audioBoxes = await topLevel(audioFile);
    if (videoBoxes.some((item) => item.type === "moof") || audioBoxes.some((item) => item.type === "moof")) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const videoFtyp = videoBoxes.find((item) => item.type === "ftyp");
    const videoMoovBox = videoBoxes.find((item) => item.type === "moov");
    const videoMdat = videoBoxes.find((item) => item.type === "mdat");
    const audioMoovBox = audioBoxes.find((item) => item.type === "moov");
    const audioMdat = audioBoxes.find((item) => item.type === "mdat");
    if (!videoFtyp || !videoMoovBox || !videoMdat || !audioMoovBox || !audioMdat) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const ftyp = await readAt(videoFile, videoFtyp.offset, videoFtyp.size);
    const videoMoov = await readAt(videoFile, videoMoovBox.offset, videoMoovBox.size);
    const audioMoov = await readAt(audioFile, audioMoovBox.offset, audioMoovBox.size);
    const videoMvhd = findBox(childrenOf(videoMoov), "mvhd");
    const audioMvhd = findBox(childrenOf(audioMoov), "mvhd");
    const videoTraks = childrenOf(videoMoov).filter((child) => typeOf(child) === "trak");
    if (!videoMvhd || !audioMvhd || !videoTraks.length) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const videoInfo = mvhdInfo(videoMvhd);
    const audioInfo = mvhdInfo(audioMvhd);
    const audioTraks = childrenOf(audioMoov).filter((child) => typeOf(child) === "trak");
    const scale = videoInfo.timescale / (audioInfo.timescale || 1);
    const audioPatches = audioTraks.map((trak, index) => ({
      id: videoTraks.reduce((max, item) => Math.max(max, trackIdOf(item)), 0) + 1 + index,
      duration: Math.round(tkhdDuration(trak) * scale),
    }));
    const movieDuration = Math.max(
      videoInfo.duration,
      audioPatches.reduce((max, patch) => Math.max(max, patch.duration), 0),
    );
    const force64 = videoFile.size + audioFile.size > 0xffff0000;
    const videoPayload = videoMdat.size - videoMdat.headerLen;
    const audioPayload = audioMdat.size - audioMdat.headerLen;
    const header = mdatHeader(videoPayload + audioPayload);

    /**
     * @param {number} deltaVideo
     * @param {number} deltaAudio
     * @returns {Uint8Array}
     */
    function buildMoov(deltaVideo, deltaAudio) {
      const picture = rewriteTraks(videoMoov, deltaVideo, force64, null);
      const sound = rewriteTraks(audioMoov, deltaAudio, force64, audioPatches);
      return box("moov", concat([withMvhdDuration(videoMvhd, movieDuration), ...picture, ...sound]));
    }

    const draft = buildMoov(0, 0);
    const payloadStart = ftyp.length + draft.length + header.length;
    const videoDelta = payloadStart - (videoMdat.offset + videoMdat.headerLen);
    const audioDelta = payloadStart + videoPayload - (audioMdat.offset + audioMdat.headerLen);
    const moov = buildMoov(videoDelta, audioDelta);
    if (moov.length !== draft.length) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    await writable.write(ftyp);
    await writable.write(moov);
    await writable.write(header);
    await copyRange(videoFile, videoMdat.offset + videoMdat.headerLen, videoPayload, writable);
    await copyRange(audioFile, audioMdat.offset + audioMdat.headerLen, audioPayload, writable);
  }

  MindGraphVideoRemux.remuxFiles = remuxFiles;
  global.MindGraphVideoRemux = MindGraphVideoRemux;
})(typeof globalThis !== "undefined" ? globalThis : self);

/**
 * Stored (uncompressed) zip writer for textbook page images.
 * Pages are appended one at a time so the service worker does not hold the book.
 */
(function (global) {
  "use strict";

  const MindGraphDocExtract = global.MindGraphDocExtract || {};
  const CRC_TABLE = buildCrcTable();
  const DOS_DATE = ((2026 - 1980) << 9) | (12 << 5) | 12;

  /**
   * @returns {Uint32Array}
   */
  function buildCrcTable() {
    const table = new Uint32Array(256);
    for (let n = 0; n < 256; n += 1) {
      let c = n;
      for (let k = 0; k < 8; k += 1) {
        c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
      }
      table[n] = c >>> 0;
    }
    return table;
  }

  /**
   * @param {Uint8Array} bytes
   * @returns {number}
   */
  function crc32(bytes) {
    let crc = 0xffffffff;
    for (let i = 0; i < bytes.length; i += 1) {
      crc = CRC_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
    }
    return (crc ^ 0xffffffff) >>> 0;
  }

  /**
   * @param {DataView} view
   * @param {number} offset
   * @param {number} value
   */
  function putU16(view, offset, value) {
    view.setUint16(offset, value, true);
  }

  /**
   * @param {DataView} view
   * @param {number} offset
   * @param {number} value
   */
  function putU32(view, offset, value) {
    view.setUint32(offset, value, true);
  }

  /**
   * @param {Uint8Array} nameBytes
   * @param {number} crc
   * @param {number} size
   * @returns {Uint8Array}
   */
  function localHeader(nameBytes, crc, size) {
    const bytes = new Uint8Array(30);
    const view = new DataView(bytes.buffer);
    putU32(view, 0, 0x04034b50);
    putU16(view, 4, 20);
    putU16(view, 8, 0);
    putU16(view, 10, 0);
    putU16(view, 12, DOS_DATE);
    putU32(view, 14, crc);
    putU32(view, 18, size);
    putU32(view, 22, size);
    putU16(view, 26, nameBytes.length);
    return bytes;
  }

  /**
   * @param {{ nameBytes: Uint8Array, crc: number, size: number, localOffset: number }} entry
   * @returns {Uint8Array}
   */
  function centralHeader(entry) {
    const bytes = new Uint8Array(46);
    const view = new DataView(bytes.buffer);
    putU32(view, 0, 0x02014b50);
    putU16(view, 4, 20);
    putU16(view, 6, 20);
    putU16(view, 14, DOS_DATE);
    putU32(view, 16, entry.crc);
    putU32(view, 20, entry.size);
    putU32(view, 24, entry.size);
    putU16(view, 28, entry.nameBytes.length);
    putU32(view, 42, entry.localOffset);
    return bytes;
  }

  /**
   * @param {number} count
   * @param {number} centralSize
   * @param {number} centralOffset
   * @returns {Uint8Array}
   */
  function endRecord(count, centralSize, centralOffset) {
    const bytes = new Uint8Array(22);
    const view = new DataView(bytes.buffer);
    putU32(view, 0, 0x06054b50);
    putU16(view, 8, count);
    putU16(view, 10, count);
    putU32(view, 12, centralSize);
    putU32(view, 16, centralOffset);
    return bytes;
  }

  /**
   * @param {{ write: (chunk: Uint8Array) => Promise<void> }} writable
   * @param {number} total
   * @param {(page: number) => Promise<{ name: string, bytes: Uint8Array } | null>} readPage
   * @param {(done: number) => void} [onPage]
   * @returns {Promise<number>}
   */
  async function writeStoredZip(writable, total, readPage, onPage) {
    const encoder = new TextEncoder();
    const entries = [];
    let offset = 0;
    let saved = 0;

    /**
     * @param {Uint8Array} chunk
     */
    async function write(chunk) {
      await writable.write(chunk);
      offset += chunk.byteLength;
    }

    for (let n = 1; n <= total; n += 1) {
      const page = await readPage(n);
      if (page && page.bytes && page.bytes.byteLength && page.name) {
        const nameBytes = encoder.encode(page.name);
        const crc = crc32(page.bytes);
        const localOffset = offset;
        await write(localHeader(nameBytes, crc, page.bytes.byteLength));
        await write(nameBytes);
        await write(page.bytes);
        entries.push({ nameBytes, crc, size: page.bytes.byteLength, localOffset });
        saved += 1;
      }
      if (onPage) {
        onPage(n);
      }
    }

    const centralOffset = offset;
    for (let i = 0; i < entries.length; i += 1) {
      await write(centralHeader(entries[i]));
      await write(entries[i].nameBytes);
    }
    await write(endRecord(entries.length, offset - centralOffset, centralOffset));
    return saved;
  }

  MindGraphDocExtract.crc32 = crc32;
  MindGraphDocExtract.writeStoredZip = writeStoredZip;
  global.MindGraphDocExtract = MindGraphDocExtract;
})(typeof self !== "undefined" ? self : globalThis);

/**
 * Join a video-only MP4 and an audio-only MP4 into one file.
 * Bilibili DASH stores the picture and the sound as two downloads.
 */
(function (global) {
  "use strict";

  /**
   * @param {ArrayBuffer | Uint8Array} bytes
   * @param {boolean} audioOnly
   * @returns {Promise<{ info: object, samples: Map<number, object[]> }>}
   */
  function readIso(bytes, audioOnly) {
    const MP4Box = global.MP4Box;
    if (!MP4Box || typeof MP4Box.createFile !== "function") {
      return Promise.reject(new Error("VIDEO_MP4_FAILED"));
    }
    return new Promise((resolve, reject) => {
      const file = MP4Box.createFile();
      /** @type {Map<number, object[]>} */
      const samples = new Map();
      /** @type {object | null} */
      let info = null;
      let settled = false;

      /**
       * @param {string} message
       */
      function fail(message) {
        if (settled) {
          return;
        }
        settled = true;
        reject(new Error(message));
      }

      file.onError = () => fail("VIDEO_MP4_FAILED");
      file.onReady = (ready) => {
        info = ready;
        const tracks = ready && Array.isArray(ready.tracks) ? ready.tracks : [];
        const selected = audioOnly ? tracks.filter((track) => track.audio) : tracks;
        if (!selected.length) {
          fail("VIDEO_MP4_FAILED");
          return;
        }
        selected.forEach((track) => {
          samples.set(track.id, []);
          file.setExtractionOptions(track.id, null, {
            nbSamples: track.nb_samples || 1,
          });
        });
        file.start();
      };
      file.onSamples = (id, _user, list) => {
        const bucket = samples.get(id);
        if (bucket && Array.isArray(list)) {
          list.forEach((sample) => bucket.push(sample));
        }
        if (!info || settled) {
          return;
        }
        const selectedIds = [...samples.keys()];
        const done = selectedIds.every((trackId) => {
          const track = info.tracks.find((item) => item.id === trackId);
          const got = samples.get(trackId) || [];
          return got.length >= ((track && track.nb_samples) || 0);
        });
        if (done) {
          settled = true;
          resolve({ info, samples });
        }
      };
      const raw = bytes instanceof ArrayBuffer
        ? bytes
        : bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
      raw.fileStart = 0;
      try {
        file.appendBuffer(raw);
        file.flush();
      } catch {
        fail("VIDEO_MP4_FAILED");
      }
    });
  }

  /**
   * @param {object} track
   * @param {object[]} samples
   * @returns {object}
   */
  function trackOptions(track, samples) {
    const codec = String(track.codec || "");
    const description = samples[0] && samples[0].description;
    const boxes = description && Array.isArray(description.boxes) ? description.boxes : [];
    const options = {
      timescale: track.timescale || 1,
      type: codec.slice(0, 4) || (track.video ? "avc1" : "mp4a"),
      hdlr: track.video ? "vide" : "soun",
      description_boxes: boxes,
      duration: track.movie_duration || 0,
      media_duration: track.duration || 0,
    };
    if (track.video) {
      options.width = track.video.width || track.track_width || 0;
      options.height = track.video.height || track.track_height || 0;
    }
    if (track.audio) {
      options.channel_count = track.audio.channel_count || 1;
      options.samplerate = track.audio.sample_rate || 44100;
      options.hdlr = "soun";
    }
    return options;
  }

  /**
   * @param {object} file
   * @param {number} trackId
   * @param {object[]} samples
   */
  function writeSamples(file, trackId, samples) {
    samples.forEach((sample) => {
      file.addSample(trackId, sample.data, {
        duration: sample.duration || 1,
        dts: sample.dts || 0,
        cts: sample.cts || 0,
        is_sync: Boolean(sample.is_sync),
      });
    });
  }

  /**
   * @param {ArrayBuffer | Uint8Array} videoBytes
   * @param {ArrayBuffer | Uint8Array} audioBytes
   * @returns {Promise<Uint8Array>}
   */
  async function mergeIsoTracks(videoBytes, audioBytes) {
    const video = await readIso(videoBytes);
    const videoHasSound = video.info.tracks.some((track) => track.audio);
    if (videoHasSound || !audioBytes) {
      return videoBytes instanceof Uint8Array ? videoBytes : new Uint8Array(videoBytes);
    }
    const audio = await readIso(audioBytes);
    const picture = video.info.tracks.find((track) => track.video);
    const sound = audio.info.tracks.find((track) => track.audio);
    if (!picture || !sound) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const out = global.MP4Box.createFile();
    const videoId = out.addTrack(trackOptions(picture, video.samples.get(picture.id) || []));
    const audioId = out.addTrack(trackOptions(sound, audio.samples.get(sound.id) || []));
    if (!videoId || !audioId) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    writeSamples(out, videoId, video.samples.get(picture.id) || []);
    writeSamples(out, audioId, audio.samples.get(sound.id) || []);
    return new Uint8Array(out.getBuffer());
  }

  /**
   * Keep the speech track. A file that is already audio is returned unchanged.
   * @param {ArrayBuffer | Uint8Array} bytes
   * @returns {Promise<Uint8Array>}
   */
  async function extractAudioTrack(bytes) {
    const parsed = await readIso(bytes, true);
    const sound = parsed.info.tracks.find((track) => track.audio);
    const picture = parsed.info.tracks.find((track) => track.video);
    if (!sound) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    if (!picture) {
      return bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    }
    const samples = parsed.samples.get(sound.id) || [];
    if (!samples.length) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    const out = global.MP4Box.createFile();
    const audioId = out.addTrack(trackOptions(sound, samples));
    if (!audioId) {
      throw new Error("VIDEO_MP4_FAILED");
    }
    writeSamples(out, audioId, samples);
    return new Uint8Array(out.getBuffer());
  }

  global.MindGraphMp4Merge = { mergeIsoTracks, extractAudioTrack };
})(typeof globalThis !== "undefined" ? globalThis : self);

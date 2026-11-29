/**
 * One captured video soundtrack in the extension's IndexedDB.
 * chrome.storage.local is too small for a class recording.
 */
(function (global) {
  "use strict";

  const DB_NAME = "mindgraph-capture";
  const STORE_NAME = "video-audio";
  const RECORD_KEY = "current";

  /**
   * @returns {boolean}
   */
  function hasIndexedDb() {
    return typeof indexedDB !== "undefined" && typeof indexedDB.open === "function";
  }

  /**
   * @param {IDBRequest} request
   * @returns {Promise<unknown>}
   */
  function requestToPromise(request) {
    return new Promise((resolve, reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("indexeddb"));
    });
  }

  /**
   * @param {IDBTransaction} transaction
   * @returns {Promise<void>}
   */
  function transactionDone(transaction) {
    return new Promise((resolve, reject) => {
      transaction.oncomplete = () => resolve();
      transaction.onabort = () => reject(transaction.error || new Error("indexeddb"));
      transaction.onerror = () => reject(transaction.error || new Error("indexeddb"));
    });
  }

  /**
   * @returns {Promise<IDBDatabase>}
   */
  function openDb() {
    if (!hasIndexedDb()) {
      return Promise.reject(new Error("indexeddb"));
    }
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, 1);
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME);
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("indexeddb"));
    });
  }

  /**
   * @param {object} record
   * @returns {Promise<void>}
   */
  async function saveCurrent(record) {
    const db = await openDb();
    try {
      const transaction = db.transaction(STORE_NAME, "readwrite");
      transaction.objectStore(STORE_NAME).put(record, RECORD_KEY);
      await transactionDone(transaction);
    } finally {
      db.close();
    }
  }

  /**
   * @returns {Promise<object | null>}
   */
  async function readCurrent() {
    if (!hasIndexedDb()) {
      return null;
    }
    const db = await openDb();
    try {
      const transaction = db.transaction(STORE_NAME, "readonly");
      const value = await requestToPromise(transaction.objectStore(STORE_NAME).get(RECORD_KEY));
      return value && typeof value === "object" ? value : null;
    } finally {
      db.close();
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async function forgetCurrent() {
    if (!hasIndexedDb()) {
      return;
    }
    const db = await openDb();
    try {
      const transaction = db.transaction(STORE_NAME, "readwrite");
      transaction.objectStore(STORE_NAME).delete(RECORD_KEY);
      await transactionDone(transaction);
    } finally {
      db.close();
    }
  }

  global.MindGraphVideoStore = {
    saveCurrent,
    readCurrent,
    forgetCurrent,
  };
})(typeof globalThis !== "undefined" ? globalThis : self);

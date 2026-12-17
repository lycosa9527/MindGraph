// pdfjs-dist 6 calls Promise.try (Chrome 128+, Safari 18.2+).
if (typeof Promise.try !== 'function') {
  Object.defineProperty(Promise, 'try', {
    value: function promiseTry(callback, ...args) {
      return new this((resolve) => resolve(callback(...args)))
    },
    configurable: true,
    writable: true,
  })
}

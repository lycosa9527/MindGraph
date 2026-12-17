/**
 * pdfjs-dist 6 calls `Promise.try` on the main thread (Chrome 128+, Safari 18.2+).
 * The worker gets the same polyfill from `public/pdf.worker.entry.mjs`.
 */

type PromiseTry = <T>(callback: (...args: unknown[]) => T | PromiseLike<T>, ...args: unknown[]) => Promise<T>

type PromiseWithTry = PromiseConstructor & { try?: PromiseTry }

export function installPromiseTryPolyfill(): void {
  const ctor = Promise as PromiseWithTry
  if (typeof ctor.try === 'function') {
    return
  }
  Object.defineProperty(Promise, 'try', {
    value: function promiseTry<T>(
      this: PromiseConstructor,
      callback: (...args: unknown[]) => T | PromiseLike<T>,
      ...args: unknown[]
    ): Promise<T> {
      return new this<T>((resolve) => resolve(callback(...args)))
    },
    configurable: true,
    writable: true,
  })
}

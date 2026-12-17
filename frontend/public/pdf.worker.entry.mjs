// Module requests evaluate in source order: the polyfill must stay first.
// The fake-worker fallback imports this file on the main thread and reads
// WorkerMessageHandler, so the worker's exports are re-exported.
import './promise-try-polyfill.mjs'
export * from './pdf.worker.min.mjs'

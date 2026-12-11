import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const previewSrc = readFileSync(resolve(root, 'src/utils/renderPdfPreview.ts'), 'utf8')
const documentSrc = readFileSync(resolve(root, 'src/utils/pdfjsDocument.ts'), 'utf8')
const workerEntrySrc = readFileSync(resolve(root, 'public/pdf.worker.entry.mjs'), 'utf8')
const slideSrc = readFileSync(
  resolve(root, 'src/components/clipTeaching/ClipTeachingSlideStrip.vue'),
  'utf8'
)

describe('renderPdfPreview', () => {
  it('loads pdfjs-dist only when a PDF is rendered', () => {
    expect(previewSrc).not.toMatch(/pdfjs-dist/)
    expect(previewSrc).toMatch(/openPdfDocument/)
    expect(documentSrc).not.toMatch(/import\s+\{[^}]*\}\s+from\s+['"]pdfjs-dist['"]/)
    expect(documentSrc).toMatch(/import\(\s*['"]pdfjs-dist['"]\s*\)/)
    expect(documentSrc).toMatch(/pdf\.worker\.entry\.mjs/)
    expect(documentSrc).toMatch(/installPromiseTryPolyfill\(\)\s*\n\s*pdfJsApi = import\(/)
    expect(documentSrc).toMatch(/pdfjsFactoryUrls/)
    expect(documentSrc).not.toMatch(/pdf\.worker\.min\.js/)
    expect(documentSrc).not.toMatch(/\/pdfjs\//)
    expect(slideSrc).not.toMatch(/getDocument/)
    expect(slideSrc).toMatch(/openPdfDocument/)
  })

  it('polyfills Promise.try in the worker before pdf.js evaluates', () => {
    const polyfillAt = workerEntrySrc.indexOf("import './promise-try-polyfill.mjs'")
    const workerAt = workerEntrySrc.indexOf("export * from './pdf.worker.min.mjs'")
    expect(polyfillAt).toBeGreaterThanOrEqual(0)
    expect(workerAt).toBeGreaterThan(polyfillAt)
  })
})

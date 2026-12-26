import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function readSrc(rel: string): string {
  return readFileSync(resolve(root, rel), 'utf8')
}

describe('one-click diagram optimize chrome', () => {
  it('places Optimize immediately before Share on the File tab', () => {
    const toolbar = readSrc('src/components/canvas/CanvasToolbarMindMap.vue')
    const fileTab = toolbar.slice(
      toolbar.indexOf('template v-if="ribbonTab === \'file\'"'),
      toolbar.indexOf("ribbonTab === 'teaching'")
    )
    expect(fileTab).toContain('<CanvasDiagramOptimizeButton')
    expect(fileTab.indexOf('<CanvasDiagramOptimizeButton')).toBeLessThan(
      fileTab.indexOf('canvas.share.button')
    )
  })

  it('authors the File-tab label in Simplified Chinese', () => {
    const zh = readSrc('src/locales/messages/zh/canvas.ts')
    const en = readSrc('src/locales/messages/en/canvas.ts')
    expect(zh).toContain("'canvas.optimize.button': '一键优化'")
    expect(en).toContain("'canvas.optimize.button': 'Optimize'")
    const button = readSrc('src/components/canvas/CanvasDiagramOptimizeButton.vue')
    expect(button).toContain('k="canvas.optimize.button"')
    expect(button).not.toContain('>Optimize<')
  })

  it('offers structure and constrained content policies', () => {
    const dialog = readSrc('src/components/canvas/CanvasDiagramOptimizeButton.vue')
    expect(dialog).toContain('SwissGlassDialog')
    expect(dialog).toContain('swiss-glass-footer')
    expect(dialog).toContain('mind-map-side-rail-btn--primary')
    expect(dialog).toContain('ElCheckbox')
    expect(dialog).toContain('font-family: inherit')
    expect(dialog).not.toContain('type="checkbox"')
    expect(dialog).toContain('canvas.optimize.policy.structure')
    expect(dialog).toContain('canvas.optimize.policy.content')
    expect(dialog).toContain('canvas.optimize.constraint.theme')
    expect(dialog).toContain('canvas.optimize.constraint.framework')
    expect(dialog).toContain('canvas.optimize.constraint.existingNodes')
    expect(dialog).toContain('canvas.optimize.constraint.knowledge')
    expect(dialog).toContain('canvas.optimize.running')
    expect(dialog).toContain('mm-optimize__confirm')
    expect(dialog).toContain('is-busy')
    expect(dialog).toContain('--mm-optimize-fill')
    const zh = readSrc('src/locales/messages/zh/canvas.ts')
    expect(zh).toContain('只对原句去重、合并、压缩、调序和改写长句，不新增知识点。')
    expect(zh).toContain("'canvas.optimize.running': '正在优化…'")
    const composable = readSrc('src/composables/canvasToolbar/useCanvasDiagramOptimize.ts')
    expect(composable).toContain('/api/canvas/optimize_diagram')
  })

  it('reloads nested locale catalogs on HMR so new zh keys do not fall back to English', () => {
    const i18n = readSrc('src/i18n/index.ts')
    expect(i18n).toContain("import.meta.hot.accept('../locales/messages/en.ts'")
    expect(i18n).toContain('import.meta.hot.accept(() => {')
    expect(i18n).not.toContain("import('../locales/messages/en.ts')")
    expect(i18n).toContain('requestMissingKeyReload')
    const translate = readSrc('src/i18n/translateForUiLocale.ts')
    expect(translate).toContain('requestMissingKeyReload(locale, key)')
  })
})

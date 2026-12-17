import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function readSrc(rel: string): string {
  return readFileSync(resolve(root, rel), 'utf8')
}

describe('mobile homework submit chrome', () => {
  it('mobile canvas syncs the homework route', () => {
    const page = readSrc('src/pages/mobile/MobileCanvasPage.vue')
    const desktop = readSrc('src/pages/CanvasPage.vue')
    const loader = readSrc('src/composables/mobile/useMobileCanvasRouteLoader.ts')
    expect(page).toContain('useHomeworkCanvasRoute()')
    expect(desktop).toContain('useHomeworkCanvasRoute()')
    expect(desktop).toContain('await learningAssignmentCanvas.activate(homeworkId)')
    expect(loader).toContain('await homeworkCanvas.activate(homeworkId)')
  })

  it('places the homework submit bar outside the icon toolbar', () => {
    const page = readSrc('src/pages/mobile/MobileCanvasPage.vue')
    const toolbar = page.slice(
      page.indexOf('class="mobile-toolbar'),
      page.indexOf('class="canvas-area')
    )
    expect(toolbar).not.toContain('learningSpace.submit')
    const barAt = page.indexOf('data-testid="mobile-homework-submit-bar"')
    const canvasAt = page.indexOf('class="canvas-area')
    expect(barAt).toBeGreaterThan(-1)
    expect(barAt).toBeLessThan(canvasAt)
    expect(page).toContain('<LearningAssignmentCanvasBar')
    expect(page).toContain('compact')
  })

  it('flushes the diagram with the same key the submit bar injects', () => {
    const page = readSrc('src/pages/mobile/MobileCanvasPage.vue')
    const bar = readSrc('src/components/learningSpace/LearningAssignmentCanvasBar.vue')
    expect(page).toContain('provide(homeworkCanvasFlushKey')
    expect(page).toContain('flushOnLeave')
    expect(bar).toContain('inject(homeworkCanvasFlushKey, null)')
    expect(bar).toContain('if (flushCanvas) await flushCanvas()')
    const flushAt = bar.indexOf('await flushCanvas()')
    const postAt = bar.indexOf('await submitStudentAssignment')
    expect(flushAt).toBeGreaterThan(-1)
    expect(flushAt).toBeLessThan(postAt)
  })

  it('marks homework drafts hydrated after a mobile library load', () => {
    const loader = readSrc('src/composables/mobile/useMobileCanvasRouteLoader.ts')
    expect(loader).toContain('homeworkCanvas.markDraftHydrated()')
    expect(loader).toContain('homeworkCanvas.bindDraftDiagram(diagramId, { force: true })')
  })
})

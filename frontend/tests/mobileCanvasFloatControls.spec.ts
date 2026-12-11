import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function readSrc(rel: string): string {
  return readFileSync(resolve(root, rel), 'utf8')
}

describe('mobile canvas float controls', () => {
  it('stacks fit-to-screen above undo above professional content', () => {
    const page = readSrc('src/pages/mobile/MobileCanvasPage.vue')
    const stack = page.slice(
      page.indexOf('class="mobile-zoom-controls'),
      page.indexOf('</div>', page.indexOf('mobile-canvas-undo'))
    )
    const fit = stack.indexOf('data-testid="mobile-canvas-fit"')
    const undo = stack.indexOf('data-testid="mobile-canvas-undo"')
    const level = stack.indexOf('<MobileCanvasContentLevelButton')
    expect(fit).toBeGreaterThan(-1)
    expect(undo).toBeGreaterThan(fit)
    expect(level).toBeGreaterThan(undo)
    expect(stack).toContain('v-if="showProfessionalContent"')
    expect(stack).toContain("t('canvas.zoomControls.fitCanvas')")
    expect(stack).toContain('handleFitToScreen')
    expect(stack).toContain('<Maximize2')
    expect(stack).toContain("t('canvas.toolbar.undo')")
    expect(stack).toContain('handleUndo')
    expect(stack).toContain('<Undo2')
    expect(stack).not.toContain('zoomReset')
    expect(stack).not.toContain('RotateCcw')
  })

  it('professional content matches the desktop dropdown', () => {
    const page = readSrc('src/pages/mobile/MobileCanvasPage.vue')
    const button = readSrc('src/components/mobile/MobileCanvasContentLevelButton.vue')
    const desktop = readSrc('src/components/canvas/CanvasToolbarMindMapAudiencePicker.vue')
    const menu = readSrc('src/components/canvas/ProfessionalContentLevelMenu.vue')
    const popper = readSrc('src/components/canvas/canvasToolbarMindMapPopper.css')
    expect(page).toContain('isCanvasEditorRibbonFamily(')
    expect(page).toContain('showCanvasAiFeatures.value')
    expect(button).toContain('data-testid="mobile-canvas-content-level"')
    expect(button).toContain('<User')
    expect(button).toContain(':title="buttonAriaLabel"')
    expect(button).toContain('dismissGuide()')
    expect(button).toContain("reason === 'escape'")
    expect(button).toContain('<ProfessionalContentLevelMenu')
    expect(button).toContain('canvasToolbarMindMapPopper.css')
    expect(button).toContain('useProfessionalContentLevelOptions')
    expect(desktop).toContain('<ProfessionalContentLevelMenu')
    expect(desktop).toContain('useProfessionalContentLevelOptions')
    expect(menu).toContain('class="mm-pro-level"')
    expect(menu).toContain('class="mm-pro-level__title"')
    expect(menu).toContain('class="mm-pro-level__hint"')
    expect(menu).toContain('useProfessionalContentLevelOptions')
    expect(menu).toContain('aiContentLevelStore.setLevel(id)')
    expect(popper).toContain('z-index: 5100 !important;')
  })

  it('undo uses the diagram history guard', () => {
    const toolbar = readSrc('src/composables/mobile/useMobileCanvasToolbar.ts')
    expect(toolbar).toContain('tryCollabGuardedUndo()')
    expect(toolbar).not.toContain('view:zoom_reset_requested')
  })
})

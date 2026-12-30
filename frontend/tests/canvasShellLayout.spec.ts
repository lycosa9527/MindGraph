import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

function readSrc(rel: string): string {
  return readFileSync(resolve(root, rel), 'utf8')
}

describe('canvas shell layout', () => {
  it('keeps the app sidebar on the diagram editor', () => {
    const router = readSrc('src/router/index.ts')
    expect(router).toContain("path: '/canvas'")
    expect(router).toMatch(/path: '\/canvas'[\s\S]*?meta: \{ requiresAuth: true, layout: 'main'/)
    expect(router).toContain("path: '/privacy'")
    expect(router).toMatch(/path: '\/privacy'[\s\S]*?meta: \{ layout: 'canvas'/)

    const layout = readSrc('src/layouts/MainLayout.vue')
    expect(layout).toContain('<AppSidebar v-if="!hideAppSidebar" />')
    expect(layout).toContain("route.path === '/canvas'")
    expect(layout).toContain('useCanvasSidebar()')

    const css = readSrc('src/styles/index.css')
    expect(css).toContain('--mg-shell-inset-left')
    expect(css).toContain('html:has(.app-sidebar:not(.app-sidebar--collapsed))')
    expect(css).toContain('html:has(.canvas-page:fullscreen)')

    const rail = readSrc('src/components/canvas/CollabUserRail.vue')
    expect(rail).toContain('left: var(--mg-shell-inset-left, 0px)')

    const kitty = readSrc('src/components/kitty/KittyCanvasAnchor.vue')
    expect(kitty).toContain('--mg-shell-inset-left')
  })
})

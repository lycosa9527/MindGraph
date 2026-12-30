import { createApp, defineComponent, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

import { createPinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useCanvasSidebar } from '@/composables/sidebar/useCanvasSidebar'
import { useUIStore } from '@/stores/ui'

function canvasRoutes() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/mindgraph', component: { template: '<div />' } },
      { path: '/canvas', component: { template: '<div />' } },
      { path: '/mindmate', component: { template: '<div />' } },
    ],
  })
}

async function mountAt(path: string) {
  const pinia = createPinia()
  const ui = useUIStore(pinia)
  const router = canvasRoutes()
  await router.push(path)
  await router.isReady()
  const host = document.createElement('div')
  const app = createApp(
    defineComponent({
      setup() {
        useCanvasSidebar()
        return () => h('div')
      },
    })
  )
  app.use(pinia)
  app.use(router)
  app.mount(host)
  return { app, router, ui }
}

describe('useCanvasSidebar', () => {
  const apps: ReturnType<typeof createApp>[] = []

  beforeEach(() => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        matches: false,
        media: '',
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }))
    )
  })

  afterEach(() => {
    for (const app of apps) app.unmount()
    apps.length = 0
  })

  it('collapses to the icon rail on entry and restores the previous state on leave', async () => {
    const { app, router, ui } = await mountAt('/mindgraph')
    apps.push(app)
    ui.setSidebarCollapsed(false)

    await router.push('/canvas')
    await nextTick()
    expect(ui.sidebarCollapsed).toBe(true)

    await router.push({ path: '/canvas', query: { diagramId: 'd1' } })
    await nextTick()
    expect(ui.sidebarCollapsed).toBe(true)

    ui.setSidebarCollapsed(false)
    await router.push('/mindmate')
    await nextTick()
    expect(ui.sidebarCollapsed).toBe(false)
  })

  it('restores a sidebar that was already collapsed', async () => {
    const { app, router, ui } = await mountAt('/mindgraph')
    apps.push(app)
    ui.setSidebarCollapsed(true)

    await router.push('/canvas')
    await nextTick()
    ui.setSidebarCollapsed(false)

    await router.push('/mindgraph')
    await nextTick()
    expect(ui.sidebarCollapsed).toBe(true)
  })

  it('restores the sidebar when the layout unmounts on the canvas', async () => {
    const { app, ui } = await mountAt('/canvas')
    expect(ui.sidebarCollapsed).toBe(true)
    app.unmount()
    expect(ui.sidebarCollapsed).toBe(false)
  })
})

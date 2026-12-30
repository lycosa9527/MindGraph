import type { RouteLocationNormalizedLoaded, Router } from 'vue-router'

import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { startNewCanvasDiagram } from '@/composables/canvasPage/startNewCanvasDiagram'
import { useDiagramStore } from '@/stores/diagram'

vi.stubGlobal(
  'matchMedia',
  vi.fn(() => ({
    matches: false,
    media: '',
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }))
)

const switchCanvasDiagramType = vi.fn(() => true)
const leaveDiagramShareSession = vi.fn(async () => undefined)

vi.mock('@/composables/canvasPage/switchCanvasDiagramType', () => ({
  switchCanvasDiagramType: (...args: unknown[]) => switchCanvasDiagramType(...args),
}))

vi.mock('@/composables/canvas/diagramShareSession', () => ({
  leaveDiagramShareSession: () => leaveDiagramShareSession(),
}))

vi.mock('@/config/diagramAvailability', () => ({
  canLoadComingSoonBlankCanvas: () => true,
}))

function autosave(
  overrides: {
    dirty?: boolean
    saved?: boolean
    reason?: string
  } = {}
) {
  return {
    isDirty: { value: Boolean(overrides.dirty) },
    drainPersistQueue: vi.fn(async () => undefined),
    flushOnLeave: vi.fn(async () => ({
      saved: overrides.saved ?? true,
      reason: overrides.reason,
    })),
    cancelTimer: vi.fn(),
    setSuppressFromLibrary: vi.fn(),
  }
}

function routeStub(): RouteLocationNormalizedLoaded {
  return {
    path: '/canvas',
    query: { diagramId: 'd1' },
  } as RouteLocationNormalizedLoaded
}

function routerStub(): Router {
  return { replace: vi.fn() } as unknown as Router
}

describe('startNewCanvasDiagram', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    switchCanvasDiagramType.mockClear()
    leaveDiagramShareSession.mockClear()
    const diagramStore = useDiagramStore()
    diagramStore.setDiagramType('mindmap')
  })

  it('saves a dirty canvas before opening a blank type', async () => {
    const save = autosave({ dirty: true, saved: true })
    const notifySaveFailed = vi.fn()
    const afterBlankLoad = vi.fn()

    const started = await startNewCanvasDiagram({
      diagramType: 'circle_map',
      route: routeStub(),
      router: routerStub(),
      diagramAutoSave: save,
      clearSnapshots: vi.fn(),
      afterBlankLoad,
      notifySaveFailed,
      notifyComingSoon: vi.fn(),
    })

    expect(started).toBe(true)
    expect(save.flushOnLeave).toHaveBeenCalled()
    expect(switchCanvasDiagramType).toHaveBeenCalledWith(
      'circle_map',
      expect.objectContaining({ route: expect.anything(), router: expect.anything() })
    )
    expect(afterBlankLoad).toHaveBeenCalledWith('circle_map')
    expect(notifySaveFailed).not.toHaveBeenCalled()
  })

  it('stays on the current diagram when save-before-switch fails', async () => {
    const save = autosave({ dirty: true, saved: false, reason: 'error' })
    const notifySaveFailed = vi.fn()

    const started = await startNewCanvasDiagram({
      diagramType: 'circle_map',
      route: routeStub(),
      router: routerStub(),
      diagramAutoSave: save,
      clearSnapshots: vi.fn(),
      notifySaveFailed,
      notifyComingSoon: vi.fn(),
    })

    expect(started).toBe(false)
    expect(notifySaveFailed).toHaveBeenCalled()
    expect(switchCanvasDiagramType).not.toHaveBeenCalled()
  })
})

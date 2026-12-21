import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'

const authFetchMock = vi.hoisted(() => vi.fn())

vi.mock('@/utils/api', () => ({
  authFetch: authFetchMock,
}))

vi.mock('@/composables/core/notifications', () => ({
  notify: { warning: vi.fn(), error: vi.fn(), success: vi.fn(), info: vi.fn() },
}))

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function memoryStorage(): Storage {
  const map = new Map<string, string>()
  return {
    get length() {
      return map.size
    },
    clear: () => map.clear(),
    getItem: (key: string) => map.get(key) ?? null,
    key: (index: number) => [...map.keys()][index] ?? null,
    removeItem: (key: string) => {
      map.delete(key)
    },
    setItem: (key: string, value: string) => {
      map.set(key, value)
    },
  }
}

function stubAuthUser(): void {
  const authStore = useAuthStore()
  authStore.user = {
    id: '1',
    username: 'tester',
    phone: '100',
    role: 'personal_trial',
    avatar: '🙂',
  }
}

function mockListResponses(): void {
  authFetchMock.mockImplementation(async (url: string) => {
    if (String(url).includes('/api/diagram-folders')) {
      return jsonResponse({ folders: [] })
    }
    if (String(url).includes('/api/diagrams')) {
      return jsonResponse({
        diagrams: [{ id: 'd1', title: 'One', diagram_type: 'mindmap' }],
        total: 1,
        page: 1,
        page_size: 50,
        has_more: false,
        max_diagrams: 10,
      })
    }
    return jsonResponse({})
  })
}

function diagramsListCallCount(): number {
  return authFetchMock.mock.calls.filter((call) => String(call[0]).includes('/api/diagrams?'))
    .length
}

describe('savedDiagrams fetchDiagrams dedupe', () => {
  beforeEach(() => {
    vi.useRealTimers()
    vi.stubGlobal('localStorage', memoryStorage())
    vi.stubGlobal('sessionStorage', memoryStorage())
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        matches: false,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }))
    )
    setActivePinia(createPinia())
    authFetchMock.mockReset()
    stubAuthUser()
    mockListResponses()
  })

  it('coalesces concurrent fetchDiagrams into one list+folders pair', async () => {
    let release!: () => void
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    authFetchMock.mockImplementation(async (url: string) => {
      await gate
      if (String(url).includes('/api/diagram-folders')) {
        return jsonResponse({ folders: [] })
      }
      return jsonResponse({
        diagrams: [],
        total: 0,
        page: 1,
        page_size: 50,
        has_more: false,
        max_diagrams: 10,
      })
    })

    const store = useSavedDiagramsStore()
    const p1 = store.fetchDiagrams()
    const p2 = store.fetchDiagrams()
    const p3 = store.fetchDiagrams()
    expect(diagramsListCallCount()).toBe(1)
    release()
    await Promise.all([p1, p2, p3])
    expect(diagramsListCallCount()).toBe(1)
  })

  it('skips network within TTL unless force', async () => {
    const store = useSavedDiagramsStore()
    await store.fetchDiagrams()
    expect(diagramsListCallCount()).toBe(1)
    await store.fetchDiagrams()
    expect(diagramsListCallCount()).toBe(1)
    await store.fetchDiagrams(1, 50, { force: true })
    expect(diagramsListCallCount()).toBe(2)
  })

  it('clears TTL on reset so the next fetch hits the network', async () => {
    const store = useSavedDiagramsStore()
    await store.fetchDiagrams()
    store.reset()
    await store.fetchDiagrams()
    expect(diagramsListCallCount()).toBe(2)
  })

  it('invalidates TTL when the authenticated user changes', async () => {
    const store = useSavedDiagramsStore()
    await store.fetchDiagrams()
    expect(diagramsListCallCount()).toBe(1)
    expect(store.diagrams).toHaveLength(1)

    const authStore = useAuthStore()
    authStore.user = {
      id: '2',
      username: 'other',
      phone: '200',
      role: 'personal_trial',
      avatar: '🙂',
    }

    await store.fetchDiagrams()
    expect(diagramsListCallCount()).toBe(2)
  })

  it('force retries after a failed shared in-flight fetch', async () => {
    let attempt = 0
    authFetchMock.mockImplementation(async (url: string) => {
      if (String(url).includes('/api/diagram-folders')) {
        return jsonResponse({ folders: [] })
      }
      attempt += 1
      if (attempt === 1) {
        return jsonResponse({ detail: 'boom' }, 500)
      }
      return jsonResponse({
        diagrams: [{ id: 'd2', title: 'Two', diagram_type: 'mindmap' }],
        total: 1,
        page: 1,
        page_size: 50,
        has_more: false,
        max_diagrams: 10,
      })
    })

    const store = useSavedDiagramsStore()
    const p1 = store.fetchDiagrams()
    const p2 = store.fetchDiagrams(1, 50, { force: true })
    const [r1, r2] = await Promise.all([p1, p2])
    expect(r1).toBe(false)
    expect(r2).toBe(true)
    expect(diagramsListCallCount()).toBe(2)
    expect(store.diagrams[0]?.id).toBe('d2')
  })

  it('fails the list fetch when a later page is missing', async () => {
    authFetchMock.mockImplementation(async (url: string) => {
      if (String(url).includes('/api/diagram-folders')) {
        return jsonResponse({ folders: [] })
      }
      if (String(url).includes('page=2')) {
        return jsonResponse({ detail: 'boom' }, 500)
      }
      return jsonResponse({
        diagrams: [{ id: 'd1', title: 'One', diagram_type: 'mindmap' }],
        total: 51,
        page: 1,
        page_size: 50,
        has_more: true,
        max_diagrams: 100,
      })
    })

    const store = useSavedDiagramsStore()
    const ok = await store.fetchDiagrams()
    expect(ok).toBe(false)
    expect(store.error).toBeTruthy()
    expect(store.diagrams).toHaveLength(1)
    expect(store.diagrams[0]?.id).toBe('d1')
  })

  it('shows the first diagram page before later pages finish', async () => {
    let releasePage2!: () => void
    const page2Gate = new Promise<void>((resolve) => {
      releasePage2 = resolve
    })
    authFetchMock.mockImplementation(async (url: string) => {
      if (String(url).includes('/api/diagram-folders')) {
        return jsonResponse({ folders: [] })
      }
      if (String(url).includes('page=2')) {
        await page2Gate
        return jsonResponse({
          diagrams: [{ id: 'd2', title: 'Two', diagram_type: 'mindmap' }],
          total: 2,
          page: 2,
          page_size: 1,
          has_more: false,
          max_diagrams: 100,
        })
      }
      return jsonResponse({
        diagrams: [{ id: 'd1', title: 'One', diagram_type: 'mindmap' }],
        total: 2,
        page: 1,
        page_size: 1,
        has_more: true,
        max_diagrams: 100,
      })
    })

    const store = useSavedDiagramsStore()
    const pending = store.fetchDiagrams(1, 1)
    await vi.waitFor(() => {
      expect(store.diagrams).toHaveLength(1)
    })
    expect(store.diagrams[0]?.id).toBe('d1')
    releasePage2()
    await pending
    expect(store.diagrams.map((diagram) => diagram.id)).toEqual(['d1', 'd2'])
  })

  it('keeps the current list on refresh until later pages finish', async () => {
    const store = useSavedDiagramsStore()
    await store.fetchDiagrams()
    expect(store.diagrams.map((diagram) => diagram.id)).toEqual(['d1'])

    let releasePage2!: () => void
    const page2Gate = new Promise<void>((resolve) => {
      releasePage2 = resolve
    })
    authFetchMock.mockImplementation(async (url: string) => {
      if (String(url).includes('/api/diagram-folders')) {
        return jsonResponse({ folders: [] })
      }
      if (String(url).includes('page=2')) {
        await page2Gate
        return jsonResponse({
          diagrams: [{ id: 'd2', title: 'Two', diagram_type: 'mindmap' }],
          total: 2,
          page: 2,
          page_size: 1,
          has_more: false,
          max_diagrams: 100,
        })
      }
      return jsonResponse({
        diagrams: [{ id: 'd3', title: 'Three', diagram_type: 'mindmap' }],
        total: 2,
        page: 1,
        page_size: 1,
        has_more: true,
        max_diagrams: 100,
      })
    })

    const pending = store.fetchDiagrams(1, 1, { force: true })
    await vi.waitFor(() => {
      expect(diagramsListCallCount()).toBeGreaterThan(1)
    })
    expect(store.diagrams.map((diagram) => diagram.id)).toEqual(['d1'])
    releasePage2()
    await pending
    expect(store.diagrams.map((diagram) => diagram.id)).toEqual(['d3', 'd2'])
  })
})

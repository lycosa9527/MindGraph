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

describe('savedDiagrams duplicate', () => {
  beforeEach(() => {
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
    const authStore = useAuthStore()
    authStore.user = {
      id: '1',
      username: 'tester',
      phone: '100',
      role: 'personal_trial',
      avatar: '🙂',
    }
  })

  it('keeps the source folder on the copied library row', async () => {
    const store = useSavedDiagramsStore()
    store.diagrams = [
      {
        id: 'diag-1',
        title: '导图',
        diagram_type: 'mindmap',
        thumbnail: null,
        updated_at: '2026-01-01T00:00:00Z',
        is_pinned: false,
        folder_id: 'folder-2',
      },
    ]
    authFetchMock.mockResolvedValue(
      jsonResponse({
        id: 'diag-copy',
        title: '导图 副本',
        diagram_type: 'mindmap',
        thumbnail: null,
        updated_at: '2026-01-02T00:00:00Z',
        language: 'zh',
        created_at: '2026-01-02T00:00:00Z',
        spec: { type: 'mindmap' },
      })
    )

    const copied = await store.duplicateDiagram('diag-1')

    expect(copied?.id).toBe('diag-copy')
    expect(store.diagrams[0]?.id).toBe('diag-copy')
    expect(store.diagrams[0]?.folder_id).toBe('folder-2')
    expect(authFetchMock).toHaveBeenCalledWith('/api/diagrams/diag-1/duplicate', {
      method: 'POST',
    })
  })
})

/**
 * Browsers without BroadcastChannel (WeChat WebView, Safari 14) still hold
 * the Kitty wake stream. That notice must not run before the teardown is stored.
 */
import { createApp, defineComponent } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { afterEach, describe, expect, it, vi } from 'vitest'

import { createKittyDesktopPollLeader } from '@/composables/kitty/kittyDesktopPollLeader'
import { useKittyDesktopActionPoll } from '@/composables/kitty/useKittyDesktopActionPoll'

const authHolder = vi.hoisted(() => ({
  isAuthenticated: null as { value: boolean } | null,
}))
const eventSourceUrls: string[] = []

vi.mock('@/stores/auth', async () => {
  const { ref: vueRef } = await import('vue')
  const isAuthenticated = vueRef(true)
  authHolder.isAuthenticated = isAuthenticated
  return { useAuthStore: () => ({ isAuthenticated }) }
})

vi.mock('@/stores/featureFlags', () => ({
  useFeatureFlagsStore: () => ({
    flags: { feature_kitty_agent: true },
    getFeatureKittyAgent: () => true,
    fetchFlags: () => Promise.resolve(),
  }),
}))

vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))

vi.mock('@/utils/apiClient', () => ({
  apiRequest: vi.fn(async () => ({
    ok: true,
    json: async () => ({ active: false }),
  })),
}))

vi.mock('vue-router', () => ({
  useRoute: () => ({
    path: '/mindmate',
    meta: { layout: 'main' },
    query: {},
  }),
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    currentRoute: { value: { path: '/mindmate', query: {} } },
  }),
}))

class FakeEventSource {
  static readonly CONNECTING = 0
  static readonly OPEN = 1
  static readonly CLOSED = 2
  url: string
  withCredentials: boolean
  onopen: ((event: Event) => void) | null = null
  onmessage: ((event: MessageEvent) => void) | null = null
  onerror: ((event: Event) => void) | null = null

  constructor(url: string, init?: { withCredentials?: boolean }) {
    this.url = url
    this.withCredentials = init?.withCredentials === true
    eventSourceUrls.push(url)
  }

  close(): void {
    /* leader teardown stops the stream */
  }
}

const nativeBroadcastChannel = globalThis.BroadcastChannel

function mountPoll(): { unmount: () => void } {
  const pinia = createPinia()
  setActivePinia(pinia)
  const app = createApp(
    defineComponent({
      setup() {
        useKittyDesktopActionPoll()
        return () => null
      },
    })
  )
  app.use(pinia)
  const host = document.createElement('div')
  document.body.appendChild(host)
  app.mount(host)
  return {
    unmount: () => {
      app.unmount()
      host.remove()
    },
  }
}

describe('createKittyDesktopPollLeader without BroadcastChannel', () => {
  afterEach(() => {
    if (nativeBroadcastChannel == null) {
      Reflect.deleteProperty(globalThis, 'BroadcastChannel')
    } else {
      globalThis.BroadcastChannel = nativeBroadcastChannel
    }
  })

  it('notifies leadership only after the teardown is returned', async () => {
    Reflect.deleteProperty(globalThis, 'BroadcastChannel')
    const calls: boolean[] = []
    const stop = createKittyDesktopPollLeader((leader) => {
      calls.push(leader)
    })
    expect(calls).toEqual([])
    await Promise.resolve()
    expect(calls).toEqual([true])
    stop()
    stop()
    expect(calls).toEqual([true, false])
  })

  it('drops a pending leadership notice when torn down first', async () => {
    Reflect.deleteProperty(globalThis, 'BroadcastChannel')
    const calls: boolean[] = []
    const stop = createKittyDesktopPollLeader((leader) => {
      calls.push(leader)
    })
    stop()
    await Promise.resolve()
    expect(calls).toEqual([])
  })
})

describe('useKittyDesktopActionPoll without BroadcastChannel', () => {
  afterEach(() => {
    if (nativeBroadcastChannel == null) {
      Reflect.deleteProperty(globalThis, 'BroadcastChannel')
    } else {
      globalThis.BroadcastChannel = nativeBroadcastChannel
    }
    if (authHolder.isAuthenticated != null) {
      authHolder.isAuthenticated.value = true
    }
    eventSourceUrls.length = 0
  })

  it('subscribes once for a signed-in desktop tab', async () => {
    Reflect.deleteProperty(globalThis, 'BroadcastChannel')
    vi.stubGlobal('EventSource', FakeEventSource)
    const mounted = mountPoll()

    await Promise.resolve()

    expect(eventSourceUrls).toEqual(['/api/kitty/desktop_wake/stream'])
    if (authHolder.isAuthenticated == null) {
      throw new Error('auth mock did not publish isAuthenticated')
    }
    authHolder.isAuthenticated.value = false
    await Promise.resolve()
    mounted.unmount()
  })
})

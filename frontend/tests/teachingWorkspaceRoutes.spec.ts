import { type App, createApp, effectScope, nextTick, ref } from 'vue'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'

import { createPinia, disposePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useRecentTeachingTasks } from '@/composables/sidebar/useRecentTeachingTasks'
import TeachingWorkspacePage from '@/interactivePages/TeachingWorkspacePage.vue'
import { notifyTeachingTasksChanged, tasksUrl } from '@/interactivePages/workspacePersistence'
import { useTeachingWorkspaceStore } from '@/interactivePages/workspaceSessions'
import { freshState } from '@/interactivePages/workspaceState'
import { authFetch } from '@/utils/api'

const owner = ref('teacher')
const api = vi.mocked(authFetch)
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    isAuthenticated: true,
    get user() {
      return { id: owner.value, role: 'teacher' }
    },
  }),
}))
vi.mock('@/utils/api', () => ({ authFetch: vi.fn() }))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/interactivePages/TeachingWorkspace.vue', () => ({ default: () => null }))

function task(id: string) {
  return Response.json({ id, title: id, updated_at: '', version: 1, state: freshState(null) })
}

let app: App | undefined
let pinia: ReturnType<typeof createPinia>
async function mount(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/other', component: { render: () => null } },
      { path: '/teaching-workspace/:taskId?', component: TeachingWorkspacePage },
    ],
  })
  await router.push(path)
  app = createApp(RouterView)
  app.use(pinia).use(router).mount(document.createElement('div'))
  return router
}

beforeEach(() => {
  owner.value = 'teacher'
  pinia = createPinia()
  sessionStorage.clear()
  api.mockReset().mockImplementation(async (path) => task(path.slice(tasksUrl.length + 1)))
})
afterEach(() => {
  app?.unmount()
  app = undefined
  disposePinia(pinia)
})

describe('workspace task routes', () => {
  it('prioritizes a deep link over the cached recent binding and restores the URL on re-entry', async () => {
    const router = await mount('/teaching-workspace/first')
    const store = useTeachingWorkspaceStore(pinia)
    await vi.waitFor(() => expect(store.active?.current.value?.id).toBe('first'))
    await router.push('/other')
    await router.push('/teaching-workspace/second')
    await vi.waitFor(() => expect(store.active?.current.value?.id).toBe('second'))
    await router.push('/other')
    await router.push('/teaching-workspace?draft=1#preview')
    await vi.waitFor(() =>
      expect(router.currentRoute.value.fullPath).toBe('/teaching-workspace/second?draft=1#preview')
    )
    expect(api).toHaveBeenCalledTimes(2)
  })

  it('keeps the requested URL during a load and honors a later back navigation', async () => {
    const router = await mount('/teaching-workspace/first')
    const store = useTeachingWorkspaceStore(pinia)
    await vi.waitFor(() => expect(store.active?.current.value?.id).toBe('first'))
    const response = Promise.withResolvers<Response>()
    api.mockReturnValueOnce(response.promise)
    await router.push('/teaching-workspace/second')
    await vi.waitFor(() => expect(api).toHaveBeenCalledTimes(2))
    expect(router.currentRoute.value.path).toBe('/teaching-workspace/second')
    await router.push('/teaching-workspace/first')
    response.resolve(task('second'))
    await vi.waitFor(() => {
      expect(store.pendingOpen).toBe('')
      expect(store.active?.busy.value).toBe('')
      expect(store.active?.current.value?.id).toBe('first')
    })
    expect(router.currentRoute.value.path).toBe('/teaching-workspace/first')
  })

  it('deletes from the sidebar without creating a blank session or keeping a stale bookmark', async () => {
    const store = useTeachingWorkspaceStore(pinia)
    sessionStorage.setItem('mg:teaching:teacher:recent', 'first')
    api.mockResolvedValueOnce(new Response(null, { status: 204 }))
    expect(await store.removeConfirmed({ id: 'first', version: 3 })).toBe('removed')
    expect(api).toHaveBeenCalledWith(
      `${tasksUrl}/first?version=3`,
      expect.objectContaining({
        method: 'DELETE',
      })
    )
    expect(store.active).toBeUndefined()
    expect(sessionStorage.getItem('mg:teaching:teacher:recent')).toBeNull()
  })

  it('cancels a sidebar deletion and pending open on account change', async () => {
    const store = useTeachingWorkspaceStore(pinia)
    const response = Promise.withResolvers<Response>()
    api.mockReturnValueOnce(response.promise)
    store.requestOpen('old')
    const deletion = store.removeConfirmed({ id: 'old', version: 1 })
    owner.value = 'other'
    expect(store.pendingOpen).toBe('')
    expect(api.mock.calls[0][1]?.signal?.aborted).toBe(true)
    response.resolve(new Response(null, { status: 204 }))
    expect(await deletion).toBe('cancelled')
  })

  it('keeps the active task on conflict and clears its route only after confirmed deletion', async () => {
    const router = await mount('/teaching-workspace/first')
    const store = useTeachingWorkspaceStore(pinia)
    await vi.waitFor(() => expect(store.active?.current.value?.id).toBe('first'))
    const entry = { id: 'first', version: 1 }
    api.mockResolvedValueOnce(new Response(null, { status: 409 }))
    expect(await store.removeConfirmed(entry)).toBe('canvas.web.deleteConflict')
    expect(store.active?.current.value?.id).toBe('first')
    api.mockResolvedValueOnce(new Response(null, { status: 204 }))
    expect(await store.removeConfirmed(entry)).toBe('removed')
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/teaching-workspace'))
    expect(store.active?.current.value).toBeNull()
  })
})

describe('sidebar teaching history', () => {
  it('ignores superseded loads and clears the previous account before fetching the next', async () => {
    const first = Promise.withResolvers<Response>()
    const latest = Promise.withResolvers<Response>()
    const other = Promise.withResolvers<Response>()
    api
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(latest.promise)
      .mockReturnValueOnce(other.promise)
    const scope = effectScope()
    try {
      const history = scope.run(() => useRecentTeachingTasks(owner))
      notifyTeachingTasksChanged()
      latest.resolve(Response.json({ items: [{ id: 'latest' }] }))
      await vi.waitFor(() => expect(history?.tasks.value[0]?.id).toBe('latest'))
      owner.value = 'other'
      expect(history?.tasks.value).toEqual([])
      first.resolve(Response.json({ items: [{ id: 'stale' }] }))
      await nextTick()
      expect(history?.loading.value).toBe(true)
      other.resolve(Response.json({ items: [{ id: 'other' }] }))
      await vi.waitFor(() => expect(history?.tasks.value[0]?.id).toBe('other'))
    } finally {
      scope.stop()
    }
    notifyTeachingTasksChanged()
    expect(api).toHaveBeenCalledTimes(3)
  })
})

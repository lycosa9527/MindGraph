import { computed, effectScope, markRaw, onScopeDispose, ref, shallowRef, watch } from 'vue'

import { defineStore } from 'pinia'

import { useLanguage } from '@/composables/core/useLanguage'
import { useAuthStore } from '@/stores/auth'
import { authFetch } from '@/utils/api'

import type { PageSource } from './deck'
import { createTeachingWorkspace } from './useTeachingWorkspace'
import {
  type SavedTask,
  notifyTeachingTasksChanged,
  readTask,
  tasksUrl,
} from './workspacePersistence'
import type { TaskEntry } from './workspaceState'

const recent = 'recent'
const maxIdle = 4

type RemovalResult =
  | 'removed'
  | 'cancelled'
  | 'canvas.web.running'
  | 'canvas.web.deleteConflict'
  | 'canvas.web.loadFailed'

function makeSession(source: PageSource | null, saved?: SavedTask) {
  // Scope belongs to this task, not whichever route first requested it.
  const scope = effectScope(true)
  const runtime = scope.run(() => createTeachingWorkspace(source, saved))
  if (!runtime) throw new Error('Workspace scope unavailable')
  return markRaw({ ...runtime, key: crypto.randomUUID(), scope })
}

export type WorkspaceSession = ReturnType<typeof makeSession>

function protectedSession(session: WorkspaceSession) {
  return !!(session.busy.value || session.dirty.value || session.saving.value)
}

/** Only opaque pointers and playback controls go in tab storage, never diagrams, prompts or skills. */
function bookmarks(owner: string) {
  const prefix = `mg:teaching:${owner}:`
  function read(key: string) {
    try {
      return sessionStorage.getItem(prefix + key)
    } catch {
      return null
    }
  }
  function write(key: string, value?: string) {
    try {
      if (value) sessionStorage.setItem(prefix + key, value)
      else sessionStorage.removeItem(prefix + key)
    } catch {
      // A disabled or full sessionStorage does not affect server saves.
    }
  }
  function restore(session: WorkspaceSession, task: TaskEntry) {
    try {
      const view = JSON.parse(read(`view:${task.id}`) ?? 'null')
      if (!view || view.version !== task.version) return
      if (['resources', 'outputs', 'preview'].includes(view.pane)) session.pane.value = view.pane
      if (view.previewDraft && session.state.value.source) session.previewDraft.value = true
      if (Number.isInteger(view.playback?.index)) session.playback.value = view.playback
    } catch {
      write(`view:${task.id}`)
    }
  }
  return { read, write, restore }
}

export const useTeachingWorkspaceStore = defineStore('teachingWorkspace', () => {
  const auth = useAuthStore()
  const { t } = useLanguage()
  const owner = computed(() =>
    auth.isAuthenticated && auth.user?.role !== 'student' && auth.user?.id != null
      ? String(auth.user.id)
      : ''
  )
  const active = shallowRef<WorkspaceSession>()
  const entries = new Set<WorkspaceSession>()
  const bindings = new Map<string, WorkspaceSession>()
  const placeholders = new Set<WorkspaceSession>()
  const deletions = new Map<string, Promise<Response>>()
  const historyQuery = ref('')
  const historyScroll = ref(0)
  const pendingOpen = ref('')
  let pointers = bookmarks(owner.value)
  let loading: AbortController | undefined
  let account = new AbortController()
  let context = recent
  let visit = 0

  function drop(session: WorkspaceSession) {
    session.scope.stop()
    entries.delete(session)
    placeholders.delete(session)
    for (const [key, bound] of bindings) {
      if (bound === session) bindings.delete(key)
    }
    if (active.value === session) active.value = undefined
  }

  function clear() {
    visit++
    account.abort()
    loading?.abort()
    deletions.clear()
    for (const session of entries) drop(session)
    pendingOpen.value = ''
    historyQuery.value = ''
    historyScroll.value = 0
    context = recent
  }

  watch(
    owner,
    (next) => {
      clear()
      pointers = bookmarks(next)
      account = new AbortController()
    },
    { flush: 'sync' }
  )

  function prune() {
    const idle = [...entries].filter((s) => s !== active.value && !protectedSession(s))
    for (const session of idle.slice(0, Math.max(0, idle.length - maxIdle))) drop(session)
  }

  function bind(key: string, session: WorkspaceSession) {
    bindings.set(key, session)
    if (!placeholders.has(session)) pointers.write(key, session.current.value?.id)
  }

  function activate(session: WorkspaceSession) {
    entries.delete(session)
    entries.add(session)
    active.value = session
    bind(context, session)
    if (context !== recent) bind(recent, session)
    prune()
  }

  function create(source: PageSource | null, saved?: SavedTask, placeholder = false) {
    const session = makeSession(source, saved)
    if (placeholder) placeholders.add(session)
    if (saved) pointers.restore(session, saved)
    session.scope.run(() => {
      watch(
        [session.current, session.pane, session.playback, session.previewDraft],
        () => {
          const task = session.current.value
          if (!task) return
          for (const [key, bound] of bindings) {
            if (bound === session) pointers.write(key, task.id)
          }
          pointers.write(
            `view:${task.id}`,
            JSON.stringify({
              version: task.version,
              pane: session.pane.value,
              playback: session.playback.value,
              previewDraft: session.previewDraft.value,
            })
          )
        },
        { flush: 'sync' }
      )
      // A failed automatic load can become a real draft. Never discard it on re-entry.
      if (placeholder) {
        watch(session.dirty, () => placeholders.delete(session), { once: true, flush: 'sync' })
      }
      watch([session.busy, session.saving, session.dirty], prune)
    })
    activate(session)
    return session
  }

  function find(id: string) {
    return [...entries].find((s) => s.current.value?.id === id)
  }

  async function restore(id: string, from: WorkspaceSession, automatic: boolean) {
    const request = new AbortController()
    loading?.abort()
    loading = request
    from.busy.value = 'open'
    // Navigation can start another restore before the cancelled fetch settles.
    // Release the original editor now, without letting its late response unlock a newer load.
    function release() {
      if (loading !== request) return
      loading = undefined
      from.busy.value = ''
    }
    request.signal.addEventListener('abort', release, { once: true })
    try {
      const deleting = deletions.get(id)
      const removed = deleting && (await deleting).ok
      if (request.signal.aborted) return
      const saved = removed ? null : await readTask(id, request.signal)
      if (request.signal.aborted || active.value !== from) return
      if (!saved) {
        if (automatic) {
          placeholders.delete(from)
          activate(from)
        } else from.error.value = t('canvas.web.loadFailed')
        return
      }
      const previous = find(id)
      if (previous && previous !== from && protectedSession(previous)) {
        activate(previous)
      } else {
        if (previous) drop(previous)
        create(null, saved)
      }
      if (automatic) drop(from)
    } catch {
      if (!request.signal.aborted) from.error.value = t('canvas.web.loadFailed')
    } finally {
      request.signal.removeEventListener('abort', release)
      release()
    }
  }

  /** Entering the page follows the last active task, while canvas bindings stay independent. */
  function enter(key: string | undefined, snapshot?: () => PageSource | null) {
    if (!owner.value) return
    visit++
    loading?.abort()
    for (const pending of placeholders) drop(pending)
    context = key ?? recent
    if (context === recent && !pendingOpen.value) {
      // A failed first save has no history entry. Recover an unbound page draft
      // before following a more recent canvas binding.
      const bound = new Set(bindings.values())
      const draft = [...entries]
        .reverse()
        .find((session) => session.dirty.value && !session.current.value && !bound.has(session))
      if (draft) {
        activate(draft)
        return
      }
    }
    const requested = context === recent ? pendingOpen.value : ''
    if (requested) pendingOpen.value = ''
    const id = requested || pointers.read(context)
    const bound = requested ? undefined : bindings.get(context)
    const cached = bound ?? (id ? find(id) : undefined)
    const taskId = cached?.current.value?.id ?? id
    if (cached && !(taskId && deletions.has(taskId))) {
      activate(cached)
      return
    }
    const session = create(snapshot?.() ?? null, undefined, !!taskId)
    if (taskId) {
      if (context !== recent) pointers.write(recent, taskId)
      void restore(taskId, session, true)
    }
  }

  function adopt(from: string, to: string) {
    const bound = bindings.get(from)
    const id = pointers.read(from)
    if (!bound && !id) return
    bindings.delete(from)
    pointers.write(from)
    if (bound) bind(to, bound)
    else if (id) pointers.write(to, id)
    if (context === from) context = to
  }

  async function finishEditing(from: WorkspaceSession, started: number) {
    if (from.busy.value) return false
    from.busy.value = 'open'
    try {
      const saved = await from.flushDraft()
      if (visit !== started || from !== active.value) return false
      return saved || window.confirm(t('canvas.web.unsaved'))
    } finally {
      from.busy.value = ''
    }
  }

  async function start(source: PageSource | null) {
    const from = active.value
    const started = visit
    if (!owner.value || (from && !(await finishEditing(from, started))) || started !== visit) return
    create(source)
    if (from?.dirty.value) drop(from)
  }

  async function open(entry: Pick<TaskEntry, 'id' | 'version'>) {
    const from = active.value
    const started = visit
    if (!from || !(await finishEditing(from, started)) || started !== visit) return
    const cached = find(entry.id)
    if (
      cached &&
      !(cached === from && from.dirty.value) &&
      (protectedSession(cached) || (cached.current.value?.version ?? 0) >= entry.version)
    ) {
      activate(cached)
    } else {
      await restore(entry.id, from, false)
    }
    if (
      started === visit &&
      active.value !== from &&
      from.dirty.value &&
      active.value?.current.value?.id === entry.id
    )
      drop(from)
  }

  async function remove(entry: TaskEntry, snapshot?: () => PageSource | null) {
    const from = active.value
    if (!from || from.busy.value) return false
    if (!window.confirm(t('canvas.web.removeTask', { name: entry.title }))) return false
    const result = await removeConfirmed(entry, snapshot)
    if (result === 'removed') return true
    if (result !== 'cancelled') from.error.value = t(result)
    return false
  }

  /** Both history menus share the account lifetime, deletion lock and session cleanup. */
  async function removeConfirmed(
    entry: Pick<TaskEntry, 'id' | 'version'>,
    snapshot?: () => PageSource | null
  ): Promise<RemovalResult> {
    const from = active.value
    const target = find(entry.id)
    if (!owner.value) return 'cancelled'
    if (from?.busy.value || deletions.has(entry.id) || (target && protectedSession(target))) {
      return 'canvas.web.running'
    }
    const signal = account.signal
    if (from) from.busy.value = 'delete'
    try {
      const deletion = authFetch(
        `${tasksUrl}/${encodeURIComponent(entry.id)}?version=${entry.version}`,
        { method: 'DELETE', signal }
      )
      deletions.set(entry.id, deletion)
      const result = await deletion
      if (signal.aborted) return 'cancelled'
      if (result.status === 409) return 'canvas.web.deleteConflict'
      if (!result.ok) throw new Error('Delete failed')
      for (const [key, session] of bindings) {
        if (session === target) pointers.write(key)
      }
      if (pointers.read(recent) === entry.id) pointers.write(recent)
      pointers.write(`view:${entry.id}`)
      if (target) drop(target)
      if (target && from === target && !active.value) create(snapshot?.() ?? null)
      notifyTeachingTasksChanged()
      return 'removed'
    } catch {
      return signal.aborted ? 'cancelled' : 'canvas.web.loadFailed'
    } finally {
      if (!signal.aborted) deletions.delete(entry.id)
      if (from) from.busy.value = ''
    }
  }

  function flushAll() {
    for (const session of entries) {
      if (session.dirty.value && !session.busy.value) void session.flushDraft()
    }
  }
  function onHidden() {
    if (document.visibilityState === 'hidden') flushAll()
  }
  function onUnload(event: BeforeUnloadEvent) {
    if (![...entries].some(protectedSession)) return
    event.preventDefault()
    event.returnValue = true
  }
  window.addEventListener('online', flushAll)
  window.addEventListener('pagehide', flushAll)
  window.addEventListener('beforeunload', onUnload)
  document.addEventListener('visibilitychange', onHidden)
  onScopeDispose(() => {
    clear()
    window.removeEventListener('online', flushAll)
    window.removeEventListener('pagehide', flushAll)
    window.removeEventListener('beforeunload', onUnload)
    document.removeEventListener('visibilitychange', onHidden)
  })
  function requestOpen(id: string) {
    pendingOpen.value = id
  }

  return {
    owner,
    active,
    historyQuery,
    historyScroll,
    pendingOpen,
    enter,
    adopt,
    start,
    open,
    remove,
    removeConfirmed,
    requestOpen,
  }
})

import { type Ref, onScopeDispose, ref, shallowRef, watch } from 'vue'

import { authFetch } from '@/utils/api'

import { type TaskEntry, type WorkspaceState, compactState, restoreState } from './workspaceState'

export const tasksUrl = '/api/teaching-workspace/tasks'
export const TEACHING_TASKS_CHANGED = 'mg:teaching-tasks-changed'
const maxBytes = 5 * 1024 * 1024
const autosaveMs = 1200
const retryDelays = [500, 2000]

export interface SavedTask extends TaskEntry {
  state: WorkspaceState
}

export function notifyTeachingTasksChanged(): void {
  window.dispatchEvent(new Event(TEACHING_TASKS_CHANGED))
}

export async function readTask(id: string, signal: AbortSignal): Promise<SavedTask | null> {
  const response = await authFetch(`${tasksUrl}/${encodeURIComponent(id)}`, { signal })
  signal.throwIfAborted()
  if (response.status === 404) return null
  if (!response.ok) throw new Error('Task unavailable')
  const result: SavedTask = await response.json()
  signal.throwIfAborted()
  if (result.id !== id || !Number.isSafeInteger(result.version) || result.version < 1)
    throw new Error('Invalid task')
  restoreState(result.state)
  return result
}

function delay(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    const finish = () => {
      clearTimeout(timer)
      signal.removeEventListener('abort', finish)
      resolve()
    }
    const timer = setTimeout(finish, ms)
    signal.addEventListener('abort', finish, { once: true })
  })
}

/** A single writer per live task. A retry must carry the same ID, bytes and base version. */
export function createWorkspacePersistence(
  state: Ref<WorkspaceState>,
  title: Ref<string>,
  hasInput: Ref<boolean>,
  initial: TaskEntry | null,
  signal: AbortSignal
) {
  const current = shallowRef(initial)
  const dirty = ref(false)
  const saving = ref(false)
  const problem = ref<'' | 'conflict' | 'tooLarge' | 'saveProblem'>('')
  let id = initial?.id ?? crypto.randomUUID()
  const taskId = ref(id)
  let edit = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  let writing: Promise<boolean> | undefined
  let uncertain: { body: string; edit: number; version: number } | undefined
  let replacing = false

  // Watch mutable fields, not the diagram, generated slide trees or imported style documents.
  watch(
    () => {
      const s = state.value
      return {
        source: s.source,
        topic: s.topic,
        prompt: s.prompt,
        active: s.active,
        revisions: s.revisions.length,
        publication: s.revisions[s.active]?.publication,
        resources: s.resources.length,
        generation: s.pendingGeneration,
        selection: JSON.stringify(s.selection),
      }
    },
    (next, previous) => {
      if (replacing || signal.aborted) return
      edit++
      clearTimeout(timer)
      dirty.value = !!(
        current.value ||
        hasInput.value ||
        writing ||
        uncertain ||
        next.revisions ||
        state.value.selection.skills.length ||
        state.value.resources.length
      )
      // The generation lifecycle explicitly saves both boundaries, including cancellation.
      if (next.generation !== previous.generation) return
      if (problem.value === 'tooLarge') problem.value = ''
      if (dirty.value && !state.value.pendingGeneration && problem.value !== 'conflict') {
        timer = setTimeout(() => void flush(), autosaveMs)
      }
    },
    { flush: 'sync' }
  )
  onScopeDispose(() => {
    clearTimeout(timer)
    uncertain = undefined
  })

  function snapshot(currentOnly = false, version = current.value?.version ?? 0) {
    const body = JSON.stringify({
      title: title.value,
      version,
      state: compactState(state.value, currentOnly),
    })
    return { body, edit, version }
  }

  async function write(copy?: { id: string; currentOnly: boolean }) {
    const target = copy?.id ?? id
    const request = copy ? snapshot(copy.currentOnly, 0) : (uncertain ?? snapshot())
    if (new TextEncoder().encode(request.body).byteLength > maxBytes) {
      problem.value = 'tooLarge'
      return false
    }
    for (let attempt = 0; !signal.aborted; attempt++) {
      try {
        const response = await authFetch(`${tasksUrl}/${encodeURIComponent(target)}`, {
          method: 'PUT',
          body: request.body,
          signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
        })
        if (signal.aborted) return false
        if (response.ok) {
          const saved: TaskEntry = await response.json()
          if (signal.aborted) return false
          if (saved.id !== target || saved.version !== request.version + 1)
            throw new Error('Invalid write receipt')
          // Don't swap the live draft or discard revisions until the fork is committed.
          if (copy) {
            id = target
            taskId.value = target
            replacing = true
            try {
              state.value = compactState(state.value, copy.currentOnly)
            } finally {
              replacing = false
            }
          }
          uncertain = undefined
          current.value = saved
          dirty.value = request.edit !== edit
          problem.value = ''
          notifyTeachingTasksChanged()
          return true
        }
        if (response.status < 500 && response.status !== 408) {
          if (!copy) uncertain = undefined
          problem.value =
            response.status === 409
              ? 'conflict'
              : response.status === 413
                ? 'tooLarge'
                : 'saveProblem'
          return false
        }
      } catch {
        if (signal.aborted) return false
      }
      if (!copy) uncertain = request
      if (attempt >= retryDelays.length) {
        problem.value = 'saveProblem'
        return false
      }
      await delay(retryDelays[attempt], signal)
    }
    return false
  }

  async function drain(copy?: { id: string; currentOnly: boolean }) {
    const previous = problem.value
    try {
      if (!(await write(copy))) return false
      while (dirty.value && !signal.aborted) {
        if (!(await write())) return false
      }
      return !signal.aborted
    } catch {
      problem.value = 'saveProblem'
      return false
    } finally {
      if (copy && id !== copy.id && previous) problem.value = previous
      writing = undefined
      saving.value = false
    }
  }

  function flush(force = false): Promise<boolean> {
    clearTimeout(timer)
    if (writing) return writing
    if (signal.aborted || problem.value === 'conflict') return Promise.resolve(false)
    if (!dirty.value && !force) return Promise.resolve(true)
    dirty.value = true
    saving.value = true
    writing = drain()
    return writing
  }

  /** Fork only on explicit request. Keep the original and all unsaved data if the new PUT fails. */
  function saveCopy(currentOnly: boolean): Promise<boolean> {
    if (writing || signal.aborted) return Promise.resolve(false)
    clearTimeout(timer)
    dirty.value = true
    saving.value = true
    writing = drain({ id: crypto.randomUUID(), currentOnly })
    return writing
  }

  return { current, dirty, saving, problem, flush, saveCopy, taskId }
}

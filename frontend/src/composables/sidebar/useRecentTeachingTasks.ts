/**
 * AI工作坊 tasks shown in 最近记录.
 * The list is the account task index; opening a row resumes that task.
 */
import { type Ref, onScopeDispose, ref, watch } from 'vue'

import { TEACHING_TASKS_CHANGED, tasksUrl } from '@/interactivePages/workspacePersistence'
import type { TaskEntry } from '@/interactivePages/workspaceState'
import { authFetch } from '@/utils/api'

const TASK_LIMIT = 50

export function useRecentTeachingTasks(owner: Ref<string>) {
  const tasks = ref<TaskEntry[]>([])
  const loading = ref(false)
  let request: AbortController | undefined

  async function load(): Promise<void> {
    request?.abort()
    if (!owner.value) {
      loading.value = false
      return
    }
    request = new AbortController()
    const { signal } = request
    loading.value = true
    try {
      const response = await authFetch(`${tasksUrl}?limit=${TASK_LIMIT}`, { signal })
      if (signal.aborted || !response.ok) return
      const page: { items?: TaskEntry[] } = await response.json()
      if (!signal.aborted && Array.isArray(page.items)) tasks.value = page.items
    } catch {
      // Keep the last successful list if this refresh fails.
    } finally {
      if (!signal.aborted) {
        request = undefined
        loading.value = false
      }
    }
  }

  watch(
    owner,
    () => {
      tasks.value = []
      void load()
    },
    { immediate: true, flush: 'sync' }
  )
  window.addEventListener(TEACHING_TASKS_CHANGED, load)
  onScopeDispose(() => {
    request?.abort()
    window.removeEventListener(TEACHING_TASKS_CHANGED, load)
  })

  return { tasks, loading, load }
}

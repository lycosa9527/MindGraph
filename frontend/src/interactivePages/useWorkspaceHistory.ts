import { computed, nextTick, onScopeDispose, ref, shallowRef, watch } from 'vue'

import { storeToRefs } from 'pinia'

import { useLanguage } from '@/composables/core/useLanguage'
import { intlLocaleForUiCode } from '@/i18n/locales'
import { authFetch } from '@/utils/api'

import { tasksUrl } from './workspacePersistence'
import { type WorkspaceSession, useTeachingWorkspaceStore } from './workspaceSessions'
import type { TaskEntry } from './workspaceState'

const limit = 30

export function useWorkspaceHistory(session: WorkspaceSession) {
  const store = useTeachingWorkspaceStore()
  const { historyQuery: search, historyScroll } = storeToRefs(store)
  const { currentLanguage } = useLanguage()
  const rail = ref(false)
  const historyTrigger = ref<HTMLButtonElement>()
  const historySearch = ref<HTMLInputElement>()
  const historyList = ref<HTMLElement>()
  const loadingList = ref(false)
  const listFailed = ref(false)
  const tasks = shallowRef<TaskEntry[]>([])
  const query = ref('')
  const nextOffset = ref<number>()
  const more = computed(() => query.value === search.value.trim() && nextOffset.value != null)
  const filtered = computed(() => {
    if (query.value === search.value.trim()) return tasks.value
    const term = search.value.trim().toLocaleLowerCase()
    return tasks.value.filter((item) => item.title.toLocaleLowerCase().includes(term))
  })
  const timeFormat = computed(
    () =>
      new Intl.DateTimeFormat(intlLocaleForUiCode(currentLanguage.value), {
        dateStyle: 'medium',
        timeStyle: 'short',
      })
  )
  function timestamp(value: string) {
    const date = Date.parse(value)
    return Number.isFinite(date) ? timeFormat.value.format(date) : ''
  }

  let request: AbortController | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  function cancel() {
    clearTimeout(timer)
    timer = undefined
    request?.abort()
    request = undefined
    loadingList.value = false
  }
  onScopeDispose(cancel)

  async function refreshHistory(append = false) {
    if (append && !more.value) return
    cancel()
    const controller = new AbortController()
    request = controller
    const { signal } = controller
    const offset = append ? (nextOffset.value ?? 0) : 0
    const term = search.value.trim()
    const params = new URLSearchParams({
      q: term,
      offset: String(offset),
      limit: String(limit),
    })
    loadingList.value = true
    listFailed.value = false
    try {
      if (!append) await session.flushDraft()
      if (signal.aborted) return
      const response = await authFetch(`${tasksUrl}?${params}`, { signal })
      if (signal.aborted) return
      if (!response.ok) throw new Error('Task list unavailable')
      const page: { items: TaskEntry[]; total: number } = await response.json()
      if (signal.aborted) return
      const rows = append ? [...tasks.value, ...page.items] : page.items
      tasks.value = [...new Map(rows.map((row) => [row.id, row])).values()]
      query.value = term
      // New saves can move a task between pages. Count server rows, not distinct IDs.
      const end = offset + page.items.length
      nextOffset.value = page.items.length && end < page.total ? end : undefined
    } catch {
      if (!signal.aborted) listFailed.value = true
    } finally {
      if (!signal.aborted) {
        loadingList.value = false
        await nextTick()
        if (!signal.aborted && historyList.value && !append)
          historyList.value.scrollTop = historyScroll.value
        if (request === controller) request = undefined
      }
    }
  }

  function toggleHistory() {
    rail.value = !rail.value
    if (rail.value) void refreshHistory()
    else cancel()
    void nextTick(() => (rail.value ? historySearch.value : historyTrigger.value)?.focus())
  }

  watch(search, () => {
    historyScroll.value = 0
    if (!rail.value) return
    cancel()
    timer = setTimeout(() => void refreshHistory(), 220)
  })
  watch(session.current, () => {
    if (rail.value) void refreshHistory()
  })

  return {
    rail,
    search,
    historyTrigger,
    historySearch,
    historyList,
    historyScroll,
    loadingList,
    listFailed,
    more,
    filtered,
    timestamp,
    refreshHistory,
    toggleHistory,
  }
}

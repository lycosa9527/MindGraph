import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'

import { getEvents, getRuns, streamRun } from './api'
import { type NodeId, type Run, type RunEvent, isNode, mergeEvents, phase, traceAt } from './model'

export function useRuns() {
  const runs = ref<Run[]>([])
  const runId = ref('')
  const selected = ref<NodeId>('coordinator')
  const events = ref<RunEvent[]>([])
  const loading = ref(false)
  const listError = ref(false)
  const traceState = ref<'loading' | 'live' | 'ready' | 'error'>('ready')
  const active = computed(() => runs.value.find((item) => item.id === runId.value))
  const retry = ref(0)
  let listing: AbortController | undefined

  // A null cursor follows the tail; a scrubbed cursor stays put during live updates.
  const cursor = ref<number | null>(null)
  const position = computed(() => cursor.value ?? events.value.length)
  const current = computed(() => events.value[position.value - 1])
  const trace = computed(() => traceAt(events.value, position.value))
  const playing = ref(false)
  let timer: ReturnType<typeof setInterval> | undefined

  function pause() {
    clearInterval(timer)
    playing.value = false
  }

  function seek(index: number) {
    cursor.value = index >= events.value.length ? null : Math.max(0, index)
    const node = current.value?.node
    if (node && isNode(node)) selected.value = node
    if (cursor.value === null) pause()
  }

  function togglePlayback() {
    if (playing.value) return pause()
    if (!events.value.length) return
    if (position.value === events.value.length) seek(0)
    playing.value = true
    timer = setInterval(() => seek(position.value + 1), 900)
  }

  async function refresh() {
    listing?.abort()
    listing = new AbortController()
    const { signal } = listing
    loading.value = true
    listError.value = false
    try {
      const rows = await getRuns(signal)
      if (signal.aborted) return
      runs.value = rows
      if (!active.value) runId.value = rows[0]?.id ?? ''
    } catch {
      if (!signal.aborted) listError.value = true
    } finally {
      if (!signal.aborted) loading.value = false
    }
  }

  watch([runId, retry], async ([id], _, onCleanup) => {
    const controller = new AbortController()
    const { signal } = controller
    onCleanup(() => controller.abort())
    pause()
    cursor.value = null
    events.value = []
    traceState.value = id ? 'loading' : 'ready'
    if (!id) return
    const status = phase(active.value?.status ?? '')
    try {
      const history = await getEvents(id, signal)
      if (signal.aborted) return
      events.value = mergeEvents([], history)
      if (status === 'running' || status === 'unknown') {
        traceState.value = 'live'
        await streamRun(id, signal, (event) => {
          events.value = mergeEvents(events.value, [event])
        })
        if (signal.aborted) return
        await refresh()
        if (signal.aborted) return
        if (phase(active.value?.status ?? '') === 'running') {
          traceState.value = 'error'
          return
        }
      }
      traceState.value = 'ready'
    } catch {
      if (!signal.aborted) traceState.value = 'error'
    }
  })

  let discovery: ReturnType<typeof setInterval> | undefined
  onMounted(() => {
    void refresh()
    discovery = setInterval(() => {
      if (!document.hidden && !loading.value && !playing.value) void refresh()
    }, 5000)
  })
  onScopeDispose(() => {
    clearInterval(discovery)
    listing?.abort()
    pause()
  })

  return {
    runs,
    runId,
    selected,
    active,
    loading,
    listError,
    refresh,
    traceState,
    trace,
    events,
    current,
    position,
    playing,
    seek,
    pause,
    togglePlayback,
    reconnect: () => retry.value++,
  }
}

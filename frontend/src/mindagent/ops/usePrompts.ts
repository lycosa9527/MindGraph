import { type Ref, computed, onMounted, onScopeDispose, ref, watch } from 'vue'

import { ReleaseConflict, getReleases, publish, testPrompt } from './api'
import { type Comparison, type NodeId, type PromptNode, type Release, hasPrompt } from './model'

export function usePrompts(node: Ref<NodeId>) {
  const releases = ref<Release[]>([])
  const active = computed<Release | undefined>(() => releases.value[0])
  const loading = ref(false)
  const loadError = ref(false)
  const drafts = ref<Partial<Record<PromptNode, string>>>({})
  const original = computed(() => active.value?.templates[node.value] ?? '')
  const template = computed({
    get() {
      return hasPrompt(node.value) ? (drafts.value[node.value] ?? original.value) : ''
    },
    set(value: string) {
      if (hasPrompt(node.value)) drafts.value[node.value] = value
    },
  })
  const dirty = computed(() => template.value !== original.value)
  const sample = ref('')
  const focus = ref('general')
  const reason = ref('')
  const restoring = ref<Release>()
  const result = ref<Comparison>()
  const testing = ref(false)
  const publishing = ref(false)
  const published = ref<number>()
  const error = ref('')
  const conflict = ref(false)
  const lifetime = new AbortController()
  let test: AbortController | undefined
  const validPrompt = computed(
    () => !!active.value && hasPrompt(node.value) && !!template.value.trim()
  )
  const busy = computed(() => testing.value || publishing.value || loading.value || conflict.value)
  const canTest = computed(
    () => !busy.value && validPrompt.value && !!sample.value.trim() && sample.value.length <= 2000
  )
  const canPublish = computed(
    () =>
      !busy.value &&
      !!reason.value.trim() &&
      !!active.value &&
      (restoring.value
        ? restoring.value.version < active.value.version
        : dirty.value && validPrompt.value)
  )

  function resetTest() {
    test?.abort()
    testing.value = false
    result.value = undefined
  }

  watch(
    [node, sample, focus, template, active, restoring],
    () => {
      resetTest()
      error.value = ''
      published.value = undefined
    },
    { flush: 'sync' }
  )

  watch(node, () => {
    if (!restoring.value) reason.value = ''
  })

  function restore(release?: Release) {
    restoring.value = release
    reason.value = ''
  }

  async function load() {
    loading.value = true
    loadError.value = false
    try {
      releases.value = await getReleases(lifetime.signal)
      conflict.value = false
      drafts.value = {}
      restore()
    } catch {
      loadError.value = true
    } finally {
      loading.value = false
    }
  }

  async function compare() {
    if (!canTest.value || !hasPrompt(node.value)) return
    resetTest()
    test = new AbortController()
    const { signal } = test
    testing.value = true
    error.value = ''
    try {
      const data = await testPrompt(
        node.value,
        template.value,
        sample.value,
        signal,
        node.value === 'teaching' ? focus.value : undefined
      )
      if (!signal.aborted) result.value = data
    } catch (err) {
      if (!signal.aborted) error.value = err instanceof Error ? err.message : 'Error'
    } finally {
      if (!signal.aborted) testing.value = false
    }
  }

  async function save() {
    const current = active.value
    const key = node.value
    const target = restoring.value
    if (!canPublish.value || !current || (!target && !hasPrompt(key))) return
    const templates = target?.templates ?? { ...current.templates, [key]: template.value }
    publishing.value = true
    error.value = ''
    published.value = undefined
    try {
      const release = await publish(
        current.version,
        templates,
        reason.value.trim(),
        lifetime.signal
      )
      releases.value.unshift(release)
      if (target) drafts.value = {}
      else if (hasPrompt(key)) delete drafts.value[key]
      restore()
      published.value = release.version
    } catch (err) {
      if (err instanceof ReleaseConflict) conflict.value = true
      else error.value = err instanceof Error ? err.message : 'Error'
    } finally {
      publishing.value = false
    }
  }

  onMounted(load)
  onScopeDispose(() => {
    lifetime.abort()
    resetTest()
  })
  return {
    releases,
    active,
    loading,
    loadError,
    load,
    template,
    dirty,
    original,
    sample,
    focus,
    reason,
    restoring,
    restore,
    testing,
    result,
    compare,
    canTest,
    publishing,
    published,
    canPublish,
    save,
    error,
    conflict,
  }
}

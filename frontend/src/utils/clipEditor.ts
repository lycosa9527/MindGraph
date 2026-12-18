import { computed, ref, shallowRef } from 'vue'

import { type CutRange, keptParts } from '@/utils/clipAiCut'
import type { ClipSlice } from '@/utils/clipTeachingApi'
import { clipSequence, clockAt, sequenceLength } from '@/utils/clipTeachingTimeline'
import { safeRandomUUID } from '@/utils/safeRandomUUID'

interface Draft {
  title: string
  slices: ClipSlice[]
}

interface Snapshot {
  draft: Draft
  selectedId: string
  sourceMs: number
  cutId: string
}

export function validRange(start: number, end: number | null, duration: number): boolean {
  const maximum = duration || 2_147_483_647
  if (!Number.isSafeInteger(start) || start < 0 || start >= maximum) return false
  return end === null || (Number.isSafeInteger(end) && end > start && end <= maximum)
}

export function editorClock(ms: number): string {
  const seconds = Math.floor(ms / 1000)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}.${String(ms % 1000).padStart(3, '0')}`
}

/** Immutable edits keep redo deterministic, including IDs generated during a split or paste. */
export function useClipEditor(makeId: () => string = safeRandomUUID) {
  const saved = shallowRef<Draft>({ title: '', slices: [] })
  const draft = shallowRef(saved.value)
  const duration = ref(0)
  const sourceMs = ref(0)
  const selectedId = ref('')
  const clipboard = shallowRef<ClipSlice>()
  const past = shallowRef<Snapshot[]>([])
  const future = shallowRef<Snapshot[]>([])
  let cutId = ''
  let grouping = ''

  const slices = computed(() => draft.value.slices)
  const index = computed(() => slices.value.findIndex((slice) => slice.id === selectedId.value))
  const selected = computed<ClipSlice | undefined>(() => slices.value[index.value])
  const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(saved.value))
  const valid = computed(() =>
    Boolean(
      draft.value.title.trim() &&
      slices.value.length <= 500 &&
      slices.value.every(
        (slice) => slice.title.trim() && validRange(slice.start_ms, slice.end_ms, duration.value)
      )
    )
  )
  const canSplit = computed(() => {
    const slice = selected.value
    return Boolean(
      slice &&
      sourceMs.value > slice.start_ms &&
      sourceMs.value < (slice.end_ms ?? (duration.value || Infinity))
    )
  })

  function select(slice?: ClipSlice, ms = slice?.start_ms ?? 0): void {
    selectedId.value = slice?.id ?? ''
    sourceMs.value = ms
  }

  function reset(
    title: string,
    next: ClipSlice[],
    durationMs: number,
    retainPosition = false
  ): void {
    const previous = retainPosition && next.find((slice) => slice.id === selectedId.value)
    saved.value = { title, slices: next }
    draft.value = saved.value
    duration.value = durationMs
    past.value = []
    future.value = []
    grouping = ''
    cutId = ''
    clipboard.value = undefined
    if (!previous) select(next[0])
  }

  function snapshot(): Snapshot {
    return { draft: draft.value, selectedId: selectedId.value, sourceMs: sourceMs.value, cutId }
  }

  function travel(direction: 'undo' | 'redo'): void {
    const from = direction === 'undo' ? past : future
    const to = direction === 'undo' ? future : past
    const target = from.value[from.value.length - 1]
    if (!target) return
    to.value = [...to.value, snapshot()]
    from.value = from.value.slice(0, -1)
    draft.value = target.draft
    selectedId.value = target.selectedId
    sourceMs.value = target.sourceMs
    cutId = target.cutId
    grouping = ''
  }

  function finishGroup(): void {
    grouping = ''
  }

  function edit(changes: Partial<Draft>, group = ''): void {
    if (!group || grouping !== group) past.value = [...past.value.slice(-99), snapshot()]
    grouping = group
    future.value = []
    draft.value = { ...draft.value, ...changes }
  }

  const title = computed({
    get: () => draft.value.title,
    set: (value: string) => edit({ title: value }, 'lesson'),
  })

  function rename(titleText: string): void {
    const slice = selected.value
    if (!slice || slice.title === titleText) return
    const next = [...slices.value]
    next[index.value] = { ...slice, title: titleText }
    edit({ slices: next }, `name:${slice.id}`)
  }

  function trim(start: number, end: number | null, group = ''): boolean {
    const slice = selected.value
    if (!slice || !validRange(start, end, duration.value)) return false
    if (start !== slice.start_ms || end !== slice.end_ms) {
      const next = [...slices.value]
      next[index.value] = { ...slice, start_ms: start, end_ms: end }
      edit({ slices: next }, group)
    }
    return true
  }

  function fresh(slice: Omit<ClipSlice, 'id'>): ClipSlice {
    return { id: makeId(), title: slice.title, start_ms: slice.start_ms, end_ms: slice.end_ms }
  }

  function insert(slice: ClipSlice, at: number): void {
    const next = [...slices.value]
    next.splice(at, 0, slice)
    edit({ slices: next })
    select(slice)
  }

  function append(name: string): void {
    insert(fresh({ title: name, start_ms: 0, end_ms: null }), slices.value.length)
  }

  function duplicate(): void {
    if (selected.value) insert(fresh(selected.value), index.value + 1)
  }

  function move(from: number, to: number): void {
    const next = [...slices.value]
    if (!next[from] || !next[to] || from === to) return
    const [moving] = next.splice(from, 1)
    next.splice(to, 0, moving)
    edit({ slices: next })
    select(moving, selected.value?.id === moving.id ? sourceMs.value : moving.start_ms)
  }

  function remove(cut = false): void {
    const slice = selected.value
    if (!slice) return
    const next = [...slices.value]
    const at = index.value
    next.splice(at, 1)
    edit({ slices: next })
    if (cut) {
      clipboard.value = slice
      cutId = slice.id
    }
    select(next[at] ?? next[at - 1])
  }

  function copy(): void {
    if (!selected.value) return
    // An undo that restores cutId must never turn a copy back into a move.
    clipboard.value = { ...selected.value, id: '' }
    cutId = ''
  }

  function splitChild(slice: ClipSlice): ClipSlice {
    const right = fresh(slice)
    const ancestor = slice.split_from ?? slice.id
    if (saved.value.slices.some((savedSlice) => savedSlice.id === ancestor)) {
      right.split_from = ancestor
    }
    return right
  }

  function removeGaps(cuts: CutRange[]): boolean {
    const spans = clipSequence(slices.value, duration.value)
    const total = sequenceLength(spans)
    if (
      !cuts.length ||
      cuts.some(
        ({ start, end }, i) =>
          !Number.isSafeInteger(start) ||
          !Number.isSafeInteger(end) ||
          start < (cuts[i - 1]?.end ?? 0) ||
          end <= start ||
          end > total
      )
    )
      return false
    const parts = keptParts(slices.value, spans, cuts)
    if (!parts.length || parts.length > 500) return false
    const next = parts.map((part, i) => (part.id === parts[i - 1]?.id ? splitChild(part) : part))
    const adjusted = clipSequence(next, duration.value)
    const at = clockAt(adjusted, Math.min(cuts[0].start, sequenceLength(adjusted) - 1))
    if (!at) return false
    edit({ slices: next })
    select(
      next.find((item) => item.id === at.sliceId),
      at.sourceMs
    )
    return true
  }

  function split(middle?: ClipSlice): void {
    const slice = selected.value
    if (!slice || !canSplit.value) return
    const left = { ...slice, end_ms: sourceMs.value }
    const right = { ...splitChild(slice), start_ms: sourceMs.value }
    const next = [...slices.value]
    next.splice(index.value, 1, left, ...(middle ? [middle] : []), right)
    edit({ slices: next })
    select(middle ?? right)
  }

  function paste(): void {
    const item = clipboard.value
    if (!item) return
    const moving = cutId && item.id === cutId && !slices.value.some((slice) => slice.id === cutId)
    const pasted = moving ? item : fresh(item)
    if (canSplit.value) split(pasted)
    else if (!selected.value) insert(pasted, 0)
    else insert(pasted, index.value + Number(sourceMs.value > selected.value.start_ms))
    cutId = ''
  }

  return {
    title,
    slices,
    sourceMs,
    duration,
    selected,
    index,
    dirty,
    valid,
    canSplit,
    canUndo: computed(() => past.value.length > 0),
    canRedo: computed(() => future.value.length > 0),
    canPaste: computed(() => Boolean(clipboard.value)),
    reset,
    select,
    travel,
    finishGroup,
    rename,
    trim,
    append,
    duplicate,
    move,
    remove,
    removeGaps,
    copy,
    split,
    paste,
  }
}

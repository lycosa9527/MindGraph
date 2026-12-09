import { computed, ref } from 'vue'

import { defineStore } from 'pinia'

import {
  isTrainingMediaStep,
  shouldAwakeOnSelect,
} from '@/composables/training/trainingBuilderHibernate'
import {
  addOverlay,
  applyBlankSlide,
  applyPageKey,
  blankPageStep,
  ensureOverlayId,
  insertStepsAt,
  moveStepTo,
  movedIndex,
  reindexTrainingSteps,
  selectedIndexAfterRemove,
} from '@/composables/training/trainingBuilderSteps'
import { advancePlayCursor, canAdvancePlayCursor } from '@/composables/training/trainingPlayCursor'
import { applySlideLayout } from '@/composables/training/trainingSlideLayout'
import { trainingStepThumbKey } from '@/composables/training/trainingStageThumb'
import type { TrainingPageKey } from '@/config/trainingPages'
import type { TrainingCourse, TrainingCourseStep, TrainingStepOverlay } from '@/types/training'

export const useTrainingBuilderStore = defineStore('trainingBuilder', () => {
  const courseId = ref('')
  const title = ref('')
  const description = ref('')
  const menuLabel = ref('')
  const steps = ref<TrainingCourseStep[]>([])
  const selected = ref(0)
  const busy = ref(false)
  const infoOpen = ref(false)
  const previewing = ref(false)
  const previewFree = ref(false)
  const thumbs = ref<(string | null)[]>([])
  const thumbKeys = ref<string[]>([])
  const awake = ref(true)
  const isSystem = ref(false)

  const current = computed(() => steps.value[selected.value] || null)
  const stageThumb = computed(
    () => thumbs.value[selected.value] || current.value?.asset_url || null
  )
  const hibernated = computed(() => !awake.value && Boolean(stageThumb.value))
  const previewCanPrev = computed(() => canAdvancePlayCursor(steps.value, selected.value, -1))
  const previewCanNext = computed(() => canAdvancePlayCursor(steps.value, selected.value, 1))

  function setCourseId(id: string): void {
    courseId.value = id
  }

  function setTitle(value: string): void {
    title.value = value
  }

  function setDescription(value: string): void {
    description.value = value
  }

  function setMenuLabel(value: string): void {
    menuLabel.value = value
  }

  function setBusy(value: boolean): void {
    busy.value = value
  }

  function setInfoOpen(value: boolean): void {
    infoOpen.value = value
  }

  function setPreviewing(value: boolean): void {
    previewing.value = value
    if (!value) previewFree.value = false
  }

  function togglePreview(): void {
    setPreviewing(!previewing.value)
  }

  function setPreviewFree(value: boolean): void {
    previewFree.value = value
  }

  function setSelected(index: number): void {
    selected.value = index
  }

  function wake(): void {
    awake.value = true
  }

  function applySelectAwake(step: TrainingCourseStep | null | undefined): void {
    awake.value = shouldAwakeOnSelect(step)
  }

  function writeThumb(index: number, url: string | null, pageKey: string): void {
    if (index < 0 || !url) return
    const next = thumbs.value.slice()
    const keys = thumbKeys.value.slice()
    while (next.length <= index) next.push(null)
    while (keys.length <= index) keys.push('')
    next[index] = url
    keys[index] = pageKey
    thumbs.value = next
    thumbKeys.value = keys
  }

  function savedThumb(step: TrainingCourseStep): string | null {
    if (step.thumb_url) return step.thumb_url
    return isTrainingMediaStep(step) ? step.asset_url || null : null
  }

  function hydrateFromSteps(rows: TrainingCourseStep[]): void {
    thumbs.value = rows.map(savedThumb)
    thumbKeys.value = rows.map((step, index) =>
      thumbs.value[index] ? trainingStepThumbKey(step) : ''
    )
    awake.value = shouldAwakeOnSelect(rows[selected.value] || null)
  }

  function removeThumb(index: number): void {
    const next = thumbs.value.slice()
    const keys = thumbKeys.value.slice()
    next.splice(index, 1)
    keys.splice(index, 1)
    thumbs.value = next
    thumbKeys.value = keys
  }

  function insertThumbs(index: number, urls: (string | null)[]): void {
    if (!urls.length) return
    const next = thumbs.value.slice()
    const keys = thumbKeys.value.slice()
    const at = Math.max(0, index)
    while (next.length < at) next.push(null)
    while (keys.length < at) keys.push('')
    next.splice(at, 0, ...urls)
    keys.splice(at, 0, ...urls.map(() => ''))
    thumbs.value = next
    thumbKeys.value = keys
  }

  function applyCourse(course: TrainingCourse, keepThumbs = false): void {
    isSystem.value = Boolean(course.is_system)
    title.value = course.title
    description.value = course.description
    menuLabel.value = course.menu_label || ''
    steps.value = (course.steps || []).map((step) => ({ ...step }))
    for (const step of steps.value)
      for (const overlay of step.overlays || []) ensureOverlayId(overlay)
    if (!keepThumbs) hydrateFromSteps(steps.value)
    if (!steps.value.length) {
      steps.value.push(newBlankPage(0))
      applySelectAwake(steps.value[0])
      selected.value = 0
    }
  }

  function newBlankPage(position: number): TrainingCourseStep {
    const step = blankPageStep(position)
    applySlideLayout(step, 'title')
    return step
  }

  function pushBlankPage(): TrainingCourseStep {
    const step = newBlankPage(steps.value.length)
    steps.value.push(step)
    return step
  }

  function removeStepAt(index: number): number {
    steps.value.splice(index, 1)
    reindexTrainingSteps(steps.value)
    removeThumb(index)
    if (!steps.value.length) {
      const step = pushBlankPage()
      applySelectAwake(step)
      selected.value = 0
      return 0
    }
    const next = selectedIndexAfterRemove(selected.value, index, steps.value.length)
    selected.value = next
    applySelectAwake(steps.value[next])
    return next
  }

  function insertCreatedSteps(at: number, created: TrainingCourseStep[]): number {
    const inserted = insertStepsAt(steps.value, at, created)
    insertThumbs(inserted, created.map(savedThumb))
    applySelectAwake(created[0])
    selected.value = inserted
    return inserted
  }

  function insertBlankAfterCurrent(): number {
    const at = steps.value.length ? selected.value + 1 : 0
    return insertCreatedSteps(at, [newBlankPage(at)])
  }

  function moveStep(from: number, to: number): boolean {
    if (!moveStepTo(steps.value, from, to)) return false
    const count = steps.value.length
    const next = thumbs.value.slice()
    const keys = thumbKeys.value.slice()
    while (next.length < count) next.push(null)
    while (keys.length < count) keys.push('')
    next.splice(to, 0, ...next.splice(from, 1))
    keys.splice(to, 0, ...keys.splice(from, 1))
    thumbs.value = next.slice(0, count)
    thumbKeys.value = keys.slice(0, count)
    selected.value = movedIndex(selected.value, from, to)
    return true
  }

  function applyCurrentPage(key: TrainingPageKey | 'blank'): void {
    const step = current.value
    if (!step) return
    if (key === 'blank') {
      applyBlankSlide(step)
      if (!step.layout) applySlideLayout(step, 'title')
      return
    }
    applyPageKey(step, key)
  }

  function addCurrentOverlay(
    kind: TrainingStepOverlay['kind'],
    extra: Partial<TrainingStepOverlay> = {}
  ): void {
    if (!current.value) return
    addOverlay(current.value, kind, extra)
  }

  function previewIndex(delta: number): number {
    return advancePlayCursor(steps.value, selected.value, delta)
  }

  function reset(): void {
    courseId.value = ''
    title.value = ''
    description.value = ''
    menuLabel.value = ''
    steps.value = []
    selected.value = 0
    busy.value = false
    infoOpen.value = false
    previewing.value = false
    previewFree.value = false
    thumbs.value = []
    thumbKeys.value = []
    awake.value = true
    isSystem.value = false
  }

  return {
    courseId,
    title,
    description,
    menuLabel,
    steps,
    selected,
    busy,
    infoOpen,
    previewing,
    previewFree,
    thumbs,
    thumbKeys,
    awake,
    isSystem,
    current,
    stageThumb,
    hibernated,
    previewCanPrev,
    previewCanNext,
    setCourseId,
    setTitle,
    setDescription,
    setMenuLabel,
    setBusy,
    setInfoOpen,
    setPreviewing,
    togglePreview,
    setPreviewFree,
    setSelected,
    wake,
    applySelectAwake,
    writeThumb,
    hydrateFromSteps,
    removeThumb,
    insertThumbs,
    applyCourse,
    removeStepAt,
    insertCreatedSteps,
    insertBlankAfterCurrent,
    moveStep,
    applyCurrentPage,
    addCurrentOverlay,
    previewIndex,
    reset,
  }
})

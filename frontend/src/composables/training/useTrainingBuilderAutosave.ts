import { type ComputedRef, type Ref, computed, onUnmounted, ref, watch } from 'vue'

import { useLanguage, useNotifications } from '@/composables'
import { builderDiagramSession } from '@/composables/training/builderDiagramBridge'
import {
  mergeSavedStepMeta,
  trainingCourseFingerprint,
  trainingCourseWriteBody,
} from '@/composables/training/trainingBuilderSteps'
import { flushPublishedBuilderSpec } from '@/composables/training/trainingCanvasSpec'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourse } from '@/types/training'
import { parseApiInstant } from '@/utils/beijingClock'
import { TrainingApiError, saveTrainingCourse } from '@/utils/trainingApi'

/** ``conflict``: another tab saved this course first. Saving stops until a reload. */
export type TrainingBuilderSyncState = 'idle' | 'saving' | 'saved' | 'error' | 'conflict'

const AUTOSAVE_MS = 700
/** Diagram edits stay in the live session until they are copied onto the slide. */
const DIAGRAM_FLUSH_MS = 400

let flushDraft: (() => void) | null = null
let flushNow: (() => Promise<void>) | null = null

/** Save the open course now. The full-canvas checkbox uses this so a refresh keeps it. */
export function flushTrainingBuilderDraft(): void {
  flushDraft?.()
}

/** Save the open course and wait. The glasses preview reads slides from the saved draft. */
export function flushTrainingBuilderNow(): Promise<void> {
  if (!flushNow) return Promise.resolve()
  return flushNow()
}

export function useTrainingBuilderAutosave(options: {
  persistAllPending: () => Promise<void>
  onSaved?: (course: TrainingCourse) => void
}): {
  flush: () => Promise<void>
  persistBeforeLeave: () => void
  markClean: (course: Pick<TrainingCourse, 'updated_at' | 'draft_version'>) => void
  syncState: Ref<TrainingBuilderSyncState>
  lastSavedAt: Ref<Date | null>
  isDirty: ComputedRef<boolean>
} {
  const { t } = useLanguage()
  const notify = useNotifications()
  const builder = useTrainingBuilderStore()
  const syncState = ref<TrainingBuilderSyncState>('idle')
  const lastSaved = ref('')
  const lastSavedAt = ref<Date | null>(null)
  let savedTitle = ''
  let savedDescription = ''
  let draftVersion: number | undefined
  let timer = 0
  let diagramTimer = 0
  let generation = 0
  let inflight: Promise<void> | null = null

  function documentKey(): string {
    return trainingCourseFingerprint(builder.title, builder.description, builder.steps)
  }

  const isDirty = computed(() => Boolean(lastSaved.value) && documentKey() !== lastSaved.value)

  /** Title and description go only when they changed, so a save never rewrites the other language. */
  function writeBody(): Parameters<typeof saveTrainingCourse>[1] {
    const body: Parameters<typeof saveTrainingCourse>[1] = trainingCourseWriteBody(
      builder.title,
      builder.description,
      builder.steps
    )
    if (builder.title === savedTitle) delete body.title
    if (builder.description === savedDescription) delete body.description
    if (draftVersion !== undefined) body.draft_version = draftVersion
    return body
  }

  function markClean(course: Pick<TrainingCourse, 'updated_at' | 'draft_version'>): void {
    savedTitle = builder.title
    savedDescription = builder.description
    draftVersion = course.draft_version
    lastSaved.value = documentKey()
    lastSavedAt.value = parseApiInstant(course.updated_at) ?? new Date()
    syncState.value = lastSaved.value ? 'saved' : 'idle'
  }

  function hasUnsavedWork(): boolean {
    if (!builder.courseId || !lastSaved.value) return false
    flushPublishedBuilderSpec()
    return documentKey() !== lastSaved.value
  }

  async function persistNow(): Promise<void> {
    flushPublishedBuilderSpec()
    if (!builder.courseId || !builder.steps.length) return
    if (documentKey() === lastSaved.value) return
    const courseId = builder.courseId
    const token = (generation += 1)
    syncState.value = 'saving'
    try {
      await options.persistAllPending()
      if (token !== generation || builder.courseId !== courseId) return
      const sentKey = documentKey()
      const sentTitle = builder.title
      const sentDescription = builder.description
      const saved = await saveTrainingCourse(courseId, writeBody())
      if (token !== generation || builder.courseId !== courseId) return
      mergeSavedStepMeta(builder.steps, saved.steps)
      savedTitle = sentTitle
      savedDescription = sentDescription
      draftVersion = saved.draft_version
      lastSaved.value = sentKey
      lastSavedAt.value = parseApiInstant(saved.updated_at) ?? new Date()
      syncState.value = 'saved'
      options.onSaved?.(saved)
    } catch (error) {
      if (token !== generation) return
      syncState.value = isConflict(error) ? 'conflict' : 'error'
      throw error
    }
  }

  function isConflict(error: unknown): boolean {
    return error instanceof TrainingApiError && error.code === 'draft_conflict'
  }

  /** Last-chance save while the page goes away. The body is built before anything can reset it. */
  function persistBeforeLeave(): void {
    window.clearTimeout(timer)
    if (syncState.value === 'conflict') return
    if (!hasUnsavedWork() || !builder.steps.length) return
    generation += 1
    void saveTrainingCourse(builder.courseId, writeBody(), { keepalive: true }).catch(
      () => undefined
    )
  }

  async function flush(): Promise<void> {
    window.clearTimeout(timer)
    if (inflight) {
      await inflight.catch(() => undefined)
    }
    inflight = persistNow()
    try {
      await inflight
    } finally {
      inflight = null
    }
  }

  function reportSaveError(error: unknown): void {
    if (isConflict(error)) {
      notify.errorKey('training.builder.saveConflict')
      return
    }
    const detail = error instanceof Error ? error.message : ''
    notify.error(detail && detail !== 'save' ? detail : t('training.builder.saveFailed'))
  }

  function schedule(): void {
    if (!builder.courseId || syncState.value === 'conflict') return
    if (documentKey() === lastSaved.value) return
    window.clearTimeout(timer)
    timer = window.setTimeout(() => {
      void flush().catch(reportSaveError)
    }, AUTOSAVE_MS)
  }

  watch(
    () => [builder.title, builder.description, builder.steps] as const,
    () => {
      if (!lastSaved.value) return
      schedule()
    },
    { deep: true }
  )

  watch(
    () => {
      const session = builderDiagramSession.value
      return session ? `${session.historyIndex}:${session.history.length}` : ''
    },
    (next, previous) => {
      if (!next || !previous) return
      window.clearTimeout(diagramTimer)
      diagramTimer = window.setTimeout(flushPublishedBuilderSpec, DIAGRAM_FLUSH_MS)
    }
  )

  function onHidden(): void {
    if (document.visibilityState !== 'hidden') return
    if (hasUnsavedWork()) void flush().catch(() => undefined)
  }

  /** Only asks. ``pagehide`` saves once the page really goes, so a cancelled leave sends nothing. */
  function onBeforeUnload(event: BeforeUnloadEvent): void {
    if (!hasUnsavedWork() && syncState.value !== 'saving') return
    event.preventDefault()
  }

  const flushDraftNow = (): void => {
    void flush().catch(reportSaveError)
  }
  flushDraft = flushDraftNow
  flushNow = flush

  document.addEventListener('visibilitychange', onHidden)
  window.addEventListener('pagehide', persistBeforeLeave)
  window.addEventListener('beforeunload', onBeforeUnload)
  onUnmounted(() => {
    if (flushDraft === flushDraftNow) flushDraft = null
    if (flushNow === flush) flushNow = null
    document.removeEventListener('visibilitychange', onHidden)
    window.removeEventListener('pagehide', persistBeforeLeave)
    window.removeEventListener('beforeunload', onBeforeUnload)
    window.clearTimeout(diagramTimer)
    persistBeforeLeave()
  })

  return {
    flush,
    persistBeforeLeave,
    markClean,
    syncState,
    lastSavedAt,
    isDirty,
  }
}

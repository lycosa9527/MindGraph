import { nextTick, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'

import { useLanguage, useNotifications } from '@/composables'
import { refreshUserDropdownMenu } from '@/composables/sidebar/useUserDropdownMenu'
import { applyTrainingUiTarget } from '@/composables/training/applyTrainingUiTarget'
import {
  clearBuilderDiagramBinding,
  isBoundToStep,
  noteBuilderStepMoved,
  noteBuilderStepRemoved,
  noteBuilderStepsInserted,
  syncBoundBuilderStep,
} from '@/composables/training/builderDiagramBridge'
import { cloneTrainingStep, uploadedSlideSteps } from '@/composables/training/trainingBuilderSteps'
import { flushPublishedBuilderSpec } from '@/composables/training/trainingCanvasSpec'
import { requestTrainingModalsClose } from '@/composables/training/trainingCommands'
import {
  applyTrainingUiLock,
  armTrainingUiLock,
  captureOpenTrainingUiLock,
  releaseTrainingUiLock,
  takeArmedTrainingUiLock,
} from '@/composables/training/trainingUiLock'
import { uploadTrainingFile } from '@/composables/training/uploadTrainingFile'
import { useTrainingAuthoringBind } from '@/composables/training/useTrainingAuthoringBind'
import { useTrainingBuilderAutosave } from '@/composables/training/useTrainingBuilderAutosave'
import { useTrainingBuilderHistory } from '@/composables/training/useTrainingBuilderHistory'
import { useTrainingBuilderSaveStatus } from '@/composables/training/useTrainingBuilderSaveStatus'
import { useTrainingBuilderThumbs } from '@/composables/training/useTrainingBuilderThumbs'
import { imageMarkSize, readPictureSize } from '@/config/trainingImageMark'
import { TRAINING_TEXT_STROKE_NONE } from '@/config/trainingTextBubbles'
import { TRAINING_MODALS } from '@/config/trainingUiTargets'
import { useTrainingStore } from '@/stores/training'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'
import { fetchTrainingCourse, saveTrainingCourseMenu } from '@/utils/trainingApi'

export type TrainingBuilderSessionApi = {
  selectStep: (index: number) => Promise<void>
  addSlide: () => Promise<void>
  removeStep: (index: number) => Promise<void>
  duplicateStep: (index: number) => Promise<void>
  removeSteps: (indices: number[]) => Promise<void>
  copySteps: (indices: number[]) => TrainingCourseStep[]
  insertStepCopies: (sources: TrainingCourseStep[], at: number) => Promise<void>
  moveStep: (from: number, to: number) => Promise<void>
  onUpload: (role: 'cover' | 'slide', file: File | undefined) => Promise<void>
  addImageSlides: (files: File[]) => Promise<void>
  onInsertPicture: (file: File | undefined) => Promise<void>
  save: () => Promise<void>
  onAddText: () => void
  previewMove: (delta: number) => Promise<void>
  onTopicsDrop: (pos: { x: number; y: number }) => void
  onLockArm: () => void
  onLock: (index: number) => void
  saveLabel: ReturnType<typeof useTrainingBuilderSaveStatus>['saveLabel']
  saveTone: ReturnType<typeof useTrainingBuilderSaveStatus>['saveTone']
}

export function useTrainingBuilderSession(): TrainingBuilderSessionApi {
  const { t } = useLanguage()
  const notify = useNotifications()
  const route = useRoute()
  const builder = useTrainingBuilderStore()
  const { rememberIfNeeded, persistAllPending } = useTrainingBuilderThumbs()
  const { flush, markClean, syncState, lastSavedAt, isDirty } = useTrainingBuilderAutosave({
    persistAllPending,
  })
  const { saveLabel, saveTone } = useTrainingBuilderSaveStatus(syncState, lastSavedAt, isDirty)

  useTrainingAuthoringBind()
  requestTrainingModalsClose()

  watch(
    () => ({
      awake: builder.awake,
      selected: builder.selected,
      modal: builder.current?.modal_key ?? null,
      focus: builder.current?.focus_key ?? null,
      lock: builder.current?.ui_lock ?? null,
    }),
    (next) => {
      if (!next.awake || !builder.courseId || !builder.current) return
      void nextTick().then(() =>
        applyTrainingUiTarget({
          modalKey: next.modal,
          focusKey: next.focus,
          uiLock: next.lock || next.modal,
          hostModals: false,
        })
      )
    }
  )

  async function selectStep(index: number): Promise<void> {
    if (index === builder.selected) return
    await rememberIfNeeded()
    flushPublishedBuilderSpec()
    builder.applySelectAwake(index, builder.steps[index])
    builder.setSelected(index)
  }

  const history = useTrainingBuilderHistory(selectStep)

  async function addSlide(): Promise<void> {
    await rememberIfNeeded()
    flushPublishedBuilderSpec()
    const at = builder.insertBlankAfterCurrent()
    noteBuilderStepsInserted(at, 1)
    syncBoundBuilderStep(builder.steps)
  }

  async function duplicateStep(index: number): Promise<void> {
    if (!builder.steps[index]) return
    await rememberIfNeeded()
    flushPublishedBuilderSpec()
    const at = builder.duplicateStepAt(index)
    noteBuilderStepsInserted(at, 1)
    syncBoundBuilderStep(builder.steps)
  }

  async function moveStep(from: number, to: number): Promise<void> {
    await rememberIfNeeded()
    flushPublishedBuilderSpec()
    if (!builder.moveStep(from, to)) return
    noteBuilderStepMoved(from, to)
    syncBoundBuilderStep(builder.steps)
  }

  async function removeStep(index: number): Promise<void> {
    const removed = builder.steps[index]
    if (builder.steps.length <= 1) {
      await rememberIfNeeded()
    }
    flushPublishedBuilderSpec()
    if (isBoundToStep(removed)) clearBuilderDiagramBinding()
    else noteBuilderStepRemoved(index)
    builder.removeStepAt(index)
    syncBoundBuilderStep(builder.steps)
  }

  async function removeSteps(indices: number[]): Promise<void> {
    const order = [...new Set(indices)].sort((a, b) => b - a)
    for (const index of order) {
      if (builder.steps[index]) await removeStep(index)
    }
  }

  /** Detached copies of slides, with the live diagram written back first. */
  function copySteps(indices: number[]): TrainingCourseStep[] {
    flushPublishedBuilderSpec()
    return [...new Set(indices)]
      .sort((a, b) => a - b)
      .flatMap((index) => (builder.steps[index] ? [cloneTrainingStep(builder.steps[index])] : []))
  }

  async function insertStepCopies(sources: TrainingCourseStep[], at: number): Promise<void> {
    if (!sources.length) return
    await rememberIfNeeded()
    flushPublishedBuilderSpec()
    const copies = sources.map((step) => cloneTrainingStep(step))
    const inserted = builder.insertCreatedSteps(Math.min(at, builder.steps.length), copies)
    noteBuilderStepsInserted(inserted, copies.length)
    syncBoundBuilderStep(builder.steps)
  }

  function uploadFailedMessage(error: unknown): string {
    const detail = error instanceof Error ? error.message : ''
    if (!detail || detail === 'init' || detail === 'complete' || detail === 'empty') {
      return t('training.builder.uploadFailed')
    }
    return detail
  }

  async function onUpload(role: 'cover' | 'slide', file: File | undefined): Promise<void> {
    if (!file) return
    if (role === 'slide') {
      await addImageSlides([file])
      return
    }
    builder.setBusy(true)
    try {
      await uploadTrainingFile(builder.courseId, role, file)
      notify.successKey('training.builder.coverUploaded')
    } catch (error) {
      notify.error(uploadFailedMessage(error))
    } finally {
      builder.setBusy(false)
    }
  }

  async function addImageSlides(files: File[]): Promise<void> {
    if (!files.length) return
    builder.setBusy(true)
    try {
      await rememberIfNeeded()
      flushPublishedBuilderSpec()
      const at = builder.selected + 1
      const uploaded = await Promise.all(
        files.map((file) => uploadTrainingFile(builder.courseId, 'slide', file))
      )
      builder.insertCreatedSteps(at, uploadedSlideSteps(at, uploaded))
      noteBuilderStepsInserted(at, uploaded.length)
      syncBoundBuilderStep(builder.steps)
    } catch (error) {
      notify.error(uploadFailedMessage(error))
    } finally {
      builder.setBusy(false)
    }
  }

  function menuSaveError(error: unknown): string {
    const detail = error instanceof Error ? error.message : ''
    if (detail === 'user_dropdown_label_too_long') return t('training.builder.menuLabelTooLong')
    if (detail === 'user_dropdown_limit') return t('training.builder.menuLabelLimit')
    return detail && detail !== 'menu' && detail !== 'save'
      ? detail
      : t('training.builder.saveFailed')
  }

  async function save(): Promise<void> {
    builder.setBusy(true)
    try {
      await rememberIfNeeded()
      await flush()
      const label = await saveTrainingCourseMenu(builder.courseId, builder.menuLabel)
      builder.setMenuLabel(label)
      void refreshUserDropdownMenu()
      builder.setInfoOpen(false)
      notify.successKey('training.builder.saved')
    } catch (error) {
      notify.error(menuSaveError(error))
    } finally {
      builder.setBusy(false)
    }
  }

  /** Uploads a picture and places it on the current slide at its own proportions. */
  async function onInsertPicture(file: File | undefined): Promise<void> {
    const step = builder.current
    if (!file || !step || !builder.courseId) return
    builder.setBusy(true)
    try {
      const [uploaded, size] = await Promise.all([
        uploadTrainingFile(builder.courseId, 'slide', file),
        readPictureSize(file),
      ])
      if (builder.current !== step) return
      builder.wake()
      builder.addCurrentOverlay('image', {
        asset_id: uploaded.id,
        src: uploaded.url,
        ...imageMarkSize(size.width, size.height),
      })
    } catch (error) {
      notify.error(uploadFailedMessage(error))
    } finally {
      builder.setBusy(false)
    }
  }

  function onAddText(): void {
    if (!builder.current) return
    builder.wake()
    builder.addCurrentOverlay('text', {
      text: '',
      form: 'box',
      stroke: TRAINING_TEXT_STROKE_NONE,
    })
  }

  async function previewMove(delta: number): Promise<void> {
    const next = builder.previewIndex(delta)
    if (next !== builder.selected) await selectStep(next)
  }

  function onLock(index: number): void {
    const armed = takeArmedTrainingUiLock()
    const step = builder.steps[index]
    if (!step) return
    if (step.ui_lock || step.modal_key) {
      step.ui_lock = null
      step.modal_key = null
      if (index === builder.selected) {
        applyTrainingUiLock(null)
        requestTrainingModalsClose()
      }
      return
    }
    if (index !== builder.selected) {
      notify.warningKey('training.builder.lockNeedStep')
      return
    }
    const key = armed || captureOpenTrainingUiLock()
    if (!key) {
      notify.warningKey('training.builder.lockEmpty')
      return
    }
    const modal = TRAINING_MODALS.some((item) => item.key === key)
    if (modal) step.modal_key = key
    else step.ui_lock = key
    applyTrainingUiLock(key)
  }

  function onTopicsDrop(pos: { x: number; y: number }): void {
    if (!builder.current) return
    builder.wake()
    builder.addCurrentOverlay('topics', { x: pos.x, y: pos.y })
  }

  let loadGeneration = 0

  watch(
    () => String(route.params.courseId || ''),
    async (id) => {
      const token = (loadGeneration += 1)
      flushPublishedBuilderSpec()
      clearBuilderDiagramBinding()
      builder.reset()
      builder.setCourseId(id)
      if (!id) return
      const course = await fetchTrainingCourse(id)
      if (token !== loadGeneration) return
      builder.applyCourse(course)
      markClean(course.updated_at)
      history.resetHistory()
    },
    { immediate: true }
  )

  onUnmounted(() => {
    loadGeneration += 1
    requestTrainingModalsClose()
    if (useTrainingStore().snapshot.state !== 'live') releaseTrainingUiLock()
    flushPublishedBuilderSpec()
    clearBuilderDiagramBinding()
    builder.reset()
  })

  return {
    selectStep,
    addSlide,
    removeStep,
    duplicateStep,
    removeSteps,
    copySteps,
    insertStepCopies,
    moveStep,
    onUpload,
    addImageSlides,
    save,
    onAddText,
    onInsertPicture,
    previewMove,
    onTopicsDrop,
    onLockArm: armTrainingUiLock,
    onLock,
    saveLabel,
    saveTone,
  }
}

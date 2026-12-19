<script setup lang="ts">
/**
 * Worksheet header settings — classroom print fields (name, class, date, instructions).
 * Wide Swiss stone shell with live paper preview of the real diagram.
 */
import { computed, nextTick, ref, watch } from 'vue'

import { ElInput, ElOption, ElSelect } from 'element-plus'

import { FileText } from '@lucide/vue'

import AdminSwissSegmented from '@/components/admin/swiss/AdminSwissSegmented.vue'
import WorksheetComparePanelPreview from '@/components/canvas/WorksheetComparePanelPreview.vue'
import WorksheetDiagramAlignBar from '@/components/canvas/WorksheetDiagramAlignBar.vue'
import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useWorksheetClassCopies } from '@/composables/canvas/useWorksheetClassCopies'
import { useWorksheetCompareSources } from '@/composables/canvas/useWorksheetCompareSources'
import {
  DIAGRAM_CROP_EDGES,
  useWorksheetDiagramPreviewDrag,
} from '@/composables/canvas/useWorksheetDiagramPreviewDrag'
import { useWorksheetSheetQr } from '@/composables/canvas/useWorksheetSheetQr'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import type {
  CanvasExportAnswerMode,
  CanvasExportColorMode,
  CanvasExportLayout,
} from '@/config/canvasExportOptions'
import {
  CLASSROOM_WORKSHEET_TEXT_PRESET,
  type CanvasWorksheetTextOptions,
  DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS,
  type WorksheetCompareArrangement,
  type WorksheetMode,
  hasActiveWorksheetHeader,
  parseWorksheetCompareSlotKey,
  resolveWorksheetTopicText,
  worksheetCompareSlotKey,
} from '@/config/canvasWorksheetText'
import '@/styles/canvas-worksheet-diagram-preview.css'
import '@/styles/canvas-worksheet-text-modal.css'
import { normalizeWorksheetCompareArrangement } from '@/utils/worksheetCompareLayout'

const visible = defineModel<boolean>('visible', { required: true })

const props = withDefaults(
  defineProps<{
    options: CanvasWorksheetTextOptions
    colorMode?: CanvasExportColorMode
    layout?: CanvasExportLayout
    defaultTopic?: string
    preferLearningSheet?: boolean
    answerMode?: CanvasExportAnswerMode
    captureDiagramPreview?: (preview?: {
      colorMode?: CanvasExportColorMode
      answerMode?: CanvasExportAnswerMode
    }) => Promise<string | null>
    captureComparePreview?: (
      slots: {
        left: CanvasWorksheetTextOptions['compareLeft']
        right: CanvasWorksheetTextOptions['compareRight']
      },
      preview?: {
        colorMode?: CanvasExportColorMode
        answerMode?: CanvasExportAnswerMode
      }
    ) => Promise<{ left: string; right: string; leftLabel: string; rightLabel: string } | null>
  }>(),
  {
    colorMode: 'color',
    layout: 'landscape',
    defaultTopic: '',
    preferLearningSheet: false,
    answerMode: 'exclude',
    captureDiagramPreview: undefined,
    captureComparePreview: undefined,
  }
)

const emit = defineEmits<{
  save: [
    payload: {
      worksheetText: CanvasWorksheetTextOptions
      colorMode: CanvasExportColorMode
      layout: CanvasExportLayout
      answerMode: CanvasExportAnswerMode
      format: 'pdf' | 'worksheet_docx'
      librarySave?: 'only'
      /** Called when compare capture fails so the modal can re-enable Export. */
      onExportFailed?: () => void
    },
  ]
}>()

const { t } = useLanguage()
const diagramStore = useDiagramSession()

/** Reference answers follow the 挖空支架图 toggle, not a choice in this dialog. */
function sheetAnswerMode(): CanvasExportAnswerMode {
  if (diagramStore.isLearningSheet && diagramStore.hasBlankedLearningSheetNodes()) {
    return diagramStore.learningSheetShowAnswers ? 'include' : 'exclude'
  }
  return props.answerMode
}

const draft = ref<CanvasWorksheetTextOptions>({ ...DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS })
const draftColorMode = ref<CanvasExportColorMode>('color')
const draftLayout = ref<CanvasExportLayout>('landscape')
const diagramPreviewUrl = ref<string | null>(null)
const previewLoading = ref(false)
const previewFailed = ref(false)
/** True after Export click until the parent closes the modal (or capture fails). */
const exportSubmitting = ref(false)
let previewRequestId = 0

const previewTopic = computed(() => resolveWorksheetTopicText(draft.value, props.defaultTopic))

const previewHasHeader = computed(() => hasActiveWorksheetHeader(draft.value))

const dedicatedLearningSheet = computed(() => props.preferLearningSheet)

const modalTitle = computed(() =>
  dedicatedLearningSheet.value
    ? t('canvas.ribbon.makeLearningSheet')
    : t('canvas.worksheetText.modalTitle')
)

const showSheetFields = computed(
  () => dedicatedLearningSheet.value || draft.value.learningSheetMode
)

const isCompareMode = computed(() => draft.value.worksheetMode === 'compare')
const compareSourcesEnabled = computed(() => visible.value && isCompareMode.value)
const { sourceOptions, hasModels, hasSnapshots, labelForSlot } =
  useWorksheetCompareSources(compareSourcesEnabled)

const worksheetModeOptions = computed(() => [
  {
    label: t('canvas.worksheetText.modeSingle'),
    labelKey: 'canvas.worksheetText.modeSingle',
    value: 'single' as const,
  },
  {
    label: t('canvas.worksheetText.modeCompare'),
    labelKey: 'canvas.worksheetText.modeCompare',
    value: 'compare' as const,
  },
])

const worksheetModeModel = computed({
  get: (): WorksheetMode => draft.value.worksheetMode,
  set: (value: WorksheetMode) => {
    draft.value.worksheetMode = value
  },
})

const compareLayoutOptions = computed(() => [
  {
    label: t('canvas.worksheetText.compareLayoutHorizontal'),
    labelKey: 'canvas.worksheetText.compareLayoutHorizontal',
    value: 'horizontal' as const,
  },
  {
    label: t('canvas.worksheetText.compareLayoutVertical'),
    labelKey: 'canvas.worksheetText.compareLayoutVertical',
    value: 'vertical' as const,
  },
])

const compareLayoutModel = computed({
  get: (): WorksheetCompareArrangement =>
    normalizeWorksheetCompareArrangement(draft.value.compareLayout),
  set: (value: WorksheetCompareArrangement) => {
    draft.value.compareLayout = normalizeWorksheetCompareArrangement(value)
  },
})

const compareFirstSlotLabelKey = computed(() =>
  compareLayoutModel.value === 'vertical'
    ? 'canvas.worksheetText.compareSlotTop'
    : 'canvas.worksheetText.compareSlotLeft'
)
const compareSecondSlotLabelKey = computed(() =>
  compareLayoutModel.value === 'vertical'
    ? 'canvas.worksheetText.compareSlotBottom'
    : 'canvas.worksheetText.compareSlotRight'
)

const compareLeftKey = computed({
  get: () => worksheetCompareSlotKey(draft.value.compareLeft),
  set: (value: string) => {
    draft.value.compareLeft = parseWorksheetCompareSlotKey(value)
  },
})

const compareRightKey = computed({
  get: () => worksheetCompareSlotKey(draft.value.compareRight),
  set: (value: string) => {
    draft.value.compareRight = parseWorksheetCompareSlotKey(value)
  },
})

const compareLeftPreviewUrl = ref<string | null>(null)
const compareRightPreviewUrl = ref<string | null>(null)
const comparePreviewLoading = ref(false)

const previewInstruction = computed(() => {
  const custom = draft.value.instructionText.trim()
  return custom || t('canvas.worksheetText.defaultInstruction')
})

const showHideOptions = computed(() => [
  {
    label: t('canvas.worksheetText.show'),
    labelKey: 'canvas.worksheetText.show',
    value: 'show' as const,
  },
  {
    label: t('canvas.worksheetText.hide'),
    labelKey: 'canvas.worksheetText.hide',
    value: 'hide' as const,
  },
])

const learningSheetModeOptions = computed(() => [
  {
    label: t('canvas.worksheetText.learningSheetModeOff'),
    labelKey: 'canvas.worksheetText.learningSheetModeOff',
    value: 'off' as const,
  },
  {
    label: t('canvas.worksheetText.learningSheetModeOn'),
    labelKey: 'canvas.worksheetText.learningSheetModeOn',
    value: 'on' as const,
  },
])

const learningSheetModeVisibility = computed({
  get: (): 'on' | 'off' => (draft.value.learningSheetMode ? 'on' : 'off'),
  set: (value: 'on' | 'off') => {
    draft.value.learningSheetMode = value === 'on'
  },
})

const colorOptions = computed(() => [
  {
    label: t('canvas.exportOptions.colorWireframe'),
    labelKey: 'canvas.exportOptions.colorWireframe',
    value: 'wireframe' as const,
  },
  {
    label: t('canvas.exportOptions.colorColored'),
    labelKey: 'canvas.exportOptions.colorColored',
    value: 'color' as const,
  },
])

const layoutOptions = computed(() => [
  {
    label: t('canvas.exportOptions.layoutLandscape'),
    labelKey: 'canvas.exportOptions.layoutLandscape',
    value: 'landscape' as const,
  },
  {
    label: t('canvas.exportOptions.layoutPortrait'),
    labelKey: 'canvas.exportOptions.layoutPortrait',
    value: 'portrait' as const,
  },
])

type WorksheetVisibility = 'show' | 'hide'

function worksheetVisibility(
  field: keyof Pick<
    CanvasWorksheetTextOptions,
    'showTopic' | 'showName' | 'showClass' | 'showDate' | 'showInstruction'
  >
) {
  return computed({
    get: (): WorksheetVisibility => (draft.value[field] ? 'show' : 'hide'),
    set: (value: WorksheetVisibility) => {
      draft.value[field] = value === 'show'
    },
  })
}

const showTopicVisibility = worksheetVisibility('showTopic')
const showNameVisibility = worksheetVisibility('showName')
const showClassVisibility = worksheetVisibility('showClass')
const showDateVisibility = worksheetVisibility('showDate')
const showInstructionVisibility = worksheetVisibility('showInstruction')

function diagramNumberModel(
  field:
    | 'diagramOffsetX'
    | 'diagramOffsetY'
    | 'diagramScale'
    | 'diagramCropTop'
    | 'diagramCropRight'
    | 'diagramCropBottom'
    | 'diagramCropLeft'
    | 'compareRightOffsetX'
    | 'compareRightOffsetY'
    | 'compareRightScale'
    | 'compareRightCropTop'
    | 'compareRightCropRight'
    | 'compareRightCropBottom'
    | 'compareRightCropLeft'
) {
  return computed({
    get: () => draft.value[field],
    set: (value: number) => {
      draft.value[field] = value
    },
  })
}

const diagramOffsetX = diagramNumberModel('diagramOffsetX')
const diagramOffsetY = diagramNumberModel('diagramOffsetY')
const diagramScale = diagramNumberModel('diagramScale')
const diagramCropTop = diagramNumberModel('diagramCropTop')
const diagramCropRight = diagramNumberModel('diagramCropRight')
const diagramCropBottom = diagramNumberModel('diagramCropBottom')
const diagramCropLeft = diagramNumberModel('diagramCropLeft')
const compareRightOffsetX = diagramNumberModel('compareRightOffsetX')
const compareRightOffsetY = diagramNumberModel('compareRightOffsetY')
const compareRightScale = diagramNumberModel('compareRightScale')
const compareRightCropTop = diagramNumberModel('compareRightCropTop')
const compareRightCropRight = diagramNumberModel('compareRightCropRight')
const compareRightCropBottom = diagramNumberModel('compareRightCropBottom')
const compareRightCropLeft = diagramNumberModel('compareRightCropLeft')
const diagramDragEnabled = computed(() => Boolean(diagramPreviewUrl.value) && !isCompareMode.value)
const sheetQr = useWorksheetSheetQr(draft, () => props.defaultTopic)
const classCopies = useWorksheetClassCopies(draft, () => sheetQr.ensure())

const {
  diagramBodyRef,
  diagramImgRef,
  diagramFrameRef,
  dragging,
  resizing,
  croppingAxis,
  diagramAlign,
  showCenterGuideX,
  showCenterGuideY,
  diagramFrameStyle,
  diagramImageStyle,
  onFramePointerDown,
  onFramePointerMove,
  onFramePointerUp,
  onFramePointerCancel,
  onCropKeyDown,
  onDiagramImageLoad,
  syncFreeSpace,
  resetInteraction,
  alignDiagram,
} = useWorksheetDiagramPreviewDrag({
  offsetX: diagramOffsetX,
  offsetY: diagramOffsetY,
  scale: diagramScale,
  cropTop: diagramCropTop,
  cropRight: diagramCropRight,
  cropBottom: diagramCropBottom,
  cropLeft: diagramCropLeft,
  enabled: diagramDragEnabled,
})

function seedDraftFromProps() {
  // Keep empty topicText so export falls back to the live diagram title.
  const next: CanvasWorksheetTextOptions = {
    ...DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS,
    ...props.options,
    learningSheetMode: props.preferLearningSheet,
    worksheetMode:
      props.options.worksheetMode ?? DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS.worksheetMode,
    compareLayout: normalizeWorksheetCompareArrangement(
      props.options.compareLayout ?? DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS.compareLayout
    ),
    compareLeft: props.options.compareLeft ?? {
      ...DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS.compareLeft,
    },
    compareRight: props.options.compareRight ?? {
      ...DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS.compareRight,
    },
  }
  if (props.preferLearningSheet) {
    next.learningSheetMode = true
    next.showTopic = true
    next.showName = true
    next.showClass = true
    next.showDate = true
    next.showInstruction = true
  }
  draft.value = next
  draftColorMode.value = props.colorMode
  draftLayout.value = props.layout
}

function clearPreviewState() {
  previewRequestId += 1
  previewLoading.value = false
  previewFailed.value = false
  diagramPreviewUrl.value = null
  compareLeftPreviewUrl.value = null
  compareRightPreviewUrl.value = null
  comparePreviewLoading.value = false
  resetInteraction()
}

async function refreshComparePreview() {
  if (!props.captureComparePreview) {
    previewFailed.value = true
    compareLeftPreviewUrl.value = null
    compareRightPreviewUrl.value = null
    return
  }
  const requestId = ++previewRequestId
  comparePreviewLoading.value = true
  previewFailed.value = false
  try {
    const pair = await props.captureComparePreview(
      {
        left: draft.value.compareLeft,
        right: draft.value.compareRight,
      },
      {
        colorMode: draftColorMode.value,
        answerMode: sheetAnswerMode(),
      }
    )
    if (requestId !== previewRequestId) return
    if (pair) {
      compareLeftPreviewUrl.value = pair.left
      compareRightPreviewUrl.value = pair.right
      previewFailed.value = false
      return
    }
    if (!compareLeftPreviewUrl.value || !compareRightPreviewUrl.value) {
      previewFailed.value = true
    }
  } catch {
    if (requestId !== previewRequestId) return
    compareLeftPreviewUrl.value = null
    compareRightPreviewUrl.value = null
    previewFailed.value = true
  } finally {
    if (requestId === previewRequestId) {
      comparePreviewLoading.value = false
    }
  }
}

async function refreshDiagramPreview() {
  if (isCompareMode.value) {
    await refreshComparePreview()
    return
  }
  if (!props.captureDiagramPreview) {
    previewFailed.value = true
    diagramPreviewUrl.value = null
    return
  }
  const requestId = ++previewRequestId
  previewLoading.value = true
  previewFailed.value = false
  try {
    const dataUrl = await props.captureDiagramPreview({
      colorMode: draftColorMode.value,
      answerMode: sheetAnswerMode(),
    })
    if (requestId !== previewRequestId) return
    if (dataUrl) {
      diagramPreviewUrl.value = dataUrl
      previewFailed.value = false
      await nextTick()
      syncFreeSpace()
      return
    }
    // Busy export / empty capture: keep prior preview if we have one.
    if (!diagramPreviewUrl.value) {
      previewFailed.value = true
    }
  } catch {
    if (requestId !== previewRequestId) return
    diagramPreviewUrl.value = null
    previewFailed.value = true
  } finally {
    if (requestId === previewRequestId) {
      previewLoading.value = false
    }
  }
}

watch(
  () => props.options,
  () => {
    // Do not clobber in-progress compare export (mode/slots) when the store saves.
    if (visible.value && !exportSubmitting.value) {
      seedDraftFromProps()
    }
  },
  { deep: true }
)

watch(
  () => visible.value,
  (open) => {
    if (!open) {
      exportSubmitting.value = false
      clearPreviewState()
      return
    }
    exportSubmitting.value = false
    seedDraftFromProps()
    void refreshDiagramPreview()
  }
)

watch(draftColorMode, () => {
  if (visible.value) {
    void refreshDiagramPreview()
  }
})

watch(
  () =>
    [
      draft.value.worksheetMode,
      worksheetCompareSlotKey(draft.value.compareLeft),
      worksheetCompareSlotKey(draft.value.compareRight),
    ] as const,
  () => {
    if (visible.value) {
      void refreshDiagramPreview()
    }
  }
)

watch(draftLayout, async () => {
  if (!visible.value) return
  await nextTick()
  syncFreeSpace()
})

function close() {
  visible.value = false
}

function commitExport(format: 'pdf' | 'worksheet_docx', librarySave?: 'only') {
  if (exportSubmitting.value) return
  // Deep-clone slots so a later seedDraftFromProps cannot mutate the export payload.
  const worksheetText: CanvasWorksheetTextOptions = {
    ...draft.value,
    compareLeft: { ...draft.value.compareLeft },
    compareRight: { ...draft.value.compareRight },
  }
  const liveTopic = props.defaultTopic.trim()
  // Don't freeze the current title into sessionStorage when user didn't override it.
  if (liveTopic && worksheetText.topicText.trim() === liveTopic) {
    worksheetText.topicText = ''
  }
  exportSubmitting.value = true
  emit('save', {
    worksheetText,
    colorMode: draftColorMode.value,
    layout: draftLayout.value,
    answerMode: sheetAnswerMode(),
    format,
    librarySave,
    onExportFailed: () => {
      exportSubmitting.value = false
    },
  })
  // Keep the modal open until the parent finishes compare capture + commitWorksheetAndExport
  // (which closes via the store). Closing early races destroy-on-close with canvas paint.
}

function handleExportPdf() {
  commitExport('pdf')
}

function handleExportDocx() {
  commitExport('worksheet_docx')
}

function handleSaveToLibrary() {
  commitExport('pdf', 'only')
}

async function handleReset() {
  const keepLearningSheet = draft.value.learningSheetMode
  draft.value = {
    ...CLASSROOM_WORKSHEET_TEXT_PRESET,
    learningSheetMode: keepLearningSheet,
  }
  draftColorMode.value = 'color'
  draftLayout.value = 'landscape'
  await nextTick()
  syncFreeSpace()
}
</script>

<template>
  <SwissGlassDialog
    v-model="visible"
    :ribbon="t('canvas.hero.worksheet.ribbon')"
    ribbon-key="canvas.hero.worksheet.ribbon"
    :title="modalTitle"
    :title-key="
      dedicatedLearningSheet ? 'canvas.ribbon.makeLearningSheet' : 'canvas.worksheetText.modalTitle'
    "
    :line1="t('canvas.hero.worksheet.line1')"
    line1-key="canvas.hero.worksheet.line1"
    :icon="FileText"
    width="min(920px, 96vw)"
    dialog-class="worksheet-text-modal"
    above-canvas-chrome
    @close="close"
  >
    <div class="worksheet-text-modal__layout">
      <aside
        class="worksheet-text-modal__preview-pane"
        :aria-label="t('canvas.worksheetText.previewLabel')"
      >
        <div
          v-if="showSheetFields"
          class="worksheet-text-modal__preview-mode"
        >
          <span class="worksheet-text-modal__preview-mode-label">
            <I18nText k="canvas.worksheetText.diagramMode" />
          </span>
          <AdminSwissSegmented
            v-model="worksheetModeModel"
            fit
            :options="worksheetModeOptions"
            :aria-label="t('canvas.worksheetText.diagramMode')"
          />
        </div>
        <div
          v-if="showSheetFields && isCompareMode"
          class="worksheet-text-modal__preview-mode"
        >
          <span class="worksheet-text-modal__preview-mode-label">
            <I18nText k="canvas.worksheetText.compareLayout" />
          </span>
          <AdminSwissSegmented
            v-model="compareLayoutModel"
            fit
            :options="compareLayoutOptions"
            :aria-label="t('canvas.worksheetText.compareLayout')"
          />
        </div>
        <div
          v-if="showSheetFields && isCompareMode"
          class="worksheet-text-modal__preview-slots"
        >
          <div class="worksheet-text-modal__field-input">
            <span class="worksheet-text-modal__kicker">
              <I18nText :k="compareFirstSlotLabelKey" />
            </span>
            <ElSelect
              v-model="compareLeftKey"
              class="worksheet-text-modal__select"
              :placeholder="t('canvas.worksheetText.compareSourceCurrent')"
              teleported
              popper-class="worksheet-text-modal-select-popper"
            >
              <ElOption
                v-for="option in sourceOptions"
                :key="`left-${option.value}`"
                :label="option.label"
                :value="option.value"
              />
            </ElSelect>
          </div>
          <div class="worksheet-text-modal__field-input">
            <span class="worksheet-text-modal__kicker">
              <I18nText :k="compareSecondSlotLabelKey" />
            </span>
            <ElSelect
              v-model="compareRightKey"
              class="worksheet-text-modal__select"
              :placeholder="t('canvas.worksheetText.compareSourceCurrent')"
              teleported
              popper-class="worksheet-text-modal-select-popper"
            >
              <ElOption
                v-for="option in sourceOptions"
                :key="`right-${option.value}`"
                :label="option.label"
                :value="option.value"
              />
            </ElSelect>
          </div>
          <p
            v-if="!hasModels && !hasSnapshots"
            class="worksheet-text-modal__preview-slots-hint"
          >
            <I18nText k="canvas.worksheetText.compareSourcesHint" />
          </p>
        </div>
        <div class="worksheet-text-modal__preview-kicker">
          <span><I18nText k="canvas.worksheetText.previewLabel" /></span>
          <span class="worksheet-text-modal__preview-kicker-meta">
            A4 ·
            <I18nText
              :k="
                draftLayout === 'portrait'
                  ? 'canvas.exportOptions.layoutPortrait'
                  : 'canvas.exportOptions.layoutLandscape'
              "
            />
          </span>
        </div>
        <div class="worksheet-text-modal__paper-stage">
          <div
            class="worksheet-text-modal__paper"
            :class="`worksheet-text-modal__paper--${draftLayout}`"
          >
            <div
              v-if="previewHasHeader"
              class="worksheet-text-modal__paper-header"
            >
              <p
                v-if="draft.showTopic && previewTopic"
                class="worksheet-text-modal__paper-topic"
              >
                {{ previewTopic }}
              </p>
              <div
                v-if="draft.showName || draft.showClass || draft.showDate"
                class="worksheet-text-modal__paper-meta"
              >
                <span
                  v-if="draft.showName"
                  class="worksheet-text-modal__paper-field"
                >
                  <span><I18nText k="canvas.worksheetText.fieldName" /></span>
                  <span
                    class="worksheet-text-modal__paper-line"
                    aria-hidden="true"
                  />
                </span>
                <span
                  v-if="draft.showClass"
                  class="worksheet-text-modal__paper-field"
                >
                  <span><I18nText k="canvas.worksheetText.fieldClass" /></span>
                  <span
                    class="worksheet-text-modal__paper-line worksheet-text-modal__paper-line--short"
                    aria-hidden="true"
                  />
                </span>
                <span
                  v-if="draft.showDate"
                  class="worksheet-text-modal__paper-field"
                >
                  <span><I18nText k="canvas.worksheetText.fieldDate" /></span>
                  <span
                    class="worksheet-text-modal__paper-line"
                    aria-hidden="true"
                  />
                </span>
              </div>
              <p
                v-if="draft.showInstruction"
                class="worksheet-text-modal__paper-instruction"
              >
                <I18nText k="canvas.worksheetText.instructionPrefix" />{{ previewInstruction }}
              </p>
            </div>
            <div
              class="worksheet-text-modal__paper-diagram"
              :class="{ 'is-compare': isCompareMode }"
            >
              <div
                v-if="isCompareMode"
                class="worksheet-text-modal__compare-preview"
                :class="{
                  'is-vertical': compareLayoutModel === 'vertical',
                }"
              >
                <WorksheetComparePanelPreview
                  v-model:offset-x="diagramOffsetX"
                  v-model:offset-y="diagramOffsetY"
                  v-model:scale="diagramScale"
                  v-model:crop-top="diagramCropTop"
                  v-model:crop-right="diagramCropRight"
                  v-model:crop-bottom="diagramCropBottom"
                  v-model:crop-left="diagramCropLeft"
                  :preview-url="compareLeftPreviewUrl"
                  :loading="comparePreviewLoading"
                  :label="labelForSlot(draft.compareLeft)"
                />
                <WorksheetComparePanelPreview
                  v-model:offset-x="compareRightOffsetX"
                  v-model:offset-y="compareRightOffsetY"
                  v-model:scale="compareRightScale"
                  v-model:crop-top="compareRightCropTop"
                  v-model:crop-right="compareRightCropRight"
                  v-model:crop-bottom="compareRightCropBottom"
                  v-model:crop-left="compareRightCropLeft"
                  :preview-url="compareRightPreviewUrl"
                  :loading="comparePreviewLoading"
                  :label="labelForSlot(draft.compareRight)"
                />
              </div>
              <div
                v-else
                ref="diagramBodyRef"
                class="worksheet-text-modal__paper-diagram-body"
                :class="{ 'is-dragging': dragging, 'is-resizing': resizing }"
              >
                <span
                  v-if="showCenterGuideX"
                  class="worksheet-text-modal__center-guide worksheet-text-modal__center-guide--x"
                  aria-hidden="true"
                />
                <span
                  v-if="showCenterGuideY"
                  class="worksheet-text-modal__center-guide worksheet-text-modal__center-guide--y"
                  aria-hidden="true"
                />
                <div
                  v-if="diagramPreviewUrl"
                  ref="diagramFrameRef"
                  class="worksheet-text-modal__diagram-frame"
                  :class="{
                    'is-dragging': dragging,
                    'is-resizing': resizing,
                    'is-cropping-x': croppingAxis === 'x',
                    'is-cropping-y': croppingAxis === 'y',
                  }"
                  :style="diagramFrameStyle"
                  @pointerdown="onFramePointerDown"
                  @pointermove="onFramePointerMove"
                  @pointerup="onFramePointerUp"
                  @pointercancel="onFramePointerCancel"
                >
                  <div class="worksheet-text-modal__diagram-viewport">
                    <img
                      ref="diagramImgRef"
                      :src="diagramPreviewUrl"
                      class="worksheet-text-modal__paper-diagram-img"
                      :style="diagramImageStyle"
                      alt=""
                      draggable="false"
                      @load="onDiagramImageLoad"
                    />
                  </div>
                  <span
                    class="worksheet-text-modal__diagram-handle worksheet-text-modal__diagram-handle--nw"
                    data-handle="nw"
                  />
                  <span
                    class="worksheet-text-modal__diagram-handle worksheet-text-modal__diagram-handle--ne"
                    data-handle="ne"
                  />
                  <span
                    class="worksheet-text-modal__diagram-handle worksheet-text-modal__diagram-handle--sw"
                    data-handle="sw"
                  />
                  <span
                    class="worksheet-text-modal__diagram-handle worksheet-text-modal__diagram-handle--se"
                    data-handle="se"
                  />
                  <span
                    v-for="edge in DIAGRAM_CROP_EDGES"
                    :key="edge.id"
                    class="worksheet-text-modal__diagram-crop"
                    :class="`worksheet-text-modal__diagram-crop--${edge.id}`"
                    :data-handle="edge.id"
                    :aria-label="t(edge.labelKey)"
                    role="slider"
                    :aria-valuemin="0"
                    :aria-valuemax="75"
                    :aria-valuenow="Math.round(draft[edge.field] * 100)"
                    :aria-orientation="
                      edge.id === 'n' || edge.id === 's' ? 'vertical' : 'horizontal'
                    "
                    tabindex="0"
                    @keydown="onCropKeyDown($event, edge.id)"
                  />
                </div>
                <p
                  v-else-if="previewLoading"
                  class="worksheet-text-modal__paper-diagram-status"
                >
                  <I18nText k="canvas.worksheetText.previewLoading" />
                </p>
                <p
                  v-else-if="previewFailed"
                  class="worksheet-text-modal__paper-diagram-status"
                >
                  <I18nText k="canvas.worksheetText.previewFailed" />
                </p>
              </div>
            </div>
            <img
              v-if="sheetQr.src"
              :src="sheetQr.src"
              class="worksheet-text-modal__sheet-qr"
              alt=""
              draggable="false"
            />
          </div>
        </div>
        <div
          v-if="
            (diagramPreviewUrl && !isCompareMode) ||
            (isCompareMode && (compareLeftPreviewUrl || compareRightPreviewUrl))
          "
          class="worksheet-text-modal__preview-hint"
        >
          <p class="worksheet-text-modal__preview-hint-text">
            <I18nText k="canvas.worksheetText.dragDiagramHint" />
          </p>
          <WorksheetDiagramAlignBar
            v-if="!isCompareMode"
            :align="diagramAlign"
            :qr-on="draft.showSheetQr"
            :qr-busy="sheetQr.busy"
            :class-on="draft.classPersonalize"
            :class-busy="classCopies.busy"
            :classes="classCopies.classes"
            :class-id="draft.classId"
            @align="alignDiagram"
            @toggle-qr="sheetQr.toggle"
            @toggle-class="classCopies.toggle"
            @select-class="classCopies.select"
          />
        </div>
      </aside>

      <div class="worksheet-text-modal__controls">
        <div
          class="worksheet-text-modal__mode-bar"
          :class="{
            'is-on': showSheetFields,
            'is-dedicated': dedicatedLearningSheet,
          }"
        >
          <div
            v-if="!dedicatedLearningSheet"
            class="worksheet-text-modal__mode-bar-header"
          >
            <span class="worksheet-text-modal__mode-bar-title">
              <I18nText k="canvas.worksheetText.learningSheetMode" />
            </span>
            <AdminSwissSegmented
              v-model="learningSheetModeVisibility"
              fit
              :options="learningSheetModeOptions"
              :aria-label="t('canvas.worksheetText.learningSheetMode')"
            />
          </div>
          <div
            v-if="showSheetFields"
            class="worksheet-text-modal__fields"
          >
            <p
              v-if="!dedicatedLearningSheet"
              class="worksheet-text-modal__sheet-panel-hint"
            >
              <I18nText k="canvas.worksheetText.learningSheetPanelHint" />
            </p>

            <div class="worksheet-text-modal__row">
              <span class="worksheet-text-modal__label">
                <I18nText k="canvas.worksheetText.showTopic" />
              </span>
              <AdminSwissSegmented
                v-model="showTopicVisibility"
                fit
                :options="showHideOptions"
                :aria-label="t('canvas.worksheetText.showTopic')"
              />
            </div>

            <div class="worksheet-text-modal__field-input">
              <span class="worksheet-text-modal__kicker">
                <I18nText k="canvas.worksheetText.topicPreviewLabel" />
              </span>
              <ElInput
                v-model="draft.topicText"
                :placeholder="defaultTopic || t('canvas.worksheetText.topicPreviewLabel')"
                class="worksheet-text-modal__input"
              />
            </div>

            <div class="worksheet-text-modal__row">
              <span class="worksheet-text-modal__label">
                <I18nText k="canvas.worksheetText.showName" />
              </span>
              <AdminSwissSegmented
                v-model="showNameVisibility"
                fit
                :options="showHideOptions"
                :aria-label="t('canvas.worksheetText.showName')"
              />
            </div>

            <div class="worksheet-text-modal__row">
              <span class="worksheet-text-modal__label">
                <I18nText k="canvas.worksheetText.showClass" />
              </span>
              <AdminSwissSegmented
                v-model="showClassVisibility"
                fit
                :options="showHideOptions"
                :aria-label="t('canvas.worksheetText.showClass')"
              />
            </div>

            <div class="worksheet-text-modal__row">
              <span class="worksheet-text-modal__label">
                <I18nText k="canvas.worksheetText.showDate" />
              </span>
              <AdminSwissSegmented
                v-model="showDateVisibility"
                fit
                :options="showHideOptions"
                :aria-label="t('canvas.worksheetText.showDate')"
              />
            </div>

            <div class="worksheet-text-modal__row">
              <span class="worksheet-text-modal__label">
                <I18nText k="canvas.worksheetText.showInstruction" />
              </span>
              <AdminSwissSegmented
                v-model="showInstructionVisibility"
                fit
                :options="showHideOptions"
                :aria-label="t('canvas.worksheetText.showInstruction')"
              />
            </div>
            <div
              v-if="draft.showInstruction"
              class="worksheet-text-modal__instruction"
            >
              <span class="worksheet-text-modal__kicker">
                <I18nText k="canvas.worksheetText.instructionLabel" />
              </span>
              <ElInput
                v-model="draft.instructionText"
                type="textarea"
                :rows="3"
                :placeholder="t('canvas.worksheetText.defaultInstruction')"
                class="worksheet-text-modal__textarea"
              />
            </div>
          </div>
        </div>

        <section
          class="worksheet-text-modal__export-panel"
          :aria-label="t('canvas.worksheetText.exportSettings')"
        >
          <h3 class="worksheet-text-modal__export-panel-title">
            <I18nText k="canvas.worksheetText.exportSettings" />
          </h3>
          <div class="worksheet-text-modal__row">
            <span class="worksheet-text-modal__label">
              <I18nText k="canvas.exportOptions.colorLabel" />
            </span>
            <AdminSwissSegmented
              v-model="draftColorMode"
              fit
              :options="colorOptions"
              :aria-label="t('canvas.exportOptions.colorLabel')"
            />
          </div>

          <div class="worksheet-text-modal__row">
            <span class="worksheet-text-modal__label">
              <I18nText k="canvas.exportOptions.layoutLabel" />
            </span>
            <AdminSwissSegmented
              v-model="draftLayout"
              fit
              :options="layoutOptions"
              :aria-label="t('canvas.exportOptions.layoutLabel')"
            />
          </div>

          <p class="worksheet-text-modal__hint">
            <I18nText k="canvas.worksheetText.modalHint" />
          </p>
        </section>
      </div>
    </div>

    <template #footer>
      <div class="swiss-glass-footer worksheet-text-modal__footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--ghost"
          @click="handleReset"
        >
          <I18nText k="canvas.worksheetText.reset" />
        </button>
        <div class="worksheet-text-modal__footer-actions">
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
            @click="close"
          >
            <I18nText k="canvas.worksheetText.cancel" />
          </button>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
            :disabled="exportSubmitting"
            @click="handleSaveToLibrary"
          >
            <I18nText k="canvas.worksheetText.saveToLibrary" />
          </button>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
            :disabled="exportSubmitting"
            @click="handleExportDocx"
          >
            <I18nText k="canvas.worksheetText.exportDocx" />
          </button>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
            :disabled="exportSubmitting"
            @click="handleExportPdf"
          >
            <I18nText k="canvas.worksheetText.exportPdf" />
          </button>
        </div>
      </div>
    </template>
  </SwissGlassDialog>
</template>

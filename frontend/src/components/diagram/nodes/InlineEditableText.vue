<script setup lang="ts">
/**
 * InlineEditableText - Inline text editing component for diagram nodes
 *
 * Features:
 * - Double-click edits the main line. Ctrl or Command + double-click edits the second line.
 * - Text is highlighted/selected on edit start
 * - Enter to save / confirm edit (does not add nodes)
 * - Escape to cancel
 * - Tab (mind map): save then add child (edit opens on the new node)
 * - Tab (flow, tree, brace, double bubble): save then add the inner level
 * - Tab (concept map): emits node_editor:tab_pressed (draftText); optional syncBaselineOnTab
 * - Click outside to save
 * - Seamless transition between display and edit modes
 */
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import { isThinkingMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import { useLanguage, useNotifications } from '@/composables'
import { tabAddsNestedNode } from '@/composables/canvasPage/canvasPageEditorShortcutRouting'
import { joinLabelAndMathSnippet } from '@/composables/core/markdownKatexDelimiter'
import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramNodeMarkdownDisplay } from '@/composables/diagram/useDiagramNodeMarkdownDisplay'
import { diagramSessionRef, useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { isMindMapDiagramType } from '@/composables/mindMap/mindMapArrowNavigation'
import {
  armInlineEditEnterGuard,
  clearMindMapPostEditSiblingAnchor,
  setMindMapPostEditSiblingAnchor,
} from '@/composables/mindMap/mindMapCanvasEnterGuard'
import {
  cancelScheduledDragPracticePick,
  dragPracticeActive,
  dragPracticeBlankIds,
  dragPracticeFilledIds,
  dragPracticeMarks,
  dragPracticePicking,
  dragPracticePlacedText,
} from '@/composables/mindMap/useDragPractice'
import { cancelScheduledLearningSheetPick } from '@/composables/mindMap/useLearningSheetCustomMode'
import {
  trainingDragBlankIds,
  trainingDragFilledIds,
  trainingDragMarks,
} from '@/composables/training/trainingDragKnock'
import { type NodeTextEditLine, nodeTextEditLine } from '@/diagramBilingual/nodeTextEditLine'
import {
  getConceptMapFocusQuestionPrefix,
  isNodeDisplayPlaceholderLabel,
  resolveConceptMapFocusQuestionLocale,
  shouldReplaceLabelWithMathInsert,
  stripConceptMapFocusQuestionPrefix,
} from '@/stores/diagram/diagramDefaultLabels'
import { shouldPreferSingleLineNoWrap } from '@/stores/specLoader/textMeasurement'
import { diagramTextDecorationStyle } from '@/utils/diagramTextDecorationStyle'
import { focusHtmlControl, selectHtmlControl } from '@/utils/focusHtmlControl'
import { readNodeAdornment, textWithIconAdornment } from '@/utils/mindMapAdornments'
import { markMindMapInlineEditStage } from '@/utils/mindMapInlineEditDebug'
import { isWhitespaceOnlyNodeText, resolveInlineNodeTextForSave } from '@/utils/nodeEditableText'
import { isNodeExplainTriggerTarget } from '@/utils/nodeExplainTrigger'
import {
  isVirtualKeyboardChromeElement,
  isVirtualKeyboardChromeEvent,
  isVirtualKeyboardPanelOpen,
} from '@/utils/virtualKeyboardChrome'

import MindMapNodeAdornments from './mindMap/MindMapNodeAdornments.vue'

const props = withDefaults(
  defineProps<{
    /** Current text to display/edit */
    text: string
    /** Node ID for event tracking */
    nodeId: string
    /** Whether editing is currently active (controlled from parent) */
    isEditing?: boolean
    /** Maximum width for the text display */
    maxWidth?: string
    /** Text alignment */
    textAlign?: 'left' | 'center' | 'right'
    /** Additional CSS classes for the text span */
    textClass?: string
    /** Whether to use textarea (for multiline) or input */
    multiline?: boolean
    /** Placeholder text when empty */
    placeholder?: string
    /** Minimum length required */
    minLength?: number
    /** Maximum length allowed */
    maxLength?: number
    /** Whether to truncate text with ellipsis (single line) */
    truncate?: boolean
    /** Force single line (no wrap); when true, display uses whitespace-nowrap and no truncate. Used by circle/bubble maps. */
    noWrap?: boolean
    /** When true, root takes width 100% and display text is centered in full width (for circle/bubble topic). */
    fullWidth?: boolean
    /** When true, display span is content-sized and centered by parent (reduces font-metric shift in circle topic). */
    centerBlockInCircle?: boolean
    /**
     * When true, Tab updates the saved baseline to the current draft without closing edit mode
     * (used for concept map focus question: Tab commits draft then triggers validation in CanvasPage).
     */
    syncBaselineOnTab?: boolean
    /** When true, disable editing (e.g. learning sheet knocked-out nodes) */
    readonly?: boolean
    /** Text decoration (underline, line-through). Must be passed explicitly - CSS does not inherit to form controls. */
    textDecoration?: 'none' | 'underline' | 'line-through' | 'underline line-through'
    /** When text equals prefix+suffix, display suffix with muted color (e.g. concept map focus placeholder) */
    mutedTailSplit?: { prefix: string; suffix: string } | null
    /**
     * Concept map focus-question: fixed i18n prefix, editable body (suffix is placeholder for empty).
     * When set, only the body is edited; the saved value is prefix + body.
     */
    focusQuestionEditableSplit?: { prefix: string; body: string; defaultSuffix: string } | null
    /**
     * When true, display mode renders Markdown + KaTeX (sanitized). Ignored when mutedTailSplit
     * is active or truncate is true. noWrap does not disable rendering so inline math works in
     * circle/bubble-style nodes.
     */
    renderMarkdown?: boolean
    /**
     * When true, use normal CSS wrapping at maxWidth instead of the
     * JS-based shouldPreferSingleLineNoWrap heuristic.
     */
    autoWrap?: boolean
    /**
     * Cap for the gloss under the primary line. Bridge sections pass the
     * wrapped gloss width so a longer translation widens the section, then wraps.
     */
    secondaryMaxWidth?: string
  }>(),
  {
    isEditing: false,
    maxWidth: '150px',
    textAlign: 'center',
    textClass: '',
    multiline: false,
    placeholder: undefined,
    minLength: 1,
    maxLength: 200,
    truncate: false,
    noWrap: false,
    fullWidth: false,
    centerBlockInCircle: false,
    syncBaselineOnTab: false,
    readonly: false,
    textDecoration: 'none',
    mutedTailSplit: null,
    focusQuestionEditableSplit: null,
    renderMarkdown: false,
    autoWrap: false,
    secondaryMaxWidth: undefined,
  }
)

const emit = defineEmits<{
  (e: 'save', newText: string, textSecondary?: string): void
  (e: 'cancel'): void
  (e: 'close'): void
  (e: 'editStart'): void
  (e: 'widthChange', width: number): void
}>()

const collabCanvas = inject<{ isNodeLockedByOther?: (nodeId: string) => boolean } | undefined>(
  'collabCanvas',
  undefined
)
const notifyCollab = useNotifications()
const { t, currentLanguage } = useLanguage()
const diagramStore = useDiagramSession()
const learningSheetBlanked = computed(
  () => diagramStore.isLearningSheet && diagramStore.isNodeBlankedForLearningSheet(props.nodeId)
)
const trainingDragBlanked = computed(
  () =>
    trainingDragBlankIds.value.includes(props.nodeId) &&
    !trainingDragFilledIds.value.includes(props.nodeId)
)
const dragPracticeBlanked = computed(
  () =>
    (dragPracticeActive.value || dragPracticePicking.value) &&
    dragPracticeBlankIds.value.includes(props.nodeId) &&
    !dragPracticeFilledIds.value.includes(props.nodeId)
)
const trainingDragMark = computed((): boolean | null => {
  const practiceMark = dragPracticeMarks.value[props.nodeId]
  if (typeof practiceMark === 'boolean') return practiceMark
  const mark = trainingDragMarks.value[props.nodeId]
  return typeof mark === 'boolean' ? mark : null
})
const bilingualSecondary = computed(() => {
  const node = diagramStore.data?.nodes?.find((item) => item.id === props.nodeId)
  return (node?.textSecondary ?? '').trim()
})
const bilingualEdit = computed(() => Boolean(diagramStore.data?.languages?.secondary))
const mindMapPendingEditNodeId = diagramSessionRef(diagramStore, 'mindMapPendingEditNodeId')
const mindMapEditingNodeId = diagramSessionRef(diagramStore, 'mindMapEditingNodeId')

const resolvedPlaceholder = computed(() => {
  if (props.placeholder != null && props.placeholder !== '') {
    return props.placeholder
  }
  return String(t('diagram.editable.placeholder'))
})

/** Stable id/name for autofill and label association (Lighthouse / a11y). */
const fieldHtmlId = computed(() => `diagram-inline-edit-${props.nodeId}`)
const fieldAriaLabel = computed(() => resolvedPlaceholder.value)

// Local editing state
const localIsEditing = ref(false)
const showThinkingMapAdornments = computed(
  () => isThinkingMapDiagramType(diagramStore.type) && !localIsEditing.value
)
const hasNodeImage = computed(
  () =>
    showThinkingMapAdornments.value &&
    Boolean(
      readNodeAdornment(diagramStore.data, props.nodeId, diagramStore.data?.connections)?.imageUrl
    )
)
/** Wall clock when this editor last entered edit mode (blur-save grace). */
let mindMapEditOpenedAtMs = 0
const MIND_MAP_BLUR_SAVE_GRACE_MS = 400
const rootRef = ref<HTMLElement | null>(null)
const editText = ref(props.text)
const editSecondary = ref('')
const originalSecondary = ref('')
/** Main line, or the smaller second line opened with Ctrl/Command+double-click. */
const editLine = ref<NodeTextEditLine>('primary')
const secondaryInputRef = ref<HTMLInputElement | null>(null)
const originalText = ref(props.text)
/** Concept map focus-question: editable segment only; full snapshot at edit start is originalComposed */
const editBody = ref('')
const originalComposed = ref('')
const inputRef = ref<HTMLInputElement | HTMLTextAreaElement | null>(null)
const displayRef = ref<HTMLElement | null>(null)
const wrapperRef = ref<HTMLDivElement | null>(null)
const inputWidth = ref<string | undefined>(undefined)
/**
 * When autoWrap: edit box width grows with the draft up to maxWidth, then wraps.
 * Seeded from display width at edit start so the first frame matches the node.
 */
const editLockedWidthPx = ref<number | null>(null)
const editLockedMinHeightPx = ref<number | null>(null)
/**
 * autoWrap: prefer single-line <input> (vertically centered) until the draft needs to wrap;
 * then promote to <textarea>. Never swap mid-IME — wait for compositionend.
 */
const editUsesMultilineControl = ref(false)
/** When user inserts a manual line break on a single-line input control. */
const forceMultilineEdit = ref(false)
const measureRef = ref<HTMLSpanElement | null>(null) // Hidden span for measuring text width
/** Live draft for autoWrap width measure (DOM value during IME; v-model may lag). */
const measureSample = ref('M')
/** True while an IME composition session is active on the edit control. */
const isImeComposing = ref(false)
/** Promote input→textarea after composition ends (wrap needed during IME). */
let pendingAutoWrapMultilinePromote = false

/** Matches computed font on display/edit for measureTextWidth (multiscript stack). */
const displayFontSizePx = ref(14)
const displayFontWeight = ref('400')

function syncFontMetrics(): void {
  const el = displayRef.value || measureRef.value || inputRef.value
  if (!el) return
  const cs = getComputedStyle(el)
  displayFontSizePx.value = parseFloat(cs.fontSize) || 14
  displayFontWeight.value = cs.fontWeight || '400'
}

// Listen for edit request from context menu (right-click → 编辑)
// Reuse same handler as double-click so both paths share identical behavior.
// Defer so the menu closes and DOM settles before focus/select (ensures selection animation shows).
const CONTEXT_MENU_EDIT_DELAY_MS = 50

function activeEditControl(): HTMLInputElement | HTMLTextAreaElement | null {
  if (editLine.value === 'secondary') return secondaryInputRef.value
  return inputRef.value
}

function refocusInlineEditInput(source: string): boolean {
  const control = activeEditControl()
  const focused = focusHtmlControl(control)
  if (focused) {
    selectHtmlControl(control)
  }
  markMindMapInlineEditStage('edit:requested-handled', {
    nodeId: props.nodeId,
    source,
    focused,
    hasInput: !!activeEditControl(),
    pendingId: mindMapPendingEditNodeId.value,
    editingId: mindMapEditingNodeId.value,
  })
  return focused
}

function handleEditRequested(payload: { nodeId?: string; replaceContent?: boolean }): void {
  if (props.readonly) return
  if (payload?.nodeId !== props.nodeId) return

  // Layout write-back often steals focus while local edit stays open. Do not
  // ignore edit_requested in that case — refocus the existing input.
  if (localIsEditing.value) {
    if (
      mindMapPendingEditNodeId.value === props.nodeId ||
      mindMapEditingNodeId.value === props.nodeId
    ) {
      void nextTick(() => {
        refocusInlineEditInput('refocus-while-editing')
      })
    }
    return
  }

  if (payload.replaceContent) {
    startEditing({ replaceContent: true })
    return
  }

  // Post-add pending / store session must start immediately — the 50ms
  // context-menu delay races layout write-back and leaves the node selected-only.
  if (
    mindMapPendingEditNodeId.value === props.nodeId ||
    mindMapEditingNodeId.value === props.nodeId
  ) {
    markMindMapInlineEditStage('edit:requested-handled', {
      nodeId: props.nodeId,
      pendingId: mindMapPendingEditNodeId.value,
      editingId: mindMapEditingNodeId.value,
      source: 'immediate',
    })
    startEditing()
    return
  }
  markMindMapInlineEditStage('edit:requested-handled', {
    nodeId: props.nodeId,
    source: 'context-menu-delay',
  })
  const noopEvent = { preventDefault: () => {}, stopPropagation: () => {} } as MouseEvent
  setTimeout(() => handleDoubleClick(noopEvent), CONTEXT_MENU_EDIT_DELAY_MS)
}

// Update text when prop changes (and not editing)
watch(
  () => [props.text, props.focusQuestionEditableSplit] as const,
  () => {
    if (localIsEditing.value) return
    editText.value = props.text
    originalText.value = props.text
    if (props.focusQuestionEditableSplit) {
      editBody.value = props.focusQuestionEditableSplit.body
    }
  },
  { deep: true, immediate: true }
)

// Dynamically adjust input width as user types
watch(
  () => [editText.value, editBody.value] as const,
  () => {
    if (localIsEditing.value) {
      updateInputWidth()
    }
  }
)

function clearEditLock(): void {
  editLockedWidthPx.value = null
  editLockedMinHeightPx.value = null
  editUsesMultilineControl.value = false
  forceMultilineEdit.value = false
  isImeComposing.value = false
  pendingAutoWrapMultilinePromote = false
}

function isDisplaySingleLine(el: HTMLElement): boolean {
  const cs = getComputedStyle(el)
  let lineHeight = parseFloat(cs.lineHeight)
  if (!Number.isFinite(lineHeight) || lineHeight <= 0) {
    lineHeight = (parseFloat(cs.fontSize) || 14) * 1.4
  }
  return el.offsetHeight <= lineHeight * 1.5
}

function usesMultilineEditControl(): boolean {
  return (
    props.multiline ||
    (props.autoWrap && editUsesMultilineControl.value) ||
    forceMultilineEdit.value
  )
}

function ensureMultilineEditControl(): void {
  if (props.focusQuestionEditableSplit) return
  if (props.multiline) return

  if (props.autoWrap && !editUsesMultilineControl.value) {
    editUsesMultilineControl.value = true
    const baseH =
      editLockedMinHeightPx.value ??
      inputRef.value?.offsetHeight ??
      displayRef.value?.offsetHeight ??
      20
    editLockedMinHeightPx.value = Math.max(baseH, 28)
  } else if (!props.autoWrap) {
    forceMultilineEdit.value = true
  }
}

/** Prefer the focused control's value so IME composition is included in width measure. */
function getLiveEditText(): string {
  const el = inputRef.value
  if (el && typeof el.value === 'string') {
    return el.value
  }
  if (props.focusQuestionEditableSplit) {
    return editBody.value
  }
  return editText.value
}

/**
 * Switch autoWrap from centered <input> to wrapping <textarea>, restoring caret.
 * Skipped during IME — queued until compositionend.
 */
function promoteAutoWrapToMultiline(): void {
  if (!localIsEditing.value || !props.autoWrap) return
  if (editUsesMultilineControl.value || props.focusQuestionEditableSplit) return

  if (isImeComposing.value) {
    pendingAutoWrapMultilinePromote = true
    return
  }

  const el = inputRef.value
  const start = el && 'selectionStart' in el ? el.selectionStart : null
  const end = el && 'selectionEnd' in el ? el.selectionEnd : null
  const baseH =
    el?.offsetHeight ?? displayRef.value?.offsetHeight ?? editLockedMinHeightPx.value ?? 20

  editUsesMultilineControl.value = true
  editLockedMinHeightPx.value = Math.max(baseH, 20)
  pendingAutoWrapMultilinePromote = false

  nextTick(() => {
    if (!localIsEditing.value) return
    focusHtmlControl(inputRef.value)
    const next = inputRef.value
    if (next && start != null && typeof next.setSelectionRange === 'function') {
      const len = next.value.length
      next.setSelectionRange(Math.min(start, len), Math.min(end ?? start, len))
    }
  })
}

function applyAutoWrapInputWidth(): void {
  if (!localIsEditing.value || !props.autoWrap) return

  const maxWidthPx = parseInt(props.maxWidth, 10) || 200
  const measured = measureRef.value
    ? Math.max(measureRef.value.offsetWidth, measureRef.value.scrollWidth)
    : 40
  // Match non-autoWrap padding so the caret is not clipped at the edge.
  const needed = Math.max(measured + 8, 40)
  const nextWidth = Math.min(needed, maxWidthPx)
  editLockedWidthPx.value = nextWidth
  inputWidth.value = `${nextWidth}px`
  emit('widthChange', nextWidth)

  // Past maxWidth: wrap in a textarea so the full draft stays visible.
  if (needed > maxWidthPx) {
    promoteAutoWrapToMultiline()
  }
}

function scheduleAutoWrapWidthUpdate(): void {
  if (!localIsEditing.value || !props.autoWrap) return
  measureSample.value = getLiveEditText() || 'M'
  nextTick(() => {
    applyAutoWrapInputWidth()
  })
}

/** Grow/wrap the autoWrap editor while typing (including during IME composition). */
function handleEditInputResize(): void {
  if (!localIsEditing.value || !props.autoWrap) return
  scheduleAutoWrapWidthUpdate()
}

function handleCompositionStart(): void {
  isImeComposing.value = true
}

function handleCompositionEnd(): void {
  isImeComposing.value = false
  if (!localIsEditing.value || !props.autoWrap) return
  scheduleAutoWrapWidthUpdate()
  if (pendingAutoWrapMultilinePromote) {
    promoteAutoWrapToMultiline()
  }
}

/**
 * Update input width based on current text content
 */
function updateInputWidth(): void {
  if (!localIsEditing.value) return

  // autoWrap: grow with draft up to maxWidth, then CSS pre-wrap shows full text.
  if (props.autoWrap) {
    scheduleAutoWrapWidthUpdate()
    return
  }

  if (!measureRef.value) return

  // Use nextTick to ensure DOM is updated
  nextTick(() => {
    if (!measureRef.value) return

    // Measure the text width
    const textWidth = measureRef.value.offsetWidth || measureRef.value.scrollWidth

    // Get maxWidth constraint (supports plain px and CSS min(590px, 94vw) expressions)
    const pxMatch = /(\d+(?:\.\d+)?)px/.exec(props.maxWidth)
    const maxWidthPx = pxMatch ? parseFloat(pxMatch[1]) : parseInt(props.maxWidth, 10) || 200

    // Calculate width: use measured width, but respect maxWidth
    // Add some padding (8px) to prevent text from touching edges
    const calculatedWidth = Math.min(textWidth + 8, maxWidthPx)

    // Ensure minimum width
    const minWidthPx = props.focusQuestionEditableSplit ? 56 : 40
    const finalWidth = Math.max(calculatedWidth, minWidthPx)

    inputWidth.value = `${finalWidth}px`

    // Emit width change so parent node can adapt its width
    emit('widthChange', finalWidth)
  })
}

watch(
  [() => props.text, () => editText.value, localIsEditing],
  () => {
    nextTick(syncFontMetrics)
  },
  { flush: 'post' }
)

function tryStartPendingMindMapEdit(): void {
  if (props.readonly || localIsEditing.value) return
  if (mindMapPendingEditNodeId.value !== props.nodeId) return
  markMindMapInlineEditStage('edit:startEditing', {
    nodeId: props.nodeId,
    source: 'tryStartPending',
    pendingId: mindMapPendingEditNodeId.value,
    editingId: mindMapEditingNodeId.value,
  })
  startEditing()
}

onMounted(() => {
  nextTick(() => {
    syncFontMetrics()
    tryStartPendingMindMapEdit()
    requestAnimationFrame(() => {
      syncFontMetrics()
    })
  })
})

// Post-add layout write-back can remount hosts after onMounted; keep watching.
// Use diagramSessionRef so pending-edit changes always invalidate this watcher.
watch(
  mindMapPendingEditNodeId,
  (pendingId) => {
    if (pendingId !== props.nodeId) return
    nextTick(() => tryStartPendingMindMapEdit())
  },
  { immediate: true }
)

const isFocusQuestionSplitMode = computed(() => props.focusQuestionEditableSplit != null)
const liveFocusQuestionPrefix = computed(() => {
  const split = props.focusQuestionEditableSplit
  if (!split) return ''
  const trimmed = editBody.value.trim()
  if (!trimmed) return split.prefix
  const resolvedLang = resolveConceptMapFocusQuestionLocale(trimmed, currentLanguage.value)
  return getConceptMapFocusQuestionPrefix(resolvedLang)
})

const shouldPreventWrap = computed(() => {
  if (props.noWrap || props.truncate) return false
  if (props.autoWrap) return false
  const split = props.focusQuestionEditableSplit
  const textToCheck = localIsEditing.value
    ? isFocusQuestionSplitMode.value
      ? editBody.value
      : editText.value
    : isFocusQuestionSplitMode.value && split
      ? split.prefix + split.body
      : props.text
  const maxWidthPx = parseInt(props.maxWidth, 10) || 200
  return shouldPreferSingleLineNoWrap(textToCheck || ' ', maxWidthPx, displayFontSizePx.value, {
    fontWeight: String(displayFontWeight.value),
    horizontalPaddingPx: 8,
  })
})

const stretchesToFillWidth = computed(() => props.fullWidth)

const rootAlignClass = computed(() => {
  if (props.textAlign === 'left') return 'inline-editable-text--align-left'
  if (props.textAlign === 'right') return 'inline-editable-text--align-right'
  return 'inline-editable-text--align-center'
})

const displayDecorationStyle = computed(() => diagramTextDecorationStyle(props.textDecoration))

const isDisplayPlaceholder = computed(
  () =>
    isWhitespaceOnlyNodeText(props.text) ||
    isNodeDisplayPlaceholderLabel(diagramStore.type, props.nodeId, props.text)
)

const showMutedTailSplit = computed(() => {
  if (isFocusQuestionSplitMode.value) return false
  const s = props.mutedTailSplit
  if (!s) return false
  return props.text === s.prefix + s.suffix
})

const markdownDisplayEnabled = computed(
  () =>
    props.renderMarkdown === true &&
    !isFocusQuestionSplitMode.value &&
    !showMutedTailSplit.value &&
    !props.truncate
)

/** Chip text sitting in this blank. Empty when the node still shows its own label. */
const dragPracticePlacedLabel = computed(() => {
  if (!dragPracticeFilledIds.value.includes(props.nodeId)) return ''
  return dragPracticePlacedText.value[props.nodeId]?.trim() ?? ''
})

/** Icon is leading text, not a separate chip, so it wraps and centers with the label. */
const displayLabel = computed(() => {
  if (localIsEditing.value) return props.text
  const source = dragPracticePlacedLabel.value || props.text
  return textWithIconAdornment(
    source,
    readNodeAdornment(diagramStore.data, props.nodeId, diagramStore.data?.connections)
  )
})

const { richHtml: displayMarkdownHtml, needsRichMarkdown } = useDiagramNodeMarkdownDisplay(
  displayLabel,
  markdownDisplayEnabled
)

// Computed styles - textDecoration must be explicit (CSS does not inherit to input/textarea)
const inputStyle = computed(() => ({
  maxWidth: props.maxWidth,
  width: stretchesToFillWidth.value
    ? '100%'
    : isFocusQuestionSplitMode.value
      ? inputWidth.value || '56px'
      : undefined,
  textAlign: props.textAlign,
  ...diagramTextDecorationStyle(props.textDecoration),
  ...(props.autoWrap && editLockedMinHeightPx.value != null
    ? { minHeight: `${editLockedMinHeightPx.value}px` }
    : {}),
}))

// Computed wrapper style for right-aligned text
const wrapperStyle = computed(() => {
  const baseStyle: Record<string, string> = {
    width: stretchesToFillWidth.value
      ? '100%'
      : isFocusQuestionSplitMode.value
        ? 'auto'
        : inputWidth.value || 'auto',
  }
  if (props.textAlign === 'right') {
    baseStyle.marginLeft = 'auto'
  } else if (props.textAlign === 'left') {
    baseStyle.marginRight = 'auto'
  }
  return baseStyle
})

function learningSheetBlankSeed(): string | null {
  if (!diagramStore.isLearningSheet) return null
  if (!diagramStore.isNodeBlankedForLearningSheet(props.nodeId)) return null
  const node = diagramStore.data?.nodes?.find((item) => item.id === props.nodeId)
  const nodeData = node?.data as { hiddenAnswer?: string } | undefined
  const text = nodeData?.hiddenAnswer?.trim() ?? ''
  return text || null
}

/**
 * Start editing mode
 */
function startEditing(options?: { replaceContent?: boolean; line?: NodeTextEditLine }): void {
  cancelScheduledLearningSheetPick()
  cancelScheduledDragPracticePick()
  if (localIsEditing.value || props.readonly) {
    markMindMapInlineEditStage('edit:start-blocked', {
      nodeId: props.nodeId,
      reason: localIsEditing.value ? 'already-editing' : 'readonly',
      localIsEditing: localIsEditing.value,
      propsIsEditing: props.isEditing === true,
    })
    return
  }

  if (collabCanvas?.isNodeLockedByOther?.(props.nodeId)) {
    markMindMapInlineEditStage('edit:start-blocked', {
      nodeId: props.nodeId,
      reason: 'collab-locked',
    })
    notifyCollab.warning(t('collab.nodeLocked'))
    return
  }

  markMindMapInlineEditStage('edit:startEditing', {
    nodeId: props.nodeId,
    source: 'startEditing',
    pendingId: mindMapPendingEditNodeId.value,
    editingId: mindMapEditingNodeId.value,
    propsIsEditing: props.isEditing === true,
  })

  // A blanked worksheet node edits the hidden answer on the main line.
  const secondaryRequested =
    options?.line === 'secondary' && bilingualEdit.value && !learningSheetBlanked.value
  editLine.value = secondaryRequested ? 'secondary' : 'primary'

  // Measure width before switching to edit mode
  if (displayRef.value) {
    const textWidth = Math.max(displayRef.value.offsetWidth, displayRef.value.scrollWidth)
    const textHeight = displayRef.value.offsetHeight
    if (props.autoWrap) {
      // Single-line labels keep <input> so glyphs stay vertically centered in the
      // node; already-wrapped labels use <textarea>. Width still grows with draft.
      const singleLine = isDisplaySingleLine(displayRef.value)
      editUsesMultilineControl.value = !singleLine
      editLockedWidthPx.value = Math.max(textWidth, 40)
      editLockedMinHeightPx.value = singleLine ? null : Math.max(textHeight, 20)
      inputWidth.value = `${editLockedWidthPx.value}px`
      measureSample.value =
        (props.focusQuestionEditableSplit ? editBody.value : editText.value) || 'M'
    } else if (props.textAlign === 'right') {
      const maxWidthPx = parseInt(props.maxWidth, 10) || 180
      inputWidth.value = `${Math.max(textWidth, maxWidthPx)}px`
    } else {
      inputWidth.value = `${textWidth}px`
    }
  } else if (props.autoWrap) {
    editUsesMultilineControl.value = false
    editLockedWidthPx.value = null
    editLockedMinHeightPx.value = null
    measureSample.value =
      (props.focusQuestionEditableSplit ? editBody.value : editText.value) || 'M'
  }

  if (editLine.value === 'secondary') {
    originalText.value = props.text
    editText.value = props.text
    originalSecondary.value = bilingualSecondary.value
    editSecondary.value = bilingualSecondary.value
  } else if (props.focusQuestionEditableSplit) {
    originalComposed.value = props.text
    editBody.value = options?.replaceContent ? '' : props.focusQuestionEditableSplit.body
  } else {
    originalText.value = editText.value
    if (options?.replaceContent) {
      editText.value = ''
    } else {
      const seed = learningSheetBlankSeed()
      if (seed) {
        editText.value = seed
        originalText.value = seed
      }
    }
  }

  localIsEditing.value = true
  mindMapEditOpenedAtMs = Date.now()

  if (isMindMapInlineEditContext()) {
    // Store session survives remount; pending is only the open-phase latch.
    diagramStore.setMindMapEditingNodeId(props.nodeId)
    if (props.nodeId !== 'topic') {
      diagramStore.selectNodes(props.nodeId)
    }
  }

  // Emit event for tracking
  eventBus.emit('node_editor:opening', { nodeId: props.nodeId })
  markMindMapInlineEditStage('edit:opening', {
    nodeId: props.nodeId,
    pendingId: mindMapPendingEditNodeId.value,
    editingId: mindMapEditingNodeId.value,
  })
  emit('editStart')

  // Focus and select text after DOM update. Once focused, drop open-phase
  // pending so tryFocus stops; remount/focus-theft recovery uses the session.
  nextTick(() => {
    const control = activeEditControl()
    const focused = focusHtmlControl(control)
    if (focused) {
      selectHtmlControl(control)
    }
    markMindMapInlineEditStage('edit:opening', {
      nodeId: props.nodeId,
      source: 'focus-tick',
      focused,
      hasInput: !!activeEditControl(),
      editingId: mindMapEditingNodeId.value,
    })
    if (focused && mindMapPendingEditNodeId.value === props.nodeId) {
      diagramStore.cancelMindMapPendingInlineEdit('focus-tick-success')
    }
    updateInputWidth()
    syncFontMetrics()
  })
}

// Sync with parent's isEditing prop (immediate: remount with isEditing already true).
watch(
  () => props.isEditing,
  (newVal) => {
    if (newVal && !localIsEditing.value) {
      startEditing()
      return
    }
    if (!newVal && localIsEditing.value) {
      // External session clear — must emit closed so Enter guard cannot zombie.
      markMindMapInlineEditStage('edit:watch-kill', {
        nodeId: props.nodeId,
        pendingId: mindMapPendingEditNodeId.value,
        editingId: mindMapEditingNodeId.value,
      })
      localIsEditing.value = false
      clearEditLock()
      syncDocumentOutsideEditListeners(false)
      detachInputEnterCapture()
      eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
      markMindMapInlineEditStage('edit:closed', {
        nodeId: props.nodeId,
        source: 'watch-kill',
      })
    }
  },
  { immediate: true }
)

function releaseMindMapPendingEditIfMine(): void {
  if (!isMindMapInlineEditContext()) return
  if (mindMapPendingEditNodeId.value === props.nodeId) {
    diagramStore.cancelMindMapPendingInlineEdit()
  }
  // Always drop store session for this node on save/cancel/abandon.
  diagramStore.clearMindMapEditingNodeId(props.nodeId)
}

function isMindMapStickyEditOwner(): boolean {
  if (!isMindMapInlineEditContext()) return false
  return (
    mindMapPendingEditNodeId.value === props.nodeId || mindMapEditingNodeId.value === props.nodeId
  )
}

/**
 * Save the edited text
 */
function saveEdit(source = 'saveEdit'): void {
  if (!localIsEditing.value) return

  if (editLine.value === 'secondary') {
    const nextSecondary = editSecondary.value.trim()
    const secondaryChanged = nextSecondary !== originalSecondary.value.trim()
    releaseMindMapPendingEditIfMine()
    if (isMindMapInlineEditContext() && props.nodeId !== 'topic') {
      setMindMapPostEditSiblingAnchor(props.nodeId)
      const selectedId = diagramStore.selectedNodes[0]
      if (!selectedId || selectedId === props.nodeId || selectedId === 'topic') {
        diagramStore.selectNodes(props.nodeId)
      }
    }
    localIsEditing.value = false
    clearEditLock()
    eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
    markMindMapInlineEditStage('edit:closed', { nodeId: props.nodeId, source })
    if (secondaryChanged) {
      emit('save', originalText.value, nextSecondary)
    } else {
      emit('close')
    }
    return
  }

  if (props.focusQuestionEditableSplit) {
    const { prefix, defaultSuffix } = props.focusQuestionEditableSplit
    const trimmed = editBody.value.trim()
    if (trimmed === '' && stripConceptMapFocusQuestionPrefix(originalComposed.value) === '') {
      localIsEditing.value = false
      clearEditLock()
      eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
      emit('close')
      return
    }
    const bodyPart = trimmed === '' ? defaultSuffix : trimmed
    const resolvedPrefix = trimmed
      ? getConceptMapFocusQuestionPrefix(
          resolveConceptMapFocusQuestionLocale(trimmed, currentLanguage.value)
        )
      : prefix
    let finalText = resolvedPrefix + bodyPart
    if (finalText.length < props.minLength) {
      editBody.value = stripConceptMapFocusQuestionPrefix(originalComposed.value)
      localIsEditing.value = false
      clearEditLock()
      eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
      emit('cancel')
      return
    }
    if (finalText.length > props.maxLength) {
      finalText = finalText.slice(0, props.maxLength)
    }
    localIsEditing.value = false
    clearEditLock()
    eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
    if (finalText !== originalComposed.value) {
      emit('save', finalText)
    } else {
      emit('close')
    }
    return
  }

  const resolved = resolveInlineNodeTextForSave(editText.value, props.minLength, props.maxLength)

  // Validate text length - revert if invalid
  if (resolved === null) {
    editText.value = originalText.value
    releaseMindMapPendingEditIfMine()
    localIsEditing.value = false
    clearEditLock()
    eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
    emit('cancel')
    return
  }

  const finalText = resolved
  editText.value = finalText

  releaseMindMapPendingEditIfMine()

  if (isMindMapInlineEditContext() && props.nodeId !== 'topic') {
    // Do not write <input> width into mind-map layout here — it is narrower than
    // branch chrome and was sliding left L1 X toward the topic on canvas click.
    // MindMapV2BranchNode ResizeObserver owns measured size after edit closes.
    // Keep post-edit Enter anchor, but do not steal selection if the user already
    // clicked another branch (outside pointer runs before Vue Flow select).
    setMindMapPostEditSiblingAnchor(props.nodeId)
    const selectedId = diagramStore.selectedNodes[0]
    if (!selectedId || selectedId === props.nodeId || selectedId === 'topic') {
      diagramStore.selectNodes(props.nodeId)
    }
  }

  localIsEditing.value = false
  clearEditLock()

  // Emit event for workshop tracking (editing stopped)
  eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
  markMindMapInlineEditStage('edit:closed', {
    nodeId: props.nodeId,
    source,
  })

  // The main line does not write the second line. Ctrl+double-click owns that field.
  if (finalText !== originalText.value) {
    emit('save', finalText)
  } else {
    emit('close')
  }
}

/**
 * Cancel editing and revert
 */
function cancelEdit(): void {
  if (!localIsEditing.value) return

  if (props.focusQuestionEditableSplit) {
    editBody.value = stripConceptMapFocusQuestionPrefix(originalComposed.value)
  } else {
    editText.value = originalText.value
  }
  if (isMindMapInlineEditContext()) {
    clearMindMapPostEditSiblingAnchor()
  }
  releaseMindMapPendingEditIfMine()

  localIsEditing.value = false
  clearEditLock()

  // Emit event for workshop tracking (editing stopped)
  eventBus.emit('node_editor:closed', { nodeId: props.nodeId })

  emit('cancel')
}

function isMindMapInlineEditContext(): boolean {
  return isMindMapDiagramType(diagramStore.type)
}

function isEphemeralOutsideEditTarget(event: Event): boolean {
  const target = event.target
  if (!(target instanceof Element)) return false
  return !!target.closest(
    [
      '.el-notification',
      '.el-message',
      '.el-overlay',
      '.el-message-box',
      '.el-loading-mask',
      '.dark-alert-notification',
    ].join(', ')
  )
}

/**
 * Handle keyboard events
 */
function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey) {
    if (event.isComposing || event.keyCode === 229) return
    // Enter commit is handled in capture phase (attachInputEnterCapture) so the
    // same keydown cannot also trigger canvas-level "add sibling" shortcuts.
    return
  } else if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    cancelEdit()
  } else if (event.key === 'Enter' && event.shiftKey && (event.ctrlKey || event.metaKey)) {
    event.preventDefault()
    event.stopPropagation()
    insertLineBreakAtCaret()
  } else if (event.key === 'Tab') {
    event.preventDefault()
    event.stopPropagation()
    if (tabAddsNestedNode(diagramStore.type)) {
      saveEdit('tab-commit')
      nextTick(() => {
        eventBus.emit('diagram:add_child_requested', {})
      })
      return
    }
    if (isThinkingMapDiagramType(diagramStore.type)) {
      return
    }
    if (isMindMapInlineEditContext()) {
      saveEdit('tab-commit')
      nextTick(() => {
        eventBus.emit('diagram:add_child_requested', {})
      })
      return
    }
    if (props.focusQuestionEditableSplit) {
      const s = props.focusQuestionEditableSplit
      const t = editBody.value.trim()
      const bodyPart = t === '' ? s.defaultSuffix : t
      const draft = s.prefix + bodyPart
      eventBus.emit('node_editor:tab_pressed', {
        nodeId: props.nodeId,
        draftText: draft,
      })
      if (props.syncBaselineOnTab) {
        originalComposed.value = draft
      }
    } else {
      eventBus.emit('node_editor:tab_pressed', {
        nodeId: props.nodeId,
        draftText: editText.value,
      })
      if (props.syncBaselineOnTab) {
        originalText.value = editText.value
      }
    }
  }
}

/**
 * Handle blur (click outside) — pointerdown on the document also commits (see below).
 */
function handleBlur(): void {
  setTimeout(() => {
    if (!localIsEditing.value) return
    if (inputRef.value && document.activeElement === inputRef.value) return
    if (secondaryInputRef.value && document.activeElement === secondaryInputRef.value) return
    // Explain stays disabled until confirm. Refocus instead of saving on that click.
    if (isNodeExplainTriggerTarget(document.activeElement)) {
      focusHtmlControl(activeEditControl())
      return
    }
    if (isVirtualKeyboardChromeElement(document.activeElement)) return
    if (isVirtualKeyboardPanelOpen()) {
      focusHtmlControl(activeEditControl())
      return
    }
    // Post-add / remount: layout write-back steals focus — refocus, don't commit.
    if (isMindMapStickyEditOwner()) {
      const ageMs = Date.now() - mindMapEditOpenedAtMs
      if (ageMs < MIND_MAP_BLUR_SAVE_GRACE_MS) {
        markMindMapInlineEditStage('edit:blur-grace', {
          nodeId: props.nodeId,
          source: 'sticky-open-grace',
          ageMs,
        })
      }
      const stickyControl = activeEditControl()
      if (focusHtmlControl(stickyControl)) {
        selectHtmlControl(stickyControl)
      }
      return
    }
    if (inputRef.value && document.activeElement === inputRef.value) return
    // Fresh open: ignore stolen-focus blur until grace ends (non-sticky paths).
    if (
      isMindMapInlineEditContext() &&
      Date.now() - mindMapEditOpenedAtMs < MIND_MAP_BLUR_SAVE_GRACE_MS
    ) {
      markMindMapInlineEditStage('edit:blur-grace', {
        nodeId: props.nodeId,
        source: 'open-grace',
        ageMs: Date.now() - mindMapEditOpenedAtMs,
      })
      const graceControl = activeEditControl()
      if (focusHtmlControl(graceControl)) {
        selectHtmlControl(graceControl)
      }
      return
    }
    saveEdit('blur-save')
  }, 150)
}

function isEventInsideEditor(event: Event): boolean {
  const root = rootRef.value
  const target = event.target
  if (!root || !(target instanceof Node)) return false
  return root.contains(target)
}

function commitEditOnOutsidePointer(event: Event): void {
  if (!localIsEditing.value) return
  if (isEventInsideEditor(event)) return
  if (isVirtualKeyboardChromeEvent(event)) return
  // Same gesture must not confirm the draft and start node explain.
  if (isNodeExplainTriggerTarget(event.target)) return
  // Keep sticky edit only for toast/overlay focus theft — not canvas clicks.
  if (isMindMapStickyEditOwner() && isEphemeralOutsideEditTarget(event)) {
    return
  }
  // saveEdit owns session/pending release — never clear session first (that
  // flips props.isEditing false, kills local edit, and saveEdit early-returns
  // without node_editor:closed → Enter zombie).
  saveEdit('outside-pointer')
}

function commitEditOnCanvasPaneClick(): void {
  if (!localIsEditing.value) return
  saveEdit('pane-click')
}

function syncDocumentOutsideEditListeners(editing: boolean): void {
  if (editing) {
    document.addEventListener('pointerdown', commitEditOnOutsidePointer, true)
    eventBus.on('canvas:pane_clicked', commitEditOnCanvasPaneClick)
  } else {
    document.removeEventListener('pointerdown', commitEditOnOutsidePointer, true)
    eventBus.off('canvas:pane_clicked', commitEditOnCanvasPaneClick)
  }
}

let inputEnterCaptureHandler: ((event: Event) => void) | null = null
const inputEnterCaptureTargets: Array<HTMLInputElement | HTMLTextAreaElement> = []

function detachInputEnterCapture(): void {
  if (inputEnterCaptureHandler) {
    for (const el of inputEnterCaptureTargets) {
      el.removeEventListener('keydown', inputEnterCaptureHandler, true)
    }
  }
  inputEnterCaptureTargets.length = 0
  inputEnterCaptureHandler = null
}

function attachInputEnterCapture(): void {
  detachInputEnterCapture()
  const targets = [inputRef.value, secondaryInputRef.value].filter(
    (el): el is HTMLInputElement | HTMLTextAreaElement => el != null
  )
  if (targets.length === 0) return

  inputEnterCaptureHandler = (event: Event): void => {
    if (!(event instanceof KeyboardEvent)) return
    if (event.key !== 'Enter' || event.shiftKey) return
    if (event.isComposing || event.keyCode === 229) return

    event.preventDefault()
    event.stopPropagation()
    event.stopImmediatePropagation()

    // Confirm edit only. Canvas Enter (when not editing) adds a sibling;
    // arm the guard so this same keydown cannot also trigger that shortcut.
    armInlineEditEnterGuard()
    saveEdit('enter-commit')
  }

  for (const el of targets) {
    el.addEventListener('keydown', inputEnterCaptureHandler, true)
    inputEnterCaptureTargets.push(el)
  }
}

function syncInputEnterCaptureListener(editing: boolean): void {
  if (editing) {
    void nextTick(() => {
      if (localIsEditing.value) {
        attachInputEnterCapture()
      }
    })
  } else {
    detachInputEnterCapture()
  }
}

watch(localIsEditing, (editing) => {
  syncDocumentOutsideEditListeners(editing)
  syncInputEnterCaptureListener(editing)
})

/**
 * Handle double-click to start editing
 */
function handleDoubleClick(event: MouseEvent): void {
  cancelScheduledLearningSheetPick()
  cancelScheduledDragPracticePick()
  if (props.readonly) return
  event.preventDefault()
  event.stopPropagation()
  startEditing({ line: nodeTextEditLine(event, bilingualEdit.value) })
}

let lastTapTime = 0
let wasMultiTouch = false
/** Slightly loose for slower touch digitizers. */
const DOUBLE_TAP_THRESHOLD = 450

function handleTouchStart(event: TouchEvent): void {
  if (event.touches.length > 1) {
    wasMultiTouch = true
  }
}

function handleTouchEnd(event: TouchEvent): void {
  if (props.readonly || localIsEditing.value) return

  if (wasMultiTouch) {
    if (event.touches.length === 0) {
      wasMultiTouch = false
    }
    lastTapTime = 0
    return
  }

  const now = Date.now()
  if (now - lastTapTime < DOUBLE_TAP_THRESHOLD) {
    // Passive is passive (scroll-friendly); stopPropagation still blocks Vue Flow pan.
    event.stopPropagation()
    lastTapTime = 0
    startEditing()
  } else {
    lastTapTime = now
  }
}

/**
 * Prevent node dragging when clicking on input
 */
function handleMouseDown(event: MouseEvent): void {
  if (localIsEditing.value) {
    event.stopPropagation()
  }
}

// Subscribe to edit request from context menu
const unsubEditRequested = eventBus.on('node:edit_requested', handleEditRequested)

// When user selects an inline recommendation (number key), apply text and exit edit mode
// so we don't overwrite with stale editText on blur
function handleRecommendationApplied(payload: {
  nodeId?: string
  text?: string
  appliedToConnectionId?: string
}): void {
  if (payload?.appliedToConnectionId) {
    if (payload.nodeId !== props.nodeId || !localIsEditing.value) return
    releaseMindMapPendingEditIfMine()
    localIsEditing.value = false
    eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
    emit('cancel')
    return
  }
  if (payload?.nodeId !== props.nodeId || !payload?.text) return
  if (!localIsEditing.value) return
  if (props.focusQuestionEditableSplit) {
    editBody.value = stripConceptMapFocusQuestionPrefix(payload.text)
  } else {
    editText.value = payload.text
    originalText.value = payload.text
  }
  releaseMindMapPendingEditIfMine()
  localIsEditing.value = false
  eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
  emit('cancel')
}
const unsubRecommendationApplied = eventBus.on(
  'inline_recommendation:applied',
  handleRecommendationApplied
)

function insertSnippetAtCaret(snippet: string): boolean {
  const el = inputRef.value
  if (!el || props.readonly) return false
  const split = props.focusQuestionEditableSplit
  const effective = split ? split.prefix + editBody.value : editText.value
  if (
    diagramStore.type &&
    shouldReplaceLabelWithMathInsert(diagramStore.type, props.nodeId, effective)
  ) {
    if (split) {
      editBody.value = snippet
    } else {
      editText.value = snippet
    }
    const lenField = split ? editBody : editText
    nextTick(() => {
      focusHtmlControl(el)
      const len = lenField.value.length
      if (typeof el.setSelectionRange === 'function') {
        el.setSelectionRange(len, len)
      }
      updateInputWidth()
    })
    return true
  }
  const start = el.selectionStart ?? 0
  const end = el.selectionEnd ?? 0
  const cur = split ? editBody.value : editText.value
  const before = cur.slice(0, start)
  const after = cur.slice(end)
  const middle = joinLabelAndMathSnippet(before, snippet)
  let merged = middle + after
  if (merged.length > props.maxLength) {
    merged = merged.slice(0, props.maxLength)
  }
  if (split) {
    editBody.value = merged
  } else {
    editText.value = merged
  }
  const newPos = Math.min(start + (middle.length - before.length), merged.length)
  nextTick(() => {
    focusHtmlControl(el)
    if (typeof el.setSelectionRange === 'function') {
      el.setSelectionRange(newPos, newPos)
    }
    updateInputWidth()
  })
  return true
}

function insertLineBreakAtCaret(): boolean {
  if (props.readonly || !localIsEditing.value || props.focusQuestionEditableSplit) return false

  const wasMultiline = usesMultilineEditControl()
  ensureMultilineEditControl()

  const apply = (): boolean => insertSnippetAtCaret('\n')

  if (!wasMultiline) {
    nextTick(() => {
      nextTick(() => apply())
    })
    return true
  }
  return apply()
}

const INSERT_LINE_BREAK_AFTER_EDIT_MS = 80

function handleInsertLineBreak(payload: { nodeId?: string }): void {
  if (payload?.nodeId !== props.nodeId || props.readonly) return
  if (props.focusQuestionEditableSplit) return

  if (!localIsEditing.value) {
    startEditing()
    nextTick(() => {
      setTimeout(() => {
        const el = inputRef.value
        if (el) {
          const len = props.focusQuestionEditableSplit
            ? editBody.value.length
            : editText.value.length
          el.setSelectionRange(len, len)
        }
        insertLineBreakAtCaret()
      }, INSERT_LINE_BREAK_AFTER_EDIT_MS)
    })
    return
  }
  insertLineBreakAtCaret()
}

function handleNodeEditorInsertText(payload: { nodeId?: string; snippet?: string }): void {
  if (payload?.nodeId !== props.nodeId || !payload.snippet) return
  if (!localIsEditing.value) return
  if (props.readonly) return
  const ok = insertSnippetAtCaret(payload.snippet)
  if (ok) {
    eventBus.emit('node_editor:insert_text_consumed', { nodeId: props.nodeId })
  }
}

const unsubInsertText = eventBus.on('node_editor:insert_text', handleNodeEditorInsertText)
const unsubInsertLineBreak = eventBus.on('node_editor:insert_line_break', handleInsertLineBreak)

function handleNodeEditDenied(payload: { nodeId: string; heldByUsername: string }): void {
  if (payload.nodeId !== props.nodeId || !localIsEditing.value) return
  cancelEdit()
  notifyCollab.warning(t('collab.nodeLocked'))
}

const unsubNodeEditDenied = eventBus.on('workshop:node-edit-denied', handleNodeEditDenied)

// Cleanup on unmount
onUnmounted(() => {
  // Remount during layout write-back must not leave Enter guard wedged.
  if (localIsEditing.value) {
    markMindMapInlineEditStage('edit:unmount-closed', {
      nodeId: props.nodeId,
      pendingId: mindMapPendingEditNodeId.value,
      editingId: mindMapEditingNodeId.value,
    })
    localIsEditing.value = false
    clearEditLock()
    eventBus.emit('node_editor:closed', { nodeId: props.nodeId })
    markMindMapInlineEditStage('edit:closed', {
      nodeId: props.nodeId,
      source: 'unmount',
    })
  }
  syncDocumentOutsideEditListeners(false)
  detachInputEnterCapture()
  unsubEditRequested()
  unsubRecommendationApplied()
  unsubInsertText()
  unsubInsertLineBreak()
  unsubNodeEditDenied()
})
</script>

<template>
  <div
    ref="rootRef"
    class="inline-editable-text"
    :class="[
      rootAlignClass,
      {
        'inline-editable-text--full-width': fullWidth,
        'inline-editable-text--image': hasNodeImage,
        'inline-editable-text--bilingual':
          bilingualSecondary || (localIsEditing && editLine === 'secondary'),
        'learning-sheet-blanked': learningSheetBlanked,
        'training-drag-blanked': trainingDragBlanked,
        'drag-practice-blanked': dragPracticeBlanked,
      },
    ]"
    @dblclick="handleDoubleClick"
    @touchstart.passive="handleTouchStart"
    @touchend.passive="handleTouchEnd"
    @mousedown="handleMouseDown"
  >
    <span
      v-if="trainingDragMark !== null"
      class="training-drag-mark"
      :class="trainingDragMark ? 'is-ok' : 'is-bad'"
      aria-hidden="true"
      >{{ trainingDragMark ? '✓' : '✕' }}</span
    >
    <span
      v-if="dragPracticeBlanked"
      class="drag-practice-blank-mark"
      aria-hidden="true"
      >?</span
    >
    <MindMapNodeAdornments
      v-if="showThinkingMapAdornments"
      :node-id="nodeId"
      omit-icon
    />
    <!-- Hidden span for measuring text width (autoWrap uses measureSample for live IME draft) -->
    <span
      v-if="localIsEditing"
      ref="measureRef"
      class="inline-edit-measure"
      :style="{
        fontSize: 'inherit',
        fontFamily: 'inherit',
        fontWeight: 'inherit',
        fontStyle: 'inherit',
        letterSpacing: 'inherit',
        visibility: 'hidden',
        position: 'absolute',
        whiteSpace: 'pre',
        top: '-9999px',
        left: '-9999px',
        padding: '2px 4px',
      }"
    >
      {{
        autoWrap
          ? measureSample
          : (focusQuestionEditableSplit && localIsEditing
              ? editBody || focusQuestionEditableSplit.defaultSuffix
              : editText) || 'M'
      }}
    </span>

    <!-- Edit mode: show input with ghost text -->
    <div
      v-if="localIsEditing"
      ref="wrapperRef"
      class="inline-edit-wrapper"
      :class="{ 'inline-edit-wrapper--auto-wrap': autoWrap }"
      :style="wrapperStyle"
    >
      <div
        v-if="editLine === 'secondary'"
        class="inline-edit-container"
      >
        <span class="inline-edit-plain">{{ text }}</span>
      </div>
      <div
        v-else-if="focusQuestionEditableSplit"
        class="inline-edit-container inline-edit-container--focus-question"
      >
        <span
          class="inline-edit-focus-question-prefix"
          aria-hidden="true"
          >{{ liveFocusQuestionPrefix || focusQuestionEditableSplit.prefix }}</span
        >
        <input
          :id="fieldHtmlId"
          ref="inputRef"
          v-model="editBody"
          dir="auto"
          type="text"
          class="inline-edit-input"
          :class="{ 'whitespace-nowrap': noWrap || shouldPreventWrap }"
          :style="inputStyle"
          :name="fieldHtmlId"
          :placeholder="focusQuestionEditableSplit.defaultSuffix"
          :aria-label="fieldAriaLabel"
          :maxlength="maxLength"
          @keydown="handleKeydown"
          @blur="handleBlur"
          @mousedown.stop
          @click.stop
        />
      </div>
      <div
        v-else
        class="inline-edit-container"
      >
        <textarea
          v-if="usesMultilineEditControl()"
          :id="fieldHtmlId"
          ref="inputRef"
          v-model="editText"
          dir="auto"
          class="inline-edit-input"
          :class="{
            'whitespace-nowrap': !autoWrap && (noWrap || shouldPreventWrap),
            'inline-edit-input--auto-wrap': autoWrap && editUsesMultilineControl,
          }"
          :style="inputStyle"
          :name="fieldHtmlId"
          :placeholder="resolvedPlaceholder"
          :aria-label="fieldAriaLabel"
          :maxlength="maxLength"
          :rows="autoWrap ? 1 : 2"
          @keydown="handleKeydown"
          @blur="handleBlur"
          @input="handleEditInputResize"
          @compositionstart="handleCompositionStart"
          @compositionupdate="handleEditInputResize"
          @compositionend="handleCompositionEnd"
          @mousedown.stop
          @click.stop
        />
        <template v-else>
          <input
            :id="fieldHtmlId"
            ref="inputRef"
            v-model="editText"
            dir="auto"
            type="text"
            class="inline-edit-input"
            :class="{
              'whitespace-nowrap': noWrap || shouldPreventWrap || autoWrap,
            }"
            :style="inputStyle"
            :name="fieldHtmlId"
            :placeholder="resolvedPlaceholder"
            :aria-label="fieldAriaLabel"
            :maxlength="maxLength"
            @keydown="handleKeydown"
            @blur="handleBlur"
            @input="handleEditInputResize"
            @compositionstart="handleCompositionStart"
            @compositionupdate="handleEditInputResize"
            @compositionend="handleCompositionEnd"
            @mousedown.stop
            @click.stop
          />
        </template>
      </div>
      <input
        v-if="editLine === 'secondary'"
        ref="secondaryInputRef"
        v-model="editSecondary"
        dir="auto"
        type="text"
        class="bilingual-node-secondary-input"
        :style="secondaryMaxWidth ? { maxWidth: secondaryMaxWidth } : undefined"
        @keydown.escape.stop.prevent="cancelEdit"
        @blur="handleBlur"
        @mousedown.stop
        @click.stop
      />
      <div
        v-else-if="bilingualSecondary"
        class="bilingual-node-secondary"
        :style="secondaryMaxWidth ? { maxWidth: secondaryMaxWidth } : undefined"
      >
        {{ bilingualSecondary }}
      </div>
    </div>

    <!-- Display mode: use div so markdown `<p>` + KaTeX stay inside `.diagram-node-md` (invalid inside span). -->
    <div
      v-else
      ref="displayRef"
      dir="auto"
      class="inline-edit-display"
      :class="[
        textClass,
        isDisplayPlaceholder ? 'inline-edit-placeholder-display' : '',
        fullWidth && textAlign === 'center' ? 'inline-edit-display--center-block' : '',
        centerBlockInCircle ? 'inline-edit-display--center-in-circle' : '',
        noWrap
          ? 'whitespace-nowrap'
          : truncate
            ? 'truncate-text'
            : shouldPreventWrap
              ? 'whitespace-nowrap'
              : 'inline-edit-display--wrap',
      ]"
      :style="{
        maxWidth: maxWidth,
        width: stretchesToFillWidth ? '100%' : undefined,
        textAlign: textAlign,
        ...displayDecorationStyle,
      }"
      :title="truncate ? text : undefined"
    >
      <template v-if="showMutedTailSplit && mutedTailSplit">
        <span>{{ mutedTailSplit.prefix }}</span>
        <span class="inline-edit-muted-suffix">{{ mutedTailSplit.suffix }}</span>
      </template>
      <template v-else-if="isFocusQuestionSplitMode && focusQuestionEditableSplit">
        <span
          class="inline-edit-focus-question-prefix"
          aria-hidden="true"
          >{{
            focusQuestionEditableSplit.body
              ? focusQuestionEditableSplit.prefix
              : focusQuestionEditableSplit.prefix.replace(/[：:]\s*$/, '')
          }}</span
        >
        <span
          v-if="focusQuestionEditableSplit.body"
          :class="
            focusQuestionEditableSplit.body === focusQuestionEditableSplit.defaultSuffix
              ? 'inline-edit-muted-suffix'
              : ''
          "
          >{{ focusQuestionEditableSplit.body }}</span
        >
      </template>
      <!-- eslint-disable vue/no-v-html -- Sanitized via useMarkdown + DOMPurify (KaTeX HTML allowlist) -->
      <div
        v-else-if="markdownDisplayEnabled && needsRichMarkdown"
        class="diagram-node-md inline-block min-w-0 max-w-full text-inherit"
        :style="displayDecorationStyle"
        v-html="displayMarkdownHtml"
      />
      <template v-else>
        <span
          class="inline-edit-plain"
          :class="{ 'inline-edit-plain--whitespace': isWhitespaceOnlyNodeText(text) }"
          >{{ displayLabel }}</span
        >
      </template>
      <div
        v-if="
          bilingualSecondary &&
          (!dragPracticePlacedLabel || dragPracticePlacedLabel === text.trim())
        "
        class="bilingual-node-secondary"
        :style="secondaryMaxWidth ? { maxWidth: secondaryMaxWidth } : undefined"
      >
        {{ bilingualSecondary }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.inline-editable-text--bilingual {
  flex-direction: column;
  align-items: center;
}

.inline-editable-text--bilingual .inline-edit-display,
.inline-editable-text--bilingual .inline-edit-wrapper {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  width: max-content;
  max-width: 100%;
}

.inline-editable-text--align-right.inline-editable-text--bilingual .inline-edit-display,
.inline-editable-text--align-right.inline-editable-text--bilingual .inline-edit-wrapper {
  align-items: flex-end;
}

.inline-editable-text--align-left.inline-editable-text--bilingual .inline-edit-display,
.inline-editable-text--align-left.inline-editable-text--bilingual .inline-edit-wrapper {
  align-items: flex-start;
}

.bilingual-node-secondary,
.bilingual-node-secondary-input {
  font-size: 0.75em;
  line-height: 1.2;
  font-weight: 400;
  opacity: 0.7;
  max-width: 100%;
  text-align: center;
}

.inline-editable-text--align-right .bilingual-node-secondary,
.inline-editable-text--align-right .bilingual-node-secondary-input {
  text-align: right;
}

.inline-editable-text--align-left .bilingual-node-secondary,
.inline-editable-text--align-left .bilingual-node-secondary-input {
  text-align: left;
}

.bilingual-node-secondary-input {
  border: none;
  background: transparent;
  color: inherit;
  padding: 0;
  margin: 0;
  outline: none;
  width: 100%;
}

.inline-editable-text {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: fit-content;
  max-width: 100%;
  min-height: 1.5em;
  position: relative;
  /* CJK webfonts often ship one weight. Ask the browser to faux-bold and oblique. */
  font-synthesis: weight style;
}

.inline-editable-text--full-width {
  width: 100%;
}
.training-drag-blanked :deep(.inline-edit-display),
.training-drag-blanked .inline-edit-display {
  visibility: hidden;
}
.drag-practice-blanked {
  position: relative;
}
.drag-practice-blanked :deep(.inline-edit-display),
.drag-practice-blanked .inline-edit-display {
  visibility: hidden;
}
/* Dash the node shape's own border, not a second box around the label. */
:global(.branch-node:has(.drag-practice-blanked)),
:global(.flow-node:has(.drag-practice-blanked)),
:global(.flow-substep-node:has(.drag-practice-blanked)),
:global(.circle-node:has(.drag-practice-blanked)),
:global(.brace-node:has(.drag-practice-blanked)),
:global(.concept-node:has(.drag-practice-blanked)),
:global(.topic-node:has(.drag-practice-blanked)) {
  border-style: dashed !important;
}
:global(.mind-map-underline-node:has(.drag-practice-blanked) .mind-map-underline-line) {
  height: 0 !important;
  background: transparent !important;
  border-bottom: 2px dashed currentColor;
}
.drag-practice-blank-mark {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: grid;
  place-items: center;
  color: color-mix(in srgb, currentColor 55%, transparent);
  font-size: 1.15em;
  font-weight: 700;
  line-height: 1;
  pointer-events: none;
}
.training-drag-mark {
  position: absolute;
  top: -0.35rem;
  right: -0.35rem;
  z-index: 2;
  display: grid;
  width: 1.15rem;
  height: 1.15rem;
  place-items: center;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 800;
  line-height: 1;
}
.training-drag-mark.is-ok {
  background: #d1fae5;
  color: #047857;
}
.training-drag-mark.is-bad {
  background: #fee2e2;
  color: #b91c1c;
}

.inline-editable-text--image {
  flex-direction: column;
  align-items: center;
  flex-shrink: 0;
  width: max-content;
  max-width: none;
}

.inline-editable-text--align-left {
  justify-content: flex-start;
}

.inline-editable-text--align-right {
  justify-content: flex-end;
}

.inline-editable-text--align-center {
  justify-content: center;
}

.inline-edit-wrapper {
  position: relative;
  display: inline-block;
  max-width: 100%;
  overflow: visible; /* Allow text to be visible while typing */
  min-width: fit-content; /* Allow wrapper to expand with content */
}

.inline-edit-wrapper--auto-wrap {
  min-width: 0;
  flex-shrink: 0;
}

.inline-edit-container {
  position: relative;
  display: inline-block;
  width: 100%; /* Use full wrapper width */
  max-width: 100%;
}

.inline-edit-container--focus-question {
  display: inline-flex;
  flex-direction: row;
  flex-wrap: nowrap;
  align-items: center;
  justify-content: center;
  gap: 2px;
  width: auto;
  max-width: 100%;
}

.inline-edit-focus-question-prefix {
  user-select: none;
  flex-shrink: 0;
  cursor: default;
  pointer-events: none;
}

.inline-edit-input {
  background: transparent;
  border: none;
  outline: none;
  font: inherit;
  color: inherit;
  text-decoration: inherit;
  padding: 2px 4px;
  margin: -2px -4px;
  border-radius: 4px;
  box-shadow: none;
  width: 100%;
  min-width: 20px;
  max-width: 100%; /* Respect wrapper width, which respects maxWidth prop */
  resize: none;
  position: relative;
  z-index: 2;
  box-sizing: border-box;
  overflow: visible; /* Allow text to be visible */
  /* Override parent node's select-none so text can be selected when editing */
  user-select: text;
}

.inline-edit-input::selection {
  background: var(--mg-primary, #3b82f6);
  color: white;
}

.inline-edit-container--focus-question .inline-edit-input::placeholder {
  color: currentColor;
  opacity: 0.65;
}

.inline-edit-input:focus {
  box-shadow: none;
  background: transparent;
}

/* Dark mode support */
:root.dark .inline-edit-input:focus {
  background: transparent;
}

.inline-edit-display {
  display: inline-block;
  max-width: 100%;
  box-sizing: border-box;
  vertical-align: middle;
  cursor: text;
  user-select: none;
  line-height: 1.4;
}

.inline-edit-plain {
  /* The display box paints the line. A second decoration on this span doubles it. */
  text-decoration: none;
}

.inline-edit-plain--whitespace {
  white-space: pre;
}

.inline-edit-muted-suffix {
  color: rgb(163 163 163);
}

.inline-edit-placeholder-display,
.inline-edit-placeholder-display .inline-edit-plain,
.inline-edit-placeholder-display.diagram-node-md,
.inline-edit-placeholder-display.diagram-node-md :deep(*) {
  color: rgb(107 114 128 / 0.55);
}

:root.dark .inline-edit-muted-suffix {
  color: rgb(115 115 115);
}

:root.dark .inline-edit-placeholder-display,
:root.dark .inline-edit-placeholder-display .inline-edit-plain,
:root.dark .inline-edit-placeholder-display.diagram-node-md,
:root.dark .inline-edit-placeholder-display.diagram-node-md :deep(*) {
  color: rgb(156 163 175 / 0.5);
}

/* Center text in full width (circle/bubble topic) so text is visually centered in the circle */
.inline-edit-display--center-block {
  display: block;
  width: 100%;
  box-sizing: border-box;
}

/* Circle/bubble topic: block width = content width, parent flex centers it; no asymmetric padding */
.inline-edit-display--center-in-circle {
  display: block;
  width: fit-content;
  max-width: 100%;
  margin: 0 auto;
  padding-left: 0;
  padding-right: 0;
  box-sizing: border-box;
}

/* Wrap mode: matches measurement element for consistent layout.
   word-break:normal keeps Latin words intact and lets CJK break between characters naturally.
   overflow-wrap:break-word only splits a word when it alone exceeds the line.
   line-break:auto applies language-aware rules (e.g. CJK punctuation kinsoku).
   text-wrap:balance evens short labels so the last line is not a single CJK glyph.
   Declared after white-space so the balance style is not reset. */
.inline-edit-display--wrap {
  white-space: pre-wrap;
  word-break: normal;
  overflow-wrap: break-word;
  line-break: auto;
  text-wrap: balance;
}

/* Truncate mode: single line with ellipsis */
.truncate-text {
  display: block;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Textarea specific styles */
textarea.inline-edit-input {
  min-height: 2.5em;
  line-height: 1.4;
}

textarea.inline-edit-input--auto-wrap {
  /* Match display metrics — avoid the extra UA/textarea padding that shifts glyphs up. */
  min-height: 0;
  padding: 0;
  margin: 0;
  line-height: 1.4;
  white-space: pre-wrap;
  word-break: normal;
  overflow-wrap: break-word;
  line-break: auto;
  text-wrap: balance;
  overflow: hidden;
  resize: none;
  field-sizing: content;
  vertical-align: middle;
}
</style>

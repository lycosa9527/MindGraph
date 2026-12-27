<script setup lang="ts">
/**
 * Draggable tabbed remote for the new canvas. Teachers on a 110" IFP can
 * keep common tools next to where they stand instead of reaching the ribbon.
 */
import { type Component, computed } from 'vue'

import {
  ArrowDownUp,
  BookMarked,
  Bot,
  Download,
  FileText,
  Folder,
  GitBranch,
  GraduationCap,
  GripHorizontal,
  Hand,
  LayoutGrid,
  Lightbulb,
  Maximize2,
  MessageSquare,
  Minus,
  MonitorPlay,
  Move,
  Paintbrush,
  Palette,
  Plus,
  RotateCcw,
  RotateCw,
  Save,
  School,
  Share2,
  Sparkles,
  Trash2,
  Upload,
  X,
} from '@lucide/vue'

import MindMapClassroomRemoteTopics from '@/canvas-ribbon/MindMapClassroomRemoteTopics.vue'
import MindMapRibbonAiMark from '@/canvas-ribbon/MindMapRibbonAiMark.vue'
import { type DiagramInsertGlyph, diagramInsertActions } from '@/canvas-ribbon/diagramInsertActions'
import { diagramRibbonCapabilities } from '@/canvas-ribbon/diagramRibbonCapabilities'
import {
  CLASSROOM_REMOTE_TABS,
  CLASSROOM_REMOTE_TAB_LABEL_KEYS,
  type ClassroomRemoteTabId,
} from '@/canvas-ribbon/mindMapClassroomRemoteTypes'
import { mindMapRibbonTabLabelKey } from '@/canvas-ribbon/mindMapRibbonTypes'
import { useMindMapRibbonActions } from '@/canvas-ribbon/useMindMapRibbonActions'
import MindMapInsertNodeIcon from '@/components/canvas/MindMapInsertNodeIcon.vue'
import I18nText from '@/components/common/I18nText.vue'
import {
  useClassroomRemotePosition,
  useClassroomRemoteVisibility,
} from '@/composables/canvas/useClassroomRemotePosition'
import { useCanvasToolbarFormatting } from '@/composables/canvasToolbar/useCanvasToolbarFormatting'
import { useMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useDiagramSourceLock } from '@/composables/mindMap/useDiagramSourceLock'
import { docSummaryLiteIntent } from '@/composables/mindMap/useDocSummaryLiteSaveAndGenerate'
import { openDragPractice } from '@/composables/mindMap/useDragPractice'
import { useMindMapV2Chrome } from '@/composables/mindMap/useMindMapV2Chrome'
import { useMindMateBranding } from '@/composables/mindmate/useMindMateBranding'
import { DOC_SUMMARY_LITE_UI } from '@/config/docSummaryLite'
import { useAuthStore, useMindClassroomStore } from '@/stores'
import { useLearningAssignmentCanvasStore } from '@/stores/learningAssignmentCanvas'
import { isTeacherOffline } from '@/teacher/runtime'
import { retainEditOnExplainPointer } from '@/utils/nodeExplainTrigger'

import './mindMapClassroomRemote.css'

type RemoteTool = {
  id: string
  labelKey: string
  /** Pre-resolved label (overrides labelKey in chrome). */
  label?: string
  testid?: string
  insertKind?: DiagramInsertGlyph
  icon?: Component
  active?: boolean
  dimmed?: boolean
  disabled?: boolean
  danger?: boolean
  run: () => void
}

const props = withDefaults(
  defineProps<{
    zoom?: number | null
    handToolActive?: boolean
  }>(),
  {
    zoom: null,
    handToolActive: false,
  }
)

const diagramStore = useDiagramSession()
const mindMapV2 = useMindMapV2Chrome()
const caps = computed(() => diagramRibbonCapabilities(diagramStore.type, mindMapV2.value))

const { t } = useLanguage()
const authStore = useAuthStore()
const { displayName: mindMateDisplayName, hasCustomAgentName } = useMindMateBranding()
const mindMateLabel = computed(() =>
  hasCustomAgentName.value ? `${mindMateDisplayName.value} AI` : t('canvas.ribbon.mindMate')
)
const notify = useNotifications()
const ribbon = useMindMapRibbonActions()
const classroomStore = useMindClassroomStore()
const { aiBlockedByCollab, notifyCollabGuestAiBlocked } = useCollabGuestAiGate()
const lsCanvas = useLearningAssignmentCanvasStore()
const { formatBrushActive, formatBrushLocked, handleFormatBrush } = useCanvasToolbarFormatting()
const { activeTool, handleToolSelect, openTool } = useMindMapSideToolbarState()
const sourceLock = useDiagramSourceLock()
const position = useClassroomRemotePosition()
const { setHidden: setClassroomRemoteHidden } = useClassroomRemoteVisibility()

const zoomPercent = computed(() => (props.zoom != null ? Math.round(props.zoom * 100) : 100))

const TAB_ICONS: Record<Exclude<ClassroomRemoteTabId, 'ai'>, Component> = {
  view: Move,
  topics: BookMarked,
  edit: Palette,
  teaching: GraduationCap,
  file: Folder,
}

function requireSelection(run: () => void): void {
  if (ribbon.hasSelection) {
    run()
    return
  }
  notify.warningKey('canvas.toolbar.selectNodesFirst')
}

function runGuestAi(run: () => void): void {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  run()
}

function onFormatPainter(): void {
  if (formatBrushActive.value) {
    handleFormatBrush()
    return
  }
  requireSelection(handleFormatBrush)
}

function onFormatPainterDblClick(): void {
  if (formatBrushActive.value) {
    handleFormatBrush({ lock: true })
    return
  }
  requireSelection(() => handleFormatBrush({ lock: true }))
}

function openDocGenerate(): void {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  if (sourceLock.isLocked('doc')) {
    sourceLock.notifyLocked()
    return
  }
  docSummaryLiteIntent.value = 'doc'
  openTool('document_summary')
  eventBus.emit('mindmap:doc_summary_tab', { tab: DOC_SUMMARY_LITE_UI ? 'file' : 'document' })
}

const viewTools = computed<RemoteTool[]>(() => [
  {
    id: 'hand',
    labelKey: 'canvas.zoomControls.hand',
    testid: 'mindmap-classroom-remote-hand-tool',
    icon: Hand,
    active: props.handToolActive,
    run: () => ribbon.toggleHand(!props.handToolActive),
  },
  {
    id: 'zoom-out',
    labelKey: 'editor.zoomOut',
    testid: 'mindmap-classroom-remote-zoom-out',
    icon: Minus,
    run: () => ribbon.zoomOut(),
  },
  {
    id: 'zoom-in',
    labelKey: 'editor.zoomIn',
    testid: 'mindmap-classroom-remote-zoom-in',
    icon: Plus,
    run: () => ribbon.zoomIn(),
  },
  {
    id: 'fit',
    labelKey: 'canvas.zoomControls.fitCanvas',
    testid: 'mindmap-classroom-remote-fit-view',
    icon: Maximize2,
    run: () => ribbon.fitToScreen(),
  },
  {
    id: 'present',
    labelKey: 'canvas.zoomControls.presentationMode',
    testid: 'mindmap-classroom-remote-presentation',
    icon: MonitorPlay,
    run: () => ribbon.startPresentation(),
  },
])

const editTools = computed<RemoteTool[]>(() => [
  {
    id: 'undo',
    labelKey: 'canvas.toolbar.undo',
    icon: RotateCcw,
    disabled: !ribbon.canUndo,
    run: () => ribbon.undo(),
  },
  {
    id: 'redo',
    labelKey: 'canvas.toolbar.redo',
    icon: RotateCw,
    disabled: !ribbon.canRedo,
    run: () => ribbon.redo(),
  },
  ...diagramInsertActions(diagramStore.type).map((action) => ({
    id: action.id,
    labelKey: action.labelKey,
    insertKind: action.insertKind,
    icon: action.insertKind ? undefined : Plus,
    dimmed: action.needsSelection && !ribbon.hasSelection,
    run: () => ribbon.runDiagramInsert(action.id),
  })),
  ...(caps.value.flowSubstepArrangement
    ? [
        {
          id: 'flow-structure',
          labelKey: 'canvas.toolbar.flowStructureVertical',
          icon: ArrowDownUp,
          run: () => {
            const mode = ribbon.flowStructureMode
            ribbon.setFlowStructureMode(mode === 'vertical' ? 'row' : 'vertical')
          },
        },
      ]
    : []),
  {
    id: 'delete',
    labelKey: 'canvas.toolbar.deleteNode',
    icon: Trash2,
    dimmed: !ribbon.hasSelection,
    danger: true,
    run: () => requireSelection(() => ribbon.handleDeleteNode()),
  },
  {
    id: 'painter',
    labelKey: 'canvas.classroomRemote.formatPainter',
    icon: Paintbrush,
    active: formatBrushActive.value,
    dimmed: !ribbon.hasSelection && !formatBrushActive.value,
    run: onFormatPainter,
  },
])

const aiTools = computed<RemoteTool[]>(() => [
  ...(caps.value.conceptMap
    ? []
    : [
        {
          id: 'topic',
          labelKey: 'canvas.ribbon.topicGenerate',
          icon: Sparkles,
          dimmed: aiBlockedByCollab.value,
          run: () => runGuestAi(() => ribbon.handleAIGenerate()),
        },
      ]),
  ...(caps.value.docGenerate
    ? [
        {
          id: 'doc',
          labelKey: 'canvas.ribbon.docGenerate',
          icon: FileText,
          dimmed: aiBlockedByCollab.value || sourceLock.isLocked('doc'),
          active: activeTool.value === 'document_summary',
          run: openDocGenerate,
        },
      ]
    : []),
  ...(caps.value.waterfall
    ? [
        {
          id: 'waterfall',
          labelKey: 'canvas.mindMapSideToolbar.waterfall',
          icon: LayoutGrid,
          dimmed: aiBlockedByCollab.value,
          active:
            caps.value.thinkingMapChrome || caps.value.conceptMap
              ? ribbon.isDiagramBrainstormOpen
              : activeTool.value === 'waterfall',
          run: () => runGuestAi(() => handleToolSelect('waterfall')),
        },
      ]
    : []),
  ...(caps.value.oneSentence
    ? [
        {
          id: 'one-sentence',
          labelKey: 'canvas.mindMapSideToolbar.oneSentence',
          icon: MessageSquare,
          dimmed: aiBlockedByCollab.value,
          active: activeTool.value === 'one_sentence',
          run: () => runGuestAi(() => ribbon.openSideTool('one_sentence')),
        },
      ]
    : []),
  ...(caps.value.subgraph
    ? [
        {
          id: 'subgraph',
          labelKey: 'canvas.floatingToolbar.aiSubgraph',
          icon: GitBranch,
          dimmed: aiBlockedByCollab.value || !ribbon.hasSelection,
          run: () => runGuestAi(() => requireSelection(() => ribbon.requestAiSubgraph())),
        },
      ]
    : []),
])

const teachingTools = computed<RemoteTool[]>(() => [
  ...(lsCanvas.showLearningSheet
    ? [
        {
          id: 'learning-sheet',
          labelKey: 'canvas.mindMapSideToolbar.learningSheet',
          icon: GraduationCap,
          dimmed: aiBlockedByCollab.value,
          active:
            activeTool.value === 'learning_sheet' ||
            ribbon.learningSheet.isPickActive ||
            ribbon.learningSheet.isLearningSheetActive,
          run: () => ribbon.openSideTool('learning_sheet'),
        },
      ]
    : []),
  {
    id: 'worksheet',
    labelKey: 'canvas.ribbon.makeLearningSheet',
    icon: FileText,
    run: () => ribbon.requestWorksheetText(true),
  },
  ...(lsCanvas.showLearningSheet
    ? [
        {
          id: 'drag-practice',
          labelKey: 'canvas.dragPractice.toolbar',
          icon: GripHorizontal,
          dimmed: aiBlockedByCollab.value,
          run: () => {
            if (aiBlockedByCollab.value) return
            openDragPractice()
          },
        },
      ]
    : []),
  {
    id: 'explain',
    labelKey: 'canvas.floatingToolbar.explain',
    icon: Lightbulb,
    dimmed: aiBlockedByCollab.value || !ribbon.hasSelection || ribbon.explainLockedUntilConfirm,
    run: () => runGuestAi(() => requireSelection(() => ribbon.requestExplainNode())),
  },
  {
    id: 'classroom',
    labelKey: 'canvas.mindMapSideToolbar.mindClassroom',
    icon: School,
    run: () => classroomStore.openModal(),
  },
  {
    id: 'mindmate',
    labelKey: 'canvas.ribbon.mindMate',
    label: mindMateLabel.value,
    icon: Bot,
    active: ribbon.isMindmateOpen,
    run: () => ribbon.toggleMindmate(),
  },
])

const fileTools = computed<RemoteTool[]>(() => [
  {
    id: 'save',
    labelKey: 'common.save',
    icon: Save,
    run: () => ribbon.requestSave(),
  },
  {
    id: 'import',
    labelKey: 'canvas.toolbar.import',
    icon: Upload,
    run: () => ribbon.importMg(),
  },
  {
    id: 'export',
    labelKey: 'canvas.toolbar.export',
    icon: Download,
    run: () => ribbon.exportPng(),
  },
  {
    id: 'share',
    labelKey: 'canvas.share.button',
    icon: Share2,
    run: () => eventBus.emit('canvas:share_requested', {}),
  },
  {
    id: 'reset',
    labelKey: 'canvas.topBar.resetCanvas',
    icon: RotateCcw,
    run: () => {
      void ribbon.resetTemplate()
    },
  },
])

const teacherOffline = isTeacherOffline()
const remoteTabs = computed(() =>
  teacherOffline ? CLASSROOM_REMOTE_TABS.filter((tab) => tab !== 'ai') : CLASSROOM_REMOTE_TABS
)
const visibleTeachingTools = computed(() => {
  if (!teacherOffline) {
    return teachingTools.value
  }
  const hidden = new Set(['explain', 'mindmate', 'worksheet', 'classroom'])
  return teachingTools.value.filter((tool) => !hidden.has(tool.id))
})

const activeTools = computed(() => {
  switch (position.activeTab.value) {
    case 'edit':
      return editTools.value
    case 'ai':
      return teacherOffline ? viewTools.value : aiTools.value
    case 'teaching':
      return visibleTeachingTools.value
    case 'file':
      return fileTools.value
    default:
      return viewTools.value
  }
})

function remoteTabLabelKey(tab: ClassroomRemoteTabId): string {
  if (tab === 'teaching') {
    return mindMapRibbonTabLabelKey('teaching', authStore.user?.role)
  }
  return CLASSROOM_REMOTE_TAB_LABEL_KEYS[tab]
}

function tabIcon(tab: ClassroomRemoteTabId): Component | undefined {
  return tab === 'ai' ? undefined : TAB_ICONS[tab]
}

function onRemoteToolPointerDown(tool: RemoteTool, event: PointerEvent): void {
  if (tool.id !== 'explain') return
  retainEditOnExplainPointer(event, ribbon.explainLockedUntilConfirm)
}

function runTool(tool: RemoteTool): void {
  if (tool.disabled) return
  tool.run()
}

function onSelectTab(tab: ClassroomRemoteTabId): void {
  position.setActiveTab(tab)
}

function onClose(): void {
  setClassroomRemoteHidden(true)
}
</script>

<template>
  <aside
    class="mm-remote"
    :class="{ 'is-dragging': position.dragging.value, 'is-resizing': position.resizing.value }"
    :style="{
      left: `${position.left.value}px`,
      top: `${position.top.value}px`,
      width: `${position.width.value}px`,
      height: `${position.height.value}px`,
    }"
    role="toolbar"
    :aria-label="t('canvas.classroomRemote.ariaLabel')"
    data-testid="mindmap-classroom-remote"
    @pointerdown.stop
  >
    <div
      class="mm-remote__handle"
      :title="t('canvas.classroomRemote.resetPosition')"
      data-testid="mindmap-classroom-remote-handle"
      @pointerdown="position.onHandlePointerDown"
      @pointermove="position.onHandlePointerMove"
      @pointerup="position.onHandlePointerUp"
      @pointercancel="position.onHandlePointerUp"
      @dblclick="position.resetToDefault"
    >
      <span
        class="mm-remote__grip"
        aria-hidden="true"
      >
        <span /><span /><span /><span />
      </span>
      <span class="mm-remote__title">
        <I18nText
          k="canvas.classroomRemote.ariaLabel"
          dense
        />
      </span>
      <button
        type="button"
        class="mm-remote__close"
        data-testid="mindmap-classroom-remote-close"
        :title="t('common.close')"
        :aria-label="t('common.close')"
        @pointerdown.stop
        @click.stop="onClose"
      >
        <X
          class="h-4 w-4"
          :stroke-width="2.2"
        />
      </button>
    </div>

    <div
      class="mm-remote__tabs"
      role="tablist"
    >
      <button
        v-for="tab in remoteTabs"
        :key="tab"
        type="button"
        class="mm-remote__tab"
        role="tab"
        :class="{ 'is-active': position.activeTab.value === tab }"
        :aria-selected="position.activeTab.value === tab"
        :data-testid="`mindmap-classroom-remote-tab-${tab}`"
        :title="t(remoteTabLabelKey(tab))"
        @click="onSelectTab(tab)"
      >
        <MindMapRibbonAiMark v-if="tab === 'ai'" />
        <component
          :is="tabIcon(tab)"
          v-else
          class="h-3.5 w-3.5"
          :stroke-width="2.2"
        />
        <span class="mm-remote__tab-label">
          <I18nText
            :k="remoteTabLabelKey(tab)"
            dense
          />
        </span>
      </button>
    </div>

    <div class="mm-remote__body">
      <MindMapClassroomRemoteTopics v-if="position.activeTab.value === 'topics'" />
      <div
        v-if="position.activeTab.value === 'view'"
        class="mm-remote__zoom"
        data-testid="mindmap-classroom-remote-zoom-percent"
      >
        {{ zoomPercent }}%
      </div>
      <div
        v-if="position.activeTab.value !== 'topics'"
        class="mm-remote__grid"
        role="group"
      >
        <button
          v-for="tool in activeTools"
          :key="tool.id"
          type="button"
          class="mm-remote__tool"
          :class="{
            'is-active': tool.active,
            'is-dimmed': tool.dimmed,
            'is-danger': tool.danger,
            'is-locked': tool.id === 'painter' && formatBrushLocked,
          }"
          :disabled="tool.disabled"
          :data-node-explain-trigger="tool.id === 'explain' ? '' : undefined"
          :data-testid="tool.testid"
          :title="
            tool.id === 'explain' && ribbon.explainLockedUntilConfirm
              ? t('canvas.floatingToolbar.explainNeedsConfirm')
              : undefined
          "
          :aria-label="
            tool.id === 'explain' && ribbon.explainLockedUntilConfirm
              ? t('canvas.floatingToolbar.explainNeedsConfirm')
              : tool.label || t(tool.labelKey)
          "
          :aria-pressed="tool.active"
          @pointerdown="onRemoteToolPointerDown(tool, $event)"
          @click="runTool(tool)"
          @dblclick.prevent="tool.id === 'painter' ? onFormatPainterDblClick() : undefined"
        >
          <MindMapInsertNodeIcon
            v-if="tool.insertKind"
            class="mm-remote__glyph"
            :kind="tool.insertKind"
          />
          <component
            :is="tool.icon"
            v-else-if="tool.icon"
            class="mm-remote__glyph"
            :stroke-width="2"
          />
          <span class="mm-remote__label">
            <template v-if="tool.label">{{ tool.label }}</template>
            <I18nText
              v-else
              :k="tool.labelKey"
              dense
            />
          </span>
        </button>
      </div>
    </div>

    <button
      type="button"
      class="mm-remote__resize"
      data-testid="mindmap-classroom-remote-resize"
      :aria-label="t('canvas.classroomRemote.resize')"
      @pointerdown="position.onResizePointerDown"
      @pointermove="position.onResizePointerMove"
      @pointerup="position.onResizePointerUp"
      @pointercancel="position.onResizePointerUp"
    />
  </aside>
</template>

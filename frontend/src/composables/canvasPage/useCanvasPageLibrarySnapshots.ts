import { type ComputedRef, nextTick } from 'vue'
import { useRouter } from 'vue-router'

import {
  enterDiagramShareSession,
  leaveDiagramShareSession,
} from '@/composables/canvas/diagramShareSession'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import {
  diagramSpecLikelyNeedsMarkdownPipeline,
  loadDiagramMarkdownPipeline,
} from '@/composables/core/diagramMarkdownPipeline'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  CURRENT_DIAGRAM_VERSION,
  canMutateDiagramSnapshots,
  canProceedAfterVersionJumpPersist,
  shouldPersistBeforeVersionJump,
  snapshotDisplayLabel,
} from '@/composables/editor/diagramSnapshotVersions'
import { useDiagramAutoSave } from '@/composables/editor/useDiagramAutoSave'
import { useSnapshotHistory } from '@/composables/editor/useSnapshotHistory'
import { studentHomeworkDiagramTitle } from '@/composables/learningSpace/lsHelpers'
import { promptSwissGlassName } from '@/composables/sidebar/promptSwissGlassName'
import { loadDiagramFontsForSpec } from '@/fonts/diagramSpecFonts'
import { useAuthStore, useDiagramStore, useLLMResultsStore, useUIStore } from '@/stores'
import { useLearningAssignmentCanvasStore } from '@/stores/learningAssignmentCanvas'
import { splitSavedLlmResultsFromSpec } from '@/stores/llmResultsPersist'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import type { DiagramType } from '@/types'
import { mindMapLibraryLoadOptions } from '@/utils/mindMapLibraryLoadOptions'
import { beginMindMapLoadSession, markMindMapLoadStage } from '@/utils/mindMapLoadDebug'

import { applyDiagramTypeForCanvasChrome, diagramTypeMap } from './diagramTypeMaps'
import { flushCanvasBeforeLibrarySwitch } from './shouldFlushBeforeLibrarySwitch'
import { shouldSkipLibraryReloadForActiveDiagram } from './skipLibraryReloadDuringGeneration'
import { unloadCanvasForLibrarySwitch } from './unloadCanvasForLibrarySwitch'

type SnapshotHistoryApi = ReturnType<typeof useSnapshotHistory>
type SavedDiagramSpec = Record<string, unknown>

export function useCanvasPageLibrarySnapshots(options: {
  diagramAutoSave: ReturnType<typeof useDiagramAutoSave>
  snapshotHistory: SnapshotHistoryApi
  isDiagramOwner?: ComputedRef<boolean>
}): {
  loadDiagramFromLibrary: (diagramId: string) => Promise<boolean>
  handleSnapshotRecall: (versionNumber: number) => Promise<void>
  handleRestoreCurrentVersion: () => Promise<void>
  handleSnapshotDelete: (versionNumber: number) => Promise<void>
  handleSnapshotRename: (versionNumber: number) => Promise<void>
} {
  const { diagramAutoSave, snapshotHistory, isDiagramOwner } = options
  const router = useRouter()
  const diagramStore = useDiagramStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const llmResultsStore = useLLMResultsStore()
  const uiStore = useUIStore()
  const authStore = useAuthStore()
  const homeworkCanvas = useLearningAssignmentCanvasStore()
  const notify = useNotifications()
  const { t } = useLanguage()

  function applyOpenedDiagramTitle(libraryTitle: string): void {
    if (!homeworkCanvas.isActive) {
      if (libraryTitle) diagramStore.initTitle(libraryTitle)
      return
    }
    diagramStore.setTitle(
      studentHomeworkDiagramTitle(
        authStore.user?.username,
        authStore.user?.id,
        homeworkCanvas.assignment?.title
      ),
      true
    )
  }

  /** Invalidates in-flight library loads when the user selects another diagram. */
  let libraryLoadGeneration = 0

  async function loadDiagramFromLibrary(diagramId: string): Promise<boolean> {
    // URL sync after first AutoComplete save: keep live canvas + in-flight LLM streams.
    if (shouldSkipLibraryReloadForActiveDiagram(diagramId, savedDiagramsStore.activeDiagramId)) {
      return true
    }

    const loadGen = ++libraryLoadGeneration

    // Persist the previous canvas before tearing it down — clearing data while
    // activeDiagramId still points at the old row could autosave an empty wipe.
    // flushOnLeave bypasses suppress/LLM/subgraph; fail closed unless collab
    // owns durability via live_spec (REST save is intentionally blocked).
    const flushBeforeSwitch = await flushCanvasBeforeLibrarySwitch({
      isDirty: diagramAutoSave.isDirty.value,
      isGenerating: llmResultsStore.isGenerating,
      drainPersistQueue: () => diagramAutoSave.drainPersistQueue(),
      flushOnLeave: () => diagramAutoSave.flushOnLeave(),
      collabOwnsPersist: diagramStore.collabSessionActive,
      hasPersistableCanvas: Boolean(diagramStore.type && diagramStore.data),
    })
    if (flushBeforeSwitch === 'failed') {
      notify.warningKey('canvas.library.saveBeforeSwitchFailed')
      return false
    }
    await leaveDiagramShareSession()
    if (loadGen !== libraryLoadGeneration) {
      return false
    }
    diagramAutoSave.cancelTimer()
    diagramAutoSave.setSuppressFromLibrary()
    snapshotHistory.clearSnapshots()

    beginMindMapLoadSession('library')
    markMindMapLoadStage('library:fetch:start', { diagramId })
    const listed = savedDiagramsStore.diagrams.find((d) => d.id === diagramId)
    // Unload old canvas + sync chrome in the same tick so neither previous
    // toolbar nor previous nodes can paint during the fetch await.
    unloadCanvasForLibrarySwitch(listed?.diagram_type)
    const result = await savedDiagramsStore.getDiagram(diagramId, { force: true })
    if (loadGen !== libraryLoadGeneration) {
      return false
    }
    markMindMapLoadStage('library:fetch:done', { ok: result.ok })
    if (!result.ok) {
      notify.errorKey('canvas.library.diagramNotFound')
      const nextQuery = { ...router.currentRoute.value.query }
      delete nextQuery.diagramId
      delete nextQuery.diagram_id
      await router.replace({ path: router.currentRoute.value.path, query: nextQuery })
      return false
    }
    const diagram = result.diagram
    applyDiagramTypeForCanvasChrome(diagramStore.setDiagramType, diagram.diagram_type)
    savedDiagramsStore.setActiveDiagram(diagramId)

    const spec = diagram.spec as Record<string, unknown>
    const { specForLoad, saved: llmResults } = splitSavedLlmResultsFromSpec(spec)

    if (diagramSpecLikelyNeedsMarkdownPipeline(specForLoad)) {
      await loadDiagramMarkdownPipeline({ bumpLayout: false })
    }
    await loadDiagramFontsForSpec(specForLoad)
    if (loadGen !== libraryLoadGeneration) {
      return false
    }
    const loadOpts = mindMapLibraryLoadOptions(diagram.diagram_type, specForLoad)
    const loaded = diagramStore.loadFromSpec(
      specForLoad,
      diagram.diagram_type as DiagramType,
      loadOpts
    )

    if (loaded) {
      if (llmResults) {
        llmResultsStore.restoreFromSaved(llmResults, diagram.diagram_type, specForLoad)
      }
      applyOpenedDiagramTitle(diagram.title)
      // Emit after Pinia replace so listeners do not read the previous diagram.
      eventBus.emit('diagram:loaded_from_library', {
        diagramId,
        diagramType: diagram.diagram_type,
      })
      uiStore.setSelectedChartType(
        Object.entries(diagramTypeMap).find(([_, v]) => v === diagram.diagram_type)?.[0] ||
          diagram.diagram_type
      )
    } else {
      notify.errorKey('canvas.library.diagramNotFound')
      return false
    }
    snapshotHistory.setActiveVersion(null)
    if (loadGen !== libraryLoadGeneration) return false
    await enterDiagramShareSession(diagramId)
    return true
  }

  function resolveDiagramTypeForRecall(): DiagramType | null {
    if (diagramStore.type) {
      return diagramStore.type
    }
    const fromData = diagramStore.data?.type
    if (typeof fromData === 'string' && fromData.length > 0) {
      return fromData as DiagramType
    }
    return null
  }

  function canMutateSnapshots(): boolean {
    return canMutateDiagramSnapshots({
      collabSessionActive: diagramStore.collabSessionActive,
      isDiagramOwner: isDiagramOwner?.value,
    })
  }

  async function persistCanvasBeforeVersionJump(): Promise<boolean> {
    const shouldPersist = shouldPersistBeforeVersionJump({
      canvasAheadOfLastSave: diagramAutoSave.isCanvasAheadOfLastSave(),
    })
    if (!shouldPersist) {
      return true
    }
    const result = await diagramAutoSave.flush()
    if (canProceedAfterVersionJumpPersist(result, diagramStore.collabSessionActive)) {
      return true
    }
    notify.warningKey('canvas.library.saveBeforeSwitchFailed')
    return false
  }

  async function applySpecToCanvas(
    spec: SavedDiagramSpec,
    diagramId: string,
    diagramType: DiagramType,
    historyLabel?: string
  ): Promise<boolean> {
    if (historyLabel) {
      diagramStore.pushHistory(historyLabel)
    }
    if (diagramSpecLikelyNeedsMarkdownPipeline(spec)) {
      await loadDiagramMarkdownPipeline({ bumpLayout: false })
    }
    await loadDiagramFontsForSpec(spec)
    diagramAutoSave.setSuppressFromLibrary()
    const loadOpts = mindMapLibraryLoadOptions(diagramType, spec)
    const loaded = diagramStore.loadFromSpec(spec, diagramType, loadOpts)
    if (loaded) {
      eventBus.emit('diagram:loaded_from_library', { diagramId, diagramType })
    }
    await nextTick()
    if (loaded) {
      diagramAutoSave.setSuppressFromLibrary()
    }
    return loaded
  }

  async function handleSnapshotRecall(versionNumber: number): Promise<void> {
    if (!canMutateSnapshots()) return
    if (snapshotHistory.recallingVersion.value !== null) return
    if (snapshotHistory.isTaking.value) return
    if (snapshotHistory.activeSnapshotVersion.value === versionNumber) return
    const diagramId = savedDiagramsStore.activeDiagramId
    const diagramType = resolveDiagramTypeForRecall()
    if (!diagramId) {
      notify.warningKey('canvas.topBar.snapshotRecallNoDiagram')
      return
    }
    if (!diagramType) {
      notify.warningKey('canvas.topBar.snapshotRecallNoType')
      return
    }

    const flushedUnsaved = diagramAutoSave.isCanvasAheadOfLastSave()
    snapshotHistory.setRecallingVersion(versionNumber)
    try {
      if (!(await persistCanvasBeforeVersionJump())) {
        return
      }

      const recallResult = await snapshotHistory.recallSnapshot(diagramId, versionNumber)
      if (!recallResult.ok) {
        if (flushedUnsaved) {
          snapshotHistory.setActiveVersion(null)
        }
        notify.error(recallResult.message || t('canvas.topBar.snapshotRecallFailed'))
        return
      }

      const loaded = await applySpecToCanvas(
        recallResult.spec,
        diagramId,
        diagramType,
        t('canvas.topBar.snapshotRecallHistory', { n: versionNumber })
      )
      if (!loaded) {
        if (flushedUnsaved) {
          snapshotHistory.setActiveVersion(null)
        }
        notify.errorKey('canvas.topBar.snapshotRecallFailed')
        return
      }
      llmResultsStore.releaseCanvasOwnership()
      snapshotHistory.setActiveVersion(versionNumber)
    } finally {
      snapshotHistory.setRecallingVersion(null)
    }
  }

  async function restoreSavedCurrentToCanvas(
    diagramId: string,
    diagramType: DiagramType
  ): Promise<boolean> {
    const result = await savedDiagramsStore.getDiagram(diagramId, { force: true })
    if (!result.ok) {
      notify.errorKey('canvas.topBar.snapshotRecallFailed')
      return false
    }
    const spec = result.diagram.spec as SavedDiagramSpec
    const { specForLoad, saved: llmResults } = splitSavedLlmResultsFromSpec(spec)
    const loaded = await applySpecToCanvas(
      specForLoad,
      diagramId,
      diagramType,
      t('canvas.ribbon.historyRestoreUndo')
    )
    if (loaded && llmResults) {
      llmResultsStore.restoreFromSaved(llmResults, result.diagram.diagram_type, specForLoad)
    } else if (loaded) {
      llmResultsStore.clearCache()
    }
    if (loaded && result.diagram.title) {
      diagramStore.initTitle(result.diagram.title)
    }
    return loaded
  }

  async function handleRestoreCurrentVersion(): Promise<void> {
    if (!canMutateSnapshots()) return
    if (snapshotHistory.recallingVersion.value !== null) return
    if (snapshotHistory.isTaking.value) return
    if (snapshotHistory.activeSnapshotVersion.value === null) return
    const diagramId = savedDiagramsStore.activeDiagramId
    const diagramType = resolveDiagramTypeForRecall()
    if (!diagramId) {
      notify.warningKey('canvas.topBar.snapshotRecallNoDiagram')
      return
    }
    if (!diagramType) {
      notify.warningKey('canvas.topBar.snapshotRecallNoType')
      return
    }

    const flushedUnsaved = diagramAutoSave.isCanvasAheadOfLastSave()
    snapshotHistory.setRecallingVersion(CURRENT_DIAGRAM_VERSION)
    try {
      if (!(await persistCanvasBeforeVersionJump())) {
        return
      }
      if (flushedUnsaved) {
        snapshotHistory.setActiveVersion(null)
        return
      }
      const restored = await restoreSavedCurrentToCanvas(diagramId, diagramType)
      if (restored) {
        snapshotHistory.setActiveVersion(null)
      }
    } finally {
      snapshotHistory.setRecallingVersion(null)
    }
  }

  async function handleSnapshotDelete(versionNumber: number): Promise<void> {
    if (!canMutateSnapshots()) return
    const diagramId = savedDiagramsStore.activeDiagramId
    if (!diagramId) return

    const snap = snapshotHistory.snapshots.value.find((row) => row.version_number === versionNumber)
    const name = snapshotDisplayLabel(
      snap ?? { version_number: versionNumber, title: null },
      t('canvas.ribbon.historySnapshot', { n: versionNumber })
    )
    try {
      await swissGlassConfirm(
        t('canvas.ribbon.historyDeleteConfirm', { name }),
        t('canvas.ribbon.historyDelete'),
        {
          confirmButtonText: t('common.delete'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return
    }

    const deleteResult = await snapshotHistory.deleteSnapshot(diagramId, versionNumber)
    if (deleteResult.ok) {
      notify.successKey('canvas.topBar.snapshotDeleted', { n: versionNumber })
    } else {
      notify.error(deleteResult.message || t('canvas.topBar.snapshotDeleteFailed'))
    }
  }

  async function handleSnapshotRename(versionNumber: number): Promise<void> {
    if (!canMutateSnapshots()) return
    const diagramId = savedDiagramsStore.activeDiagramId
    if (!diagramId) return

    const snap = snapshotHistory.snapshots.value.find((row) => row.version_number === versionNumber)
    const fallback = t('canvas.ribbon.historySnapshot', { n: versionNumber })
    const initial = snapshotDisplayLabel(
      snap ?? { version_number: versionNumber, title: null },
      fallback
    )
    const nextTitle = await promptSwissGlassName(
      t,
      'canvas.ribbon.historyRenameTitle',
      'canvas.ribbon.historyRenamePrompt',
      'canvas.ribbon.historyVersions',
      initial,
      { maxLength: 100 }
    )
    if (!nextTitle || nextTitle === (snap?.title?.trim() || fallback)) {
      return
    }

    const renameResult = await snapshotHistory.renameSnapshot(diagramId, versionNumber, nextTitle)
    if (renameResult.ok) {
      notify.successKey('canvas.ribbon.historyRenamed')
    } else {
      notify.error(renameResult.message || t('canvas.ribbon.historyRenameFailed'))
    }
  }

  return {
    loadDiagramFromLibrary,
    handleSnapshotRecall,
    handleRestoreCurrentVersion,
    handleSnapshotDelete,
    handleSnapshotRename,
  }
}

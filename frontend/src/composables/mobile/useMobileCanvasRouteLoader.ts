/**
 * Mobile canvas route/query bootstrap (type, import, library diagram).
 */
import { type ComputedRef, nextTick, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { eventBus, useDiagramSpecForPersist } from '@/composables'
import {
  enterDiagramShareSession,
  leaveDiagramShareSession,
} from '@/composables/canvas/diagramShareSession'
import { applyDiagramTypeForCanvasChrome } from '@/composables/canvasPage/diagramTypeMaps'
import {
  getDiagramDataType,
  isNewCanvasTypeQuery,
  loadBlankCanvasForType,
  resolveDiagramTypeFromQuery,
  shouldPriority3LoadDefaultTemplate,
} from '@/composables/canvasPage/newCanvasBootstrap'
import { redirectComingSoonBlankCanvas } from '@/composables/canvasPage/rejectComingSoonBlankCanvas'
import {
  canvasQueryAfterFailedLibrarySwitch,
  shouldRestoreCanvasQueryAfterFailedLibrarySwitch,
} from '@/composables/canvasPage/restoreCanvasQueryAfterFailedLibrarySwitch'
import { flushCanvasBeforeLibrarySwitch } from '@/composables/canvasPage/shouldFlushBeforeLibrarySwitch'
import { shouldSkipLibraryReloadDuringGeneration } from '@/composables/canvasPage/skipLibraryReloadDuringGeneration'
import { unloadCanvasForLibrarySwitch } from '@/composables/canvasPage/unloadCanvasForLibrarySwitch'
import {
  diagramSpecLikelyNeedsMarkdownPipeline,
  loadDiagramMarkdownPipeline,
} from '@/composables/core/diagramMarkdownPipeline'
import type { useDiagramAutoSave } from '@/composables/editor/useDiagramAutoSave'
import { replayKittyPendingCanvasAction } from '@/composables/kitty/useKittyMobileHubActionBridge'
import { studentHomeworkDiagramTitle } from '@/composables/learningSpace/lsHelpers'
import { paintInteractEditSpec } from '@/composables/training/trainingInteractCanvas'
import { IMPORT_SPEC_KEY } from '@/config'
import {
  isDiagramTypeComingSoon,
  shouldRejectComingSoonBlankCanvas,
} from '@/config/diagramAvailability'
import { loadDiagramFontsForSpec } from '@/fonts/diagramSpecFonts'
import { ensureFontsForLanguageCode } from '@/fonts/promptLanguageFonts'
import type { LocaleCode } from '@/i18n/locales'
import type { useAuthStore } from '@/stores/auth'
import type { useDiagramStore } from '@/stores/diagram'
import type { useFeatureFlagsStore } from '@/stores/featureFlags'
import { useLearningAssignmentCanvasStore } from '@/stores/learningAssignmentCanvas'
import type { useLLMResultsStore } from '@/stores/llmResults'
import { splitSavedLlmResultsFromSpec } from '@/stores/llmResultsPersist'
import type { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import type { useUIStore } from '@/stores/ui'
import type { DiagramType } from '@/types'
import { resolveDiagramTitleForSave } from '@/utils/diagramTitleForSave'
import {
  VALID_DIAGRAM_TYPES,
  diagramTypeKeyForType,
  diagramTypeKeyFromDiagramType,
} from '@/utils/diagramTypeKeys'
import { mindMapLibraryLoadOptions } from '@/utils/mindMapLibraryLoadOptions'
import { beginMindMapLoadSession, markMindMapLoadStage } from '@/utils/mindMapLoadDebug'

export interface UseMobileCanvasRouteLoaderOptions {
  diagramStore: ReturnType<typeof useDiagramStore>
  authStore: ReturnType<typeof useAuthStore>
  uiStore: ReturnType<typeof useUIStore>
  llmResultsStore: ReturnType<typeof useLLMResultsStore>
  savedDiagramsStore: ReturnType<typeof useSavedDiagramsStore>
  featureFlagsStore: ReturnType<typeof useFeatureFlagsStore>
  diagramType: ComputedRef<DiagramType | null>
  currentLanguage: ComputedRef<string> | { value: string }
  promptLanguage: ComputedRef<string> | { value: string }
  translate: (key: string, fallback?: string) => string
  notifySuccess: (message: string) => void
  notifyWarning: (message: string) => void
  notifyError: (message: string) => void
  onCollabClear: () => void
  diagramAutoSave: ReturnType<typeof useDiagramAutoSave>
}

export function useMobileCanvasRouteLoader(options: UseMobileCanvasRouteLoaderOptions): {
  loadDiagramFromLibrary: (diagramId: string) => Promise<boolean>
} {
  const route = useRoute()
  const router = useRouter()
  const {
    diagramStore,
    authStore,
    uiStore,
    llmResultsStore,
    savedDiagramsStore,
    featureFlagsStore,
    diagramType,
    currentLanguage,
    promptLanguage,
    translate,
    notifySuccess,
    notifyWarning,
    notifyError,
    onCollabClear,
    diagramAutoSave,
  } = options

  const homeworkCanvas = useLearningAssignmentCanvasStore()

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

  /** Invalidates in-flight library loads when another diagram is selected. */
  let libraryLoadGeneration = 0

  async function loadDiagramFromLibrary(diagramId: string): Promise<boolean> {
    // URL sync after first AutoComplete save: keep live canvas + in-flight LLM streams.
    if (
      shouldSkipLibraryReloadDuringGeneration(
        llmResultsStore.isGenerating,
        diagramId,
        savedDiagramsStore.activeDiagramId
      )
    ) {
      return true
    }

    const loadGen = ++libraryLoadGeneration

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
      notifyWarning(translate('canvas.library.saveBeforeSwitchFailed'))
      return false
    }
    await leaveDiagramShareSession()
    if (loadGen !== libraryLoadGeneration) {
      return false
    }
    diagramAutoSave.cancelTimer()
    diagramAutoSave.setSuppressFromLibrary()

    beginMindMapLoadSession('library-mobile')
    markMindMapLoadStage('library:fetch:start', { diagramId })
    const listed = savedDiagramsStore.diagrams.find((d) => d.id === diagramId)
    unloadCanvasForLibrarySwitch(listed?.diagram_type)
    const result = await savedDiagramsStore.getDiagram(diagramId, { force: true })
    if (loadGen !== libraryLoadGeneration) {
      return false
    }
    markMindMapLoadStage('library:fetch:done', { ok: result.ok })
    if (!result.ok) {
      notifyError(translate('canvas.library.diagramNotFound'))
      const nextQuery = { ...route.query }
      delete nextQuery.diagramId
      delete nextQuery.diagram_id
      await router.replace({ path: route.path, query: nextQuery })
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
      if (homeworkCanvas.isActive) {
        homeworkCanvas.markDraftHydrated()
        void homeworkCanvas.bindDraftDiagram(diagramId, { force: true })
      }
      eventBus.emit('diagram:loaded_from_library', {
        diagramId,
        diagramType: diagram.diagram_type,
      })
      const key = diagramTypeKeyFromDiagramType(diagram.diagram_type)
      if (key) uiStore.setSelectedChartType(key)
      if (loadGen !== libraryLoadGeneration) return false
      await enterDiagramShareSession(diagramId)
      return true
    }
    notifyError(translate('canvas.library.diagramNotFound'))
    return false
  }

  // Query changes after mount (library switch / deep link). Initial load stays in onMounted.
  watch(
    () => {
      const q = route.query
      const id = q.diagramId ?? q.diagram_id
      return typeof id === 'string' ? id : Array.isArray(id) ? id[0] : undefined
    },
    async (newId, oldId) => {
      if (newId && typeof newId === 'string' && newId !== oldId) {
        if (
          shouldSkipLibraryReloadDuringGeneration(
            llmResultsStore.isGenerating,
            newId,
            savedDiagramsStore.activeDiagramId
          )
        ) {
          return
        }
        const loaded = await loadDiagramFromLibrary(newId)
        if (loaded) {
          return
        }
        const fromQuery = route.query.diagramId ?? route.query.diagram_id
        const routeDiagramId =
          typeof fromQuery === 'string'
            ? fromQuery
            : Array.isArray(fromQuery)
              ? fromQuery[0]
              : undefined
        if (shouldRestoreCanvasQueryAfterFailedLibrarySwitch(routeDiagramId, newId)) {
          await router.replace({
            path: route.path,
            query: canvasQueryAfterFailedLibrarySwitch(route.query, oldId),
          })
        }
      }
    }
  )

  onMounted(async () => {
    onCollabClear()
    await ensureFontsForLanguageCode(uiStore.promptLanguage)
    await nextTick()
    replayKittyPendingCanvasAction()
    await featureFlagsStore.fetchFlags()
    const openingDiagramIdRaw = route.query.diagramId ?? route.query.diagram_id
    const openingDiagramId =
      typeof openingDiagramIdRaw === 'string' ? openingDiagramIdRaw : undefined
    if (openingDiagramId) {
      void savedDiagramsStore.fetchDiagrams()
    } else {
      await savedDiagramsStore.fetchDiagrams()
    }

    // The route watcher starts activate() without awaiting it. Join that fetch
    // before the draft load so the title and draft bind see the assignment.
    const homeworkId = homeworkCanvas.parseRouteAssignmentId(route.query.assignmentId)
    if (homeworkId != null) {
      homeworkCanvas.setReturnPath(route.path)
      await homeworkCanvas.activate(homeworkId)
    }

    const diagramIdRaw = route.query.diagramId ?? route.query.diagram_id
    const diagramId = typeof diagramIdRaw === 'string' ? diagramIdRaw : undefined
    if (diagramId) {
      await loadDiagramFromLibrary(diagramId)
      return
    }

    const importFlag = route.query.import
    if (importFlag === '1') {
      const importJson = sessionStorage.getItem(IMPORT_SPEC_KEY)
      if (importJson) {
        try {
          const spec = JSON.parse(importJson) as Record<string, unknown>
          sessionStorage.removeItem(IMPORT_SPEC_KEY)
          const loadedType = (spec.type as DiagramType) || null
          if (!loadedType || !VALID_DIAGRAM_TYPES.includes(loadedType)) {
            notifyError(translate('notification.importUnsupportedType'))
          } else {
            const { specForLoad, saved: llmResults } = splitSavedLlmResultsFromSpec(spec)
            if (diagramSpecLikelyNeedsMarkdownPipeline(specForLoad)) {
              await loadDiagramMarkdownPipeline({ bumpLayout: false })
            }
            await loadDiagramFontsForSpec(specForLoad)
            const loaded = diagramStore.loadFromSpec(
              specForLoad,
              loadedType,
              mindMapLibraryLoadOptions(loadedType, specForLoad)
            )
            if (loaded) {
              if (llmResults) {
                llmResultsStore.restoreFromSaved(llmResults, loadedType, specForLoad)
              } else {
                llmResultsStore.clearCache()
              }
              const key = diagramTypeKeyForType(loadedType)
              if (key) {
                uiStore.setSelectedChartType(key)
              }
              await router.replace({ path: '/m/canvas' })

              const importTitle = resolveDiagramTitleForSave(
                diagramStore.effectiveTitle,
                loadedType,
                currentLanguage.value as LocaleCode
              )
              diagramStore.initTitle(importTitle)
              const getDiagramSpecForPersist = useDiagramSpecForPersist()
              const specToSave = getDiagramSpecForPersist()
              if (specToSave && authStore.isAuthenticated) {
                const saveResult = await savedDiagramsStore.manualSaveDiagram(
                  importTitle,
                  loadedType,
                  specToSave,
                  promptLanguage.value,
                  null
                )
                if (saveResult.success) {
                  notifySuccess(translate('notification.importSuccess'))
                } else if (saveResult.needsSlotClear) {
                  eventBus.emit('canvas:show_slot_full_modal', {})
                } else if (!saveResult.success) {
                  notifyWarning(saveResult.error || translate('notification.importSavePartial'))
                }
              }
              return
            }
            notifyError(translate('notification.importLoadFailed'))
          }
        } catch (error) {
          console.error('Import load failed:', error)
          notifyError(translate('notification.importInvalidData'))
        }
      } else {
        notifyError(translate('canvas.import.invalidFile'))
        const restQuery = { ...route.query }
        delete restQuery.import
        await router.replace({ path: route.path, query: restQuery })
      }
    }

    const typeFromUrl = resolveDiagramTypeFromQuery(route.query)
    if (typeFromUrl && isNewCanvasTypeQuery(route.query)) {
      if (shouldRejectComingSoonBlankCanvas(route.query, diagramStore.type)) {
        await redirectComingSoonBlankCanvas({
          router,
          routePath: route.path,
          notifyWarningKey: (key) => notifyWarning(translate(key)),
        })
        return
      }
      loadBlankCanvasForType({
        diagramType: typeFromUrl,
        setDiagramType: (type) => diagramStore.setDiagramType(type),
        clearActiveDiagram: () => savedDiagramsStore.clearActiveDiagram(),
        loadDefaultTemplate: (type) => diagramStore.loadDefaultTemplate(type),
        setSelectedChartType: (name) => uiStore.setSelectedChartType(name),
        hasDiagramData: Boolean(diagramStore.data),
      })
      paintInteractEditSpec(
        (spec, diagramType) => diagramStore.loadFromSpec(spec, diagramType),
        typeFromUrl
      )
      return
    }

    // No ?type=: keep landing-generated Pinia when data.type matches; else blank.
    if (diagramType.value && isDiagramTypeComingSoon(diagramType.value)) {
      await redirectComingSoonBlankCanvas({
        router,
        routePath: route.path,
        notifyWarningKey: (key) => notifyWarning(translate(key)),
      })
      return
    }
    if (diagramType.value) {
      diagramStore.setDiagramType(diagramType.value)
      if (!savedDiagramsStore.activeDiagramId) {
        savedDiagramsStore.clearActiveDiagram()
      }
      if (
        shouldPriority3LoadDefaultTemplate({
          hasActiveDiagramId: Boolean(savedDiagramsStore.activeDiagramId),
          hasDiagramData: Boolean(diagramStore.data),
          selectedDiagramType: diagramType.value,
          dataDiagramType: getDiagramDataType(diagramStore.data),
        })
      ) {
        diagramStore.loadDefaultTemplate(diagramType.value)
      }
    }
  })

  return { loadDiagramFromLibrary }
}

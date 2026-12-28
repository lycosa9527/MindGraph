import { nextTick, toValue } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { isA4DocumentExport, isCanvasShownImageExport } from '@/config/canvasExportMenu'
import type { CanvasExportOptions } from '@/config/canvasExportOptions'
import { ANIMATION, ZOOM } from '@/config/uiConfig'
import { useCanvasExportStore } from '@/stores'
import { isDiagramPresentationReadOnly } from '@/stores/diagram/presentationReadOnlyGuard'
import { STRUCTURAL_SPEC_RELOAD } from '@/stores/diagram/types'
import { useUIStore } from '@/stores/ui'
import type { Connection, DiagramNode, MindGraphNode } from '@/types'
import { runWithExportVisualMode } from '@/utils/canvasExportVisualMode'
import { isManualViewportMode } from '@/utils/conceptMapDesktopViewport'
import { normalizeAllConceptMapTopicRootLabels } from '@/utils/conceptMapTopicRootEdge'
import type { DiagramExportFlowNode } from '@/utils/diagramExportContentBounds'
import { withDiagramExportContentFrame } from '@/utils/diagramExportContentFrame'
import { prepareLearningSheetAnswersForFit } from '@/utils/diagramExportLearningSheet'
import { prepareDiagramCanvasForRasterCapture } from '@/utils/diagramExportPrep'
import {
  beginExportSavePrompt,
  canvasExportSuggestedFilename,
  clearPendingExportSave,
} from '@/utils/exportSavePicker'
import { mergeCanvasExportOptions } from '@/utils/mergeCanvasExportOptions'

type FitApi = {
  fitToFullCanvas: (animate?: boolean) => void
  fitWithPanel: (animate?: boolean) => void
  fitDiagram: (animate?: boolean) => void
  fitForExport: () => void | Promise<unknown>
  fitToNodes: (
    nodeIds: string[],
    options?: {
      animate?: boolean
      duration?: number
      padding?: number | { top?: number; right?: number; bottom?: number; left?: number }
      maxZoom?: number
      transitionLane?: string
      occludeRightPx?: number
      topRatio?: number
    }
  ) => Promise<void>
  ensureNodeVisibleInSafeFraction: (
    nodeId: string,
    options?: { safeFraction?: number; animate?: boolean }
  ) => void
}

type DiagramStore = ReturnType<typeof useDiagramSession>

export interface DiagramCanvasEventBusContext {
  diagramStore: DiagramStore
  getNodes: () => MindGraphNode[]
  getViewport: () => { x: number; y: number; zoom: number }
  setViewport: (
    viewport: { x: number; y: number; zoom: number },
    opts?: { duration?: number }
  ) => void
  setMinZoom?: (zoom: number) => void
  fitApi: FitApi
  emit: (e: 'nodeDoubleClick', node: MindGraphNode) => void
  exportByFormat: (format: string, options?: CanvasExportOptions) => Promise<void>
  capturePngBlob: () => Promise<Blob>
  copyPngToClipboard: (blobSource: Promise<Blob>) => Promise<void>
  getExportContainer: () => HTMLElement | null
  getExportTitle: () => string
  regenerateForNodeIfNeeded: (nodeId: string) => void
}

const DOUBLE_BUBBLE_REBUILD_DEBOUNCE_MS = 16

/** Keep the viewport center fixed when the zoom level changes. */
export function viewportZoomedAboutCenter(
  viewport: { x: number; y: number; zoom: number },
  nextZoom: number,
  width: number,
  height: number
): { x: number; y: number; zoom: number } {
  if (!(width > 0) || !(height > 0) || !(viewport.zoom > 0)) {
    return { x: viewport.x, y: viewport.y, zoom: nextZoom }
  }
  const centerX = width / 2
  const centerY = height / 2
  const flowX = (centerX - viewport.x) / viewport.zoom
  const flowY = (centerY - viewport.y) / viewport.zoom
  return {
    x: centerX - flowX * nextZoom,
    y: centerY - flowY * nextZoom,
    zoom: nextZoom,
  }
}

export function useDiagramCanvasEventBus(): {
  mountSubscriptions: (ctx: DiagramCanvasEventBusContext) => () => void
  clearDoubleBubbleTimer: () => void
} {
  let doubleBubbleRebuildTimer: ReturnType<typeof setTimeout> | null = null

  function scheduleDoubleBubbleRebuild(diagramStore: DiagramStore): void {
    if (doubleBubbleRebuildTimer) clearTimeout(doubleBubbleRebuildTimer)
    doubleBubbleRebuildTimer = setTimeout(() => {
      doubleBubbleRebuildTimer = null
      const spec = diagramStore.getDoubleBubbleSpecFromData()
      if (spec) {
        diagramStore.loadFromSpec(spec, 'double_bubble_map', STRUCTURAL_SPEC_RELOAD)
      }
    }, DOUBLE_BUBBLE_REBUILD_DEBOUNCE_MS)
  }

  function clearDoubleBubbleTimer(): void {
    if (doubleBubbleRebuildTimer) {
      clearTimeout(doubleBubbleRebuildTimer)
      doubleBubbleRebuildTimer = null
    }
  }

  function mountSubscriptions(ctx: DiagramCanvasEventBusContext): () => void {
    const unsubscribers: (() => void)[] = []
    const uiStore = useUIStore()
    const canvasExportStore = useCanvasExportStore()
    const {
      diagramStore,
      getNodes,
      getViewport,
      setViewport,
      setMinZoom,
      fitApi,
      emit,
      exportByFormat,
      capturePngBlob,
      copyPngToClipboard,
      getExportContainer,
      getExportTitle,
      regenerateForNodeIfNeeded,
    } = ctx

    const viewBus = diagramStore.viewBus
    const sessionReadonly = () => toValue(diagramStore.isReadonly)

    function applyZoomAboutCenter(nextZoom: number): void {
      if (canvasExportStore.exportSessionActive) return
      const vp = getViewport()
      const el = getExportContainer()
      const zoom = Math.min(ZOOM.MAX, Math.max(ZOOM.MIN, nextZoom))
      setViewport(
        viewportZoomedAboutCenter(vp, zoom, el?.clientWidth ?? 0, el?.clientHeight ?? 0),
        { duration: ANIMATION.DURATION_FAST }
      )
    }

    unsubscribers.push(
      viewBus.on('node:edit_requested', ({ nodeId }) => {
        if (canvasExportStore.exportSessionActive || sessionReadonly()) return
        const node = getNodes().find((n) => n.id === nodeId)
        if (node) {
          emit('nodeDoubleClick', node as unknown as MindGraphNode)
        }
      })
    )

    unsubscribers.push(
      viewBus.on('diagram:double_bubble_relayout_requested', () => {
        if (sessionReadonly()) return
        if (diagramStore.type === 'double_bubble_map') {
          scheduleDoubleBubbleRebuild(diagramStore)
        }
      })
    )

    function allowViewportFitEvent(
      data: { userInitiated?: boolean; forExport?: boolean } | undefined
    ): boolean {
      if (canvasExportStore.exportSessionActive) return false
      // Readonly preview sessions must accept auto fit-on-init / reset.
      if (sessionReadonly()) return true
      if (!isManualViewportMode(diagramStore, uiStore)) return true
      return Boolean(data?.userInitiated || data?.forExport)
    }

    unsubscribers.push(
      viewBus.on('view:fit_to_window_requested', (data) => {
        if (!allowViewportFitEvent(data)) return
        const animate = data?.animate !== false
        fitApi.fitToFullCanvas(animate)
      })
    )

    unsubscribers.push(
      viewBus.on('view:fit_to_canvas_requested', (data) => {
        if (!allowViewportFitEvent(data)) return
        const animate = data?.animate !== false
        fitApi.fitWithPanel(animate)
      })
    )

    unsubscribers.push(
      viewBus.on('view:fit_to_nodes_requested', (data) => {
        if (!allowViewportFitEvent(data)) return
        void fitApi.fitToNodes(data.nodeIds, {
          animate: data.animate !== false,
          duration: data.duration,
          padding: data.padding,
          maxZoom: data.maxZoom,
          transitionLane: data.transitionLane,
          occludeRightPx: data.occludeRightPx,
          topRatio: data.topRatio,
        })
      })
    )

    // Pan-only keep-in-view after child add — always allowed (does not zoom-fit).
    unsubscribers.push(
      viewBus.on('view:ensure_node_visible_requested', (data) => {
        if (canvasExportStore.exportSessionActive || !data?.nodeId) return
        fitApi.ensureNodeVisibleInSafeFraction(data.nodeId, {
          safeFraction: data.safeFraction,
          animate: data.animate !== false,
        })
      })
    )

    unsubscribers.push(
      viewBus.on('diagram:branch_moved', () => {
        if (sessionReadonly()) return
        if (isManualViewportMode(diagramStore, uiStore)) return
        setTimeout(() => {
          viewBus.emit('view:fit_to_canvas_requested', { animate: true })
        }, ANIMATION.FIT_DELAY)
      })
    )

    unsubscribers.push(
      viewBus.on('view:fit_diagram_requested', () => {
        if (canvasExportStore.exportSessionActive) return
        if (isManualViewportMode(diagramStore, uiStore) && !sessionReadonly()) return
        fitApi.fitDiagram(true)
      })
    )

    // Reserved for callers that only want the export framing (no emit sites in repo today).
    unsubscribers.push(
      viewBus.on('view:fit_for_export_requested', () => {
        fitApi.fitForExport()
      })
    )

    unsubscribers.push(
      viewBus.on('view:viewport_apply_requested', ({ x, y, zoom }) => {
        setViewport({ x, y, zoom }, { duration: 0 })
      })
    )

    if (sessionReadonly()) {
      unsubscribers.push(
        viewBus.on('view:zoom_in_requested', () => {
          applyZoomAboutCenter(getViewport().zoom * ZOOM.STEP)
        })
      )
      unsubscribers.push(
        viewBus.on('view:zoom_out_requested', () => {
          applyZoomAboutCenter(getViewport().zoom / ZOOM.STEP)
        })
      )
      unsubscribers.push(
        viewBus.on('view:zoom_set_requested', ({ zoom }) => {
          applyZoomAboutCenter(zoom)
        })
      )
      return () => {
        unsubscribers.forEach((unsub) => unsub())
        unsubscribers.length = 0
      }
    }

    unsubscribers.push(
      eventBus.on('toolbar:export_requested', async ({ format, options }) => {
        // Worksheet headers only when the payload opts in (打印学习单 commit).
        const mergedOptions = mergeCanvasExportOptions(options ?? canvasExportStore.exportOptions)

        if (format !== 'clipboard' && mergedOptions.librarySave !== 'only') {
          const prepared = await beginExportSavePrompt(
            canvasExportSuggestedFilename(getExportTitle(), format)
          )
          if (prepared === 'cancelled') {
            return
          }
        }

        try {
          if (format === 'mg') {
            await canvasExportStore.runExportSession(async () => {
              await exportByFormat(format, mergedOptions)
            })
            return
          }

          // Compare worksheets already hold left/right rasters — do not re-fit the live
          // canvas (that path is single-diagram and can race with the pair payload).
          const isCompareExport = Boolean(
            mergedOptions.comparePair?.left &&
            mergedOptions.comparePair?.right &&
            mergedOptions.worksheetText?.worksheetMode === 'compare'
          )
          if (isCompareExport) {
            await canvasExportStore.runExportSession(async () => {
              await exportByFormat(format, mergedOptions)
            })
            return
          }

          async function runFittedVisualExport<T>(
            run: () => Promise<T>,
            asShown = false,
            contentFrame = true
          ): Promise<T> {
            const savedViewport = getViewport()
            const restoreAnswers = await prepareLearningSheetAnswersForFit(
              diagramStore,
              mergedOptions,
              asShown
            )
            let restoreViewportHere = false
            try {
              // Fit-to-window paints a large diagram at a tiny zoom, then the PNG
              // upscales that bitmap. Frame the capture at the diagram's own size
              // so the output pixels grow with the map. The frame puts the camera back.
              // A4 documents keep the fitted window: the page caps the raster anyway.
              await prepareDiagramCanvasForRasterCapture(undefined, {
                promptLanguage: uiStore.promptLanguage,
              })
              const container = getExportContainer()
              if (!container || !contentFrame) {
                restoreViewportHere = true
                await fitApi.fitForExport()
                return await runWithExportVisualMode(uiStore, container, mergedOptions, run)
              }
              return await withDiagramExportContentFrame(
                {
                  container,
                  nodes: getNodes() as unknown as DiagramExportFlowNode[],
                  setViewport,
                  setMinZoom,
                  savedViewport,
                  whenUnmeasured: () => fitApi.fitForExport(),
                },
                () => runWithExportVisualMode(uiStore, container, mergedOptions, run)
              )
            } finally {
              restoreAnswers()
              if (restoreViewportHere) {
                setViewport(savedViewport, { duration: ANIMATION.DURATION_FAST })
              }
            }
          }

          if (format === 'clipboard') {
            // Start clipboard.write in this turn (user gesture) with a Promise
            // that resolves after fit + color/B&W visual mode + PNG capture.
            const blobPromise = canvasExportStore.runExportSession(() =>
              runFittedVisualExport(() => capturePngBlob(), true)
            )
            await copyPngToClipboard(blobPromise)
            return
          }

          await canvasExportStore.runExportSession(() =>
            runFittedVisualExport(
              async () => {
                await exportByFormat(format, mergedOptions)
              },
              isCanvasShownImageExport(format),
              !isA4DocumentExport(format)
            )
          )
        } finally {
          clearPendingExportSave()
        }
      })
    )

    unsubscribers.push(
      eventBus.on('toolbar:worksheet_text_requested', (payload) => {
        canvasExportStore.openWorksheetTextModal(Boolean(payload.preferLearningSheet))
      })
    )

    unsubscribers.push(
      viewBus.on('view:zoom_in_requested', () => {
        applyZoomAboutCenter(getViewport().zoom * ZOOM.STEP)
      })
    )

    unsubscribers.push(
      viewBus.on('view:zoom_out_requested', () => {
        applyZoomAboutCenter(getViewport().zoom / ZOOM.STEP)
      })
    )

    unsubscribers.push(
      viewBus.on('view:zoom_set_requested', ({ zoom }) => {
        applyZoomAboutCenter(zoom)
      })
    )

    let slideShowViewportSnapshot: { x: number; y: number; zoom: number } | null = null

    unsubscribers.push(
      viewBus.on('view:viewport_snapshot_save', () => {
        slideShowViewportSnapshot = getViewport()
      })
    )

    unsubscribers.push(
      viewBus.on('view:viewport_snapshot_restore', (data) => {
        if (!slideShowViewportSnapshot) return
        setViewport(slideShowViewportSnapshot, {
          duration: data?.animate === false ? 0 : (data?.duration ?? ANIMATION.DURATION_FAST),
        })
        slideShowViewportSnapshot = null
      })
    )

    unsubscribers.push(
      eventBus.on('node:text_updated', ({ nodeId, text, textSecondary }) => {
        if (isDiagramPresentationReadOnly() || sessionReadonly()) return
        const node = diagramStore.data?.nodes?.find((n) => n.id === nodeId)
        const currentText = (node?.text ?? (node?.data as { label?: string })?.label ?? '').trim()
        const currentSecondary = (node?.textSecondary ?? '').trim()
        const alreadyUpdated = currentText === text.trim()
        const secondaryChanged =
          textSecondary !== undefined && currentSecondary !== textSecondary.trim()
        if (!alreadyUpdated || secondaryChanged) {
          diagramStore.updateNode(nodeId, {
            text,
            ...(textSecondary !== undefined ? { textSecondary } : {}),
          })
          diagramStore.pushHistory('Edit node text')
        }
        if (diagramStore.type === 'concept_map') {
          void nextTick(() => {
            if (diagramStore.data?.connections && diagramStore.data.nodes) {
              normalizeAllConceptMapTopicRootLabels(
                diagramStore.data.connections as Connection[],
                diagramStore.data.nodes as DiagramNode[]
              )
            }
            if (!alreadyUpdated) {
              const allNodes = diagramStore.data?.nodes ?? []
              const editedNode = allNodes.find((n) => n.id === nodeId)
              const hasLinkingPhraseNodes = allNodes.some((n) => n.type === 'linking_phrase')
              const isNovakNode =
                editedNode?.type === 'linking_phrase' ||
                Boolean((editedNode?.data as { novakRole?: unknown } | undefined)?.novakRole)
              if (!isNovakNode && !hasLinkingPhraseNodes) {
                regenerateForNodeIfNeeded(nodeId)
              }
            }
          })
        }
      })
    )

    unsubscribers.push(
      viewBus.on('multi_flow_map:topic_width_changed', ({ nodeId, width }) => {
        if (diagramStore.type !== 'multi_flow_map' || nodeId !== 'event' || width === null) {
          return
        }
        diagramStore.setTopicNodeWidth(width)
      })
    )

    return () => {
      unsubscribers.forEach((unsub) => unsub())
      unsubscribers.length = 0
    }
  }

  return {
    mountSubscriptions,
    clearDoubleBubbleTimer,
  }
}

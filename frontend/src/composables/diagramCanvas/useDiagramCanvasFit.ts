import type { Ref } from 'vue'
import { ref, watch } from 'vue'

import {
  type GraphNode,
  type Padding,
  getRectOfNodes,
  getTransformForBounds,
  useVueFlow,
} from '@vue-flow/core'

import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  type OpenCanvasFrameNode,
  frameNodesInOpenCanvas,
} from '@/composables/diagramCanvas/openCanvasNodeFrame'
import { bindTightFitBoxResize } from '@/composables/diagramCanvas/tightFitResize'
import { resolveNovakMeasuredOverlaps } from '@/composables/diagrams/novakOverlapGuard'
import { isDragPracticeSplitOpen } from '@/composables/mindMap/useDragPractice'
import { useMindMapV2Chrome } from '@/composables/mindMap/useMindMapV2Chrome'
import { ANIMATION, CANVAS, FIT_PADDING, PANEL, ZOOM } from '@/config/uiConfig'
import type { usePanelsStore } from '@/stores/panels'
import { useUIStore } from '@/stores/ui'
import {
  isDesktopConceptMapManualViewport,
  isMindMapDiagramType,
} from '@/utils/conceptMapDesktopViewport'
import {
  type DiagramExportFlowNode,
  measureDiagramExportFlowBounds,
  serpentineFitInkBounds,
} from '@/utils/diagramExportContentBounds'
import { isMindgraphHeadlessExportSurface } from '@/utils/headlessExportSession'
import { computePanToKeepNodeInSafeFraction } from '@/utils/mindMapEnsureNodeVisible'
import {
  type DiagramFitChromeInsets,
  diagramHasTreeMapAlternativeDimensions,
  formatFitPaddingPx,
  resolveDiagramFitChromeInsetsPx,
} from '@/utils/mindMapFitChromeInsets'
import { animateViewportTransition, cancelViewportTransition } from '@/utils/viewportTransition'

type DiagramStore = ReturnType<typeof useDiagramSession>
type PanelsStore = ReturnType<typeof usePanelsStore>

type FitViewFn = ReturnType<typeof useVueFlow>['fitView']
type FitBoundsFn = ReturnType<typeof useVueFlow>['fitBounds']

export function useDiagramCanvasFit(options: {
  fitView: FitViewFn
  fitBounds: FitBoundsFn
  getNodes: () => { length: number }
  setViewport: (
    viewport: { x: number; y: number; zoom: number },
    opts?: { duration?: number }
  ) => void
  getViewport: () => { x: number; y: number; zoom: number }
  canvasContainer: Ref<HTMLElement | null>
  diagramStore: DiagramStore
  panelsStore: PanelsStore
  fitViewOnInit: Ref<boolean>
  /**
   * When true (mobile canvas), run fitView to the topic node once on init for concept_map.
   * Desktop keeps this false so the viewport stays at default zoom/center.
   */
  conceptMapInitialTopicFit: Ref<boolean>
  presentationRailOpen: Ref<boolean>
  presentationSideToolbarVisible: Ref<boolean>
  presentationToolIsNotTimer: Ref<boolean>
  nodesLength: Ref<number>
  /** Embedded preview: fit to the host box, without editor chrome insets. */
  tightFit?: Ref<boolean>
}): {
  isFittedForPanel: Ref<boolean>
  hasInitialFitDoneForDiagram: Ref<boolean>
  handleViewportChange: (viewport: { x: number; y: number; zoom: number }) => void
  handleNodesInitialized: () => void
  fitToFullCanvas: (animate?: boolean) => void
  fitWithPanel: (animate?: boolean) => void
  fitDiagram: (animate?: boolean) => void
  fitForExport: () => Promise<boolean>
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
  scheduleFitAfterStructuralNodeChange: (hasFitTriggeringChange: boolean) => void
  clearFitTimersOnUnmount: () => void
} {
  const {
    fitView,
    fitBounds,
    getNodes,
    setViewport,
    getViewport,
    canvasContainer,
    diagramStore,
    panelsStore,
    fitViewOnInit,
    conceptMapInitialTopicFit,
    presentationRailOpen,
    presentationSideToolbarVisible,
    presentationToolIsNotTimer,
    nodesLength,
    tightFit = ref(false),
  } = options

  const viewBus = diagramStore.viewBus
  const uiStore = useUIStore()
  const mindMapV2Chrome = useMindMapV2Chrome()
  const isFittedForPanel = ref(false)
  const hasInitialFitDoneForDiagram = ref(false)
  let fitFromNodesChangeTimeoutId: ReturnType<typeof setTimeout> | null = null
  let fitAfterLoadTimeoutId: ReturnType<typeof setTimeout> | null = null
  let pendingFitAfterMindMapBulk = false
  let pendingFitAfterTreeMapMeasure = false
  const fitEventUnsubscribers: Array<() => void> = []
  bindTightFitBoxResize(
    tightFit,
    canvasContainer,
    () => hasInitialFitDoneForDiagram.value,
    () => getNodes().length > 0,
    () => fitToFullCanvas(false)
  )

  function clearFitAfterLoadTimer(): void {
    if (fitAfterLoadTimeoutId != null) {
      clearTimeout(fitAfterLoadTimeoutId)
      fitAfterLoadTimeoutId = null
    }
  }

  function runMindMapFitAfterLoad(): void {
    if (getNodes().length === 0) return
    hasInitialFitDoneForDiagram.value = true
    // Double rAF so fitView is not inside a long setTimeout task
    // (Chrome "[Violation] setTimeout handler took …ms").
    if (typeof requestAnimationFrame === 'function') {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => fitToFullCanvas(true))
      })
      return
    }
    fitToFullCanvas(true)
  }

  function scheduleMindMapFitAfterLoad(): void {
    clearFitAfterLoadTimer()
    if (diagramStore.mindMapBulkLoading) {
      pendingFitAfterMindMapBulk = true
      return
    }
    // After measure settle, two rAFs are enough — avoid the 350ms init delay.
    runMindMapFitAfterLoad()
  }

  function scheduleTreeMapFitAfterLoad(): void {
    clearFitAfterLoadTimer()
    if (diagramStore.layoutMeasureSettling) {
      pendingFitAfterTreeMapMeasure = true
      return
    }
    runMindMapFitAfterLoad()
  }

  function isNovakBipartiteConceptMap(): boolean {
    if (diagramStore.type !== 'concept_map') return false
    const nodes = diagramStore.data?.nodes
    if (!nodes || nodes.length <= 1) return false
    return nodes.some((node) => node.type === 'linking_phrase' || Boolean(node.data?.novakRole))
  }

  function applyNovakMeasuredOverlapGuard(options?: { allowReadonly?: boolean }): void {
    if (!isNovakBipartiteConceptMap()) return
    if (diagramStore.isReadonly && !options?.allowReadonly) return
    const nodes = diagramStore.data?.nodes
    if (!nodes || nodes.length <= 1) return

    // Merge store dimensions with live Vue Flow measured dimensions so readonly/export
    // renders also get exact real-DOM text measurements.
    const mergedDims: Record<string, { width: number; height: number }> = {
      ...(diagramStore.nodeDimensions ?? {}),
    }
    const flowNodes = getNodes() as Array<{
      id?: string
      dimensions?: { width?: number; height?: number }
      measured?: { width?: number; height?: number }
    }>
    if (Array.isArray(flowNodes)) {
      for (const fn of flowNodes) {
        if (!fn?.id) continue
        const w = fn.dimensions?.width ?? fn.measured?.width
        const h = fn.dimensions?.height ?? fn.measured?.height
        if (w && h && w > 0 && h > 0) {
          mergedDims[fn.id] = { width: Number(w), height: Number(h) }
        }
      }
    }

    const patches = resolveNovakMeasuredOverlaps(nodes, mergedDims, diagramStore.data?.connections)
    for (const patch of patches) {
      diagramStore.updateNodePosition(patch.id, { x: patch.x, y: patch.y }, false)
    }
  }

  /** One-shot initial fit resets only when a new diagram is loaded, not on edits. */
  fitEventUnsubscribers.push(
    viewBus.on('diagram:loaded', (payload) => {
      if (payload?.skipFit) {
        pendingFitAfterMindMapBulk = false
        pendingFitAfterTreeMapMeasure = false
        clearFitAfterLoadTimer()
        hasInitialFitDoneForDiagram.value = true
        return
      }
      hasInitialFitDoneForDiagram.value = false
      // Soft reloads often reuse Vue Flow node ids — nodes-initialized may not
      // re-fire. Mind maps and tree maps wait for measure-batch; other types fit shortly.
      if (isMindMapDiagramType(diagramStore.type)) {
        scheduleMindMapFitAfterLoad()
      } else if (diagramStore.type === 'tree_map') {
        scheduleTreeMapFitAfterLoad()
      } else if (diagramStore.type !== 'concept_map' || isNovakBipartiteConceptMap()) {
        clearFitAfterLoadTimer()
        const forceConceptMapFit = diagramStore.type === 'concept_map'
        fitAfterLoadTimeoutId = setTimeout(() => {
          fitAfterLoadTimeoutId = null
          if (hasInitialFitDoneForDiagram.value) return
          hasInitialFitDoneForDiagram.value = true
          if (forceConceptMapFit) {
            applyNovakMeasuredOverlapGuard()
          }
          viewBus.emit('view:fit_to_canvas_requested', {
            animate: true,
            ...(forceConceptMapFit ? { userInitiated: true } : {}),
          })
        }, ANIMATION.FIT_VIEWPORT_DELAY)
      }
    }),
    viewBus.on('diagram:loaded_from_library', () => {
      hasInitialFitDoneForDiagram.value = false
    })
  )

  watch(
    () => diagramStore.mindMapBulkLoading,
    (loading, wasLoading) => {
      if (!pendingFitAfterMindMapBulk || wasLoading !== true || loading !== false) {
        return
      }
      pendingFitAfterMindMapBulk = false
      clearFitAfterLoadTimer()
      runMindMapFitAfterLoad()
    }
  )

  watch(
    () => diagramStore.layoutMeasureSettling,
    (settling, wasSettling) => {
      if (!pendingFitAfterTreeMapMeasure || wasSettling !== true || settling !== false) {
        return
      }
      pendingFitAfterTreeMapMeasure = false
      clearFitAfterLoadTimer()
      runMindMapFitAfterLoad()
    }
  )

  function getRightPanelWidth(): number {
    let width = 0
    // The practice split already shrinks the Vue Flow pane, so do not pad again.
    if (isDragPracticeSplitOpen()) return 0
    if (panelsStore.propertyPanel.isOpen) {
      width = PANEL.PROPERTY_WIDTH
    } else if (panelsStore.mindmatePanel.isOpen) {
      width = PANEL.MINDMATE_WIDTH
    }
    return width
  }

  function isAnyPanelOpen(): boolean {
    return panelsStore.anyPanelOpen
  }

  function handleViewportChange(viewport: { x: number; y: number; zoom: number }): void {
    viewBus.emit('view:zoom_changed', {
      zoom: viewport.zoom,
      zoomPercent: Math.round(viewport.zoom * 100),
      x: viewport.x,
      y: viewport.y,
    })
  }

  function getFitChromeInsets(): DiagramFitChromeInsets {
    if (tightFit.value) {
      const pad = FIT_PADDING.EMBED_PREVIEW_PX
      return { top: pad, right: pad, bottom: pad, left: pad }
    }
    const railVisible =
      presentationRailOpen.value &&
      presentationToolIsNotTimer.value &&
      presentationSideToolbarVisible.value
    return resolveDiagramFitChromeInsetsPx({
      ribbonChrome: mindMapV2Chrome.value,
      conceptMap: diagramStore.type === 'concept_map',
      treeMapAltDims: diagramHasTreeMapAlternativeDimensions(diagramStore.type, diagramStore.data),
      presentationRailVisible: railVisible,
    })
  }

  function fitPaddingFromInsets(insets: DiagramFitChromeInsets): Padding {
    return {
      top: formatFitPaddingPx(insets.top),
      right: formatFitPaddingPx(insets.right),
      bottom: formatFitPaddingPx(insets.bottom),
      left: formatFitPaddingPx(insets.left),
    }
  }

  function runChromeFitView(padding: Padding, animate: boolean): void {
    const duration = animate ? ANIMATION.DURATION_NORMAL : 0
    const zoomClamp = tightFit.value ? { minZoom: ZOOM.TIGHT_FIT_MIN } : {}
    const container = canvasContainer.value
    const nodes = getNodes() as DiagramExportFlowNode[]
    const ink = tightFit.value
      ? container
        ? measureDiagramExportFlowBounds(container, nodes)
        : null
      : serpentineFitInkBounds(diagramStore.type, container, nodes)
    if (ink) {
      void fitBounds(ink, { padding, duration, ...zoomClamp })
      return
    }
    void fitView({
      padding,
      duration,
      ...zoomClamp,
    })
  }

  function fitToFullCanvas(animate = true): void {
    if (getNodes().length === 0) return

    isFittedForPanel.value = false

    runChromeFitView(fitPaddingFromInsets(getFitChromeInsets()), animate)

    viewBus.emit('view:fit_completed', {
      mode: 'full_canvas',
      animate,
    })
  }

  function fitWithPanel(animate = true): void {
    if (getNodes().length === 0) return

    const rightPanelWidth = getRightPanelWidth()

    if (rightPanelWidth === 0) {
      fitToFullCanvas(animate)
      return
    }

    isFittedForPanel.value = true

    const container = canvasContainer.value
    const insets = getFitChromeInsets()
    if (!container) {
      runChromeFitView(fitPaddingFromInsets(insets), animate)
      return
    }

    const containerWidth = container.clientWidth
    const basePadding = FIT_PADDING.STANDARD
    const panelPaddingRatio = rightPanelWidth / containerWidth
    const adjustedPadding = basePadding + panelPaddingRatio * 0.3

    runChromeFitView(
      {
        top: formatFitPaddingPx(insets.top),
        right: presentationRailOpen.value ? formatFitPaddingPx(insets.right) : adjustedPadding,
        bottom: formatFitPaddingPx(insets.bottom),
        left: adjustedPadding,
      },
      animate
    )

    const delay = animate ? ANIMATION.FIT_VIEWPORT_DELAY : ANIMATION.PANEL_DELAY
    setTimeout(() => {
      const currentViewport = getViewport()
      setViewport(
        {
          x: currentViewport.x - rightPanelWidth / 2,
          y: currentViewport.y,
          zoom: currentViewport.zoom,
        },
        { duration: animate ? ANIMATION.DURATION_FAST : 0 }
      )
    }, delay)

    viewBus.emit('view:fit_completed', {
      mode: 'with_panel',
      animate,
      panelWidth: rightPanelWidth,
    })
  }

  function fitDiagram(animate = true): void {
    if (isAnyPanelOpen()) {
      fitWithPanel(animate)
    } else {
      fitToFullCanvas(animate)
    }
  }

  function fitForExport(): Promise<boolean> {
    if (isNovakBipartiteConceptMap()) {
      applyNovakMeasuredOverlapGuard({ allowReadonly: true })
    }
    const container = canvasContainer.value
    const bounds = container
      ? measureDiagramExportFlowBounds(container, getNodes() as DiagramExportFlowNode[])
      : null
    if (bounds) {
      return fitBounds(bounds, {
        padding: FIT_PADDING.EXPORT,
        duration: 0,
      })
    }
    return fitView({
      padding: FIT_PADDING.EXPORT,
      duration: 0,
    } as Parameters<FitViewFn>[0])
  }

  async function fitToNodes(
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
  ): Promise<void> {
    if (!nodeIds.length || getNodes().length === 0) return

    const animate = options?.animate !== false
    const duration = options?.duration ?? 900
    const padding = options?.padding ?? 0.38
    const maxZoom = options?.maxZoom ?? ZOOM.MAX
    const lane = options?.transitionLane

    const fitOptions = {
      nodes: nodeIds,
      padding,
      duration: 0,
      minZoom: ZOOM.MIN,
      maxZoom,
      includeHiddenNodes: false,
    } as Parameters<FitViewFn>[0]
    const occludeRightPx = options?.occludeRightPx ?? 0
    const topRatio = options?.topRatio

    if (!animate) {
      cancelViewportTransition(lane)
      void fitView({ ...fitOptions, duration: 0 })
      placeFittedNodesInOpenCanvas(nodeIds, occludeRightPx, maxZoom)
      if (topRatio !== undefined) {
        const container = canvasContainer.value
        const height = container?.clientHeight ?? 0
        const picked = (getNodes() as GraphNode[]).filter((node) => nodeIds.includes(node.id))
        const bounds = picked.length > 0 ? getRectOfNodes(picked) : null
        if (bounds && height >= 80) {
          const vp = { ...getViewport() }
          const targetScreenTop = Math.max(88, Math.round(height * topRatio))
          setViewport({ ...vp, y: targetScreenTop - bounds.y * vp.zoom }, { duration: 0 })
        }
      }
      viewBus.emit('view:fit_completed', { mode: 'nodes', animate: false })
      return
    }

    const from = { ...getViewport() }
    cancelViewportTransition(lane)
    const container = canvasContainer.value
    const width = container?.clientWidth ?? 0
    const height = container?.clientHeight ?? 0
    const picked = (getNodes() as GraphNode[]).filter((node) => nodeIds.includes(node.id))
    const bounds = picked.length > 0 ? getRectOfNodes(picked) : null
    const fitted =
      bounds && width >= 80 && height >= 80
        ? getTransformForBounds(bounds, width, height, ZOOM.MIN, maxZoom, padding as Padding)
        : null
    const to = fitted ? { x: fitted.x, y: fitted.y, zoom: fitted.zoom } : { ...from }
    if (!fitted) {
      await fitView(fitOptions)
      const jumped = { ...getViewport() }
      to.x = jumped.x
      to.y = jumped.y
      to.zoom = jumped.zoom
      setViewport(from, { duration: 0 })
    }
    placeFittedNodesInOpenCanvas(nodeIds, occludeRightPx, maxZoom, to)
    if (topRatio !== undefined && bounds && height >= 80) {
      const targetScreenTop = Math.max(88, Math.round(height * topRatio))
      to.y = targetScreenTop - bounds.y * to.zoom
    }
    const focusX = occludeRightPx > 0 ? (width - occludeRightPx) / 2 : width / 2

    await animateViewportTransition(
      from,
      to,
      duration,
      (vp) => {
        setViewport(vp, { duration: 0 })
      },
      lane,
      width >= 80 && height >= 80 ? { width, height, focusX, focusY: height / 2 } : undefined
    )

    viewBus.emit('view:fit_completed', { mode: 'nodes', animate: true })
  }

  /**
   * fitView centers on the full canvas. A right-hand list covers that side,
   * so the carousel frame is recentered in the open area and kept inside it.
   */
  function placeFittedNodesInOpenCanvas(
    nodeIds: string[],
    occludeRightPx: number,
    maxZoom: number,
    target?: { x: number; y: number; zoom: number }
  ): void {
    const container = canvasContainer.value
    const framed = frameNodesInOpenCanvas({
      nodes: getNodes() as OpenCanvasFrameNode[],
      nodeIds,
      canvasWidth: container?.clientWidth ?? 0,
      canvasHeight: container?.clientHeight ?? 0,
      occludeRightPx,
      minZoom: ZOOM.MIN,
      maxZoom,
      viewport: target ?? getViewport(),
    })
    if (!framed) return
    if (target) {
      target.x = framed.x
      target.y = framed.y
      target.zoom = framed.zoom
      return
    }
    setViewport(framed, { duration: 0 })
  }

  type FlowNodeLike = {
    position?: { x?: number; y?: number }
    dimensions?: { width?: number; height?: number }
    measured?: { width?: number; height?: number }
    width?: number
    height?: number
  }

  type EnsureVisibleNode = FlowNodeLike & { id?: string }

  function getNodeWidthHeight(
    node: FlowNodeLike,
    defaultW = 120,
    defaultH = 40
  ): { width: number; height: number } {
    const w = node.dimensions?.width ?? node.measured?.width ?? node.width ?? defaultW
    const h = node.dimensions?.height ?? node.measured?.height ?? node.height ?? defaultH
    return { width: Number(w) || defaultW, height: Number(h) || defaultH }
  }

  /**
   * Pan only (keep zoom): if `nodeId` sits outside the central safeFraction of
   * the usable canvas, shift the viewport so it enters that zone.
   * Retries briefly so Tab-child layout/measure can settle first.
   */
  function ensureNodeVisibleInSafeFraction(
    nodeId: string,
    options?: { safeFraction?: number; animate?: boolean }
  ): void {
    if (!nodeId) return
    const animate = options?.animate !== false
    const safeFraction = options?.safeFraction ?? FIT_PADDING.MIND_MAP_KEEP_VISIBLE_SAFE_FRACTION
    const maxAttempts = 12

    const tryApply = (attempt: number): void => {
      const list = getNodes() as EnsureVisibleNode[]
      const node = Array.isArray(list) ? list.find((n) => n.id === nodeId) : undefined
      if (!node) {
        if (attempt < maxAttempts) {
          requestAnimationFrame(() => tryApply(attempt + 1))
        }
        return
      }

      const { width, height } = getNodeWidthHeight(node)
      const container = canvasContainer.value
      const viewWidth = container?.clientWidth ?? CANVAS.DEFAULT_WIDTH
      const viewHeight = container?.clientHeight ?? CANVAS.DEFAULT_HEIGHT
      const result = computePanToKeepNodeInSafeFraction({
        viewport: getViewport(),
        node: {
          x: node.position?.x ?? 0,
          y: node.position?.y ?? 0,
          width,
          height,
        },
        viewWidth,
        viewHeight,
        safeFraction,
        chromeInsets: getFitChromeInsets(),
      })
      if (!result.changed) return

      setViewport(result.viewport, {
        duration: animate ? ANIMATION.DURATION_NORMAL : 0,
      })
    }

    // Double rAF: wait for Vue Flow write-back after child reload.
    if (typeof requestAnimationFrame === 'function') {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => tryApply(0))
      })
      return
    }
    tryApply(0)
  }

  function getConceptMapFocusNodeIdForFit(): string | null {
    const list = getNodes() as unknown
    if (!Array.isArray(list) || list.length === 0) return null
    const nodes = list as { id: string; data?: unknown }[]
    const byId = nodes.find((n) => n.id === 'topic')
    if (byId) return 'topic'
    const byType = nodes.find(
      (n) =>
        n.data &&
        typeof n.data === 'object' &&
        (n.data as { nodeType?: string }).nodeType === 'topic'
    )
    return byType?.id ?? null
  }

  function handleNodesInitialized(): void {
    if (getNodes().length === 0) return
    if (!fitViewOnInit.value) {
      if (isMindMapDiagramType(diagramStore.type)) {
        // Headless export fits explicitly; skip the animated mind-map fallback.
        if (isMindgraphHeadlessExportSurface()) {
          return
        }
        // Fallback when diagram:loaded did not arm (e.g. emitLoaded: false).
        if (
          hasInitialFitDoneForDiagram.value ||
          pendingFitAfterMindMapBulk ||
          fitAfterLoadTimeoutId != null
        ) {
          return
        }
        hasInitialFitDoneForDiagram.value = true
        setTimeout(
          () => {
            fitToFullCanvas(true)
          },
          Math.max(ANIMATION.FIT_VIEWPORT_DELAY, 450)
        )
        return
      }
      if (diagramStore.type === 'concept_map') {
        if (hasInitialFitDoneForDiagram.value) return
        hasInitialFitDoneForDiagram.value = true
        const dv = diagramStore.data as Record<string, unknown> | null | undefined
        const cmapImportFitPending = dv?.['_import_cmap_fit_view_pending'] === true
        const novakFitPending = isNovakBipartiteConceptMap()
        const isDesktopManual = isDesktopConceptMapManualViewport(diagramStore, uiStore)
        if (isDesktopManual && !cmapImportFitPending && !novakFitPending) {
          return
        }
        setTimeout(
          () => {
            if (dv && typeof dv === 'object' && (cmapImportFitPending || novakFitPending)) {
              if (cmapImportFitPending) delete dv['_import_cmap_fit_view_pending']
              if (novakFitPending) {
                applyNovakMeasuredOverlapGuard()
              }
              fitDiagram(true)
              viewBus.emit('view:fit_completed', { mode: 'cmap_import_hull', animate: true })
              return
            }
            if (!conceptMapInitialTopicFit.value) {
              setViewport({ x: 0, y: 0, zoom: ZOOM.DEFAULT }, { duration: 0 })
              return
            }
            const focusId = getConceptMapFocusNodeIdForFit()
            if (focusId) {
              const fitOptions = {
                nodes: [focusId],
                padding: 0.42,
                duration: ANIMATION.DURATION_NORMAL,
                minZoom: ZOOM.MIN,
                maxZoom: ZOOM.MAX,
                includeHiddenNodes: false,
              } as Parameters<FitViewFn>[0]
              void fitView(fitOptions)
              viewBus.emit('view:fit_completed', { mode: 'concept_map_topic', animate: true })
              return
            }
            setViewport({ x: 0, y: 0, zoom: ZOOM.DEFAULT }, { duration: 0 })
          },
          Math.max(ANIMATION.FIT_VIEWPORT_DELAY, 450)
        )
      }
      return
    }
    if (hasInitialFitDoneForDiagram.value) return
    // Mind maps: reuse diagram:loaded settle path (covers emitLoaded:false readers
    // such as Showcase, where measure-batch must finish before fit).
    if (isMindMapDiagramType(diagramStore.type)) {
      if (pendingFitAfterMindMapBulk || fitAfterLoadTimeoutId != null) return
      scheduleMindMapFitAfterLoad()
      return
    }
    if (diagramStore.type === 'tree_map') {
      if (pendingFitAfterTreeMapMeasure || fitAfterLoadTimeoutId != null) return
      scheduleTreeMapFitAfterLoad()
      return
    }
    hasInitialFitDoneForDiagram.value = true
    setTimeout(() => {
      viewBus.emit('view:fit_to_canvas_requested', { animate: true })
    }, ANIMATION.FIT_VIEWPORT_DELAY)
  }

  function scheduleFitAfterStructuralNodeChange(hasFitTriggeringChange: boolean): void {
    if (
      !hasFitTriggeringChange ||
      diagramStore.type === 'concept_map' ||
      isMindMapDiagramType(diagramStore.type) ||
      (diagramStore.type === 'tree_map' && diagramStore.layoutMeasureSettling) ||
      !fitViewOnInit.value ||
      getNodes().length === 0
    ) {
      return
    }
    if (fitFromNodesChangeTimeoutId) clearTimeout(fitFromNodesChangeTimeoutId)
    fitFromNodesChangeTimeoutId = setTimeout(() => {
      fitFromNodesChangeTimeoutId = null
      viewBus.emit('view:fit_to_canvas_requested', { animate: true })
    }, ANIMATION.FIT_DELAY)
  }

  function clearFitTimersOnUnmount(): void {
    if (fitFromNodesChangeTimeoutId) {
      clearTimeout(fitFromNodesChangeTimeoutId)
      fitFromNodesChangeTimeoutId = null
    }
    pendingFitAfterMindMapBulk = false
    pendingFitAfterTreeMapMeasure = false
    clearFitAfterLoadTimer()
    fitEventUnsubscribers.forEach((unsub) => unsub())
    fitEventUnsubscribers.length = 0
  }

  watch(
    () => nodesLength.value,
    (newLength, oldLength) => {
      if (!fitViewOnInit.value || newLength === 0) return
      if (oldLength === undefined) return
      if (diagramStore.type === 'concept_map') return
      if (diagramStore.type === 'tree_map' && diagramStore.layoutMeasureSettling) return
      setTimeout(() => {
        viewBus.emit('view:fit_to_canvas_requested', { animate: true })
      }, ANIMATION.FIT_DELAY)
    }
  )

  watch(
    () => panelsStore.anyPanelOpen,
    (isOpen, wasOpen) => {
      if (!fitViewOnInit.value) return
      if (diagramStore.type === 'concept_map') return
      if (nodesLength.value > 0 && isOpen !== wasOpen) {
        setTimeout(() => fitDiagram(true), ANIMATION.PANEL_DELAY)
      }
    }
  )

  watch(
    () => [
      panelsStore.mindmatePanel.isOpen,
      panelsStore.propertyPanel.isOpen,
      panelsStore.diagramBrainstormPanel.isOpen,
    ],
    () => {
      if (!fitViewOnInit.value) return
      if (diagramStore.type === 'concept_map') return
      if (nodesLength.value > 0) {
        setTimeout(() => fitDiagram(true), ANIMATION.PANEL_DELAY)
      }
    }
  )

  watch(
    () => presentationRailOpen.value,
    (active, wasActive) => {
      if (!fitViewOnInit.value) return
      if (diagramStore.type === 'concept_map') return
      if (active === wasActive) return
      if (active && getNodes().length > 0) {
        setTimeout(() => fitDiagram(true), ANIMATION.FIT_VIEWPORT_DELAY)
      }
    }
  )

  watch(
    () => Boolean(presentationRailOpen.value && presentationToolIsNotTimer.value),
    () => {
      if (!fitViewOnInit.value) return
      if (diagramStore.type === 'concept_map') return
      if (!presentationRailOpen.value || getNodes().length === 0) return
      setTimeout(() => fitDiagram(true), ANIMATION.FIT_VIEWPORT_DELAY)
    }
  )

  watch(
    () => mindMapV2Chrome.value,
    (isV2, wasV2) => {
      if (wasV2 === undefined) return
      if (!isMindMapDiagramType(diagramStore.type)) return
      if (getNodes().length === 0) return
      setTimeout(() => {
        if (isV2) {
          fitToFullCanvas(true)
          return
        }
        viewBus.emit('view:fit_to_canvas_requested', { animate: true })
      }, ANIMATION.FIT_VIEWPORT_DELAY)
    }
  )

  return {
    isFittedForPanel,
    hasInitialFitDoneForDiagram,
    handleViewportChange,
    handleNodesInitialized,
    fitToFullCanvas,
    fitWithPanel,
    fitDiagram,
    fitForExport,
    fitToNodes,
    ensureNodeVisibleInSafeFraction,
    scheduleFitAfterStructuralNodeChange,
    clearFitTimersOnUnmount,
  }
}

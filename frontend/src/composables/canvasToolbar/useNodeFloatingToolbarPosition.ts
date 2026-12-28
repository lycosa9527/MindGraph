import { type Ref, nextTick, onUnmounted, ref, watch } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'

const TOOLBAR_GAP_PX = 10
const VIEW_PAD_PX = 8
/** Fallback before the teleported bar has been measured. */
const ESTIMATED_TOOLBAR_HEIGHT_PX = 40
const ESTIMATED_TOOLBAR_WIDTH_PX = 360
/** Concept-map link handle on a selected concept node (not relationship labels). */
const CONCEPT_NODE_LINK_HANDLE_SELECTOR = '[data-mg-concept-link-handle]'

export type FloatingToolbarPlacement = 'above' | 'below'

export type FloatingToolbarPosition = {
  left: number
  top: number
  visible: boolean
  placement: FloatingToolbarPlacement
}

export type FloatingToolbarSize = {
  width: number
  height: number
}

type RectBox = {
  left: number
  top: number
  right: number
  bottom: number
}

function hiddenPosition(): FloatingToolbarPosition {
  return { left: 0, top: 0, visible: false, placement: 'above' }
}

function unionRect(a: RectBox, b: RectBox): RectBox {
  return {
    left: Math.min(a.left, b.left),
    top: Math.min(a.top, b.top),
    right: Math.max(a.right, b.right),
    bottom: Math.max(a.bottom, b.bottom),
  }
}

function rectFromDom(rect: DOMRectReadOnly): RectBox {
  return {
    left: rect.left,
    top: rect.top,
    right: rect.right,
    bottom: rect.bottom,
  }
}

function visibleConceptLinkHandleRect(nodeEl: Element): RectBox | null {
  const handle = nodeEl.querySelector(CONCEPT_NODE_LINK_HANDLE_SELECTOR)
  if (!handle) return null
  const rect = handle.getBoundingClientRect()
  if (rect.width < 1 || rect.height < 1) return null
  return rectFromDom(rect)
}

function resolveAboveBelowAnchor(options: {
  nodeBounds: RectBox
  containerBounds: RectBox
  height: number
  width: number
  gap: number
  pad: number
}): FloatingToolbarPosition {
  const { nodeBounds, containerBounds, height, width, gap, pad } = options
  const centerX = (nodeBounds.left + nodeBounds.right) / 2
  const aboveAnchorY = nodeBounds.top - gap
  const belowAnchorY = nodeBounds.bottom + gap

  const fitsAbove = aboveAnchorY - height >= containerBounds.top + pad
  const fitsBelow = belowAnchorY + height <= containerBounds.bottom - pad

  let placement: FloatingToolbarPlacement = 'above'
  let top = aboveAnchorY

  if (!fitsAbove && fitsBelow) {
    placement = 'below'
    top = belowAnchorY
  } else if (!fitsAbove && !fitsBelow) {
    const spaceAbove = aboveAnchorY - (containerBounds.top + pad)
    const spaceBelow = containerBounds.bottom - pad - belowAnchorY
    if (spaceBelow > spaceAbove) {
      placement = 'below'
      top = Math.min(belowAnchorY, containerBounds.bottom - pad - height)
      top = Math.max(top, containerBounds.top + pad)
    } else {
      placement = 'above'
      top = Math.max(aboveAnchorY, containerBounds.top + pad + height)
      top = Math.min(top, containerBounds.bottom - pad)
    }
  }

  const halfWidth = width / 2
  const minCenterX = containerBounds.left + pad + halfWidth
  const maxCenterX = containerBounds.right - pad - halfWidth
  let left: number
  if (minCenterX <= maxCenterX) {
    left = Math.min(Math.max(centerX, minCenterX), maxCenterX)
  } else {
    left = (containerBounds.left + containerBounds.right) / 2
  }

  return { left, top, visible: true, placement }
}

/**
 * Keep the bar in the usual above-node slot, shifted so it sits beside the link icon.
 * `left` stays the bar center so the existing CSS transform still applies.
 */
function resolveBesideLinkHandleAnchor(options: {
  nodeBounds: RectBox
  handleBounds: RectBox
  containerBounds: RectBox
  height: number
  width: number
  gap: number
  pad: number
}): FloatingToolbarPosition | null {
  const { nodeBounds, handleBounds, containerBounds, height, width, gap, pad } = options
  const top = nodeBounds.top - gap
  if (top - height < containerBounds.top + pad) {
    return null
  }

  const halfWidth = width / 2
  const minLeft = containerBounds.left + pad
  const maxRight = containerBounds.right - pad
  const spaceRight = maxRight - (handleBounds.right + gap)
  const spaceLeft = handleBounds.left - gap - minLeft
  const preferRight = spaceRight >= spaceLeft
  const sides: Array<'left' | 'right'> = preferRight ? ['right', 'left'] : ['left', 'right']

  for (const side of sides) {
    if (side === 'right' && spaceRight >= width) {
      return {
        left: handleBounds.right + gap + halfWidth,
        top,
        visible: true,
        placement: 'above',
      }
    }
    if (side === 'left' && spaceLeft >= width) {
      return {
        left: handleBounds.left - gap - halfWidth,
        top,
        visible: true,
        placement: 'above',
      }
    }
  }

  return null
}

/**
 * Anchor the floating toolbar so it stays inside the canvas container.
 * Prefer above the selection; flip below when fit-to-screen leaves no room on top.
 * When a concept-map link handle is visible, sit beside that icon.
 */
export function resolveFloatingToolbarAnchor(options: {
  nodeBounds: RectBox
  containerBounds: RectBox
  toolbarHeight?: number
  toolbarWidth?: number
  gapPx?: number
  padPx?: number
  /** Visible concept-map link handle; toolbar prefers the handle's side. */
  besideHandle?: RectBox | null
}): FloatingToolbarPosition {
  const gap = options.gapPx ?? TOOLBAR_GAP_PX
  const pad = options.padPx ?? VIEW_PAD_PX
  const height = options.toolbarHeight ?? ESTIMATED_TOOLBAR_HEIGHT_PX
  const width = options.toolbarWidth ?? ESTIMATED_TOOLBAR_WIDTH_PX
  const { nodeBounds, containerBounds } = options
  const handle = options.besideHandle

  if (handle) {
    const beside = resolveBesideLinkHandleAnchor({
      nodeBounds,
      handleBounds: handle,
      containerBounds,
      height,
      width,
      gap,
      pad,
    })
    if (beside) return beside
    return resolveAboveBelowAnchor({
      nodeBounds: unionRect(nodeBounds, handle),
      containerBounds,
      height,
      width,
      gap,
      pad,
    })
  }

  return resolveAboveBelowAnchor({
    nodeBounds,
    containerBounds,
    height,
    width,
    gap,
    pad,
  })
}

export function useNodeFloatingToolbarPosition(options: {
  containerRef: Ref<HTMLElement | null>
  selectedNodeIds: Ref<string[]>
  /** When false, toolbar hides immediately (no rAF delay). */
  enabled: Ref<boolean>
  /** Measured bar size from the mounted toolbar (preferred over estimates). */
  toolbarSize?: Ref<FloatingToolbarSize | null>
}) {
  const position = ref<FloatingToolbarPosition>(hiddenPosition())

  let rafId = 0

  function hide() {
    cancelAnimationFrame(rafId)
    rafId = 0
    position.value = hiddenPosition()
  }

  function measure() {
    const ids = options.selectedNodeIds.value
    const container = options.containerRef.value
    if (!options.enabled.value || ids.length === 0 || !container) {
      hide()
      return
    }

    let minLeft = Infinity
    let minTop = Infinity
    let maxRight = -Infinity
    let maxBottom = -Infinity
    let found = 0
    let handle: RectBox | null = null
    let handleCount = 0

    for (const nodeId of ids) {
      const nodeEl = container.querySelector(`.vue-flow__node[data-id="${nodeId}"]`)
      if (!nodeEl) continue
      const nodeRect = nodeEl.getBoundingClientRect()
      minLeft = Math.min(minLeft, nodeRect.left)
      minTop = Math.min(minTop, nodeRect.top)
      maxRight = Math.max(maxRight, nodeRect.right)
      maxBottom = Math.max(maxBottom, nodeRect.bottom)
      found += 1

      const handleRect = visibleConceptLinkHandleRect(nodeEl)
      if (!handleRect) continue
      handleCount += 1
      handle = handle ? unionRect(handle, handleRect) : handleRect
    }

    if (found === 0) {
      hide()
      return
    }

    const measured = options.toolbarSize?.value
    const containerBounds = container.getBoundingClientRect()
    let nodeBounds: RectBox = {
      left: minLeft,
      top: minTop,
      right: maxRight,
      bottom: maxBottom,
    }
    const besideHandle = handleCount === 1 ? handle : null
    if (handle && handleCount > 1) {
      nodeBounds = unionRect(nodeBounds, handle)
    }

    position.value = resolveFloatingToolbarAnchor({
      nodeBounds,
      containerBounds: rectFromDom(containerBounds),
      toolbarWidth: measured && measured.width > 0 ? measured.width : undefined,
      toolbarHeight: measured && measured.height > 0 ? measured.height : undefined,
      besideHandle,
    })
  }

  function scheduleMeasure() {
    // Suppressors (e.g. open modal) must clear the teleported toolbar in the same tick.
    if (!options.enabled.value || options.selectedNodeIds.value.length === 0) {
      hide()
      return
    }
    cancelAnimationFrame(rafId)
    rafId = requestAnimationFrame(() => {
      void nextTick(measure)
    })
  }

  watch(
    () =>
      [
        options.selectedNodeIds.value.join('|'),
        options.enabled.value,
        options.toolbarSize?.value?.width ?? 0,
        options.toolbarSize?.value?.height ?? 0,
      ] as const,
    scheduleMeasure,
    { immediate: true }
  )

  const unsubEditorOpening = eventBus.on('node_editor:opening', () => {
    scheduleMeasure()
  })
  const unsubEditorClosed = eventBus.on('node_editor:closed', () => {
    scheduleMeasure()
  })

  onUnmounted(() => {
    unsubEditorOpening()
    unsubEditorClosed()
    cancelAnimationFrame(rafId)
  })

  return {
    position,
    scheduleMeasure,
  }
}

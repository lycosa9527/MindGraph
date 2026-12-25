/**
 * Thinking-map Advanced layout: persist `_diagram_layout` and relayout.
 */
import { isThinkingMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import {
  type ThinkingMapLayoutOverrides,
  compactThinkingMapLayoutOverrides,
  isThinkingMapLayoutType,
  resolveThinkingMapLayout,
  sanitizeThinkingMapLayoutOverrides,
} from '@/config/thinkingMapLayoutOverrides'
import { relayoutDoubleBubbleMap } from '@/stores/specLoader/doubleBubbleMap'
import { readMindMapAdornments } from '@/utils/mindMapAdornments'

import { emitCtxEvent } from './events'
import { isDiagramPresentationReadOnly } from './presentationReadOnlyGuard'
import type { DiagramContext } from './types'

export function useThinkingMapLayoutSlice(ctx: DiagramContext) {
  const { data } = ctx

  function applyThinkingMapLayout(
    next: ThinkingMapLayoutOverrides | null,
    options?: { recordHistory?: boolean }
  ): void {
    if (!data.value) return
    if (isDiagramPresentationReadOnly(ctx)) return
    const type = ctx.type.value
    if (!isThinkingMapLayoutType(type)) return
    const resolved = resolveThinkingMapLayout(type, next ?? undefined)
    const compact = compactThinkingMapLayoutOverrides(type, resolved)
    if (compact) {
      data.value._diagram_layout = compact
    } else {
      delete data.value._diagram_layout
    }
    if (type === 'double_bubble_map') {
      data.value.nodes = relayoutDoubleBubbleMap(
        data.value.nodes,
        readMindMapAdornments(data.value)
      )
    }
    ctx.nodeDimensions.value = {}
    ctx.topicNodeWidth.value = null
    ctx.layoutRecalcTrigger.value += 1
    if (options?.recordHistory !== false) {
      ctx.pushHistory(next ? 'Change thinking map layout' : 'Reset thinking map layout')
    }
    emitCtxEvent(ctx, 'diagram:style_changed', { layout: compact ?? null })
  }

  function setThinkingMapLayoutKnob(
    key: string,
    value: number,
    options?: { recordHistory?: boolean }
  ): void {
    if (!data.value) return
    const type = ctx.type.value
    if (!isThinkingMapDiagramType(type)) return
    const current = sanitizeThinkingMapLayoutOverrides(type, data.value._diagram_layout) ?? {}
    applyThinkingMapLayout({ ...current, [key]: value }, options)
  }

  return {
    applyThinkingMapLayout,
    setThinkingMapLayoutKnob,
  }
}

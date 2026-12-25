/**
 * Horizontal flow maps run left to right, then U-turn.
 * After five steps the next step sits under the last one and the row
 * runs back the other way. The following row turns again.
 */
import { FLOW_SUBSTEP_OFFSET_X, FLOW_SUBSTEP_SPACING } from '@/composables/diagrams/layoutConfig'
import { readFlowMapLayout } from '@/config/thinkingMapLayoutOverrides'
import type { Connection, DiagramNode } from '@/types'
import { FLOW_TOPIC_NODE_ID } from '@/utils/flowMapIdentity'
import { type SerpentineSlot, placeSerpentine, serpentineSlot } from '@/utils/layout/serpentine'

import { orderFlowStepNodes, resolveFlowMapOrientation } from './flowMapSubsteps'

export interface FlowSerpentineBox {
  footprintWidth: number
  stepWidth: number
  stepHeight: number
  /** Height hanging under the step (substeps), including the gap above them. */
  belowHeight: number
}

export interface FlowSerpentinePlacement extends SerpentineSlot {
  centerX: number
  stepX: number
  stepY: number
}

export interface FlowEdgePorts {
  sourcePosition: 'top' | 'bottom' | 'left' | 'right'
  targetPosition: 'top' | 'bottom' | 'left' | 'right'
  sourceHandle: string
  targetHandle: string
}

const TOPIC_TO_FIRST_STEP: FlowEdgePorts = {
  sourcePosition: 'right',
  targetPosition: 'left',
  sourceHandle: 'right',
  targetHandle: 'left',
}

export function flowStepSlot(
  index: number,
  perRow = readFlowMapLayout().stepsPerRow
): SerpentineSlot {
  return serpentineSlot(index, perRow)
}

export function isFlowReturnRow(index: number): boolean {
  return index >= 0 && flowStepSlot(index).direction === 'rtl'
}

/** The same visible order as placement, even with gaps in saved step indices. */
export function flowStepInsertionAxis(
  nodes: DiagramNode[]
): (id: string) => 'vertical' | 'ltr' | 'rtl' {
  const topic = nodes.find((node) => node.id === FLOW_TOPIC_NODE_ID)
  const steps = orderFlowStepNodes(nodes)
  if (resolveFlowMapOrientation(topic, steps) === 'vertical') return () => 'vertical'
  const slots = new Map(steps.map((node, index) => [node.id, index]))
  return (id) => (isFlowReturnRow(slots.get(id) ?? -1) ? 'rtl' : 'ltr')
}

/** Extra height under a step once its substeps are stacked vertically. */
export function flowSubstepStackExtent(heights: readonly number[]): number {
  if (heights.length === 0) return 0
  const stack =
    heights.reduce((sum, height) => sum + height, 0) + FLOW_SUBSTEP_SPACING * (heights.length - 1)
  return FLOW_SUBSTEP_OFFSET_X + stack
}

/** Extra height under a step when substeps sit in one horizontal row. */
export function flowSubstepRowExtent(heights: readonly number[]): number {
  if (heights.length === 0) return 0
  return FLOW_SUBSTEP_OFFSET_X + Math.max(...heights)
}

/** Width of a horizontal substep row (gaps between pills). */
export function flowSubstepRowWidth(widths: readonly number[]): number {
  if (widths.length === 0) return 0
  return widths.reduce((sum, width) => sum + width, 0) + FLOW_SUBSTEP_SPACING * (widths.length - 1)
}

export function placeFlowSerpentine(
  groups: readonly FlowSerpentineBox[],
  originX: number,
  firstRowCenterY: number,
  columnGap = readFlowMapLayout().stepGap,
  rowGap = readFlowMapLayout().rowGap
): FlowSerpentinePlacement[] {
  const cells = groups.map((group) => ({
    width: group.footprintWidth,
    above: group.stepHeight / 2,
    below: group.stepHeight / 2 + group.belowHeight,
  }))
  return placeSerpentine(
    cells,
    readFlowMapLayout().stepsPerRow,
    originX,
    firstRowCenterY,
    columnGap,
    rowGap
  ).map((cell, index) => {
    const group = groups[index]
    const centerX = cell.columnLeft + cell.columnWidth / 2
    return {
      row: cell.row,
      column: cell.column,
      direction: cell.direction,
      centerX,
      stepX: centerX - group.stepWidth / 2,
      stepY: cell.rowCenterY - group.stepHeight / 2,
    }
  })
}

/** Ports for the arrow that joins two consecutive steps on a horizontal flow. */
export function flowSerpentineStepPorts(
  sourceIndex: number,
  targetIndex: number,
  perRow = readFlowMapLayout().stepsPerRow
): FlowEdgePorts {
  const from = flowStepSlot(sourceIndex, perRow)
  const to = flowStepSlot(targetIndex, perRow)
  if (from.row !== to.row) {
    // Step out past the outer side, drop, then come back into the next step.
    if (from.direction === 'ltr') {
      return {
        sourcePosition: 'right',
        targetPosition: 'right',
        sourceHandle: 'right',
        targetHandle: 'right-target',
      }
    }
    return {
      sourcePosition: 'left',
      targetPosition: 'left',
      sourceHandle: 'left-source',
      targetHandle: 'left',
    }
  }
  if (to.direction === 'rtl') {
    return {
      sourcePosition: 'left',
      targetPosition: 'right',
      sourceHandle: 'left-source',
      targetHandle: 'right-target',
    }
  }
  return {
    sourcePosition: 'right',
    targetPosition: 'left',
    sourceHandle: 'right',
    targetHandle: 'left',
  }
}

/**
 * Point main-flow arrows along the serpentine. Substep branches are left alone.
 * Vertical flows stay top-to-bottom.
 */
export function createFlowHandleResolver(
  nodes: DiagramNode[],
  perRow = readFlowMapLayout().stepsPerRow
): (edge: Connection) => Connection {
  const topic = nodes.find((node) => node.id === FLOW_TOPIC_NODE_ID || node.type === 'topic')
  const steps = orderFlowStepNodes(nodes)
  if (resolveFlowMapOrientation(topic, steps) === 'vertical') return (edge) => edge

  // Match placement: saved step indices can have gaps, but rendered rows never do.
  const slots = new Map(steps.map((node, index) => [node.id, index]))
  return (edge) => {
    const target = slots.get(edge.target)
    if (target === undefined) return edge
    if (edge.source === topic?.id) return { ...edge, ...TOPIC_TO_FIRST_STEP }
    const source = slots.get(edge.source)
    if (source === undefined) return edge
    return { ...edge, ...flowSerpentineStepPorts(source, target, perRow) }
  }
}

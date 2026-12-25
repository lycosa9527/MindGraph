import { computed, ref } from 'vue'

import { bridgeMapEditIds } from '@/utils/bridgeMapIdentity'
import { isMindMapBranchId } from '@/utils/mindMapLocation'
import type { MindMapBranchSpec } from '@/utils/mindMapSubgraphMerge'

import {
  publishHierarchicalClipboard,
  resolveCanvasPasteIntent,
} from './hierarchicalClipboardCodec'
import { extractHierarchicalClipboard } from './hierarchicalClipboardExtract'
import {
  type HierarchicalClipboardPasteDeps,
  pasteHierarchicalClipboard,
} from './hierarchicalClipboardPaste'
import type { HierarchicalClipboard } from './hierarchicalClipboardTypes'
import type { DiagramContext } from './types'

export type CopyPasteDeleteDeps = {
  removeMindMapNodes: (nodeIds: string[]) => number
  removeTreeMapNodes: (nodeIds: string[]) => number
  removeBraceMapNodes: (nodeIds: string[]) => number
  removeNode: (nodeId: string) => boolean
  pasteMindMapClipboardBranches: (
    anchorNodeId: string,
    branches: MindMapBranchSpec[],
    historyLabel?: string
  ) => boolean
}

export function useCopyPasteSlice(ctx: DiagramContext, deps: CopyPasteDeleteDeps) {
  const { data, selectedNodes } = ctx
  const hierarchicalClipboard = ref<HierarchicalClipboard | null>(null)

  const canPaste = computed(() => hierarchicalClipboard.value !== null)

  const pasteDeps: HierarchicalClipboardPasteDeps = {
    pasteMindMapClipboardBranches: deps.pasteMindMapClipboardBranches,
  }

  function resolveCopyNodeIds(explicitNodeIds?: string[]): string[] {
    if (explicitNodeIds && explicitNodeIds.length > 0) {
      return explicitNodeIds
    }
    return [...selectedNodes.value]
  }

  function rememberClipboard(clip: HierarchicalClipboard): void {
    hierarchicalClipboard.value = clip
    publishHierarchicalClipboard(clip)
  }

  function readHierarchicalClipboard(): HierarchicalClipboard | null {
    return hierarchicalClipboard.value
  }

  function copySelectedNodes(explicitNodeIds?: string[]): boolean {
    if (!data.value?.nodes || !ctx.type.value) return false
    const nodeIds = resolveCopyNodeIds(explicitNodeIds)
    if (nodeIds.length === 0) return false

    const clip = extractHierarchicalClipboard({
      diagramType: ctx.type.value,
      data: data.value,
      nodeIds,
      getMindMapDescendantIds: ctx.getMindMapDescendantIds,
      getTreeMapDescendantIds: ctx.getTreeMapDescendantIds,
    })
    if (!clip) return false

    rememberClipboard(clip)
    return true
  }

  function cutSelectedNodes(explicitNodeIds?: string[]): boolean {
    let ids = resolveCopyNodeIds(explicitNodeIds)
    if (ctx.type.value === 'bridge_map') {
      const nodes = data.value?.nodes ?? []
      ids = [...new Set(ids.flatMap((id) => bridgeMapEditIds(nodes, id)))]
      if (!ids.length) return false
    }
    if (!copySelectedNodes(ids)) return false
    const clip = hierarchicalClipboard.value
    if (!clip) return false
    deleteNodesForClipboard(clip.sourceNodeIds)
    return true
  }

  function deleteNodesForClipboard(nodeIds: string[]): void {
    const diagramType = ctx.type.value
    if (!diagramType) return

    if (diagramType === 'mindmap' || diagramType === 'mind_map') {
      deps.removeMindMapNodes(nodeIds.filter((id) => isMindMapBranchId(id, ctx.data.value?.nodes)))
      return
    }
    if (diagramType === 'tree_map') {
      deps.removeTreeMapNodes(nodeIds)
      return
    }
    if (diagramType === 'brace_map') {
      deps.removeBraceMapNodes(nodeIds)
      return
    }
    nodeIds.forEach((id) => {
      deps.removeNode(id)
    })
  }

  function pasteClipboardAt(options: {
    anchorNodeId?: string
    flowPosition?: { x: number; y: number }
  }): boolean {
    const clip = hierarchicalClipboard.value
    if (!clip || !ctx.type.value) return false

    return pasteHierarchicalClipboard(ctx, pasteDeps, clip, options)
  }

  function pasteFromClipboardText(
    clipboardText: string,
    options: {
      anchorNodeId?: string
      flowPosition?: { x: number; y: number }
    }
  ): boolean {
    const intent = resolveCanvasPasteIntent(clipboardText, hierarchicalClipboard.value !== null)
    if (intent.kind !== 'nodes') return false
    if (intent.clip) hierarchicalClipboard.value = intent.clip
    return pasteClipboardAt(options)
  }

  function clearCopiedNodes(): void {
    hierarchicalClipboard.value = null
  }

  return {
    canPaste,
    copySelectedNodes,
    cutSelectedNodes,
    pasteClipboardAt,
    pasteFromClipboardText,
    clearCopiedNodes,
    readHierarchicalClipboard,
  }
}

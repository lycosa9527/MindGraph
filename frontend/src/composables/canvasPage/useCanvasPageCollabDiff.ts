import { type Ref, nextTick, watch } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramTranslateUiStore } from '@/stores/diagramTranslateUi'
import type { DiagramNode } from '@/types/diagram'
import {
  applyForeignLockToOutboundConnections,
  applyForeignLockToOutboundNodes,
  asReadonlyIdSet,
} from '@/utils/collabRemoteEchoFilter'
import { mindMapLiveSpecExtrasFingerprint } from '@/utils/mindMapLiveSpecExtras'

import { calculateDiff } from './diagramDiff'

interface CanvasDiagramData {
  nodes?: unknown[]
  connections?: unknown[]
  type?: string
  _node_styles?: unknown
  _mindmap_theme?: unknown
  _mindmap_diagram_style?: unknown
  _mindmap_canvas?: unknown
  _collapsed_paths?: unknown
}

interface UseCanvasPageCollabDiffOptions {
  workshopCode: Ref<string | null>
  applyingRemoteCollabPatch: Ref<boolean>
  getDiagramData: () => CanvasDiagramData | null | undefined
  /** Full diagram document for workshop when granular patch exceeds server caps (see backend validate). */
  getSpecForWorkshopUpdate?: () => Record<string, unknown> | null
  mergeGranularUpdate: (
    nodes?: Array<Record<string, unknown>>,
    connections?: Array<Record<string, unknown>>,
    deletedNodeIds?: string[],
    deletedConnectionIds?: string[]
  ) => boolean
  clearRedoStack: () => void
  updateNode: (id: string, patch: Partial<DiagramNode>) => void
  sendUpdate: (
    spec?: Record<string, unknown>,
    nodes?: Array<Record<string, unknown>>,
    connections?: Array<Record<string, unknown>>,
    deletedNodeIds?: string[],
    deletedConnectionIds?: string[]
  ) => string | null
  /** Node ids another collaborator is text-editing (layout-only outbound). */
  getForeignLockedNodeIds?: () => ReadonlySet<string>
  /** Write display layout into Pinia as part of a remote WS apply (no timer). */
  absorbRemoteLayout?: () => void
  /** True while an outbound ``update`` is queued or in flight (FIFO backpressure). */
  hasPendingOutbound?: () => boolean
  /** False until this socket has applied the room snapshot. Diffs before that describe the private canvas. */
  isServerBaselineReady?: () => boolean
}

/** Must match ``routers/api/workshop_ws_handlers_update_validate.py`` granular limits. */
const MAX_GRANULAR_NODES = 100
const MAX_GRANULAR_CONNECTIONS = 200
const MAX_DELETED_NODE_IDS = 200
const MAX_DELETED_CONNECTION_IDS = 200

export function useCanvasPageCollabDiff(options: UseCanvasPageCollabDiffOptions) {
  let previousNodes: Array<Record<string, unknown>> = []
  let previousConnections: Array<Record<string, unknown>> = []
  let previousMindMapExtrasFp = ''
  let diffDirty = false
  let diffFlushScheduled = false

  /** Pre-send node clones for ``update_partial_filtered`` rollback. */
  const preSendNodeSnapshots = new Map<string, Record<string, unknown>>()

  function clearPendingDiff(): void {
    diffDirty = false
    diffFlushScheduled = false
  }

  function absorbRemoteApplyLayout(): void {
    options.absorbRemoteLayout?.()
    syncPreviousFromCurrent()
  }

  function extrasFingerprintFromData(data: CanvasDiagramData | null | undefined): string {
    if (!data) return ''
    return JSON.stringify({
      mindMap: mindMapLiveSpecExtrasFingerprint(data as Record<string, unknown>),
      diagramLayout: (data as { _diagram_layout?: unknown })._diagram_layout ?? null,
    })
  }

  function syncPreviousFromCurrent(): void {
    const current = options.getDiagramData()
    if (current) {
      previousNodes = JSON.parse(JSON.stringify(current.nodes ?? []))
      previousConnections = JSON.parse(JSON.stringify(current.connections ?? []))
      previousMindMapExtrasFp = extrasFingerprintFromData(current)
    }
  }

  function sendFullSpecOrNull(reason: string): boolean {
    if (!options.getSpecForWorkshopUpdate) return false
    const fullSpec = options.getSpecForWorkshopUpdate()
    if (!fullSpec) return false
    if (import.meta.env.DEV) {
      console.log('[CollabDebug] runDiffAndSend full-spec', { reason })
    }
    options.sendUpdate(fullSpec)
    syncPreviousFromCurrent()
    return true
  }

  function onGranularUpdate(
    nodes?: Array<Record<string, unknown>>,
    connections?: Array<Record<string, unknown>>,
    deletedNodeIds?: string[],
    deletedConnectionIds?: string[]
  ): void {
    if (!nodes && !connections && !deletedNodeIds?.length && !deletedConnectionIds?.length) {
      return
    }
    if (import.meta.env.DEV) {
      console.log('[CollabDebug] onGranularUpdate merging', {
        inNodes: nodes?.length ?? 0,
        inConns: connections?.length ?? 0,
        inDelNodes: deletedNodeIds?.length ?? 0,
        inDelConns: deletedConnectionIds?.length ?? 0,
      })
    }
    const appliedNodeIds = (nodes ?? [])
      .map((row) => (typeof row.id === 'string' ? row.id : ''))
      .filter((id) => id.length > 0)
    // Hold outbound before merge so we never echo stale Pinia as a full spec.
    options.applyingRemoteCollabPatch.value = true
    try {
      const ok = options.mergeGranularUpdate(
        nodes,
        connections,
        deletedNodeIds,
        deletedConnectionIds
      )
      if (import.meta.env.DEV) {
        console.log('[CollabDebug] mergeGranularUpdate result', ok)
      }
      options.clearRedoStack()
      absorbRemoteApplyLayout()
      clearPendingDiff()
    } finally {
      // Vue computed layout runs after this WS apply mutates Pinia. Stay in
      // apply until that flush write-back is absorbed — no wall-clock hold.
      nextTick(() => {
        absorbRemoteApplyLayout()
        options.applyingRemoteCollabPatch.value = false
        eventBus.emit('workshop:remote-patch-applied', { nodeIds: appliedNodeIds })
      })
    }
  }

  function runDiffAndSend(): void {
    diffDirty = false
    const currentData = options.getDiagramData()
    if (!currentData?.nodes) {
      if (import.meta.env.DEV) {
        console.log('[CollabDebug] runDiffAndSend short-circuit reason=no-data')
      }
      return
    }
    if (!options.workshopCode.value) {
      if (import.meta.env.DEV) {
        console.log('[CollabDebug] runDiffAndSend short-circuit reason=no-workshop')
      }
      previousNodes = JSON.parse(JSON.stringify(currentData.nodes))
      previousConnections = JSON.parse(JSON.stringify(currentData.connections || []))
      previousMindMapExtrasFp = extrasFingerprintFromData(currentData)
      return
    }
    if (options.isServerBaselineReady && !options.isServerBaselineReady()) {
      return
    }
    if (options.applyingRemoteCollabPatch.value) {
      if (import.meta.env.DEV) {
        console.log('[CollabDebug] runDiffAndSend short-circuit reason=applying-remote-patch')
      }
      return
    }

    if (import.meta.env.DEV) {
      console.log('[CollabDebug] runDiffAndSend entry', {
        workshopCode: options.workshopCode.value,
        nodes: currentData.nodes.length,
        conns: (currentData.connections || []).length,
      })
    }

    const currentNodes = currentData.nodes as Array<{ id: string }>
    const currentConnections = (currentData.connections ?? []) as Array<{ id: string }>
    const currentExtrasFp = extrasFingerprintFromData(currentData)
    const mindMapExtrasChanged = currentExtrasFp !== previousMindMapExtrasFp

    // Style/theme/collapse live outside granular node patches. When they change,
    // replace the Redis live_spec with the full Pinia save document.
    if (mindMapExtrasChanged && sendFullSpecOrNull('mindmap-extras-changed')) {
      return
    }

    const changedNodesRaw = calculateDiff(previousNodes as Array<{ id: string }>, currentNodes)
    const foreignLockedIds = asReadonlyIdSet(options.getForeignLockedNodeIds?.())
    const changedNodes = applyForeignLockToOutboundNodes(
      changedNodesRaw as Array<Record<string, unknown>>,
      foreignLockedIds
    )
    const changedConnections = applyForeignLockToOutboundConnections(
      calculateDiff(previousConnections as Array<{ id: string }>, currentConnections) as Array<
        Record<string, unknown>
      >,
      foreignLockedIds
    )

    const currentNodeIds = new Set(currentNodes.map((n) => n.id))
    const deletedNodeIds = (previousNodes as Array<{ id: string }>)
      .filter((n) => n.id && !currentNodeIds.has(n.id) && !foreignLockedIds.has(n.id))
      .map((n) => n.id)

    const previousConnectionIds = new Set(
      (previousConnections as Array<{ id: string }>).map((c) => c.id)
    )
    const currentConnectionIds = new Set(currentConnections.map((c) => c.id))
    const deletedConnectionIds = (previousConnections as Array<{ id: string }>)
      .filter((c) => c.id && !currentConnectionIds.has(c.id))
      .map((c) => c.id)

    // Mind map sibling SoT = connection order. Tag new edges so Redis merge
    // inserts beside the previous sibling instead of appending at list end.
    const connectionsForSend = changedConnections.map((conn) => {
      const row = conn as Record<string, unknown>
      const id = typeof row.id === 'string' ? row.id : ''
      if (!id || previousConnectionIds.has(id)) return row
      const source = typeof row.source === 'string' ? row.source : ''
      if (!source) return row
      const siblings = currentConnections.filter(
        (c) => (c as { source?: string }).source === source
      ) as Array<{ id: string; target?: string }>
      const idx = siblings.findIndex((c) => c.id === id)
      if (idx <= 0) return row
      const prevTarget = siblings[idx - 1]?.target
      if (typeof prevTarget !== 'string' || !prevTarget) return row
      return { ...row, insert_after_target: prevTarget }
    })

    if (import.meta.env.DEV) {
      console.log('[CollabDebug] runDiffAndSend diff', {
        changedNodes: changedNodes.length,
        changedConns: changedConnections.length,
        deletedNodes: deletedNodeIds.length,
        deletedConns: deletedConnectionIds.length,
        sampleNodeId: (changedNodes[0] as Record<string, unknown> | undefined)?.id,
        sampleDeletedId: deletedNodeIds[0],
      })
    }

    if (
      changedNodes.length > 0 ||
      changedConnections.length > 0 ||
      deletedNodeIds.length > 0 ||
      deletedConnectionIds.length > 0
    ) {
      const granularExceedsServerCaps =
        changedNodes.length > MAX_GRANULAR_NODES ||
        changedConnections.length > MAX_GRANULAR_CONNECTIONS ||
        deletedNodeIds.length > MAX_DELETED_NODE_IDS ||
        deletedConnectionIds.length > MAX_DELETED_CONNECTION_IDS

      if (granularExceedsServerCaps) {
        if (sendFullSpecOrNull('granular-over-cap')) {
          return
        }
        if (import.meta.env.DEV) {
          console.warn(
            '[CollabDebug] granular diff over server cap but getSpecForWorkshopUpdate returned null'
          )
        }
        return
      }

      if (import.meta.env.DEV) {
        console.log('[CollabDebug] runDiffAndSend calling-sendUpdate')
      }
      for (const n of changedNodes) {
        const rid = (n as { id?: string }).id
        if (typeof rid === 'string' && rid) {
          preSendNodeSnapshots.set(rid, JSON.parse(JSON.stringify(n)) as Record<string, unknown>)
        }
      }
      options.sendUpdate(
        undefined,
        changedNodes.length > 0 ? changedNodes : undefined,
        connectionsForSend.length > 0 ? connectionsForSend : undefined,
        deletedNodeIds,
        deletedConnectionIds
      )
    } else if (import.meta.env.DEV) {
      console.log('[CollabDebug] runDiffAndSend nothing-to-send')
    }

    previousNodes = JSON.parse(JSON.stringify(currentNodes))
    previousConnections = JSON.parse(JSON.stringify(currentConnections))
    previousMindMapExtrasFp = currentExtrasFp
  }

  function requestDiffSend(): void {
    diffDirty = true
    if (options.applyingRemoteCollabPatch.value) {
      return
    }
    if (diffFlushScheduled) {
      return
    }
    diffFlushScheduled = true
    void nextTick(() => {
      diffFlushScheduled = false
      if (!diffDirty || options.applyingRemoteCollabPatch.value) {
        return
      }
      if (options.hasPendingOutbound?.()) {
        return
      }
      runDiffAndSend()
    })
  }

  watch(
    () => options.getDiagramData(),
    (newData) => {
      if (useDiagramTranslateUiStore().viewingTranslated) {
        return
      }
      if (!newData?.nodes) return

      if (!options.workshopCode.value) {
        previousNodes = JSON.parse(JSON.stringify(newData.nodes))
        previousConnections = JSON.parse(JSON.stringify(newData.connections || []))
        previousMindMapExtrasFp = extrasFingerprintFromData(newData)
        return
      }

      const nodes = newData.nodes as Array<{ id: string }>
      const connections = (newData.connections ?? []) as Array<{ id: string }>

      if (options.applyingRemoteCollabPatch.value) {
        previousNodes = JSON.parse(JSON.stringify(nodes))
        previousConnections = JSON.parse(JSON.stringify(connections))
        previousMindMapExtrasFp = extrasFingerprintFromData(newData)
        return
      }

      requestDiffSend()
    },
    { deep: true }
  )

  function restoreFilteredNodes(rawNodeIds: unknown): void {
    if (!Array.isArray(rawNodeIds)) {
      return
    }
    for (const item of rawNodeIds) {
      if (typeof item !== 'string' || !item) {
        continue
      }
      const snap = preSendNodeSnapshots.get(item)
      if (snap) {
        options.updateNode(item, snap as Partial<DiagramNode>)
        preSendNodeSnapshots.delete(item)
      }
    }
  }

  function acknowledgeNodes(rawNodeIds: unknown): void {
    if (!Array.isArray(rawNodeIds)) {
      preSendNodeSnapshots.clear()
      return
    }
    for (const item of rawNodeIds) {
      if (typeof item === 'string' && item) {
        preSendNodeSnapshots.delete(item)
      }
    }
  }

  function resetDiffTracking(): void {
    previousNodes = []
    previousConnections = []
    previousMindMapExtrasFp = ''
    preSendNodeSnapshots.clear()
    clearPendingDiff()
  }

  /** The canvas now on screen is the room spec. Later diffs are edits to that spec. */
  function adoptLiveBaseline(): void {
    syncPreviousFromCurrent()
    clearPendingDiff()
  }

  eventBus.onWithOwner(
    'workshop:partial-filtered',
    (data) => {
      restoreFilteredNodes((data as { nodeIds?: unknown }).nodeIds)
    },
    'CanvasPage'
  )

  eventBus.onWithOwner(
    'workshop:collab-ack',
    (data) => {
      const payload = data as { nodeIds?: unknown; flushDiff?: boolean }
      acknowledgeNodes(payload.nodeIds)
      if (payload.flushDiff === false) {
        clearPendingDiff()
        return
      }
      if (diffDirty) {
        requestDiffSend()
      }
    },
    'CanvasPage'
  )

  return {
    onGranularUpdate,
    resetDiffTracking,
    adoptLiveBaseline,
  }
}

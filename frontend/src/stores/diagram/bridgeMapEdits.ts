import { diagramInsertLabel } from '@/diagramBilingual/insertLabel'
import { recalculateBridgeMapLayout } from '@/stores/specLoader/bridgeMap'
import type { DiagramData, DiagramNode } from '@/types'
import {
  BRIDGE_MAP_LEGACY_ID_DATA_KEY,
  BRIDGE_MAP_UID_DATA_KEY,
  type BridgePairSide,
  isBridgeMapPairNode,
  readBridgePairIndex,
  readBridgePairSide,
  stampBridgePairData,
  takeBridgeMapStableId,
} from '@/utils/bridgeMapIdentity'

type Pair = Partial<Record<BridgePairSide, DiagramNode>>

/** Keep copied sides together even when selected out of order or across sparse pairs. */
function copiedPairs(nodes: DiagramNode[]): Pair[] {
  const groups = new Map<number, Pair>()
  for (const node of nodes) {
    const index = readBridgePairIndex(node)
    const side = readBridgePairSide(node)
    if (index < 0 || !side || !isBridgeMapPairNode(node)) return []
    const pair = groups.get(index) ?? {}
    if (pair[side]) return []
    pair[side] = node
    groups.set(index, pair)
  }
  return [...groups].sort(([a], [b]) => a - b).map(([, pair]) => pair)
}

/** New analogies always have two editable words, including single-word keyboard pastes. */
export function appendBridgePairs(
  data: DiagramData,
  dimensions: Record<string, { width: number; height: number }>,
  addNode: (node: DiagramNode) => void,
  copied?: DiagramNode[]
): boolean {
  const pairs: Pair[] = copied ? copiedPairs(copied) : [{}]
  if (!pairs.length) return false
  const claimed = new Set(data.nodes.map((node) => node.id))
  let index = data.nodes.reduce((max, node) => Math.max(max, readBridgePairIndex(node)), -1)
  for (const pair of pairs) {
    index++
    for (const side of ['left', 'right'] as const) {
      const source = pair[side]
      const id = takeBridgeMapStableId(claimed)
      const word: DiagramNode = source
        ? JSON.parse(JSON.stringify(source))
        : {
            type: 'branch',
            id,
            ...diagramInsertLabel(
              data.languages,
              side === 'left'
                ? 'diagram.contextMenu.bridgeItemA'
                : 'diagram.contextMenu.bridgeItemB'
            ),
          }
      const stamp = stampBridgePairData(index, side, word.data)
      delete stamp[BRIDGE_MAP_LEGACY_ID_DATA_KEY]
      stamp[BRIDGE_MAP_UID_DATA_KEY] = id
      addNode({ ...word, id, data: stamp, position: { x: 0, y: 0 } })
    }
  }
  const layout = recalculateBridgeMapLayout(data.nodes, dimensions)
  const byId = new Map(layout.map((node) => [node.id, node]))
  data.nodes = data.nodes.map((node) => byId.get(node.id) ?? node)
  return true
}

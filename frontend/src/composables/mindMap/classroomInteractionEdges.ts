/**
 * Preview connectors use the same bracket-bus geometry as the mind-map canvas.
 */
import { resolveMindMapNodeShape } from '@/config/mindMapDiagramStyles'
import {
  MINDMAP_UNDERLINE_STROKE_WIDTH,
  MIND_MAP_GEOMETRY,
  mindMapConnectionAnchorY,
  resolveMindMapTopicBorderColor,
} from '@/config/mindMapGeometry'
import type { Connection, DiagramNode, NodeStyle } from '@/types/diagram'
import { resolveMindMapEdgeEndpoint } from '@/utils/mindMapEdgeEndpoints'
import { isMindMapTreeConnection, mindMapNodeSide } from '@/utils/mindMapLocation'
import {
  buildMindMapBracketBusPath,
  computeMindMapSharedTrunkX,
} from '@/utils/mindMapOrthogonalPath'
import {
  buildMindMapOrthogonalSiblingMap,
  mindMapOrthogonalSiblingGroupKey,
  mindMapOrthogonalSpineEdgeId,
} from '@/utils/mindMapOrthogonalSiblings'

type Side = 'left' | 'right'

interface PreviewNode {
  id: string
  x: number
  y: number
  w: number
  h: number
  topic: boolean
}

function sideOf(
  id: string,
  scene: ReadonlyMap<string, PreviewNode>,
  nodes: readonly DiagramNode[],
  connections: readonly Connection[]
): Side | null {
  const stamped = mindMapNodeSide(id, { nodes, connections })
  if (stamped) return stamped
  const node = scene.get(id)
  const topic = scene.get('topic')
  if (!node || !topic || id === 'topic') return null
  return node.x + node.w / 2 < topic.x + topic.w / 2 ? 'left' : 'right'
}

function flowNode(sceneNode: PreviewNode, diagramNode: DiagramNode | undefined, side: Side | null) {
  return {
    id: sceneNode.id,
    position: { x: sceneNode.x, y: sceneNode.y },
    dimensions: { width: sceneNode.w, height: sceneNode.h },
    data: {
      ...diagramNode?.data,
      style: diagramNode?.style,
      ...(side ? { mindMapSide: side } : {}),
    },
  }
}

function endpoint(
  sceneNode: PreviewNode,
  diagramNode: DiagramNode | undefined,
  role: 'source' | 'target',
  side: Side | null,
  diagramStyleId: string | null | undefined
): { x: number; y: number } {
  const towardRight = side !== 'left'
  const x =
    role === 'source'
      ? towardRight
        ? sceneNode.x + sceneNode.w
        : sceneNode.x
      : towardRight
        ? sceneNode.x
        : sceneNode.x + sceneNode.w
  const y = sceneNode.y + sceneNode.h / 2
  return resolveMindMapEdgeEndpoint(
    flowNode(sceneNode, diagramNode, side),
    role,
    { x, y },
    diagramNode?.style,
    { width: sceneNode.w, height: sceneNode.h },
    diagramStyleId
  )
}

export function mindMapPreviewEdges(
  sceneNodes: readonly PreviewNode[],
  diagramNodes: readonly DiagramNode[],
  connections: readonly Connection[],
  diagramStyleId?: string | null
) {
  const scene = new Map(sceneNodes.map((node) => [node.id, node]))
  const diagrams = new Map(diagramNodes.map((node) => [node.id, node]))
  const tree = connections.filter(
    (edge) => isMindMapTreeConnection(edge) && scene.has(edge.source) && scene.has(edge.target)
  )
  const sideFor = (id: string) => sideOf(id, scene, diagramNodes, connections)
  const siblings = buildMindMapOrthogonalSiblingMap(tree, sideFor)
  const topic = diagrams.get('topic')
  const color = resolveMindMapTopicBorderColor(topic ? { style: topic.style } : null)
  const edges = []
  const underlined = new Set<string>()

  for (const connection of tree) {
    const source = scene.get(connection.source)
    const target = scene.get(connection.target)
    if (!source || !target) continue
    const sourceDiagram = diagrams.get(connection.source)
    const targetDiagram = diagrams.get(connection.target)
    const from = endpoint(
      source,
      sourceDiagram,
      'source',
      sideFor(connection.target),
      diagramStyleId
    )
    const to = endpoint(target, targetDiagram, 'target', sideFor(connection.target), diagramStyleId)
    const groupKey = mindMapOrthogonalSiblingGroupKey(connection.source, connection.target, sideFor)
    const group = siblings.get(groupKey) ?? [connection]
    const points = group.map((edge) => {
      const node = scene.get(edge.target)
      const diagram = diagrams.get(edge.target)
      if (!node) return to
      return endpoint(node, diagram, 'target', sideFor(edge.target), diagramStyleId)
    })
    const trunkX = computeMindMapSharedTrunkX(
      from.x,
      points.map((point) => point.x),
      to.x
    )
    const targetShape = resolveMindMapNodeShape(
      {
        id: target.id,
        type: target.topic ? 'topic' : 'branch',
        style: targetDiagram?.style,
        data: targetDiagram?.data,
      },
      diagramStyleId,
      connections
    )
    const d = buildMindMapBracketBusPath(
      from.x,
      from.y,
      to.x,
      to.y,
      trunkX,
      points.map((point) => point.y),
      {
        drawSpine: group.length <= 1 || mindMapOrthogonalSpineEdgeId(group) === connection.id,
        siblingToXs: points.map((point) => point.x),
        singleUnderlineChild: points.length === 1 && targetShape === 'underline',
      }
    )
    if (d) {
      edges.push({
        source: connection.source,
        target: connection.target,
        sourceSide: sideFor(connection.target) === 'left' ? 'left' : 'right',
        targetSide: sideFor(connection.target) === 'left' ? 'right' : 'left',
        color: connection.style?.strokeColor?.trim() || color,
        d,
        width: connection.style?.strokeWidth ?? MIND_MAP_GEOMETRY.edgeStrokeWidth,
        opacity: MIND_MAP_GEOMETRY.edgeStrokeOpacity,
        linecap: 'butt',
        ids: [connection.source, ...group.map((edge) => edge.target)],
      })
    }

    if (targetShape === 'underline' && !underlined.has(target.id)) {
      underlined.add(target.id)
      const style = targetDiagram?.style as NodeStyle | undefined
      const y = mindMapConnectionAnchorY(target.y, target.h, 'underline')
      edges.push({
        source: target.id,
        target: target.id,
        sourceSide: 'left',
        targetSide: 'right',
        color: connection.style?.strokeColor?.trim() || color,
        d: `M ${target.x} ${y} L ${target.x + target.w} ${y}`,
        width: style?.borderWidth ?? MINDMAP_UNDERLINE_STROKE_WIDTH,
        opacity: MIND_MAP_GEOMETRY.edgeStrokeOpacity,
        linecap: 'butt',
        ids: [target.id],
      })
    }
  }

  return edges
}

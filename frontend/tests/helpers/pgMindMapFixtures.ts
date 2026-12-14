import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { resolve } from 'node:path'

import type { MindMapDiagramStyleId } from '@/config/mindMapDiagramStyles'
import { loadMindMapSpec, nodesAndConnectionsToMindMapSpec } from '@/stores/specLoader/mindMap'
import type { Connection, DiagramNode } from '@/types'

const directory = process.env.PG_MINDMAP_STYLE_DIR ?? resolve(__dirname, '../../../tmp_pg_mindmaps')

/** One raw canvas or tree spec per file. Keep private exports outside the checkout. */
export const mindMapStyleFiles = existsSync(directory)
  ? readdirSync(directory)
      .filter((name) => name.endsWith('.json'))
      .sort()
  : []

if (process.env.PG_MINDMAP_STYLE_DIR && !mindMapStyleFiles.length) {
  throw new Error('PG_MINDMAP_STYLE_DIR must contain at least one JSON spec')
}

export function loadMindMapFixture(name: string): Record<string, unknown> {
  return JSON.parse(readFileSync(resolve(directory, name), 'utf8')) as Record<string, unknown>
}

/** Rebuild the same tree for each preset without mutating the source fixture. */
export function loadStyledFromSpec(spec: Record<string, unknown>, style: MindMapDiagramStyleId) {
  const nodes = spec.nodes as DiagramNode[] | undefined
  const tree = nodes?.length
    ? {
        ...nodesAndConnectionsToMindMapSpec(nodes, (spec.connections as Connection[]) ?? []),
        preserveLeftRight: true,
      }
    : structuredClone(spec)
  return loadMindMapSpec({ ...tree, _mindmap_diagram_style: style }, { canvasMode: 'v2' })
}

/**
 * Full AABB overlap audit on Postgres-exported mind-maps × all five 导图样式.
 * Set PG_MINDMAP_STYLE_DIR for private exports outside tmp_pg_mindmaps/.
 */
import { describe, expect, it } from 'vitest'

import { MIND_MAP_DIAGRAM_STYLES, type MindMapDiagramStyleId } from '@/config/mindMapDiagramStyles'
import type { DiagramNode } from '@/types'
import { must } from '@/utils/must'

import {
  loadMindMapFixture,
  loadStyledFromSpec,
  mindMapStyleFiles,
} from './helpers/pgMindMapFixtures'

const STYLES = MIND_MAP_DIAGRAM_STYLES.map((s) => s.id) as MindMapDiagramStyleId[]

function nodeHeight(n: DiagramNode): number {
  const v = n.data?.estimatedHeight
  return typeof v === 'number' && v > 0 ? v : 34
}

function nodeWidth(n: DiagramNode): number {
  const v = n.data?.estimatedWidth
  return typeof v === 'number' && v > 0 ? v : 80
}

type Box = { id: string; x1: number; y1: number; x2: number; y2: number }

function boxesOf(nodes: DiagramNode[]): Box[] {
  return nodes
    .filter((n) => n.position)
    .map((n) => ({
      id: n.id,
      x1: must(n.position).x,
      y1: must(n.position).y,
      x2: must(n.position).x + nodeWidth(n),
      y2: must(n.position).y + nodeHeight(n),
    }))
}

function overlapArea(a: Box, b: Box): number {
  const ix = Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1)
  const iy = Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1)
  if (ix <= 0 || iy <= 0) return 0
  return ix * iy
}

describe('PG mind-map no AABB overlap', () => {
  it.runIf(mindMapStyleFiles.length > 0)(
    'no node AABB overlaps across all 5 styles',
    () => {
      for (const file of mindMapStyleFiles) {
        const spec = loadMindMapFixture(file)
        const report: Record<string, { pairs: number; overlaps: number }> = {}

        for (const style of STYLES) {
          const { nodes } = loadStyledFromSpec(spec, style)
          const boxes = boxesOf(nodes)
          expect(boxes.length).toBeGreaterThan(1)
          expect(boxes).toHaveLength(nodes.length)
          let overlaps = 0
          const hits: string[] = []
          for (let i = 0; i < boxes.length; i++) {
            for (let j = i + 1; j < boxes.length; j++) {
              const a = must(boxes[i])
              const b = must(boxes[j])
              const area = overlapArea(a, b)
              if (area > 0.5) {
                overlaps += 1
                if (hits.length < 6) hits.push(`${a.id}∩${b.id}=${area.toFixed(1)}`)
              }
            }
          }
          report[style] = {
            pairs: (boxes.length * (boxes.length - 1)) / 2,
            overlaps,
          }
          expect(overlaps, `${file}/${style}: ${hits.join('; ')}`).toBe(0)
        }

        console.log(`[overlap] ${file}`, report)
      }
    },
    30000
  )
})

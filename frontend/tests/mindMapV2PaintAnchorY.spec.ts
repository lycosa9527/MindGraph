import { describe, expect, it } from 'vitest'

import { mindMapConnectionAnchorY } from '@/config/mindMapGeometry'
import { recalculateMindMapV2ColumnPositions } from '@/stores/diagram/mindMapLayout'
import type { Connection, DiagramNode } from '@/types'

function node(
  id: string,
  y: number,
  opts: { height: number; width: number; x: number }
): DiagramNode {
  return {
    id,
    text: id,
    type: id === 'topic' ? 'topic' : 'branch',
    position: { x: opts.x, y },
    data: { estimatedHeight: opts.height, estimatedWidth: opts.width },
  }
}

function topY(nodes: DiagramNode[], id: string): number {
  const y = nodes.find((n) => n.id === id)?.position?.y
  if (y == null) throw new Error(`expected position for ${id}`)
  return y
}

describe('v2 layout anchors on the painted box', () => {
  // Estimates taller than the DOM: restack keeps the larger box, but connectors
  // and the underline bar paint at the measured height.
  const measured: Record<string, number> = {
    topic: 48,
    'branch-r-1-0': 40,
    'branch-r-2-0': 30,
    'branch-r-1-1': 40,
    'branch-r-2-1': 30,
    'branch-r-2-2': 30,
  }
  const nodes: DiagramNode[] = [
    node('topic', 0, { height: 48, width: 120, x: 400 }),
    node('branch-r-1-0', 0, { height: 48, width: 100, x: 560 }),
    node('branch-r-2-0', 0, { height: 38, width: 80, x: 700 }),
    node('branch-r-1-1', 100, { height: 48, width: 100, x: 560 }),
    node('branch-r-2-1', 100, { height: 38, width: 80, x: 700 }),
    node('branch-r-2-2', 140, { height: 38, width: 80, x: 700 }),
  ]
  const connections: Connection[] = [
    { id: 'c0', source: 'topic', target: 'branch-r-1-0' },
    { id: 'c1', source: 'branch-r-1-0', target: 'branch-r-2-0' },
    { id: 'c2', source: 'topic', target: 'branch-r-1-1' },
    { id: 'c3', source: 'branch-r-1-1', target: 'branch-r-2-1' },
    { id: 'c4', source: 'branch-r-1-1', target: 'branch-r-2-2' },
  ]

  const { nodes: laidOut } = recalculateMindMapV2ColumnPositions(
    nodes,
    120,
    {},
    measured,
    connections,
    new Set(),
    'classic'
  )

  function paintedAnchor(id: string, shape: 'rounded' | 'underline'): number {
    const h = measured[id]
    if (h == null) throw new Error(`expected measured height for ${id}`)
    return mindMapConnectionAnchorY(topY(laidOut, id), h, shape)
  }

  it('keeps a sole underline child on the painted parent mid (flat stem)', () => {
    expect(paintedAnchor('branch-r-2-0', 'underline')).toBeCloseTo(
      paintedAnchor('branch-r-1-0', 'rounded'),
      5
    )
  })

  it('centers a two-child underline fan on the painted parent mid', () => {
    const fanMid =
      (paintedAnchor('branch-r-2-1', 'underline') + paintedAnchor('branch-r-2-2', 'underline')) / 2
    expect(fanMid).toBeCloseTo(paintedAnchor('branch-r-1-1', 'rounded'), 5)
  })
})

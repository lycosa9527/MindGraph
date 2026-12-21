import { describe, expect, it } from 'vitest'

import { nodeIdsInScreenRect, screenRectFromPoints } from '@/utils/canvasBoardMarquee'

describe('canvasBoardMarquee', () => {
  it('builds a rect from either drag direction', () => {
    expect(screenRectFromPoints(40, 10, 10, 50)).toEqual({
      left: 10,
      top: 10,
      right: 40,
      bottom: 50,
    })
  })

  it('selects every node the finger box overlaps', () => {
    const nodes = [
      { id: 'a', left: 0, top: 0, right: 20, bottom: 20 },
      { id: 'b', left: 30, top: 30, right: 50, bottom: 50 },
      { id: 'c', left: 80, top: 80, right: 90, bottom: 90 },
    ]
    expect(nodeIdsInScreenRect(nodes, screenRectFromPoints(5, 5, 35, 35))).toEqual(['a', 'b'])
  })
})

import { describe, expect, it } from 'vitest'

import { type BranchDropHitBox, resolveBranchDropHit } from '@/composables/editor/branchMoveDropHit'

const PAD = 72

function box(
  id: string,
  y: number,
  h: number,
  extras?: Partial<BranchDropHitBox>
): BranchDropHitBox {
  return { id, x: 200, y, w: 80, h, axis: 'vertical', ...extras }
}

describe('resolveBranchDropHit', () => {
  it('keeps the 28% edge bands on a tall branch', () => {
    const branch = box('branch', 0, 70)
    expect(resolveBranchDropHit([branch], 240, 10, PAD)).toEqual({
      type: 'before',
      nodeId: 'branch',
    })
    expect(resolveBranchDropHit([branch], 240, 35, PAD)).toEqual({
      type: 'child',
      nodeId: 'branch',
    })
    expect(resolveBranchDropHit([branch], 240, 60, PAD)).toEqual({
      type: 'after',
      nodeId: 'branch',
    })
  })

  it('treats the space beside a branch center as the dashed box', () => {
    const branch = box('branch', 0, 70, { x: 100, w: 120 })
    expect(resolveBranchDropHit([branch], 250, 35, PAD)).toEqual({
      type: 'child',
      nodeId: 'branch',
    })
  })

  it('gives a stacked child its own dashed box instead of the sibling above', () => {
    const upper = box('upper', 0, 24)
    const lower = box('lower', 30, 24)
    const centerOfLower = 30 + 12
    expect(resolveBranchDropHit([upper, lower], 240, centerOfLower, PAD)).toEqual({
      type: 'child',
      nodeId: 'lower',
    })
  })

  it('uses the gap between short children as an insertion line', () => {
    const upper = box('upper', 0, 24)
    const lower = box('lower', 30, 24)
    expect(resolveBranchDropHit([upper, lower], 240, 26, PAD)).toEqual({
      type: 'after',
      nodeId: 'upper',
    })
    expect(resolveBranchDropHit([upper, lower], 240, 29, PAD)).toEqual({
      type: 'before',
      nodeId: 'lower',
    })
  })

  it('still reaches an isolated node from the finger pad', () => {
    const only = box('only', 100, 24)
    expect(resolveBranchDropHit([only], 240, 100 - 20, PAD)).toEqual({
      type: 'before',
      nodeId: 'only',
    })
    expect(resolveBranchDropHit([only], 240, 100 + 24 + 80, PAD)).toBeNull()
  })

  it('uses left and right bands for a horizontal row', () => {
    const left = box('left', 0, 40, { x: 0, w: 100, axis: 'horizontal' })
    const right = box('right', 0, 40, { x: 120, w: 100, axis: 'horizontal' })
    expect(resolveBranchDropHit([left, right], 50, 20, PAD)).toEqual({
      type: 'child',
      nodeId: 'left',
    })
    expect(resolveBranchDropHit([left, right], 170, 20, PAD)).toEqual({
      type: 'child',
      nodeId: 'right',
    })
    expect(resolveBranchDropHit([left, right], 108, 20, PAD)).toEqual({
      type: 'after',
      nodeId: 'left',
    })
  })
})

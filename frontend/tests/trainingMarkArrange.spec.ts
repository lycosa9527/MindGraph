import { describe, expect, it } from 'vitest'

import {
  alignMarks,
  distributeMarks,
  dropLoneGroups,
  groupMarks,
  markBounds,
  reorderMarks,
  ungroupMarks,
  withGroupMates,
} from '@/composables/training/trainingMarkArrange'
import { clampMoveToPage, snapMove } from '@/composables/training/trainingMarkSnap'
import type { TrainingCourseStep, TrainingStepOverlay } from '@/types/training'

function emoji(
  x: number,
  y: number,
  extra: Partial<TrainingStepOverlay> = {}
): TrainingStepOverlay {
  return { kind: 'emoji', glyph: '⭐', x, y, ...extra }
}

function page(overlays: TrainingStepOverlay[]): TrainingCourseStep {
  return { position: 0, type: 'page', overlays }
}

describe('markBounds', () => {
  it('measures boxes from their centre and arrows from both ends', () => {
    expect(markBounds({ kind: 'text', x: 50, y: 50, w: 20, h: 10 })).toEqual({
      left: 40,
      top: 45,
      right: 60,
      bottom: 55,
    })
    expect(markBounds({ kind: 'arrow', x: 30, y: 10, x2: 10, y2: 40 })).toEqual({
      left: 10,
      top: 10,
      right: 30,
      bottom: 40,
    })
  })
})

describe('align and distribute', () => {
  it('aligns several objects to the box around them', () => {
    const rows = [emoji(10, 20), emoji(40, 60)]
    alignMarks(rows, 'left')
    expect(rows.map((row) => row.x)).toEqual([10, 10])
    alignMarks(rows, 'bottom')
    expect(rows.map((row) => row.y)).toEqual([60, 60])
  })

  it('aligns one object to the page', () => {
    const row = emoji(10, 20)
    alignMarks([row], 'hcenter')
    expect(row.x).toBe(50)
  })

  it('spaces three or more centres evenly', () => {
    const rows = [emoji(10, 0), emoji(80, 0), emoji(20, 0)]
    distributeMarks(rows, 'horizontal')
    expect(rows.map((row) => row.x)).toEqual([10, 80, 45])
  })

  it('leaves equal gaps between boxes of different widths', () => {
    const box = (x: number, w: number): TrainingStepOverlay => ({
      kind: 'shape',
      x,
      y: 50,
      w,
      h: 10,
    })
    const rows = [box(10, 20), box(90, 20), box(30, 10)]
    distributeMarks(rows, 'horizontal')
    expect(rows.map((row) => row.x)).toEqual([10, 90, 50])
  })
})

describe('groups', () => {
  it('drops a group that is down to one object', () => {
    const [a, b, c] = [
      emoji(1, 1, { group: 'g1' }),
      emoji(2, 2, { group: 'g1' }),
      emoji(3, 3, { group: 'g2' }),
    ]
    const step = page([a, b, c])
    dropLoneGroups(step)
    expect([a.group, b.group, c.group]).toEqual(['g1', 'g1', undefined])
  })
})

describe('layer order', () => {
  it('moves picked objects to the front, back, or one step', () => {
    const [a, b, c] = [emoji(1, 1), emoji(2, 2), emoji(3, 3)]
    const step = page([a, b, c])
    expect(reorderMarks(step, [a], 'front')).toBe(true)
    expect(step.overlays).toEqual([b, c, a])
    reorderMarks(step, [a], 'backward')
    expect(step.overlays).toEqual([b, a, c])
    reorderMarks(step, [c], 'back')
    expect(step.overlays).toEqual([c, b, a])
    expect(reorderMarks(step, [a], 'forward')).toBe(false)
  })
})

describe('groups', () => {
  it('picks the whole group when one member is picked', () => {
    const rows = [emoji(1, 1), emoji(2, 2), emoji(3, 3)]
    expect(groupMarks(rows.slice(0, 2))).toBe(true)
    expect(withGroupMates(rows, [rows[0]])).toEqual([rows[0], rows[1]])
    expect(ungroupMarks(rows)).toBe(true)
    expect(withGroupMates(rows, [rows[0]])).toEqual([rows[0]])
  })

  it('needs at least two objects', () => {
    expect(groupMarks([emoji(1, 1)])).toBe(false)
  })
})

describe('snapping', () => {
  it('snaps an edge to a nearby object and reports the guide', () => {
    const moving = { left: 20, top: 20, right: 30, bottom: 30 }
    const other = { left: 40.6, top: 70, right: 60, bottom: 80 }
    const result = snapMove(moving, [other], 10, 0)
    expect(result.dx).toBeCloseTo(10.6)
    expect(result.guides).toEqual([{ axis: 'x', at: 40.6 }])
  })

  it('snaps to the page centre', () => {
    const moving = { left: 0, top: 0, right: 10, bottom: 10 }
    expect(snapMove(moving, [], 44.5, 0).dx).toBeCloseTo(45)
  })

  it('keeps a moved box on the page', () => {
    expect(clampMoveToPage({ left: 80, top: 2, right: 95, bottom: 8 }, 10, -3)).toEqual({
      dx: 5,
      dy: -2,
    })
  })
})

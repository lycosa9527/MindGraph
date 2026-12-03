import { describe, expect, it } from 'vitest'

import { elementMotionMap, nodeAnimKey } from '@/config/trainingElementAnims'
import type { TrainingCourseStep, TrainingOverlayAnim } from '@/types/training'

function slide(anims: Array<Partial<TrainingOverlayAnim>>): TrainingCourseStep {
  return {
    position: 0,
    type: 'page',
    overlays: anims.map((anim, order) => ({
      id: `o${order}`,
      kind: 'text',
      anim: { effect: 'fade', duration: 500, order, ...anim },
    })),
  }
}

describe('animation triggers', () => {
  it('chains "after previous" and overlaps "with previous"', () => {
    const map = elementMotionMap(slide([{}, { start: 'with', duration: 300 }, {}]))
    expect(map.o0?.delay).toBe(0)
    expect(map.o1?.delay).toBe(0)
    expect(map.o2?.delay).toBe(500)
  })

  it('opens a click group that waits in a slideshow', () => {
    const step = slide([{}, { start: 'click' }, { start: 'with' }, {}])
    const held = elementMotionMap(step, { clicks: true })
    expect(held.o0?.click).toBeUndefined()
    expect(held.o1).toMatchObject({ click: 1, delay: 0 })
    expect(held.o2).toMatchObject({ click: 1, delay: 0 })
    expect(held.o3).toMatchObject({ click: 1, delay: 500 })
  })

  it('plays click groups one after another outside a slideshow', () => {
    const flat = elementMotionMap(slide([{}, { start: 'click' }, {}]))
    expect(flat.o1?.delay).toBe(500)
    expect(flat.o2?.delay).toBe(1000)
    expect(flat.o1?.click).toBeUndefined()
  })

  it('never holds a diagram node for a click', () => {
    const step: TrainingCourseStep = {
      position: 0,
      type: 'canvas',
      overlays: [],
      node_anims: [{ node: 'n1', effect: 'fade', duration: 500, order: 0, start: 'click' }],
    }
    const map = elementMotionMap(step, { clicks: true })
    expect(map[nodeAnimKey('n1')]?.click).toBeUndefined()
  })
})

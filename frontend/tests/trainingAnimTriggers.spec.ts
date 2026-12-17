import { describe, expect, it } from 'vitest'

import { elementMotionMap, interactionAutoplays, nodeAnimKey } from '@/config/trainingElementAnims'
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

  it('leaves an automatic animation on the slide even when the slide waits for a click to leave', () => {
    const step = slide([{}, { start: 'with' }, {}])
    step.anim_advance = 'click'
    step.node_anims = [{ node: 'n1', effect: 'fade', duration: 400, order: 3 }]
    const map = elementMotionMap(step, { clicks: true })
    expect(map.o0?.click).toBeUndefined()
    expect(map.o1).toMatchObject({ delay: 0 })
    expect(map.o1?.click).toBeUndefined()
    expect(map.o2?.click).toBeUndefined()
    expect(map[nodeAnimKey('n1')]?.click).toBeUndefined()
  })

  it('plays a drag exercise and a student diagram without a click between animations', () => {
    const step = slide([{ start: 'click' }, {}])
    step.interact = {
      mode: 'drag',
      read_order: [],
      blanks: [{ node_id: 'n1', answer: '茶' }],
      sequence_saved: true,
      node_extras: [],
    }
    expect(interactionAutoplays(step)).toBe(true)
    const played = elementMotionMap(step, { clicks: !interactionAutoplays(step) })
    expect(played.o0?.click).toBeUndefined()
    expect(played.o1?.delay).toBe(500)
    step.anim_advance = 'click'
    expect(interactionAutoplays(step)).toBe(false)
    step.anim_advance = 'auto'
    step.interact = undefined
    step.interact_diagram = 'tree_map'
    expect(interactionAutoplays(step)).toBe(true)
    expect(interactionAutoplays(slide([{ start: 'click' }]))).toBe(false)
  })

  it('holds a diagram node that starts on click', () => {
    const step: TrainingCourseStep = {
      position: 0,
      type: 'canvas',
      overlays: [],
      node_anims: [{ node: 'n1', effect: 'fade', duration: 500, order: 0, start: 'click' }],
    }
    const map = elementMotionMap(step, { clicks: true })
    expect(map[nodeAnimKey('n1')]).toMatchObject({ click: 1, delay: 0 })
  })
})

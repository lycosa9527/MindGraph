import { describe, expect, it } from 'vitest'

import { playableSteps, shownNeighbor } from '@/composables/training/trainingPlayCursor'
import {
  nextSlideBackground,
  readSlideBackground,
  slideBackgroundStyle,
} from '@/config/trainingSlideBackground'
import type { TrainingCourseStep } from '@/types/training'

function slide(position: number, extra: Partial<TrainingCourseStep> = {}): TrainingCourseStep {
  return { position, type: 'page', ...extra }
}

describe('hidden slides', () => {
  const steps = [slide(0), slide(1, { hidden: true }), slide(2), slide(3, { hidden: true })]

  it('steps over hidden slides and stays put at the ends', () => {
    expect(shownNeighbor(steps, 0, 1)).toBe(2)
    expect(shownNeighbor(steps, 2, -1)).toBe(0)
    expect(shownNeighbor(steps, 2, 1)).toBe(2)
  })

  it('drops hidden slides from playback', () => {
    expect(playableSteps(steps).map((step) => step.position)).toEqual([0, 2])
  })
})

describe('slide background', () => {
  it('reads a valid colour and a picture with its asset', () => {
    const step = slide(0, {
      background: { color: '#FEF3C7', asset_id: 'a1', image_url: '/img.png' },
    })
    expect(readSlideBackground(step)).toEqual({
      color: '#fef3c7',
      asset_id: 'a1',
      image_url: '/img.png',
    })
    expect(slideBackgroundStyle(step)).toMatchObject({
      backgroundColor: '#fef3c7',
      backgroundImage: 'url("/img.png")',
      backgroundSize: 'cover',
    })
  })

  it('ignores a bad colour', () => {
    expect(readSlideBackground(slide(0, { background: { color: 'red' } }))).toBeNull()
  })

  it('clears to null for white with no picture', () => {
    const current = { color: '#fef3c7', asset_id: 'a1', image_url: '/img.png' }
    expect(nextSlideBackground(current, { clearImage: true })).toEqual({ color: '#fef3c7' })
    expect(nextSlideBackground({ color: '#fef3c7' }, { color: '#ffffff' })).toBeNull()
  })
})

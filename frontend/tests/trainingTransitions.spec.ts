import { describe, expect, it } from 'vitest'

import { normalizeTrainingTransition } from '@/config/trainingTransitions'

describe('slide transitions', () => {
  it('keeps a known entrance and drops anything else', () => {
    expect(normalizeTrainingTransition({ effect: 'wipe', direction: 'up', duration: 900 })).toEqual(
      {
        effect: 'wipe',
        direction: 'up',
        duration: 900,
      }
    )
    expect(
      normalizeTrainingTransition({ effect: 'fade', direction: 'left', duration: 20 })
    ).toEqual({
      effect: 'fade',
      direction: 'left',
      duration: 200,
    })
    expect(normalizeTrainingTransition(null)).toBeNull()
    expect(
      normalizeTrainingTransition({ effect: 'none', direction: 'left', duration: 500 })
    ).toBeNull()
  })
})

import { afterEach, describe, expect, it } from 'vitest'

import {
  applyTrainingUiLock,
  pushTrainingLockScope,
  registerTrainingUiLock,
  releaseTrainingUiLock,
} from '@/composables/training/trainingUiLock'

describe('trainingUiLock', () => {
  const stops: Array<() => void> = []

  afterEach(() => {
    for (const stop of stops) stop()
    stops.length = 0
    releaseTrainingUiLock()
  })

  it('opens a panel that mounts after the step is applied, then forgets it', () => {
    const seen: boolean[] = []
    applyTrainingUiLock('account')
    stops.push(
      registerTrainingUiLock({
        key: 'account',
        isOpen: () => false,
        setOpen: (next) => {
          seen.push(next)
        },
      })
    )
    expect(seen).toEqual([true])
    releaseTrainingUiLock()
    const later: boolean[] = []
    stops.push(
      registerTrainingUiLock({
        key: 'account',
        isOpen: () => false,
        setOpen: (next) => {
          later.push(next)
        },
      })
    )
    expect(later).toEqual([])
  })

  it('applies a panel only inside the deck shell that is on screen', () => {
    const outer: boolean[] = []
    const inner: boolean[] = []
    stops.push(
      registerTrainingUiLock({
        key: 'account',
        isOpen: () => false,
        setOpen: (next) => {
          outer.push(next)
        },
      })
    )
    stops.push(
      registerTrainingUiLock({
        key: 'account',
        scope: 'deck-a',
        isOpen: () => true,
        setOpen: (next) => {
          inner.push(next)
        },
      })
    )
    const releaseScope = pushTrainingLockScope('deck-a')
    stops.push(releaseScope)
    applyTrainingUiLock('account')
    expect(outer).toEqual([])
    expect(inner).toEqual([true])
    applyTrainingUiLock(null)
    expect(inner).toEqual([true, false])
  })
})

import { describe, expect, it } from 'vitest'

import {
  matchAnimsToVoice,
  retimeAnimSync,
  syncAnimToPhrase,
  voicePhrases,
  voiceSyncSet,
} from '@/config/trainingAnimSync'
import { animEntries, elementMotionMap, nodeAnimKey } from '@/config/trainingElementAnims'
import type { TrainingCourseStep } from '@/types/training'

const LINE = '一二三四。五六七八。九十一二。'

function step(): TrainingCourseStep {
  return {
    position: 0,
    type: 'canvas',
    glasses_line: LINE,
    overlays: [
      { id: 'a', kind: 'text', anim: { effect: 'fade', duration: 500, order: 0 } },
      { id: 'b', kind: 'text', anim: { effect: 'fade', duration: 500, order: 1 } },
    ],
    node_anims: [{ node: 'n1', effect: 'zoom', duration: 400, order: 2 }],
  }
}

describe('voiceSyncSet', () => {
  it('is on only after an entrance is matched to the voiceover', () => {
    const current = step()
    expect(voiceSyncSet(current)).toBe(false)
    matchAnimsToVoice(current, voicePhrases(LINE, 6))
    expect(voiceSyncSet(current)).toBe(true)
  })
})

describe('voicePhrases', () => {
  it('times each phrase across the reading', () => {
    expect(voicePhrases(LINE, 6).map((row) => row.start)).toEqual([0, 2000, 4000])
  })
})

describe('syncAnimToPhrase', () => {
  it('starts a synced entrance at its phrase and leaves the play order alone', () => {
    const current = step()
    const phrases = voicePhrases(LINE, 6)
    syncAnimToPhrase(current, 'a', phrases[1] ?? null)
    const map = elementMotionMap(current)
    expect(map.a?.delay).toBe(2000)
    expect(map.b?.delay).toBe(2500)
    expect(animEntries(current).map((row) => row.id)).toEqual(['a', 'b', nodeAnimKey('n1')])
    expect(current.overlays?.[0]?.anim).toMatchObject({ at: 2000, cue: 1, order: 0 })
  })

  it('syncs a diagram node and clears back to following the one before', () => {
    const current = step()
    const phrases = voicePhrases(LINE, 6)
    syncAnimToPhrase(current, nodeAnimKey('n1'), phrases[2] ?? null)
    expect(current.node_anims?.[0]).toMatchObject({ at: 4000, cue: 2 })
    syncAnimToPhrase(current, nodeAnimKey('n1'), null)
    expect(current.node_anims?.[0]?.at).toBeUndefined()
    expect(current.node_anims?.[0]?.cue).toBeUndefined()
  })
})

describe('matchAnimsToVoice', () => {
  it('pairs each entrance with the phrase in the same place', () => {
    const current = step()
    expect(matchAnimsToVoice(current, voicePhrases(LINE, 6))).toBe(true)
    expect(animEntries(current).map((row) => row.anim.cue)).toEqual([0, 1, 2])
    expect(animEntries(current).map((row) => row.anim.at)).toEqual([0, 2000, 4000])
    expect(animEntries(current).map((row) => row.id)).toEqual(['a', 'b', nodeAnimKey('n1')])
    expect(matchAnimsToVoice(current, voicePhrases(LINE, 6))).toBe(false)
  })

  it('lets entrances past the last phrase follow the one before', () => {
    const current = step()
    matchAnimsToVoice(current, voicePhrases('一二三四。五六七八。', 4))
    expect(current.node_anims?.[0]?.cue).toBeUndefined()
    expect(current.node_anims?.[0]?.at).toBeUndefined()
    expect(current.overlays?.[1]?.anim?.cue).toBe(1)
  })
})

describe('retimeAnimSync', () => {
  it('follows a longer recording and drops a cue whose phrase is gone', () => {
    const current = step()
    syncAnimToPhrase(current, 'a', voicePhrases(LINE, 6)[2] ?? null)
    syncAnimToPhrase(current, 'b', voicePhrases(LINE, 6)[1] ?? null)
    expect(retimeAnimSync(current, voicePhrases(LINE, 12))).toBe(true)
    expect(current.overlays?.find((row) => row.id === 'a')?.anim?.at).toBe(8000)
    expect(retimeAnimSync(current, voicePhrases('一二三四。五六七八。', 4))).toBe(true)
    expect(current.overlays?.find((row) => row.id === 'a')?.anim?.cue).toBeUndefined()
    expect(current.overlays?.find((row) => row.id === 'b')?.anim?.at).toBe(2000)
  })
})

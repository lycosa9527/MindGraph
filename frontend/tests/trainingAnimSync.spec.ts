import { describe, expect, it } from 'vitest'

import { retimeAnimSync, syncAnimToPhrase, voicePhrases } from '@/config/trainingAnimSync'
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

describe('voicePhrases', () => {
  it('times each phrase across the reading', () => {
    expect(voicePhrases(LINE, 6).map((row) => row.start)).toEqual([0, 2000, 4000])
  })
})

describe('syncAnimToPhrase', () => {
  it('starts a synced entrance at its phrase and chains the next one after it', () => {
    const current = step()
    const phrases = voicePhrases(LINE, 6)
    syncAnimToPhrase(current, 'a', phrases[1] ?? null)
    const map = elementMotionMap(current)
    expect(map.a?.delay).toBe(2000)
    expect(map.b?.delay).toBe(0)
    expect(animEntries(current).map((row) => row.id)).toEqual(['b', nodeAnimKey('n1'), 'a'])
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

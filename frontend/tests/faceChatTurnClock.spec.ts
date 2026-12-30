import { describe, expect, it } from 'vitest'

import { restoreFaceChatTurnClock } from '@/utils/faceChatTurnClock'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

function turn(text: string, startTime: number): VoiceNotesTurn {
  return { speakerId: 0, text, live: false, sentenceId: startTime, startTime }
}

describe('face-chat turn clock', () => {
  it('keeps real start times', () => {
    const turns = [turn('先看', 0), turn('再改', 48_500)]
    expect(restoreFaceChatTurnClock(turns, 120_000).map((item) => item.startTime)).toEqual([
      0, 48_500,
    ])
  })

  it('keeps saved placeholder-looking clocks when they are the stored starts', () => {
    const turns = [turn('你好', 0), turn('在的', 10)]
    expect(restoreFaceChatTurnClock(turns, 28_000).map((item) => item.startTime)).toEqual([
      0, 14_000,
    ])
  })

  it('spreads elapsed time when every stamp is a placeholder', () => {
    const turns = [turn('先看', 0), turn('再改', 10), turn('约定', 20)]
    expect(restoreFaceChatTurnClock(turns, 90_000).map((item) => item.startTime)).toEqual([
      0, 30_000, 60_000,
    ])
  })
})

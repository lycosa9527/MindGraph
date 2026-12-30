import { describe, expect, it } from 'vitest'

import { faceChatMindmapRightOnly, faceChatMindmapSourceText } from '@/utils/seminarFaceChatMindmap'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

function turn(text: string, startTime: number, speakerId = 0): VoiceNotesTurn {
  return { speakerId, text, live: false, sentenceId: startTime, startTime }
}

describe('face-chat mind map source', () => {
  it('hands the verbatim transcript, with speakers and stamps, to MindGraph', () => {
    const text = faceChatMindmapSourceText(
      [turn('先测系统功能', 1000, 0), turn('然后再朗诵诗句', 20000, 1)],
      (speakerId) => (speakerId === 0 ? '说话人1' : '说话人2')
    )
    expect(text).toContain('说话人1 00:00:01')
    expect(text).toContain('先测系统功能')
    expect(text).toContain('说话人2 00:00:20')
    expect(text).toContain('然后再朗诵诗句')
  })

  it('puts every top-level branch on the right', () => {
    const spec = faceChatMindmapRightOnly({
      topic: '课堂准备',
      leftBranches: [{ text: '待办' }],
      rightBranches: [{ text: '要点' }],
    })
    expect(spec.preserveLeftRight).toBe(true)
    expect(spec.leftBranches).toEqual([])
    expect(spec.rightBranches).toEqual([{ text: '要点' }, { text: '待办' }])
  })

  it('keeps children-only maps on the right', () => {
    const spec = faceChatMindmapRightOnly({
      topic: '课堂准备',
      children: [{ text: '要点' }, { text: '结论' }],
    })
    expect(spec.leftBranches).toEqual([])
    expect(spec.rightBranches).toEqual([{ text: '要点' }, { text: '结论' }])
    expect(spec.children).toBeUndefined()
  })
})

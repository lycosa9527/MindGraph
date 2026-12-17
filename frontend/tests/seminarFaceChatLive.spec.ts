import { describe, expect, it } from 'vitest'

import {
  type SeminarFaceChatLiveState,
  reduceSeminarFaceChatStatus,
  reduceSeminarFaceChatText,
} from '@/composables/mindmate/seminarFaceChatLive'

const live: SeminarFaceChatLiveState = {
  userId: 4,
  name: '林老师',
  fileId: 'file-1',
  content: '你好',
}

describe('seminar face-chat live state', () => {
  it('clears the room when recording stops', () => {
    expect(reduceSeminarFaceChatStatus(live, { phase: 'stopped', user_id: 4 })).toBeNull()
  })

  it('keeps the transcript when the same teacher starts again', () => {
    const next = reduceSeminarFaceChatStatus(live, {
      phase: 'started',
      user_id: 4,
      name: '林老师',
      file_id: 'file-1',
    })
    expect(next?.content).toBe('你好')
  })

  it('does not keep the previous transcript for a different teacher', () => {
    const next = reduceSeminarFaceChatStatus(live, {
      phase: 'started',
      user_id: 9,
      name: '王老师',
      file_id: '',
    })
    expect(next).toEqual({ userId: 9, name: '王老师', fileId: '', content: '' })
  })

  it('replaces the shared text from the socket frame', () => {
    const next = reduceSeminarFaceChatText(live, {
      user_id: 4,
      name: '',
      file_id: 'file-2',
      content: '下一句',
    })
    expect(next).toEqual({
      userId: 4,
      name: '林老师',
      fileId: 'file-2',
      content: '下一句',
    })
  })

  it('ignores a frame that has no teacher', () => {
    expect(reduceSeminarFaceChatText(live, { content: '丢失' })).toBe(live)
    expect(reduceSeminarFaceChatStatus(live, { phase: 'other' })).toBe(live)
  })
})

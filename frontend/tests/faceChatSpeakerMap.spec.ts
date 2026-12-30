import { describe, expect, it } from 'vitest'

import {
  collectTurnSpeakerIds,
  faceChatGuestNames,
  faceChatPersonNamesMatch,
  faceChatRosterNames,
  mergeAppearedSpeakerIds,
  nextFaceChatSpeakerId,
  speakerIdMappedToName,
  uniqueFaceChatPersonNames,
} from '@/utils/faceChatSpeakerMap'

describe('faceChatSpeakerMap', () => {
  it('dedupes roster names and drops blanks', () => {
    expect(
      faceChatRosterNames([{ name: ' 张三 ' }, { name: '李四' }, { name: '张三' }, { name: '' }])
    ).toEqual(['张三', '李四'])
  })

  it('treats a typed guest as someone outside the seminar roster', () => {
    expect(faceChatGuestNames(['张三', '旁听老师', '旁听老师'], ['张三', '李四'])).toEqual([
      '旁听老师',
    ])
  })

  it('finds another speaker already mapped to the same person', () => {
    const names: Record<number, string> = { 0: '张三', 1: '李四' }
    expect(speakerIdMappedToName([0, 1, 2], 2, '张三', (id) => names[id] ?? '')).toBe(0)
    expect(speakerIdMappedToName([0, 1, 2], 0, '张三', (id) => names[id] ?? '')).toBeNull()
  })

  it('matches names without the speaker-label colon', () => {
    expect(faceChatPersonNamesMatch('张三：', '张三')).toBe(true)
    expect(uniqueFaceChatPersonNames(['Roy', 'roy'])).toEqual(['Roy'])
  })

  it('lists only speakers that actually appeared in the transcript', () => {
    expect(
      collectTurnSpeakerIds([
        { speakerId: 2 },
        { speakerId: 0 },
        { speakerId: 2 },
        { speakerId: -1 },
      ])
    ).toEqual([0, 2])
    expect(nextFaceChatSpeakerId([0, 1, 2], [{ speakerId: 0 }, { speakerId: 2 }])).toBe(3)
  })

  it('keeps speakers that already appeared even if a live snapshot drops the id', () => {
    expect(mergeAppearedSpeakerIds([0, 2], [{ speakerId: -1 }])).toEqual([0, 2])
  })
})

import { describe, expect, it } from 'vitest'

import {
  faceChatActiveTurnIndex,
  faceChatGeneratePercent,
  faceChatGenerateSteps,
  faceChatMinutesMarkdown,
  faceChatMinutesPlainText,
  faceChatStudioTurns,
} from '@/utils/seminarFaceChatMinutesView'
import type { FaceChatMinutesModel } from '@/utils/seminarFaceChatReview'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

function turn(text: string, startTime: number, speakerId = 0): VoiceNotesTurn {
  return { speakerId, text, live: false, sentenceId: startTime, startTime }
}

describe('face-chat minutes studio helpers', () => {
  it('filters committed turns by speaker', () => {
    const turns = [turn('a', 0, 0), turn('b', 1000, 1), { ...turn('c', 2000, 0), live: true }]
    expect(faceChatStudioTurns(turns, 1).map((item) => item.text)).toEqual(['b'])
    expect(faceChatStudioTurns(turns, null)).toHaveLength(2)
  })

  it('marks the turn under the playhead', () => {
    const turns = [turn('a', 0), turn('b', 4000), turn('c', 9000)]
    expect(faceChatActiveTurnIndex(turns, 0)).toBe(0)
    expect(faceChatActiveTurnIndex(turns, 4500)).toBe(1)
  })

  it('tracks generation steps', () => {
    const steps = faceChatGenerateSteps({
      generating: true,
      minutesReady: false,
      timelineReady: false,
      mindmapReady: false,
    })
    expect(steps[0]?.status).toBe('done')
    expect(steps[1]?.status).toBe('running')
    expect(steps[3]?.status).toBe('running')
    expect(faceChatGeneratePercent(steps)).toBeGreaterThan(20)
  })

  it('builds minutes text from the 纪要 framework', () => {
    const minutes: FaceChatMinutesModel = {
      title: '设备测试',
      speakers: '说话人1、说话人2',
      summary: '双方确认了测试安排，但还没有定下会后分工。',
      sections: [
        {
          titleKey: 'mindmate.faceChat.conclusions',
          titleText: '',
          tone: 'blue',
          badge: '',
          bullets: ['确认先把系统功能测通。'],
        },
        {
          titleKey: '',
          titleText: '会后安排',
          tone: 'plain',
          badge: '',
          bullets: [],
          todos: [{ text: '把测试结果发到教研会', owner: '说话人1' }],
        },
      ],
    }
    const text = faceChatMinutesPlainText(minutes, (titleKey, titleText) => titleText || titleKey)
    expect(text).toContain('双方确认了测试安排')
    expect(text).toContain('确认先把系统功能测通。')
    expect(text).toContain('把测试结果发到教研会 @说话人1')
    const markdown = faceChatMinutesMarkdown(
      minutes,
      (titleKey, titleText) => titleText || titleKey
    )
    expect(markdown).toContain('# 设备测试')
    expect(markdown).toContain('## 会后安排')
    expect(markdown).toContain('- 把测试结果发到教研会 @说话人1')
  })
})

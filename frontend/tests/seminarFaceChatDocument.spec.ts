import { describe, expect, it } from 'vitest'

import {
  composeFaceChatDocument,
  faceChatFilename,
  faceChatRecordFilename,
  faceChatRecordName,
  faceChatSummaryText,
  faceChatTranscriptDocument,
  faceChatVisibleText,
  isSeminarFaceChatFile,
} from '@/utils/seminarFaceChatDocument'

describe('seminar face-chat documents', () => {
  it('names the archive from the Beijing clock', () => {
    const name = faceChatFilename(new Date('2026-10-30T10:06:00.000Z'), '面聊记录')
    expect(name).toBe('面聊记录-20261030-1806.md')
  })

  it('keeps a transcript-only file until a summary exists', () => {
    expect(
      composeFaceChatDocument({
        transcript: '说话人1：你好',
        summary: '',
        summaryHeading: '面聊总结',
        notesHeading: '面聊记录',
      })
    ).toBe('说话人1：你好')
  })

  it('places the summary above the transcript', () => {
    expect(
      composeFaceChatDocument({
        transcript: '说话人1：你好',
        summary: '讨论了导入问题。',
        summaryHeading: '面聊总结',
        notesHeading: '面聊记录',
      })
    ).toBe('# 面聊总结\n\n讨论了导入问题。\n\n# 面聊记录\n\n说话人1：你好')
  })

  it('hides the voice-notes comment when the room shows the notes', () => {
    const markdown = '说话人1：你好\n<!-- mg-voice-notes:1\n{"savedAt":1}\n-->'
    expect(faceChatVisibleText(markdown)).toBe('说话人1：你好')
  })

  it('keeps the spoken turns when a summary was written above them', () => {
    const markdown =
      '# 面聊总结\n\n讨论了导入问题。\n\n# 面聊记录\n\n说话人1：你好\n<!-- mg-voice-notes:1\n{"v":1}\n-->'
    expect(faceChatTranscriptDocument(markdown)).toBe(
      '说话人1：你好\n<!-- mg-voice-notes:1\n{"v":1}\n-->'
    )
  })

  it('does not treat a summary clock time as the first spoken turn', () => {
    const markdown = [
      '# 面聊总结',
      '',
      'AI融合课例评价标准',
      '面聊记录',
      '12/27 20:31 - 12/27 20:51',
      '赵老师、雅萱',
      '',
      '对照目标',
      '',
      '· 面向全校教师的培训。',
      '',
      '# 面聊记录',
      '',
      '赵老师：先看概念图。',
      '雅萱：生成体验还要再改。',
    ].join('\n')
    expect(faceChatTranscriptDocument(markdown)).toBe(
      '赵老师：先看概念图。\n雅萱：生成体验还要再改。'
    )
  })

  it('reads the archived summary and a renamed recording title', () => {
    const markdown = '# 面聊总结\n\n讨论了概念图生成。\n\n# 面聊记录\n\n赵老师：开始。'
    expect(faceChatSummaryText(markdown)).toBe('讨论了概念图生成。')
    expect(faceChatRecordName('面聊记录-20261228-2031.md', '面聊记录')).toBe('面聊记录')
    expect(faceChatRecordName('概念图功能优化.md', '面聊记录')).toBe('概念图功能优化')
    expect(faceChatRecordFilename('概念图功能优化')).toBe('概念图功能优化.md')
  })

  it('tells face-chat files apart from other artifacts', () => {
    expect(isSeminarFaceChatFile({ kind: 'face_chat' })).toBe(true)
    expect(isSeminarFaceChatFile({ kind: '' })).toBe(false)
    expect(isSeminarFaceChatFile({})).toBe(false)
  })
})

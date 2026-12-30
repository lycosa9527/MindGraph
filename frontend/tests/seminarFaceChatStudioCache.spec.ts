import { beforeEach, describe, expect, it } from 'vitest'

import type { FaceChatMinutesModel } from '@/utils/seminarFaceChatReview'
import {
  clearFaceChatStudioDrafts,
  faceChatTranscriptFingerprint,
  readFaceChatStudioCache,
  readFaceChatStudioSpeakerNames,
  readFaceChatStudioTitle,
  writeFaceChatStudioCache,
  writeFaceChatStudioSpeakerNames,
  writeFaceChatStudioTitle,
} from '@/utils/seminarFaceChatStudioCache'

const scope = { sessionId: 'sess-1', fileId: 'file-1' }
const minutes: FaceChatMinutesModel = {
  title: '课堂准备',
  speakers: '赵老师',
  summary: '先测系统',
  sections: [
    {
      titleKey: '',
      titleText: '结论',
      tone: 'blue',
      badge: '01',
      bullets: ['先测系统功能'],
    },
  ],
}

describe('face-chat studio cache', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('keeps generated minutes so a later open can skip regeneration', () => {
    const fingerprint = faceChatTranscriptFingerprint('赵老师 00:00:01\n先测系统功能')
    writeFaceChatStudioCache(scope, 'zh', fingerprint, { minutes: { graphic: minutes } })
    const stored = readFaceChatStudioCache(scope, 'zh', fingerprint)
    expect(stored?.minutes.graphic?.title).toBe('课堂准备')
    expect(readFaceChatStudioCache(scope, 'zh', 'other')).toBeNull()
  })

  it('clears minutes on retry and keeps the mind map', () => {
    const fingerprint = faceChatTranscriptFingerprint('transcript')
    writeFaceChatStudioCache(scope, 'zh', fingerprint, {
      minutes: { graphic: minutes },
      timeline: [{ stamp: '00:00:01', title: '开始', body: '' }],
      mindmap: { spec: { topic: '课堂准备' }, diagramType: 'mindmap' },
    })
    clearFaceChatStudioDrafts(scope, 'zh', fingerprint)
    const stored = readFaceChatStudioCache(scope, 'zh', fingerprint)
    expect(stored?.minutes.graphic).toBeUndefined()
    expect(stored?.timeline).toBeNull()
    expect(stored?.mindmap?.spec.topic).toBe('课堂准备')
  })

  it('restores speaker names after the recording file id appears', () => {
    writeFaceChatStudioSpeakerNames({ sessionId: 'sess-1', fileId: '' }, { 0: '赵老师' })
    expect(readFaceChatStudioSpeakerNames(scope)[0]).toBe('赵老师')
  })

  it('keeps a locked recording title with the file id', () => {
    writeFaceChatStudioTitle(
      { sessionId: 'sess-1', fileId: '' },
      { title: '概念图优化', locked: true }
    )
    expect(readFaceChatStudioTitle(scope)).toEqual({ title: '概念图优化', locked: true })
  })
})

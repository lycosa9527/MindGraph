import { describe, expect, it } from 'vitest'

import { mindMapSpecFromSeminarCard } from '@/utils/seminarFaceChatMindMap'
import {
  faceChatMinutes,
  faceChatMinutesFromTemplateDraft,
  faceChatPromptTranscript,
  faceChatTimeline,
  faceChatTimelineFromDraft,
  faceChatLiveSummaryFromDraft,
  faceChatPendingLiveTranscript,
  faceChatSliceTranscript,
  faceChatVerbatimFromDraft,
  faceChatVerbatimLines,
  formatFaceChatStamp,
} from '@/utils/seminarFaceChatReview'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

function turn(text: string, startTime: number, speakerId = 0): VoiceNotesTurn {
  return { speakerId, text, live: false, sentenceId: startTime, startTime }
}

const label = (speakerId: number) => (speakerId === 0 ? '段艳艳' : '戴亚洁')

describe('seminar face-chat review', () => {
  it('formats elapsed time as HH:MM:SS', () => {
    expect(formatFaceChatStamp(4_140_000)).toBe('01:09:00')
    expect(formatFaceChatStamp(0)).toBe('00:00:00')
  })

  it('puts decisions in the blue conclusions card', () => {
    const minutes = faceChatMinutes(
      'graphic',
      [
        turn('确认明天用手机流量', 0, 0),
        turn('画面正常', 1000, 1),
        turn('敲定先由申老师讲', 2000, 0),
      ],
      label
    )
    expect(minutes.speakers).toBe('段艳艳、戴亚洁')
    expect(minutes.sections[0]?.titleKey).toBe('mindmate.faceChat.conclusions')
    expect(minutes.sections[0]?.bullets).toEqual(['确认明天用手机流量', '敲定先由申老师讲'])
    expect(minutes.sections[1]?.badge).toBe('01')
    expect(minutes.sections[1]?.titleText).toBe('画面正常')
  })

  it('groups a teaching-research note by speaker, decision, and open point', () => {
    const minutes = faceChatMinutes(
      'jiaoyan',
      [
        turn('确认用四步问法', 0, 0),
        turn('科学解释还没定要不要进作业', 1000, 1),
        turn('下周三我来试讲', 2000, 0),
      ],
      label
    )
    const byTitle = Object.fromEntries(
      minutes.sections.map((section) => [section.titleKey, section.bullets])
    )
    expect(byTitle['mindmate.faceChat.section.consensus']).toEqual(['段艳艳：确认用四步问法'])
    expect(byTitle['mindmate.faceChat.section.open']).toEqual([
      '戴亚洁：科学解释还没定要不要进作业',
    ])
    expect(byTitle['mindmate.faceChat.section.tasks']).toEqual(['段艳艳：下周三我来试讲'])
    expect(byTitle['mindmate.faceChat.section.voices']?.join('\n')).toContain(
      '段艳艳：确认用四步问法'
    )
    expect(byTitle['mindmate.faceChat.section.voices']?.join('\n')).toContain(
      '戴亚洁：科学解释还没定要不要进作业'
    )
  })

  it('builds a mind map from the seminar minutes', () => {
    const spec = mindMapSpecFromSeminarCard({
      topic: '两小儿辩日',
      goals: [{ goal: '指出两把尺子', status: 'met' }],
      consensus: ['李俐俐：先问在比大小还是在比冷热'],
      open: ['科学解释进不进作业'],
      tasks: ['李俐俐：下周三试讲'],
      quotes: ['王寸尺：两套判断标尺'],
      labels: {
        goals: '对照目标',
        consensus: '共识',
        open: '分歧与未决',
        tasks: '待办',
        quotes: '精华摘录',
        met: '已回应',
        partial: '部分回应',
        untouched: '尚未讨论',
      },
    })
    expect(spec).toMatchObject({ type: 'mindmap', topic: '两小儿辩日' })
    const children = spec?.children as Array<{ text: string }>
    expect(children.map((item) => item.text)).toEqual([
      '对照目标',
      '共识',
      '分歧与未决',
      '精华摘录',
      '待办',
    ])
  })

  it('splits other templates across their fixed headings', () => {
    const minutes = faceChatMinutes(
      'bant',
      [turn('预算够', 0), turn('校长拍板', 1), turn('需要课件', 2), turn('周五前', 3)],
      label
    )
    expect(minutes.sections.map((section) => section.titleKey)).toEqual([
      'mindmate.faceChat.section.budget',
      'mindmate.faceChat.section.authority',
      'mindmate.faceChat.section.need',
      'mindmate.faceChat.section.timeline',
    ])
  })

  it('starts a new timeline card after a long pause', () => {
    const cards = faceChatTimeline([
      turn('先看网络', 0),
      turn('再看画面', 10_000),
      turn('约定下次', 80_000),
    ])
    expect(cards).toHaveLength(2)
    expect(cards[0]?.stamp).toBe('00:00:00')
    expect(cards[1]?.stamp).toBe('00:01:20')
    expect(cards[1]?.title).toBe('约定下次')
  })

  it('maps a graphic draft onto the blue conclusions card', () => {
    const minutes = faceChatMinutesFromTemplateDraft(
      'graphic',
      JSON.stringify({
        title: '流量切换',
        summary: '明天改用手机流量。',
        conclusions: ['确认明天用手机流量'],
        sections: [{ title: '画面', bullets: ['画面正常'] }],
      }),
      '段艳艳、戴亚洁'
    )
    expect(minutes?.title).toBe('流量切换')
    expect(minutes?.speakers).toBe('段艳艳、戴亚洁')
    expect(minutes?.sections[0]?.titleKey).toBe('mindmate.faceChat.conclusions')
    expect(minutes?.sections[0]?.tone).toBe('blue')
    expect(minutes?.sections[1]?.tone).toBe('plain')
    expect(minutes?.sections[1]?.titleText).toBe('画面')
  })

  it('keeps grouped topics, the agreed order, and named follow-ups', () => {
    const minutes = faceChatMinutesFromTemplateDraft(
      'graphic',
      JSON.stringify({
        title: '教研会分享',
        summary: '双方确认了网络方案，并敲定了分享顺序。',
        conclusions: ['确认网络不佳时切换手机流量。'],
        sections: [
          {
            title: '设备与网络测试方案',
            items: [
              { title: '网络状况确认', bullets: ['网络不佳时可切换手机流量。'] },
              { title: '屏幕共享测试', bullets: ['确认PPT可正常播放。'] },
            ],
          },
          {
            title: '明日教研会分享流程',
            steps: [{ when: '明晚7点', who: '申老师', text: '进行分享' }],
          },
          {
            title: '待办事项',
            todos: [{ text: '先发送Word文档', owner: '戴亚洁' }],
          },
        ],
      }),
      '段艳艳'
    )
    expect(minutes?.sections[1]?.blocks?.[0]?.title).toBe('网络状况确认')
    expect(minutes?.sections[1]?.blocks?.[1]?.title).toBe('屏幕共享测试')
    expect(minutes?.sections[2]?.steps?.[0]?.who).toBe('申老师')
    expect(minutes?.sections[3]?.todos?.[0]?.owner).toBe('戴亚洁')
  })

  it('keeps a written timeline card only when the stamp is copied', () => {
    const cards = faceChatTimelineFromDraft(
      JSON.stringify({
        cards: [
          {
            stamp: '01:09:00',
            title: '双方确认网络状况与分享设备。',
            body: '段艳艳提出网络卡顿，戴亚洁同意明天用流量测试。',
          },
          { stamp: 'later', title: '不算', body: '时间不是逐字稿上的。' },
        ],
      })
    )
    expect(cards).toEqual([
      {
        stamp: '01:09:00',
        title: '双方确认网络状况与分享设备。',
        body: '段艳艳提出网络卡顿，戴亚洁同意明天用流量测试。',
      },
    ])
  })

  it('keeps only the BANT slots the draft filled', () => {
    const minutes = faceChatMinutesFromTemplateDraft(
      'bant',
      '{"title":"课件","summary":"周五前要。","sections":{"budget":["预算够"],"authority":[],"need":["需要课件"],"timeline":["周五前"]}}',
      '段艳艳'
    )
    expect(minutes?.sections.map((section) => section.titleKey)).toEqual([
      'mindmate.faceChat.section.budget',
      'mindmate.faceChat.section.need',
      'mindmate.faceChat.section.timeline',
    ])
  })

  it('drops a draft that is not JSON and still builds a prompt transcript', () => {
    expect(faceChatMinutesFromTemplateDraft('study', 'not json', '')).toBeNull()
    const transcript = faceChatPromptTranscript([turn('确认明天用手机流量', 4_140_000)], label)
    expect(transcript).toContain('段艳艳 01:09:00')
    expect(transcript).toContain('确认明天用手机流量')
  })

  it('replaces verbatim text in order and keeps the spoken speaker and stamp', () => {
    const original = faceChatVerbatimLines(
      [turn('网络有点卡', 0, 0), turn('我在家', 5_000, 1)],
      label
    )
    const lines = faceChatVerbatimFromDraft(
      JSON.stringify({
        lines: [
          { stamp: '00:00:00', speaker: '段艳艳', text: 'The network is a bit stuck' },
          { stamp: '00:00:05', speaker: '戴亚洁', text: 'I am at home' },
        ],
      }),
      original
    )
    expect(lines).toEqual([
      { speaker: '段艳艳', stamp: '00:00:00', text: 'The network is a bit stuck', turnIndex: 0 },
      { speaker: '戴亚洁', stamp: '00:00:05', text: 'I am at home', turnIndex: 1 },
    ])
    expect(faceChatVerbatimFromDraft('{"lines":[]}', original)).toBeNull()
  })

  it('filters the verbatim transcript by keyword', () => {
    const lines = faceChatVerbatimLines(
      [turn('网络有点卡', 0, 0), turn('我在家', 5_000, 1)],
      label,
      '在家'
    )
    expect(lines).toEqual([{ speaker: '戴亚洁', stamp: '00:00:05', text: '我在家', turnIndex: 1 }])
  })

  it('keeps only the spoken lines inside one live window', () => {
    const slice = faceChatSliceTranscript(
      [turn('先看目标', 0, 0), turn('再看例子', 60_000, 1), turn('第三分钟之后', 180_000, 0)],
      label,
      0,
      180_000
    )
    expect(slice).toContain('段艳艳 00:00:00')
    expect(slice).toContain('戴亚洁 00:01:00')
    expect(slice).not.toContain('第三分钟之后')
    expect(faceChatLiveSummaryFromDraft('{"summary":"先对齐目标，例子还没展开。"}')).toBe(
      '先对齐目标，例子还没展开。'
    )
    expect(faceChatLiveSummaryFromDraft('{"summary":""}')).toBe('')
    expect(faceChatLiveSummaryFromDraft('{"summary":["先对齐目标。","例子还没展开。"]}')).toBe(
      '先对齐目标。例子还没展开。'
    )
    expect(faceChatPendingLiveTranscript('先看目标。再看例子。', '先看目标。')).toBe('再看例子。')
    expect(faceChatPendingLiveTranscript('先看目标被改过。再看例子。', '先看目标。')).toBe(
      '改过。再看例子。'
    )
    expect(faceChatPendingLiveTranscript('先看目标。', '先看目标。再看例子。')).toBe('')
  })
})

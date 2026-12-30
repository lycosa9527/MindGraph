import { describe, expect, it } from 'vitest'

import {
  FACE_CHAT_PICKER_TEMPLATE_IDS,
  faceChatMinutes,
  faceChatMinutesFromTemplateDraft,
  faceChatPromptTranscript,
  faceChatTimeline,
  faceChatTimelineFromDraft,
  faceChatVerbatimFromDraft,
  faceChatVerbatimLines,
  formatFaceChatLiveStamp,
  formatFaceChatStamp,
  normalizeFaceChatTimelineStamp,
  repairFaceChatTimelineStamps,
} from '@/utils/seminarFaceChatReview'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

function turn(text: string, startTime: number, speakerId = 0): VoiceNotesTurn {
  return { speakerId, text, live: false, sentenceId: startTime, startTime }
}

const label = (speakerId: number) => (speakerId === 0 ? '段艳艳' : '戴亚洁')

describe('seminar face-chat review', () => {
  it('offers the visual template and collaborative knowledge building', () => {
    expect(FACE_CHAT_PICKER_TEMPLATE_IDS).toEqual(['graphic', 'collab'])
  })

  it('formats elapsed time as HH:MM:SS', () => {
    expect(formatFaceChatStamp(4_140_000)).toBe('01:09:00')
    expect(formatFaceChatStamp(0)).toBe('00:00:00')
  })

  it('formats live transcript stamps as MM:SS under one hour', () => {
    expect(formatFaceChatLiveStamp(7_000)).toBe('00:07')
    expect(formatFaceChatLiveStamp(4_140_000)).toBe('01:09:00')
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

  it('accepts a short transcript clock on timeline cards', () => {
    expect(normalizeFaceChatTimelineStamp('1:09')).toBe('00:01:09')
    const cards = faceChatTimelineFromDraft(
      JSON.stringify({
        cards: [{ stamp: '01:09', title: '确认网络。', body: '改用流量。' }],
      })
    )
    expect(cards?.[0]?.stamp).toBe('00:01:09')
  })

  it('fills timeline stamps from the transcript when every card is zero', () => {
    const repaired = repairFaceChatTimelineStamps(
      [
        { stamp: '00:00:00', title: '开场', body: '' },
        { stamp: '00:00:00', title: '约定', body: '' },
      ],
      [turn('先看网络', 0), turn('再看画面', 10_000), turn('约定下次', 80_000)]
    )
    expect(repaired.map((card) => card.stamp)).toEqual(['00:00:00', '00:01:20'])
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

  it('maps a collaborative knowledge-building draft onto the eight review headings', () => {
    const minutes = faceChatMinutesFromTemplateDraft(
      'collab',
      JSON.stringify({
        title: '一次函数导入',
        summary: '这次要解决导入过长的问题。讨论后定了先出示生活情境。',
        sections: {
          basics: ['教研主题是一次函数导入。研讨类型是集体备课。'],
          start: ['核心问题是导入怎样既有情境又不占课时。'],
          links: ['李老师接着王老师的情境，补充了学生前测里的常见错答。'],
          debate: ['本次缺少互动辨析。'],
          consensus: ['共识：导入先出示购票情境。', '保留：张老师认为还可以用表格导入。'],
          landing: ['周五由李老师试教。'],
          open: ['情境导入后如何过渡到变量关系还没讨论。'],
          thread: ['问题从导入时长提出，补充了错答依据，停在过渡环节。'],
        },
      }),
      '王老师、李老师'
    )
    expect(minutes?.sections.map((section) => section.titleKey)).toEqual([
      'mindmate.faceChat.section.basics',
      'mindmate.faceChat.section.start',
      'mindmate.faceChat.section.links',
      'mindmate.faceChat.section.debate',
      'mindmate.faceChat.section.consensus',
      'mindmate.faceChat.section.landing',
      'mindmate.faceChat.section.open',
      'mindmate.faceChat.section.thread',
    ])
    expect(minutes?.sections[3]?.bullets).toEqual(['本次缺少互动辨析。'])
    expect(minutes?.sections[4]?.bullets).toEqual([
      '共识：导入先出示购票情境。',
      '保留：张老师认为还可以用表格导入。',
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
      { speaker: '段艳艳', stamp: '00:00:00', text: 'The network is a bit stuck' },
      { speaker: '戴亚洁', stamp: '00:00:05', text: 'I am at home' },
    ])
    expect(faceChatVerbatimFromDraft('{"lines":[]}', original)).toBeNull()
  })

  it('filters the verbatim transcript by keyword', () => {
    const lines = faceChatVerbatimLines(
      [turn('网络有点卡', 0, 0), turn('我在家', 5_000, 1)],
      label,
      '在家'
    )
    expect(lines).toEqual([{ speaker: '戴亚洁', stamp: '00:00:05', text: '我在家' }])
  })
})

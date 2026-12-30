import { describe, expect, it } from 'vitest'

import {
  collabAssistantLibraryDiagramId,
  collabAssistantOffersCanvasEdit,
  collabMessageRowKey,
  collabMessagesForShareExport,
  displayMindmateSeminarContent,
  lastFinishedAssistantIndex,
  mergeMindmateSeminarSnapshot,
  nextCollabFeedback,
  previousCollabUserPrompt,
  resolveCollabAssistantEndContent,
  shouldShowCollabWordTemplateExport,
} from '@/utils/mindmateSeminarDisplay'

const TEACHING = [
  '## 基本信息',
  '课例名称：《呼吸作用》教学设计',
  '## 教学内容分析',
  '本节围绕细胞呼吸展开。',
  '## 学习活动设计',
  '环节一',
  '<!-- mg-reply-kind:teaching_instruction -->',
  '[mg-reply-kind:teaching_instruction]',
].join('\n')

describe('mindmateSeminarDisplay', () => {
  it('keeps peer text unchanged and strips MindMate reply-kind markers', () => {
    expect(displayMindmateSeminarContent('大家好', 'user')).toBe('大家好')
    expect(displayMindmateSeminarContent(TEACHING, 'assistant')).toContain('课例名称：《呼吸作用》教学设计')
    expect(displayMindmateSeminarContent(TEACHING, 'assistant')).not.toContain('mg-reply-kind')
  })

  it('shows Word export only on finished teaching-instruction replies', () => {
    expect(shouldShowCollabWordTemplateExport({ role: 'assistant', content: TEACHING })).toBe(true)
    expect(
      shouldShowCollabWordTemplateExport({
        role: 'assistant',
        content: TEACHING,
        streaming: true,
      })
    ).toBe(false)
    expect(shouldShowCollabWordTemplateExport({ role: 'user', content: TEACHING })).toBe(false)
    expect(shouldShowCollabWordTemplateExport({ role: 'assistant', content: '普通问答' })).toBe(
      false
    )
    expect(
      shouldShowCollabWordTemplateExport({
        role: 'assistant',
        content:
          '### 环节一：创设情境（细化版）\n<!-- mg-reply-kind:teaching_instruction -->',
      })
    ).toBe(false)
  })

  it('reads library diagram id from finished assistant markdown only', () => {
    const withId = '见图\n<!-- mg-diagram-id:aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee -->'
    expect(collabAssistantLibraryDiagramId({ role: 'assistant', content: withId })).toBe(
      'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
    )
    expect(
      collabAssistantLibraryDiagramId({ role: 'assistant', content: withId, streaming: true })
    ).toBeNull()
    expect(collabAssistantLibraryDiagramId({ role: 'user', content: withId })).toBeNull()
  })

  it('offers canvas edit for a preview image even without a library id', () => {
    const preview = '见图\n![](https://host/temp_images/dingtalk_deadbeef_1710000000.png?sig=x)'
    expect(collabAssistantOffersCanvasEdit({ role: 'assistant', content: preview })).toBe(true)
    expect(
      collabAssistantOffersCanvasEdit({ role: 'assistant', content: preview, streaming: true })
    ).toBe(false)
    expect(collabAssistantOffersCanvasEdit({ role: 'user', content: preview })).toBe(false)
    expect(collabAssistantOffersCanvasEdit({ role: 'assistant', content: '普通问答' })).toBe(false)
  })

  it('finds the previous user prompt for an assistant row', () => {
    const rows = [
      { role: 'user' as const, content: '先聊一下' },
      { role: 'user' as const, content: '请写教学设计' },
      { role: 'assistant' as const, content: TEACHING },
    ]
    expect(previousCollabUserPrompt(rows, 2)).toBe('请写教学设计')
    expect(previousCollabUserPrompt(rows, 0)).toBeUndefined()
  })

  it('keys rows by server id then client key', () => {
    expect(collabMessageRowKey({ id: 12, role: 'user' }, 0)).toBe('id-12')
    expect(collabMessageRowKey({ clientKey: 'ck-1', role: 'user' }, 3)).toBe('ck-1')
    expect(collabMessageRowKey({ role: 'assistant' }, 4)).toBe('msg-4-assistant')
  })

  it('toggles like/dislike the same way as 1:1', () => {
    expect(nextCollabFeedback(undefined, 'like')).toBe('like')
    expect(nextCollabFeedback('like', 'like')).toBeNull()
    expect(nextCollabFeedback('like', 'dislike')).toBe('dislike')
  })

  it('picks the last finished assistant for the always-visible bar', () => {
    expect(
      lastFinishedAssistantIndex([
        { role: 'user', content: '问' },
        { role: 'assistant', content: '答一' },
        { role: 'assistant', content: '答二', streaming: true },
      ])
    ).toBe(1)
  })

  it('maps seminar rows to share-export messages without stream stubs', () => {
    const rows = collabMessagesForShareExport([
      { id: 1, role: 'user', content: '请写教学设计' },
      { role: 'assistant', content: TEACHING, streaming: true },
      { id: 2, role: 'assistant', content: TEACHING },
    ])
    expect(rows).toHaveLength(2)
    expect(rows[1].content).toBe(
      [
        '## 基本信息',
        '课例名称：《呼吸作用》教学设计',
        '## 教学内容分析',
        '本节围绕细胞呼吸展开。',
        '## 学习活动设计',
        '环节一',
      ].join('\n')
    )
    expect(rows[1].id).toBe('id-2')
  })

  it('keeps lines already on screen when the snapshot window moved forward', () => {
    const merged = mergeMindmateSeminarSnapshot(
      [
        { id: 1, role: 'user', content: 'first', sender_user_id: 2 },
        { id: 2, role: 'user', content: 'second', sender_user_id: 2 },
      ],
      [
        { id: 4, role: 'user', content: 'fourth', sender_user_id: 8 },
        { id: 5, role: 'user', content: 'fifth', sender_user_id: 8 },
      ]
    )
    expect(merged.map((row) => row.id)).toEqual([1, 2, 4, 5])
  })

  it('keeps a live message that arrived before a stale snapshot', () => {
    const merged = mergeMindmateSeminarSnapshot(
      [
        { id: 1, role: 'user', content: 'earlier', sender_user_id: 2 },
        { id: 4, role: 'user', content: 'just sent', sender_user_id: 8 },
      ],
      [{ id: 1, role: 'user', content: 'earlier', sender_user_id: 2 }]
    )
    expect(merged.map((row) => row.id)).toEqual([1, 4])
    expect(merged[1].content).toBe('just sent')
  })

  it('drops an optimistic send once the snapshot contains it', () => {
    const merged = mergeMindmateSeminarSnapshot(
      [
        {
          role: 'user',
          content: 'hello',
          sender_user_id: 3,
          clientKey: 'local-1',
        },
      ],
      [{ id: 9, role: 'user', content: 'hello', sender_user_id: 3 }]
    )
    expect(merged).toEqual([{ id: 9, role: 'user', content: 'hello', sender_user_id: 3 }])
  })

  it('replaces a streamed prefix with the finished assistant text', () => {
    expect(resolveCollabAssistantEndContent('Hel', 'Hello')).toBe('Hello')
    expect(resolveCollabAssistantEndContent('HelloHello', 'Hello')).toBe('HelloHello')
    expect(resolveCollabAssistantEndContent('Helo', 'Hello')).toBe('Hello')
  })
})

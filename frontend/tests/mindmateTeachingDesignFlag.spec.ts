import { describe, expect, it } from 'vitest'

import { stripMindmateDiagramIdComments } from '@/utils/mindmateDiagramMeta'
import {
  isTeachingDesignAssistantMessage,
  isTeachingDesignDocument,
  isTeachingDesignReply,
  isTeachingInstructionOutputs,
  isTeachingInstructionReply,
  parseTeachingInstructionKind,
  stripTeachingDesignFlags,
} from '@/utils/mindmateTeachingDesignFlag'

const COMPLETE_DESIGN = [
  '## 基本信息',
  '课例名称：《呼吸作用》教学设计',
  '## 教学内容分析',
  '本节围绕细胞呼吸展开。',
  '## 学习活动设计',
  '环节一：创设情境',
  '<!-- mg-reply-kind:teaching_instruction -->',
].join('\n')

const FRAGMENT_REPLY = [
  '### 环节一：创设情境，引发认知冲突（细化版）',
  '本环节承担三项功能。',
  '<!-- mg-reply-kind:teaching_instruction -->',
].join('\n')

describe('mindmateTeachingDesignFlag', () => {
  it('parses HTML comment and bracket markers', () => {
    expect(parseTeachingInstructionKind('正文\n<!-- mg-reply-kind:teaching_instruction -->')).toBe(
      'teaching_instruction'
    )
    expect(isTeachingInstructionReply('正文\n[mg-reply-kind:teaching_instruction]')).toBe(true)
    expect(isTeachingInstructionReply('普通问答')).toBe(false)
  })

  it('shows teaching-design actions only on flagged assistant replies', () => {
    expect(
      isTeachingDesignAssistantMessage({
        role: 'assistant',
        content: COMPLETE_DESIGN,
      })
    ).toBe(true)
    expect(
      isTeachingDesignAssistantMessage({
        role: 'assistant',
        content: COMPLETE_DESIGN.replace('<!-- mg-reply-kind:teaching_instruction -->', ''),
        exportWordTemplate: true,
      })
    ).toBe(true)
    expect(
      isTeachingDesignAssistantMessage({
        role: 'assistant',
        content: '普通问答',
        exportWordTemplate: true,
      })
    ).toBe(false)
    expect(
      isTeachingDesignAssistantMessage({
        role: 'assistant',
        content: FRAGMENT_REPLY,
        exportWordTemplate: true,
      })
    ).toBe(false)
    expect(
      isTeachingDesignAssistantMessage({
        role: 'assistant',
        content: '普通问答，这里提到了教学设计四个字',
      })
    ).toBe(false)
    expect(
      isTeachingDesignAssistantMessage({
        role: 'user',
        content: COMPLETE_DESIGN,
      })
    ).toBe(false)
    expect(
      isTeachingDesignAssistantMessage({
        role: 'assistant',
        content: COMPLETE_DESIGN,
        isStreaming: true,
      })
    ).toBe(false)
  })

  it('treats a full lesson plan as a teaching design and ignores refinements', () => {
    expect(isTeachingDesignDocument(COMPLETE_DESIGN)).toBe(true)
    expect(isTeachingDesignReply(COMPLETE_DESIGN)).toBe(true)
    expect(isTeachingDesignDocument(FRAGMENT_REPLY)).toBe(false)
    expect(isTeachingDesignReply(FRAGMENT_REPLY)).toBe(false)
    expect(isTeachingInstructionReply(FRAGMENT_REPLY)).toBe(true)
  })

  it('reads workflow outputs', () => {
    expect(isTeachingInstructionOutputs({ mg_reply_kind: 'teaching_instruction' })).toBe(true)
    expect(isTeachingInstructionOutputs({ export_word_template: true })).toBe(true)
    expect(isTeachingInstructionOutputs({ other: 1 })).toBe(false)
  })

  it('strips both markers from display markdown', () => {
    const raw =
      '课例正文\n<!-- mg-reply-kind:teaching_instruction -->\n[mg-reply-kind:teaching_instruction]'
    expect(stripTeachingDesignFlags(raw)).toBe('课例正文')
    expect(stripMindmateDiagramIdComments(raw)).toBe('课例正文')
    expect(stripMindmateDiagramIdComments(raw)).not.toContain('mg-reply-kind')
  })

  it('strips incomplete trailing markers while streaming', () => {
    expect(stripTeachingDesignFlags('课例\n<!-- mg-reply-kind:teaching_instru')).toBe('课例')
    expect(stripTeachingDesignFlags('课例\n[mg-reply-kind:teaching_')).toBe('课例')
  })
})

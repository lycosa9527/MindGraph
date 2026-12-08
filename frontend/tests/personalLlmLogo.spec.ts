import { describe, expect, it } from 'vitest'

import { personalLlmLogo } from '@/config/llmLogos'

describe('personalLlmLogo', () => {
  it('uses the platform mark for a named token plan', () => {
    expect(personalLlmLogo('kimi', 'kimi-k3.1-pro')).toBe('kimi')
    expect(personalLlmLogo('minimax')).toBe('minimax')
    expect(personalLlmLogo('siliconflow', 'Qwen/Qwen2.5-7B-Instruct')).toBe('siliconcloud')
    expect(personalLlmLogo('qianfan')).toBe('wenxin')
    expect(personalLlmLogo('zhipu', 'glm-5.4')).toBe('zhipu')
  })

  it('uses the model brand for a third-party channel', () => {
    expect(personalLlmLogo('custom', 'gpt-6.2-astra', 'openai_chat')).toBe('openai')
    expect(personalLlmLogo('custom', 'claude-sonnet', 'openai_chat')).toBe('claude')
    expect(personalLlmLogo('custom', 'gemini-2.5-flash', 'openai_chat')).toBe('gemini')
    expect(personalLlmLogo('custom', 'llama-3.3', 'openai_chat')).toBe('meta')
    expect(personalLlmLogo('custom', 'mistral-large', 'openai_chat')).toBe('mistral')
    expect(personalLlmLogo('custom', 'grok-4', 'openai_chat')).toBe('grok')
    expect(personalLlmLogo('custom', 'command-r', 'openai_chat')).toBe('cohere')
  })

  it('uses the protocol when the model name has no brand', () => {
    expect(personalLlmLogo('custom', 'school-local', 'anthropic_messages')).toBe('claude')
    expect(personalLlmLogo('custom', 'school-local', 'gemini')).toBe('gemini')
    expect(personalLlmLogo('custom', 'school-local', 'openai_chat')).toBe('api')
  })
})

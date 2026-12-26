import { describe, expect, it } from 'vitest'

import { canvasMenuModelLabel, canvasRunModel } from '@/config/canvasLlmMenu'

describe('canvas LLM menu model label', () => {
  it('shows the live model id instead of the marketing name', () => {
    expect(
      canvasMenuModelLabel('express', { express: 'deepseek-v4.1-flash' }, 'DeepSeek Flash')
    ).toBe('deepseek-v4.1-flash')
    expect(canvasMenuModelLabel('qwen3-max', { 'qwen3-max': ' qwen3.8-max ' }, 'Qwen Max')).toBe(
      'qwen3.8-max'
    )
    expect(canvasMenuModelLabel('glm', { glm: 'glm-5-3-flash-260828' }, 'GLM Flash')).toBe(
      'glm-5-3-flash'
    )
    expect(
      canvasMenuModelLabel('doubao21', { doubao21: 'doubao-seed-2-1-turbo-260628' }, '豆包')
    ).toBe('doubao-seed-2-1-turbo')
  })

  it('reads legacy model ids but prefers the current id on a mixed deployment', () => {
    expect(canvasMenuModelLabel('glm', { kimi: 'glm-old' }, 'GLM')).toBe('glm-old')
    expect(canvasMenuModelLabel('glm', { kimi: 'glm-old', glm: 'glm-new' }, 'GLM')).toBe('glm-new')
    expect(canvasRunModel('kimi', false)).toBe('glm')
    expect(canvasRunModel('kimi', true)).toBe('qwen')
    expect(canvasRunModel('qwen', false)).toBe('express')
  })

  it('keeps the translated name when no model id is configured', () => {
    expect(canvasMenuModelLabel('glm', { glm: '  ' }, 'GLM Flash')).toBe('GLM Flash')
    expect(canvasMenuModelLabel('doubao21', {}, '豆包')).toBe('豆包')
  })
})

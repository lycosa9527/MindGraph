import { describe, expect, it, vi } from 'vitest'

import { useOrgCustomLlm } from '@/composables/llm/useOrgCustomLlm'

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    user: {
      customLlmEnabled: true,
      customLlmModel: '校本大模型',
      personalLlmEnabled: true,
      personalLlmModel: 'glm-4-flash',
      personalLlmProvider: 'zhipu',
    },
  }),
}))

describe('useOrgCustomLlm member channel', () => {
  it('shows the member model ahead of the school model', () => {
    const { customLlmEnabled, customLlmModel, customLlmLogo, canvasModels, displayNameForModel } =
      useOrgCustomLlm()
    expect(customLlmEnabled.value).toBe(true)
    expect(customLlmModel.value).toBe('glm-4-flash')
    expect(customLlmLogo.value).toBe('zhipu')
    expect(canvasModels.value).toEqual(['qwen'])
    expect(displayNameForModel('qwen')).toBe('glm-4-flash')
  })
})

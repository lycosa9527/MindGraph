import { describe, expect, it } from 'vitest'

import { normalizeAuthUser } from '@/utils/normalizeAuthUser'

const loginPayload = {
  id: 42,
  name: 'Ada',
  phone: '13800000000',
  role: 'teacher' as const,
  ui_language: 'zh',
  prompt_language: 'zh',
  match_prompt_to_ui: true,
  ui_version: 'international',
  allows_simplified_chinese: true,
  daily_tokens: {
    cap: 5000000,
    used_today: 12345,
    remaining_today: 4987655,
  },
}

describe('normalizeAuthUser', () => {
  it('keeps persisted UI language when mapping a login payload', () => {
    const user = normalizeAuthUser(loginPayload)
    expect(user.uiLanguage).toBe('zh')
    expect(user.promptLanguage).toBe('zh')
    expect(user.matchPromptToUi).toBe(true)
    expect(user.bilingualUiEnabled).toBeUndefined()
    expect(user.presenterUiLocale).toBeNull()
  })

  it('maps bilingual UI prefs from /me', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      bilingual_ui_enabled: true,
      presenter_ui_locale: 'ja',
    })
    expect(user.bilingualUiEnabled).toBe(true)
    expect(user.presenterUiLocale).toBe('ja')
  })

  it('coerces presenter zh to en when Simplified Chinese is not allowed', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      allows_simplified_chinese: false,
      bilingual_ui_enabled: true,
      presenter_ui_locale: 'zh',
    })
    expect(user.presenterUiLocale).toBe('en')
  })

  it('is idempotent so login + setUser does not drop camelCase language fields', () => {
    const once = normalizeAuthUser(loginPayload)
    const twice = normalizeAuthUser(once)
    expect(twice.uiLanguage).toBe('zh')
    expect(twice.promptLanguage).toBe('zh')
    expect(twice.matchPromptToUi).toBe(true)
    expect(twice.allowsSimplifiedChinese).toBe(true)
    expect(twice.uiVersion).toBe('international')
    expect(twice.dailyTokens).toEqual({
      cap: 5000000,
      usedToday: 12345,
      remainingToday: 4987655,
    })
  })

  it('maps the school SSO lock from the organization payload', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      organization: { id: 7, name: '雁南小学', sso_locked: true },
    })
    expect(user.ssoLocked).toBe(true)
  })

  it('maps daily token usage from /me', () => {
    const user = normalizeAuthUser(loginPayload)
    expect(user.dailyTokens).toEqual({
      cap: 5000000,
      usedToday: 12345,
      remainingToday: 4987655,
    })
  })

  it('maps thinking coins from a login payload so the sidebar can show without /me', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      thinking_coins: { balance: 42, eligible: true },
    })
    expect(user.thinkingCoins).toEqual({ balance: 42, eligible: true })
  })

  it('leaves thinking coins unset when login omits the field', () => {
    const user = normalizeAuthUser(loginPayload)
    expect(user.thinkingCoins).toBeUndefined()
  })

  it('hydrates ribbon height and last tab from /me', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      v3_ribbon_classic: true,
      v3_ribbon_tab: 'Review',
    })
    expect(user.v3RibbonClassic).toBe(true)
    expect(user.v3RibbonTab).toBe('teaching')
  })

  it('maps retired draw and learn ribbon tabs onto edit and teaching', () => {
    expect(normalizeAuthUser({ ...loginPayload, v3_ribbon_tab: 'draw' }).v3RibbonTab).toBe('edit')
    expect(normalizeAuthUser({ ...loginPayload, v3_ribbon_tab: 'learn' }).v3RibbonTab).toBe(
      'teaching'
    )
    expect(normalizeAuthUser({ ...loginPayload, v3_ribbon_tab: 'ai' }).v3RibbonTab).toBe('ai')
  })

  it('hydrates classroom remote visibility from /me', () => {
    expect(
      normalizeAuthUser({ ...loginPayload, classroom_remote_visible: false }).classroomRemoteVisible
    ).toBe(false)
    expect(normalizeAuthUser(loginPayload).classroomRemoteVisible).toBe(true)
  })

  it('hydrates quick-access remote visibility from /me and defaults closed', () => {
    expect(
      normalizeAuthUser({ ...loginPayload, quick_access_remote_visible: true })
        .quickAccessRemoteVisible
    ).toBe(true)
    expect(
      normalizeAuthUser({ ...loginPayload, quick_access_remote_visible: false })
        .quickAccessRemoteVisible
    ).toBe(false)
    expect(normalizeAuthUser(loginPayload).quickAccessRemoteVisible).toBe(false)
  })

  it('hydrates custom quick-access prompts and drops unknown keys', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      quick_access_prompt_overrides: {
        'landing.international.example1': '  custom prompt  ',
        other: 'skip',
      },
    })
    expect(user.quickAccessPromptOverrides).toEqual({
      'landing.international.example1': 'custom prompt',
    })
    expect(normalizeAuthUser(loginPayload).quickAccessPromptOverrides).toEqual({})
  })

  it('drops unknown ribbon tabs', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      v3RibbonClassic: false,
      v3RibbonTab: 'favorites',
    })
    expect(user.v3RibbonClassic).toBe(false)
    expect(user.v3RibbonTab).toBeNull()
  })

  it('coerces BCP 47 aliases such as zh-CN to the enabled UI locale', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      ui_language: 'zh-CN',
    })
    expect(user.uiLanguage).toBe('zh')
  })

  it('maps school custom LLM from the organization payload and stays idempotent', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      organization: {
        id: 7,
        name: 'Demo School',
        custom_llm_enabled: true,
        custom_llm_model: '校本大模型',
      },
    })
    expect(user.schoolName).toBe('Demo School')
    expect(user.customLlmEnabled).toBe(true)
    expect(user.customLlmModel).toBe('校本大模型')
    const twice = normalizeAuthUser(user)
    expect(twice.customLlmEnabled).toBe(true)
    expect(twice.customLlmModel).toBe('校本大模型')
    expect(twice.schoolName).toBe('Demo School')
  })

  it('keeps a member model channel across a second normalize', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      personal_llm_enabled: true,
      personal_llm_model: 'qwen-plus',
      personal_llm_provider: 'dashscope',
      personal_llm_api_type: 'openai_chat',
    })
    expect(user.personalLlmEnabled).toBe(true)
    expect(user.personalLlmModel).toBe('qwen-plus')
    expect(user.personalLlmProvider).toBe('dashscope')
    expect(user.personalLlmApiType).toBe('openai_chat')
    const twice = normalizeAuthUser(user)
    expect(twice.personalLlmEnabled).toBe(true)
    expect(twice.personalLlmModel).toBe('qwen-plus')
    expect(twice.personalLlmProvider).toBe('dashscope')
    expect(twice.personalLlmApiType).toBe('openai_chat')
  })

  it('maps the Bayi first-login name prompt flag', () => {
    const unnamed = normalizeAuthUser({
      ...loginPayload,
      name: '八一用户',
      needs_display_name: true,
    })
    expect(unnamed.needsDisplayName).toBe(true)
    expect(unnamed.username).toBe('八一用户')

    const named = normalizeAuthUser({
      ...loginPayload,
      name: '王老师',
      needs_display_name: false,
    })
    expect(named.needsDisplayName).toBe(false)
    expect(named.username).toBe('王老师')

    const omitted = normalizeAuthUser({ ...loginPayload, name: '王老师' })
    expect(omitted.needsDisplayName).toBe(false)
  })

  it('prefers the organization display name for the sidebar chip', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      organization: {
        id: 7,
        name: 'internal-code',
        display_name: ' 北京市第一中学 ',
      },
    })
    expect(user.schoolName).toBe('北京市第一中学')
  })

  it('maps learning class id from login payload', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      role: 'student' as const,
      learning_class_id: 12,
    })
    expect(user.learningClassId).toBe(12)
    expect(user.learning_class_id).toBeUndefined()
  })

  it('maps the organization chain-of-thought switch and keeps it on a second pass', () => {
    const user = normalizeAuthUser({
      ...loginPayload,
      organization: { id: 7, name: 'Demo', show_chain_of_thought: true },
    })
    expect(user.showChainOfThought).toBe(true)
    expect(normalizeAuthUser(user).showChainOfThought).toBe(true)
    expect(normalizeAuthUser(loginPayload).showChainOfThought).toBe(false)
  })
})

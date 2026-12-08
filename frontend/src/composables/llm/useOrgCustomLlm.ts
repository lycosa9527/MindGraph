/**
 * Effective text-AI channel: a member model wins, then the school server.
 */
import { computed } from 'vue'

import { personalLlmLogo } from '@/config/llmLogos'
import { i18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'

export function useOrgCustomLlm() {
  const authStore = useAuthStore()

  const personalLlmEnabled = computed(() => authStore.user?.personalLlmEnabled === true)

  const personalLlmModel = computed(() => {
    const name = authStore.user?.personalLlmModel
    return typeof name === 'string' && name.trim() ? name.trim() : null
  })

  const personalLlmProvider = computed(() => {
    const provider = authStore.user?.personalLlmProvider
    return typeof provider === 'string' && provider.trim() ? provider.trim() : null
  })

  const personalLlmApiType = computed(() => {
    const value = authStore.user?.personalLlmApiType
    return typeof value === 'string' && value.trim() ? value.trim() : null
  })

  const orgLlmEnabled = computed(() => authStore.user?.customLlmEnabled === true)

  const orgLlmModel = computed(() => {
    const name = authStore.user?.customLlmModel
    return typeof name === 'string' && name.trim() ? name.trim() : null
  })

  const customLlmEnabled = computed(() => personalLlmEnabled.value || orgLlmEnabled.value)

  const customLlmModel = computed(() => {
    if (personalLlmEnabled.value && personalLlmModel.value) {
      return personalLlmModel.value
    }
    if (orgLlmEnabled.value && orgLlmModel.value) {
      return orgLlmModel.value
    }
    return null
  })

  const customLlmLogo = computed(() =>
    personalLlmEnabled.value
      ? personalLlmLogo(personalLlmProvider.value, personalLlmModel.value, personalLlmApiType.value)
      : 'qwen'
  )

  const canvasModels = computed(() => {
    if (customLlmEnabled.value) {
      return ['qwen'] as const
    }
    return ['express'] as const
  })

  function displayNameForModel(modelKey: string): string {
    if (customLlmModel.value) {
      return customLlmModel.value
    }
    if (modelKey === 'express') {
      return String(i18n.global.t('aiModel.express'))
    }
    const names: Record<string, string> = {
      qwen: 'Qwen',
      deepseek: 'DeepSeek',
      doubao: 'Doubao',
    }
    return names[modelKey] ?? modelKey
  }

  return {
    personalLlmEnabled,
    orgLlmEnabled,
    customLlmEnabled,
    customLlmModel,
    customLlmLogo,
    canvasModels,
    displayNameForModel,
  }
}

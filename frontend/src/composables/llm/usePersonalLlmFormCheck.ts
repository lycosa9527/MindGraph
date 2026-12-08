/**
 * Local shape checks and platform error toasts for the member model form.
 */
import { computed, ref } from 'vue'

import { useLanguage, useNotifications } from '@/composables'
import { type PersonalLlmField, personalLlmFieldIssues } from '@/config/personalLlmFieldCheck'
import type { PersonalLlmApiType, PersonalLlmProvider } from '@/config/personalLlmPresets'

export interface PersonalLlmDraftFields {
  provider: PersonalLlmProvider
  apiType: PersonalLlmApiType
  baseUrl: string
  apiKey: string
  model: string
}

const SERVER_FIELD_HINT: Record<PersonalLlmField, string> = {
  url: 'settings.models.errBadRequest',
  key: 'settings.models.errInvalidKey',
  model: 'settings.models.errModel',
}

const PROVIDER_TOAST: Record<string, string> = {
  invalid_api_key: 'settings.models.errInvalidKey',
  insufficient_quota: 'settings.models.errQuota',
  model_not_found: 'settings.models.errModel',
  rate_limit: 'settings.models.errRate',
  invalid_request: 'settings.models.errBadRequest',
  timeout: 'settings.models.errTimeout',
  unavailable: 'settings.models.errUnavailable',
  content_filter: 'settings.models.errContent',
}

export function usePersonalLlmFormCheck(readDraft: () => PersonalLlmDraftFields) {
  const { t } = useLanguage()
  const notify = useNotifications()
  const formChecked = ref(false)
  const urlTouched = ref(false)
  const keyTouched = ref(false)
  const modelTouched = ref(false)
  const serverField = ref<PersonalLlmField | ''>('')

  const fieldIssues = computed(() => personalLlmFieldIssues(readDraft()))

  function issueFor(field: PersonalLlmField): string {
    const local = fieldIssues.value.find((item) => item.field === field)?.key || ''
    const fromServer = serverField.value === field ? SERVER_FIELD_HINT[field] : ''
    const message = local || fromServer
    if (!message) {
      return ''
    }
    const visible =
      formChecked.value ||
      serverField.value === field ||
      (field === 'url' && urlTouched.value) ||
      (field === 'key' && keyTouched.value) ||
      (field === 'model' && modelTouched.value)
    return visible ? message : ''
  }

  function notifyProviderFailure(
    kind: string | null | undefined,
    fallback: string | null | undefined,
    param?: string | null
  ): void {
    formChecked.value = true
    if (kind === 'invalid_api_key') {
      serverField.value = 'key'
    } else if (kind === 'model_not_found' || param === 'model') {
      serverField.value = 'model'
    } else if (kind === 'invalid_request') {
      serverField.value = 'url'
    }
    const toastKey = kind ? PROVIDER_TOAST[kind] : ''
    if (toastKey) {
      notify.errorKey(toastKey)
      return
    }
    notify.error(fallback || t('settings.models.probeFail'))
  }

  function fieldsLookValid(): boolean {
    formChecked.value = true
    const first = fieldIssues.value[0]
    if (!first) {
      return true
    }
    notify.errorKey(first.key)
    return false
  }

  function clearServerField(): void {
    serverField.value = ''
  }

  function touch(field: PersonalLlmField): void {
    if (field === 'url') {
      urlTouched.value = true
    } else if (field === 'key') {
      keyTouched.value = true
    } else {
      modelTouched.value = true
    }
  }

  return {
    issueFor,
    notifyProviderFailure,
    fieldsLookValid,
    clearServerField,
    touch,
  }
}

/**
 * Signed-in member model channel.
 */
import { apiRequestJson } from '@/utils/apiClient'

export interface PersonalLlmPayload {
  enabled: boolean
  provider: string | null
  base_url: string | null
  model: string | null
  api_type: string | null
  asr_model: string | null
  tts_model: string | null
  api_key_masked: string | null
}

export interface PersonalLlmDraft {
  provider: string
  base_url: string
  api_key: string
  model: string
  api_type: string
  asr_model: string
  tts_model: string
}

export interface PersonalLlmProbeResult {
  online: boolean
  error?: string | null
  error_kind?: string | null
  error_param?: string | null
}

export interface PersonalLlmModelList {
  models: string[]
  error?: string | null
  error_kind?: string | null
  error_param?: string | null
}

export function fetchPersonalLlm(): Promise<PersonalLlmPayload> {
  return apiRequestJson<PersonalLlmPayload>('/api/auth/personal-llm')
}

export function savePersonalLlm(draft: PersonalLlmDraft): Promise<PersonalLlmPayload> {
  return apiRequestJson<PersonalLlmPayload>('/api/auth/personal-llm', {
    method: 'PUT',
    body: JSON.stringify(draft),
  })
}

export function pausePersonalLlm(): Promise<PersonalLlmPayload> {
  return apiRequestJson<PersonalLlmPayload>('/api/auth/personal-llm', {
    method: 'PUT',
    body: JSON.stringify({ use_platform: true, provider: '', model: '' }),
  })
}

export function clearPersonalLlm(): Promise<PersonalLlmPayload> {
  return apiRequestJson<PersonalLlmPayload>('/api/auth/personal-llm', { method: 'DELETE' })
}

export function probePersonalLlm(draft: PersonalLlmDraft): Promise<PersonalLlmProbeResult> {
  return apiRequestJson<PersonalLlmProbeResult>('/api/auth/personal-llm/probe', {
    method: 'POST',
    body: JSON.stringify(draft),
  })
}

export function listPersonalLlmModels(draft: PersonalLlmDraft): Promise<PersonalLlmModelList> {
  return apiRequestJson<PersonalLlmModelList>('/api/auth/personal-llm/models', {
    method: 'POST',
    body: JSON.stringify(draft),
  })
}

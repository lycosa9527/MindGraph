/**
 * Shape checks for a member's own model channel, before the platform is called.
 * A key that is only a character short should fail here.
 */
import type { PersonalLlmApiType, PersonalLlmProvider } from '@/config/personalLlmPresets'

export type PersonalLlmField = 'url' | 'key' | 'model'

export interface PersonalLlmFieldIssue {
  field: PersonalLlmField
  key: string
}

const SK_KEY = /^sk-[A-Za-z0-9]{20,}$/
const DASHSCOPE_KEY = /^sk-[A-Za-z0-9]{32,}$/
const ZHIPU_KEY = /^[A-Za-z0-9]{8,}\.[A-Za-z0-9]{8,}$/
const VOLCENGINE_UUID =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/
const VOLCENGINE_TOKEN = /^[A-Za-z0-9_-]{32,}$/
const GEMINI_KEY = /^AIza[0-9A-Za-z_-]{30,}$/
const ANTHROPIC_KEY = /^sk-ant-[A-Za-z0-9_-]{20,}$/
const HTTP_URL = /^https?:\/\/\S+$/i

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.toLowerCase()
  } catch {
    return ''
  }
}

function isPrivateIpv4(host: string): boolean {
  const parts = host.split('.')
  if (parts.length !== 4) {
    return false
  }
  const numbers = parts.map((part) => Number(part))
  if (numbers.some((part) => !Number.isInteger(part) || part < 0 || part > 255)) {
    return false
  }
  const [first, second] = numbers
  if (first === 10 || first === 127 || first === 169) {
    return true
  }
  if (first === 192 && second === 168) {
    return true
  }
  return first === 172 && second >= 16 && second <= 31
}

/** A school LAN server, including a raw IP and a local hostname. */
export function isLanApiUrl(url: string): boolean {
  const host = hostOf(url.trim())
  if (!host) {
    return false
  }
  if (host === 'localhost' || host.endsWith('.local') || host.endsWith('.lan')) {
    return true
  }
  return isPrivateIpv4(host)
}

function keyIssue(
  provider: PersonalLlmProvider,
  apiType: PersonalLlmApiType,
  apiKey: string,
  baseUrl: string
): string | null {
  if (/\s/.test(apiKey)) {
    return 'settings.models.keyWhitespace'
  }
  if (provider === 'custom' && isLanApiUrl(baseUrl)) {
    return null
  }
  if (apiType === 'gemini') {
    return GEMINI_KEY.test(apiKey) ? null : 'settings.models.keyShapeGemini'
  }
  if (apiType === 'anthropic_messages') {
    return ANTHROPIC_KEY.test(apiKey) ? null : 'settings.models.keyShapeAnthropic'
  }
  if (provider === 'dashscope') {
    return DASHSCOPE_KEY.test(apiKey) ? null : 'settings.models.keyShapeSk'
  }
  if (provider === 'kimi' || provider === 'deepseek') {
    return SK_KEY.test(apiKey) ? null : 'settings.models.keyShapeSk'
  }
  if (provider === 'zhipu') {
    return ZHIPU_KEY.test(apiKey) ? null : 'settings.models.keyShapeZhipu'
  }
  if (provider === 'volcengine') {
    const volcengineOk = apiKey.includes('-')
      ? VOLCENGINE_UUID.test(apiKey)
      : VOLCENGINE_TOKEN.test(apiKey)
    return volcengineOk ? null : 'settings.models.keyShapeVolcengine'
  }
  if (apiKey.length < 16) {
    return 'settings.models.keyTooShort'
  }
  return null
}

export function personalLlmFieldIssues(input: {
  provider: PersonalLlmProvider
  apiType: PersonalLlmApiType
  baseUrl: string
  apiKey: string
  model: string
}): PersonalLlmFieldIssue[] {
  const issues: PersonalLlmFieldIssue[] = []
  const url = input.baseUrl.trim()
  if (url && !HTTP_URL.test(url)) {
    issues.push({ field: 'url', key: 'settings.models.urlInvalid' })
  }
  const typedKey = input.apiKey.trim()
  if (typedKey) {
    const key = keyIssue(input.provider, input.apiType, typedKey, url)
    if (key) {
      issues.push({ field: 'key', key })
    }
  }
  const model = input.model.trim()
  if (model && (/\s/.test(input.model) || model.length < 2)) {
    issues.push({ field: 'model', key: 'settings.models.modelInvalid' })
  }
  return issues
}

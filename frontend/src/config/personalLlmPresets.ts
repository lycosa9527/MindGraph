/**
 * Providers a member can point at their own key.
 * URLs match services/llm/personal_llm_presets.py.
 */
import { LLM_LOGO_URLS } from '@/config/llmLogos'

export type PersonalLlmApiType =
  'openai_chat' | 'openai_responses' | 'anthropic_messages' | 'gemini'

export type PersonalLlmProvider =
  | 'custom'
  | 'dashscope'
  | 'volcengine'
  | 'zhipu'
  | 'kimi'
  | 'deepseek'
  | 'minimax'
  | 'hunyuan'
  | 'qianfan'
  | 'siliconflow'
  | 'stepfun'
  | 'spark'
  | 'baichuan'

export type PersonalLlmGroup = 'third' | 'china'

export interface PersonalLlmPreset {
  id: PersonalLlmProvider
  labelKey: string
  baseUrl: string
  modelHint: string
  mark: string
  group: PersonalLlmGroup
  /** Wires this platform documents. Chat Completions is first and the default. */
  protocols: readonly PersonalLlmApiType[]
  /** Official roots that differ from baseUrl for a wire. */
  protocolUrls?: Partial<Record<PersonalLlmApiType, string>>
}

export const CHINA_LLM_PROTOCOLS = ['openai_chat', 'openai_responses'] as const
export const THIRD_LLM_PROTOCOLS = [
  'openai_chat',
  'openai_responses',
  'anthropic_messages',
  'gemini',
] as const

export const PERSONAL_LLM_PROTOCOL_KEYS: Record<PersonalLlmApiType, string> = {
  openai_chat: 'settings.models.protocolChat',
  openai_responses: 'settings.models.protocolResponses',
  anthropic_messages: 'settings.models.protocolAnthropic',
  gemini: 'settings.models.protocolGemini',
}

export const GEMINI_DEFAULT_ROOT = 'https://generativelanguage.googleapis.com/v1beta'

export const PERSONAL_LLM_LOGOS: Partial<Record<PersonalLlmProvider, string>> = {
  dashscope: LLM_LOGO_URLS.qwen,
  volcengine: LLM_LOGO_URLS.doubao,
  zhipu: LLM_LOGO_URLS.zhipu,
  kimi: LLM_LOGO_URLS.kimi,
  deepseek: LLM_LOGO_URLS.deepseek,
  minimax: LLM_LOGO_URLS.minimax,
  hunyuan: LLM_LOGO_URLS.hunyuan,
  qianfan: LLM_LOGO_URLS.wenxin,
  siliconflow: LLM_LOGO_URLS.siliconcloud,
  stepfun: LLM_LOGO_URLS.stepfun,
  spark: LLM_LOGO_URLS.spark,
  baichuan: LLM_LOGO_URLS.baichuan,
}

export const PERSONAL_LLM_PRESETS: readonly PersonalLlmPreset[] = [
  {
    id: 'dashscope',
    labelKey: 'settings.models.providerDashscope',
    baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    modelHint: 'qwen4-max',
    mark: '百',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'volcengine',
    labelKey: 'settings.models.providerVolcengine',
    baseUrl: 'https://ark.cn-beijing.volces.com/api/v3',
    modelHint: 'doubao-seed-2-1-pro-260915',
    mark: '豆',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'zhipu',
    labelKey: 'settings.models.providerZhipu',
    baseUrl: 'https://open.bigmodel.cn/api/paas/v4',
    modelHint: 'glm-5.4',
    mark: 'Z',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
    protocolUrls: { openai_responses: 'https://open.bigmodel.cn/api/v1' },
  },
  {
    id: 'kimi',
    labelKey: 'settings.models.providerKimi',
    baseUrl: 'https://api.moonshot.cn/v1',
    modelHint: 'kimi-k3.1-pro',
    mark: 'K',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'deepseek',
    labelKey: 'settings.models.providerDeepseek',
    baseUrl: 'https://api.deepseek.com',
    modelHint: 'deepseek-flash',
    mark: '深',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'minimax',
    labelKey: 'settings.models.providerMinimax',
    baseUrl: 'https://api.minimaxi.com/v1',
    modelHint: 'MiniMax-M4',
    mark: 'M',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'hunyuan',
    labelKey: 'settings.models.providerHunyuan',
    baseUrl: 'https://tokenhub.tencentmaas.com/v1',
    modelHint: 'hy4',
    mark: '混',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'qianfan',
    labelKey: 'settings.models.providerQianfan',
    baseUrl: 'https://qianfan.baidubce.com/v2',
    modelHint: 'deepseek-v4.1-flash-1017',
    mark: '千',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'siliconflow',
    labelKey: 'settings.models.providerSiliconflow',
    baseUrl: 'https://api.siliconflow.cn/v1',
    modelHint: 'deepseek-ai/DeepSeek-V3.2',
    mark: '硅',
    group: 'china',
    protocols: ['openai_chat'],
  },
  {
    id: 'stepfun',
    labelKey: 'settings.models.providerStepfun',
    baseUrl: 'https://api.stepfun.com/v1',
    modelHint: 'step-5',
    mark: '阶',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'spark',
    labelKey: 'settings.models.providerSpark',
    baseUrl: 'https://tokens.xf-yun.com/v1',
    modelHint: 'deepseek-v41-flash',
    mark: '讯',
    group: 'china',
    protocols: CHINA_LLM_PROTOCOLS,
  },
  {
    id: 'baichuan',
    labelKey: 'settings.models.providerBaichuan',
    baseUrl: 'https://api.baichuan-ai.com/v1',
    modelHint: 'Baichuan4',
    mark: '川',
    group: 'china',
    protocols: ['openai_chat'],
  },
  {
    id: 'custom',
    labelKey: 'settings.models.providerOpenai',
    baseUrl: 'https://api.openai.com/v1',
    modelHint: 'gpt-6.2-astra',
    mark: 'API',
    group: 'third',
    protocols: THIRD_LLM_PROTOCOLS,
    protocolUrls: {
      anthropic_messages: 'https://api.anthropic.com',
      gemini: GEMINI_DEFAULT_ROOT,
    },
  },
]

const PRESET_IDS = new Set<string>(PERSONAL_LLM_PRESETS.map((item) => item.id))

function isPersonalLlmProvider(value: string | null | undefined): value is PersonalLlmProvider {
  return typeof value === 'string' && PRESET_IDS.has(value)
}

export function canonicalPersonalProvider(value: string | null | undefined): PersonalLlmProvider {
  if (value === 'openai' || value === 'custom') {
    return 'custom'
  }
  if (isPersonalLlmProvider(value)) {
    return value
  }
  return 'dashscope'
}

export function protocolsForProvider(provider: PersonalLlmProvider): readonly PersonalLlmApiType[] {
  return personalLlmPreset(provider).protocols
}

export function baseUrlFor(provider: PersonalLlmProvider, apiType: PersonalLlmApiType): string {
  const preset = personalLlmPreset(provider)
  return preset.protocolUrls?.[apiType] || preset.baseUrl
}

export function officialPersonalLlmRoots(provider: PersonalLlmProvider): string[] {
  const preset = personalLlmPreset(provider)
  const roots = [preset.baseUrl]
  if (preset.protocolUrls) {
    roots.push(...Object.values(preset.protocolUrls))
  }
  return roots.filter((item): item is string => Boolean(item))
}

export function personalLlmPreset(id: string | null | undefined): PersonalLlmPreset {
  const canonical = canonicalPersonalProvider(id)
  return PERSONAL_LLM_PRESETS.find((item) => item.id === canonical) ?? PERSONAL_LLM_PRESETS[0]
}

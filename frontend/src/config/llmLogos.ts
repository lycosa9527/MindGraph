/**
 * Brand marks for the canvas model menu.
 * Platform SVGs are from @lobehub/icons-static-svg (MIT). api.svg is local.
 */
import apiLogo from '@/assets/llm-logos/api.svg'
import baichuanLogo from '@/assets/llm-logos/baichuan.svg'
import claudeLogo from '@/assets/llm-logos/claude.svg'
import cohereLogo from '@/assets/llm-logos/cohere.svg'
import deepseekLogo from '@/assets/llm-logos/deepseek.svg'
import doubaoLogo from '@/assets/llm-logos/doubao.svg'
import geminiLogo from '@/assets/llm-logos/gemini.svg'
import grokLogo from '@/assets/llm-logos/grok.svg'
import hunyuanLogo from '@/assets/llm-logos/hunyuan.svg'
import kimiLogo from '@/assets/llm-logos/kimi.svg'
import metaLogo from '@/assets/llm-logos/meta.svg'
import minimaxLogo from '@/assets/llm-logos/minimax.svg'
import mistralLogo from '@/assets/llm-logos/mistral.svg'
import openaiLogo from '@/assets/llm-logos/openai.svg'
import qwenLogo from '@/assets/llm-logos/qwen.svg'
import siliconLogo from '@/assets/llm-logos/siliconcloud.svg'
import sparkLogo from '@/assets/llm-logos/spark.svg'
import stepfunLogo from '@/assets/llm-logos/stepfun.svg'
import wenxinLogo from '@/assets/llm-logos/wenxin.svg'
import zhipuLogo from '@/assets/llm-logos/zhipu.svg'

export const LLM_LOGO_NAMES = [
  'api',
  'baichuan',
  'claude',
  'cohere',
  'deepseek',
  'doubao',
  'gemini',
  'grok',
  'hunyuan',
  'kimi',
  'meta',
  'minimax',
  'mistral',
  'openai',
  'qwen',
  'siliconcloud',
  'spark',
  'stepfun',
  'wenxin',
  'zhipu',
] as const

export type LlmLogoName = (typeof LLM_LOGO_NAMES)[number]

export const LLM_LOGO_URLS: Record<LlmLogoName, string> = {
  api: apiLogo,
  baichuan: baichuanLogo,
  claude: claudeLogo,
  cohere: cohereLogo,
  deepseek: deepseekLogo,
  doubao: doubaoLogo,
  gemini: geminiLogo,
  grok: grokLogo,
  hunyuan: hunyuanLogo,
  kimi: kimiLogo,
  meta: metaLogo,
  minimax: minimaxLogo,
  mistral: mistralLogo,
  openai: openaiLogo,
  qwen: qwenLogo,
  siliconcloud: siliconLogo,
  spark: sparkLogo,
  stepfun: stepfunLogo,
  wenxin: wenxinLogo,
  zhipu: zhipuLogo,
}

const PLATFORM_LOGOS: Record<string, LlmLogoName> = {
  dashscope: 'qwen',
  volcengine: 'doubao',
  zhipu: 'zhipu',
  kimi: 'kimi',
  deepseek: 'deepseek',
  minimax: 'minimax',
  hunyuan: 'hunyuan',
  qianfan: 'wenxin',
  siliconflow: 'siliconcloud',
  stepfun: 'stepfun',
  spark: 'spark',
  baichuan: 'baichuan',
}

/** Third-party model ids. A named platform keeps its own mark. */
const MODEL_LOGOS: ReadonlyArray<readonly [RegExp, LlmLogoName]> = [
  [/(?:^|[/_.-])claude(?:$|[/_.\d-])/i, 'claude'],
  [/(?:^|[/_.-])gemini(?:$|[/_.\d-])/i, 'gemini'],
  [/(?:^|[/_.-])grok(?:$|[/_.\d-])/i, 'grok'],
  [/(?:^|[/_.-])llama(?:$|[/_.\d-])/i, 'meta'],
  [/(?:^|[/_.-])(?:mistral|mixtral)(?:$|[/_.\d-])/i, 'mistral'],
  [/(?:^|[/_.-])(?:cohere|command-r)(?:$|[/_.\d-])/i, 'cohere'],
  [/(?:^|[/_.-])(?:gpt|chatgpt|o1|o3|o4)(?:$|[/_.\d-])/i, 'openai'],
  [/(?:^|[/_.-])qwen(?:$|[/_.\d-])/i, 'qwen'],
  [/(?:^|[/_.-])glm(?:$|[/_.\d-])/i, 'zhipu'],
  [/(?:^|[/_.-])deepseek(?:$|[/_.\d-])/i, 'deepseek'],
  [/(?:^|[/_.-])doubao(?:$|[/_.\d-])/i, 'doubao'],
  [/(?:^|[/_.-])(?:kimi|moonshot)(?:$|[/_.\d-])/i, 'kimi'],
  [/(?:^|[/_.-])minimax(?:$|[/_.\d-])/i, 'minimax'],
  [/(?:^|[/_.-])(?:hunyuan|hy\d)(?:$|[/_.\d-])/i, 'hunyuan'],
  [/(?:^|[/_.-])(?:ernie|wenxin)(?:$|[/_.\d-])/i, 'wenxin'],
  [/(?:^|[/_.-])step(?:$|[/_.\d-])/i, 'stepfun'],
  [/(?:^|[/_.-])spark(?:$|[/_.\d-])/i, 'spark'],
  [/(?:^|[/_.-])baichuan(?:$|[/_.\d-])/i, 'baichuan'],
]

export function llmLogoUrl(name: LlmLogoName): string {
  return LLM_LOGO_URLS[name]
}

function logoFromModelId(model: string | null | undefined): LlmLogoName | null {
  const name = typeof model === 'string' ? model.trim() : ''
  if (!name) {
    return null
  }
  for (const [pattern, logo] of MODEL_LOGOS) {
    if (pattern.test(name)) {
      return logo
    }
  }
  return null
}

function logoForThirdParty(
  model: string | null | undefined,
  apiType: string | null | undefined
): LlmLogoName {
  const fromModel = logoFromModelId(model)
  if (fromModel) {
    return fromModel
  }
  if (apiType === 'anthropic_messages') {
    return 'claude'
  }
  if (apiType === 'gemini') {
    return 'gemini'
  }
  return 'api'
}

/** Mark for a member channel. A school channel stays on the Qwen mark. */
export function personalLlmLogo(
  provider: string | null | undefined,
  model?: string | null,
  apiType?: string | null
): LlmLogoName {
  const id = provider === 'openai' ? 'custom' : (provider ?? '').trim()
  if (id === 'custom') {
    return logoForThirdParty(model, apiType)
  }
  return PLATFORM_LOGOS[id] ?? 'qwen'
}

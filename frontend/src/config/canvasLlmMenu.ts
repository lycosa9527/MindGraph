/**
 * New-canvas model menu. One choice runs at a time. Express stays the default.
 * Custom and legacy keys stay valid for saved diagrams and are not listed.
 */
import type { LlmLogoName } from '@/config/llmLogos'

export type CanvasLlmLogo = LlmLogoName

export interface CanvasLlmMenuItem {
  id: string
  labelKey: string
  modelKey: string
  logo: CanvasLlmLogo
}

/** Drop a trailing YYMMDD snapshot, such as `-260828`, from a menu label. */
export function canvasMenuModelDisplayName(modelId: string): string {
  return modelId.replace(/-(\d{6})$/, '')
}

/** Gray name in the canvas menu. A live id wins; otherwise the translated fallback. */
export function canvasMenuModelLabel(
  id: string,
  live: Readonly<Record<string, string>> | null | undefined,
  fallback: string
): string {
  const slot = canonicalCanvasLlmModel(id)
  const name = live?.[slot] ?? (slot === 'glm' ? live?.kimi : undefined)
  if (typeof name === 'string' && name.trim()) {
    return canvasMenuModelDisplayName(name.trim())
  }
  return fallback
}

export const CANVAS_LLM_MENU: readonly CanvasLlmMenuItem[] = [
  {
    id: 'express',
    labelKey: 'aiModel.menu.express',
    modelKey: 'aiModel.menu.expressModel',
    logo: 'deepseek',
  },
  {
    id: 'qwen3.8-flash',
    labelKey: 'aiModel.menu.qwen',
    modelKey: 'aiModel.menu.qwenModel',
    logo: 'qwen',
  },
  {
    id: 'qwen3-max',
    labelKey: 'aiModel.menu.max',
    modelKey: 'aiModel.menu.maxModel',
    logo: 'qwen',
  },
  {
    id: 'glm',
    labelKey: 'aiModel.menu.kimi',
    modelKey: 'aiModel.menu.kimiModel',
    logo: 'zhipu',
  },
  {
    id: 'doubao21',
    labelKey: 'aiModel.menu.doubao',
    modelKey: 'aiModel.menu.doubaoModel',
    logo: 'doubao',
  },
]

const MENU_IDS = CANVAS_LLM_MENU.map((item) => item.id)

/** Saved diagrams and older clients still name the GLM Flash slot ``kimi``. */
export function canonicalCanvasLlmModel(value: string): string {
  return value === 'kimi' ? 'glm' : value
}

/** Menu ids plus older canvas keys still stored on diagrams. */
export const CANVAS_LLM_MODELS = [...MENU_IDS, 'qwen', 'deepseek', 'doubao', 'kimi'] as const

export type CanvasLlmModel = (typeof CANVAS_LLM_MODELS)[number]

const CANVAS_LLM_SET = new Set<string>(CANVAS_LLM_MODELS)

export function isCanvasLlmModel(value: string | null | undefined): value is CanvasLlmModel {
  return typeof value === 'string' && CANVAS_LLM_SET.has(value)
}

/** Model id for the next canvas generation or brainstorm. School override stays on qwen. */
export function canvasRunModel(selected: string | null | undefined, customLlm: boolean): string {
  if (customLlm) {
    return 'qwen'
  }
  const canonical = selected ? canonicalCanvasLlmModel(selected) : ''
  if (canonical && CANVAS_LLM_MENU.some((item) => item.id === canonical)) {
    return canonical
  }
  return 'express'
}

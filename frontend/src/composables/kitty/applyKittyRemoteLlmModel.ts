/**
 * Apply remote Kitty LLM model choice onto desktop llmResults (+ switch when ready).
 */
import { canonicalCanvasLlmModel, isCanvasLlmModel } from '@/config/canvasLlmMenu'
import { requestLlmMenuPersist, selectCanvasLlmModel } from '@/stores/llmMenuChoice'
import type { LLMModel } from '@/stores/llmResults'
import { useLLMResultsStore } from '@/stores/llmResults'

export function normalizeKittyLlmModel(raw: unknown): LLMModel | null {
  if (typeof raw !== 'string') {
    return null
  }
  const key = raw.trim().toLowerCase()
  return isCanvasLlmModel(key) ? canonicalCanvasLlmModel(key) : null
}

/**
 * Sync desktop (or shared Pinia) to the Kitty-selected model.
 * Ready cache → switchToModel; otherwise setSelectedModel only.
 */
export async function applyKittyRemoteLlmModel(rawModel: unknown): Promise<boolean> {
  const llmResultsStore = useLLMResultsStore()
  // Do not claim selectedModel from a background live_context poll while
  // auto-complete is regenerating — that skips first-result paint.
  if (llmResultsStore.isGenerating) {
    return false
  }
  const model = normalizeKittyLlmModel(rawModel)

  if (llmResultsStore.selectedModel === model) {
    return false
  }
  if (model == null) {
    llmResultsStore.setSelectedModel(null)
    requestLlmMenuPersist()
  } else {
    await selectCanvasLlmModel(model)
  }
  return true
}

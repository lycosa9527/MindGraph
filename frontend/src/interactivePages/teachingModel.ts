/**
 * Teaching-workspace model choice. The list is the canvas menu; the open
 * diagram is left unchanged when the teacher picks a model here.
 */
import { useOrgCustomLlm } from '@/composables/llm/useOrgCustomLlm'
import { CANVAS_LLM_MENU, canvasRunModel, isCanvasLlmModel } from '@/config/canvasLlmMenu'
import { useLLMResultsStore } from '@/stores'

export function isTeachingModel(value: unknown): value is string {
  return value === 'qwen' || (typeof value === 'string' && isCanvasLlmModel(value))
}

/** Model id sent to the planner. A saved task choice wins over the canvas menu. */
export function teachingPlanModel(saved?: string): string {
  if (useOrgCustomLlm().customLlmEnabled.value) {
    return 'qwen'
  }
  if (saved && CANVAS_LLM_MENU.some((item) => item.id === saved)) {
    return saved
  }
  return canvasRunModel(useLLMResultsStore().canvasModelChoice, false)
}

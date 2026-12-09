import { type ComputedRef, computed } from 'vue'

import { layoutShowsDiagram } from '@/config/trainingSlideLayouts'
import { useTrainingStore } from '@/stores/training'
import type { TrainingCourseStep, TrainingTopicOption } from '@/types/training'

export const TRAINING_TOPIC_OPTION_MAX = 20
export const TRAINING_TOPICS_DRAG = 'application/x-mg-training-topics'

/** Keyword slots for each diagram, aligned with `diagramTemplates.*`. */
const DIAGRAM_TOPIC_SLOTS: Record<string, readonly string[]> = {
  circle_map: ['topic'],
  bubble_map: ['topic'],
  double_bubble_map: ['itemA', 'itemB'],
  tree_map: ['criterion', 'subject'],
  brace_map: ['subject'],
  flow_map: ['process'],
  multi_flow_map: ['event'],
  bridge_map: ['relation'],
  mindmap: ['theme'],
  mind_map: ['theme'],
  concept_map: ['topic'],
}

const CENTER_TOPIC_NODE: Record<string, string> = {
  tree_map: 'tree-topic',
  flow_map: 'flow-topic',
  multi_flow_map: 'event',
  brace_map: 'brace-whole',
  bridge_map: 'dimension-label',
}

export function diagramTopicSlots(diagramType: string | null | undefined): string[] {
  const type = (diagramType || '').trim()
  if (!type) return []
  return [...(DIAGRAM_TOPIC_SLOTS[type] ?? ['topic'])]
}

/** 选题 belongs on a slide that is actually showing a diagram. */
export function stepHasDiagramTopics(step: TrainingCourseStep | null | undefined): boolean {
  const type = (step?.diagram_type || '').trim()
  if (!type) return false
  if (step?.full_canvas) return true
  return layoutShowsDiagram(step?.layout)
}

export function setTrainingTopicsDragLive(next: boolean): void {
  useTrainingStore().setTopicsDragLive(next)
}

export function useTrainingTopicsDragLive(): ComputedRef<boolean> {
  const training = useTrainingStore()
  return computed(() => training.topicsDragLive)
}

export function isTrainingTopicsDrag(transfer: DataTransfer | null): boolean {
  if (!transfer) return false
  const types = Array.from(transfer.types)
  return types.includes(TRAINING_TOPICS_DRAG) || types.includes('text/plain')
}

export function isTrainingTopicsDrop(transfer: DataTransfer | null): boolean {
  if (!transfer) return false
  if (transfer.getData(TRAINING_TOPICS_DRAG) === '1') return true
  return transfer.getData('text/plain') === 'topics'
}

export function stepUsesDualTopics(step: TrainingCourseStep | null | undefined): boolean {
  return diagramTopicSlots(step?.diagram_type).length > 1
}

export function topicCenterNodeId(diagramType: string | null | undefined): string {
  const type = (diagramType || '').trim()
  return CENTER_TOPIC_NODE[type] || 'topic'
}

/**
 * Prompt sent when a teacher picks a choice.
 * Double bubble names both objects. A tree map locks the subject and carries the criterion beside it.
 */
export function topicGenerateRequest(
  option: TrainingTopicOption,
  diagramType: string | null | undefined
): { topic: string; instructions: string } {
  const type = (diagramType || '').trim()
  const left = (option.item_a || '').trim()
  const right = (option.item_b || '').trim()
  if (type === 'double_bubble_map' && left && right) {
    return { topic: `对比${left}和${right}`, instructions: '' }
  }
  if (type === 'tree_map' && left && right) {
    return { topic: right, instructions: `按照${left}分类` }
  }
  if (diagramTopicSlots(type).length > 1 && left && right) {
    return { topic: `${left} ${right}`.trim(), instructions: '' }
  }
  return { topic: (option.prompt || option.label || '').trim(), instructions: '' }
}

export function topicOptionDraft(index: number, dual: boolean): TrainingTopicOption {
  const id = `opt-${Date.now().toString(36)}-${index}`
  if (dual) {
    return { id, label: '', item_a: '', item_b: '' }
  }
  return { id, label: '', prompt: '' }
}

export function topicOptionLabel(option: TrainingTopicOption, dual: boolean): string {
  if (dual) {
    const left = (option.item_a || '').trim()
    const right = (option.item_b || '').trim()
    if (left && right) return `${left} vs ${right}`
    return left || right
  }
  return (option.prompt || option.label || '').trim()
}

function resolveTopicSlots(dualOrSlots: boolean | readonly string[]): string[] {
  if (typeof dualOrSlots === 'boolean') {
    return dualOrSlots ? ['itemA', 'itemB'] : ['topic']
  }
  return dualOrSlots.length ? [...dualOrSlots] : ['topic']
}

function pairedTopicLabel(slots: readonly string[], left: string, right: string): string {
  if (slots[0] === 'itemA' && slots[1] === 'itemB') return `${left} vs ${right}`
  return `${left} · ${right}`
}

export function normalizeTopicOptions(
  options: TrainingTopicOption[],
  dualOrSlots: boolean | readonly string[]
): TrainingTopicOption[] {
  const slots = resolveTopicSlots(dualOrSlots)
  const paired = slots.length > 1
  const next: TrainingTopicOption[] = []
  for (const option of options) {
    const left = (option.item_a || '').trim()
    const right = (option.item_b || '').trim()
    if (paired && (!left || !right)) continue
    const label = paired ? pairedTopicLabel(slots, left, right) : topicOptionLabel(option, false)
    if (!label) continue
    const key = paired ? `${left}\0${right}` : label
    const row: TrainingTopicOption = {
      id: option.id || `opt-${next.length}`,
      label,
      item_a: paired ? left : null,
      item_b: paired ? right : null,
      prompt: paired ? null : label,
    }
    if (option.spec && typeof option.spec === 'object' && option.spec_key === key) {
      row.spec = option.spec
      row.spec_key = key
    }
    if (option.anim) row.anim = option.anim
    next.push(row)
    if (next.length >= TRAINING_TOPIC_OPTION_MAX) break
  }
  return next
}

export function draftsFromStep(step: TrainingCourseStep): TrainingTopicOption[] {
  const dual = stepUsesDualTopics(step)
  const rows = (step.topic_options || []).map((option, index) => {
    if (dual) {
      return {
        id: option.id || `opt-${index}`,
        label: option.label || '',
        item_a: option.item_a || '',
        item_b: option.item_b || '',
        spec: option.spec,
        spec_key: option.spec_key,
        anim: option.anim,
      }
    }
    return {
      id: option.id || `opt-${index}`,
      label: option.label || '',
      prompt: option.prompt || option.label || '',
      spec: option.spec,
      spec_key: option.spec_key,
      anim: option.anim,
    }
  })
  return rows.length ? rows : [topicOptionDraft(0, dual)]
}

/**
 * Topic card actions: add or remove a set, preload it with auto-complete,
 * and show that finished diagram when the set is chosen.
 */
import { nextTick } from 'vue'

import { notify } from '@/composables/core/notifications'
import {
  builderDiagramSession,
  bumpBuilderDiagramSpecEpoch,
  isBoundToStep,
} from '@/composables/training/builderDiagramBridge'
import { syncTopicsCard } from '@/composables/training/trainingBuilderSteps'
import {
  isTrainingDiagramSpec,
  pinIncomingDiagramSpec,
  readStepDiagramSpec,
  releaseIncomingDiagramSpec,
} from '@/composables/training/trainingCanvasSpec'
import {
  diagramTopicSlots,
  normalizeTopicOptions,
  topicGenerateRequest,
  topicOptionDraft,
} from '@/composables/training/trainingTopicOptions'
import { canvasRunModel } from '@/config/canvasLlmMenu'
import { diagramGenerationLanguages } from '@/diagramBilingual/generationRequest'
import { useAuthStore } from '@/stores/auth'
import { useLLMResultsStore } from '@/stores/llmResults'
import type { TrainingCourseStep, TrainingTopicOption } from '@/types/training'
import { authFetch } from '@/utils/api'
import {
  type GenerateGraphCompletePayload,
  consumeGenerateGraphStream,
} from '@/utils/generateGraphStream'
import { withOrgGenerationCacheBypass } from '@/utils/orgGenerationCache'
import { cloneShowcaseDiagramSpec } from '@/utils/showcaseDiagramThumbnail'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

export function topicHasPreload(option: TrainingTopicOption): boolean {
  return isTrainingDiagramSpec(option.spec)
}

function topicSpecKey(option: TrainingTopicOption, diagramType: string | null | undefined): string {
  const slots = diagramTopicSlots(diagramType)
  const left = (option.item_a || '').trim()
  const right = (option.item_b || '').trim()
  if (slots.length > 1) return `${left}\0${right}`
  return (option.prompt || option.label || '').trim()
}

function readLiveDiagramSpec(step: TrainingCourseStep): Record<string, unknown> | null {
  const session = builderDiagramSession.value
  if (session && isBoundToStep(step)) {
    const live = session.getSpecForSave()
    if (isTrainingDiagramSpec(live)) return cloneShowcaseDiagramSpec(live)
  }
  const stored = readStepDiagramSpec(step)
  return stored ? cloneShowcaseDiagramSpec(stored) : null
}

/** Keep the diagram on screen with this set, including a picture the teacher just edited. */
export function saveTopicDiagram(step: TrainingCourseStep, option: TrainingTopicOption): boolean {
  const live = readLiveDiagramSpec(step)
  if (!live) return false
  assignTrainingStepField(step, 'diagram_spec', live)
  option.spec = cloneShowcaseDiagramSpec(live)
  option.spec_key = topicSpecKey(option, step.diagram_type)
  return true
}

export function showPreloadedTopic(step: TrainingCourseStep, spec: Record<string, unknown>): void {
  const snapshot = cloneShowcaseDiagramSpec(spec)
  pinIncomingDiagramSpec(step, snapshot)
  assignTrainingStepField(step, 'diagram_spec', snapshot)
  bumpBuilderDiagramSpecEpoch()
  void nextTick(() => releaseIncomingDiagramSpec(step))
}

export function removeTopicOption(step: TrainingCourseStep, id: string): void {
  assignTrainingStepField(
    step,
    'topic_options',
    (step.topic_options || []).filter((row) => row.id !== id)
  )
  syncTopicsCard(step)
}

export function appendTopicOption(
  step: TrainingCourseStep,
  input: { left: string; right: string; prompt: string }
): boolean {
  const slots = diagramTopicSlots(step.diagram_type)
  const paired = slots.length > 1
  const draft = topicOptionDraft((step.topic_options || []).length, paired)
  if (paired) {
    draft.item_a = input.left
    draft.item_b = input.right
  } else {
    draft.prompt = input.prompt
  }
  const before = (step.topic_options || []).length
  const next = normalizeTopicOptions([...(step.topic_options || []), draft], slots)
  if (next.length === before) return false
  assignTrainingStepField(step, 'topic_options', next)
  syncTopicsCard(step)
  return true
}

function canvasModel(): string {
  const auth = useAuthStore()
  const custom = auth.user?.personalLlmEnabled === true || auth.user?.customLlmEnabled === true
  return canvasRunModel(useLLMResultsStore().canvasModelChoice, custom)
}

async function readGeneratedSpec(response: Response): Promise<Record<string, unknown> | null> {
  let payload: GenerateGraphCompletePayload | undefined
  const { usedStream } = await consumeGenerateGraphStream(response, {
    onComplete: (next) => {
      payload = next
    },
  })
  if (!usedStream) {
    payload = (await response.json()) as GenerateGraphCompletePayload
  }
  const spec = payload?.spec
  if (!payload?.success || !isTrainingDiagramSpec(spec)) return null
  if (spec.success === false && typeof spec.error === 'string') return null
  return spec
}

/** Auto-complete this set and keep the picture on the option. */
export async function preloadTopicDiagram(
  step: TrainingCourseStep,
  option: TrainingTopicOption
): Promise<boolean> {
  const raw = (step.diagram_type || '').trim()
  const diagramType = raw === 'mind_map' ? 'mindmap' : raw
  const generated = topicGenerateRequest(option, diagramType)
  if (!diagramType || !generated.topic) return false
  const languages = diagramGenerationLanguages()
  const body: Record<string, unknown> = {
    prompt: generated.topic,
    diagram_type: diagramType,
    language: languages.language,
    request_type: 'autocomplete',
    locked_topic: generated.topic,
    llm: canvasModel(),
  }
  if (languages.secondaryLanguage) body.secondary_language = languages.secondaryLanguage
  if (generated.instructions) body.generation_instructions = generated.instructions
  try {
    const response = await authFetch('/api/generate_graph/stream', {
      method: 'POST',
      body: JSON.stringify(withOrgGenerationCacheBypass(body)),
    })
    if (!response.ok) {
      notify.warningKey('diagramTemplate.generationFailed')
      return false
    }
    const spec = await readGeneratedSpec(response)
    if (!spec) {
      notify.warningKey('diagramTemplate.generationFailed')
      return false
    }
    option.spec = spec
    option.spec_key = topicSpecKey(option, diagramType)
    return true
  } catch {
    notify.warningKey('diagramTemplate.generationFailed')
    return false
  }
}

/**
 * Slide-tab module, diagram, and modal choices.
 * Canvas is the MindGraph editor, so the picker treats it as MindGraph.
 */
import { type MaybeRefOrGetter, computed, toValue } from 'vue'

import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import { useLanguage } from '@/composables/core/useLanguage'
import { applyModalKey, applyPageKey } from '@/composables/training/trainingBuilderSteps'
import {
  type TrainingPageKey,
  trainingModuleKey,
  visibleTrainingModules,
} from '@/config/trainingPages'
import { trainingModalsForPage } from '@/config/trainingUiTargets'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import type { TrainingCourseStep } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const BUILDER_DIAGRAM_TYPES = VALID_DIAGRAM_TYPES.filter((type) => type !== 'mind_map')

export function useBuilderSlideModule(stepSource: MaybeRefOrGetter<TrainingCourseStep>) {
  const { t } = useLanguage()
  const flags = useFeatureFlagsStore()
  const step = computed(() => toValue(stepSource))

  const isCanvas = computed(() => step.value.page_key === 'canvas' || step.value.type === 'canvas')
  const selectedModule = computed(() => trainingModuleKey(step.value.page_key) || '')
  const moduleValue = computed(() => {
    if (selectedModule.value) return selectedModule.value
    if (step.value.type === 'slide' || step.value.type === 'video') return ''
    return 'mindgraph'
  })
  const showDiagrams = computed(() => moduleValue.value === 'mindgraph')

  const enabledModules = computed(() => {
    const open = new Set<string>()
    if (flags.getFeatureLibrary()) open.add('library')
    if (flags.getFeatureShowcase()) open.add('showcase')
    if (flags.flags?.feature_thinking_coins) open.add('thinking-coins')
    return open
  })

  const moduleOptions = computed(() =>
    visibleTrainingModules(enabledModules.value, step.value.page_key).map((page) => ({
      value: page.key,
      label: String(t(page.labelKey)),
    }))
  )

  const modalOptions = computed(() => {
    const pageKey = selectedModule.value || step.value.page_key || 'mindgraph'
    return [
      { value: '', label: String(t('training.builder.modalNone')) },
      ...trainingModalsForPage(pageKey).map((modal) => ({
        value: modal.key,
        label: String(t(modal.labelKey)),
      })),
    ]
  })

  const diagramValue = computed(() => {
    if (!isCanvas.value || !step.value.diagram_type) return ''
    return step.value.diagram_type === 'mind_map' ? 'mindmap' : step.value.diagram_type
  })

  const diagramOptions = computed(() => [
    { value: '', label: String(t('training.builder.diagramNone')) },
    ...BUILDER_DIAGRAM_TYPES.map((type) => ({
      value: type,
      label: String(t(`sidebar.diagramType.${type}`)),
    })),
  ])

  function moduleChange(value: string): TrainingPageKey | null {
    const next = value as TrainingPageKey
    if (trainingModuleKey(step.value.page_key) === next) return null
    return next
  }

  function applyModal(value: string): void {
    const current = step.value
    if (
      value === 'online-collab' &&
      moduleValue.value === 'mindgraph' &&
      current.page_key !== 'canvas' &&
      current.type !== 'canvas'
    ) {
      applyPageKey(current, 'canvas')
    }
    applyModalKey(current, value || null)
  }

  function applyDiagram(value: string): void {
    const current = step.value
    if (!value) {
      applyPageKey(current, 'mindgraph')
      return
    }
    applyPageKey(current, 'canvas')
    assignTrainingStepField(current, 'diagram_type', value === 'mind_map' ? 'mindmap' : value)
  }

  return {
    isCanvas,
    showDiagrams,
    moduleValue,
    moduleOptions,
    modalOptions,
    diagramValue,
    diagramOptions,
    moduleChange,
    applyModal,
    applyDiagram,
  }
}

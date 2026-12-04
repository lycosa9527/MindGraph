/**
 * Slide-tab module, diagram, and modal choices.
 * Canvas is the MindGraph editor, so the picker treats it as MindGraph.
 */
import { type MaybeRefOrGetter, computed, toValue } from 'vue'

import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  applyBlankSlide,
  applyModalKey,
  applyPageKey,
  placeTrainingDiagram,
} from '@/composables/training/trainingBuilderSteps'
import { applySlideLayout } from '@/composables/training/trainingSlideLayout'
import {
  type TrainingPageKey,
  trainingModuleKey,
  visibleTrainingModules,
} from '@/config/trainingPages'
import { layoutShowsDiagram } from '@/config/trainingSlideLayouts'
import { trainingModalsForPage } from '@/config/trainingUiTargets'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import type { TrainingCourseStep } from '@/types/training'

const BUILDER_DIAGRAM_TYPES = VALID_DIAGRAM_TYPES.filter((type) => type !== 'mind_map')

export function useBuilderSlideModule(stepSource: MaybeRefOrGetter<TrainingCourseStep>) {
  const { t } = useLanguage()
  const flags = useFeatureFlagsStore()
  const step = computed(() => toValue(stepSource))

  const isCanvas = computed(() => step.value.page_key === 'canvas' || step.value.type === 'canvas')
  const selectedModule = computed(() => trainingModuleKey(step.value.page_key) || '')
  const moduleValue = computed(() => {
    const key = step.value.page_key
    if (step.value.type === 'slide' || step.value.type === 'video') {
      return trainingModuleKey(key) || ''
    }
    if (!key || key === 'canvas') return 'blank'
    return trainingModuleKey(key) || 'blank'
  })
  const showDiagrams = computed(
    () => moduleValue.value === 'blank' || moduleValue.value === 'mindgraph'
  )

  const enabledModules = computed(() => {
    const open = new Set<string>()
    if (flags.getFeatureLibrary()) open.add('library')
    if (flags.getFeatureShowcase()) open.add('showcase')
    if (flags.flags?.feature_thinking_coins) open.add('thinking-coins')
    return open
  })

  const moduleOptions = computed(() => [
    { value: 'blank', label: String(t('training.builder.moduleBlank')) },
    ...visibleTrainingModules(enabledModules.value, step.value.page_key).map((page) => ({
      value: page.key,
      label: String(t(page.labelKey)),
    })),
  ])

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

  function moduleChange(value: string): TrainingPageKey | 'blank' | null {
    const key = step.value.page_key
    if (value === 'blank') {
      if (!key || key === 'canvas') return null
      return 'blank'
    }
    if (key === value) return null
    return value as TrainingPageKey
  }

  function applyModal(value: string): void {
    const current = step.value
    const opensCanvas = moduleValue.value === 'mindgraph' || moduleValue.value === 'blank'
    if (
      value === 'online-collab' &&
      opensCanvas &&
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
      if (current.page_key === 'canvas' || current.type === 'canvas') applyBlankSlide(current)
      return
    }
    if (!layoutShowsDiagram(current.layout)) applySlideLayout(current, 'title')
    placeTrainingDiagram(current, value)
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

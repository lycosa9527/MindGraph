import { watch } from 'vue'

import { resolvePaintDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useTrainingStore } from '@/stores/training'
import type { TrainingTopicOption } from '@/types/training'
import { postTrainingActivity } from '@/utils/trainingApi'

import { applyTrainingTopicToDiagram } from './trainingTopicApply'
import { topicGenerateRequest } from './trainingTopicOptions'

export function useTrainingCanvasGenerate(
  handleAIGenerate: (options?: {
    topicOverride?: string
    generationInstructions?: string
  }) => Promise<void> | void
): void {
  const training = useTrainingStore()
  let chipInFlight = false

  watch(
    () => training.pendingJump,
    (option) => {
      if (!option) return
      applyTrainingTopicToDiagram(
        resolvePaintDiagramSession(),
        option,
        training.snapshot.diagram_type
      )
      training.setPendingJump(null)
    }
  )

  watch(
    () => training.pendingChip,
    (option) => {
      if (!option || chipInFlight) return
      void runChipGenerate(option)
    }
  )

  async function runChipGenerate(option: TrainingTopicOption): Promise<void> {
    chipInFlight = true
    applyTrainingTopicToDiagram(
      resolvePaintDiagramSession(),
      option,
      training.snapshot.diagram_type
    )
    const generated = topicGenerateRequest(option, training.snapshot.diagram_type)
    training.setPendingChip(null)
    const activity = {
      diagram_type: training.snapshot.diagram_type,
      page_key: 'canvas',
      option_id: option.id,
      option_label: option.label,
    }
    try {
      await postTrainingActivity({ ...activity, generate_state: 'generating' })
      await Promise.resolve(
        handleAIGenerate({
          topicOverride: generated.topic || undefined,
          generationInstructions: generated.instructions || undefined,
        })
      )
    } finally {
      await postTrainingActivity({ ...activity, generate_state: 'done' })
      chipInFlight = false
    }
  }
}

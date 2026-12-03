/**
 * Runs filmstrip slide commands (new, cut / copy / paste, duplicate, delete, hide, move)
 * against the builder session. Copied slides stay with the course they came from.
 */
import { computed, shallowRef } from 'vue'

import type { SlideCommand } from '@/composables/training/useFilmstripSlides'
import type { TrainingBuilderSessionApi } from '@/composables/training/useTrainingBuilderSession'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const clipboard = shallowRef<{ courseId: string; steps: TrainingCourseStep[] } | null>(null)

export function useTrainingSlideCommands(
  session: Pick<
    TrainingBuilderSessionApi,
    'addSlide' | 'copySteps' | 'insertStepCopies' | 'removeSteps' | 'moveStep'
  >
) {
  const builder = useTrainingBuilderStore()
  const canPaste = computed(() => clipboard.value?.courseId === builder.courseId)

  function toggleHidden(indices: number[]): void {
    const rows = indices.flatMap((index) => (builder.steps[index] ? [builder.steps[index]] : []))
    const hide = rows.some((step) => !step.hidden)
    for (const step of rows) assignTrainingStepField(step, 'hidden', hide)
  }

  async function runSlideCommand(command: SlideCommand): Promise<void> {
    const { kind, indices } = command
    const last = Math.max(...indices)
    if (kind === 'new') await session.addSlide()
    else if (kind === 'copy' || kind === 'cut') {
      clipboard.value = { courseId: builder.courseId, steps: session.copySteps(indices) }
      if (kind === 'cut') await session.removeSteps(indices)
    } else if (kind === 'paste') {
      if (canPaste.value && clipboard.value) {
        await session.insertStepCopies(clipboard.value.steps, builder.selected + 1)
      }
    } else if (kind === 'duplicate') {
      await session.insertStepCopies(session.copySteps(indices), last + 1)
    } else if (kind === 'delete') await session.removeSteps(indices)
    else if (kind === 'hide') toggleHidden(indices)
    else if (kind === 'up' && indices.length === 1 && last > 0)
      await session.moveStep(last, last - 1)
    else if (kind === 'down' && indices.length === 1 && last < builder.steps.length - 1) {
      await session.moveStep(last, last + 1)
    }
  }

  return { canPaste, runSlideCommand }
}

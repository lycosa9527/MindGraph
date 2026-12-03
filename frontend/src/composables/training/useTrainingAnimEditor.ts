/**
 * Animation pane state for the course builder. Slide objects and diagram nodes share
 * one play order. A node picked on the canvas becomes the pane's selected row, and a
 * node row picked in the pane selects that node on the canvas.
 */
import { computed, nextTick, ref, shallowRef, watch } from 'vue'

import {
  builderDiagramNodes,
  builderDiagramSession,
  isBoundToStep,
} from '@/composables/training/builderDiagramBridge'
import { playGlassesReveal } from '@/composables/training/glassesSlideReveal'
import type { TrainingDiagramReveal } from '@/config/trainingDiagramReveal'
import {
  moveAnimOrder,
  nodeAnimKey,
  nodeIdOfAnimKey,
  pruneNodeAnims,
  shiftAnimOrder,
  writeStepAnim,
} from '@/config/trainingElementAnims'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep, TrainingOverlayAnim } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

export function useTrainingAnimEditor() {
  const builder = useTrainingBuilderStore()
  const animPreview = ref(0)
  const animPane = shallowRef(false)
  const selectedMarkId = ref<string | null>(null)

  const animNodes = computed(() => {
    const step = builder.current
    if (!step || !isBoundToStep(step)) return []
    if (step.type !== 'canvas' && step.page_key !== 'canvas') return []
    const live = new Set((builderDiagramSession.value?.data?.nodes ?? []).map((node) => node.id))
    return builderDiagramNodes.value.filter((node) => live.has(node.id))
  })

  /** Drops entrances for deleted nodes, judged by the diagram this slide is bound to. */
  function pruneStale(step: TrainingCourseStep): void {
    if (!isBoundToStep(step)) return
    const ids = (builderDiagramSession.value?.data?.nodes ?? []).map((node) => node.id)
    if (ids.length) pruneNodeAnims(step, ids)
  }

  watch(
    () => (animPane.value ? (builderDiagramSession.value?.selectedNodes ?? []).join('\n') : ''),
    (picked) => {
      const ids = picked ? picked.split('\n') : []
      const only = ids.length === 1 ? ids[0] : ''
      if (!only || !animNodes.value.some((node) => node.id === only)) return
      selectedMarkId.value = nodeAnimKey(only)
    }
  )

  watch(selectedMarkId, (id) => {
    const nodeId = id ? nodeIdOfAnimKey(id) : null
    const session = builderDiagramSession.value
    if (!animPane.value || !nodeId || !session) return
    const current = session.selectedNodes ?? []
    if (current.length === 1 && current[0] === nodeId) return
    session.selectNodes([nodeId])
  })

  function onAnim(value: { id: string; anim: TrainingOverlayAnim | null }): void {
    const step = builder.current
    if (!step || !writeStepAnim(step, value.id, value.anim)) return
    pruneStale(step)
    if (value.anim && nodeIdOfAnimKey(value.id) && step.glasses_reveal) {
      assignTrainingStepField(step, 'glasses_reveal', '')
    }
    builder.wake()
  }

  function onAnimOrder(delta: number): void {
    const step = builder.current
    if (!step || !selectedMarkId.value) return
    pruneStale(step)
    shiftAnimOrder(step, selectedMarkId.value, delta)
    builder.wake()
  }

  function onAnimPlace(value: { id: string; index: number }): void {
    const step = builder.current
    if (!step) return
    pruneStale(step)
    moveAnimOrder(step, value.id, value.index)
    builder.wake()
  }

  function onReveal(value: { reveal: TrainingDiagramReveal; pace: number }): void {
    const step = builder.current
    if (!step) return
    assignTrainingStepField(step, 'glasses_reveal', value.reveal)
    assignTrainingStepField(step, 'glasses_pace', value.pace)
    if (value.reveal && step.node_anims?.length) step.node_anims = []
    builder.wake()
  }

  async function onAnimPreview(): Promise<void> {
    animPreview.value += 1
    const step = builder.current
    const reveal = step?.glasses_reveal || ''
    if (!reveal) return
    await nextTick()
    const stage = document.querySelector('.builder-stage')
    if (stage instanceof HTMLElement) {
      void playGlassesReveal(stage, reveal, step?.glasses_pace ?? undefined)
    }
  }

  return {
    animPreview,
    animPane,
    selectedMarkId,
    animNodes,
    onAnim,
    onAnimOrder,
    onAnimPlace,
    onReveal,
    onAnimPreview,
  }
}

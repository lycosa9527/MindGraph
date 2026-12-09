/**
 * Animation pane state for the course builder. The column stays empty until a
 * right-click adds a tab, button, node, or bottom control, or a click selects a
 * slide object. Slide objects, nodes, and canvas controls share one play order.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import {
  builderDiagramNodes,
  builderDiagramSession,
  isBoundToStep,
} from '@/composables/training/builderDiagramBridge'
import {
  diagramBoxPick,
  diagramBoxPicking,
  diagramBoxSelected,
} from '@/composables/training/diagramBoxPick'
import {
  galleryAnimPicking,
  galleryAnimSelected,
  galleryCardPick,
  galleryCardPickSeq,
} from '@/composables/training/galleryCardPick'
import { playGlassesReveal } from '@/composables/training/glassesSlideReveal'
import type { TrainingDiagramReveal } from '@/config/trainingDiagramReveal'
import {
  TRAINING_ANIM_DURATION_DEFAULT,
  VOICE_ANIM_ID,
  WHOLE_DIAGRAM_ANIM_ID,
  isChromeAnimId,
  isInteractAnimId,
  moveAnimOrder,
  nextAnimOrder,
  nodeAnimKey,
  nodeIdOfAnimKey,
  pruneNodeAnims,
  readStepAnim,
  shiftAnimOrder,
  writeStepAnim,
} from '@/config/trainingElementAnims'
import {
  galleryCardAnimNodes,
  galleryCardNodeId,
  galleryCardType,
} from '@/config/trainingGalleryCards'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep, TrainingOverlayAnim } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

export function useTrainingAnimEditor() {
  const builder = useTrainingBuilderStore()
  const animPreview = ref(0)
  const animPane = shallowRef(false)
  /** Opening the animation tab keeps the object the user already clicked. */
  const animPanePreserve = shallowRef(false)
  const selectedMarkId = ref<string | null>(null)
  let acceptNodePick = false

  const animNodes = computed(() => {
    const step = builder.current
    if (!step) return []
    if (step.page_key === 'mindgraph') return galleryCardAnimNodes()
    if (!isBoundToStep(step)) return []
    if (step.type !== 'canvas' && step.page_key !== 'canvas') return []
    const live = new Set((builderDiagramSession.value?.data?.nodes ?? []).map((node) => node.id))
    return builderDiagramNodes.value.filter((node) => live.has(node.id))
  })

  watch(
    () => [animPane.value, builder.current?.page_key] as const,
    ([open, page]) => {
      galleryAnimPicking.value = Boolean(open && page === 'mindgraph')
      if (!galleryAnimPicking.value) {
        galleryCardPick.value = ''
        galleryAnimSelected.value = ''
      }
    },
    { immediate: true }
  )

  watch(galleryCardPickSeq, () => {
    const type = galleryCardPick.value
    const step = builder.current
    if (!type || !step || step.page_key !== 'mindgraph') return
    animPane.value = true
    void nextTick(() => {
      if (galleryCardPick.value !== type || !animPane.value) return
      selectedMarkId.value = nodeAnimKey(galleryCardNodeId(type))
    })
  })

  watch(
    () => {
      const step = builder.current
      const canvas = Boolean(step && (step.type === 'canvas' || step.page_key === 'canvas'))
      return Boolean(animPane.value && canvas)
    },
    (picking) => {
      diagramBoxPicking.value = picking
      if (!picking) diagramBoxSelected.value = false
    },
    { immediate: true }
  )

  watch(diagramBoxPick, (tick) => {
    if (!diagramBoxPicking.value || !tick) return
    selectedMarkId.value = WHOLE_DIAGRAM_ANIM_ID
  })

  /** Drops entrances for deleted nodes, judged by the diagram this slide is bound to. */
  function pruneStale(step: TrainingCourseStep): void {
    if (!isBoundToStep(step)) return
    const ids = (builderDiagramSession.value?.data?.nodes ?? []).map((node) => node.id)
    if (ids.length) pruneNodeAnims(step, ids)
  }

  watch(animPane, (open, wasOpen) => {
    if (!open) {
      acceptNodePick = false
      return
    }
    if (wasOpen) return
    acceptNodePick = false
    const preserve = animPanePreserve.value
    animPanePreserve.value = false
    if (!preserve) {
      selectedMarkId.value = null
      const step = builder.current
      const session = builderDiagramSession.value
      if (step && session && isBoundToStep(step)) session.clearSelection()
    }
    void nextTick(() => {
      if (animPane.value) acceptNodePick = true
    })
  })

  watch(
    () => {
      const step = builder.current
      return step ? `${step.id || ''}:${step.position}` : ''
    },
    (key, previous) => {
      if (!previous || key === previous) return
      selectedMarkId.value = null
    }
  )

  watch(
    () => (animPane.value ? (builderDiagramSession.value?.selectedNodes ?? []).join('\n') : ''),
    (picked) => {
      if (!animPane.value || !acceptNodePick || !picked) return
      const ids = picked.split('\n')
      const only = ids.length === 1 ? ids[0] : ''
      if (!only || !animNodes.value.some((node) => node.id === only)) return
      selectedMarkId.value = nodeAnimKey(only)
    }
  )

  watch(selectedMarkId, (id) => {
    diagramBoxSelected.value = id === WHOLE_DIAGRAM_ANIM_ID
    const nodeId = id ? nodeIdOfAnimKey(id) : null
    const card = nodeId ? galleryCardType(nodeId) : null
    galleryAnimSelected.value = card || ''
    if (card) return
    const session = builderDiagramSession.value
    if (id === WHOLE_DIAGRAM_ANIM_ID || id === VOICE_ANIM_ID) {
      if (session && ((session.selectedNodes ?? []).length > 0 || session.selectedConnectionId)) {
        session.clearSelection()
      }
      return
    }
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

  function onAnimAdvance(value: 'auto' | 'click'): void {
    const step = builder.current
    if (!step || step.anim_advance === value) return
    assignTrainingStepField(step, 'anim_advance', value)
    builder.wake()
  }

  function onReveal(value: { reveal: TrainingDiagramReveal; pace: number }): void {
    const step = builder.current
    if (!step) return
    assignTrainingStepField(step, 'glasses_reveal', value.reveal)
    assignTrainingStepField(step, 'glasses_pace', value.pace)
    if (value.reveal && step.node_anims?.length) {
      step.node_anims = step.node_anims.filter(
        (row) => isChromeAnimId(row.node) || isInteractAnimId(row.node)
      )
    }
    builder.wake()
  }

  function addAnimTarget(target: { id: string; label: string }): void {
    const step = builder.current
    if (!step || !target.id) return
    const existing = readStepAnim(step, target.id)
    if (!existing) {
      writeStepAnim(
        step,
        target.id,
        { effect: 'zoom', duration: TRAINING_ANIM_DURATION_DEFAULT, order: nextAnimOrder(step) },
        target.label
      )
    } else if (target.label && isChromeAnimId(target.id)) {
      writeStepAnim(step, target.id, existing, target.label)
    }
    animPanePreserve.value = true
    animPane.value = true
    selectedMarkId.value = target.id
    builder.wake()
  }

  const animTargetOwner = `training-anim-target:${Math.random().toString(36).slice(2, 8)}`

  onMounted(() => {
    eventBus.onWithOwner('training:anim_target_requested', addAnimTarget, animTargetOwner)
  })

  onUnmounted(() => {
    eventBus.removeAllListenersForOwner(animTargetOwner)
  })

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
    animPanePreserve,
    selectedMarkId,
    animNodes,
    onAnim,
    onAnimOrder,
    onAnimPlace,
    onAnimAdvance,
    onReveal,
    onAnimPreview,
  }
}

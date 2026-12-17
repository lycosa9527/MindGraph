import { onUnmounted, watch } from 'vue'

import {
  builderDiagramNodes,
  builderDiagramSession,
  builderDiagramSpecEpoch,
  isBoundToStep,
} from '@/composables/training/builderDiagramBridge'
import {
  isPersistedTrainingThumb,
  persistTrainingStageThumb,
} from '@/composables/training/persistTrainingThumb'
import {
  canCommitBuilderThumb,
  isTrainingMediaStep,
  shouldRecaptureThumb,
} from '@/composables/training/trainingBuilderHibernate'
import { flushPublishedBuilderSpec } from '@/composables/training/trainingCanvasSpec'
import {
  captureTrainingStage,
  trainingStageHost,
  trainingStageReady,
  trainingStepThumbKey,
} from '@/composables/training/trainingStageThumb'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'

const CAPTURE_DELAY_MS = 400
const READY_WAIT_MS = 350
const READY_TRIES = 10
const CAPTURE_TRIES = 2

export function useTrainingBuilderThumbs(): {
  rememberIfNeeded: () => Promise<void>
  persistAllPending: () => Promise<void>
} {
  const builder = useTrainingBuilderStore()
  let timer = 0
  let generation = 0

  function sleep(ms: number): Promise<void> {
    return new Promise((resolve) => {
      window.setTimeout(resolve, ms)
    })
  }

  function liveNodeFingerprint(): string {
    const nodes = builderDiagramSession.value?.data?.nodes
    if (Array.isArray(nodes) && nodes.length) {
      return nodes
        .map((node) => {
          const x = Math.round(node.position?.x || 0)
          const y = Math.round(node.position?.y || 0)
          return `${node.id}:${node.text}:${x}:${y}`
        })
        .join('|')
    }
    return builderDiagramNodes.value.map((node) => `${node.id}:${node.text}`).join('|')
  }

  function slidePainted(step: TrainingCourseStep, host: HTMLElement): boolean {
    const drawsDiagram = step.page_key === 'canvas' || step.type === 'canvas'
    if (!drawsDiagram) return trainingStageReady(host)
    return host.querySelectorAll('.vue-flow__node').length > 0
  }

  async function takeThumb(
    index: number,
    step: TrainingCourseStep,
    captureKey: string,
    token: number
  ): Promise<void> {
    let shots = 0
    for (let attempt = 0; attempt < READY_TRIES && shots < CAPTURE_TRIES; attempt += 1) {
      if (token !== generation || !builder.awake) return
      const host = trainingStageHost()
      if (!acceptLiveCapture(index, step) || !host || !slidePainted(step, host)) {
        await sleep(READY_WAIT_MS)
        continue
      }
      shots += 1
      const url = await captureTrainingStage()
      if (token !== generation || !url || !acceptLiveCapture(index, step)) {
        await sleep(READY_WAIT_MS)
        continue
      }
      builder.writeThumb(index, url, captureKey)
      await persistThumbAt(index, url, captureKey)
      return
    }
  }

  function acceptLiveCapture(index: number, step: TrainingCourseStep | null): boolean {
    return canCommitBuilderThumb(
      builder.selected,
      index,
      step,
      Boolean(step && builder.steps[index] === step && isBoundToStep(step))
    )
  }

  async function persistThumbAt(
    index: number,
    url: string,
    pageKey: string,
    ignoreError = true
  ): Promise<void> {
    const step = builder.steps[index]
    if (!builder.courseId || !step || isTrainingMediaStep(step)) return
    if (isPersistedTrainingThumb(url)) {
      if (!step.thumb_url) step.thumb_url = url
      return
    }
    try {
      const uploaded = await persistTrainingStageThumb(builder.courseId, url, index)
      if (builder.steps[index] !== step) return
      step.thumb_id = uploaded.id
      step.thumb_url = uploaded.url
      builder.writeThumb(index, uploaded.url, pageKey)
    } catch (error) {
      if (ignoreError) return
      throw error
    }
  }

  async function rememberCurrentThumb(): Promise<void> {
    window.clearTimeout(timer)
    const index = builder.selected
    const step = builder.current
    const captureKey = trainingStepThumbKey(step)
    const token = (generation += 1)
    if (!step) return
    await takeThumb(index, step, captureKey, token)
  }

  /** The slide show draws the stage mid-animation, so a picture taken then is half built. */
  async function rememberIfNeeded(): Promise<void> {
    if (
      !builder.previewing &&
      shouldRecaptureThumb(
        builder.thumbs[builder.selected],
        builder.thumbKeys[builder.selected],
        builder.current,
        builder.awake
      )
    ) {
      await rememberCurrentThumb()
      return
    }
    const url = builder.thumbs[builder.selected]
    if (url) {
      await persistThumbAt(
        builder.selected,
        url,
        builder.thumbKeys[builder.selected] || trainingStepThumbKey(builder.current)
      )
    }
  }

  async function persistAllPending(): Promise<void> {
    flushPublishedBuilderSpec()
    for (let index = 0; index < builder.steps.length; index += 1) {
      const url = builder.thumbs[index]
      if (!url) continue
      await persistThumbAt(
        index,
        url,
        builder.thumbKeys[index] || trainingStepThumbKey(builder.steps[index])
      )
    }
  }

  function scheduleThumb(): void {
    window.clearTimeout(timer)
    if (!builder.awake || builder.previewing) return
    const index = builder.selected
    const step = builder.current
    const captureKey = trainingStepThumbKey(step)
    const token = (generation += 1)
    timer = window.setTimeout(() => {
      if (!step || builder.previewing) return
      void takeThumb(index, step, captureKey, token)
    }, CAPTURE_DELAY_MS)
  }

  watch(
    () =>
      [
        builder.selected,
        trainingStepThumbKey(builder.current),
        liveNodeFingerprint(),
        builderDiagramSpecEpoch.value,
      ] as const,
    scheduleThumb
  )

  onUnmounted(() => {
    window.clearTimeout(timer)
    generation += 1
  })

  return {
    rememberIfNeeded,
    persistAllPending,
  }
}

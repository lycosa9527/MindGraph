/**
 * Undo / redo for course-builder edits (slides, objects, layout, notes, voiceover…).
 *
 * The diagram on a slide keeps its own history; when the last click landed inside the
 * diagram, Ctrl+Z goes to that history instead. Slide snapshots never copy
 * `diagram_spec`: they hold the spec objects by reference so a deleted canvas slide
 * still comes back whole.
 */
import { type ComputedRef, computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

import {
  builderDiagramSession,
  clearBuilderDiagramBinding,
  isBoundToStep,
  syncBoundBuilderStep,
} from '@/composables/training/builderDiagramBridge'
import { adoptTrainingStepUid, trainingStepUid } from '@/composables/training/trainingBuilderSteps'
import { flushPublishedBuilderSpec } from '@/composables/training/trainingCanvasSpec'
import { isTypingTarget } from '@/composables/training/trainingMarkKeys'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'

const LIMIT = 60
const SETTLE_MS = 350
const DIAGRAM_SCOPE = '.canvas-preview'
const NOT_IN_BODY = new Set(['diagram_spec'])
const NOT_AN_EDIT = new Set([...NOT_IN_BODY, 'id', 'position', 'thumb_id', 'thumb_url'])
const KEPT_ON_RESTORE = ['id', 'diagram_spec', 'thumb_id', 'thumb_url'] as const

interface Snapshot {
  sig: string
  body: string
  uids: number[]
  specs: unknown[]
  thumbs: (string | null)[]
  keys: string[]
  selected: number
}

function serialize(steps: TrainingCourseStep[], skip: Set<string>): string {
  return JSON.stringify(steps, (key, value: unknown) => (skip.has(key) ? undefined : value))
}

/** Rewrites `target` to `source`, keeping the fields the server or the diagram owns. */
function overwriteStep(target: TrainingCourseStep, source: TrainingCourseStep): void {
  const fields = target as unknown as Record<string, unknown>
  const kept = new Set<string>(KEPT_ON_RESTORE)
  for (const key of Object.keys(fields)) {
    if (!kept.has(key)) delete fields[key]
  }
  delete source.diagram_spec
  Object.assign(target, source)
}

export interface BuilderHistoryControls {
  canUndo: ComputedRef<boolean>
  canRedo: ComputedRef<boolean>
  undo: () => Promise<void>
  redo: () => Promise<void>
}

/** The open builder's history, for the quick-access undo / redo buttons. */
export const builderHistory = shallowRef<BuilderHistoryControls | null>(null)

export function useTrainingBuilderHistory(
  select: (index: number) => Promise<void> | void
): BuilderHistoryControls & { resetHistory: () => void } {
  const builder = useTrainingBuilderStore()
  const stack = shallowRef<Snapshot[]>([])
  const index = ref(-1)
  let timer = 0
  let pointerInDiagram = false
  /** One drag is one undo step, however long the pointer pauses along the way. */
  let pointerHeld = false
  let captureWaiting = false

  const canUndo = computed(() => index.value > 0)
  const canRedo = computed(() => index.value >= 0 && index.value < stack.value.length - 1)

  function snapshot(): Snapshot {
    const steps = builder.steps
    return {
      sig: serialize(steps, NOT_AN_EDIT),
      body: serialize(steps, NOT_IN_BODY),
      uids: steps.map(trainingStepUid),
      specs: steps.map((step) => step.diagram_spec),
      thumbs: builder.thumbs.slice(),
      keys: builder.thumbKeys.slice(),
      selected: builder.selected,
    }
  }

  function capture(): void {
    window.clearTimeout(timer)
    if (!builder.courseId || !builder.steps.length) return
    const next = snapshot()
    const top = stack.value[index.value]
    if (top && top.sig === next.sig) {
      const refreshed = stack.value.slice()
      refreshed[index.value] = { ...next, selected: top.selected }
      stack.value = refreshed
      return
    }
    const kept = stack.value.slice(0, index.value + 1)
    kept.push(next)
    stack.value = kept.slice(-LIMIT)
    index.value = stack.value.length - 1
  }

  function scheduleCapture(): void {
    window.clearTimeout(timer)
    if (pointerHeld) {
      captureWaiting = true
      return
    }
    timer = window.setTimeout(capture, SETTLE_MS)
  }

  function onPointerUp(): void {
    pointerHeld = false
    if (!captureWaiting) return
    captureWaiting = false
    scheduleCapture()
  }

  function resetHistory(): void {
    window.clearTimeout(timer)
    stack.value = []
    index.value = -1
    capture()
  }

  function restore(shot: Snapshot): TrainingCourseStep[] {
    const rows = JSON.parse(shot.body) as TrainingCourseStep[]
    const live = new Map(builder.steps.map((step) => [trainingStepUid(step), step]))
    return rows.map((row, at) => {
      const uid = shot.uids[at] ?? 0
      const target = live.get(uid)
      if (target) {
        overwriteStep(target, row)
        return target
      }
      if (shot.specs[at] !== undefined) row.diagram_spec = shot.specs[at] as typeof row.diagram_spec
      adoptTrainingStepUid(row, uid)
      return row
    })
  }

  async function jump(to: number, focus: number): Promise<void> {
    const shot = stack.value[to]
    if (!shot || builder.previewing) return
    window.clearTimeout(timer)
    flushPublishedBuilderSpec()
    const bound = builder.steps.find((step) => isBoundToStep(step)) ?? null
    const boundAt = bound ? builder.steps.indexOf(bound) : -1
    builder.steps = restore(shot)
    builder.thumbs = shot.thumbs.slice()
    builder.thumbKeys = shot.keys.slice()
    index.value = to
    if (bound && builder.steps.indexOf(bound) !== boundAt) clearBuilderDiagramBinding()
    else syncBoundBuilderStep(builder.steps)
    const target = Math.min(Math.max(focus, 0), builder.steps.length - 1)
    if (target !== builder.selected) await select(target)
    else builder.applySelectAwake(builder.steps[target])
  }

  function diagramTakesKeys(wantsRedo: boolean): boolean {
    const session = builderDiagramSession.value
    if (!pointerInDiagram || !session) return false
    return wantsRedo ? session.canRedo : session.canUndo
  }

  async function undo(): Promise<void> {
    capture()
    if (!canUndo.value) return
    await jump(index.value - 1, stack.value[index.value]?.selected ?? builder.selected)
  }

  async function redo(): Promise<void> {
    capture()
    if (!canRedo.value) return
    await jump(index.value + 1, stack.value[index.value + 1]?.selected ?? builder.selected)
  }

  function onPointer(event: PointerEvent): void {
    const target = event.target
    pointerInDiagram = target instanceof Element && Boolean(target.closest(DIAGRAM_SCOPE))
    pointerHeld = event.button === 0
  }

  function onKey(event: KeyboardEvent): void {
    if (!(event.ctrlKey || event.metaKey) || event.altKey || isTypingTarget(event.target)) return
    if (event.target instanceof Element && event.target.closest('[role="dialog"]')) return
    const key = event.key.toLowerCase()
    const wantsRedo = key === 'y' || (key === 'z' && event.shiftKey)
    if (key !== 'z' && key !== 'y') return
    if (builder.previewing || builder.busy) return
    event.preventDefault()
    if (diagramTakesKeys(wantsRedo)) {
      const session = builderDiagramSession.value
      if (wantsRedo) session?.redo()
      else session?.undo()
      return
    }
    void (wantsRedo ? redo() : undo())
  }

  watch(() => builder.steps, scheduleCapture, { deep: true })

  const controls: BuilderHistoryControls = { canUndo, canRedo, undo, redo }

  onMounted(() => {
    document.addEventListener('pointerdown', onPointer, true)
    window.addEventListener('pointerup', onPointerUp, true)
    window.addEventListener('pointercancel', onPointerUp, true)
    window.addEventListener('blur', onPointerUp)
    window.addEventListener('keydown', onKey)
    builderHistory.value = controls
  })

  onUnmounted(() => {
    window.clearTimeout(timer)
    document.removeEventListener('pointerdown', onPointer, true)
    window.removeEventListener('pointerup', onPointerUp, true)
    window.removeEventListener('pointercancel', onPointerUp, true)
    window.removeEventListener('blur', onPointerUp)
    window.removeEventListener('keydown', onKey)
    if (builderHistory.value === controls) builderHistory.value = null
  })

  return { ...controls, resetHistory }
}

/**
 * The course-builder canvas owns its diagram session. The ribbon reads nodes from here.
 */
import { ref, shallowRef } from 'vue'

import { movedIndex } from '@/composables/training/trainingBuilderSteps'
import type { DiagramSession } from '@/stores/diagram'

export interface BuilderDiagramNode {
  id: string
  text: string
}

export type BuilderBoundStep = { id?: string; position: number }

export const builderDiagramNodes = shallowRef<BuilderDiagramNode[]>([])
export const builderDiagramSession = shallowRef<DiagramSession | null>(null)
const builderDiagramStepId = shallowRef('')
const builderDiagramStepPos = shallowRef<number | null>(null)
export const builderDiagramSpecEpoch = ref(0)

export function bumpBuilderDiagramSpecEpoch(): void {
  builderDiagramSpecEpoch.value += 1
}

export function trainingStepKey(step: BuilderBoundStep | null | undefined): string {
  if (!step) return ''
  return step.id || `pos-${step.position}`
}

export function bindBuilderDiagramSession(
  session: DiagramSession | null,
  step: BuilderBoundStep | null | undefined
): void {
  builderDiagramSession.value = session
  builderDiagramStepId.value = session && step?.id ? step.id : ''
  builderDiagramStepPos.value = session && step ? step.position : null
  if (!session) builderDiagramNodes.value = []
}

export function clearBuilderDiagramBinding(): void {
  bindBuilderDiagramSession(null, null)
}

export function isBoundToStep(step: BuilderBoundStep | null | undefined): boolean {
  if (!step || !builderDiagramSession.value) return false
  const boundId = builderDiagramStepId.value
  if (boundId && step.id) return boundId === step.id
  return builderDiagramStepPos.value === step.position
}

export function matchBoundBuilderStep<T extends BuilderBoundStep>(steps: readonly T[]): T | null {
  const boundId = builderDiagramStepId.value
  const boundPos = builderDiagramStepPos.value
  if (boundId) {
    const byId = steps.find((step) => step.id === boundId)
    if (byId) return byId
  }
  if (boundPos == null) return null
  return steps.find((step) => step.position === boundPos) ?? null
}

export function syncBoundBuilderStep(steps: readonly BuilderBoundStep[]): void {
  const boundId = builderDiagramStepId.value
  if (!boundId) return
  const step = steps.find((row) => row.id === boundId)
  builderDiagramStepPos.value = step ? step.position : null
  if (!step) clearBuilderDiagramBinding()
}

export function noteBuilderStepsInserted(at: number, count: number): void {
  if (builderDiagramStepId.value || count < 1) return
  const pos = builderDiagramStepPos.value
  if (pos == null || at > pos) return
  builderDiagramStepPos.value = pos + count
}

export function noteBuilderStepMoved(from: number, to: number): void {
  if (builderDiagramStepId.value) return
  const pos = builderDiagramStepPos.value
  if (pos != null) builderDiagramStepPos.value = movedIndex(pos, from, to)
}

export function noteBuilderStepRemoved(index: number): void {
  if (builderDiagramStepId.value) return
  const pos = builderDiagramStepPos.value
  if (pos == null || index > pos) return
  if (index === pos) {
    clearBuilderDiagramBinding()
    return
  }
  builderDiagramStepPos.value = pos - 1
}

export function sameBoundStep(
  left: BuilderBoundStep | null | undefined,
  right: BuilderBoundStep | null | undefined
): boolean {
  if (!left || !right) return false
  if (left.id && right.id) return left.id === right.id
  return left.position === right.position
}

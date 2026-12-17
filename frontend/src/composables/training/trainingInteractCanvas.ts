/**
 * The class stays on the 16:9 slide. This flag is the detour into the canvas.
 */
import { ref } from 'vue'

import type { DiagramType } from '@/types'

export const interactCanvasEditing = ref(false)

let returnPath = ''
let pendingSpec: Record<string, unknown> | null = null
let editStepIndex: number | null = null

export function beginInteractEdit(
  path: string,
  spec: Record<string, unknown> | null,
  stepIndex: number | null = null
): void {
  returnPath = path
  pendingSpec = spec
  editStepIndex = stepIndex
  interactCanvasEditing.value = true
}

export function interactEditStepIndex(): number | null {
  return editStepIndex
}

function takeInteractEditSpec(): Record<string, unknown> | null {
  const spec = pendingSpec
  pendingSpec = null
  return spec
}

/** Paint a handed-in canvas after the blank template, so the blank load cannot wipe it. */
export function paintInteractEditSpec(
  loadFromSpec: (spec: Record<string, unknown>, diagramType: DiagramType) => boolean,
  diagramType: DiagramType
): void {
  const spec = takeInteractEditSpec()
  if (!spec) return
  loadFromSpec(spec, diagramType)
}

export function finishInteractEdit(): string {
  const path = returnPath
  returnPath = ''
  pendingSpec = null
  editStepIndex = null
  interactCanvasEditing.value = false
  return path
}

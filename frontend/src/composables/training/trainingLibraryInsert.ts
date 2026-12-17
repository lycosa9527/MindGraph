/**
 * Drop a saved personal-library diagram onto the current course slide.
 * The spec is a snapshot: later edits stay on the slide and do not write back.
 */
import { nextTick } from 'vue'

import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import { normalizeDiagramTypeKey } from '@/composables/canvasPage/newCanvasBootstrap'
import { bumpBuilderDiagramSpecEpoch } from '@/composables/training/builderDiagramBridge'
import { placeTrainingDiagram } from '@/composables/training/trainingBuilderSteps'
import {
  pinIncomingDiagramSpec,
  releaseIncomingDiagramSpec,
} from '@/composables/training/trainingCanvasSpec'
import { applySlideLayout } from '@/composables/training/trainingSlideLayout'
import { layoutShowsDiagram } from '@/config/trainingSlideLayouts'
import { splitSavedLlmResultsFromSpec } from '@/stores/llmResultsPersist'
import type { DiagramType } from '@/types'
import type { TrainingCourseStep } from '@/types/training'
import { cloneShowcaseDiagramSpec } from '@/utils/showcaseDiagramThumbnail'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

let pinGeneration = 0

function asDiagramType(raw: string): DiagramType | null {
  const key = normalizeDiagramTypeKey(raw)
  if (!key || !VALID_DIAGRAM_TYPES.includes(key as DiagramType)) return null
  return key as DiagramType
}

function diagramTypeForLibrary(
  diagramType: string,
  spec: Record<string, unknown>
): DiagramType | null {
  const fromSpec = typeof spec.type === 'string' ? asDiagramType(spec.type) : null
  return fromSpec || asDiagramType(diagramType)
}

export async function placeLibraryDiagram(
  step: TrainingCourseStep,
  diagramType: string,
  spec: Record<string, unknown>
): Promise<boolean> {
  const type = diagramTypeForLibrary(diagramType, spec)
  if (!type) return false
  const { specForLoad } = splitSavedLlmResultsFromSpec(spec)
  const snapshot = cloneShowcaseDiagramSpec(specForLoad)
  const token = ++pinGeneration
  pinIncomingDiagramSpec(step, snapshot)
  try {
    if (!layoutShowsDiagram(step.layout)) applySlideLayout(step, 'title')
    placeTrainingDiagram(step, type)
    assignTrainingStepField(step, 'diagram_spec', snapshot)
    bumpBuilderDiagramSpecEpoch()
    await nextTick()
    return true
  } finally {
    if (token === pinGeneration) releaseIncomingDiagramSpec(step)
  }
}

/**
 * Shared `.mg` / interchange spec checks.
 * Concept maps use the same persist envelope as other diagrams:
 * `{ type: 'concept_map', nodes, connections }`.
 */
import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import type { DiagramType } from '@/types'

export const CONCEPT_MAP_MG_ON_OTHER_TYPE = 'canvas.import.conceptMapMgOnOtherType'
export const OTHER_MG_ON_CONCEPT_MAP = 'canvas.import.otherMgOnConceptMap'

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function diagramTypeOf(spec: Record<string, unknown>): DiagramType | null {
  const type = spec.type
  if (typeof type !== 'string' || !VALID_DIAGRAM_TYPES.includes(type as DiagramType)) {
    return null
  }
  return type as DiagramType
}

function isImportedMindMapTree(spec: Record<string, unknown>): boolean {
  if (typeof spec.topic !== 'string' || spec.topic.trim().length === 0) return false
  const buckets = [spec.children, spec.leftBranches, spec.rightBranches]
  if (!buckets.some((bucket) => Array.isArray(bucket))) return false
  return buckets.every((bucket) => bucket === undefined || Array.isArray(bucket))
}

/** Saved canvas export: typed spec with laid-out nodes. */
export function isValidMindGraphPersistSpec(obj: unknown): obj is Record<string, unknown> {
  if (!isRecord(obj)) return false
  if (!diagramTypeOf(obj)) return false
  if (!Array.isArray(obj.nodes) || !Array.isArray(obj.connections)) return false
  return obj.nodes.length > 0
}

function isLegacyConceptMapTemplate(spec: Record<string, unknown>): boolean {
  const units = spec.concept_units
  const unitsOk =
    Array.isArray(units) &&
    units.length > 0 &&
    units.every(
      (unit: unknown) =>
        isRecord(unit) && typeof unit.id === 'string' && typeof unit.label === 'string'
    )
  const relationshipsOk = Array.isArray(spec.relationships)
  const topicOk = typeof spec.topic === 'string' && spec.topic.length > 0
  if (unitsOk && relationshipsOk && topicOk) return true
  const conceptsOkLegacy = Array.isArray(spec.concepts) && spec.concepts.length > 0
  return conceptsOkLegacy && relationshipsOk && topicOk
}

/**
 * Saved `.mg` persist JSON, a mind-map tree, or a `.cmap` concept-map template.
 * Concept-map `.mg` files use `type: 'concept_map'` plus `nodes` / `connections`.
 */
export function isValidImportedDiagramSpec(obj: unknown): obj is Record<string, unknown> {
  if (!isRecord(obj)) return false
  const type = diagramTypeOf(obj)
  if (!type) return false
  if (type === 'concept_map') {
    if (isValidMindGraphPersistSpec(obj)) return true
    return isLegacyConceptMapTemplate(obj)
  }
  if ((type === 'mind_map' || type === 'mindmap') && isImportedMindMapTree(obj)) {
    return true
  }
  return isValidMindGraphPersistSpec(obj)
}

function isConceptMapType(type: string | null | undefined): boolean {
  return type === 'concept_map'
}

/**
 * Concept-map `.mg` files stay on a concept-map canvas.
 * Other diagram types keep their current cross-import behavior.
 */
export function conceptMapCanvasImportMismatchKey(
  fileType: unknown,
  canvasType: string | null | undefined
): string | null {
  const fileIsConceptMap = isConceptMapType(typeof fileType === 'string' ? fileType : null)
  const canvasIsConceptMap = isConceptMapType(canvasType)
  if (fileIsConceptMap && !canvasIsConceptMap) return CONCEPT_MAP_MG_ON_OTHER_TYPE
  if (!fileIsConceptMap && canvasIsConceptMap) return OTHER_MG_ON_CONCEPT_MAP
  return null
}

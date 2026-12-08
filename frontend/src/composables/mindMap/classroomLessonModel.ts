/**
 * Ask the dedicated classroom-page model for narration.
 * The page, the map, and the interactions stay in the canvas template.
 */
import type { ClassroomStepId } from '@/composables/mindMap/classroomInteraction'
import { apiRequestJson } from '@/utils/apiClient'

export interface ClassroomLessonScript {
  overview: string
  branches: { id: string; narration: string }[]
  sparks: string[]
  drawHint: string
  note: string
}

export interface ClassroomLessonOutlineNode {
  id: string
  text: string
  topic: boolean
}

export interface ClassroomLessonOutlineEdge {
  source: string
  target: string
}

export interface ClassroomLessonScriptRequest {
  language: string
  stage: string
  subject: string
  lessonKind: string
  notes: string
  title: string
  activities: ClassroomStepId[]
  nodes: ClassroomLessonOutlineNode[]
  edges: ClassroomLessonOutlineEdge[]
}

function textField(value: unknown): string {
  return typeof value === 'string' ? value.trim() : ''
}

export async function requestClassroomLessonScript(
  body: ClassroomLessonScriptRequest
): Promise<ClassroomLessonScript> {
  const data = await apiRequestJson<Record<string, unknown>>('/api/classroom_interaction/lesson', {
    method: 'POST',
    body: JSON.stringify(body),
  })
  const branches = Array.isArray(data.branches)
    ? data.branches.flatMap((item) => {
        if (!item || typeof item !== 'object') return []
        const row = item as Record<string, unknown>
        const id = textField(row.id)
        const narration = textField(row.narration)
        return id && narration ? [{ id, narration }] : []
      })
    : []
  const sparks = Array.isArray(data.sparks)
    ? data.sparks.flatMap((item) => {
        const line = textField(item)
        return line ? [line] : []
      })
    : []
  return {
    overview: textField(data.overview),
    branches,
    sparks,
    drawHint: textField(data.drawHint),
    note: textField(data.note),
  }
}

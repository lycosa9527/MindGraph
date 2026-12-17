/**
 * Live class diagrams: a student saves a canvas, the slide lists the names.
 */
import { apiPost, apiRequestJson } from '@/utils/apiClient'

export interface InteractDiagramRow {
  user_id: number
  name: string
  updated_at: number
}

export async function saveInteractDiagram(
  spec: Record<string, unknown>,
  stepIndex?: number | null
): Promise<void> {
  const body: { spec: Record<string, unknown>; step_index?: number } = { spec }
  if (typeof stepIndex === 'number') body.step_index = stepIndex
  const response = await apiPost('/api/training/interact-diagram', body)
  if (!response.ok) {
    throw new Error(`interact_diagram_${response.status}`)
  }
}

export async function listInteractDiagrams(orgId: number): Promise<InteractDiagramRow[]> {
  const payload = await apiRequestJson<{ items: InteractDiagramRow[] }>(
    `/api/training/interact-diagram?org_id=${encodeURIComponent(String(orgId))}`
  )
  return payload.items || []
}

export async function readInteractDiagram(
  orgId: number,
  userId: number
): Promise<{ name: string; spec: Record<string, unknown> }> {
  return apiRequestJson(
    `/api/training/interact-diagram/${userId}?org_id=${encodeURIComponent(String(orgId))}`
  )
}

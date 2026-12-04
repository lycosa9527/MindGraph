/**
 * Superadmin mascot clip: start a green-screen take, then poll until it is stored.
 */
import { apiPost, apiRequestJson } from '@/utils/apiClient'

export interface MascotClipJob {
  status: string
  id?: string
  url?: string
}

export async function startMascotClip(
  courseId: string,
  mascot: string,
  script: string
): Promise<string> {
  const response = await apiPost('/api/training/mascot-clips', {
    course_id: courseId,
    mascot,
    script,
  })
  if (!response.ok) {
    throw new Error(`mascot_clip_${response.status}`)
  }
  const payload = (await response.json()) as { job_id?: string }
  if (!payload.job_id) throw new Error('mascot_clip_no_job')
  return payload.job_id
}

export async function readMascotClip(jobId: string): Promise<MascotClipJob> {
  return apiRequestJson(`/api/training/mascot-clips/${encodeURIComponent(jobId)}`)
}

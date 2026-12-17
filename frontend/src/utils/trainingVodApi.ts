/**
 * Course Builder and lesson playback against the online video library.
 */
import type { TrainingCourse } from '@/types/training'
import { apiDelete, apiPatch, apiPost, apiRequestJson } from '@/utils/apiClient'
import type { VodPlayToken, VodUploadSignResponse } from '@/utils/vodApi'

export interface TrainingVodFolder {
  id: string
  organization_id: number
  name: string
}

export interface TrainingVodItem {
  id: string
  organization_id: number
  folder_id: string | null
  title: string
  status: string
  duration_ms: number | null
}

export async function fetchTrainingVodLibrary(): Promise<{
  folders: TrainingVodFolder[]
  items: TrainingVodItem[]
}> {
  return apiRequestJson('/api/training/vod/library')
}

export async function createTrainingVodFolder(name: string): Promise<TrainingVodFolder> {
  const response = await apiPost('/api/training/vod/folders', { name })
  if (!response.ok) {
    throw new Error(`training_vod_folder_${response.status}`)
  }
  return (await response.json()) as TrainingVodFolder
}

export async function signTrainingVodUpload(
  folderId: string | null
): Promise<VodUploadSignResponse> {
  const response = await apiPost('/api/training/vod/uploads/sign', {
    folder_id: folderId,
  })
  if (!response.ok) {
    throw new Error(`training_vod_sign_${response.status}`)
  }
  return (await response.json()) as VodUploadSignResponse
}

export async function registerTrainingVodMedia(body: {
  fileId: string
  title: string
  folderId: string | null
  sourceContext: string
}): Promise<{ id: string; status: string }> {
  const response = await apiPost('/api/training/vod/media', {
    file_id: body.fileId,
    title: body.title,
    folder_id: body.folderId,
    source_context: body.sourceContext,
  })
  if (!response.ok) {
    throw new Error(`training_vod_media_${response.status}`)
  }
  return (await response.json()) as { id: string; status: string }
}

export async function renameTrainingVodFolder(id: string, name: string): Promise<void> {
  const response = await apiPatch(`/api/training/vod/folders/${encodeURIComponent(id)}`, { name })
  if (!response.ok) {
    throw new Error(`training_vod_folder_rename_${response.status}`)
  }
}

export async function deleteTrainingVodFolder(id: string): Promise<void> {
  const response = await apiDelete(`/api/training/vod/folders/${encodeURIComponent(id)}`)
  if (!response.ok) {
    throw new Error(`training_vod_folder_delete_${response.status}`)
  }
}

export async function renameTrainingVodMedia(id: string, title: string): Promise<void> {
  const response = await apiPatch(`/api/training/vod/media/${encodeURIComponent(id)}`, { title })
  if (!response.ok) {
    throw new Error(`training_vod_media_rename_${response.status}`)
  }
}

export async function deleteTrainingVodMedia(id: string): Promise<void> {
  const response = await apiDelete(`/api/training/vod/media/${encodeURIComponent(id)}`)
  if (!response.ok) {
    throw new Error(`training_vod_media_delete_${response.status}`)
  }
}

export async function playTrainingVod(mediaId: string): Promise<VodPlayToken> {
  return apiRequestJson(`/api/training/vod/play/${encodeURIComponent(mediaId)}`)
}

export async function fetchRequiredTraining(): Promise<{ course: TrainingCourse | null }> {
  return apiRequestJson('/api/training/required')
}

export async function completeRequiredTraining(courseId: string): Promise<void> {
  const response = await apiPost(`/api/training/courses/${encodeURIComponent(courseId)}/complete`)
  if (!response.ok) {
    throw new Error(`training_complete_${response.status}`)
  }
}

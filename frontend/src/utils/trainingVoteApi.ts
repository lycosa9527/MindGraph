/**
 * Live class vote: a follower picks left or right, and the slide reports the counts.
 */
import type { VoteSideName } from '@/composables/training/trainingVote'
import { apiRequestJson } from '@/utils/apiClient'

export interface TrainingVoteTally {
  step_index: number
  left: number
  right: number
  mine: VoteSideName | null
}

export async function castTrainingVote(choice: VoteSideName): Promise<TrainingVoteTally> {
  return apiRequestJson<TrainingVoteTally>('/api/training/vote', {
    method: 'POST',
    body: JSON.stringify({ choice }),
  })
}

export async function fetchTrainingVote(orgId: number): Promise<TrainingVoteTally> {
  return apiRequestJson<TrainingVoteTally>(
    `/api/training/vote?org_id=${encodeURIComponent(String(orgId))}`
  )
}

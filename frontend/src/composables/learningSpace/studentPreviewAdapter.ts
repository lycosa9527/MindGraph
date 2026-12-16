/**
 * Map teacher-visible assignments into the student shell shapes used by preview.
 * Preview persona has not submitted (submission always null).
 */
import {
  filterStudentAssignments,
  type StudentAssignmentFilter,
} from '@/composables/learningSpace/lsHelpers'
import type { LearningAssignment } from '@/utils/learningSpaceApi'

export type PreviewHomeMetrics = {
  todo: number
  submitted: number
  urgent: number
  works: number
}

/** Drafts stay teacher-only; archived stays out of the student list. */
export function isPublishedForStudentPreview(assignment: Pick<LearningAssignment, 'status'>): boolean {
  return assignment.status !== 'draft' && assignment.status !== 'archived'
}

/**
 * Class-scoped published homework as a not-yet-submitted student would see it.
 */
export function buildPreviewStudentAssignments(
  teacherAssignments: readonly LearningAssignment[],
  classId: number
): LearningAssignment[] {
  return teacherAssignments
    .filter((row) => row.class_id === classId && isPublishedForStudentPreview(row))
    .map((row) => ({
      ...row,
      submission: null,
    }))
}

export function buildPreviewHomeMetrics(
  assignments: readonly LearningAssignment[]
): PreviewHomeMetrics {
  const count = (filter: StudentAssignmentFilter) =>
    filterStudentAssignments(assignments, filter).length
  return {
    todo: count('todo'),
    submitted: count('submitted'),
    urgent: count('urgent'),
    works: 0,
  }
}

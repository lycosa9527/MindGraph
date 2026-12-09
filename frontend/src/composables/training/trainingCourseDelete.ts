/**
 * Notification key for a refused course delete.
 */
type DeleteFailureKey =
  | 'training.course.systemLocked'
  | 'training.course.ownerOnly'
  | 'training.course.inSession'
  | 'training.course.deleteFailed'

const DELETE_DENIED: Record<string, DeleteFailureKey> = {
  'System courses cannot be deleted': 'training.course.systemLocked',
  'Only a superadmin may delete this course': 'training.course.ownerOnly',
  course_in_session: 'training.course.inSession',
}

export function courseDeleteFailureKey(error: unknown): DeleteFailureKey {
  const message = error instanceof Error ? error.message : ''
  return DELETE_DENIED[message] ?? 'training.course.deleteFailed'
}

import { describe, expect, it } from 'vitest'

import {
  buildPreviewHomeMetrics,
  buildPreviewStudentAssignments,
  isPublishedForStudentPreview,
} from '@/composables/learningSpace/studentPreviewAdapter'
import type { LearningAssignment } from '@/utils/learningSpaceApi'

function base(partial: Partial<LearningAssignment> & Pick<LearningAssignment, 'id' | 'class_id' | 'status'>): LearningAssignment {
  return {
    title: '作业',
    instructions: '',
    template_diagram_id: 't1',
    due_at: '2099-01-01T00:00:00',
    ai_permissions: {},
    created_by: 1,
    created_at: null,
    submission: { id: 9, assignment_id: partial.id, student_user_id: 1, diagram_id: 'd', status: 'submitted', submitted_at: null, due_at_override: null },
    ...partial,
  }
}

describe('studentPreviewAdapter', () => {
  it('treats only non-draft non-archived as published for preview', () => {
    expect(isPublishedForStudentPreview({ status: 'active' })).toBe(true)
    expect(isPublishedForStudentPreview({ status: 'closed' })).toBe(true)
    expect(isPublishedForStudentPreview({ status: 'draft' })).toBe(false)
    expect(isPublishedForStudentPreview({ status: 'archived' })).toBe(false)
  })

  it('filters by class and published status and clears submissions', () => {
    const rows = [
      base({ id: 1, class_id: 10, status: 'active', title: 'A' }),
      base({ id: 2, class_id: 10, status: 'draft', title: 'Draft' }),
      base({ id: 3, class_id: 11, status: 'active', title: 'Other class' }),
      base({ id: 4, class_id: 10, status: 'archived', title: 'Archived' }),
      base({ id: 5, class_id: 10, status: 'closed', title: 'Closed' }),
    ]
    const out = buildPreviewStudentAssignments(rows, 10)
    expect(out.map((r) => r.id)).toEqual([1, 5])
    expect(out.every((r) => r.submission == null)).toBe(true)
  })

  it('builds home metrics as an unsubmitted student (works always 0)', () => {
    const empty = buildPreviewHomeMetrics([])
    expect(empty).toEqual({ todo: 0, submitted: 0, urgent: 0, works: 0 })

    const rows = buildPreviewStudentAssignments(
      [
        base({ id: 1, class_id: 1, status: 'active', due_at: '2099-06-01T00:00:00' }),
        base({ id: 2, class_id: 1, status: 'active', due_at: '2000-01-01T00:00:00' }),
      ],
      1
    )
    const metrics = buildPreviewHomeMetrics(rows)
    expect(metrics.todo).toBe(2)
    expect(metrics.submitted).toBe(0)
    expect(metrics.urgent).toBe(1)
    expect(metrics.works).toBe(0)
  })
})

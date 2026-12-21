import { describe, expect, it } from 'vitest'

import { learningSheetLibraryMeta } from '@/utils/learningSheetLibraryMeta'

describe('learningSheetLibraryMeta', () => {
  it('marks PDF and DOCX copies apart on the library card', () => {
    expect(learningSheetLibraryMeta('学习单', 'pdf', '2026-12-22 02:30:00')).toBe(
      '学习单 · PDF | 2026-12-22 02:30:00'
    )
    expect(learningSheetLibraryMeta('学习单', 'docx', '')).toBe('学习单 · DOCX')
  })
})

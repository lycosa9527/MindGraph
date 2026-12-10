import { describe, expect, it } from 'vitest'

import { isCertExamPath } from '@/utils/certificationLock'

describe('certification exam lock path', () => {
  it('keeps the sitter on the exam page only', () => {
    expect(isCertExamPath('/certification')).toBe(true)
    expect(isCertExamPath('/certification/')).toBe(true)
    expect(isCertExamPath('/certification/library')).toBe(false)
    expect(isCertExamPath('/mindmate')).toBe(false)
    expect(isCertExamPath('/certificate/MG-T-1')).toBe(false)
  })
})

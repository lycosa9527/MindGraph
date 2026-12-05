import { describe, expect, it } from 'vitest'

import { seminarFileFailureRetries, seminarFileNotice } from '@/utils/mindmateSeminarFileErrors'

describe('seminar file error toasts', () => {
  it('pairs the action with the reason', () => {
    const denied = seminarFileNotice(new Error('observer_readonly'), 'rename')
    expect(denied.actionKey).toBe('mindmate.folder.renameFailed')
    expect(denied.reasonKey).toBe('mindmate.folder.reason.forbidden')

    const missing = seminarFileNotice(new Error('room_not_found'), 'delete')
    expect(missing.actionKey).toBe('mindmate.folder.deleteFailed')
    expect(missing.reasonKey).toBe('mindmate.folder.reason.missing')

    const renamedType = seminarFileNotice(new Error('file_type'), 'rename')
    expect(renamedType.reasonKey).toBe('mindmate.folder.reason.renameType')

    const upload = seminarFileNotice(new Error('file_too_large'), 'upload')
    expect(upload.actionKey).toBe('mindmate.folder.uploadFailed')
    expect(upload.reasonKey).toBe('mindmate.folder.reason.tooLarge')
  })

  it('keeps preview conversion and unknown archive retries distinct', () => {
    expect(seminarFileNotice(new Error('preview_failed'), 'preview').reason).toBe('convert')
    expect(seminarFileNotice(new Error('preview_failed'), 'download').reason).toBe('unknown')
    expect(seminarFileFailureRetries(new Error('network'))).toBe(true)
    expect(seminarFileFailureRetries(new Error('file_limit'))).toBe(false)
    expect(seminarFileFailureRetries(new Error('permission_denied'))).toBe(false)
  })
})

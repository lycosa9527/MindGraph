/**
 * Canvas hand-drawn import accepts photos and student-drawing PDFs.
 */
import { describe, expect, it } from 'vitest'

import { prepareHanddrawnImportFile } from '@/composables/editor/prepareHanddrawnImportFile'
import { CONVERSATION_IMAGE_MAX_UPLOAD_BYTES } from '@/config/conversationImageApi'

describe('prepareHanddrawnImportFile', () => {
  it('accepts a jpeg under the upload gate', () => {
    const file = new File(['x'], 'shot.jpg', { type: 'image/jpeg' })
    expect(prepareHanddrawnImportFile(file)).toEqual({ ok: true, file })
  })

  it('accepts a PDF drawing under the upload gate', () => {
    const file = new File(['%PDF'], 'student.pdf', { type: 'application/pdf' })
    expect(prepareHanddrawnImportFile(file)).toEqual({ ok: true, file })
  })

  it('returns no_file when input is empty', () => {
    expect(prepareHanddrawnImportFile(null)).toEqual({
      ok: false,
      reason: 'no_file',
    })
  })

  it('rejects unsupported types', () => {
    const file = new File(['x'], 'notes.docx', {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    })
    expect(prepareHanddrawnImportFile(file)).toEqual({
      ok: false,
      reason: 'invalid_type',
    })
  })

  it('rejects files over the conversation image upload gate', () => {
    const big = new File([new Uint8Array(CONVERSATION_IMAGE_MAX_UPLOAD_BYTES + 1)], 'huge.pdf', {
      type: 'application/pdf',
    })
    expect(prepareHanddrawnImportFile(big)).toEqual({
      ok: false,
      reason: 'too_large',
    })
  })
})

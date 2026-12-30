import { describe, expect, it } from 'vitest'

import { resolveFaceChatRecorderView } from '@/utils/faceChatRecorderView'

const idle = {
  reviewOpen: false,
  recording: false,
  paused: false,
  stopping: false,
  connecting: false,
  starting: false,
  hasTranscript: false,
}

describe('face-chat recorder view', () => {
  it('shows the ready prompt before capture starts', () => {
    expect(resolveFaceChatRecorderView(idle)).toBe('ready')
  })

  it('shows the live card as soon as start is requested', () => {
    expect(resolveFaceChatRecorderView({ ...idle, starting: true })).toBe('live')
  })

  it('keeps the live card while recording even if a review is open', () => {
    expect(
      resolveFaceChatRecorderView({
        ...idle,
        reviewOpen: true,
        recording: true,
        hasTranscript: true,
      })
    ).toBe('live')
  })

  it('shows review after capture ends', () => {
    expect(
      resolveFaceChatRecorderView({
        ...idle,
        reviewOpen: true,
        hasTranscript: true,
      })
    ).toBe('review')
  })
})

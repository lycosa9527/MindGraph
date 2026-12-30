/**
 * Face-chat recorder views: ready prompt, live recording card, or post-stop review.
 * Capture always wins so a leftover review cannot hide the live card.
 */

export type FaceChatRecorderView = 'ready' | 'live' | 'review'

export function resolveFaceChatRecorderView(input: {
  reviewOpen: boolean
  recording: boolean
  paused: boolean
  stopping: boolean
  connecting: boolean
  starting: boolean
  hasTranscript: boolean
}): FaceChatRecorderView {
  if (input.starting || input.recording || input.paused || input.stopping || input.connecting) {
    return 'live'
  }
  if (input.reviewOpen || input.hasTranscript) return 'review'
  return 'ready'
}

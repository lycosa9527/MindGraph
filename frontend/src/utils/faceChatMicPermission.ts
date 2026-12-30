/**
 * Face-chat ready screen: microphone permission copy and whether a request is needed.
 * Capture uses the current device microphone via getUserMedia, not system/loopback audio.
 */

export type FaceChatMicPermission = 'granted' | 'denied' | 'prompt' | 'unsupported'

export function faceChatMicPermissionCopyKey(state: FaceChatMicPermission): string {
  if (state === 'granted') return 'mindmate.faceChat.micGranted'
  if (state === 'denied') return 'mindmate.faceChat.micDenied'
  if (state === 'unsupported') return 'auth.voiceNotes.micUnavailable'
  return 'mindmate.faceChat.micRequest'
}

export function faceChatMicNeedsRequest(state: FaceChatMicPermission): boolean {
  return state === 'prompt' || state === 'denied'
}

export function normalizeFaceChatMicPermission(
  value: string | null | undefined,
  mediaSupported: boolean
): FaceChatMicPermission {
  if (!mediaSupported) return 'unsupported'
  if (value === 'granted' || value === 'denied' || value === 'prompt') return value
  return 'prompt'
}

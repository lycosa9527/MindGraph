import { describe, expect, it } from 'vitest'

import {
  faceChatMicNeedsRequest,
  faceChatMicPermissionCopyKey,
  normalizeFaceChatMicPermission,
} from '@/utils/faceChatMicPermission'

describe('face-chat microphone permission', () => {
  it('asks for a request only when the browser has not granted the mic', () => {
    expect(faceChatMicNeedsRequest('granted')).toBe(false)
    expect(faceChatMicNeedsRequest('unsupported')).toBe(false)
    expect(faceChatMicNeedsRequest('prompt')).toBe(true)
    expect(faceChatMicNeedsRequest('denied')).toBe(true)
  })

  it('maps unknown permission query results to a prompt', () => {
    expect(normalizeFaceChatMicPermission(undefined, true)).toBe('prompt')
    expect(normalizeFaceChatMicPermission('granted', true)).toBe('granted')
    expect(normalizeFaceChatMicPermission('granted', false)).toBe('unsupported')
  })

  it('uses the granted status copy from the ready screen', () => {
    expect(faceChatMicPermissionCopyKey('granted')).toBe('mindmate.faceChat.micGranted')
    expect(faceChatMicPermissionCopyKey('prompt')).toBe('mindmate.faceChat.micRequest')
  })
})

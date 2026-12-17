/**
 * MindMate seminar sockets for the whole tab.
 *
 * Each joined room keeps its own WebSocket. Leaving the chat view does not
 * close it. A socket closes when that room's owner ends the seminar, the room
 * shuts down, this user drops the room, or they sign out.
 */
import { type EffectScope, effectScope, onUnmounted, watch } from 'vue'

import {
  embeddedCollabRoomCode,
  forgetJoinedCollabRoom,
  loadJoinedCollabRooms,
  rememberJoinedCollabRoom,
  setEmbeddedCollabRoomCode,
} from '@/composables/mindmate/mindmateSeminarEmbeddedBridge'
import { clearSeminarFaceChatLive } from '@/composables/mindmate/seminarFaceChatLive'
import {
  type MindmateSeminarMessage,
  useMindmateSeminar,
} from '@/composables/mindmate/useMindmateSeminar'
import { clearSeminarFaces } from '@/composables/mindmate/useMindmateSeminarFaces'
import { useAuthStore } from '@/stores/auth'
import {
  normalizeMindmateSeminarCode,
  wasMindmateSeminarCodeRecentlyEnded,
} from '@/utils/mindmateSeminarSessions'
import {
  removeLocalMindmateSeminarSessionByCode,
  shouldRemoveCollabFromHistory,
} from '@/utils/mindmateSeminarTeardown'
import type { MindmateSeminarConnectionStatus } from '@/utils/mindmateSeminarWsErrors'

type SessionEndedReason = 'expired' | 'host' | 'left'
type CollabSession = ReturnType<typeof useMindmateSeminar>

interface LiveRoom {
  code: string
  session: CollabSession
  scope: EffectScope
  seedMessages: () => MindmateSeminarMessage[]
  endedListeners: Set<(reason: SessionEndedReason) => void>
}

let scope: EffectScope | null = null
let authWatchStarted = false
const rooms = new Map<string, LiveRoom>()
let visibleKey: string | null = null

function roomKey(code: string): string {
  return normalizeMindmateSeminarCode(code)
}

function ensureScope(): EffectScope {
  if (!scope) {
    scope = effectScope(true)
  }
  return scope
}

function embeddedMatches(code: string): boolean {
  const current = embeddedCollabRoomCode.value
  if (!current) {
    return false
  }
  return roomKey(current) === roomKey(code)
}

function releaseRoom(entry: LiveRoom): void {
  entry.session.disconnect()
  const roomScope = entry.scope
  queueMicrotask(() => {
    roomScope.stop()
  })
}

function finishRoom(key: string, reason: SessionEndedReason): void {
  const entry = rooms.get(key)
  if (!entry) {
    return
  }
  rooms.delete(key)
  releaseRoom(entry)
  forgetJoinedCollabRoom(entry.code)
  if (shouldRemoveCollabFromHistory(reason)) {
    removeLocalMindmateSeminarSessionByCode(entry.code)
  }
  const showing = visibleKey === key
  if (showing) {
    visibleKey = null
    clearSeminarFaces()
    clearSeminarFaceChatLive()
    for (const handler of [...entry.endedListeners]) {
      handler(reason)
    }
  }
  if (embeddedMatches(entry.code)) {
    setEmbeddedCollabRoomCode(null)
  }
}

/** Drop a refused join so the next reload does not dial it. The open view can still retry. */
function retireJoinedRoom(key: string): void {
  const entry = rooms.get(key)
  if (!entry) {
    return
  }
  forgetJoinedCollabRoom(entry.code)
  if (visibleKey === key) {
    return
  }
  rooms.delete(key)
  releaseRoom(entry)
}

/** This person left. Close their socket here and take the seminar off the sidebar. */
function retireLeftSeminar(key: string): void {
  const entry = rooms.get(key)
  if (!entry) {
    return
  }
  const code = entry.code
  const listeners = [...entry.endedListeners]
  const showing = visibleKey === key
  rooms.delete(key)
  forgetJoinedCollabRoom(code)
  removeLocalMindmateSeminarSessionByCode(code)
  if (showing) {
    visibleKey = null
    clearSeminarFaces()
    clearSeminarFaceChatLive()
  }
  if (embeddedMatches(code)) {
    setEmbeddedCollabRoomCode(null)
  }
  releaseRoom(entry)
  if (showing) {
    for (const handler of listeners) {
      handler('left')
    }
  }
}

function closeAllLiveCollabRooms(): void {
  const open = [...rooms.values()]
  rooms.clear()
  visibleKey = null
  for (const entry of open) {
    releaseRoom(entry)
    forgetJoinedCollabRoom(entry.code)
  }
  for (const stored of loadJoinedCollabRooms()) {
    forgetJoinedCollabRoom(stored)
  }
  setEmbeddedCollabRoomCode(null)
  clearSeminarFaces()
  clearSeminarFaceChatLive()
}

function armAuthWatch(): void {
  if (authWatchStarted) {
    return
  }
  authWatchStarted = true
  ensureScope().run(() => {
    const authStore = useAuthStore()
    watch(
      () => [authStore.isAuthenticated, authStore.isAuthSessionVerified] as const,
      ([signedIn, verified]) => {
        if (!signedIn) {
          closeAllLiveCollabRooms()
          return
        }
        if (verified) {
          restoreJoinedMindmateSeminarSockets()
        }
      }
    )
  })
}

function ensureRoom(code: string): LiveRoom {
  armAuthWatch()
  const key = roomKey(code)
  const existing = rooms.get(key)
  if (existing) {
    return existing
  }
  const entry: LiveRoom = {
    code,
    session: null as unknown as CollabSession,
    scope: null as unknown as EffectScope,
    seedMessages: () => [],
    endedListeners: new Set(),
  }
  const roomScope = ensureScope().run(() => effectScope())
  if (!roomScope) {
    throw new Error('MindMate collab session did not start')
  }
  entry.scope = roomScope
  const created = roomScope.run(() =>
    useMindmateSeminar(() => rooms.get(key)?.code ?? code, {
      embedded: true,
      seedMessages: () => entry.seedMessages(),
      isForeground: () => visibleKey === key,
      onSessionEnded: (reason) => finishRoom(key, reason),
      onJoinRetired: () => retireJoinedRoom(key),
      onMemberLeft: () => retireLeftSeminar(key),
      onSocketLive: () => rememberJoinedCollabRoom(rooms.get(key)?.code ?? code),
    })
  )
  if (!created) {
    roomScope.stop()
    throw new Error('MindMate collab session did not start')
  }
  entry.session = created
  rooms.set(key, entry)
  return entry
}

function connectRoom(entry: LiveRoom): void {
  if (!collabSocketCoversCode(entry.code, entry.session.connectionStatus.value, entry.code)) {
    entry.session.connect()
  }
  rememberJoinedCollabRoom(entry.code)
}

export function collabSocketCoversCode(
  openCode: string | null,
  status: MindmateSeminarConnectionStatus,
  requestedCode: string
): boolean {
  if (!openCode || !requestedCode) {
    return false
  }
  if (roomKey(openCode) !== roomKey(requestedCode)) {
    return false
  }
  return status === 'connected' || status === 'connecting' || status === 'reconnecting'
}

export function mindmateSeminarLiveCovers(code: string): boolean {
  const entry = rooms.get(roomKey(code))
  if (!entry) {
    return false
  }
  return collabSocketCoversCode(entry.code, entry.session.connectionStatus.value, code)
}

/** Close one seminar without touching the others. */
export function dropLiveCollabRoom(code: string): void {
  if (!code.trim()) {
    return
  }
  const key = roomKey(code)
  const entry = rooms.get(key)
  forgetJoinedCollabRoom(code)
  if (!entry) {
    return
  }
  rooms.delete(key)
  releaseRoom(entry)
  if (visibleKey === key) {
    visibleKey = null
    clearSeminarFaces()
    clearSeminarFaceChatLive()
  }
}

/** Reopen every seminar this tab joined, after auth is ready. */
export function restoreJoinedMindmateSeminarSockets(): void {
  const authStore = useAuthStore()
  if (!authStore.isAuthenticated || !authStore.isAuthSessionVerified) {
    return
  }
  for (const code of loadJoinedCollabRooms()) {
    if (wasMindmateSeminarCodeRecentlyEnded(code)) {
      forgetJoinedCollabRoom(code)
      continue
    }
    connectRoom(ensureRoom(code))
  }
}

export function installMindmateSeminarLiveSession(): void {
  armAuthWatch()
  restoreJoinedMindmateSeminarSockets()
}

export function useLiveMindmateSeminar(
  code: string,
  view: {
    onSessionEnded?: (reason: SessionEndedReason) => void
    seedMessages?: () => MindmateSeminarMessage[]
  }
) {
  const entry = ensureRoom(code)
  const key = roomKey(code)
  visibleKey = key
  if (view.seedMessages) {
    entry.seedMessages = view.seedMessages
  }
  entry.session.publishSeminarFaces()
  entry.session.publishSeminarFaceChat()
  const onEnded = view.onSessionEnded
  if (onEnded) {
    entry.endedListeners.add(onEnded)
    onUnmounted(() => {
      entry.endedListeners.delete(onEnded)
    })
  }
  onUnmounted(() => {
    if (visibleKey === key) {
      visibleKey = null
    }
    const current = rooms.get(key)
    if (!current) {
      return
    }
    const stillJoined = loadJoinedCollabRooms().some((item) => roomKey(item) === key)
    const covered = collabSocketCoversCode(
      current.code,
      current.session.connectionStatus.value,
      current.code
    )
    if (stillJoined || covered) {
      return
    }
    rooms.delete(key)
    releaseRoom(current)
  })
  return entry.session
}

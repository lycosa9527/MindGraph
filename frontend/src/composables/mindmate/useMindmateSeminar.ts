/**
 * MindMate collab room WebSocket client.
 */
import { computed, onScopeDispose, ref, shallowRef } from 'vue'

import { useWebSocket } from '@vueuse/core'

import { useLanguage, useNotifications } from '@/composables'
import {
  applyRemoteSeminarHighlight,
  applySeminarFileRename,
  bumpSeminarFolderReload,
  dropSeminarServerArtifact,
  loadSeminarHighlights,
  loadSeminarServerArtifacts,
  pushSeminarHighlightNotice,
  upsertSeminarServerArtifact,
} from '@/composables/mindmate/mindmateSeminarChrome'
import { createCollabSocketHeartbeat } from '@/composables/mindmate/mindmateSeminarHeartbeat'
import {
  SEMINAR_HISTORY_PAGE_LIMIT,
  loadOlderSeminarPage,
  pullMindmateSeminarHistory,
  seminarMessagesUrl,
} from '@/composables/mindmate/pullMindmateSeminarHistory'
import { createSeminarFaceChatRoom } from '@/composables/mindmate/seminarFaceChatLive'
import { loadSeminarGroupRoster } from '@/composables/mindmate/seminarGroupRoster'
import {
  beginSeminarTranscriptLoad,
  finishSeminarTranscriptLoad,
  noteSeminarTranscriptProgress,
  seminarTranscriptLoadToken,
} from '@/composables/mindmate/seminarLoadToast'
import { showSeminarFaces } from '@/composables/mindmate/useMindmateSeminarFaces'
import { useMindmateSeminarRead } from '@/composables/mindmate/useMindmateSeminarRead'
import { useAuthStore } from '@/stores/auth'
import { authFetch } from '@/utils/api'
import { seminarShelfKeepsArtifact } from '@/utils/mindmateSeminarArtifacts'
import { patchSeminarBriefRows } from '@/utils/mindmateSeminarCards'
import { mergeMindmateSeminarSnapshot } from '@/utils/mindmateSeminarDisplay'
import {
  type SeminarFace,
  removeSeminarFace,
  seminarFaceFromPayload,
  seminarFacesFromJoined,
  upsertSeminarFace,
} from '@/utils/mindmateSeminarFaces'
import {
  rememberSeminarBackgroundFile,
  seminarArtifactFromPayload,
} from '@/utils/mindmateSeminarFolder'
import {
  collabChainNeedsFill,
  collabGapAfterId,
  collabMaxSavedId,
  collabPrevId,
  collabSnapshotBackfillAfterId,
  collabTranscriptBehind,
  insertMissingCollabMessages,
  streamingCoveredBySaved,
} from '@/utils/mindmateSeminarGap'
import { type SeminarHighlightRaw, mapSeminarHighlight } from '@/utils/mindmateSeminarHighlights'
import { collabFrameCreatedAt } from '@/utils/mindmateSeminarRead'
import {
  MINDMATE_COLLAB_RECONNECT,
  computeMindmateSeminarReconnectDelayMs,
  mindmateSeminarPermanentFailureLocaleKey,
  seminarCloseRetiresJoin,
  shouldScheduleMindmateSeminarReconnect,
} from '@/utils/mindmateSeminarReconnect'
import { shouldReconnectMindmateSeminar } from '@/utils/mindmateSeminarSessions'
import { createSeminarTypewriter } from '@/utils/mindmateSeminarTypewriter'
import {
  type MindmateSeminarConnectionStatus,
  mindmateSeminarDisconnectShouldNotify,
  mindmateSeminarWsErrorLocaleKey,
  mindmateSeminarWsErrorRollsBackSend,
} from '@/utils/mindmateSeminarWsErrors'

export interface MindmateSeminarMessage {
  id?: number
  role: 'user' | 'assistant'
  content: string
  sender_user_id?: number | null
  username?: string | null
  streaming?: boolean
  clientKey?: string
  created_at?: string
}

export interface MindmateSeminarRoomInfo {
  sessionId: string
  code: string
  title: string
  visibility: string
  ownerId: number
}

function buildWsUrl(code: string, resumeToken?: string | null): string {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const host = window.location.host
  const enc = encodeURIComponent(code)
  const base = `${proto}://${host}/api/ws/mindmate-seminar/${enc}`
  if (resumeToken) {
    return `${base}?resume=${encodeURIComponent(resumeToken)}`
  }
  return base
}

export interface UseMindmateSeminarOptions {
  onSessionEnded?: (reason: 'expired' | 'host') => void
  /** The server refused this join. Drop it so a reload does not dial again. */
  onJoinRetired?: () => void
  /** This person left. Close the socket and the sidebar row. */
  onMemberLeft?: () => void
  /** The socket is up. Keep the room on the rejoin list. */
  onSocketLive?: () => void
  embedded?: boolean
  seedMessages?: () => MindmateSeminarMessage[]
  /** When false, face and face-chat updates stay on this room. */
  isForeground?: () => boolean
}

export function useMindmateSeminar(
  roomCode: () => string | null,
  options: UseMindmateSeminarOptions = {}
) {
  const authStore = useAuthStore()
  const notify = useNotifications()
  let backupNoticeShown = false
  let turnSawBackup = false
  const { t } = useLanguage()

  const messages = shallowRef<MindmateSeminarMessage[]>([])
  const hasOlder = ref(false)
  const room = ref<MindmateSeminarRoomInfo | null>(null)
  const connected = ref(false)
  const connectionStatus = ref<MindmateSeminarConnectionStatus>('idle')
  const isStreaming = ref(false)
  const resumeToken = ref<string | null>(null)
  /** Mutated before each `open()`; VueUse reads this array reference at connect time. */
  const wsProtocolList: string[] = []
  const suppressReconnect = ref(false)
  const shutdownPending = ref(false)

  function isForegroundRoom(): boolean {
    return options.isForeground ? options.isForeground() : true
  }

  const faceChatRoom = createSeminarFaceChatRoom(isForegroundRoom)

  /** Set only at connect/reconnect time — not reactive to resumeToken while open. */
  const wsUrl = ref('')

  function refreshWsUrlForConnect(): void {
    const code = roomCode()
    if (!code) {
      wsUrl.value = ''
      return
    }
    wsUrl.value = buildWsUrl(code, resumeToken.value)
  }

  let streamingAssistant: MindmateSeminarMessage | null = null
  let pendingFinish: { aborted?: boolean; messageId?: number; createdAt?: string } | null = null

  function commitStreamingAssistant(next: MindmateSeminarMessage): void {
    const previous = streamingAssistant
    streamingAssistant = next
    if (!previous) {
      messages.value = [...messages.value, next]
      return
    }
    let found = false
    const updated = messages.value.map((row) => {
      if (row !== previous) {
        return row
      }
      found = true
      return next
    })
    messages.value = found ? updated : [...updated, next]
  }

  function finishTypedAssistant(): void {
    const finish = pendingFinish
    pendingFinish = null
    const current = streamingAssistant
    if (!current) {
      isStreaming.value = false
      return
    }
    const content = finish?.aborted
      ? `${current.content}\n\n_${t('mindmate.collabStreamAborted')}_`
      : current.content
    commitStreamingAssistant({
      ...current,
      content,
      streaming: false,
      id: finish?.messageId ?? current.id,
      created_at: finish?.createdAt || current.created_at,
    })
    streamingAssistant = null
    isStreaming.value = false
  }

  const typewriter = createSeminarTypewriter({
    onPaint: (visible) => {
      const current = streamingAssistant
      commitStreamingAssistant(
        current
          ? { ...current, content: visible, streaming: true }
          : { role: 'assistant', content: visible, streaming: true }
      )
      isStreaming.value = true
    },
    onDone: finishTypedAssistant,
  })

  function clearStreamingAssistant(): void {
    typewriter.reset()
    pendingFinish = null
    const current = streamingAssistant
    streamingAssistant = null
    isStreaming.value = false
    if (!current?.streaming) {
      return
    }
    let found = false
    const updated = messages.value.map((row) => {
      if (row !== current) {
        return row
      }
      found = true
      return { ...row, streaming: false }
    })
    if (found) {
      messages.value = updated
    }
  }
  let pendingReconnectFailedNotify = false
  let lastOptimisticSendContent: string | null = null
  let lastCloseCode = 1006
  const gapFill = { current: null as Promise<void> | null }
  let gapGeneration = 0
  let disposed = false
  let ownedTranscriptLoad: number | null = null
  let openingSnapshotSeen = false
  let socketSend: (data: string) => boolean = () => false
  let openSocket: () => void = () => {}
  let ignoreNextClose = false

  const heartbeat = createCollabSocketHeartbeat({
    sendPing: () => socketSend(JSON.stringify({ type: 'socket_ping' })),
    reopen: () => {
      heartbeat.stop()
      ignoreNextClose = true
      suppressReconnect.value = false
      shutdownPending.value = false
      connectionStatus.value = 'reconnecting'
      openSocket()
    },
    isActive: () => connected.value && !suppressReconnect.value && !disposed,
  })

  onScopeDispose(() => {
    disposed = true
    gapGeneration += 1
    heartbeat.stop()
    releaseTranscriptLoad()
  })

  const { readCursors, noteReadCursorFrame, noteReadCursorList, resetReadCursors } =
    useMindmateSeminarRead({
      messages,
      connected,
      isDisposed: () => disposed,
      send: (body) => socketSend(body),
    })

  async function pullMessagesAfter(startAfter: number, reportLoad = false): Promise<boolean> {
    const sessionId = room.value?.sessionId ?? ''
    const generation = gapGeneration
    const loadTicket = reportLoad ? ownedTranscriptLoad : null
    return pullMindmateSeminarHistory<MindmateSeminarMessage>({
      sessionId,
      startAfter,
      stillCurrent: () => Boolean(sessionId) && !disposed && generation === gapGeneration,
      gapFill,
      applyRows: (rows) => {
        messages.value = insertMissingCollabMessages(messages.value, rows)
        if (streamingAssistant && streamingCoveredBySaved(streamingAssistant.content, rows)) {
          messages.value = messages.value.filter((row) => row !== streamingAssistant)
          clearStreamingAssistant()
        }
      },
      onPage: reportLoad
        ? ({ hasMore }) => {
            if (!hasMore || loadTicket == null || seminarTranscriptLoadToken() !== loadTicket) {
              return
            }
            const loaded = savedMessageCount()
            noteSeminarTranscriptProgress(loaded, loaded + SEMINAR_HISTORY_PAGE_LIMIT)
          }
        : undefined,
    })
  }

  function savedMessageCount(): number {
    return messages.value.reduce((count, row) => (row.id != null ? count + 1 : count), 0)
  }

  async function pullMissingMessages(targetId: number): Promise<void> {
    if (!collabChainNeedsFill(messages.value, targetId)) {
      return
    }
    await pullMessagesAfter(collabGapAfterId(messages.value, targetId))
  }

  function noteMessageChain(prevId: number | null): void {
    if (prevId == null || !collabChainNeedsFill(messages.value, prevId)) {
      return
    }
    void pullMissingMessages(prevId)
  }

  function removeLastOptimisticUserMessage(content: string): void {
    const selfId = Number(authStore.user?.id)
    const next = [...messages.value]
    for (let index = next.length - 1; index >= 0; index -= 1) {
      const candidate = next[index]
      if (
        candidate.role === 'user' &&
        candidate.sender_user_id === selfId &&
        candidate.id == null &&
        candidate.content === content
      ) {
        next.splice(index, 1)
        messages.value = next
        return
      }
    }
  }

  function handleServerErrorFrame(parsed: Record<string, unknown>): void {
    const errorCode = String(parsed.code || '')
    const localeKey = mindmateSeminarWsErrorLocaleKey(errorCode)
    if (localeKey) {
      const serverMessage = String(parsed.message || '').trim()
      if (errorCode === 'dify_main_unavailable' || errorCode === 'dify_backup_unavailable') {
        notify.errorKey(localeKey)
      } else if (errorCode === 'dify_error' && serverMessage) {
        notify.error(serverMessage)
      } else {
        notify.warningKey(localeKey)
      }
    } else {
      const fallback = String(parsed.message || '').trim()
      if (fallback) {
        notify.warning(fallback)
      } else {
        notify.warningKey('mindmate.collabErrorUnknown')
      }
    }
    if (mindmateSeminarWsErrorRollsBackSend(errorCode) && lastOptimisticSendContent) {
      removeLastOptimisticUserMessage(lastOptimisticSendContent)
      lastOptimisticSendContent = null
    }
    if (errorCode === 'room_closed') {
      suppressReconnect.value = true
      connectionStatus.value = 'failed'
    }
    if (
      errorCode === 'dify_error' ||
      errorCode === 'dify_main_unavailable' ||
      errorCode === 'dify_backup_unavailable' ||
      errorCode === 'mindmate_responding'
    ) {
      clearStreamingAssistant()
    }
  }

  function notifyDisconnect(closeCode: number, reason: string): void {
    const action = mindmateSeminarDisconnectShouldNotify(
      closeCode,
      suppressReconnect.value,
      pendingReconnectFailedNotify
    )
    pendingReconnectFailedNotify = false

    if (action === 'none') {
      return
    }
    if (action === 'reconnect_failed') {
      connectionStatus.value = 'failed'
      releaseTranscriptLoad()
      if (isForegroundRoom()) {
        notify.errorKey('mindmate.collabReconnectFailed')
      }
      return
    }
    if (action === 'closed_reason') {
      connectionStatus.value = 'failed'
      if (!isForegroundRoom()) {
        return
      }
      const label = reason.trim() || t('mindmate.collabConnectionClosed')
      notify.warningKey('mindmate.collabConnectionClosedReason', { reason: label })
      return
    }
    connectionStatus.value = 'reconnecting'
  }

  const { open, close, send } = useWebSocket(wsUrl, {
    immediate: false,
    autoConnect: false,
    protocols: wsProtocolList,
    autoReconnect: {
      retries: (retried) => {
        if (suppressReconnect.value || shutdownPending.value) {
          return false
        }
        if (!shouldScheduleMindmateSeminarReconnect(retried, lastCloseCode)) {
          pendingReconnectFailedNotify = true
          return false
        }
        connectionStatus.value = 'reconnecting'
        syncWsResumeProtocols()
        refreshWsUrlForConnect()
        return true
      },
      delay: (retried) => {
        const base = computeMindmateSeminarReconnectDelayMs(retried)
        return base + Math.floor(Math.random() * MINDMATE_COLLAB_RECONNECT.JITTER_MS)
      },
    },
    onConnected() {
      connected.value = true
      connectionStatus.value = 'connected'
      pendingReconnectFailedNotify = false
      heartbeat.start()
      options.onSocketLive?.()
    },
    onDisconnected(_ws, event) {
      if (disposed) {
        return
      }
      if (ignoreNextClose) {
        ignoreNextClose = false
        connected.value = false
        return
      }
      heartbeat.stop()
      connected.value = false
      lastCloseCode = event.code
      if (!shouldReconnectMindmateSeminar(event.code)) {
        suppressReconnect.value = true
      }
      if (event.code === 4010) {
        shutdownPending.value = false
        connectionStatus.value = 'failed'
        releaseTranscriptLoad()
        notify.warningKey('mindmate.seminarRoomEnded')
        if (options.onSessionEnded) {
          options.onSessionEnded('expired')
        } else if (!options.embedded) {
          window.location.href = '/mindmate'
        }
        return
      }
      if (event.code === 4011) {
        shutdownPending.value = false
        connectionStatus.value = 'failed'
        releaseTranscriptLoad()
        notify.infoKey('mindmate.collabRoomEndedHost')
        if (options.onSessionEnded) {
          options.onSessionEnded('host')
        } else if (!options.embedded) {
          window.location.href = '/mindmate'
        }
        return
      }
      if (event.code === 4012) {
        const foreground = isForegroundRoom()
        shutdownPending.value = false
        connectionStatus.value = 'failed'
        releaseTranscriptLoad()
        options.onMemberLeft?.()
        if (foreground) {
          notify.successKey('mindmate.collabLeft')
        }
        return
      }
      if (event.code === 4003) {
        const foreground = isForegroundRoom()
        shutdownPending.value = false
        connectionStatus.value = 'failed'
        releaseTranscriptLoad()
        options.onJoinRetired?.()
        if (foreground) {
          notify.infoKey('mindmate.collabDuplicateTab')
        }
        return
      }
      if (event.code === 1008 || event.code === 4029) {
        const foreground = isForegroundRoom()
        const reason = event.reason || ''
        shutdownPending.value = false
        connectionStatus.value = 'failed'
        releaseTranscriptLoad()
        if (seminarCloseRetiresJoin(event.code, reason)) {
          options.onJoinRetired?.()
        }
        if (!foreground) {
          return
        }
        const localeKey = mindmateSeminarPermanentFailureLocaleKey(event.code, reason)
        if (localeKey) {
          notify.warningKey(localeKey)
        } else {
          notify.warningKey('mindmate.collabConnectionDenied')
        }
        return
      }
      if (shutdownPending.value) {
        return
      }
      notifyDisconnect(event.code, event.reason || '')
    },
    onMessage(_ws, event) {
      heartbeat.noteInbound()
      handleFrame(event.data)
    },
  })

  openSocket = open
  socketSend = (data: string) => send(data, false)

  function readSeedMessages(): MindmateSeminarMessage[] {
    const seed = options.seedMessages?.() ?? []
    return seed.map((m) => ({ ...m }))
  }

  function applySeedMessages(): void {
    const seed = readSeedMessages()
    if (seed.length > 0) {
      messages.value = seed
    }
  }

  function seedRoom(info: MindmateSeminarRoomInfo): void {
    room.value = info
  }

  let olderLoad: Promise<void> | null = null

  async function loadOlderMessages(): Promise<void> {
    if (olderLoad) {
      await olderLoad
      return
    }
    const sessionId = room.value?.sessionId ?? ''
    if (!sessionId || !hasOlder.value) {
      return
    }
    const run = (async () => {
      const page = await loadOlderSeminarPage(sessionId, messages.value)
      if (!page) {
        return
      }
      hasOlder.value = page.hasMore
      messages.value = page.messages
    })()
    olderLoad = run
    try {
      await run
    } finally {
      if (olderLoad === run) {
        olderLoad = null
      }
    }
  }

  function appendAssistantChunk(chunk: string) {
    typewriter.push(chunk)
  }

  function replaceMessageContent(messageId: number, content: string): void {
    const next = patchSeminarBriefRows(messages.value, messageId, content)
    if (next) {
      messages.value = next
    }
  }

  function seminarFrameId(raw: unknown): number | null {
    const direct = collabPrevId(raw)
    if (direct != null) {
      return direct
    }
    if (typeof raw === 'string' && /^[1-9]\d*$/.test(raw)) {
      return collabPrevId(Number(raw))
    }
    return null
  }

  function applyUserMessageFrame(parsed: Record<string, unknown>): void {
    noteMessageChain(collabPrevId(parsed.prev_id))
    const msgId = collabPrevId(parsed.id)
    if (msgId == null) {
      return
    }
    const senderId = Number(parsed.sender_user_id || 0)
    const selfId = Number(authStore.user?.id)
    messages.value = insertMissingCollabMessages(messages.value, [
      {
        id: msgId,
        role: 'user',
        content: String(parsed.content || ''),
        sender_user_id: senderId > 0 ? senderId : null,
        username: typeof parsed.username === 'string' ? parsed.username : null,
        created_at: collabFrameCreatedAt(parsed.created_at),
      },
    ])
    if (senderId === selfId) {
      lastOptimisticSendContent = null
    }
  }

  function finalizeAssistant(
    endContent?: string,
    aborted?: boolean,
    messageId?: number,
    prevId?: number | null,
    createdAt?: string
  ) {
    noteMessageChain(prevId ?? null)
    if (streamingAssistant || typewriter.isActive()) {
      pendingFinish = {
        aborted,
        messageId,
        createdAt,
      }
      typewriter.seal(endContent || '')
      return
    }
    if (messageId != null && endContent && !messages.value.some((item) => item.id === messageId)) {
      messages.value = insertMissingCollabMessages(messages.value, [
        {
          id: messageId,
          role: 'assistant',
          content: endContent,
          created_at: createdAt,
        },
      ])
    }
    isStreaming.value = false
  }

  function handleFrame(raw: string) {
    let parsed: Record<string, unknown>
    try {
      parsed = JSON.parse(raw) as Record<string, unknown>
    } catch {
      return
    }
    const type = String(parsed.type || '')
    if (type === 'snapshot') {
      const rows = (parsed.messages as MindmateSeminarMessage[]) || []
      const priorMax = collabMaxSavedId(messages.value)
      hasOlder.value = parsed.has_older === true
      clearStreamingAssistant()
      openingSnapshotSeen = true
      const ticket = ownedTranscriptLoad
      if (ticket == null || seminarTranscriptLoadToken() !== ticket) {
        messages.value = mergeMindmateSeminarSnapshot(messages.value, rows)
        const backfillAfter = collabSnapshotBackfillAfterId(priorMax, rows)
        if (backfillAfter != null) {
          void pullMessagesAfter(backfillAfter)
        }
        return
      }
      void settleOpeningSnapshot(ticket, rows, priorMax)
      return
    }
    if (type === 'read_cursors') {
      noteReadCursorList(parsed.cursors)
      return
    }
    if (type === 'read_cursor') {
      noteReadCursorFrame(parsed)
      return
    }
    if (type === 'resync') {
      void pullMessagesAfter(collabMaxSavedId(messages.value))
      return
    }
    if (type === 'socket_pong') {
      const latest = collabPrevId(parsed.latest_id)
      if (collabTranscriptBehind(messages.value, latest)) {
        void pullMessagesAfter(collabMaxSavedId(messages.value))
      }
      return
    }
    if (type === 'joined') {
      room.value = {
        sessionId: String(parsed.session_id || ''),
        code: String(parsed.code || roomCode() || ''),
        title: String(parsed.title || 'MindMate Collab'),
        visibility: String(parsed.visibility || 'organization'),
        ownerId: Number(parsed.owner_id || 0),
      }
      resumeToken.value = String(parsed.resume_token || '') || null
      replaceLocalFaces(parsed.faces)
      const sessionId = String(parsed.session_id || '')
      if (sessionId) {
        void loadSeminarHighlights(sessionId)
        void loadSeminarServerArtifacts(sessionId)
      }
      const faceChat = parsed.face_chat
      faceChatRoom.noteJoined(
        faceChat && typeof faceChat === 'object' ? (faceChat as Record<string, unknown>) : null
      )
      return
    }
    if (type === 'face_chat_status') {
      faceChatRoom.noteStatus(parsed)
      return
    }
    if (type === 'face_chat_live') {
      faceChatRoom.noteText(parsed)
      return
    }
    if (type === 'seminar_highlight') {
      const raw = parsed.highlight as SeminarHighlightRaw | undefined
      if (!raw || typeof raw !== 'object' || !raw.id) {
        return
      }
      const highlight = mapSeminarHighlight(raw)
      const action = parsed.action === 'cancel' ? 'cancel' : 'set'
      applyRemoteSeminarHighlight(action, highlight)
      const sessionId = room.value?.sessionId ?? ''
      const actorId = Number(parsed.actor_user_id || 0)
      const selfId = Number(authStore.user?.id || 0)
      if (sessionId && actorId > 0 && actorId !== selfId) {
        pushSeminarHighlightNotice(sessionId, {
          kind: action,
          ownMessage: false,
          authorName: String(parsed.actor_name || highlight.createdByName || highlight.authorName),
        })
      }
      return
    }
    if (type === 'user_joined') {
      const face = seminarFaceFromPayload(parsed)
      if (face) {
        addLocalFace(face)
      }
      return
    }
    if (type === 'user_left') {
      dropLocalFace(Number(parsed.user_id || 0))
      return
    }
    if (type === 'brief_updated') {
      const content = typeof parsed.content === 'string' ? parsed.content : ''
      if (content) {
        const next = patchSeminarBriefRows(
          messages.value,
          seminarFrameId(parsed.message_id),
          content
        )
        if (next) {
          messages.value = next
        }
      }
      const sessionId = room.value?.sessionId ?? ''
      if (sessionId) {
        void loadSeminarGroupRoster(sessionId)
      }
      return
    }
    if (type === 'user_message') {
      applyUserMessageFrame(parsed)
      return
    }
    if (type === 'mindmate_chain_of_thought') {
      if (authStore.user && parsed.show === true) {
        authStore.user.showChainOfThought = true
      } else if (authStore.user && parsed.show === false) {
        authStore.user.showChainOfThought = false
      }
      return
    }
    if (type === 'mindmate_failover') {
      turnSawBackup = true
      if (!backupNoticeShown) {
        backupNoticeShown = true
        notify.warningKey('mindmate.backupServerNotice', 12000)
      }
      return
    }
    if (type === 'ai_message_chunk') {
      appendAssistantChunk(String(parsed.content || ''))
      return
    }
    if (type === 'seminar_artifact') {
      const file = seminarArtifactFromPayload(parsed.file)
      if (file) {
        upsertSeminarServerArtifact(file)
      }
      return
    }
    if (type === 'seminar_file_renamed') {
      const file = seminarArtifactFromPayload(parsed.file)
      const sessionId = room.value?.sessionId ?? ''
      if (file) {
        if (file.artifact) {
          upsertSeminarServerArtifact(file)
        }
        applySeminarFileRename(file.id, file.filename)
        if (sessionId) {
          rememberSeminarBackgroundFile(sessionId, file)
        }
      }
      bumpSeminarFolderReload()
      return
    }
    if (type === 'seminar_minutes' || type === 'mindgraph_message') {
      const messageId = collabPrevId(parsed.id)
      if (messageId == null) {
        return
      }
      messages.value = insertMissingCollabMessages(messages.value, [
        {
          id: messageId,
          role: 'assistant',
          content: String(parsed.content || ''),
          created_at: collabFrameCreatedAt(parsed.created_at),
        },
      ])
      return
    }
    if (type === 'seminar_shelf') {
      const file = seminarArtifactFromPayload(parsed.file)
      bumpSeminarFolderReload()
      const destination =
        parsed.destination === 'resource'
          ? 'resource'
          : parsed.destination === 'removed'
            ? 'removed'
            : 'artifact'
      const shelf =
        parsed.shelf === 'resource' || parsed.shelf === 'artifact' ? parsed.shelf : undefined
      if (file && seminarShelfKeepsArtifact(destination, file, shelf)) {
        upsertSeminarServerArtifact(file)
      } else if (file) {
        dropSeminarServerArtifact(file.id)
      }
      const sessionId = room.value?.sessionId ?? ''
      if (file && sessionId) {
        pushSeminarHighlightNotice(sessionId, {
          kind: 'shelf',
          ownMessage: false,
          authorName: String(parsed.actor_name || ''),
          title: file.filename,
          destination,
          shelf,
        })
      }
      return
    }
    if (type === 'ai_message_end') {
      const messageId = parsed.id as number | undefined
      finalizeAssistant(
        String(parsed.content || ''),
        Boolean(parsed.aborted),
        messageId,
        collabPrevId(parsed.prev_id),
        collabFrameCreatedAt(parsed.created_at)
      )
      if (!turnSawBackup) {
        backupNoticeShown = false
      }
      turnSawBackup = false
      return
    }
    if (type === 'session_closing') {
      suppressReconnect.value = true
      shutdownPending.value = true
      connected.value = false
      connectionStatus.value = 'failed'
      releaseTranscriptLoad()
      notify.infoKey('mindmate.collabRoomClosing')
      return
    }
    if (type === 'error') {
      handleServerErrorFrame(parsed)
    }
  }

  function syncWsResumeProtocols(): void {
    wsProtocolList.length = 0
    const token = resumeToken.value?.trim()
    if (token) {
      wsProtocolList.push(`mg-resume.${token}`)
    }
  }

  function resetForRoomChange(): void {
    gapGeneration += 1
    backupNoticeShown = false
    turnSawBackup = false
    resumeToken.value = null
    wsUrl.value = ''
    wsProtocolList.length = 0
    messages.value = []
    hasOlder.value = false
    room.value = null
    openingSnapshotSeen = false
    releaseTranscriptLoad()
    clearStreamingAssistant()
    lastOptimisticSendContent = null
    pendingReconnectFailedNotify = false
    shutdownPending.value = false
    lastCloseCode = 1006
    connectionStatus.value = 'idle'
    clearLocalFaces()
    faceChatRoom.clear()
    resetReadCursors()
  }

  const localFaces = ref<SeminarFace[]>([])

  function publishSeminarFaces(): void {
    if (!isForegroundRoom()) {
      return
    }
    showSeminarFaces(localFaces.value)
  }

  function replaceLocalFaces(raw: unknown): void {
    localFaces.value = seminarFacesFromJoined(raw, currentSelfFace())
    publishSeminarFaces()
  }

  function addLocalFace(face: SeminarFace): void {
    localFaces.value = upsertSeminarFace(localFaces.value, face)
    publishSeminarFaces()
  }

  function dropLocalFace(userId: number): void {
    localFaces.value = removeSeminarFace(localFaces.value, userId)
    publishSeminarFaces()
  }

  function clearLocalFaces(): void {
    localFaces.value = []
    publishSeminarFaces()
  }

  function currentSelfFace(): SeminarFace | null {
    const user = authStore.user
    if (!user) {
      return null
    }
    const userId = Number(user.id)
    if (!Number.isFinite(userId) || userId <= 0) {
      return null
    }
    return {
      userId,
      name: user.username?.trim() || `User ${userId}`,
      avatar: user.avatar ?? null,
    }
  }

  function awaitingOpeningSnapshot(): boolean {
    return !openingSnapshotSeen
  }

  function startTranscriptLoad(): void {
    if (ownedTranscriptLoad != null && seminarTranscriptLoadToken() === ownedTranscriptLoad) {
      return
    }
    openingSnapshotSeen = false
    ownedTranscriptLoad = beginSeminarTranscriptLoad()
  }

  function releaseTranscriptLoad(issued?: number): void {
    if (ownedTranscriptLoad == null) {
      return
    }
    if (issued != null && ownedTranscriptLoad !== issued) {
      return
    }
    const ticket = ownedTranscriptLoad
    ownedTranscriptLoad = null
    finishSeminarTranscriptLoad(ticket)
  }

  async function settleOpeningSnapshot(
    issued: number,
    rows: MindmateSeminarMessage[],
    priorMax: number
  ): Promise<void> {
    try {
      if (disposed) {
        return
      }
      messages.value = mergeMindmateSeminarSnapshot(messages.value, rows)
      if (seminarTranscriptLoadToken() !== issued) {
        return
      }
      const backfillAfter = collabSnapshotBackfillAfterId(priorMax, rows)
      if (backfillAfter == null) {
        return
      }
      noteSeminarTranscriptProgress(rows.length, rows.length + SEMINAR_HISTORY_PAGE_LIMIT)
      await pullMessagesAfter(backfillAfter, true)
    } finally {
      releaseTranscriptLoad(issued)
    }
  }

  function connect() {
    const code = roomCode()
    if (!code) {
      return
    }
    disposed = false
    suppressReconnect.value = false
    pendingReconnectFailedNotify = false
    shutdownPending.value = false
    connectionStatus.value = 'connecting'
    openingSnapshotSeen = false
    syncWsResumeProtocols()
    refreshWsUrlForConnect()
    applySeedMessages()
    open()
  }

  function disconnect() {
    disposed = true
    gapGeneration += 1
    heartbeat.stop()
    releaseTranscriptLoad()
    clearStreamingAssistant()
    suppressReconnect.value = true
    close()
    connected.value = false
    if (connectionStatus.value !== 'failed') {
      connectionStatus.value = 'idle'
    }
    clearLocalFaces()
    faceChatRoom.clear()
  }

  async function postSeminarLine(
    content: string,
    kind: 'chat' | 'minutes',
    toMindmate: boolean
  ): Promise<void> {
    const sessionId = room.value?.sessionId
    if (!sessionId) {
      notify.warningKey('mindmate.collabNotConnected')
      return
    }
    let response: Response
    try {
      response = await authFetch(seminarMessagesUrl(sessionId), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          content,
          kind,
          to_mindmate: toMindmate,
        }),
      })
    } catch {
      notify.warningKey('mindmate.collabErrorUnknown')
      if (kind === 'chat' && lastOptimisticSendContent) {
        removeLastOptimisticUserMessage(lastOptimisticSendContent)
        lastOptimisticSendContent = null
      }
      return
    }
    if (!response.ok) {
      const data = (await response.json().catch(() => null)) as { detail?: string } | null
      const detail = typeof data?.detail === 'string' ? data.detail : ''
      const localeKey = mindmateSeminarWsErrorLocaleKey(detail)
      if (localeKey) {
        notify.warningKey(localeKey)
      } else {
        notify.warningKey('mindmate.collabErrorUnknown')
      }
      if (kind === 'chat' && lastOptimisticSendContent) {
        removeLastOptimisticUserMessage(lastOptimisticSendContent)
        lastOptimisticSendContent = null
      }
      return
    }
    const saved = (await response.json()) as {
      id?: number
      created_at?: string
      warning?: string
    }
    if (kind === 'chat' && typeof saved.id === 'number') {
      messages.value = messages.value.map((row) =>
        row.clientKey && row.content === content && row.id == null
          ? { ...row, id: saved.id, created_at: saved.created_at || row.created_at }
          : row
      )
    }
    if (kind === 'minutes' && typeof saved.id === 'number') {
      messages.value = insertMissingCollabMessages(messages.value, [
        {
          id: saved.id,
          role: 'assistant',
          content,
          created_at: saved.created_at,
        },
      ])
    }
    if (saved.warning) {
      const localeKey = mindmateSeminarWsErrorLocaleKey(saved.warning)
      if (localeKey) {
        notify.warningKey(localeKey)
      }
    }
  }

  function sendSeminarMinutes(content: string): Promise<void> {
    const trimmed = content.trim()
    const sessionId = room.value?.sessionId
    if (!trimmed || !sessionId) {
      if (!sessionId) {
        notify.warningKey('mindmate.collabNotConnected')
      }
      return Promise.resolve()
    }
    return postSeminarLine(trimmed, 'minutes', false)
  }

  function sendSeminarMessage(
    content: string,
    sendOptions?: { toMindmate?: boolean; ignoreStreaming?: boolean }
  ): Promise<void> {
    const trimmed = content.trim()
    if (
      !trimmed ||
      (!sendOptions?.ignoreStreaming && isStreaming.value) ||
      !room.value?.sessionId
    ) {
      if (!room.value?.sessionId) {
        notify.warningKey('mindmate.collabNotConnected')
      }
      return Promise.resolve()
    }
    lastOptimisticSendContent = trimmed
    const clientKey = `local-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`
    messages.value = [
      ...messages.value,
      {
        role: 'user',
        content: trimmed,
        sender_user_id: Number(authStore.user?.id) || null,
        username: authStore.user?.username ?? null,
        clientKey,
        created_at: new Date().toISOString(),
      },
    ]
    return postSeminarLine(trimmed, 'chat', Boolean(sendOptions?.toMindmate))
  }

  function retryConnection(): void {
    if (!roomCode()) {
      return
    }
    releaseTranscriptLoad()
    startTranscriptLoad()
    disposed = false
    suppressReconnect.value = false
    pendingReconnectFailedNotify = false
    shutdownPending.value = false
    connectionStatus.value = 'connecting'
    syncWsResumeProtocols()
    refreshWsUrlForConnect()
    open()
  }

  const isHost = computed(() => room.value?.ownerId === Number(authStore.user?.id))

  const canSend = computed(() => Boolean(room.value?.sessionId) && !isStreaming.value)

  const canRetryConnection = computed(
    () => connectionStatus.value === 'failed' && !shutdownPending.value
  )

  return {
    messages,
    hasOlder,
    room,
    connected,
    connectionStatus,
    isStreaming,
    isHost,
    canSend,
    canRetryConnection,
    connect,
    disconnect,
    sendSeminarMessage,
    sendSeminarMinutes,
    replaceMessageContent,
    seedRoom,
    loadOlderMessages,
    resetForRoomChange,
    retryConnection,
    startTranscriptLoad,
    releaseTranscriptLoad,
    awaitingOpeningSnapshot,
    readCursors,
    publishSeminarFaces,
    publishSeminarFaceChat: faceChatRoom.publish,
  }
}

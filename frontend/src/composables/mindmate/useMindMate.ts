/**
 * useMindMate - Composable for AI assistant conversation
 *
 * Handles:
 * - SSE streaming for AI responses
 * - Conversation management (userId, conversationId)
 * - Message state (user/assistant messages)
 * - Panel integration via EventBus
 * - Message markdown (see `MessageBubble` + `renderRichMarkdownHtml`)
 *
 * Conversation history list is managed by useMindMateStore (Pinia).
 * This composable handles messages for a single conversation.
 *
 * Migrated from archive/static/js/managers/mindmate-manager.js
 */
import { computed, onActivated, onUnmounted, ref, shallowRef, watch } from 'vue'

import { useQueryClient } from '@tanstack/vue-query'

import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import { notify } from '@/composables/core/notifications'
import { useLanguage } from '@/composables/core/useLanguage'
import { useAuthStore, useMindMateStore } from '@/stores'
import type { ModelLoadPhase } from '@/stores/llmResults'
import type {
  DifyHistoryMessage,
  FeedbackRating,
  MindMateFile,
  MindMateMessage,
} from '@/stores/mindmateActiveThread'
import {
  mapDifyMessagesToMindMate,
  shouldApplyDifyHistory,
  threadSnapshotForRestore,
} from '@/stores/mindmateActiveThread'
import {
  appendDifyConversationRouteQuery,
  buildDifyConversationRouteSearchParams,
} from '@/utils/difyConversationRoute'
import { consumeSseDataLines } from '@/utils/mindMateSseStream'
import {
  difyUploadMaxBytes,
  isDifyGatewayUploadableFile,
  isMindmateBlockedDocUpload,
  isMindmateComposerUploadableFile,
  parseDifyUploadErrorDetail,
  resolveDifyChatFileType,
  resolveMindMateUploadFilename,
} from '@/utils/mindmateComposerUpload'
import {
  queueMindmateDiagramPreviewPersist,
  queueMindmateDiagramPreviewsForMessages,
} from '@/utils/mindmateDiagramPreviewPersist'
import { mindmateDifyUserIdFromSession } from '@/utils/mindmateDifyUserId'
import { displayMindmateUserQueryForUi } from '@/utils/mindmateExtensionPageContext'
import { hideMindmateTurn, withoutHiddenMindmateMessages } from '@/utils/mindmateHiddenMessages'
import { stripHomeLibraryHandoff } from '@/utils/mindmateHomeLibraryHandoff'
import { collectMindmatePairIds } from '@/utils/mindmateSharePairs'
import {
  type MindmateStreamNoticeOptions,
  mindmateStreamNoticeKey,
} from '@/utils/mindmateStreamErrorNotice'
import {
  TEACHING_INSTRUCTION_KIND,
  isTeachingDesignReply,
  isTeachingInstructionOutputs,
} from '@/utils/mindmateTeachingDesignFlag'

import { eventBus } from '../core/useEventBus'
import { difyKeys, useAppParameters, useGenerateTitle } from '../queries'
import {
  mindMateLoadPhaseOnAbort,
  mindMateLoadPhaseOnComplete,
  mindMateLoadPhaseOnError,
  mindMateLoadPhaseOnFirstToken,
  mindMateLoadPhaseOnSendStart,
  mindMateLoadPhaseOnStreamOpen,
} from './mindMateLoadPhase'

// ============================================================================
// Types
// ============================================================================

export type { FeedbackRating, MindMateFile, MindMateMessage } from '@/stores/mindmateActiveThread'

export interface MindMateConversation {
  id: string
  name: string
  created_at: number
  updated_at: number
}

export interface MindMateOptions {
  ownerId?: string
  onMessageChunk?: (chunk: string) => void
  onMessageComplete?: () => void
  onError?: (error: string) => void
  onTitleChanged?: (title: string, oldTitle?: string) => void
}

export type MindMateState = 'idle' | 'loading' | 'streaming' | 'error'

interface SSEData {
  event: string
  answer?: string
  conversation_id?: string
  message_id?: string // Dify message ID for feedback
  error?: string
  error_type?: string
  message?: string
  // message_file event fields
  id?: string
  type?: string
  url?: string
  belongs_to?: string
  // workflow event fields
  workflow_run_id?: string
  task_id?: string
  data?: Record<string, unknown>
  reply_kind?: string
  export_word_template?: boolean
  show?: boolean
}

type DifyMessage = DifyHistoryMessage

export function useMindMate(options: MindMateOptions = {}) {
  const {
    ownerId = `MindMate_${Date.now()}`,
    onMessageChunk,
    onMessageComplete,
    onError,
    onTitleChanged,
  } = options

  // =========================================================================
  // Stores
  // =========================================================================

  const authStore = useAuthStore()
  const mindMateStore = useMindMateStore()
  const queryClient = useQueryClient()
  const { t, promptLanguage } = useLanguage()

  // =========================================================================
  // Vue Query
  // =========================================================================

  // Fetch app parameters (opening statement, suggested questions)
  const { data: appParams } = useAppParameters()
  const { mutate: generateTitle } = useGenerateTitle()

  // =========================================================================
  // State (local to this composable instance)
  // =========================================================================

  const state = ref<MindMateState>('idle')
  const messages = ref<MindMateMessage[]>([])
  const conversationId = ref<string | null>(null)
  const diagramSessionId = ref<string | null>(null)
  const hasGreeted = ref(false)

  // Streaming state
  const streamingBuffer = ref('')
  const currentStreamingId = ref<string | null>(null)
  const abortController = ref<AbortController | null>(null)
  let streamGeneration = 0
  let activeTurnSettled = false
  let receivedAssistantText = false
  // Shown once while chat stays on 备用服务器; cleared after a stream that is back on 主服务器.
  let backupNoticeShown = false
  let streamSawBackup = false

  // File upload state
  const pendingFiles = ref<MindMateFile[]>([])
  const isUploading = ref(false)

  // History loading state (distinct from isLoading which is for AI response)
  const isLoadingHistory = ref(false)

  const isRestoringThread = ref(false)
  const isLoadingFromServer = ref(false)
  const disposed = ref(false)

  // User ID - derived from authenticated user
  const userId = shallowRef(getDifyUserId())

  // =========================================================================
  // Computed (proxied from store for convenience)
  // =========================================================================

  const isStreaming = computed(() => state.value === 'streaming')
  const isLoading = computed(() => state.value === 'loading')
  const loadPhase = computed(() => mindMateStore.loadPhase)
  const isGenerating = computed(() => mindMateStore.isGenerating)

  function applyLoadPhase(phase: ModelLoadPhase): void {
    mindMateStore.setLoadPhase(phase)
  }

  function beginAssistantStreaming(): void {
    if (mindMateStore.loadPhase === 'streaming') {
      return
    }
    applyLoadPhase(mindMateLoadPhaseOnFirstToken())
    state.value = 'streaming'
  }

  function isActiveStreamGeneration(generation: number): boolean {
    return generation === streamGeneration
  }

  function finalizeStreamSuccess(generation: number): void {
    if (!isActiveStreamGeneration(generation)) {
      return
    }
    if (currentStreamingId.value) {
      const finalContent = stripHomeLibraryHandoff(streamingBuffer.value)
      updateMessage(currentStreamingId.value, finalContent, false)
      queueMindmateDiagramPreviewPersist(finalContent)
    }
    state.value = 'idle'
    applyLoadPhase(mindMateLoadPhaseOnComplete())
    currentStreamingId.value = null
    streamingBuffer.value = ''
    abortController.value = null
    eventBus.emit('mindmate:message_completed', {
      conversationId: conversationId.value ?? undefined,
    })
    onMessageComplete?.()
  }

  function finalizeStreamAbort(generation: number): void {
    if (!isActiveStreamGeneration(generation)) {
      return
    }
    if (currentStreamingId.value) {
      const finalContent = stripHomeLibraryHandoff(streamingBuffer.value)
      updateMessage(currentStreamingId.value, finalContent, false)
      queueMindmateDiagramPreviewPersist(finalContent)
    }
    state.value = 'idle'
    applyLoadPhase(mindMateLoadPhaseOnAbort())
    currentStreamingId.value = null
    streamingBuffer.value = ''
    abortController.value = null
  }

  function failActiveStream(generation: number, errorMsg: string, notifyUser: boolean): void {
    if (!isActiveStreamGeneration(generation)) {
      return
    }
    const partial = stripHomeLibraryHandoff(streamingBuffer.value)
    if (currentStreamingId.value) {
      updateMessage(currentStreamingId.value, partial || errorMsg, false)
    } else {
      addMessage('assistant', errorMsg)
    }
    state.value = 'error'
    applyLoadPhase(mindMateLoadPhaseOnError())
    currentStreamingId.value = null
    streamingBuffer.value = ''
    abortController.value = null
    eventBus.emit('mindmate:error', { error: errorMsg })
    if (notifyUser) {
      onError?.(errorMsg)
    }
  }

  function streamFailureText(
    raw: string | undefined,
    errorType: string | undefined,
    options: Partial<MindmateStreamNoticeOptions> = {}
  ): string {
    const key = mindmateStreamNoticeKey(raw, errorType, {
      onBackup: options.onBackup ?? streamSawBackup,
      hasPartial: options.hasPartial ?? receivedAssistantText,
      emptyStream: options.emptyStream ?? false,
      httpStatus: options.httpStatus,
    })
    if (key) {
      return String(t(key))
    }
    const text = (raw ?? '').trim()
    return text || String(t('mindmate.serviceRetry'))
  }
  const hasMessages = computed(() => messages.value.length > 0)
  const lastMessage = computed(() => messages.value[messages.value.length - 1] || null)

  // Proxy store state for backward compatibility
  const conversations = computed(() => mindMateStore.conversations)
  const conversationTitle = computed(() => mindMateStore.conversationTitle)
  const isLoadingConversations = computed(() => mindMateStore.isLoadingConversations)
  const messageCount = computed(() => mindMateStore.messageCount)

  // =========================================================================
  // Helpers
  // =========================================================================

  function getDifyUserId(): string {
    if (authStore.user?.id) {
      return mindmateDifyUserIdFromSession(
        authStore.user.id,
        authStore.user.phone,
        authStore.mindmateDifyUserPrefix
      )
    }
    let id = localStorage.getItem('mindgraph_guest_id')
    if (!id) {
      id = `guest_${Date.now()}_${Math.random().toString(36).substring(2, 11)}`
      localStorage.setItem('mindgraph_guest_id', id)
    }
    return id
  }

  function uploadDifyUserId(): string {
    const openId = conversationId.value
    if (openId) {
      const owner = mindMateStore.getConversationRoute(openId).difyUser?.trim()
      if (owner && !owner.startsWith('mindbot_') && !owner.includes('mindmate_seminar_')) {
        return owner
      }
    }
    return userId.value
  }

  // Watch for auth changes and update userId
  watch(
    () => [authStore.user?.id, authStore.user?.phone, authStore.mindmateDifyUserPrefix] as const,
    () => {
      userId.value = getDifyUserId()
    }
  )

  function generateMessageId(): string {
    return `msg_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`
  }

  function resolveThreadConversationId(): string | null {
    return (
      conversationId.value ??
      mindMateStore.currentConversationId ??
      mindMateStore.activeThreadConversationId
    )
  }

  function syncActiveThreadToStore(options: { force?: boolean } = {}): void {
    if (!options.force) {
      if (isRestoringThread.value || isLoadingFromServer.value) {
        return
      }
    }
    const convId = resolveThreadConversationId()
    if (!convId) {
      if (messages.value.length === 0) {
        mindMateStore.clearActiveThread()
      }
      return
    }
    mindMateStore.setActiveThread(convId, messages.value, hasGreeted.value)
  }

  function resolveActiveThreadSnapshot(preferredConvId?: string | null) {
    return (
      (preferredConvId ? mindMateStore.getActiveThread(preferredConvId) : null) ??
      mindMateStore.getActiveThread()
    )
  }

  function restoreActiveThread(): boolean {
    const snapshot = threadSnapshotForRestore(mindMateStore.currentConversationId, (convId) =>
      mindMateStore.getActiveThread(convId)
    )
    if (!snapshot) {
      return false
    }

    isRestoringThread.value = true
    messages.value = withoutHiddenMindmateMessages(
      snapshot.conversationId,
      structuredClone(snapshot.messages)
    )
    conversationId.value = snapshot.conversationId
    hasGreeted.value = snapshot.hasGreeted
    isRestoringThread.value = false
    queueMindmateDiagramPreviewsForMessages(messages.value)

    if (mindMateStore.currentConversationId !== snapshot.conversationId) {
      mindMateStore.setCurrentConversation(snapshot.conversationId)
    }
    return true
  }

  watch(messages, () => syncActiveThreadToStore(), { deep: true })

  function addMessage(role: MindMateMessage['role'], content: string, isStreaming = false): string {
    const id = generateMessageId()
    messages.value.push({
      id,
      role,
      content,
      timestamp: Date.now(),
      isStreaming,
    })
    return id
  }

  function applyTeachingInstructionFlag(messageId: string | null): void {
    if (!messageId) {
      const last = [...messages.value].reverse().find((item) => item.role === 'assistant')
      if (!last) {
        return
      }
      messageId = last.id
    }
    const index = messages.value.findIndex((item) => item.id === messageId)
    if (index === -1) {
      return
    }
    const current = messages.value[index]
    messages.value[index] = {
      ...current,
      exportWordTemplate: true,
      replyKind: TEACHING_INSTRUCTION_KIND,
    }
  }

  function updateMessage(
    id: string,
    content: string,
    isStreaming = false,
    difyMessageId?: string
  ): void {
    const index = messages.value.findIndex((m) => m.id === id)
    if (index !== -1) {
      const current = messages.value[index]
      const flagged = current.exportWordTemplate || isTeachingDesignReply(content)
      // Replace the object to ensure Vue reactivity triggers properly
      messages.value[index] = {
        ...current,
        content,
        isStreaming,
        ...(difyMessageId && { difyMessageId }),
        ...(flagged ? { exportWordTemplate: true, replyKind: TEACHING_INSTRUCTION_KIND } : {}),
      }
    }
  }

  // =========================================================================
  // File Upload
  // =========================================================================

  async function uploadFile(
    file: File,
    options: { allowDocuments?: boolean } = {}
  ): Promise<MindMateFile | null> {
    // Composer paperclip: images + Word (.docx)/PDF/PPT. Showcase may send other Dify docs.
    // Legacy .doc is refused on every MindMate upload, including Showcase attach.
    const allowDocuments = options.allowDocuments === true
    if (await isMindmateBlockedDocUpload(file)) {
      const errorMsg = String(t('mindmate.input.docNotSupported'))
      eventBus.emit('mindmate:error', { error: errorMsg })
      onError?.(errorMsg)
      return null
    }
    const allowed = allowDocuments
      ? isDifyGatewayUploadableFile(file)
      : isMindmateComposerUploadableFile(file)
    if (!allowed) {
      const errorMsg = allowDocuments
        ? 'Unsupported file type for MindMate'
        : String(t('mindmate.input.unsupportedFile'))
      eventBus.emit('mindmate:error', { error: errorMsg })
      onError?.(errorMsg)
      return null
    }

    const maxBytes = difyUploadMaxBytes(file.name)
    if (file.size > maxBytes) {
      const limit = String(Math.round(maxBytes / 1024 / 1024))
      const errorMsg = String(t('mindmate.input.fileTooLarge', { limit }))
      eventBus.emit('mindmate:error', { error: errorMsg })
      onError?.(errorMsg)
      return null
    }

    isUploading.value = true

    try {
      const formData = new FormData()
      formData.append('file', file)
      formData.append('user_id', uploadDifyUserId())

      // Use fetch with credentials (token in httpOnly cookie)
      const response = await fetch('/api/dify/files/upload', {
        method: 'POST',
        credentials: 'same-origin',
        body: formData,
      })

      if (!response.ok) {
        // Handle token expiration - show login modal
        if (response.status === 401) {
          authStore.handleTokenExpired('您的登录已过期，请重新登录后上传文件')
          throw new Error('Session expired')
        }
        const error = await response.json().catch(() => ({ detail: 'Upload failed' }))
        throw new Error(parseDifyUploadErrorDetail(error))
      }

      const result = await response.json()
      const data = result.data

      // Validate response data exists
      if (!data || !data.id) {
        throw new Error('Invalid response from file upload API')
      }

      const filename = resolveMindMateUploadFilename(data.name, file.name)
      const mimeType = data.mime_type || file.type
      const fileType = resolveDifyChatFileType(data.type, mimeType, filename)
      const uploadedFile: MindMateFile = {
        id: data.id,
        name: filename,
        type: fileType,
        size: data.size || file.size,
        extension: data.extension || filename.split('.').pop() || '',
        mime_type: mimeType,
        preview_url: fileType === 'image' ? URL.createObjectURL(file) : undefined,
      }

      pendingFiles.value.push(uploadedFile)
      eventBus.emit('mindmate:file_uploaded', { file: uploadedFile })

      return uploadedFile
    } catch (error) {
      const errorMsg = error instanceof Error ? error.message : 'File upload failed'
      eventBus.emit('mindmate:error', { error: errorMsg })
      onError?.(errorMsg)
      return null
    } finally {
      isUploading.value = false
    }
  }

  function removeFile(fileId: string): void {
    const file = pendingFiles.value.find((f) => f.id === fileId)
    if (file?.preview_url) {
      URL.revokeObjectURL(file.preview_url)
    }
    pendingFiles.value = pendingFiles.value.filter((f) => f.id !== fileId)
  }

  function clearPendingFiles(): void {
    pendingFiles.value.forEach((f) => {
      if (f.preview_url) URL.revokeObjectURL(f.preview_url)
    })
    pendingFiles.value = []
  }

  // =========================================================================
  // SSE Streaming
  // =========================================================================

  async function sendMessage(
    message: string,
    showUserMessage = true,
    inputs?: Record<string, string>
  ): Promise<void> {
    if (!message.trim() && pendingFiles.value.length === 0) return

    // Cancel any ongoing stream
    if (abortController.value) {
      abortController.value.abort()
    }

    streamGeneration += 1
    const activeGeneration = streamGeneration
    streamSawBackup = false
    activeTurnSettled = false
    receivedAssistantText = false

    // Create new abort controller
    abortController.value = new AbortController()

    // Capture files to send
    const filesToSend = [...pendingFiles.value]

    // Add user message with files
    if (showUserMessage) {
      const msgId = addMessage('user', message)
      const msg = messages.value.find((m) => m.id === msgId)
      if (msg && filesToSend.length > 0) {
        msg.files = filesToSend
      }
      // Track user message for title generation (via store)
      mindMateStore.trackMessage(displayMindmateUserQueryForUi(message), filesToSend)
    }

    // Clear message cache for this conversation (new message invalidates cache)
    // Note: Re-prefetch happens after stream completes (in message_end handler)
    if (conversationId.value) {
      mindMateStore.clearMessageCache(conversationId.value)
    }

    // Clear pending files
    pendingFiles.value = []

    state.value = 'loading'
    applyLoadPhase(mindMateLoadPhaseOnSendStart())
    streamingBuffer.value = ''
    currentStreamingId.value = null

    // Emit event
    eventBus.emit('mindmate:message_sending', { message, files: filesToSend })

    try {
      // Build request with files
      const requestBody: Record<string, unknown> = {
        message: message || (filesToSend.length > 0 ? 'Please analyze this file.' : ''),
        user_id: userId.value,
        conversation_id: conversationId.value,
      }
      const outputLanguage = String(promptLanguage.value || '').trim()
      if (outputLanguage) {
        requestBody.language = outputLanguage
      }
      if (conversationId.value) {
        const route = mindMateStore.getConversationRoute(conversationId.value)
        if (typeof route.server === 'number' && route.server >= 1) {
          requestBody.server = route.server
        }
        const owner = route.difyUser?.trim()
        if (owner) {
          requestBody.dify_user = owner
        }
      }

      // Add files in Dify format
      if (filesToSend.length > 0) {
        requestBody.files = filesToSend.map((f) => ({
          type: f.type,
          transfer_method: 'local_file',
          upload_file_id: f.id,
        }))
      }
      if (inputs && Object.keys(inputs).length > 0) {
        requestBody.inputs = inputs
      }

      // Use fetch with credentials (token in httpOnly cookie)
      const response = await fetch('/api/ai_assistant/stream', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(requestBody),
        signal: abortController.value.signal,
      })

      if (!response.ok) {
        // Handle token expiration - show login modal
        if (response.status === 401) {
          authStore.handleTokenExpired('您的登录已过期，请重新登录后继续使用MindMate')
          throw new Error('Session expired')
        }
        let detail = ''
        try {
          const body = (await response.json()) as { detail?: unknown }
          if (typeof body.detail === 'string') {
            detail = body.detail
          }
        } catch {
          detail = ''
        }
        const httpError = new Error(detail) as Error & { httpStatus?: number }
        httpError.httpStatus = response.status
        throw httpError
      }

      const reader = response.body?.getReader()
      if (!reader) {
        throw new Error('No response body')
      }

      applyLoadPhase(mindMateLoadPhaseOnStreamOpen())

      // Placeholder bubble while waiting for first token (state stays loading until then)
      currentStreamingId.value = addMessage('assistant', '', true)

      await consumeSseDataLines(
        reader,
        (payload) => handleStreamEvent(payload as unknown as SSEData, activeGeneration),
        abortController.value.signal
      )

      if (isActiveStreamGeneration(activeGeneration) && !streamSawBackup) {
        backupNoticeShown = false
      }

      if (
        isActiveStreamGeneration(activeGeneration) &&
        loadPhase.value !== 'error' &&
        loadPhase.value !== 'idle'
      ) {
        if (!activeTurnSettled && !receivedAssistantText) {
          failActiveStream(
            activeGeneration,
            streamFailureText(undefined, undefined, { emptyStream: true }),
            true
          )
        } else {
          finalizeStreamSuccess(activeGeneration)
        }
      }
    } catch (error) {
      // Ignore abort errors (user cancelled / stopGeneration already reset UI)
      if (error instanceof Error && error.name === 'AbortError') {
        if (isActiveStreamGeneration(activeGeneration)) {
          finalizeStreamAbort(activeGeneration)
        }
        return
      }
      if (error instanceof Error && error.message === 'Session expired') {
        if (isActiveStreamGeneration(activeGeneration)) {
          finalizeStreamAbort(activeGeneration)
        }
        return
      }
      if (activeTurnSettled) {
        finalizeStreamSuccess(activeGeneration)
        return
      }

      const errorMsg = error instanceof Error ? error.message : undefined
      const httpStatus =
        error instanceof Error ? (error as Error & { httpStatus?: number }).httpStatus : undefined
      failActiveStream(
        activeGeneration,
        streamFailureText(errorMsg, undefined, { httpStatus }),
        true
      )
    }
  }

  function stopGeneration(): void {
    if (loadPhase.value === 'idle' && state.value === 'idle' && !abortController.value) {
      return
    }

    streamGeneration += 1

    if (currentStreamingId.value) {
      updateMessage(currentStreamingId.value, stripHomeLibraryHandoff(streamingBuffer.value), false)
    }

    applyLoadPhase(mindMateLoadPhaseOnComplete())
    state.value = 'idle'
    streamingBuffer.value = ''
    currentStreamingId.value = null

    const controller = abortController.value
    abortController.value = null
    if (controller) {
      controller.abort()
    }
  }

  function regenerateMessage(messageId: string, inputs?: Record<string, string>): void {
    // Find the user message before this assistant message
    const msgIndex = messages.value.findIndex((m) => m.id === messageId)
    if (msgIndex <= 0) return

    // Find the previous user message
    let userMsgIndex = -1
    for (let i = msgIndex - 1; i >= 0; i--) {
      if (messages.value[i].role === 'user') {
        userMsgIndex = i
        break
      }
    }

    if (userMsgIndex === -1) return

    // Remove this assistant message and any after it
    messages.value = messages.value.slice(0, msgIndex)

    // Resend the user message
    const userMessage = displayMindmateUserQueryForUi(messages.value[userMsgIndex].content)
    sendMessage(userMessage, false, inputs)
  }

  function deleteAssistantTurns(messageIds: readonly string[]): void {
    const localIds = collectMindmatePairIds(messages.value, messageIds)
    if (localIds.length === 0) {
      return
    }
    const hidden = new Set(localIds)
    if (messages.value.some((message) => hidden.has(message.id) && message.isStreaming)) {
      return
    }
    const difyMessageIds = messages.value
      .filter((message) => hidden.has(message.id) && message.difyMessageId)
      .map((message) => message.difyMessageId as string)
    hideMindmateTurn(conversationId.value, {
      localIds,
      difyMessageIds,
    })
    messages.value = messages.value.filter((message) => !hidden.has(message.id))
  }

  function deleteAssistantTurn(messageId: string): void {
    deleteAssistantTurns([messageId])
  }

  async function submitFeedback(localMessageId: string, rating: FeedbackRating): Promise<boolean> {
    // Find the message to get its Dify message ID
    const msg = messages.value.find((m) => m.id === localMessageId)
    if (!msg?.difyMessageId) {
      console.warn('[MindMate] Cannot submit feedback: no Dify message ID')
      return false
    }

    try {
      const route =
        conversationId.value != null ? mindMateStore.getConversationRoute(conversationId.value) : {}
      const response = await fetch(
        appendDifyConversationRouteQuery(`/api/dify/messages/${msg.difyMessageId}/feedback`, route),
        {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ rating }),
        }
      )

      // Handle token expiration
      if (response.status === 401) {
        authStore.handleTokenExpired('您的登录已过期，请重新登录')
        return false
      }

      if (response.ok) {
        // Update local message state
        msg.feedback = rating
        eventBus.emit('mindmate:feedback_submitted', {
          messageId: localMessageId,
          difyMessageId: msg.difyMessageId,
          rating,
        })
        return true
      }

      return false
    } catch (error) {
      console.error('[MindMate] Failed to submit feedback:', error)
      return false
    }
  }

  function handleStreamEvent(data: SSEData, generation: number): boolean {
    if (!isActiveStreamGeneration(generation)) {
      return false
    }

    switch (data.event) {
      case 'message':
        if (data.answer) {
          receivedAssistantText = true
          beginAssistantStreaming()

          streamingBuffer.value += data.answer
          const visibleChunk = stripHomeLibraryHandoff(streamingBuffer.value)

          if (currentStreamingId.value) {
            updateMessage(currentStreamingId.value, visibleChunk, true)
          }

          eventBus.emit('mindmate:message_chunk', { chunk: data.answer })
          onMessageChunk?.(data.answer)
        }

        // Save conversation ID and add to history immediately (first message creates conversation)
        if (data.conversation_id && !conversationId.value) {
          conversationId.value = data.conversation_id
          mindMateStore.setCurrentConversation(data.conversation_id)

          // Optimistic update: Add new conversation to Vue Query cache
          const now = Math.floor(Date.now() / 1000) // Use seconds like Dify
          const webDifyUser = getDifyUserId()
          const newConv = {
            id: data.conversation_id,
            name: mindMateStore.conversationTitle,
            created_at: now,
            updated_at: now,
            channel: 'web' as const,
            dify_user: webDifyUser,
            server: streamSawBackup ? 2 : 1,
          }

          // Update conversations cache optimistically
          queryClient.setQueryData(
            difyKeys.conversations(),
            (old: MindMateConversation[] | undefined) => {
              if (!old) return [newConv]
              return [newConv, ...old]
            }
          )

          // Also update store for backward compatibility
          mindMateStore.addConversation(newConv)
        }
        break

      case 'message_end':
        activeTurnSettled = true
        if (currentStreamingId.value) {
          const finalContent = stripHomeLibraryHandoff(streamingBuffer.value)
          // Capture the Dify message ID for feedback functionality
          updateMessage(currentStreamingId.value, finalContent, false, data.message_id)
          queueMindmateDiagramPreviewPersist(finalContent)
        }

        // Update conversation ID if needed (conversation was already added in 'message' event)
        if (data.conversation_id && !conversationId.value) {
          conversationId.value = data.conversation_id
          mindMateStore.setCurrentConversation(data.conversation_id)
        }

        streamingBuffer.value = ''
        currentStreamingId.value = null

        // Fetch Dify's auto-generated title after second message (with 1-second delay)
        if (mindMateStore.messageCount === 2 && conversationId.value) {
          const convId = conversationId.value
          setTimeout(() => {
            generateTitle({
              convId,
              ...mindMateStore.getConversationRoute(convId),
            })
          }, 1000)
        }
        break

      case 'thinking_coins':
        applyThinkingCoinMutation(
          extractThinkingCoinsFooter(data as unknown as Record<string, unknown>)
        )
        break

      case 'mindmate_chain_of_thought':
        if (authStore.user && data.show === true) {
          authStore.user.showChainOfThought = true
        } else if (authStore.user && data.show === false) {
          authStore.user.showChainOfThought = false
        }
        break

      case 'mindmate_failover':
        streamSawBackup = true
        if (!backupNoticeShown) {
          backupNoticeShown = true
          notify.warningKey('mindmate.backupServerNotice', 12000)
        }
        break

      case 'mindmate_meta':
        if (data.reply_kind === TEACHING_INSTRUCTION_KIND || data.export_word_template === true) {
          applyTeachingInstructionFlag(currentStreamingId.value)
        }
        break

      case 'message_replace':
        // Replace entire message content (used by Dify for content edits)
        if (data.answer && currentStreamingId.value) {
          receivedAssistantText = true
          beginAssistantStreaming()
          streamingBuffer.value = data.answer
          updateMessage(
            currentStreamingId.value,
            stripHomeLibraryHandoff(streamingBuffer.value),
            true
          )
        }
        break

      case 'message_file':
        // File output from AI (images, documents generated by AI)
        eventBus.emit('mindmate:file_received', {
          id: data.id,
          type: data.type,
          url: data.url,
          belongs_to: data.belongs_to,
        })
        break

      case 'workflow_started':
      case 'node_started':
      case 'node_finished':
      case 'workflow_finished':
        // Workflow status events - emit for potential UI updates
        eventBus.emit('mindmate:workflow_event', {
          event: data.event,
          workflow_run_id: data.workflow_run_id,
          task_id: data.task_id,
          data: data.data,
        })
        if (
          data.event === 'workflow_finished' &&
          isTeachingInstructionOutputs(
            data.data && typeof data.data === 'object'
              ? (data.data as { outputs?: unknown }).outputs
              : undefined
          )
        ) {
          applyTeachingInstructionFlag(currentStreamingId.value)
        }
        break

      case 'tts_message':
        // TTS audio chunk - emit for audio playback
        eventBus.emit('mindmate:tts_chunk', { data: data.data })
        break

      case 'tts_message_end':
        // TTS complete
        eventBus.emit('mindmate:tts_complete', {})
        break

      case 'ping':
        // Keepalive - ignore
        break

      case 'error': {
        const errorType = typeof data.error_type === 'string' ? data.error_type : undefined
        const raw = data.message || data.error
        const errorMsg = streamFailureText(raw, errorType)
        eventBus.emit('mindmate:stream_error', {
          error: typeof data.error === 'string' ? data.error : undefined,
          error_type: errorType,
          message: errorMsg,
        })
        failActiveStream(generation, errorMsg, errorType !== 'thinking_coin_insufficient')
        return false
      }

      default:
        break
    }

    return true
  }

  // =========================================================================
  // Conversation Management
  // =========================================================================

  async function sendGreeting(): Promise<void> {
    if (hasGreeted.value) return

    hasGreeted.value = true

    // Use cached app parameters from Vue Query
    // Watch for data in case it loads asynchronously
    const unwatch = watch(
      () => appParams.value,
      (params) => {
        if (params) {
          // Use opening_statement if configured
          if (params.opening_statement) {
            addMessage('assistant', params.opening_statement)

            // Store suggested questions if available
            if (params.suggested_questions && params.suggested_questions.length > 0) {
              eventBus.emit('mindmate:suggested_questions', {
                questions: params.suggested_questions,
              })
            }
          }
          // Stop watching once we have the data
          unwatch()
        }
      },
      { immediate: true }
    )
  }

  function startNewSession(sessionId: string): void {
    // Diagram canvas session id only — do not clear Pinia chat thread (MindMate ↔ canvas nav).
    if (diagramSessionId.value !== sessionId) {
      stopGeneration()
      diagramSessionId.value = sessionId
    }
  }

  function clearMessages(): void {
    messages.value = []
    streamingBuffer.value = ''
    currentStreamingId.value = null
    state.value = 'idle'
    applyLoadPhase(mindMateLoadPhaseOnComplete())
  }

  function resetConversation(): void {
    conversationId.value = null
    hasGreeted.value = false
    clearMessages()
  }

  // =========================================================================
  // Conversation History - Delegated to Store
  // =========================================================================

  /**
   * Fetch conversations from API (via Vue Query refetch)
   */
  async function fetchConversations(): Promise<void> {
    await queryClient.invalidateQueries({ queryKey: difyKeys.conversations() })
  }

  /**
   * Fetch messages for a conversation (shared by blocking load and background revalidate).
   */
  async function fetchDifyConversationMessages(convId: string): Promise<DifyHistoryMessage[]> {
    const route = mindMateStore.getConversationRoute(convId)
    return queryClient.fetchQuery({
      queryKey: difyKeys.messages(
        convId,
        route.difyUser,
        route.server,
        route.mindbotConfigId ?? undefined
      ),
      queryFn: async () => {
        const params = buildDifyConversationRouteSearchParams(
          route,
          new URLSearchParams({ limit: '100' })
        )
        const response = await fetch(
          `/api/dify/conversations/${convId}/messages?${params.toString()}`,
          {
            credentials: 'same-origin',
          }
        )

        if (!response.ok) {
          if (response.status === 401) {
            authStore.handleTokenExpired('您的登录已过期，请重新登录后查看对话历史')
            throw new Error('Session expired')
          }
          throw new Error('Failed to fetch conversation messages')
        }

        const result = await response.json()
        const rows: DifyMessage[] = result.data || []
        return rows.sort((a, b) => a.created_at - b.created_at)
      },
    })
  }

  function applyMappedMessages(convId: string, mapped: MindMateMessage[]): void {
    if (disposed.value) {
      return
    }
    isRestoringThread.value = true
    messages.value = withoutHiddenMindmateMessages(convId, mapped)
    conversationId.value = convId
    hasGreeted.value = true
    isRestoringThread.value = false
    mindMateStore.setActiveThread(convId, mapped, true)
    queueMindmateDiagramPreviewsForMessages(mapped)
  }

  async function revalidateConversationInBackground(convId: string): Promise<void> {
    if (isGenerating.value || disposed.value) {
      return
    }

    try {
      const difyMessages = await fetchDifyConversationMessages(convId)
      if (disposed.value) {
        return
      }
      const mapped = withoutHiddenMindmateMessages(convId, mapDifyMessagesToMindMate(difyMessages))

      if (conversationId.value !== convId) {
        return
      }
      if (!shouldApplyDifyHistory(messages.value, mapped)) {
        return
      }

      applyMappedMessages(convId, mapped)
    } catch {
      // User already sees cached thread; ignore background failures.
    }
  }

  /**
   * Load a specific conversation's messages
   */
  async function loadConversation(convId: string): Promise<void> {
    stopGeneration()

    const cached = resolveActiveThreadSnapshot(convId)
    if (cached && cached.conversationId === convId) {
      isRestoringThread.value = true
      messages.value = withoutHiddenMindmateMessages(convId, structuredClone(cached.messages))
      conversationId.value = convId
      hasGreeted.value = cached.hasGreeted
      isRestoringThread.value = false
      mindMateStore.setCurrentConversation(convId)
      queueMindmateDiagramPreviewsForMessages(messages.value)
      void revalidateConversationInBackground(convId)
      return
    }

    state.value = 'loading'
    isLoadingHistory.value = true
    isLoadingFromServer.value = true
    clearMessages()

    try {
      const difyMessages = await fetchDifyConversationMessages(convId)
      if (disposed.value) {
        return
      }
      const mapped = withoutHiddenMindmateMessages(convId, mapDifyMessagesToMindMate(difyMessages))
      const piniaFallback = resolveActiveThreadSnapshot(convId)
      if (
        mapped.length === 0 &&
        piniaFallback &&
        piniaFallback.conversationId === convId &&
        withoutHiddenMindmateMessages(convId, piniaFallback.messages).length > 0
      ) {
        applyMappedMessages(convId, withoutHiddenMindmateMessages(convId, piniaFallback.messages))
      } else {
        applyMappedMessages(convId, mapped)
      }
      mindMateStore.setCurrentConversation(convId)
    } catch {
      if (!disposed.value) {
        onError?.(t('sidebar.chatHistory.loadFailed'))
      }
    } finally {
      if (!disposed.value) {
        isLoadingFromServer.value = false
        state.value = 'idle'
        applyLoadPhase(mindMateLoadPhaseOnComplete())
        isLoadingHistory.value = false
      }
    }
  }

  /**
   * Delete a conversation (server + local store)
   */
  async function deleteConversation(convId: string): Promise<boolean> {
    const route = mindMateStore.getConversationRoute(convId)
    try {
      const response = await fetch(
        appendDifyConversationRouteQuery(`/api/dify/conversations/${convId}`, route),
        {
          method: 'DELETE',
          credentials: 'same-origin',
        }
      )
      if (response.status === 401) {
        authStore.handleTokenExpired('您的登录已过期，请重新登录')
        return false
      }
      if (!response.ok) {
        return false
      }
    } catch {
      return false
    }

    await queryClient.invalidateQueries({ queryKey: difyKeys.conversations() })
    queryClient.removeQueries({
      queryKey: difyKeys.messages(
        convId,
        route.difyUser,
        route.server,
        route.mindbotConfigId ?? undefined
      ),
    })

    const result = await mindMateStore.deleteConversation(convId)

    // If deleted current conversation, reset local state
    // Welcome screen will show when no messages
    if (result && conversationId.value === convId) {
      resetConversation()
    }

    return result
  }

  /**
   * Start a new conversation (resets local state and notifies store)
   * Welcome screen will be shown instead of auto-greeting
   */
  function startNewConversation(): void {
    resetConversation()
    mindMateStore.startNewConversation()
    // Welcome screen shows automatically when no messages
  }

  // =========================================================================
  // Panel Integration
  // =========================================================================

  function openPanel(): void {
    eventBus.emit('panel:open_requested', { panel: 'mindmate', source: 'mindmate_composable' })
  }

  function closePanel(): void {
    eventBus.emit('panel:close_requested', { panel: 'mindmate', source: 'mindmate_composable' })
  }

  // =========================================================================
  // EventBus Subscriptions
  // =========================================================================

  // Listen for send message requests (from voice agent)
  eventBus.onWithOwner(
    'mindmate:send_message',
    (data) => {
      if (data.message) {
        sendMessage(data.message as string)
      }
    },
    ownerId
  )

  // Listen for panel open (welcome screen shows instead of auto-greeting)
  eventBus.onWithOwner(
    'panel:opened',
    (data) => {
      if (data.panel === 'mindmate') {
        // Welcome screen is now shown by default, no auto-greeting
        // User will see welcome screen until they send their first message
      }
    },
    ownerId
  )

  // Listen for session changes
  eventBus.onWithOwner(
    'lifecycle:session_starting',
    (data) => {
      if (data.sessionId) {
        startNewSession(data.sessionId as string)
      }
    },
    ownerId
  )

  // Listen for conversation changes from store (e.g., sidebar click)
  eventBus.onWithOwner(
    'mindmate:conversation_changed',
    (data) => {
      const newConvId = data.conversationId as string | null
      // Load the conversation if it's different from current
      // (store only emits when conversation actually changes)
      if (newConvId && newConvId !== conversationId.value) {
        loadConversation(newConvId)
      }
    },
    ownerId
  )

  // Listen for new conversation request from store (e.g., sidebar "New Chat")
  eventBus.onWithOwner(
    'mindmate:start_new_conversation',
    () => {
      resetConversation()
      // Welcome screen shows automatically when no messages
    },
    ownerId
  )

  // Listen for title updates from store (after Dify auto-generates title)
  eventBus.onWithOwner(
    'mindmate:title_updated',
    (data) => {
      if (data.title && onTitleChanged) {
        onTitleChanged(data.title as string, data.oldTitle as string | undefined)
      }
    },
    ownerId
  )

  // =========================================================================
  // Cleanup
  // =========================================================================

  function destroy(): void {
    stopGeneration()
    syncActiveThreadToStore({ force: true })
    disposed.value = true

    pendingFiles.value.forEach((f) => {
      if (f.preview_url) URL.revokeObjectURL(f.preview_url)
    })
    pendingFiles.value = []

    eventBus.removeAllListenersForOwner(ownerId)

    diagramSessionId.value = null
    streamingBuffer.value = ''
    currentStreamingId.value = null
    state.value = 'idle'
    applyLoadPhase(mindMateLoadPhaseOnComplete())
  }

  onUnmounted(() => {
    destroy()
  })

  function tryInitialConversationLoad(): void {
    if (restoreActiveThread()) {
      const convId = conversationId.value
      if (convId) {
        void revalidateConversationInBackground(convId)
      }
      return
    }
    const convId = mindMateStore.currentConversationId ?? mindMateStore.activeThreadConversationId
    if (convId && !hasMessages.value) {
      void loadConversation(convId)
    }
  }

  function ensureThreadRestored(): void {
    if (hasMessages.value || isLoadingFromServer.value || isGenerating.value) {
      return
    }
    if (restoreActiveThread()) {
      const convId = conversationId.value
      if (convId) {
        void revalidateConversationInBackground(convId)
      }
    }
  }

  tryInitialConversationLoad()

  onActivated(() => {
    ensureThreadRestored()
  })

  // =========================================================================
  // Return
  // =========================================================================

  return {
    // State
    state,
    loadPhase,
    messages,
    conversationId,
    diagramSessionId,
    hasGreeted,
    userId,
    pendingFiles,
    isUploading,
    isLoadingHistory,

    // Conversation history state (proxied from store)
    conversations,
    conversationTitle,
    isLoadingConversations,
    messageCount,

    // Computed
    isStreaming,
    isLoading,
    isGenerating,
    hasMessages,
    lastMessage,

    // Actions
    sendMessage,
    sendGreeting,
    startNewSession,
    clearMessages,
    resetConversation,
    regenerateMessage,
    deleteAssistantTurn,
    deleteAssistantTurns,
    stopGeneration,
    submitFeedback,
    openPanel,
    closePanel,

    // Conversation history actions (delegated to store)
    fetchConversations,
    loadConversation,
    deleteConversation,
    startNewConversation,

    // File actions
    uploadFile,
    removeFile,
    clearPendingFiles,

    // Cleanup
    destroy,
    ensureThreadRestored,
  }
}

// ============================================================================
// Markdown Utilities (legacy; prefer `renderRichMarkdownHtml` in components)
// ============================================================================

/**
 * Tiny regex markdown approximator (unsafe for untrusted input as final HTML; not used by MindMate UI).
 * Message bubbles use `@/composables/core/useMarkdown` (`renderRichMarkdownHtml`).
 */
export function simpleMarkdown(text: string): string {
  return (
    text
      // Bold
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      // Italic
      .replace(/\*(.+?)\*/g, '<em>$1</em>')
      // Code blocks
      .replace(/```(\w*)\n([\s\S]*?)```/g, '<pre><code class="language-$1">$2</code></pre>')
      // Inline code
      .replace(/`(.+?)`/g, '<code>$1</code>')
      // Links
      .replace(/\[(.+?)\]\((.+?)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
      // Line breaks
      .replace(/\n/g, '<br>')
  )
}

<script setup lang="ts">
/**
 * MindMate Panel - AI assistant chat interface (ChatGPT-style)
 * Uses useMindMate composable for SSE streaming
 * Features: Markdown rendering, code highlighting, message actions, stop generation
 */
import { computed, defineAsyncComponent, nextTick, onScopeDispose, ref, watch } from 'vue'

import { storeToRefs } from 'pinia'

import { ElButton, ElDialog } from 'element-plus'

import { ArrowLeft, FolderPlus, Power, Share2, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import MindmateSeminarMemberDialog from '@/components/mindmate/MindmateSeminarMemberDialog.vue'
import MindmateSeminarRosterBar from '@/components/mindmate/MindmateSeminarRosterBar.vue'
import MindmateSeminarShareDialog from '@/components/mindmate/MindmateSeminarShareDialog.vue'
import MindmateSeminarStartPicker from '@/components/mindmate/MindmateSeminarStartPicker.vue'
import MindmateSeminarDemo from '@/components/mindmate/seminarDemo/MindmateSeminarDemo.vue'
import { SEMINAR_DEMO_TITLE } from '@/components/mindmate/seminarDemo/seminarDemoScript'
import { useLanguage, useNotifications } from '@/composables'
import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import { bindCanvasSuggestion } from '@/composables/mindmate/canvasSuggestionRelay'
import {
  applySeminarGroup,
  bumpSeminarFolderReload,
  closeSeminarChrome,
  seminarMembersPaneOpen,
  toggleSeminarMembersPane,
} from '@/composables/mindmate/mindmateSeminarChrome'
import {
  embeddedCollabRoomCode,
  hydrateEmbeddedCollabRoomCode,
  setEmbeddedCollabRoomCode,
} from '@/composables/mindmate/mindmateSeminarEmbeddedBridge'
import { dropLiveCollabRoom } from '@/composables/mindmate/mindmateSeminarLiveSession'
import {
  clearSeminarGroupRoster,
  loadSeminarGroupRoster,
  seminarGroupMembers,
} from '@/composables/mindmate/seminarGroupRoster'
import { useMindMate } from '@/composables/mindmate/useMindMate'
import type { FeedbackRating } from '@/composables/mindmate/useMindMate'
import { useMindMateBranding } from '@/composables/mindmate/useMindMateBranding'
import { useMindmateBubbleLibraryActions } from '@/composables/mindmate/useMindmateBubbleLibraryActions'
import { useMindmateSavedSeminar } from '@/composables/mindmate/useMindmateSavedSeminar'
import type { MindmateSeminarMessage } from '@/composables/mindmate/useMindmateSeminar'
import { useMindmateSeminarFaces } from '@/composables/mindmate/useMindmateSeminarFaces'
import { useConversations, usePinnedConversations } from '@/composables/queries'
import {
  useAuthStore,
  useDiagramStore,
  useMindMateStore,
  useTeachingDesignExportStore,
} from '@/stores'
import type { MindMateMessage } from '@/stores/mindmateActiveThread'
import { authFetch } from '@/utils/api'
import { copyMindmateAssistantMessage } from '@/utils/copyMindmateMessage'
import {
  clearLibraryWorkReturn,
  libraryWorkReturnPending,
  returnToMyLibrary,
} from '@/utils/libraryWorkReturn'
import {
  isMindmateBlockedDocUpload,
  isMindmateComposerUploadableFile,
} from '@/utils/mindmateComposerUpload'
import { buildMindmateDiagramBrief, mindmateDiagramInputs } from '@/utils/mindmateDiagramBrief'
import { displayMindmateUserQueryForUi } from '@/utils/mindmateExtensionPageContext'
import {
  type SeminarBrief,
  type SeminarBriefRole,
  filledBriefLines,
  seminarBriefMissing,
  seminarSeedFromBrief,
} from '@/utils/mindmateSeminarBrief'
import {
  confirmMindmateSeminarLeave,
  confirmMindmateSeminarStop,
} from '@/utils/mindmateSeminarConfirm'
import {
  seminarFileFailureMessage,
  uploadSeminarBackgroundFile,
} from '@/utils/mindmateSeminarFolder'
import {
  addSeminarGroupMembers,
  removeSeminarGroupMember,
  renameSeminarSession,
  updateSeminarMemberRole,
} from '@/utils/mindmateSeminarGroup'
import {
  notifyMindmateSeminarLibraryChanged,
  saveFinishedSeminar,
  shouldRefreshSavedSeminarLibrary,
} from '@/utils/mindmateSeminarLibrarySave'
import {
  clearMindmateSeminarCodeEnded,
  formatMindmateSeminarCode,
  loadLocalMindmateSeminarSessions,
  normalizeMindmateSeminarCode,
  trackLocalMindmateSeminarSession,
  wasMindmateSeminarCodeRecentlyEnded,
} from '@/utils/mindmateSeminarSessions'
import { formatSeminarShareLine } from '@/utils/mindmateSeminarShare'
import { startSeminarRoom } from '@/utils/mindmateSeminarStart'
import {
  requestMindmateSeminarLeave,
  requestMindmateSeminarStop,
  resolveEndedMindmateSeminarSessionId,
  resolveMindmateSeminarSessionId,
  shouldRemoveCollabFromHistory,
  teardownMindmateSeminarClient,
} from '@/utils/mindmateSeminarTeardown'
import { canContinueSavedSeminar } from '@/utils/mindmateSeminarTranscript'
import { mindmateSharePairIds, toggleMindmateSharePair } from '@/utils/mindmateSharePairs'

import MindmateDeleteSelectChrome from './mindmate/MindmateDeleteSelectChrome.vue'
import MindmateDiagramContextBar from './mindmate/MindmateDiagramContextBar.vue'
import MindmateHeader from './mindmate/MindmateHeader.vue'
import MindmateInput from './mindmate/MindmateInput.vue'
import MindmateMessages from './mindmate/MindmateMessages.vue'
import MindmateNewChatIcon from './mindmate/MindmateNewChatIcon.vue'

const MindmateSeminarPanel = defineAsyncComponent(
  () => import('@/components/mindmate/MindmateSeminarPanel.vue')
)
const MindmateSeminarEmbed = defineAsyncComponent(
  () => import('@/components/mindmate/MindmateSeminarEmbed.vue')
)
const MindmateSeminarBreadcrumb = defineAsyncComponent(
  () => import('@/components/mindmate/MindmateSeminarBreadcrumb.vue')
)
const MindmateSeminarSavedTranscript = defineAsyncComponent(
  () => import('@/components/mindmate/MindmateSeminarSavedTranscript.vue')
)

interface StartedSeminarRoom {
  code: string
  sessionId: string
}

interface MindmateSeminarPanelHandle {
  prefillAndAutoJoin: (rawCode: string) => void
  startFromTopic: (
    topic: string,
    visibility?: 'organization' | 'network'
  ) => Promise<StartedSeminarRoom | null>
  startSharedThread: (source: {
    visibility: 'organization' | 'network'
    title: string
    seedMessages: Array<{ role: string; content: string }>
  }) => Promise<StartedSeminarRoom | null>
  openJoinPanel: () => void
  openStartPanel: () => void
}

interface MindmateInputHandle {
  focus: () => void
}

// Props for different display modes
const props = withDefaults(
  defineProps<{
    mode?: 'panel' | 'fullpage'
  }>(),
  {
    mode: 'panel',
  }
)

const emit = defineEmits<{
  (e: 'close'): void
}>()

// Computed for mode checks
const isFullpageMode = computed(() => props.mode === 'fullpage')
const libraryReturnOpen = ref(libraryWorkReturnPending())

const { t } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()
const diagramStore = useDiagramStore()
const mindMateStore = useMindMateStore()
const { loadPhase: mindMateLoadPhase } = storeToRefs(mindMateStore)
const teachingDesignExport = useTeachingDesignExportStore()
const { exportingMessageId: exportingWordTemplateId, archivingMessageId } =
  storeToRefs(teachingDesignExport)

const homeMode = ref<'dialogue' | 'seminar'>('dialogue')
const seminarDemoOpen = ref(false)

watch(homeMode, (mode) => {
  if (mode !== 'seminar') {
    seminarDemoOpen.value = false
  }
})

function openSeminarDemo(): void {
  if (homeMode.value !== 'seminar') {
    homeMode.value = 'seminar'
  }
  seminarDemoOpen.value = true
}

const includeDiagramInfo = ref(true)
const mindmateInputRef = ref<MindmateInputHandle | null>(null)
const memberDialogOpen = ref(false)
const memberDialogMode = ref<'create' | 'expand'>('create')
const memberBusy = ref(false)
const { faces: seminarFaces } = useMindmateSeminarFaces()
const historyDialogOpen = ref(false)
const historyStarting = ref(false)

const { displayName: defaultMindMateTitle } = useMindMateBranding()

// Typing effect state
const displayTitle = ref(defaultMindMateTitle.value)
const isTypingTitle = ref(false)

// Use MindMate composable for SSE streaming
const mindMate = useMindMate({
  onError: (error) => {
    notify.error(error)
  },
  onTitleChanged: (title, oldTitle) => {
    animateTitleChange(title, oldTitle)
  },
})
const { savingToLibraryId, saveSelectedClip, deleteSelectedTurns } =
  useMindmateBubbleLibraryActions({
    deleteAssistantTurns: mindMate.deleteAssistantTurns,
  })

// Local state
const inputText = ref('')
const editingMessageId = ref<string | null>(null)
const editingContent = ref('')
const hoveredMessageId = ref<string | null>(null)
const shareDialogOpen = ref(false)
const fileDragActive = ref(false)
const shareSelectMode = ref(false)
const librarySelectMode = ref(false)
const deleteSelectMode = ref(false)
const selectedMessageIds = ref<string[]>([])
const messageSelectMode = computed(
  () => shareSelectMode.value || librarySelectMode.value || deleteSelectMode.value
)
const collabPanelRef = ref<MindmateSeminarPanelHandle | null>(null)
const collabRoomCode = ref<string | null>(null)
const collabRoomTitle = ref<string | null>(null)
const collabVisibility = ref<'organization' | 'network'>('organization')
const collabSessionId = ref('')
const collabOwnerId = ref<number | null>(null)
const collabSeedMessages = ref<MindmateSeminarMessage[]>([])
const seminarBriefTopic = ref('')
const seminarBriefGoals = ref<string[]>([])

function onSeminarBriefGoals(goals: string[]): void {
  seminarBriefGoals.value = goals
}

function onSeminarBriefTopic(topic: string): void {
  seminarBriefTopic.value = topic
}

const renamingSeminar = ref(false)
const savedSeminar = useMindmateSavedSeminar()

const isSeminarHost = computed(() => {
  const ownerId = Number(collabOwnerId.value)
  const selfId = Number(authStore.user?.id)
  return ownerId > 0 && selfId > 0 && ownerId === selfId
})

/** Seminar leader role (transferable); falls back to session owner. */
const isSeminarLeader = computed(() => {
  const selfId = Number(authStore.user?.id)
  if (!selfId) {
    return false
  }
  const leader = seminarGroupMembers.value.find((row) => row.isLeader || row.role === 'leader')
  if (leader) {
    return leader.userId === selfId
  }
  return isSeminarHost.value
})

function saveEndedSeminar(sessionId: string, openAfterSave: boolean): void {
  void saveFinishedSeminar(sessionId, { openAfterSave }).then((outcome) => {
    if (outcome === 'saved') {
      notify.successKey('mindmate.collabSaveLibraryDone')
    } else if (outcome === 'failed') {
      notify.errorKey('mindmate.collabSaveLibraryFailed')
    }
  })
}

function mapLibrarySeed(msgs: Array<{ role: string; content: string }>): MindmateSeminarMessage[] {
  return msgs
    .filter((message) => message.role === 'user' || message.role === 'assistant')
    .filter((message) => message.content.trim())
    .map((message) => ({
      role: message.role as 'user' | 'assistant',
      content:
        message.role === 'user' ? displayMindmateUserQueryForUi(message.content) : message.content,
      sender_user_id: message.role === 'user' ? Number(authStore.user?.id) || null : null,
      username: message.role === 'user' ? (authStore.user?.username ?? null) : null,
    }))
}

function mapThreadToCollabSeed(msgs: MindMateMessage[]): MindmateSeminarMessage[] {
  return msgs
    .filter((m) => (m.role === 'user' || m.role === 'assistant') && m.content.trim())
    .map((m) => ({
      role: m.role as 'user' | 'assistant',
      content: m.role === 'user' ? displayMindmateUserQueryForUi(m.content) : m.content,
      sender_user_id: m.role === 'user' ? Number(authStore.user?.id) || null : null,
      username: m.role === 'user' ? (authStore.user?.username ?? null) : null,
    }))
}

function prefillCollabJoin(rawCode: string): void {
  collabPanelRef.value?.prefillAndAutoJoin(rawCode)
}

async function attachShowcasePost(postId: string): Promise<void> {
  const id = postId.trim()
  if (!id) return
  if (!authStore.isAuthenticated) {
    authStore.handleTokenExpired(undefined, undefined)
    return
  }
  try {
    mindMate.clearPendingFiles()
    mindMate.startNewConversation()
    const { getShowcasePost } = await import('@/utils/apiClient')
    const { buildShowcaseMindMateAttachment } =
      await import('@/composables/showcase/buildShowcaseMindMateAttachment')
    const post = await getShowcasePost(id)
    const file = await buildShowcaseMindMateAttachment(post)
    if (await isMindmateBlockedDocUpload(file)) {
      notify.warningKey('mindmate.input.docNotSupported')
      return
    }
    const uploaded = await mindMate.uploadFile(file, { allowDocuments: true })
    if (!uploaded) {
      notify.errorKey('showcase.detail.actionFailed')
    }
  } catch {
    notify.errorKey('showcase.detail.actionFailed')
  }
}

defineExpose({ prefillCollabJoin, attachShowcasePost })

// Computed for loading state
const isLoading = computed(
  () => mindMateStore.isGenerating || mindMate.isLoading.value || mindMate.isStreaming.value
)

// User avatar from auth store
const userAvatar = computed(() => authStore.user?.avatar?.trim() || '')

// Check if welcome message should be shown
const showWelcome = computed(() => {
  return !mindMate.hasMessages.value && !mindMate.isLoading.value && !mindMate.isStreaming.value
})

const inConversation = computed(
  () =>
    Boolean(mindMateStore.currentConversationId) ||
    mindMate.hasMessages.value ||
    mindMate.isLoading.value ||
    mindMate.isStreaming.value
)

const isCollabChatroomMode = computed(() => Boolean(collabRoomCode.value))

const seminarChromeOpen = computed(
  () => isCollabChatroomMode.value || Boolean(savedSeminar.sessionId.value) || seminarDemoOpen.value
)

const showNewChatIcon = computed(() => !showWelcome.value || seminarChromeOpen.value)

const showLibraryBack = computed(
  () =>
    libraryReturnOpen.value &&
    isFullpageMode.value &&
    (!showWelcome.value || seminarChromeOpen.value)
)

const showHomeModeSwitch = computed(
  () => isFullpageMode.value && showWelcome.value && !seminarChromeOpen.value
)

/**
 * Welcome toolbar「加入教研会」— visible for 开启对话 and 群聊研讨 alike.
 */
const showJoinSeminarButton = computed(() => showWelcome.value && !seminarChromeOpen.value)

const collabSessionTitle = computed(
  () => collabRoomTitle.value || mindMateStore.conversationTitle || t('mindmate.collabPill')
)

const canStopCollabSession = computed(() => isSeminarLeader.value)

const canLeaveCollabSession = computed(() => isCollabChatroomMode.value && !isSeminarLeader.value)

function handleCollabSessionStarted(payload: {
  code: string
  visibility?: 'organization' | 'network'
  ownerUserId?: number
  seedThread?: boolean
  title?: string
  seedMessages?: Array<{ role: string; content: string }>
}) {
  if (wasMindmateSeminarCodeRecentlyEnded(payload.code)) {
    notify.infoKey('mindmate.collabRoomEndedHost')
    return
  }
  if (payload.seedMessages?.length) {
    collabSeedMessages.value = mapLibrarySeed(payload.seedMessages)
  } else if (payload.seedThread) {
    collabSeedMessages.value = mapThreadToCollabSeed(mindMate.messages.value)
  } else {
    collabSeedMessages.value = []
  }
  collabRoomCode.value = payload.code
  if (payload.visibility === 'network' || payload.visibility === 'organization') {
    collabVisibility.value = payload.visibility
  }
  if (payload.ownerUserId != null && payload.ownerUserId > 0) {
    collabOwnerId.value = payload.ownerUserId
  } else {
    collabOwnerId.value = null
  }
  collabRoomTitle.value = payload.title || mindMateStore.conversationTitle || null
  savedSeminar.clear()
  setEmbeddedCollabRoomCode(payload.code)
}

function exitCollabChatroomMode(options: { removeFromHistory?: boolean } = {}) {
  const code = collabRoomCode.value
  collabRoomCode.value = null
  collabRoomTitle.value = null
  collabVisibility.value = 'organization'
  collabSessionId.value = ''
  collabOwnerId.value = null
  collabSeedMessages.value = []
  clearSeminarGroupRoster()
  seminarBriefTopic.value = ''
  seminarBriefGoals.value = []
  closeSeminarChrome()
  teardownMindmateSeminarClient(code, options)
}

function handleCollabEnded(reason: 'expired' | 'host' | 'left' = 'left') {
  const sessionId = resolveEndedMindmateSeminarSessionId(
    collabSessionId.value,
    collabRoomCode.value
  )
  const selfId = Number(authStore.user?.id)
  const ownsRoom =
    (collabOwnerId.value != null && collabOwnerId.value === selfId) ||
    loadLocalMindmateSeminarSessions().some(
      (row) => row.session_id === sessionId && row.owner_user_id === selfId
    )
  exitCollabChatroomMode({ removeFromHistory: shouldRemoveCollabFromHistory(reason) })
  if (shouldRefreshSavedSeminarLibrary(reason)) {
    notifyMindmateSeminarLibraryChanged()
  }
  if (!ownsRoom || !sessionId) {
    return
  }
  if (reason === 'host') {
    saveEndedSeminar(sessionId, true)
  }
}

const savedSeminarOwned = ref(false)
const savedSeminarTitle = ref('')
const savedSeminarVisibility = ref('organization')
const savedSeminarCrossSchool = ref(false)

watch(
  () => savedSeminar.sessionId.value,
  () => {
    savedSeminarOwned.value = false
    savedSeminarTitle.value = ''
    savedSeminarVisibility.value = 'organization'
    savedSeminarCrossSchool.value = false
  }
)

const showContinueSession = computed(() =>
  canContinueSavedSeminar(
    savedSeminar.sessionId.value,
    savedSeminarOwned.value,
    isCollabChatroomMode.value
  )
)

function onSavedSeminarOwnership(owned: boolean): void {
  savedSeminarOwned.value = owned
}

function onSavedSeminarMeta(payload: {
  title: string
  visibility?: string
  crossSchool?: boolean
}): void {
  savedSeminarTitle.value = payload.title
  if (payload.visibility === 'network' || payload.visibility === 'organization') {
    savedSeminarVisibility.value = payload.visibility
  }
  if (typeof payload.crossSchool === 'boolean') {
    savedSeminarCrossSchool.value = payload.crossSchool
  } else if (payload.visibility === 'network') {
    savedSeminarCrossSchool.value = true
  }
}

function enterLiveSeminar(payload: {
  code: string
  visibility?: string
  ownerUserId?: number
  title?: string
  sessionId?: string
  expiresAt?: string | null
}): void {
  const code = formatMindmateSeminarCode(payload.code)
  clearMindmateSeminarCodeEnded(code)
  trackLocalMindmateSeminarSession({
    session_id: payload.sessionId || '',
    code,
    title: payload.title || t('mindmate.collabPill'),
    owner_user_id: payload.ownerUserId,
    visibility: payload.visibility,
  })
  if (payload.sessionId) {
    collabSessionId.value = payload.sessionId
  }
  notifyMindmateSeminarLibraryChanged()
  handleCollabSessionStarted({
    code,
    visibility:
      payload.visibility === 'network' || payload.visibility === 'organization'
        ? payload.visibility
        : 'organization',
    ownerUserId: payload.ownerUserId,
    title: payload.title,
  })
}

function onSavedSeminarLive(payload: {
  code: string
  visibility?: string
  title?: string
  ownerUserId?: number
}): void {
  enterLiveSeminar({
    code: payload.code,
    visibility: payload.visibility,
    title: payload.title,
    ownerUserId: payload.ownerUserId,
    sessionId: savedSeminar.sessionId.value || '',
  })
}

async function continueSavedSeminar(): Promise<void> {
  const sessionId = savedSeminar.sessionId.value
  if (!canContinueSavedSeminar(sessionId, savedSeminarOwned.value, isCollabChatroomMode.value)) {
    return
  }
  try {
    const response = await authFetch('/api/mindmate/seminar/reopen', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId }),
    })
    if (!response.ok) {
      const err = (await response.json().catch(() => ({}))) as { detail?: string }
      if (err.detail) {
        notify.error(err.detail)
      } else {
        notify.errorKey('mindmate.collabStartFailed')
      }
      return
    }
    const data = (await response.json()) as {
      code?: string
      visibility?: string
      title?: string
      owner_user_id?: number
      session_id?: string
      expires_at?: string | null
    }
    applyThinkingCoinMutation(extractThinkingCoinsFooter(data as Record<string, unknown>))
    if (!data.code) {
      notify.errorKey('mindmate.collabStartFailed')
      return
    }
    enterLiveSeminar({
      code: data.code,
      visibility: data.visibility,
      title: data.title,
      ownerUserId: data.owner_user_id,
      sessionId: data.session_id || sessionId || undefined,
      expiresAt: data.expires_at,
    })
  } catch {
    notify.errorKey('mindmate.collabStartFailed')
  }
}

function handleCollabRoomMeta(payload: {
  title: string
  visibility: string
  sessionId?: string
  ownerId?: number
}) {
  collabRoomTitle.value = payload.title
  if (payload.visibility === 'network' || payload.visibility === 'organization') {
    collabVisibility.value = payload.visibility
  }
  if (payload.sessionId) {
    collabSessionId.value = payload.sessionId
  }
  if (payload.ownerId != null) {
    collabOwnerId.value = payload.ownerId
  }
}

async function leaveCollabSession(): Promise<void> {
  if (!canLeaveCollabSession.value) {
    return
  }
  const confirmed = await confirmMindmateSeminarLeave(t)
  if (!confirmed) {
    return
  }
  const sessionId = resolveMindmateSeminarSessionId(collabSessionId.value, collabRoomCode.value)
  if (!sessionId) {
    notify.errorKey('mindmate.collabLeaveFailed')
    return
  }
  const ok = await requestMindmateSeminarLeave(sessionId)
  if (!ok) {
    notify.errorKey('mindmate.collabLeaveFailed')
    return
  }
  dropLiveCollabRoom(collabRoomCode.value || '')
  exitCollabChatroomMode({ removeFromHistory: true })
  notify.successKey('mindmate.collabLeft')
}

async function endCollabSession(): Promise<void> {
  if (!isCollabChatroomMode.value) {
    return
  }
  const confirmed = await confirmMindmateSeminarStop(t)
  if (!confirmed) {
    return
  }
  const sessionId = resolveMindmateSeminarSessionId(collabSessionId.value, collabRoomCode.value)
  dropLiveCollabRoom(collabRoomCode.value || '')
  exitCollabChatroomMode({ removeFromHistory: true })
  if (!sessionId) {
    notify.successKey('mindmate.collabStopped')
    return
  }
  void requestMindmateSeminarStop(sessionId)
    .then((ok) => {
      if (ok) {
        notify.successKey('mindmate.collabStopped')
        saveEndedSeminar(sessionId, true)
      } else {
        notify.errorKey('collab.endFailed')
      }
    })
    .catch(() => {
      notify.errorKey('collab.endFailed')
    })
}

function syncHeaderTitleFromBranding() {
  if (isTypingTitle.value) {
    return
  }
  if (showWelcome.value) {
    displayTitle.value = defaultMindMateTitle.value
  }
}

watch(defaultMindMateTitle, () => {
  syncHeaderTitleFromBranding()
})

watch(showWelcome, (welcome) => {
  if (welcome) {
    syncHeaderTitleFromBranding()
  }
})

if (isFullpageMode.value) {
  hydrateEmbeddedCollabRoomCode()
}

watch(
  embeddedCollabRoomCode,
  (code) => {
    if (!code) {
      if (collabRoomCode.value) {
        exitCollabChatroomMode()
      }
      return
    }
    if (!isFullpageMode.value || code === collabRoomCode.value) {
      return
    }
    if (wasMindmateSeminarCodeRecentlyEnded(code)) {
      return
    }
    collabRoomCode.value = code
    const localRow = loadLocalMindmateSeminarSessions().find(
      (row) => normalizeMindmateSeminarCode(row.code) === normalizeMindmateSeminarCode(code)
    )
    if (localRow?.visibility === 'network' || localRow?.visibility === 'organization') {
      collabVisibility.value = localRow.visibility
    }
    if (localRow?.title) {
      collabRoomTitle.value = localRow.title
    }
  },
  { immediate: true }
)

// In panel mode (canvas mini-mindmate): fetch conversations from Dify and sync to store
// ChatHistory sidebar is not mounted on canvas, so we must fetch here
const { data: conversationsData, isLoading: isLoadingConversationsQuery } = useConversations()
const { data: pinnedData } = usePinnedConversations()

const historyLoading = computed(() =>
  props.mode === 'panel' ? isLoadingConversationsQuery.value : mindMate.isLoadingConversations.value
)

watch(
  [conversationsData, pinnedData],
  ([convs, pinned]) => {
    if (convs && pinned !== undefined) {
      mindMateStore.syncConversationsFromQuery(convs, pinned)
    }
  },
  { immediate: true }
)

// Watch for title changes to sync display (from store)
watch(
  () => mindMateStore.conversationTitle,
  (newTitle) => {
    if (!isTypingTitle.value && newTitle !== displayTitle.value) {
      displayTitle.value = newTitle
    }
  }
)

// Typing animation for title changes
async function animateTitleChange(newTitle: string, oldTitle?: string) {
  if (isTypingTitle.value) return
  isTypingTitle.value = true

  // Use provided oldTitle or current displayTitle
  const currentTitle = oldTitle ?? displayTitle.value

  // Clear old title character by character
  for (let i = currentTitle.length; i >= 0; i--) {
    displayTitle.value = currentTitle.substring(0, i)
    await new Promise((resolve) => setTimeout(resolve, 20))
  }

  // Type new title character by character
  for (let i = 0; i <= newTitle.length; i++) {
    displayTitle.value = newTitle.substring(0, i)
    await new Promise((resolve) => setTimeout(resolve, 30))
  }

  isTypingTitle.value = false
}

// Start a new conversation
async function startNewConversation() {
  if (!authStore.isAuthenticated) {
    authStore.handleTokenExpired(undefined, undefined)
    return
  }
  if (isCollabChatroomMode.value) {
    exitCollabChatroomMode()
  }
  savedSeminar.clear()
  seminarDemoOpen.value = false
  libraryReturnOpen.value = false
  clearLibraryWorkReturn()
  // Keep 群聊研讨 selected when starting fresh from that mode.
  if (homeMode.value !== 'seminar') {
    homeMode.value = 'dialogue'
  }
  mindMate.startNewConversation()
  cancelShareSelect()
  displayTitle.value = defaultMindMateTitle.value
}

// Load a conversation from history
async function loadConversationFromHistory(convId: string) {
  if (isCollabChatroomMode.value) {
    exitCollabChatroomMode()
  }
  savedSeminar.clear()
  seminarDemoOpen.value = false
  cancelShareSelect()
  await mindMate.loadConversation(convId)
}

// Delete a conversation
async function deleteConversationFromHistory(convId: string) {
  const success = await mindMate.deleteConversation(convId)
  if (success) {
    notify.successKey('notification.conversationDeleted')
  } else {
    notify.errorKey('notification.deleteFailed')
  }
}

function currentDiagramBrief(): string {
  const data = diagramStore.data
  const diagramType = diagramStore.type
  if (!data?.nodes?.length || !diagramType) {
    return ''
  }
  const focusQuestion = typeof data.focus_question === 'string' ? data.focus_question : undefined
  return buildMindmateDiagramBrief(
    diagramType,
    data.nodes,
    data.connections ?? [],
    (key, params) => (params ? t(key, params) : t(key)),
    focusQuestion
  )
}

function diagramInputs(): Record<string, string> | undefined {
  if (isFullpageMode.value || !includeDiagramInfo.value) {
    return undefined
  }
  return mindmateDiagramInputs(currentDiagramBrief())
}

// Send message using composable
async function sendMessage() {
  if ((!inputText.value.trim() && mindMate.pendingFiles.value.length === 0) || isLoading.value)
    return

  const message = inputText.value.trim()
  if (showHomeModeSwitch.value && homeMode.value === 'seminar') {
    return
  }

  inputText.value = ''
  await mindMate.sendMessage(message, true, diagramInputs())
}

const pendingSeminarBrief = ref<SeminarBrief | null>(null)

function seminarLabels() {
  const roleLabels = {
    leader: t('mindmate.home.brief.role.leader'),
    leadPrep: t('mindmate.home.brief.role.leadPrep'),
    coPrep: t('mindmate.home.brief.role.coPrep'),
    expert: t('mindmate.home.brief.role.expert'),
    researcher: t('mindmate.home.brief.role.researcher'),
    observer: t('mindmate.home.brief.role.observer'),
    none: t('mindmate.home.brief.role.none'),
  }
  return {
    topic: t('mindmate.home.brief.topic'),
    goals: t('mindmate.home.brief.goals'),
    participants: t('mindmate.home.brief.participants'),
    resources: t('mindmate.home.brief.resources'),
    roleLabels,
    visibilityOrg: t('mindmate.home.brief.visibilityOrg'),
    visibilityNetwork: t('mindmate.home.brief.visibilityNetwork'),
    skipRoles: t('mindmate.home.brief.skipRoles'),
    skipResources: t('mindmate.home.brief.skipResources'),
    pendingConsent: t('mindmate.home.brief.pendingConsent'),
  }
}

function takeSeminarBrief(brief: SeminarBrief): SeminarBrief | null {
  const hostUserId = Number(authStore.user?.id) || 0
  const missing = seminarBriefMissing(brief, hostUserId)
  if (missing.length === 0) {
    pendingSeminarBrief.value = brief
    return brief
  }
  const labels = seminarLabels()
  const titleBySection = {
    topic: labels.topic,
    goals: labels.goals,
    participants: labels.participants,
    resources: labels.resources,
  }
  const parts = missing
    .map((section) => titleBySection[section])
    .join(t('mindmate.home.brief.joiner'))
  notify.warningKey('mindmate.home.brief.required', { parts })
  return null
}

async function uploadBriefResources(sessionId: string, files: File[]): Promise<boolean> {
  if (files.length === 0) {
    return true
  }
  for (const file of files) {
    let lastError: unknown = null
    for (let attempt = 0; attempt < 3; attempt += 1) {
      try {
        await uploadSeminarBackgroundFile(sessionId, file)
        lastError = null
        break
      } catch (error) {
        lastError = error
      }
    }
    if (lastError != null) {
      notify.error(seminarFileFailureMessage(lastError, 'upload'))
      return false
    }
  }
  return true
}

const seminarMemberIds = computed(() => seminarFaces.value.map((face) => face.userId))

watch(collabSessionId, (sessionId) => {
  if (!sessionId) {
    return
  }
  void loadSeminarGroup(sessionId)
})

async function loadSeminarGroup(sessionId: string): Promise<void> {
  const group = await loadSeminarGroupRoster(sessionId)
  if (!group || collabSessionId.value !== sessionId) {
    return
  }
  if (group.ownerUserId > 0) {
    collabOwnerId.value = group.ownerUserId
  }
  if (group.title) {
    collabRoomTitle.value = group.title
  }
  if (group.briefTopic) {
    seminarBriefTopic.value = group.briefTopic
  }
  if (group.briefGoals.length) {
    seminarBriefGoals.value = group.briefGoals
  }
  applySeminarGroup(
    group.members
      .filter((member) => member.online)
      .map((member) => ({
        userId: member.userId,
        name: member.name,
        avatar: member.avatar,
      }))
  )
}

async function openSeminarFromBrief(
  brief: SeminarBrief,
  options?: { includeThread?: boolean }
): Promise<void> {
  if (!takeSeminarBrief(brief) || memberBusy.value) {
    return
  }
  memberBusy.value = true
  try {
    const seeded = seminarSeedFromBrief(brief, seminarLabels())
    const threadSeed = options?.includeThread
      ? mapThreadToCollabSeed(mindMate.messages.value).map((message) => ({
          role: message.role,
          content: message.content,
        }))
      : []
    const selfUserId = Number(authStore.user?.id)
    const userIds = brief.participants
      .map((row) => row.userId)
      .filter((userId) => userId !== selfUserId)
    const memberRoles: Record<number, SeminarBriefRole> = {}
    for (const row of brief.participants) {
      memberRoles[row.userId] = row.role
    }
    const goals = filledBriefLines(brief.goals)
    const topic = brief.topic.trim()
    seminarBriefTopic.value = topic
    seminarBriefGoals.value = goals
    const room = await openStartedSeminar(brief.visibility, {
      ...seeded,
      seedMessages: [...threadSeed, ...seeded.seedMessages],
      memberUserIds: userIds,
      memberRoles,
      briefTopic: topic,
      briefGoals: goals,
      closeGroup: true,
      preferredCode: brief.preferredInviteCode,
    })
    if (!room) {
      return
    }
    const uploaded = await uploadBriefResources(room.sessionId, brief.resourceFiles)
    if (uploaded && brief.resourceFiles.length > 0) {
      bumpSeminarFolderReload()
    }
    pendingSeminarBrief.value = null
    inputText.value = ''
    await Promise.all(userIds.map((userId) => pokeSeminarMember(room.sessionId, userId)))
    await loadSeminarGroup(room.sessionId)
  } finally {
    memberBusy.value = false
  }
}

function openAddSeminarMembers(): void {
  memberDialogMode.value = 'expand'
  memberDialogOpen.value = true
}

function openJoinSeminarPanel(): void {
  collabPanelRef.value?.openJoinPanel()
}

async function pokeSeminarMember(sessionId: string, userId: number): Promise<void> {
  try {
    await authFetch('/api/mindmate/seminar/poke', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId, target_user_id: userId }),
    })
  } catch {
    // The room is already open. A missed nudge does not undo the group.
  }
}

async function openStartedSeminar(
  visibility: 'organization' | 'network',
  source: {
    title: string
    seedMessages: Array<{ role: string; content: string }>
    memberUserIds?: number[]
    memberRoles?: Record<number, SeminarBriefRole>
    briefTopic?: string
    briefGoals?: string[]
    closeGroup?: boolean
    preferredCode?: string
  }
): Promise<StartedSeminarRoom | null> {
  const result = await startSeminarRoom({
    visibility,
    title: source.title,
    seedMessages: source.seedMessages,
    memberUserIds: source.memberUserIds,
    memberRoles: source.memberRoles,
    briefTopic: source.briefTopic,
    briefGoals: source.briefGoals,
    closeGroup: source.closeGroup,
    preferredCode: source.preferredCode,
  })
  if (!result.ok) {
    if (result.detail) {
      notify.error(result.detail)
    } else {
      notify.errorKey('mindmate.collabStartFailed')
    }
    return null
  }
  const formatted = formatMindmateSeminarCode(result.room.code)
  applyThinkingCoinMutation(extractThinkingCoinsFooter(result.room.body))
  notify.successKey('mindmate.collabStarted')
  notifyMindmateSeminarLibraryChanged()
  trackLocalMindmateSeminarSession({
    session_id: result.room.sessionId,
    code: formatted,
    title: result.room.title || source.title || t('mindmate.collabPill'),
    owner_user_id: result.room.ownerUserId,
    visibility: result.room.visibility || visibility,
  })
  if (result.room.briefTopic) {
    seminarBriefTopic.value = result.room.briefTopic
  }
  if (result.room.briefGoals.length) {
    seminarBriefGoals.value = result.room.briefGoals
  }
  handleCollabSessionStarted({
    code: formatted,
    visibility,
    ownerUserId: result.room.ownerUserId > 0 ? result.room.ownerUserId : undefined,
    title: result.room.title || source.title,
    seedMessages: source.seedMessages,
  })
  collabSessionId.value = result.room.sessionId
  return { code: formatted, sessionId: result.room.sessionId }
}

async function renameCurrentSeminar(title: string): Promise<void> {
  const sessionId = collabSessionId.value
  if (!sessionId || !isSeminarHost.value || renamingSeminar.value) {
    return
  }
  renamingSeminar.value = true
  try {
    const next = await renameSeminarSession(sessionId, title)
    if (!next) {
      notify.errorKey('mindmate.home.renameSeminarFailed')
      return
    }
    collabRoomTitle.value = next
    notify.successKey('mindmate.home.renameSeminarSaved')
  } finally {
    renamingSeminar.value = false
  }
}

async function onSeminarMemberRoleChange(userId: number, role: SeminarBriefRole): Promise<void> {
  const sessionId = collabSessionId.value
  if (!sessionId || !isSeminarLeader.value || memberBusy.value) {
    return
  }
  memberBusy.value = true
  try {
    const ok = await updateSeminarMemberRole(sessionId, userId, role)
    if (!ok) {
      notify.errorKey('mindmate.group.roleUpdateFailed')
      return
    }
    await loadSeminarGroup(sessionId)
  } finally {
    memberBusy.value = false
  }
}

async function onSeminarMemberRemove(userId: number): Promise<void> {
  const sessionId = collabSessionId.value
  if (!sessionId || !isSeminarLeader.value || memberBusy.value) {
    return
  }
  memberBusy.value = true
  try {
    const ok = await removeSeminarGroupMember(sessionId, userId)
    if (!ok) {
      notify.errorKey('mindmate.group.memberRemoveFailed')
      return
    }
    await loadSeminarGroup(sessionId)
  } finally {
    memberBusy.value = false
  }
}

async function onSeminarMembersConfirm(userIds: number[]): Promise<void> {
  if (memberDialogMode.value === 'expand') {
    await expandSeminarGroup(userIds)
    return
  }
  await formSeminarGroup(userIds)
}

async function expandSeminarGroup(userIds: number[]): Promise<void> {
  const sessionId = collabSessionId.value
  if (!sessionId || memberBusy.value || userIds.length === 0) {
    return
  }
  memberBusy.value = true
  try {
    const ok = await addSeminarGroupMembers(sessionId, userIds)
    if (!ok) {
      notify.errorKey('mindmate.group.membersAddFailed')
      return
    }
    memberDialogOpen.value = false
    notify.successKey('mindmate.group.membersAdded')
    await loadSeminarGroup(sessionId)
  } finally {
    memberBusy.value = false
  }
}

async function formSeminarGroup(userIds: number[]): Promise<void> {
  const brief = pendingSeminarBrief.value
  if (!brief || memberBusy.value) {
    return
  }
  memberBusy.value = true
  try {
    const seeded = seminarSeedFromBrief(brief, seminarLabels())
    const room = await openStartedSeminar('organization', {
      ...seeded,
      memberUserIds: userIds,
    })
    if (!room) {
      return
    }
    const uploaded = await uploadBriefResources(room.sessionId, brief.resourceFiles)
    if (uploaded && brief.resourceFiles.length > 0) {
      bumpSeminarFolderReload()
    }
    pendingSeminarBrief.value = null
    inputText.value = ''
    memberDialogOpen.value = false
    await Promise.all(userIds.map((userId) => pokeSeminarMember(room.sessionId, userId)))
  } finally {
    memberBusy.value = false
  }
}

async function startSeminarFromHistory(payload: {
  visibility: 'organization' | 'network'
  title: string
  seedMessages: Array<{ role: string; content: string }>
}): Promise<void> {
  historyStarting.value = true
  try {
    const room = await openStartedSeminar(payload.visibility, {
      title: payload.title,
      seedMessages: payload.seedMessages,
    })
    if (room) {
      historyDialogOpen.value = false
    }
  } finally {
    historyStarting.value = false
  }
}

// Handle suggestion bubble click
function handleSuggestionSelect(suggestion: string) {
  inputText.value = suggestion
  // Focus the input and optionally send immediately
  nextTick(() => {
    sendMessage()
  })
}

onScopeDispose(bindCanvasSuggestion(handleSuggestionSelect))

// Handle file selection
async function handleFileSelect(files: FileList) {
  if (!files || files.length === 0) return

  for (const file of Array.from(files)) {
    await mindMate.uploadFile(file)
  }
}

function dragHasFiles(event: DragEvent): boolean {
  return Array.from(event.dataTransfer?.types ?? []).includes('Files')
}

function fileDragBlocked(): boolean {
  return showWelcome.value && homeMode.value === 'seminar'
}

function onFileDragEnter(event: DragEvent): void {
  if (fileDragBlocked() || !dragHasFiles(event)) {
    return
  }
  const root = event.currentTarget
  const previous = event.relatedTarget
  if (root instanceof HTMLElement && previous instanceof Node && root.contains(previous)) {
    return
  }
  fileDragActive.value = true
}

function onFileDragOver(event: DragEvent): void {
  if (!fileDragActive.value || !event.dataTransfer) {
    return
  }
  event.dataTransfer.dropEffect = 'copy'
}

function onFileDragLeave(event: DragEvent): void {
  const root = event.currentTarget
  const next = event.relatedTarget
  if (root instanceof HTMLElement && next instanceof Node && root.contains(next)) {
    return
  }
  fileDragActive.value = false
}

function onFileDrop(event: DragEvent): void {
  fileDragActive.value = false
  if (fileDragBlocked()) {
    return
  }
  if (!authStore.isAuthenticated) {
    authStore.handleTokenExpired(undefined, undefined)
    return
  }
  const files = event.dataTransfer?.files
  if (!files || files.length === 0) {
    return
  }
  const allowed = Array.from(files).filter((file) => isMindmateComposerUploadableFile(file))
  if (allowed.length < files.length) {
    notify.errorKey('mindmate.input.unsupportedFile')
  }
  if (allowed.length === 0) {
    return
  }
  const transfer = new DataTransfer()
  allowed.forEach((file) => transfer.items.add(file))
  void handleFileSelect(transfer.files)
}

// Stop generation
function stopGeneration() {
  mindMate.stopGeneration()
}

// Copy message to clipboard (diagram answers copy the PNG)
async function copyMessage(content: string) {
  try {
    await copyMindmateAssistantMessage(
      content,
      typeof window !== 'undefined' ? window.location.host : undefined
    )
    notify.successKey('notification.copied')
  } catch {
    notify.errorKey('notification.copyFailed')
  }
}

// Regenerate message
function regenerateMessage(messageId: string) {
  mindMate.regenerateMessage(messageId, diagramInputs())
}

// Handle like/dislike feedback
async function handleFeedback(messageId: string, rating: FeedbackRating) {
  const message = mindMate.messages.value.find((m) => m.id === messageId)
  if (!message) return

  // Toggle if same rating clicked again
  const newRating = message.feedback === rating ? null : rating

  const success = await mindMate.submitFeedback(messageId, newRating)
  if (success) {
    notify.success(
      newRating === 'like'
        ? t('notification.feedbackThanks')
        : newRating === 'dislike'
          ? t('notification.feedbackThanksDislike')
          : t('notification.feedbackCancelled')
    )
  }
}

// Open share modal
function cancelShareSelect(): void {
  shareSelectMode.value = false
  librarySelectMode.value = false
  deleteSelectMode.value = false
  selectedMessageIds.value = []
  shareDialogOpen.value = false
}

function beginShareSelect(messageId: string): void {
  if (!shareSelectMode.value) {
    selectedMessageIds.value = []
  }
  shareSelectMode.value = true
  librarySelectMode.value = false
  deleteSelectMode.value = false
  const pairIds = mindmateSharePairIds(mindMate.messages.value, messageId)
  const selected = new Set(selectedMessageIds.value)
  for (const id of pairIds) {
    selected.add(id)
  }
  selectedMessageIds.value = [...selected]
}

function beginLibrarySelect(message: MindMateMessage): void {
  if (!authStore.isAuthenticated) {
    notify.warningKey('mindmate.saveToLibraryNeedsLogin')
    return
  }
  if (!librarySelectMode.value) {
    selectedMessageIds.value = []
  }
  librarySelectMode.value = true
  shareSelectMode.value = false
  deleteSelectMode.value = false
  const pairIds = mindmateSharePairIds(mindMate.messages.value, message.id)
  const selected = new Set(selectedMessageIds.value)
  for (const id of pairIds) {
    selected.add(id)
  }
  selectedMessageIds.value = [...selected]
}

async function saveSelectedLibraryClip(): Promise<void> {
  const saved = await saveSelectedClip({
    title: mindMate.conversationTitle.value || displayTitle.value,
    messages: mindMate.messages.value,
    selectedIds: selectedMessageIds.value,
  })
  if (saved) {
    cancelShareSelect()
  }
}

function beginDeleteSelect(messageId: string): void {
  if (!deleteSelectMode.value) {
    selectedMessageIds.value = []
  }
  deleteSelectMode.value = true
  shareSelectMode.value = false
  librarySelectMode.value = false
  const pairIds = mindmateSharePairIds(mindMate.messages.value, messageId)
  const selected = new Set(selectedMessageIds.value)
  for (const id of pairIds) {
    selected.add(id)
  }
  selectedMessageIds.value = [...selected]
}

async function confirmDeleteSelected(): Promise<void> {
  const deleted = await deleteSelectedTurns(selectedMessageIds.value)
  if (deleted) {
    cancelShareSelect()
  }
}

function toggleShareSelect(messageId: string): void {
  selectedMessageIds.value = toggleMindmateSharePair(
    selectedMessageIds.value,
    mindmateSharePairIds(mindMate.messages.value, messageId)
  )
}

function openSelectedShare(): void {
  if (selectedMessageIds.value.length === 0) {
    return
  }
  if (shareLines.value.length === 0) {
    notify.warningKey('panels.share.selectOne')
    return
  }
  shareDialogOpen.value = true
}

const shareLines = computed(() => {
  const chosen = new Set(selectedMessageIds.value)
  const selfName = authStore.user?.username || t('mindmate.highlights.you')
  return mindMate.messages.value
    .filter(
      (message) =>
        chosen.has(message.id) && (message.role === 'user' || message.role === 'assistant')
    )
    .map((message) => {
      const raw =
        message.role === 'user' ? displayMindmateUserQueryForUi(message.content) : message.content
      const formatted = formatSeminarShareLine(raw, t)
      const authorName = message.role === 'user' ? selfName : defaultMindMateTitle.value
      return {
        key: message.id,
        role: message.role === 'user' ? ('user' as const) : ('assistant' as const),
        authorName,
        content: formatted.content,
        badge: formatted.badge,
        kind: formatted.kind,
        libraryDiagramId: formatted.libraryDiagramId,
        createdAt: message.timestamp ? new Date(message.timestamp).toISOString() : '',
        highlighted: false,
      }
    })
    .filter((line) => line.content.trim().length > 0)
})

const shareMemberCount = computed(
  () => new Set(shareLines.value.map((line) => line.authorName)).size
)

function previousUserPrompt(messageId: string): string | undefined {
  const msgIndex = mindMate.messages.value.findIndex((item) => item.id === messageId)
  for (let index = msgIndex - 1; index >= 0; index -= 1) {
    if (mindMate.messages.value[index].role === 'user') {
      return mindMate.messages.value[index].content
    }
  }
  return undefined
}

function exportWordTemplate(message: MindMateMessage) {
  void teachingDesignExport.exportAssistantMessage(
    message,
    previousUserPrompt(message.id),
    mindMateStore.currentConversationId
  )
}

function archiveTeachingDesign(message: MindMateMessage) {
  void teachingDesignExport.archiveAssistantMessage(
    message,
    previousUserPrompt(message.id),
    mindMateStore.currentConversationId
  )
}

// Start editing message
function startEdit(message: { id: string; content: string }) {
  editingMessageId.value = message.id
  editingContent.value = displayMindmateUserQueryForUi(message.content)
}

// Cancel editing
function cancelEdit() {
  editingMessageId.value = null
  editingContent.value = ''
}

// Save edited message
async function saveEdit(content: string) {
  if (!editingMessageId.value || !content.trim()) {
    cancelEdit()
    return
  }

  const messageId = editingMessageId.value
  editingMessageId.value = null
  editingContent.value = ''

  // Remove the edited user message and resend
  const msgIndex = mindMate.messages.value.findIndex((m) => m.id === messageId)
  if (msgIndex !== -1) {
    mindMate.messages.value = mindMate.messages.value.slice(0, msgIndex)
  }

  await mindMate.sendMessage(content, false, diagramInputs())
}

// Get previous user message for regeneration context
function hasPreviousUserMessage(messageId: string): boolean {
  const msgIndex = mindMate.messages.value.findIndex((m) => m.id === messageId)
  if (msgIndex <= 0) return false

  for (let i = msgIndex - 1; i >= 0; i--) {
    if (mindMate.messages.value[i].role === 'user') {
      return true
    }
  }
  return false
}

// Check if a message is the last assistant message
function isLastAssistantMessage(messageId: string): boolean {
  const assistantMessages = mindMate.messages.value.filter((m) => m.role === 'assistant')
  if (assistantMessages.length === 0) return false
  return assistantMessages[assistantMessages.length - 1].id === messageId
}
</script>

<template>
  <div
    class="mindmate-panel bg-white dark:bg-gray-800 flex flex-col h-full min-w-0 overflow-hidden"
    :class="{
      'border-l border-gray-200 dark:border-gray-700 shadow-lg': !isFullpageMode,
      'panel-mode': !isFullpageMode,
      'welcome-mode': showWelcome && !seminarChromeOpen,
    }"
  >
    <!-- Full page: start chat + centered title + seminar actions -->
    <div
      v-if="isFullpageMode"
      class="mindmate-fullpage-toolbar flex items-center h-12 px-3 gap-2 border-b border-stone-200 dark:border-gray-700 bg-white dark:bg-gray-800 shrink-0"
      :class="{
        'mindmate-fullpage-toolbar--welcome': showWelcome && !seminarChromeOpen,
      }"
    >
      <I18nTooltip
        v-if="showLibraryBack"
        k="canvas.topBar.back"
        placement="bottom"
      >
        <button
          type="button"
          class="mindmate-toolbar-icon shrink-0"
          :aria-label="t('canvas.topBar.back')"
          @click="returnToMyLibrary"
        >
          <ArrowLeft :size="18" />
        </button>
      </I18nTooltip>
      <I18nTooltip
        v-if="showNewChatIcon"
        k="mindmate.newChat"
        placement="bottom"
      >
        <button
          type="button"
          class="mindmate-toolbar-icon mindmate-toolbar-new-chat shrink-0"
          :disabled="!authStore.isAuthenticated"
          :aria-label="t('mindmate.newChat')"
          @click="startNewConversation"
        >
          <MindmateNewChatIcon :size="22" />
        </button>
      </I18nTooltip>
      <div class="flex-1" />
      <MindmateSeminarBreadcrumb
        v-if="seminarDemoOpen"
        class="mindmate-toolbar-title mindmate-toolbar-title--seminar"
        tone="toolbar"
        appearance="topic"
        visibility="network"
        :session-title="SEMINAR_DEMO_TITLE"
      />
      <MindmateSeminarBreadcrumb
        v-else-if="isCollabChatroomMode"
        class="mindmate-toolbar-title mindmate-toolbar-title--seminar"
        tone="toolbar"
        appearance="topic"
        :visibility="collabVisibility"
        :session-title="collabSessionTitle"
        :can-rename="isSeminarHost"
        :renaming="renamingSeminar"
        @rename="renameCurrentSeminar"
      />
      <MindmateSeminarBreadcrumb
        v-else-if="savedSeminar.sessionId.value"
        class="mindmate-toolbar-title mindmate-toolbar-title--seminar"
        tone="toolbar"
        appearance="topic"
        :visibility="savedSeminarVisibility"
        :cross-school="savedSeminarCrossSchool"
        :session-title="savedSeminarTitle"
      />
      <h1
        v-else-if="!showWelcome"
        class="mindmate-toolbar-title"
        :class="{ 'typing-cursor': isTypingTitle }"
      >
        {{ displayTitle }}
      </h1>
      <MindmateSeminarPanel
        v-if="!isCollabChatroomMode && !savedSeminar.sessionId.value && !seminarDemoOpen"
        ref="collabPanelRef"
        :in-conversation="inConversation"
        :conversation-title="mindMateStore.conversationTitle || displayTitle"
        :get-seed-messages="() => mapThreadToCollabSeed(mindMate.messages.value)"
        embed-in-panel
        @session-started="handleCollabSessionStarted"
        @launch-brief="openSeminarFromBrief($event, { includeThread: true })"
      />
      <div class="mindmate-toolbar-actions flex items-center gap-1.5 shrink-0">
        <MindmateSeminarRosterBar
          v-if="seminarDemoOpen"
          static-roster
          :members-open="seminarMembersPaneOpen"
          :members="seminarGroupMembers"
          :self-user-id="0"
          @toggle-members="toggleSeminarMembersPane"
        />
        <MindmateSeminarRosterBar
          v-else-if="isCollabChatroomMode"
          :members-open="seminarMembersPaneOpen"
          :members="seminarGroupMembers"
          :is-leader="isSeminarLeader"
          :self-user-id="Number(authStore.user?.id) || 0"
          :busy="memberBusy"
          @toggle-members="toggleSeminarMembersPane"
          @add-members="openAddSeminarMembers"
          @change-role="onSeminarMemberRoleChange"
          @remove-member="onSeminarMemberRemove"
        />
        <I18nTooltip
          v-if="isCollabChatroomMode && canStopCollabSession"
          k="mindmate.collabEndSeminar"
          placement="bottom"
        >
          <button
            type="button"
            class="mindmate-toolbar-icon mindmate-toolbar-end shrink-0"
            :aria-label="t('mindmate.collabEndSeminar')"
            @click="endCollabSession"
          >
            <Power :size="18" />
          </button>
        </I18nTooltip>
        <el-button
          v-if="showContinueSession"
          class="continue-session-btn shrink-0"
          size="small"
          @click="continueSavedSeminar"
        >
          <I18nText
            k="mindmate.collabContinueSession"
            dense
          />
        </el-button>
        <button
          v-if="seminarDemoOpen"
          type="button"
          class="mindmate-toolbar-text mindmate-toolbar-end shrink-0"
          @click="seminarDemoOpen = false"
        >
          <I18nText
            k="mindmate.collabLeaveSeminar"
            dense
          />
        </button>
        <button
          v-if="canLeaveCollabSession"
          type="button"
          class="mindmate-toolbar-text mindmate-toolbar-end shrink-0"
          @click="leaveCollabSession"
        >
          <I18nText
            k="mindmate.collabLeaveSeminar"
            dense
          />
        </button>
        <el-button
          v-if="showJoinSeminarButton"
          class="join-seminar-btn shrink-0"
          :disabled="!authStore.isAuthenticated"
          @click="openJoinSeminarPanel"
        >
          <I18nText
            k="mindmate.collabJoinChatroom"
            dense
          />
        </el-button>
      </div>
    </div>
    <MindmateHeader
      v-if="!isFullpageMode"
      :mode="mode"
      :title="displayTitle"
      :is-typing="isTypingTitle"
      :is-authenticated="authStore.isAuthenticated"
      :conversations="mindMate.conversations.value"
      :is-loading-history="historyLoading"
      :current-conversation-id="mindMateStore.currentConversationId"
      :show-contacts-toggle="isCollabChatroomMode"
      :members-open="seminarMembersPaneOpen"
      :show-continue-session="showContinueSession"
      @continue-session="continueSavedSeminar"
      @new-conversation="startNewConversation"
      @close="emit('close')"
      @load-history="loadConversationFromHistory"
      @delete-history="deleteConversationFromHistory"
      @toggle-members="toggleSeminarMembersPane"
      @add-members="openAddSeminarMembers"
    />

    <MindmateSeminarSavedTranscript
      v-if="savedSeminar.sessionId.value && !isCollabChatroomMode"
      class="flex-1 min-h-0 min-w-0"
      :session-id="savedSeminar.sessionId.value"
      @ownership="onSavedSeminarOwnership"
      @meta="onSavedSeminarMeta"
      @live="onSavedSeminarLive"
    />

    <!-- Collab chatroom mode (chat + right member column) -->
    <MindmateSeminarEmbed
      v-else-if="isCollabChatroomMode && collabRoomCode"
      class="flex-1 min-h-0 min-w-0"
      :room-code="collabRoomCode"
      :seed-messages="collabSeedMessages"
      :members="seminarGroupMembers"
      :is-leader="isSeminarLeader"
      :self-user-id="Number(authStore.user?.id) || 0"
      :member-busy="memberBusy"
      :brief-topic="seminarBriefTopic"
      :brief-goals="seminarBriefGoals"
      @ended="handleCollabEnded"
      @room-meta="handleCollabRoomMeta"
      @goals-change="onSeminarBriefGoals"
      @topic-change="onSeminarBriefTopic"
      @add-members="openAddSeminarMembers"
      @change-role="onSeminarMemberRoleChange"
      @remove-member="onSeminarMemberRemove"
    />

    <MindmateSeminarDemo
      v-else-if="seminarDemoOpen"
      class="flex-1 min-h-0 min-w-0"
    />

    <template v-else>
      <div
        class="mindmate-stage"
        :class="{
          'mindmate-stage--welcome': showWelcome && isFullpageMode,
          'mindmate-stage--seminar': showWelcome && isFullpageMode && homeMode === 'seminar',
          'mindmate-stage--thread': !showWelcome && isFullpageMode,
        }"
        @dragenter.prevent="onFileDragEnter"
        @dragover.prevent="onFileDragOver"
        @dragleave="onFileDragLeave"
        @drop.prevent="onFileDrop"
      >
        <div
          v-if="fileDragActive"
          class="mm-file-drop"
        >
          <I18nText k="mindmate.input.dropHint" />
        </div>
        <MindmateDeleteSelectChrome
          v-if="deleteSelectMode"
          :disabled="selectedMessageIds.length === 0"
          @cancel="cancelShareSelect"
          @confirm="confirmDeleteSelected"
        />
        <MindmateMessages
          :mode="mode"
          :messages="mindMate.messages.value"
          :user-avatar="userAvatar"
          :show-welcome="showWelcome"
          :show-mode-switch="showHomeModeSwitch"
          :home-mode="homeMode"
          :is-loading="mindMate.isLoading.value"
          :is-streaming="mindMate.isStreaming.value"
          :load-phase="mindMateLoadPhase"
          :is-loading-history="mindMate.isLoadingHistory.value"
          :editing-message-id="editingMessageId"
          :editing-content="editingContent"
          :hovered-message-id="hoveredMessageId"
          :select-mode="messageSelectMode"
          :selected-message-ids="selectedMessageIds"
          :is-last-assistant-message="isLastAssistantMessage"
          :has-previous-user-message="hasPreviousUserMessage"
          :exporting-word-template-id="exportingWordTemplateId"
          :archiving-teaching-design-id="archivingMessageId"
          :saving-to-library-id="savingToLibraryId"
          @update:home-mode="homeMode = $event"
          @open-seminar-demo="openSeminarDemo"
          @edit="startEdit"
          @cancel-edit="cancelEdit"
          @save-edit="saveEdit"
          @copy="copyMessage"
          @regenerate="regenerateMessage"
          @feedback="handleFeedback"
          @share="beginShareSelect"
          @toggle-select="toggleShareSelect"
          @export-word-template="exportWordTemplate"
          @archive-teaching-design="archiveTeachingDesign"
          @save-to-library="beginLibrarySelect"
          @delete="beginDeleteSelect"
          @message-hover="hoveredMessageId = $event"
        />

        <div class="mindmate-input-section">
          <div
            v-if="messageSelectMode && !deleteSelectMode"
            class="mm-dm-select-bar"
          >
            <span
              ><I18nText
                k="mindmate.bubble.selected"
                :params="{ n: selectedMessageIds.length }"
            /></span>
            <button
              v-if="shareSelectMode"
              type="button"
              :disabled="selectedMessageIds.length === 0"
              @click="openSelectedShare"
            >
              <Share2
                :size="14"
                aria-hidden="true"
              />
              <I18nText k="mindmate.tooltip.share" />
            </button>
            <button
              v-if="librarySelectMode"
              type="button"
              :disabled="selectedMessageIds.length === 0 || Boolean(savingToLibraryId)"
              @click="saveSelectedLibraryClip"
            >
              <FolderPlus
                :size="14"
                aria-hidden="true"
              />
              <I18nText k="mindmate.saveToLibrary" />
            </button>
            <button
              type="button"
              @click="cancelShareSelect"
            >
              <X
                :size="14"
                aria-hidden="true"
              />
              <I18nText k="mindmate.bubble.cancelSelect" />
            </button>
          </div>
          <MindmateInput
            ref="mindmateInputRef"
            v-model:input-text="inputText"
            :mode="mode"
            :is-loading="isLoading"
            :is-streaming="mindMate.isStreaming.value"
            :is-uploading="mindMate.isUploading.value"
            :pending-files="mindMate.pendingFiles.value"
            :show-suggestions="showWelcome"
            :home-mode="homeMode"
            :show-file-upload="isFullpageMode && !(showWelcome && homeMode === 'seminar')"
            :placeholder="
              showWelcome && homeMode === 'seminar' ? t('mindmate.home.seminarPlaceholder') : ''
            "
            @send="sendMessage"
            @stop="stopGeneration"
            @upload="handleFileSelect"
            @remove-file="mindMate.removeFile"
            @suggestion-select="handleSuggestionSelect"
            @seminar-start="openSeminarFromBrief"
          >
            <template
              v-if="!isFullpageMode && !isCollabChatroomMode"
              #above-compose
            >
              <MindmateDiagramContextBar
                v-model="includeDiagramInfo"
                class="mindmate-diagram-context-above-input"
              />
            </template>
          </MindmateInput>
        </div>
      </div>

      <MindmateSeminarShareDialog
        :open="shareDialogOpen"
        :title="mindMate.conversationTitle.value || displayTitle"
        :lines="shareLines"
        :member-count="shareMemberCount"
        heading-key="mindmate.shareSheet.headingDialogue"
        @close="shareDialogOpen = false"
      />
    </template>

    <MindmateSeminarMemberDialog
      v-model="memberDialogOpen"
      :busy="memberBusy"
      :invite-code="memberDialogMode === 'expand' ? collabRoomCode || '' : ''"
      :exclude-ids="memberDialogMode === 'expand' ? seminarMemberIds : []"
      :title-key="
        memberDialogMode === 'expand'
          ? 'mindmate.home.addMembers'
          : 'mindmate.home.memberDialogTitle'
      "
      :hint-key="
        memberDialogMode === 'expand'
          ? 'mindmate.home.addMembersHint'
          : 'mindmate.home.memberDialogHint'
      "
      :confirm-key="
        memberDialogMode === 'expand'
          ? 'mindmate.home.addMembersConfirm'
          : 'mindmate.home.memberDialogConfirm'
      "
      @confirm="onSeminarMembersConfirm"
    />
    <ElDialog
      v-model="historyDialogOpen"
      width="420px"
      append-to-body
      :title="t('mindmate.home.seminarSuggestHistory')"
    >
      <MindmateSeminarStartPicker
        :show-header="false"
        :starting="historyStarting"
        @start="startSeminarFromHistory"
        @back="historyDialogOpen = false"
      />
    </ElDialog>
  </div>
</template>

<style>
@import './mindmate/mindmate-welcome-layout.css';
</style>

<style scoped>
@import './mindmate/mindmate.css';

.mindmate-fullpage-toolbar {
  position: relative;
}

.mindmate-toolbar-title {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 1;
  max-width: calc(100% - 10rem);
  margin: 0;
  overflow: hidden;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.2;
  color: #1c1917;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
  pointer-events: none;
  transform: translate(-50%, -50%);
}

.dark .mindmate-toolbar-title {
  color: #f9fafb;
}

.mindmate-toolbar-title--seminar {
  display: flex;
  justify-content: center;
  pointer-events: auto;
  font-weight: 600;
}

.mindmate-toolbar-icon,
.mindmate-toolbar-text {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 32px;
  border: 1px solid #e9e5ff;
  border-radius: 10px;
  background: #fff;
  color: #6d5efc;
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.2;
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.mindmate-toolbar-icon {
  width: 32px;
  padding: 0;
}

.mindmate-toolbar-text {
  padding: 0 10px;
}

.mindmate-toolbar-icon:hover,
.mindmate-toolbar-text:hover {
  border-color: #c4b5fd;
  color: #5b4eeb;
  background: #f5f3ff;
}

.mindmate-toolbar-text.mindmate-toolbar-end:hover {
  border-color: #fca5a5;
  color: #dc2626;
  background: #fef2f2;
}

.mindmate-toolbar-icon.mindmate-toolbar-end {
  color: #78716c;
  border-color: transparent;
  background: transparent;
}

.mindmate-toolbar-icon.mindmate-toolbar-end:hover {
  color: #dc2626;
  border-color: transparent;
  background: transparent;
}

.mindmate-toolbar-icon:disabled,
.mindmate-toolbar-text:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.dark .mindmate-toolbar-icon,
.dark .mindmate-toolbar-text {
  border-color: #5b21b6;
  background: #2e1065;
  color: #ddd6fe;
}

.dark .mindmate-toolbar-icon:hover,
.dark .mindmate-toolbar-text:hover {
  border-color: #7c3aed;
  background: #4c1d95;
  color: #ede9fe;
}

.dark .mindmate-toolbar-text.mindmate-toolbar-end:hover {
  border-color: #f87171;
  color: #fecaca;
  background: #7f1d1d;
}

.dark .mindmate-toolbar-icon.mindmate-toolbar-end {
  color: #a8a29e;
  border-color: transparent;
  background: transparent;
}

.dark .mindmate-toolbar-icon.mindmate-toolbar-end:hover {
  color: #f87171;
  border-color: transparent;
  background: transparent;
}

.mindmate-toolbar-icon.mindmate-toolbar-new-chat {
  color: #6d5efc;
  border-color: transparent;
  background: transparent;
  overflow: visible;
}

.mindmate-toolbar-icon.mindmate-toolbar-new-chat:hover {
  color: #5b4eeb;
  border-color: transparent;
  background: #f5f3ff;
}

.dark .mindmate-toolbar-icon.mindmate-toolbar-new-chat {
  color: #c4b5fd;
  border-color: transparent;
  background: transparent;
}

.dark .mindmate-toolbar-icon.mindmate-toolbar-new-chat:hover {
  color: #ede9fe;
  border-color: transparent;
  background: #4c1d95;
}

.mindmate-toolbar-icon.mindmate-toolbar-new-chat:disabled:hover {
  color: #6d5efc;
  border-color: transparent;
  background: transparent;
}

.dark .mindmate-toolbar-icon.mindmate-toolbar-new-chat:disabled:hover {
  color: #c4b5fd;
  border-color: transparent;
  background: transparent;
}

.mindmate-panel.welcome-mode .mindmate-fullpage-toolbar--welcome {
  position: relative;
  z-index: 20;
  background: transparent;
  border-bottom-color: transparent;
}

.mindmate-panel.welcome-mode .mindmate-toolbar-actions {
  position: relative;
  z-index: 21;
}

.mindmate-panel.welcome-mode .continue-session-btn.el-button {
  --el-button-bg-color: #ede9fe;
  --el-button-border-color: #c4b5fd;
  --el-button-hover-bg-color: #ddd6fe;
  --el-button-hover-border-color: #a78bfa;
  --el-button-hover-text-color: #4c1d95;
  --el-button-active-bg-color: #c4b5fd;
  --el-button-active-border-color: #8b5cf6;
  --el-button-text-color: #5b21b6;
  height: 32px;
  min-height: 32px;
  padding: 0 12px;
  font-size: 13px;
  font-weight: 600;
  border-radius: 10px;
  border-width: 1px;
  border-style: solid;
  background: #ede9fe;
  box-shadow: 0 1px 2px rgba(91, 33, 182, 0.08);
}

.continue-session-btn.el-button {
  --el-button-bg-color: #ede9fe;
  --el-button-border-color: #c4b5fd;
  --el-button-hover-bg-color: #ddd6fe;
  --el-button-hover-border-color: #a78bfa;
  --el-button-hover-text-color: #4c1d95;
  --el-button-active-bg-color: #c4b5fd;
  --el-button-active-border-color: #8b5cf6;
  --el-button-text-color: #5b21b6;
  font-weight: 600;
  border-radius: 10px;
  height: 32px;
  min-height: 32px;
  padding: 0 12px;
  font-size: 13px;
  line-height: 1.2;
  background: #ede9fe;
  box-shadow: 0 1px 2px rgba(91, 33, 182, 0.08);
}

.dark .continue-session-btn.el-button {
  --el-button-bg-color: #312e81;
  --el-button-border-color: #6366f1;
  --el-button-hover-bg-color: #3730a3;
  --el-button-hover-border-color: #818cf8;
  --el-button-hover-text-color: #e0e7ff;
  --el-button-active-bg-color: #4338ca;
  --el-button-active-border-color: #a5b4fc;
  --el-button-text-color: #e0e7ff;
  background: #312e81;
}

.dark .mindmate-panel.welcome-mode .continue-session-btn.el-button {
  --el-button-bg-color: #312e81;
  --el-button-border-color: #6366f1;
  --el-button-hover-bg-color: #3730a3;
  --el-button-hover-border-color: #818cf8;
  --el-button-hover-text-color: #e0e7ff;
  --el-button-active-bg-color: #4338ca;
  --el-button-active-border-color: #a5b4fc;
  --el-button-text-color: #e0e7ff;
  background: #312e81;
}
</style>

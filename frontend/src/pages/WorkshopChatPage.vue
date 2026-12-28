<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ElMessage } from 'element-plus'

import { CirclePlus } from '@element-plus/icons-vue'

import {
  BookOpen,
  Keyboard,
  MessageSquarePlus,
  MoreVertical,
  School,
  User,
  Users,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import UserAvatarGlyph from '@/components/common/UserAvatarGlyph.vue'
import OrgContactsPanel from '@/components/social/OrgContactsPanel.vue'
import {
  ChannelBrowser,
  ChannelMemberList,
  ChatComposeBox,
  ChatMessageList,
  TopicCard,
} from '@/components/workshop-chat'
import ChannelActionsPopover from '@/components/workshop-chat/ChannelActionsPopover.vue'
import TeachingGroupLanding from '@/components/workshop-chat/TeachingGroupLanding.vue'
import WorkshopGearMenu from '@/components/workshop-chat/WorkshopGearMenu.vue'
import WorkshopInboxWelcome from '@/components/workshop-chat/WorkshopInboxWelcome.vue'
import WorkshopPersonalMenu from '@/components/workshop-chat/WorkshopPersonalMenu.vue'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import { useLanguage } from '@/composables/core/useLanguage'
import { ensureMarkdownRenderer } from '@/composables/core/useMarkdown'
import { useWorkshopChatComposable } from '@/composables/workshop/useWorkshopChat'
import { intlLocaleForUiCode } from '@/i18n'
import { bilingualNotifyMessage, joinNotifyMessages } from '@/i18n/bilingualNotifyMessage'
import type { LocaleCode } from '@/i18n/locales'
import { useAuthStore } from '@/stores/auth'
import {
  type ChatMessage,
  type DirectMessageItem,
  useWorkshopChatStore,
} from '@/stores/workshopChat'
import { apiRequest } from '@/utils/apiClient'
import { formatInBeijing } from '@/utils/beijingClock'
import { formatDeadlineRelative, lessonStudyDeadlineBadge } from '@/utils/lessonStudyDeadline'
import {
  normalizeWorkshopNarrowQuery,
  normalizeWorkshopRouteQuery,
  parseWorkshopChatRouteQuery,
  parseWorkshopMessageFocus,
  workshopChatHrefFromState,
  workshopQueryFromState,
  workshopRouteQueriesEqual,
} from '@/utils/workshopChatRoute'
import { orgMemberById } from '@/utils/workshopDmInbox'

const UserSettingsModal = defineAsyncComponent(
  () => import('@/components/settings/UserSettingsModal.vue')
)
const ProductRoadmapModal = defineAsyncComponent(
  () => import('@/components/auth/ProductRoadmapModal.vue')
)
const ChannelSettingsDialog = defineAsyncComponent(
  () => import('@/components/workshop-chat/ChannelSettingsDialog.vue')
)
const CreateChannelDialog = defineAsyncComponent(
  () => import('@/components/workshop-chat/CreateChannelDialog.vue')
)
const TeachingGroupsManageDialog = defineAsyncComponent(
  () => import('@/components/workshop-chat/TeachingGroupsManageDialog.vue')
)
const TopicEditDialog = defineAsyncComponent(
  () => import('@/components/workshop-chat/TopicEditDialog.vue')
)

const { t, currentLanguage } = useLanguage()

const intlLocale = computed(() => intlLocaleForUiCode(currentLanguage.value as LocaleCode))
const route = useRoute()
const router = useRouter()
const store = useWorkshopChatStore()
const authStore = useAuthStore()
const ws = useWorkshopChatComposable()

const applyingWorkshopRoute = ref(false)

const messageListRef = ref<InstanceType<typeof ChatMessageList>>()
const loadingMessages = ref(false)
const loadingOlderMessages = ref(false)

const showNewTopicDialog = ref(false)
const newTopicTitle = ref('')
const newTopicDescription = ref('')
const creatingTopic = ref(false)

const isAdmin = computed(() => authStore.isAdmin)
const isManager = computed(() => authStore.isManager)

const showRightSidebar = ref(true)

let lastReadChannelSent = { channelId: 0, messageId: 0 }

function handleScrolledToLatest(messageId: number): void {
  const channelId = store.currentChannelId
  if (channelId == null || !store.mainChannelFeedActive) {
    return
  }
  if (lastReadChannelSent.channelId === channelId && lastReadChannelSent.messageId === messageId) {
    return
  }
  lastReadChannelSent = { channelId, messageId }
  ws.sendReadChannel(channelId, messageId)
}
const showChannelSettings = ref(false)
const channelSettingsId = ref<number>(0)
const showTopicEdit = ref(false)
const topicEditMode = ref<'rename' | 'move'>('rename')
const topicEditId = ref(0)
const topicEditChannelId = ref(0)
const showChannelHeaderPopover = ref(false)
const showAccountModal = ref(false)
const showProductRoadmapModal = ref(false)
const showTeachingGroupsManage = ref(false)

const messageSearchQuery = ref('')
const topicSearchServerResults = ref<ChatMessage[] | null>(null)
const dmSearchServerResults = ref<DirectMessageItem[] | null>(null)
const channelSearchServerResults = ref<ChatMessage[] | null>(null)
/** When opening a topic from channel search, load history around this message id. */
const pendingTopicFocusMessageId = ref<number | null>(null)
/** When opening main channel stream from search, anchor load around this message id. */
const pendingMainChannelFocusMessageId = ref<number | null>(null)
const pendingDmFocusMessageId = ref<number | null>(null)
/** When set, strip `message` query + hash after scroll (URL deep link only). */
const messageIdToStripFromUrlAfterFocus = ref<number | null>(null)
const TOPIC_FOCUS_NUM_BEFORE = 45
const TOPIC_FOCUS_NUM_AFTER = 25
const messageSearchLoading = ref(false)
let messageSearchDebounce: ReturnType<typeof setTimeout> | null = null

function clearMessageSearchDebounce(): void {
  if (messageSearchDebounce != null) {
    clearTimeout(messageSearchDebounce)
    messageSearchDebounce = null
  }
}
const workshopSettingsPanel = ref<null | 'notifications' | 'preferences'>(null)
const showShortcutsHelp = ref(false)
const contactProfileUserId = ref<number | null>(null)

const composeDraftKey = computed(() => {
  if (store.currentDMPartnerId != null) {
    return `dm:${store.currentDMPartnerId}`
  }
  if (store.currentChannelId != null && store.currentTopicId != null) {
    return `topic:${store.currentChannelId}:${store.currentTopicId}`
  }
  if (store.currentChannelId != null && store.mainChannelFeedActive) {
    return `channel-stream:${store.currentChannelId}`
  }
  return undefined
})

const workshopSettingsDialogVisible = computed({
  get: () => workshopSettingsPanel.value !== null,
  set: (v: boolean) => {
    if (!v) workshopSettingsPanel.value = null
  },
})

const contactProfileMember = computed(() => {
  const id = contactProfileUserId.value
  if (id == null) return null
  return store.orgMembers.find((m) => m.id === id) ?? null
})

const contactProfileDialogVisible = computed({
  get: () => contactProfileUserId.value !== null,
  set: (v: boolean) => {
    if (!v) contactProfileUserId.value = null
  },
})

function filterMessagesBySearch<T extends { content: string }>(msgs: T[]): T[] {
  const q = messageSearchQuery.value.trim().toLowerCase()
  if (!q) return msgs
  return msgs.filter((m) => m.content.toLowerCase().includes(q))
}

const displayTopicMessages = computed((): ChatMessage[] => {
  const server = topicSearchServerResults.value
  if (server !== null) {
    return server
  }
  return filterMessagesBySearch(store.topicMessages)
})

const displayDmMessages = computed((): DirectMessageItem[] => {
  const server = dmSearchServerResults.value
  if (server !== null) {
    return server
  }
  return filterMessagesBySearch(store.dmMessages)
})

const displayChannelStreamMessages = computed((): ChatMessage[] =>
  filterMessagesBySearch(store.channelMessages)
)

const messageListLoading = computed(() => loadingMessages.value || messageSearchLoading.value)

const lessonStudyMetaChannel = computed(() => {
  const ch = store.currentChannel
  if (!ch?.parent_id) {
    return null
  }
  return ch
})

function copyAbsoluteWorkshopHref(state: Parameters<typeof workshopChatHrefFromState>[0]): void {
  const href = workshopChatHrefFromState(state)
  const url = `${window.location.origin}${href}`
  void navigator.clipboard.writeText(url).then(() => {
    ElMessage.success({ message: bilingualNotifyMessage('workshop.linkCopied') })
  })
}

function onGearNavigate(page: string): void {
  if (page === 'notifications' || page === 'preferences') {
    workshopSettingsPanel.value = page
  }
}

/** Gear: 课例/频道设置 when a concrete channel is selected (not 教研组 landing-only). */
const showGearChannelSettings = computed(
  () =>
    authStore.isAdminOrManager &&
    store.activeTab === 'channels' &&
    store.currentDMPartnerId == null &&
    store.currentChannelId != null
)

function openChannelSettingsFromGear(): void {
  const id = store.currentChannelId ?? store.teachingGroupLandingId
  if (id == null) {
    ElMessage.info({ message: bilingualNotifyMessage('workshop.selectChannelForSettings') })
    return
  }
  handleOpenChannelSettings(id)
}

function handleManageUserFromDirectory(_userId: number): void {
  void router.push({ name: 'Admin', query: { tab: 'users' } })
}

function onGlobalKeydown(ev: KeyboardEvent): void {
  if (ev.ctrlKey || ev.metaKey || ev.altKey) return
  const el = ev.target as HTMLElement | null
  if (!el) return
  const tag = el.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
  if (el.isContentEditable) return
  if (ev.key === '?' || (ev.shiftKey && ev.key === '/')) {
    showShortcutsHelp.value = true
    ev.preventDefault()
  }
}

type CenterView =
  'empty' | 'inbox' | 'teaching-group' | 'channel' | 'channel-stream' | 'topic' | 'dm' | 'browse'

const centerView = computed<CenterView>(() => {
  if (store.workshopHomeViewActive) return 'inbox'
  if (store.showChannelBrowser) return 'browse'
  if (store.currentDMPartnerId) return 'dm'
  if (store.currentTopicId && store.currentChannelId) return 'topic'
  if (store.currentChannelId && store.mainChannelFeedActive && store.currentTopicId == null) {
    return 'channel-stream'
  }
  if (store.currentChannelId) return 'channel'
  if (store.teachingGroupLandingId != null) return 'teaching-group'
  return 'empty'
})

const lessonStudyChannelHeaderLine = computed(() => {
  const ch = lessonStudyMetaChannel.value
  if (!ch || (centerView.value !== 'channel' && centerView.value !== 'channel-stream')) {
    return null
  }
  const badge = lessonStudyDeadlineBadge(ch)
  if (badge.kind === 'done') {
    return t('workshop.deadlineBadgeDone')
  }
  if (!ch.deadline) {
    return t('workshop.lessonStudyNoDeadline')
  }
  const rel = formatDeadlineRelative(ch.deadline, intlLocale.value)
  if (badge.kind === 'overdue') {
    return `${t('workshop.lessonStudyDue')}: ${rel} (${t('workshop.deadlineBadgeOverdue')})`
  }
  if (badge.kind === 'soon') {
    return `${t('workshop.lessonStudyDue')}: ${rel}`
  }
  return `${t('workshop.lessonStudyDue')}: ${rel}`
})

const lessonStudyTopicBannerLine = computed(() => {
  const ch = lessonStudyMetaChannel.value
  if (!ch || centerView.value !== 'topic') {
    return null
  }
  const badge = lessonStudyDeadlineBadge(ch)
  if (badge.kind === 'done') {
    return t('workshop.deadlineBadgeDone')
  }
  if (!ch.deadline) {
    return t('workshop.lessonStudyNoDeadline')
  }
  const rel = formatDeadlineRelative(ch.deadline, intlLocale.value)
  if (badge.kind === 'overdue') {
    return `${t('workshop.lessonStudyDue')}: ${rel} · ${t('workshop.deadlineBadgeOverdue')}`
  }
  return `${t('workshop.lessonStudyDue')}: ${rel}`
})

watch(
  () => [store.currentChannelId, store.currentTopicId, store.currentDMPartnerId] as const,
  () => {
    clearMessageSearchDebounce()
    topicSearchServerResults.value = null
    dmSearchServerResults.value = null
    channelSearchServerResults.value = null
    messageSearchLoading.value = false
  }
)

watch(
  [
    messageSearchQuery,
    centerView,
    () => store.currentChannelId,
    () => store.currentTopicId,
    () => store.currentDMPartnerId,
  ],
  () => {
    clearMessageSearchDebounce()
    const view = centerView.value
    const q = messageSearchQuery.value.trim()

    if (view !== 'topic' && view !== 'dm' && view !== 'channel') {
      topicSearchServerResults.value = null
      dmSearchServerResults.value = null
      channelSearchServerResults.value = null
      messageSearchLoading.value = false
      return
    }

    if (q.length < 2) {
      topicSearchServerResults.value = null
      dmSearchServerResults.value = null
      channelSearchServerResults.value = null
      messageSearchLoading.value = false
      return
    }

    const ch = store.currentChannelId
    const tp = store.currentTopicId
    const dmPid = store.currentDMPartnerId

    messageSearchDebounce = setTimeout(() => {
      messageSearchDebounce = null
      void (async () => {
        messageSearchLoading.value = true
        try {
          if (view === 'topic' && ch != null && tp != null) {
            const rows = await store.searchTopicMessages(ch, tp, q)
            if (
              messageSearchQuery.value.trim() === q &&
              centerView.value === 'topic' &&
              store.currentChannelId === ch &&
              store.currentTopicId === tp
            ) {
              topicSearchServerResults.value = rows
              dmSearchServerResults.value = null
              channelSearchServerResults.value = null
            }
          } else if (view === 'dm' && dmPid != null) {
            const rows = await store.searchDMMessages(dmPid, q)
            if (
              messageSearchQuery.value.trim() === q &&
              centerView.value === 'dm' &&
              store.currentDMPartnerId === dmPid
            ) {
              dmSearchServerResults.value = rows
              topicSearchServerResults.value = null
              channelSearchServerResults.value = null
            }
          } else if (view === 'channel' && ch != null) {
            const rows = await store.searchChannelMessages(ch, q)
            if (
              messageSearchQuery.value.trim() === q &&
              centerView.value === 'channel' &&
              store.currentChannelId === ch
            ) {
              channelSearchServerResults.value = rows
              topicSearchServerResults.value = null
              dmSearchServerResults.value = null
            }
          }
        } finally {
          messageSearchLoading.value = false
        }
      })()
    }, 300)
  }
)

const currentTopicDetail = computed(() => {
  if (!store.currentTopicId) return null
  return store.topics.find((tp) => tp.id === store.currentTopicId) ?? null
})

const currentDMPartner = computed(() => {
  if (!store.currentDMPartnerId) return null
  const existing = store.dmConversations.find((c) => c.partner_id === store.currentDMPartnerId)
  if (existing) return existing
  const member = orgMemberById(store.orgMembers, store.currentDMPartnerId)
  return {
    partner_id: store.currentDMPartnerId,
    partner_name: member?.name || '',
    partner_avatar: member?.avatar ?? null,
    last_message: { content: null, created_at: null, is_mine: false },
    unread_count: 0,
  }
})

const channelStatusConfig: Record<string, { labelKey: string; color: string }> = {
  open: { labelKey: 'workshop.statusOpen', color: '#22c55e' },
  in_progress: { labelKey: 'workshop.statusInProgress', color: '#eab308' },
  completed: { labelKey: 'workshop.statusCompleted', color: '#a8a29e' },
  archived: { labelKey: 'workshop.statusArchived', color: '#d6d3d1' },
}

const parentGroupName = computed(() => {
  if (!store.currentChannelId) return null
  const group = store.findParentGroup(store.currentChannelId)
  return group?.name ?? null
})

function applyOrgScopeFromProfile(): void {
  const raw = authStore.user?.schoolId
  if (!raw) return
  const id = parseInt(raw, 10)
  if (!Number.isNaN(id)) {
    store.setAdminOrgId(id)
  }
}

function resolveAdminOrgSelection(): void {
  if (!isAdmin.value || store.adminOrgs.length === 0) return
  const valid = new Set(store.adminOrgs.map((o) => o.id))
  if (store.adminOrgId != null && valid.has(store.adminOrgId)) return
  const raw = authStore.user?.schoolId
  const sid = raw ? parseInt(raw, 10) : NaN
  const byProfile = !Number.isNaN(sid) ? store.adminOrgs.find((o) => o.id === sid) : undefined
  store.setAdminOrgId((byProfile ?? store.adminOrgs[0]).id)
}

function syncWorkshopUrlFromStore(): void {
  if (applyingWorkshopRoute.value) return
  const next = workshopQueryFromState({
    currentChannelId: store.currentChannelId,
    currentTopicId: store.currentTopicId,
    currentDMPartnerId: store.currentDMPartnerId,
    showChannelBrowser: store.showChannelBrowser,
    workshopHomeViewActive: store.workshopHomeViewActive,
    mainChannelFeedActive: store.mainChannelFeedActive,
    teachingGroupLandingId: store.teachingGroupLandingId,
  })
  const cur = normalizeWorkshopNarrowQuery(route.query)
  if (workshopRouteQueriesEqual(cur, next)) return
  router.replace({ name: 'WorkshopChat', query: next })
}

function stripWorkshopMessageFromUserUrl(): void {
  const next = normalizeWorkshopRouteQuery(route.query)
  delete next.message
  void router.replace({ name: 'WorkshopChat', query: next, hash: '' })
}

function maybeStripMessageFromUrlAfterFocus(expectedId: number): void {
  if (messageIdToStripFromUrlAfterFocus.value === expectedId) {
    messageIdToStripFromUrlAfterFocus.value = null
    stripWorkshopMessageFromUserUrl()
  }
}

async function applyWorkshopRouteFromQuery(): Promise<void> {
  applyingWorkshopRoute.value = true
  try {
    const parsed = parseWorkshopChatRouteQuery(route.query)
    const msgFocus = parseWorkshopMessageFocus(route)
    messageIdToStripFromUrlAfterFocus.value = null
    switch (parsed.kind) {
      case 'home':
        store.openWorkshopInboxHome()
        break
      case 'browse':
        store.leaveWorkshopHomeView()
        store.showChannelBrowser = true
        store.selectChannel(null)
        store.selectDMPartner(null)
        break
      case 'teachingGroup': {
        const g = store.findChannelById(parsed.groupId)
        if (!g || g.parent_id != null || g.channel_type === 'announce') {
          store.openWorkshopInboxHome()
          void router.replace({ name: 'WorkshopChat', query: {} })
          break
        }
        store.showChannelBrowser = false
        await store.openTeachingGroupLanding(parsed.groupId)
        store.activeTab = 'channels'
        break
      }
      case 'dm': {
        store.showChannelBrowser = false
        if (msgFocus != null) {
          pendingDmFocusMessageId.value = msgFocus
          messageIdToStripFromUrlAfterFocus.value = msgFocus
        }
        store.selectDMPartner(parsed.partnerId)
        store.selectChannel(null)
        store.activeTab = 'dms'
        {
          const member = orgMemberById(store.orgMembers, parsed.partnerId)
          const conv = store.dmConversations.find((row) => row.partner_id === parsed.partnerId)
          store.ensurePartnerConversation(
            parsed.partnerId,
            conv?.partner_name || member?.name,
            conv?.partner_avatar || member?.avatar
          )
        }
        break
      }
      case 'channel': {
        const ch = store.findChannelById(parsed.channelId)
        if (!ch) {
          store.openWorkshopInboxHome()
          void router.replace({ name: 'WorkshopChat', query: {} })
          break
        }
        store.showChannelBrowser = false
        store.selectChannel(parsed.channelId)
        if (parsed.topicId != null) {
          if (msgFocus != null) {
            pendingTopicFocusMessageId.value = msgFocus
            messageIdToStripFromUrlAfterFocus.value = msgFocus
          }
          store.selectTopic(parsed.topicId)
        } else if (parsed.mainStream) {
          if (msgFocus != null) {
            pendingMainChannelFocusMessageId.value = msgFocus
            messageIdToStripFromUrlAfterFocus.value = msgFocus
          }
          store.openMainChannelFeed()
        }
        break
      }
    }
  } finally {
    applyingWorkshopRoute.value = false
  }
}

onMounted(async () => {
  void ensureMarkdownRenderer()
  store.loading = true
  applyOrgScopeFromProfile()
  if (isAdmin.value) {
    await store.fetchAdminOrgs()
    resolveAdminOrgSelection()
  }
  await store.initializeDefaults()
  await Promise.all([store.fetchChannels(), store.fetchDMConversations(), store.fetchOrgMembers()])
  await applyWorkshopRouteFromQuery()
  store.hydrateLastSeenOnlineFromStorage()
  ws.connect()
  store.loading = false
  window.addEventListener('keydown', onGlobalKeydown)
})

onUnmounted(() => {
  clearMessageSearchDebounce()
  window.removeEventListener('keydown', onGlobalKeydown)
})

watch(
  () => ({
    currentChannelId: store.currentChannelId,
    currentTopicId: store.currentTopicId,
    currentDMPartnerId: store.currentDMPartnerId,
    showChannelBrowser: store.showChannelBrowser,
    workshopHomeViewActive: store.workshopHomeViewActive,
    mainChannelFeedActive: store.mainChannelFeedActive,
    teachingGroupLandingId: store.teachingGroupLandingId,
  }),
  () => {
    if (store.loading) return
    syncWorkshopUrlFromStore()
  },
  { deep: true }
)

watch(
  () => route.query,
  (q) => {
    if (store.loading || applyingWorkshopRoute.value) return
    const newQ = normalizeWorkshopNarrowQuery(q)
    const fromStore = workshopQueryFromState({
      currentChannelId: store.currentChannelId,
      currentTopicId: store.currentTopicId,
      currentDMPartnerId: store.currentDMPartnerId,
      showChannelBrowser: store.showChannelBrowser,
      workshopHomeViewActive: store.workshopHomeViewActive,
      mainChannelFeedActive: store.mainChannelFeedActive,
      teachingGroupLandingId: store.teachingGroupLandingId,
    })
    if (workshopRouteQueriesEqual(newQ, fromStore)) return
    void applyWorkshopRouteFromQuery()
  },
  { deep: true }
)

watch(
  () => store.currentChannelId,
  async (channelId, prevChannelId) => {
    if (prevChannelId != null && channelId !== prevChannelId) {
      pendingTopicFocusMessageId.value = null
      pendingMainChannelFocusMessageId.value = null
      pendingDmFocusMessageId.value = null
      messageIdToStripFromUrlAfterFocus.value = null
    }
    if (!channelId) {
      pendingTopicFocusMessageId.value = null
      pendingMainChannelFocusMessageId.value = null
      if (store.currentDMPartnerId == null) {
        pendingDmFocusMessageId.value = null
        messageIdToStripFromUrlAfterFocus.value = null
      }
      return
    }
    pendingDmFocusMessageId.value = null
    store.showChannelBrowser = false
    loadingMessages.value = true
    await Promise.all([
      store.fetchChannelMessages(channelId),
      store.fetchTopics(channelId),
      store.fetchChannelMembers(channelId),
    ])
    loadingMessages.value = false
  }
)

watch(
  () => store.currentTopicId,
  async (topicId) => {
    if (!topicId || !store.currentChannelId) return
    const focusId = pendingTopicFocusMessageId.value
    pendingTopicFocusMessageId.value = null
    loadingMessages.value = true
    try {
      if (focusId != null) {
        await store.fetchTopicMessages(
          store.currentChannelId,
          topicId,
          focusId,
          TOPIC_FOCUS_NUM_BEFORE,
          TOPIC_FOCUS_NUM_AFTER
        )
      } else {
        await store.fetchTopicMessages(store.currentChannelId, topicId)
      }
      await store.markTopicRead(store.currentChannelId, topicId)
    } finally {
      loadingMessages.value = false
    }
    if (focusId != null) {
      await nextTick()
      messageListRef.value?.scrollToMessageId(focusId)
      maybeStripMessageFromUrlAfterFocus(focusId)
    }
  }
)

watch(
  () => store.currentDMPartnerId,
  async (partnerId) => {
    if (partnerId != null) {
      pendingTopicFocusMessageId.value = null
      pendingMainChannelFocusMessageId.value = null
    }
    if (!partnerId) return
    const focusDm = pendingDmFocusMessageId.value
    pendingDmFocusMessageId.value = null
    store.showChannelBrowser = false
    loadingMessages.value = true
    try {
      if (focusDm != null) {
        await store.fetchDMMessages(
          partnerId,
          focusDm,
          TOPIC_FOCUS_NUM_BEFORE,
          TOPIC_FOCUS_NUM_AFTER
        )
      } else {
        await store.fetchDMMessages(partnerId)
      }
    } finally {
      loadingMessages.value = false
    }
    if (focusDm != null) {
      await nextTick()
      messageListRef.value?.scrollToMessageId(focusDm)
      maybeStripMessageFromUrlAfterFocus(focusDm)
    }
  }
)

watch(
  () => store.requestOpenContacts,
  (open) => {
    if (!open) {
      return
    }
    showRightSidebar.value = true
    store.requestOpenContacts = false
  }
)

watch(
  () => store.dialogChannelSettingsId,
  (id) => {
    if (id) {
      channelSettingsId.value = id
      showChannelSettings.value = true
      store.dialogChannelSettingsId = null
    }
  }
)

watch(
  () => store.dialogTopicEdit,
  (editState) => {
    if (editState) {
      topicEditId.value = editState.topicId
      topicEditChannelId.value = editState.channelId
      topicEditMode.value = editState.mode
      showTopicEdit.value = true
      store.dialogTopicEdit = null
    }
  }
)

watch(
  () => store.newTopicDialogRequestChannelId,
  (channelId) => {
    if (channelId == null) {
      return
    }
    store.selectChannel(channelId)
    store.selectTopic(null)
    newTopicTitle.value = ''
    newTopicDescription.value = ''
    showNewTopicDialog.value = true
    store.clearNewTopicDialogRequest()
  }
)

watch(
  () => [store.mainChannelFeedActive, store.currentChannelId] as const,
  async ([feed, ch]) => {
    if (!feed || !ch) return
    void store.markChannelReadAll(ch)
    const focusId = pendingMainChannelFocusMessageId.value
    if (focusId == null) return
    pendingMainChannelFocusMessageId.value = null
    loadingMessages.value = true
    try {
      await store.fetchChannelMessages(ch, focusId, TOPIC_FOCUS_NUM_BEFORE, TOPIC_FOCUS_NUM_AFTER)
    } finally {
      loadingMessages.value = false
    }
    await nextTick()
    messageListRef.value?.scrollToMessageId(focusId)
    maybeStripMessageFromUrlAfterFocus(focusId)
  }
)

async function showSendMentionError(res: Response): Promise<boolean> {
  try {
    const data = (await res.json()) as {
      detail?: { code?: string; unknown?: string[]; ambiguous?: string[] }
    }
    const d = data.detail
    if (d?.code === 'invalid_mentions') {
      const parts: Array<ReturnType<typeof bilingualNotifyMessage>> = []
      if (d.unknown?.length) {
        parts.push(bilingualNotifyMessage('workshop.mentionUnknown', { 0: d.unknown.join(', ') }))
      }
      if (d.ambiguous?.length) {
        parts.push(
          bilingualNotifyMessage('workshop.mentionAmbiguous', { 0: d.ambiguous.join(', ') })
        )
      }
      ElMessage.warning({
        message:
          parts.length > 0
            ? joinNotifyMessages(parts)
            : bilingualNotifyMessage('workshop.messageSendFailed'),
      })
      return true
    }
  } catch {
    /* ignore parse errors */
  }
  return false
}

async function handleSendChannelMessage(content: string): Promise<void> {
  if (!store.currentChannelId) return
  const res = await apiRequest(`/api/workshop-chat/channels/${store.currentChannelId}/messages`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  })
  if (!res.ok) {
    if (!(await showSendMentionError(res))) {
      ElMessage.error({ message: bilingualNotifyMessage('workshop.messageSendFailed') })
    }
    return
  }
  const sent = (await res.json()) as ChatMessage
  store.addIncomingChannelMessage(sent)
  messageListRef.value?.scrollToBottom()
}

async function handleSendTopicMessage(content: string): Promise<void> {
  if (!store.currentChannelId || !store.currentTopicId) return
  if (store.currentChannel?.channel_type === 'announce' && !isAdmin.value) return
  const res = await apiRequest(
    `/api/workshop-chat/channels/${store.currentChannelId}/topics/${store.currentTopicId}/messages`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content }),
    }
  )
  if (!res.ok) {
    if (!(await showSendMentionError(res))) {
      ElMessage.error({ message: bilingualNotifyMessage('workshop.messageSendFailed') })
    }
    return
  }
  const sent = (await res.json()) as ChatMessage
  store.addIncomingTopicMessage(sent)
  messageListRef.value?.scrollToBottom()
}

async function handleSendDM(content: string): Promise<void> {
  if (!store.currentDMPartnerId) return
  const res = await apiRequest(`/api/workshop-chat/dm/${store.currentDMPartnerId}/messages`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  })
  if (!res.ok) {
    if (!(await showSendMentionError(res))) {
      ElMessage.error({ message: bilingualNotifyMessage('workshop.messageSendFailed') })
    }
    return
  }
  const sent = (await res.json()) as DirectMessageItem
  store.addIncomingDM(sent)
  messageListRef.value?.scrollToBottom()
}

async function handleDeleteMessage(messageId: number): Promise<void> {
  if (store.currentDMPartnerId != null && store.currentChannelId == null) {
    return
  }
  try {
    await swissGlassConfirm(
      t('workshop.deleteMessageConfirm'),
      t('workshop.deleteMessageConfirm'),
      {
        confirmButtonText: t('common.confirm'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
    const ok = await store.deleteMessage(messageId)
    if (!ok) {
      ElMessage.error({ message: bilingualNotifyMessage('workshop.messageSendFailed') })
    }
  } catch {
    /* cancelled */
  }
}

function handleSelectChannel(channelId: number): void {
  store.selectChannel(channelId)
  store.selectDMPartner(null)
  store.showChannelBrowser = false
}

function handleSelectTopic(channelId: number, topicId: number): void {
  store.selectChannel(channelId)
  store.selectTopic(topicId)
  store.selectDMPartner(null)
}

const CHANNEL_SEARCH_SNIPPET_LEN = 140

function workshopMessageSnippet(content: string): string {
  const one = content.replace(/\s+/g, ' ').trim()
  if (one.length <= CHANNEL_SEARCH_SNIPPET_LEN) {
    return one
  }
  return `${one.slice(0, CHANNEL_SEARCH_SNIPPET_LEN)}…`
}

function topicTitleForChannelSearchHit(msg: ChatMessage): string {
  if (msg.topic_id == null) {
    return t('workshop.mainChannelStream')
  }
  const tp = store.topics.find((x) => x.id === msg.topic_id)
  return tp?.title ?? t('workshop.selectTopic')
}

function formatSearchHitTime(iso: string): string {
  return formatInBeijing(iso, undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

function handleChannelSearchHitClick(msg: ChatMessage): void {
  const cid = store.currentChannelId
  if (cid == null) {
    return
  }
  if (msg.topic_id == null) {
    if (store.currentChannelId === cid && store.mainChannelFeedActive) {
      void (async () => {
        loadingMessages.value = true
        try {
          await store.fetchChannelMessages(
            cid,
            msg.id,
            TOPIC_FOCUS_NUM_BEFORE,
            TOPIC_FOCUS_NUM_AFTER
          )
        } finally {
          loadingMessages.value = false
        }
        await nextTick()
        messageListRef.value?.scrollToMessageId(msg.id)
      })()
      return
    }
    pendingMainChannelFocusMessageId.value = msg.id
    store.openMainChannelFeed()
    return
  }
  const focusTopicId = msg.topic_id
  if (
    store.currentChannelId === cid &&
    store.currentTopicId === focusTopicId &&
    focusTopicId != null
  ) {
    void (async () => {
      loadingMessages.value = true
      try {
        await store.fetchTopicMessages(
          cid,
          focusTopicId,
          msg.id,
          TOPIC_FOCUS_NUM_BEFORE,
          TOPIC_FOCUS_NUM_AFTER
        )
        await store.markTopicRead(cid, focusTopicId)
      } finally {
        loadingMessages.value = false
      }
      await nextTick()
      messageListRef.value?.scrollToMessageId(msg.id)
    })()
    return
  }
  pendingTopicFocusMessageId.value = msg.id
  handleSelectTopic(cid, msg.topic_id)
}

function handleJoinChannel(channelId: number): void {
  store.joinChannel(channelId)
}

function handleLeaveChannel(channelId: number): void {
  store.leaveChannel(channelId)
  if (store.currentChannelId === channelId) {
    store.selectChannel(null)
  }
}

function handleStartDMPicker(): void {
  store.activeTab = 'dms'
  showRightSidebar.value = true
}

function handleStartDM(memberId: number): void {
  if (memberId === Number(authStore.user?.id)) return
  const member = orgMemberById(store.orgMembers, memberId)
  store.leaveWorkshopHomeView()
  store.selectDMPartner(memberId)
  store.selectChannel(null)
  store.activeTab = 'dms'
  store.showChannelBrowser = false
  store.ensurePartnerConversation(memberId, member?.name, member?.avatar)
}

async function handleCreateTopic(): Promise<void> {
  if (!store.currentChannelId || !newTopicTitle.value.trim()) return
  creatingTopic.value = true
  const body = {
    title: newTopicTitle.value.trim(),
    description: newTopicDescription.value.trim() || null,
  }

  await apiRequest(`/api/workshop-chat/channels/${store.currentChannelId}/topics`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  await store.fetchTopics(store.currentChannelId, { force: true })
  showNewTopicDialog.value = false
  newTopicTitle.value = ''
  newTopicDescription.value = ''
  creatingTopic.value = false
}

function handleTypingChannel(): void {
  if (store.currentChannelId) ws.sendTypingChannel(store.currentChannelId)
}

function handleTypingTopic(): void {
  if (store.currentChannelId && store.currentTopicId)
    ws.sendTypingTopic(store.currentChannelId, store.currentTopicId)
}

function handleTypingDM(): void {
  if (store.currentDMPartnerId) ws.sendTypingDM(store.currentDMPartnerId)
}

async function handleLoadMoreChannelMessages(): Promise<void> {
  if (store.channelFoundOldest || loadingOlderMessages.value) return
  if (!store.currentChannelId || store.channelMessages.length === 0) return
  const oldestId = store.channelMessages[0]?.id
  if (oldestId) {
    loadingOlderMessages.value = true
    try {
      await store.fetchChannelMessages(store.currentChannelId, oldestId)
    } finally {
      loadingOlderMessages.value = false
    }
  }
}

async function handleLoadMoreTopicMessages(): Promise<void> {
  if (store.topicFoundOldest || loadingOlderMessages.value) return
  if (topicSearchServerResults.value !== null) return
  if (!store.currentChannelId || !store.currentTopicId || store.topicMessages.length === 0) return
  const oldestId = store.topicMessages[0]?.id
  if (oldestId) {
    loadingOlderMessages.value = true
    try {
      await store.fetchTopicMessages(store.currentChannelId, store.currentTopicId, oldestId)
    } finally {
      loadingOlderMessages.value = false
    }
  }
}

async function handleSwitchSchool(orgId: number | null): Promise<void> {
  store.setAdminOrgId(orgId)
  store.selectChannel(null)
  store.loading = true
  await Promise.all([store.fetchChannels(), store.fetchOrgMembers()])
  store.loading = false
  store.openWorkshopInboxHome()
}

function handleSignOut(): void {
  authStore.logout()
}

function handlePersonalNavigate(page: string): void {
  if (page === 'profile') {
    showAccountModal.value = true
  } else if (page === 'product-roadmap' || page === 'update-log') {
    showProductRoadmapModal.value = true
  }
}

function handleContactViewProfile(userId: number): void {
  if (String(userId) === authStore.user?.id) {
    showAccountModal.value = true
    return
  }
  contactProfileUserId.value = userId
}

function handleOpenChannelSettings(channelId: number): void {
  channelSettingsId.value = channelId
  showChannelSettings.value = true
}

function handleTopicRename(topicId: number): void {
  const topic = store.topics.find((tp) => tp.id === topicId)
  topicEditId.value = topicId
  topicEditChannelId.value = topic?.channel_id ?? store.currentChannelId ?? 0
  topicEditMode.value = 'rename'
  showTopicEdit.value = true
}

function handleTopicMove(topicId: number): void {
  const topic = store.topics.find((tp) => tp.id === topicId)
  topicEditId.value = topicId
  topicEditChannelId.value = topic?.channel_id ?? store.currentChannelId ?? 0
  topicEditMode.value = 'move'
  showTopicEdit.value = true
}
</script>

<template>
  <div class="ws-app">
    <!-- Top navbar -->
    <div class="ws-navbar">
      <div class="ws-navbar__left">
        <span class="ws-navbar__title"><I18nText k="workshop.title" /></span>
      </div>

      <div class="ws-navbar__center">
        <input
          v-model="messageSearchQuery"
          type="search"
          class="ws-navbar__search"
          :placeholder="t('workshop.searchMessages')"
          autocomplete="off"
        />
      </div>

      <div class="ws-navbar__right">
        <!-- Admin school switcher -->
        <el-select
          v-if="isAdmin && store.adminOrgs.length > 0"
          :model-value="store.adminOrgId"
          :placeholder="t('workshop.mySchool')"
          size="small"
          clearable
          class="ws-navbar__school-select"
          @change="handleSwitchSchool"
        >
          <template #prefix>
            <School
              class="w-3.5 h-3.5"
              style="color: hsl(0deg 0% 55%)"
            />
          </template>
          <el-option
            v-for="org in store.adminOrgs"
            :key="org.id"
            :label="org.name"
            :value="org.id"
          >
            <div class="flex items-center justify-between w-full">
              <span class="truncate">{{ org.name }}</span>
              <span
                class="text-xs ml-2 shrink-0"
                style="color: hsl(0deg 0% 55%)"
                >{{ org.user_count }}</span
              >
            </div>
          </el-option>
        </el-select>

        <span
          v-if="isManager && authStore.user?.schoolName && !isAdmin"
          class="ws-navbar__admin-badge"
        >
          {{ authStore.user.schoolName }}
        </span>

        <div class="ws-navbar__action-group">
          <el-button
            size="small"
            class="workshop-navbar-action workshop-navbar-action--contacts"
            :class="{ 'workshop-navbar-action--active': showRightSidebar }"
            :title="t('workshop.toggleContacts')"
            @click="showRightSidebar = !showRightSidebar"
          >
            <span class="workshop-navbar-action__content">
              <Users
                class="workshop-navbar-action__icon"
                :size="14"
              />
              <span class="workshop-navbar-action__label"
                ><I18nText k="workshop.navbarContacts"
              /></span>
            </span>
          </el-button>

          <WorkshopGearMenu
            :show-channel-settings="showGearChannelSettings"
            @navigate="onGearNavigate"
            @openChannelSettings="openChannelSettingsFromGear"
            @manageTeachingGroups="showTeachingGroupsManage = true"
          />
          <WorkshopPersonalMenu
            @navigate="handlePersonalNavigate"
            @sign-out="handleSignOut"
          />
        </div>
      </div>
    </div>

    <!-- Three-column main area -->
    <div class="ws-main">
      <!-- Center column -->
      <div class="ws-column-middle">
        <div class="ws-column-middle__inner">
          <!-- Inbox + welcome (default landing) -->
          <template v-if="centerView === 'inbox'">
            <WorkshopInboxWelcome />
          </template>

          <!-- Teaching group (教研组): overview of lesson studies + conversations (Zulip stream narrow) -->
          <template v-else-if="centerView === 'teaching-group'">
            <TeachingGroupLanding />
          </template>

          <!-- Empty state: nothing selected -->
          <template v-else-if="centerView === 'empty'">
            <div class="ws-empty-state">
              <div class="ws-empty-state__icon">💬</div>
              <p class="ws-empty-state__title"><I18nText k="workshop.title" /></p>
              <p class="ws-empty-state__hint"><I18nText k="workshop.selectConversation" /></p>
            </div>
          </template>

          <!-- Channel browser overlay -->
          <template v-else-if="centerView === 'browse'">
            <div class="ws-center-header">
              <h2 class="ws-center-header__title"><I18nText k="workshop.browseChannels" /></h2>
            </div>
            <ChannelBrowser
              class="flex-1 overflow-y-auto"
              :channels="store.channels"
              :loading="store.loading"
              @select="handleSelectChannel"
              @join="handleJoinChannel"
              @leave="handleLeaveChannel"
            />
          </template>

          <!-- Main channel stream (messages without a topic) -->
          <template v-else-if="centerView === 'channel-stream' && store.currentChannel">
            <div class="ws-center-header">
              <div class="ws-center-header__info ws-center-header__info--with-back">
                <button
                  type="button"
                  class="ws-back-to-conversations"
                  @click="store.leaveMainChannelFeed()"
                >
                  <I18nText k="workshop.backToConversations" />
                </button>
                <span
                  class="ws-center-header__channel-icon"
                  :style="{ color: store.currentChannel.color || undefined }"
                >
                  #
                </span>
                <h2 class="ws-center-header__title">{{ store.currentChannel.name }}</h2>
                <span
                  v-if="parentGroupName"
                  class="ws-center-header__group-tag"
                >
                  {{ parentGroupName }}
                </span>
                <span
                  v-if="store.currentChannel.status"
                  class="ws-status-badge"
                  :style="{
                    backgroundColor:
                      (channelStatusConfig[store.currentChannel.status]?.color || '#a8a29e') + '20',
                    color: channelStatusConfig[store.currentChannel.status]?.color || '#a8a29e',
                  }"
                >
                  <I18nText
                    :k="
                      channelStatusConfig[store.currentChannel.status]?.labelKey ||
                      'workshop.statusOpen'
                    "
                  />
                </span>
                <span class="ws-center-header__meta">
                  {{ store.channelMembers.length }} <I18nText k="workshop.members" /> ·
                  <I18nText k="workshop.mainChannelStream" />
                </span>
                <ChannelActionsPopover
                  v-if="store.currentChannelId"
                  :channel-id="store.currentChannelId"
                  :visible="showChannelHeaderPopover"
                  @update:visible="showChannelHeaderPopover = $event"
                  @open-settings="handleOpenChannelSettings(store.currentChannelId!)"
                >
                  <button class="ws-center-header__kebab">
                    <MoreVertical :size="16" />
                  </button>
                </ChannelActionsPopover>
              </div>
              <p
                v-if="lessonStudyChannelHeaderLine"
                class="ws-center-header__lesson-line"
              >
                {{ lessonStudyChannelHeaderLine }}
              </p>
            </div>
            <ChatMessageList
              ref="messageListRef"
              :messages="displayChannelStreamMessages"
              :loading="loadingMessages"
              :loading-more="loadingOlderMessages"
              :has-more="!store.channelFoundOldest"
              :channel-name="store.currentChannel.name"
              :channel-type="store.currentChannel.channel_type"
              :channel-color="store.currentChannel.color"
              :topic-name="t('workshop.mainChannelStream')"
              @load-more="handleLoadMoreChannelMessages"
              @back-to-topic-list="store.leaveMainChannelFeed()"
              @delete-message="handleDeleteMessage"
              @scrolled-to-latest="handleScrolledToLatest"
            >
              <template #recipientActions>
                <el-dropdown
                  trigger="click"
                  @click.stop
                >
                  <button
                    type="button"
                    class="recipient-bar__menu-btn"
                    :title="t('workshop.more')"
                  >
                    <MoreVertical :size="16" />
                  </button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item
                        @click="
                          copyAbsoluteWorkshopHref({
                            currentChannelId: store.currentChannelId,
                            currentTopicId: null,
                            currentDMPartnerId: null,
                            showChannelBrowser: false,
                            workshopHomeViewActive: false,
                            mainChannelFeedActive: true,
                          })
                        "
                      >
                        <I18nText k="workshop.copyLink" />
                      </el-dropdown-item>
                      <el-dropdown-item
                        @click="void store.markChannelReadAll(store.currentChannelId!)"
                      >
                        <I18nText k="workshop.markAsRead" />
                      </el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </template>
            </ChatMessageList>
            <ChatComposeBox
              mode="channel"
              :draft-key="composeDraftKey"
              :channel-name="store.currentChannel.name"
              :channel-color="store.currentChannel.color"
              :allow-send="store.currentChannel.channel_type !== 'announce' || isAdmin"
              @send="handleSendChannelMessage"
              @typing="handleTypingChannel"
              @new-conversation="showNewTopicDialog = true"
              @new-d-m="handleStartDMPicker"
            />
          </template>

          <!-- Channel view (lesson-study or announce) -->
          <template v-else-if="centerView === 'channel'">
            <div class="ws-center-header">
              <div class="ws-center-header__info">
                <span
                  class="ws-center-header__channel-icon"
                  :style="{ color: store.currentChannel?.color || undefined }"
                >
                  #
                </span>
                <h2 class="ws-center-header__title">{{ store.currentChannel?.name }}</h2>
                <span
                  v-if="parentGroupName"
                  class="ws-center-header__group-tag"
                >
                  {{ parentGroupName }}
                </span>
                <span
                  v-if="store.currentChannel?.status"
                  class="ws-status-badge"
                  :style="{
                    backgroundColor:
                      (channelStatusConfig[store.currentChannel.status]?.color || '#a8a29e') + '20',
                    color: channelStatusConfig[store.currentChannel.status]?.color || '#a8a29e',
                  }"
                >
                  <I18nText
                    :k="
                      channelStatusConfig[store.currentChannel.status]?.labelKey ||
                      'workshop.statusOpen'
                    "
                  />
                </span>
                <span class="ws-center-header__meta">
                  {{ store.channelMembers.length }} <I18nText k="workshop.members" /> ·
                  {{ store.currentChannelTopics.length }} <I18nText k="workshop.conversations" />
                </span>
                <ChannelActionsPopover
                  v-if="store.currentChannelId"
                  :channel-id="store.currentChannelId"
                  :visible="showChannelHeaderPopover"
                  @update:visible="showChannelHeaderPopover = $event"
                  @open-settings="handleOpenChannelSettings(store.currentChannelId!)"
                >
                  <button class="ws-center-header__kebab">
                    <MoreVertical :size="16" />
                  </button>
                </ChannelActionsPopover>
              </div>
              <p
                v-if="lessonStudyChannelHeaderLine"
                class="ws-center-header__lesson-line"
              >
                {{ lessonStudyChannelHeaderLine }}
              </p>
            </div>

            <section
              v-if="messageSearchQuery.trim().length >= 2"
              class="ws-channel-search"
              :aria-label="t('workshop.channelSearchResultsTitle')"
            >
              <div class="ws-channel-search__head">
                <span class="ws-channel-search__title">
                  <I18nText k="workshop.channelSearchResultsTitle" />
                </span>
                <span
                  v-if="messageSearchLoading"
                  class="ws-channel-search__loading"
                  ><I18nText k="common.loading"
                /></span>
              </div>
              <template v-if="!messageSearchLoading && channelSearchServerResults != null">
                <p
                  v-if="channelSearchServerResults.length === 0"
                  class="ws-channel-search__empty"
                >
                  <I18nText k="workshop.channelSearchNoMatches" />
                </p>
                <ul
                  v-else
                  class="ws-channel-search__list"
                >
                  <li
                    v-for="msg in channelSearchServerResults"
                    :key="msg.id"
                    class="ws-channel-search__hit ws-channel-search__hit--clickable"
                    @click="handleChannelSearchHitClick(msg)"
                  >
                    <div class="ws-channel-search__hit-meta">
                      <span class="ws-channel-search__hit-topic">{{
                        topicTitleForChannelSearchHit(msg)
                      }}</span>
                      <span class="ws-channel-search__hit-sender">{{ msg.sender_name }}</span>
                      <time
                        class="ws-channel-search__hit-time"
                        :datetime="msg.created_at"
                        >{{ formatSearchHitTime(msg.created_at) }}</time
                      >
                    </div>
                    <p class="ws-channel-search__hit-snippet">
                      {{ workshopMessageSnippet(msg.content) }}
                    </p>
                  </li>
                </ul>
              </template>
            </section>

            <!-- Topic list (conversations) — default channel view -->
            <div class="ws-topic-grid">
              <div class="ws-topic-grid__actions">
                <el-button
                  text
                  size="small"
                  class="ws-topic-grid__main-stream"
                  @click="store.openMainChannelFeed()"
                >
                  <I18nText k="workshop.openMainChannelStream" />
                </el-button>
                <el-button
                  v-if="store.currentChannel?.channel_type !== 'announce' || isAdmin"
                  type="primary"
                  size="small"
                  @click="showNewTopicDialog = true"
                >
                  <el-icon class="mr-1"><CirclePlus /></el-icon>
                  <I18nText k="workshop.newConversation" />
                </el-button>
              </div>
              <div
                v-if="store.currentChannelTopics.length > 0"
                class="ws-topic-grid__list"
              >
                <TopicCard
                  v-for="topic in store.currentChannelTopics"
                  :key="topic.id"
                  :topic="topic"
                  @click="(topicId: number) => handleSelectTopic(store.currentChannelId!, topicId)"
                  @rename="handleTopicRename"
                  @move="handleTopicMove"
                />
              </div>
              <div
                v-else
                class="ws-topic-grid__empty"
              >
                <p><I18nText k="workshop.noConversationsYet" /></p>
                <p class="ws-topic-grid__empty-hint">
                  <I18nText k="workshop.startConversationHint" />
                </p>
              </div>
            </div>
          </template>

          <!-- Topic (conversation) detail view — context lives in ChatMessageList RecipientBar + date rows -->
          <template v-else-if="centerView === 'topic' && currentTopicDetail">
            <p
              v-if="lessonStudyTopicBannerLine"
              class="ws-topic-lesson-banner"
            >
              {{ lessonStudyTopicBannerLine }}
            </p>
            <ChatMessageList
              ref="messageListRef"
              :messages="displayTopicMessages"
              :loading="messageListLoading"
              :loading-more="loadingOlderMessages"
              :has-more="!store.topicFoundOldest"
              :channel-name="store.currentChannel?.name"
              :channel-type="store.currentChannel?.channel_type"
              :channel-color="store.currentChannel?.color"
              :topic-name="currentTopicDetail.title"
              @load-more="handleLoadMoreTopicMessages"
              @back-to-topic-list="store.selectTopic(null)"
              @delete-message="handleDeleteMessage"
            >
              <template #recipientActions>
                <el-dropdown
                  trigger="click"
                  @click.stop
                >
                  <button
                    type="button"
                    class="recipient-bar__menu-btn"
                    :title="t('workshop.more')"
                  >
                    <MoreVertical :size="16" />
                  </button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item
                        @click="
                          copyAbsoluteWorkshopHref({
                            currentChannelId: store.currentChannelId,
                            currentTopicId: store.currentTopicId,
                            currentDMPartnerId: null,
                            showChannelBrowser: false,
                            workshopHomeViewActive: false,
                            mainChannelFeedActive: false,
                          })
                        "
                      >
                        <I18nText k="workshop.copyLink" />
                      </el-dropdown-item>
                      <el-dropdown-item
                        @click="
                          void store.markTopicRead(store.currentChannelId!, currentTopicDetail.id)
                        "
                      >
                        <I18nText k="workshop.markAsRead" />
                      </el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </template>
            </ChatMessageList>
            <ChatComposeBox
              mode="topic"
              :draft-key="composeDraftKey"
              :channel-name="store.currentChannel?.name"
              :channel-color="store.currentChannel?.color"
              :topic-name="currentTopicDetail.title"
              :allow-send="store.currentChannel?.channel_type !== 'announce' || isAdmin"
              @send="handleSendTopicMessage"
              @typing="handleTypingTopic"
              @new-conversation="showNewTopicDialog = true"
              @new-d-m="handleStartDMPicker"
            />
          </template>

          <!-- DM view -->
          <template v-else-if="centerView === 'dm' && currentDMPartner">
            <div class="ws-center-header">
              <div class="ws-center-header__info">
                <span class="ws-center-header__dm-icon">
                  <UserAvatarGlyph :value="currentDMPartner.partner_avatar" />
                </span>
                <h2 class="ws-center-header__title">{{ currentDMPartner.partner_name }}</h2>
              </div>
            </div>
            <ChatMessageList
              ref="messageListRef"
              :messages="displayDmMessages as any"
              :loading="messageListLoading"
              :dm-partner-name="currentDMPartner.partner_name"
              @delete-message="handleDeleteMessage"
            >
              <template #recipientActions>
                <el-dropdown
                  trigger="click"
                  @click.stop
                >
                  <button
                    type="button"
                    class="recipient-bar__menu-btn"
                    :title="t('workshop.more')"
                  >
                    <MoreVertical :size="16" />
                  </button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item
                        @click="
                          copyAbsoluteWorkshopHref({
                            currentChannelId: null,
                            currentTopicId: null,
                            currentDMPartnerId: store.currentDMPartnerId,
                            showChannelBrowser: false,
                            workshopHomeViewActive: false,
                            mainChannelFeedActive: false,
                          })
                        "
                      >
                        <I18nText k="workshop.copyLink" />
                      </el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </template>
            </ChatMessageList>
            <ChatComposeBox
              mode="dm"
              :draft-key="composeDraftKey"
              :dm-partner-name="currentDMPartner.partner_name"
              @send="handleSendDM"
              @typing="handleTypingDM"
              @new-d-m="handleStartDMPicker"
            />
          </template>
        </div>
      </div>

      <!-- Right sidebar -->
      <div
        v-if="showRightSidebar"
        class="ws-column-right"
      >
        <ChannelMemberList
          v-if="store.currentChannelId"
          @start-dm="handleStartDM"
          @view-profile="handleContactViewProfile"
          @manage-user="handleManageUserFromDirectory"
        />
        <OrgContactsPanel
          v-else
          @start-dm="handleStartDM"
          @view-profile="handleContactViewProfile"
          @manage-user="handleManageUserFromDirectory"
        />
      </div>
    </div>

    <!-- New Conversation Dialog -->
    <SwissGlassDialog
      v-model="showNewTopicDialog"
      :ribbon="t('swissGlass.hero.newTopic.ribbon')"
      ribbon-key="swissGlass.hero.newTopic.ribbon"
      :title="t('swissGlass.hero.newTopic.title')"
      title-key="swissGlass.hero.newTopic.title"
      :line1="t('swissGlass.hero.newTopic.line1')"
      line1-key="swissGlass.hero.newTopic.line1"
      :icon="MessageSquarePlus"
      width="min(480px, 92vw)"
      :close-on-click-modal="false"
    >
      <el-form
        label-position="top"
        class="space-y-4"
      >
        <el-form-item>
          <template #label>
            <I18nText k="workshop.conversationTitle" />
          </template>
          <el-input
            v-model="newTopicTitle"
            :placeholder="t('workshop.conversationTitlePlaceholder')"
            maxlength="200"
          />
        </el-form-item>
        <el-form-item>
          <template #label>
            <I18nText k="workshop.topicDescription" />
          </template>
          <el-input
            v-model="newTopicDescription"
            type="textarea"
            :rows="3"
            :placeholder="t('workshop.topicDescriptionPlaceholder')"
            maxlength="1000"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="swiss-glass-footer">
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
            @click="showNewTopicDialog = false"
          >
            <I18nText k="common.cancel" />
          </button>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
            :disabled="creatingTopic || !newTopicTitle.trim()"
            @click="handleCreateTopic"
          >
            <I18nText k="workshop.create" />
          </button>
        </div>
      </template>
    </SwissGlassDialog>

    <!-- Channel Settings Dialog -->
    <ChannelSettingsDialog
      v-if="channelSettingsId"
      :channel-id="channelSettingsId"
      :visible="showChannelSettings"
      @update:visible="showChannelSettings = $event"
    />

    <CreateChannelDialog
      v-if="store.createChannelDialogVisible"
      :visible="store.createChannelDialogVisible"
      @update:visible="
        (v: boolean) => {
          if (!v) store.closeCreateChannelDialog()
        }
      "
    />

    <TeachingGroupsManageDialog
      v-if="showTeachingGroupsManage"
      v-model:visible="showTeachingGroupsManage"
      @openChannelSettings="handleOpenChannelSettings"
    />

    <!-- Topic Edit Dialog -->
    <TopicEditDialog
      v-if="topicEditId && topicEditChannelId"
      :visible="showTopicEdit"
      :mode="topicEditMode"
      :topic-id="topicEditId"
      :channel-id="topicEditChannelId"
      @update:visible="showTopicEdit = $event"
    />

    <SwissGlassDialog
      v-model="workshopSettingsDialogVisible"
      :ribbon="t('swissGlass.hero.workshopSettings.ribbon')"
      ribbon-key="swissGlass.hero.workshopSettings.ribbon"
      :title="t('swissGlass.hero.workshopSettings.title')"
      title-key="swissGlass.hero.workshopSettings.title"
      :line1="t('swissGlass.hero.workshopSettings.line1')"
      line1-key="swissGlass.hero.workshopSettings.line1"
      :icon="BookOpen"
      width="min(420px, 92vw)"
    >
      <p
        v-if="workshopSettingsPanel === 'notifications'"
        class="text-sm text-stone-600 leading-relaxed"
      >
        <I18nText k="workshop.notificationsSettingsBlurb" />
      </p>
      <p
        v-else-if="workshopSettingsPanel === 'preferences'"
        class="text-sm text-stone-600 leading-relaxed"
      >
        <I18nText k="workshop.preferencesSettingsBlurb" />
      </p>
    </SwissGlassDialog>

    <SwissGlassDialog
      v-model="showShortcutsHelp"
      :ribbon="t('swissGlass.hero.shortcuts.ribbon')"
      ribbon-key="swissGlass.hero.shortcuts.ribbon"
      :title="t('swissGlass.hero.shortcuts.title')"
      title-key="swissGlass.hero.shortcuts.title"
      :line1="t('swissGlass.hero.shortcuts.line1')"
      line1-key="swissGlass.hero.shortcuts.line1"
      :icon="Keyboard"
      width="min(400px, 92vw)"
    >
      <ul class="text-sm text-stone-600 space-y-2 list-disc pl-4">
        <li><I18nText k="workshop.shortcutHelp" /></li>
        <li><I18nText k="workshop.phase2RoadmapMovePreview" /></li>
        <li><I18nText k="workshop.phase2RoadmapGroupsAlerts" /></li>
        <li><I18nText k="workshop.phase2RoadmapPlatform" /></li>
      </ul>
    </SwissGlassDialog>

    <SwissGlassDialog
      v-model="contactProfileDialogVisible"
      :ribbon="t('swissGlass.hero.contactProfile.ribbon')"
      ribbon-key="swissGlass.hero.contactProfile.ribbon"
      :title="t('swissGlass.hero.contactProfile.title')"
      title-key="swissGlass.hero.contactProfile.title"
      :line1="t('swissGlass.hero.contactProfile.line1')"
      line1-key="swissGlass.hero.contactProfile.line1"
      :icon="User"
      width="min(360px, 92vw)"
    >
      <div
        v-if="contactProfileMember"
        class="flex flex-col gap-3 text-sm text-stone-600"
      >
        <div class="flex items-center gap-3">
          <span class="text-2xl"><UserAvatarGlyph :value="contactProfileMember.avatar" /></span>
          <span class="font-medium text-stone-800">{{ contactProfileMember.name }}</span>
        </div>
        <p class="leading-relaxed">
          <I18nText k="workshop.readOnlyProfileBlurb" />
        </p>
      </div>
    </SwissGlassDialog>

    <UserSettingsModal
      v-if="showAccountModal"
      v-model:visible="showAccountModal"
      initial-tab="account"
    />
    <ProductRoadmapModal
      v-if="showProductRoadmapModal"
      v-model:visible="showProductRoadmapModal"
    />
  </div>
</template>

<style src="./workshop-chat-page.css" scoped></style>
<style src="./workshop-navbar-actions.css"></style>

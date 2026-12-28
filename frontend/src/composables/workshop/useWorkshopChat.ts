/**
 * Workshop Chat WebSocket Composable
 *
 * Manages WebSocket connection lifecycle, message dispatching, and
 * real-time event handling for the workshop chat system.
 *
 * Uses @vueuse/core useWebSocket for auto-reconnect.
 */
import { computed, onMounted, ref, watch } from 'vue'

import { useIntervalFn, useWebSocket } from '@vueuse/core'

import { ElMessage } from 'element-plus'

import { useLanguage, useNotifications } from '@/composables'
import {
  requestNotificationPermission,
  useChatNotifications,
} from '@/composables/core/useChatNotifications'
import { usePresenceActivity } from '@/composables/workshop/usePresenceActivity'
import { bilingualNotifyMessage, joinNotifyMessages } from '@/i18n/bilingualNotifyMessage'
import { useAuthStore } from '@/stores/auth'
import { type ChatMessage, useWorkshopChatStore } from '@/stores/workshopChat'
import { handleMindmateSeminarPokeFrame } from '@/utils/mindmateSeminarPokeNotify'
import { registerWorkshopChatWsDisconnect } from '@/utils/workshopChatWsRegistry'

type WorkshopChatSession = ReturnType<typeof createWorkshopChatSession>

let workshopChatSession: WorkshopChatSession | null = null

function buildWsUrl(): string {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const host = window.location.host
  return `${proto}://${host}/api/ws/workshop-chat`
}

function createWorkshopChatSession() {
  const store = useWorkshopChatStore()
  const authStore = useAuthStore()
  const { t } = useLanguage()
  const notify = useNotifications()
  const notifications = useChatNotifications()
  const wsUrl = ref('')
  let hasOpenedOnce = false
  /** Set when disconnect runs during CONNECTING so we close only after open. */
  let dropWhenOpen = false

  const { send, close, open, status } = useWebSocket(wsUrl, {
    immediate: false,
    autoConnect: false,
    autoReconnect: {
      retries: 10,
      delay: 2000,
      onFailed() {
        console.warn('[WorkshopChat] WebSocket reconnection failed after max retries')
      },
    },
    heartbeat: {
      message: JSON.stringify({ type: 'ping' }),
      scheduler: (cb) => useIntervalFn(cb, 30_000, { immediate: false }),
      pongTimeout: 10000,
    },
    onConnected() {
      if (dropWhenOpen) {
        dropWhenOpen = false
        close()
        return
      }
      sendSubscribePresence()
      const channelIds = store.joinedChannels.map((c) => c.id)
      if (channelIds.length > 0) {
        send(JSON.stringify({ type: 'subscribe_channels', channel_ids: channelIds }))
      }
      const userId = Number(authStore.user?.id)
      if (userId) {
        store.updatePresence(userId, 'active')
      }
      if (hasOpenedOnce) {
        void store.resyncAfterReconnect()
      }
      hasOpenedOnce = true
    },
    onDisconnected() {
      const userId = Number(authStore.user?.id)
      if (userId) {
        store.updatePresence(userId, 'offline')
      }
    },
    onMessage(_ws, event) {
      handleMessage(event.data)
    },
  })

  const isConnected = computed(() => status.value === 'OPEN')

  function resolveWorkshopPresenceOrgId(): number | null {
    if (store.adminOrgId != null) return store.adminOrgId
    const raw = authStore.user?.schoolId
    if (!raw) return null
    const id = parseInt(raw, 10)
    return Number.isNaN(id) ? null : id
  }

  function sendSubscribePresence(): void {
    const orgId = resolveWorkshopPresenceOrgId()
    if (orgId == null) return
    send(JSON.stringify({ type: 'subscribe_presence', org_id: orgId }))
  }

  function sendPresence(presenceStatus: 'active'): void {
    if (isConnected.value) {
      send(JSON.stringify({ type: 'presence', status: presenceStatus }))
    }
    const userId = Number(authStore.user?.id)
    if (userId) {
      store.updatePresence(userId, presenceStatus)
    }
  }

  usePresenceActivity((presenceStatus) => {
    sendPresence(presenceStatus)
  })

  function connect(): void {
    if (!authStore.isAuthenticated) return
    dropWhenOpen = false
    const nextUrl = buildWsUrl()
    // open() always close()s first. Repeating that while the handshake is in
    // flight logs "WebSocket is closed before the connection is established".
    if (wsUrl.value === nextUrl && (status.value === 'OPEN' || status.value === 'CONNECTING')) {
      return
    }
    wsUrl.value = nextUrl
    open()
  }

  function disconnect(): void {
    if (status.value === 'CONNECTING') {
      dropWhenOpen = true
      return
    }
    dropWhenOpen = false
    close()
  }

  function handleMessage(raw: string): void {
    let data: Record<string, unknown>
    try {
      data = JSON.parse(raw)
    } catch {
      return
    }

    const msgType = data.type as string

    if (handleMindmateSeminarPokeFrame(data, t, notify)) {
      return
    }

    switch (msgType) {
      case 'channel_message': {
        const msg = data.message as never
        store.addIncomingChannelMessage(msg)
        notifications.notifyChannelMessage(msg)
        break
      }
      case 'topic_message': {
        const msg = data.message as never
        store.addIncomingTopicMessage(msg)
        notifications.notifyTopicMessage(msg)
        break
      }
      case 'dm': {
        const msg = data.message as never
        store.addIncomingDM(msg)
        notifications.notifyDM(msg)
        break
      }
      case 'typing_channel':
      case 'typing_topic': {
        const key = `ch:${data.channel_id}:t:${data.topic_id ?? 'general'}:u:${data.user_id}`
        store.setTyping(key, data.username as string)
        break
      }
      case 'typing_dm': {
        const dmKey = `dm:${data.sender_id}`
        store.setTyping(dmKey, data.username as string)
        break
      }
      case 'presence':
        store.updatePresence(data.user_id as number, data.status as string)
        break
      case 'presence_snapshot': {
        const ids = data.user_ids
        if (!Array.isArray(ids)) break
        for (const uid of ids) {
          const n = typeof uid === 'number' ? uid : Number(uid)
          if (Number.isFinite(n)) {
            store.updatePresence(n, 'active')
          }
        }
        break
      }
      case 'topic_updated':
        store.updateTopic(data.topic as never)
        break
      case 'topic_moved': {
        const topicId = Number(data.topic_id)
        const fromId = Number(data.channel_id)
        const targetId = Number(data.target_channel_id)
        if (Number.isFinite(topicId) && Number.isFinite(fromId) && Number.isFinite(targetId)) {
          store.applyTopicMoved(topicId, fromId, targetId)
        }
        break
      }
      case 'topic_deleted': {
        const deletedId = Number(data.topic_id)
        if (Number.isFinite(deletedId)) {
          store.removeTopic(deletedId)
        }
        break
      }
      case 'message_edited': {
        const edited = data.message as ChatMessage | undefined
        if (edited && typeof edited.id === 'number') {
          store.applyRemoteEditedMessage(edited)
        }
        break
      }
      case 'message_deleted': {
        const deletedId = Number(data.message_id)
        if (Number.isFinite(deletedId)) {
          store.applyRemoteDeletedMessage(deletedId)
        }
        break
      }
      case 'reaction_update': {
        const messageId = Number(data.message_id)
        const userId = Number(data.user_id)
        const emojiName = typeof data.emoji_name === 'string' ? data.emoji_name : ''
        const emojiCode = typeof data.emoji_code === 'string' ? data.emoji_code : ''
        const action = typeof data.action === 'string' ? data.action : ''
        if (Number.isFinite(messageId) && Number.isFinite(userId) && emojiName) {
          store.handleReactionUpdate(messageId, emojiName, emojiCode, userId, action)
        }
        break
      }
      case 'error': {
        const code = data.code as string | undefined
        if (code === 'invalid_mentions') {
          const unknown = data.unknown as string[] | undefined
          const ambiguous = data.ambiguous as string[] | undefined
          const parts: Array<ReturnType<typeof bilingualNotifyMessage>> = []
          if (unknown?.length) {
            parts.push(bilingualNotifyMessage('workshop.mentionUnknown', { 0: unknown.join(', ') }))
          }
          if (ambiguous?.length) {
            parts.push(
              bilingualNotifyMessage('workshop.mentionAmbiguous', { 0: ambiguous.join(', ') })
            )
          }
          ElMessage.warning({
            message:
              parts.length > 0
                ? joinNotifyMessages(parts)
                : (data.message as string) || bilingualNotifyMessage('workshop.messageSendFailed'),
          })
        }
        break
      }
      case 'pong':
        break
      case 'channel_invite': {
        void store.fetchChannels({ force: true })
        const name = typeof data.channel_name === 'string' ? data.channel_name : ''
        ElMessage.info({
          message: bilingualNotifyMessage('workshop.channelInviteReceived', { name }),
        })
        break
      }
      default:
        break
    }
  }

  function sendChannelMessage(channelId: number, content: string): void {
    send(
      JSON.stringify({
        type: 'channel_message',
        channel_id: channelId,
        content,
      })
    )
  }

  function sendTopicMessage(channelId: number, topicId: number, content: string): void {
    send(
      JSON.stringify({
        type: 'topic_message',
        channel_id: channelId,
        topic_id: topicId,
        content,
      })
    )
  }

  function sendDM(recipientId: number, content: string): void {
    send(
      JSON.stringify({
        type: 'dm',
        recipient_id: recipientId,
        content,
      })
    )
  }

  function sendTypingChannel(channelId: number): void {
    send(JSON.stringify({ type: 'typing_channel', channel_id: channelId }))
  }

  function sendTypingTopic(channelId: number, topicId: number): void {
    send(
      JSON.stringify({
        type: 'typing_topic',
        channel_id: channelId,
        topic_id: topicId,
      })
    )
  }

  function sendTypingDM(recipientId: number): void {
    send(JSON.stringify({ type: 'typing_dm', recipient_id: recipientId }))
  }

  function sendReadChannel(channelId: number, messageId: number): void {
    send(
      JSON.stringify({
        type: 'read_channel',
        channel_id: channelId,
        message_id: messageId,
      })
    )
  }

  function subscribeChannels(channelIds: number[]): void {
    send(JSON.stringify({ type: 'subscribe_channels', channel_ids: channelIds }))
  }

  watch(
    () => store.joinedChannels,
    (newChannels) => {
      if (isConnected.value && newChannels.length > 0) {
        subscribeChannels(newChannels.map((c) => c.id))
      }
    }
  )

  watch(
    () => store.adminOrgId,
    () => {
      if (isConnected.value) {
        sendSubscribePresence()
      }
    }
  )

  return {
    isConnected,
    connect,
    disconnect,
    sendChannelMessage,
    sendTopicMessage,
    sendDM,
    sendTypingChannel,
    sendTypingTopic,
    sendTypingDM,
    sendReadChannel,
    subscribeChannels,
    sendPresence,
  }
}

function getWorkshopChatSession(): WorkshopChatSession {
  const existing = workshopChatSession
  if (existing) {
    return existing
  }
  const created = createWorkshopChatSession()
  workshopChatSession = created
  return created
}

export function useWorkshopChatComposable() {
  const session = getWorkshopChatSession()
  onMounted(() => {
    requestNotificationPermission()
    registerWorkshopChatWsDisconnect(session.disconnect)
  })
  return session
}

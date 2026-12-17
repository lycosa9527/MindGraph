<script setup lang="ts">
import { computed, ref } from 'vue'

import { ElMessage } from 'element-plus'

import {
  Archive,
  Bell,
  BellOff,
  CalendarClock,
  CheckCheck,
  CircleDot,
  FolderPlus,
  Link2,
  LogOut,
  MessageSquarePlus,
  Pin,
  PinOff,
  RefreshCw,
  Settings,
  Trash2,
} from '@lucide/vue'

import DeadlineDateTimePicker from '@/components/common/DeadlineDateTimePicker.vue'
import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import { useLanguage } from '@/composables/core/useLanguage'
import { bilingualNotifyMessage } from '@/i18n/bilingualNotifyMessage'
import { useAuthStore } from '@/stores/auth'
import { useWorkshopChatStore } from '@/stores/workshopChat'
import { parseApiInstant } from '@/utils/beijingClock'
import { workshopChatHrefFromState } from '@/utils/workshopChatRoute'

const props = defineProps<{
  channelId: number
  visible: boolean
}>()

const emit = defineEmits<{
  (e: 'update:visible', val: boolean): void
  (e: 'openSettings'): void
  (e: 'addLessonStudy'): void
  (e: 'addConversation'): void
}>()

const store = useWorkshopChatStore()
const authStore = useAuthStore()
const { t } = useLanguage()

const channel = computed(() => store.findChannelById(props.channelId))

const isManager = computed(() => authStore.isAdmin || authStore.isManager)

const isLessonStudy = computed(() => Boolean(channel.value?.parent_id))

const isTeachingGroup = computed(() => {
  const ch = channel.value
  return Boolean(ch && !ch.parent_id && ch.channel_type !== 'announce')
})

const isAnnounce = computed(() => channel.value?.channel_type === 'announce')

const canArchiveChannel = computed(
  () => isManager.value && (isLessonStudy.value || isTeachingGroup.value || isAnnounce.value)
)

function archiveDialogCopy(): { title: string; message: string } {
  if (isAnnounce.value) {
    return {
      title: t('workshop.archiveAnnounceChannel'),
      message: t('workshop.archiveAnnounceChannelConfirm'),
    }
  }
  if (isTeachingGroup.value) {
    return {
      title: t('workshop.archiveTeachingGroup'),
      message: t('workshop.archiveTeachingGroupConfirm'),
    }
  }
  return {
    title: t('workshop.archiveLessonStudy'),
    message: t('workshop.archiveLessonStudyConfirm'),
  }
}

function deleteDialogCopy(): { title: string; message: string } {
  if (isAnnounce.value) {
    return {
      title: t('workshop.deleteAnnounceChannel'),
      message: t('workshop.deleteAnnounceChannelConfirm'),
    }
  }
  if (isTeachingGroup.value) {
    return {
      title: t('workshop.deleteTeachingGroup'),
      message: t('workshop.deleteTeachingGroupConfirm'),
    }
  }
  return {
    title: t('workshop.deleteLessonStudy'),
    message: t('workshop.deleteLessonStudyConfirm'),
  }
}

const deadlineDialogVisible = ref(false)
const deadlineDraft = ref<Date | null>(null)

function handleCopyChannelLink(): void {
  const ch = channel.value
  const isGroup = Boolean(ch && !ch.parent_id && ch.channel_type !== 'announce')
  const href = workshopChatHrefFromState(
    isGroup && ch
      ? {
          currentChannelId: null,
          currentTopicId: null,
          currentDMPartnerId: null,
          showChannelBrowser: false,
          workshopHomeViewActive: false,
          mainChannelFeedActive: false,
          teachingGroupLandingId: ch.id,
        }
      : {
          currentChannelId: props.channelId,
          currentTopicId: null,
          currentDMPartnerId: null,
          showChannelBrowser: false,
          workshopHomeViewActive: false,
          mainChannelFeedActive: false,
          teachingGroupLandingId: null,
        }
  )
  const url = `${window.location.origin}${href}`
  void navigator.clipboard.writeText(url).then(() => {
    ElMessage.success({ message: bilingualNotifyMessage('workshop.linkCopied') })
  })
  emit('update:visible', false)
}

async function handleArchiveChannel(): Promise<void> {
  const ch = channel.value
  if (!ch || !canArchiveChannel.value) {
    return
  }
  const copy = archiveDialogCopy()
  try {
    await swissGlassConfirm(copy.message, copy.title, {
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
      type: 'warning',
    })
  } catch {
    return
  }
  const ok = await store.archiveChannel(props.channelId)
  if (ok) {
    ElMessage.success({ message: bilingualNotifyMessage('workshop.channelArchived') })
  } else {
    ElMessage.error({ message: bilingualNotifyMessage('workshop.channelArchiveFailed') })
  }
  emit('update:visible', false)
}

async function handleDeleteChannel(): Promise<void> {
  const ch = channel.value
  if (!ch || !canArchiveChannel.value) {
    return
  }
  const copy = deleteDialogCopy()
  try {
    await swissGlassConfirm(copy.message, copy.title, {
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
      type: 'warning',
    })
  } catch {
    return
  }
  const ok = await store.deleteChannel(props.channelId)
  if (ok) {
    ElMessage.success({ message: bilingualNotifyMessage('workshop.channelDeleted') })
  } else {
    ElMessage.error({ message: bilingualNotifyMessage('workshop.channelDeleteFailed') })
  }
  emit('update:visible', false)
}

async function handleMarkAllRead(): Promise<void> {
  await store.markChannelReadAll(props.channelId)
  ElMessage.success({ message: bilingualNotifyMessage('workshop.markAsRead') })
  emit('update:visible', false)
}

async function handleToggleResolved(): Promise<void> {
  const ch = channel.value
  if (!ch) return
  await store.updateChannelLessonStudy(props.channelId, {
    is_resolved: !ch.is_resolved,
  })
  emit('update:visible', false)
}

async function handleCycleStudyStatus(): Promise<void> {
  const ch = channel.value
  if (!ch) return
  const order = ['open', 'in_progress', 'completed', 'archived']
  const cur = ch.status || 'open'
  const idx = order.indexOf(cur)
  const next = order[(idx + 1) % order.length]
  await store.updateChannelLessonStudy(props.channelId, { status: next })
  emit('update:visible', false)
}

async function handleClearDeadline(): Promise<void> {
  await store.updateChannelLessonStudy(props.channelId, { deadline: null })
  emit('update:visible', false)
}

function openDeadlineDialog(): void {
  const ch = channel.value
  deadlineDraft.value = ch?.deadline ? (parseApiInstant(ch.deadline) ?? new Date()) : new Date()
  deadlineDialogVisible.value = true
  emit('update:visible', false)
}

async function handleSaveDeadline(): Promise<void> {
  const d = deadlineDraft.value
  if (!d) {
    return
  }
  const ok = await store.updateChannelLessonStudy(props.channelId, {
    deadline: d.toISOString(),
  })
  if (ok) {
    ElMessage.success({ message: bilingualNotifyMessage('common.success') })
    deadlineDialogVisible.value = false
  }
}

async function handleToggleMute(): Promise<void> {
  await store.toggleChannelMute(props.channelId)
  emit('update:visible', false)
}

async function handleTogglePin(): Promise<void> {
  await store.toggleChannelPin(props.channelId)
  emit('update:visible', false)
}

function handleOpenSettings(): void {
  emit('openSettings')
  emit('update:visible', false)
}

async function handleLeave(): Promise<void> {
  await store.leaveChannel(props.channelId)
  store.selectChannel(null)
  emit('update:visible', false)
}

function handleAddLessonStudy(): void {
  emit('addLessonStudy')
  emit('update:visible', false)
}

function handleAddConversation(): void {
  emit('addConversation')
  emit('update:visible', false)
}
</script>

<script lang="ts">
export default { name: 'ChannelActionsPopover' }
</script>

<template>
  <el-popover
    :visible="visible"
    placement="bottom-start"
    :width="240"
    trigger="click"
    @update:visible="emit('update:visible', $event)"
  >
    <template #reference>
      <slot />
    </template>

    <div class="ws-popover-menu">
      <button
        v-if="isTeachingGroup && isManager"
        type="button"
        class="ws-popover-item ws-popover-item--emphasis"
        @click="handleAddLessonStudy"
      >
        <FolderPlus class="ws-popover-icon" />
        <I18nText k="workshop.addLessonStudy" />
      </button>

      <button
        v-if="isLessonStudy"
        type="button"
        class="ws-popover-item ws-popover-item--emphasis"
        @click="handleAddConversation"
      >
        <MessageSquarePlus class="ws-popover-icon" />
        <I18nText k="workshop.addConversation" />
      </button>

      <div
        v-if="(isTeachingGroup && isManager) || isLessonStudy"
        class="ws-popover-divider"
      />

      <button
        v-if="channel"
        class="ws-popover-item"
        @click="handleCopyChannelLink"
      >
        <Link2 class="ws-popover-icon" />
        <I18nText k="workshop.copyLink" />
      </button>

      <button
        v-if="channel?.is_joined"
        class="ws-popover-item"
        @click="handleMarkAllRead"
      >
        <CheckCheck class="ws-popover-icon" />
        <I18nText k="workshop.markAllReadChannel" />
      </button>

      <template v-if="isLessonStudy && isManager && channel">
        <div class="ws-popover-divider" />
        <button
          class="ws-popover-item"
          @click="handleCycleStudyStatus"
        >
          <RefreshCw class="ws-popover-icon" />
          <I18nText k="workshop.cycleStudyStatus" />
        </button>
        <button
          class="ws-popover-item"
          @click="handleToggleResolved"
        >
          <CircleDot class="ws-popover-icon" />
          <I18nText
            v-if="channel.is_resolved"
            k="workshop.reopenStudy"
          /><I18nText
            v-else
            k="workshop.markStudyResolved"
          />
        </button>
        <button
          class="ws-popover-item"
          @click="openDeadlineDialog"
        >
          <CalendarClock class="ws-popover-icon" />
          <I18nText k="workshop.setDeadline" />
        </button>
        <button
          v-if="channel.deadline"
          class="ws-popover-item"
          @click="handleClearDeadline"
        >
          <span class="ws-popover-icon ws-popover-icon--text">∅</span>
          <I18nText k="workshop.clearDeadline" />
        </button>
      </template>

      <div class="ws-popover-divider" />

      <button
        v-if="channel?.is_joined"
        class="ws-popover-item"
        @click="handleToggleMute"
      >
        <component
          :is="channel?.is_muted ? Bell : BellOff"
          class="ws-popover-icon"
        />
        <I18nText
          v-if="channel?.is_muted"
          k="workshop.unmuteChannel"
        /><I18nText
          v-else
          k="workshop.muteChannel"
        />
      </button>

      <button
        v-if="channel?.is_joined"
        class="ws-popover-item"
        @click="handleTogglePin"
      >
        <component
          :is="channel?.pin_to_top ? PinOff : Pin"
          class="ws-popover-icon"
        />
        <I18nText
          v-if="channel?.pin_to_top"
          k="workshop.unpinChannel"
        /><I18nText
          v-else
          k="workshop.pinChannel"
        />
      </button>

      <button
        class="ws-popover-item"
        @click="handleOpenSettings"
      >
        <Settings class="ws-popover-icon" />
        <I18nText k="workshop.channelSettings" />
      </button>

      <button
        v-if="canArchiveChannel"
        type="button"
        class="ws-popover-item"
        @click="handleArchiveChannel"
      >
        <Archive class="ws-popover-icon" />
        <I18nText
          v-if="isAnnounce"
          k="workshop.archiveAnnounceChannel"
        /><template v-else
          ><I18nText
            v-if="isTeachingGroup"
            k="workshop.archiveTeachingGroup" /><I18nText
            v-else
            k="workshop.archiveLessonStudy"
        /></template>
      </button>

      <button
        v-if="canArchiveChannel"
        type="button"
        class="ws-popover-item ws-popover-item--danger"
        @click="handleDeleteChannel"
      >
        <Trash2 class="ws-popover-icon" />
        <I18nText
          v-if="isAnnounce"
          k="workshop.deleteAnnounceChannel"
        /><template v-else
          ><I18nText
            v-if="isTeachingGroup"
            k="workshop.deleteTeachingGroup" /><I18nText
            v-else
            k="workshop.deleteLessonStudy"
        /></template>
      </button>

      <div class="ws-popover-divider" />

      <button
        v-if="channel?.is_joined && channel?.channel_type !== 'announce'"
        class="ws-popover-item ws-popover-item--danger"
        @click="handleLeave"
      >
        <LogOut class="ws-popover-icon" />
        <I18nText k="workshop.leave" />
      </button>
    </div>
  </el-popover>

  <SwissGlassDialog
    v-model="deadlineDialogVisible"
    :ribbon="t('swissGlass.hero.deadline.ribbon')"
    ribbon-key="swissGlass.hero.deadline.ribbon"
    :title="t('swissGlass.hero.deadline.title')"
    title-key="swissGlass.hero.deadline.title"
    :line1="t('swissGlass.hero.deadline.line1')"
    line1-key="swissGlass.hero.deadline.line1"
    :icon="CalendarClock"
    width="min(400px, 92vw)"
  >
    <DeadlineDateTimePicker
      v-model="deadlineDraft"
      :teleported="true"
    />
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          @click="deadlineDialogVisible = false"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          :disabled="!deadlineDraft"
          @click="handleSaveDeadline"
        >
          <I18nText k="common.save" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped>
.ws-popover-menu {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: -4px;
}

.ws-popover-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  font-size: 13px;
  color: hsl(0deg 0% 30%);
  background: none;
  border: none;
  border-radius: 5px;
  cursor: pointer;
  width: 100%;
  text-align: left;
  transition: background 120ms ease;
}

.ws-popover-item:hover {
  background: hsl(0deg 0% 0% / 5%);
}

.ws-popover-item--emphasis {
  font-weight: 600;
  color: hsl(228deg 45% 32%);
}

.ws-popover-item--danger {
  color: hsl(0deg 60% 48%);
}

.ws-popover-item--danger:hover {
  background: hsl(0deg 70% 97%);
}

.ws-popover-icon {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
  opacity: 0.7;
}

.ws-popover-icon--text {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 700;
  opacity: 0.55;
}

.ws-popover-divider {
  height: 1px;
  background: hsl(0deg 0% 0% / 8%);
  margin: 2px 0;
}
</style>

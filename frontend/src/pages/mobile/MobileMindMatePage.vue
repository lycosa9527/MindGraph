<script setup lang="ts">
/**
 * MobileMindMatePage — ChatGPT-style mobile chat.
 * Single top bar: home/history on left, "MindMate" center, new chat on right.
 * Reuses MindmatePanel internals but with a custom mobile header.
 */
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { storeToRefs } from 'pinia'

import { ElDrawer } from 'element-plus'

import { FolderPlus, Home, Menu, Plus, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import ShareExportModal from '@/components/panels/ShareExportModal.vue'
import MindmateAgentAvatar from '@/components/panels/mindmate/MindmateAgentAvatar.vue'
import MindmateDeleteSelectChrome from '@/components/panels/mindmate/MindmateDeleteSelectChrome.vue'
import MindmateInput from '@/components/panels/mindmate/MindmateInput.vue'
import MindmateMessages from '@/components/panels/mindmate/MindmateMessages.vue'
import ChatHistory from '@/components/sidebar/ChatHistory.vue'
import { useLanguage, useNotifications } from '@/composables'
import { useMindMate } from '@/composables/mindmate/useMindMate'
import type { FeedbackRating } from '@/composables/mindmate/useMindMate'
import { useMindMateBranding } from '@/composables/mindmate/useMindMateBranding'
import { useMindmateBubbleLibraryActions } from '@/composables/mindmate/useMindmateBubbleLibraryActions'
import { useConversations, usePinnedConversations } from '@/composables/queries'
import {
  useAuthStore,
  useMindMateStore,
  useTeachingDesignExportStore,
  useVoiceStore,
} from '@/stores'
import type { MindMateMessage } from '@/stores/mindmateActiveThread'
import { copyMindmateAssistantMessage } from '@/utils/copyMindmateMessage'
import { mindmateSharePairIds, toggleMindmateSharePair } from '@/utils/mindmateSharePairs'

const router = useRouter()
const { t } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()
const mindMateStore = useMindMateStore()
const { loadPhase: mindMateLoadPhase } = storeToRefs(mindMateStore)
const teachingDesignExport = useTeachingDesignExportStore()
const { exportingMessageId: exportingWordTemplateId, archivingMessageId } =
  storeToRefs(teachingDesignExport)
const voiceStore = useVoiceStore()

const { displayName } = useMindMateBranding('md')

const displayTitle = ref(displayName.value)
const isTypingTitle = ref(false)

const mindMate = useMindMate({
  onError: (error: string) => {
    notify.error(error)
  },
  onTitleChanged: (title: string, oldTitle?: string) => {
    animateTitleChange(title, oldTitle)
  },
})
const { savingToLibraryId, saveSelectedClip, deleteSelectedTurns } =
  useMindmateBubbleLibraryActions({
    deleteAssistantTurns: mindMate.deleteAssistantTurns,
  })

const inputText = ref('')
const editingMessageId = ref<string | null>(null)
const editingContent = ref('')
const hoveredMessageId = ref<string | null>(null)
const showHistoryDrawer = ref(false)
const showShareModal = ref(false)
const librarySelectMode = ref(false)
const deleteSelectMode = ref(false)
const selectedMessageIds = ref<string[]>([])
const messageSelectMode = computed(() => librarySelectMode.value || deleteSelectMode.value)

const isLoading = computed(
  () => mindMateStore.isGenerating || mindMate.isLoading.value || mindMate.isStreaming.value
)

const userAvatar = computed(() => authStore.user?.avatar?.trim() || '')

const showWelcome = computed(
  () => !mindMate.hasMessages.value && !mindMate.isLoading.value && !mindMate.isStreaming.value
)

const welcomeMessageParams = computed(() => ({
  username: authStore.user?.username || '',
  agentName: displayName.value,
}))

function syncHeaderTitleFromBranding() {
  if (isTypingTitle.value) {
    return
  }
  if (showWelcome.value) {
    displayTitle.value = displayName.value
  }
}

watch(displayName, () => {
  syncHeaderTitleFromBranding()
})

watch(showWelcome, (welcome) => {
  if (welcome) {
    syncHeaderTitleFromBranding()
  }
})

const { data: conversationsData } = useConversations()
const { data: pinnedData } = usePinnedConversations()

watch(
  [conversationsData, pinnedData],
  ([convs, pinned]) => {
    if (convs && pinned !== undefined) {
      mindMateStore.syncConversationsFromQuery(convs, pinned)
    }
  },
  { immediate: true }
)

watch(
  () => mindMateStore.conversationTitle,
  (newTitle) => {
    if (!isTypingTitle.value && newTitle !== displayTitle.value) {
      displayTitle.value = newTitle
    }
  }
)

async function animateTitleChange(newTitle: string, oldTitle?: string) {
  if (isTypingTitle.value) return
  isTypingTitle.value = true
  const currentTitle = oldTitle ?? displayTitle.value

  for (let i = currentTitle.length; i >= 0; i--) {
    displayTitle.value = currentTitle.substring(0, i)
    await new Promise((resolve) => setTimeout(resolve, 20))
  }
  for (let i = 0; i <= newTitle.length; i++) {
    displayTitle.value = newTitle.substring(0, i)
    await new Promise((resolve) => setTimeout(resolve, 30))
  }
  isTypingTitle.value = false
}

function goHome() {
  router.push('/m')
}

function toggleHistory() {
  showHistoryDrawer.value = !showHistoryDrawer.value
}

function startNewConversation() {
  if (!authStore.isAuthenticated) {
    authStore.handleTokenExpired(undefined, undefined)
    return
  }
  mindMate.startNewConversation()
  displayTitle.value = displayName.value
  librarySelectMode.value = false
  deleteSelectMode.value = false
  selectedMessageIds.value = []
}

function beginLibrarySelect(message: MindMateMessage): void {
  if (!authStore.isAuthenticated) {
    notify.warningKey('mindmate.saveToLibraryNeedsLogin')
    return
  }
  librarySelectMode.value = true
  deleteSelectMode.value = false
  const pairIds = mindmateSharePairIds(mindMate.messages.value, message.id)
  const selected = new Set(selectedMessageIds.value)
  for (const id of pairIds) {
    selected.add(id)
  }
  selectedMessageIds.value = [...selected]
}

function toggleLibrarySelect(messageId: string): void {
  selectedMessageIds.value = toggleMindmateSharePair(
    selectedMessageIds.value,
    mindmateSharePairIds(mindMate.messages.value, messageId)
  )
}

function beginDeleteSelect(messageId: string): void {
  if (!deleteSelectMode.value) {
    selectedMessageIds.value = []
  }
  deleteSelectMode.value = true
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
    cancelLibrarySelect()
  }
}

function cancelLibrarySelect(): void {
  librarySelectMode.value = false
  deleteSelectMode.value = false
  selectedMessageIds.value = []
}

async function saveSelectedLibraryClip(): Promise<void> {
  const saved = await saveSelectedClip({
    title: mindMate.conversationTitle.value || displayTitle.value,
    messages: mindMate.messages.value,
    selectedIds: selectedMessageIds.value,
  })
  if (saved) {
    cancelLibrarySelect()
  }
}

watch(
  () => mindMateStore.currentConversationId,
  (conversationId, previousId) => {
    if (showHistoryDrawer.value && conversationId && conversationId !== previousId) {
      showHistoryDrawer.value = false
    }
    if (conversationId !== previousId) {
      cancelLibrarySelect()
    }
  }
)

async function sendMessage() {
  if ((!inputText.value.trim() && mindMate.pendingFiles.value.length === 0) || isLoading.value)
    return
  const message = inputText.value.trim()
  inputText.value = ''
  await mindMate.sendMessage(message)
}

function handleSuggestionSelect(suggestion: string) {
  inputText.value = suggestion
  nextTick(() => {
    sendMessage()
  })
}

async function handleFileSelect(files: FileList) {
  if (!files || files.length === 0) return
  for (const file of Array.from(files)) {
    await mindMate.uploadFile(file)
  }
}

function stopGeneration() {
  mindMate.stopGeneration()
}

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

function regenerateMessage(messageId: string) {
  mindMate.regenerateMessage(messageId)
}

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

async function handleFeedback(messageId: string, rating: FeedbackRating) {
  const message = mindMate.messages.value.find((m) => m.id === messageId)
  if (!message) return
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

function startEdit(message: { id: string; content: string }) {
  editingMessageId.value = message.id
  editingContent.value = message.content
}

function cancelEdit() {
  editingMessageId.value = null
  editingContent.value = ''
}

async function saveEdit(content: string) {
  if (!editingMessageId.value || !content.trim()) {
    cancelEdit()
    return
  }
  const messageId = editingMessageId.value
  editingMessageId.value = null
  editingContent.value = ''
  const msgIndex = mindMate.messages.value.findIndex((m) => m.id === messageId)
  if (msgIndex !== -1) {
    mindMate.messages.value = mindMate.messages.value.slice(0, msgIndex)
  }
  await mindMate.sendMessage(content, false)
}

function hasPreviousUserMessage(messageId: string): boolean {
  const msgIndex = mindMate.messages.value.findIndex((m) => m.id === messageId)
  if (msgIndex <= 0) return false
  for (let i = msgIndex - 1; i >= 0; i--) {
    if (mindMate.messages.value[i].role === 'user') return true
  }
  return false
}

function isLastAssistantMessage(messageId: string): boolean {
  const assistantMessages = mindMate.messages.value.filter((m) => m.role === 'assistant')
  if (assistantMessages.length === 0) return false
  return assistantMessages[assistantMessages.length - 1].id === messageId
}

onUnmounted(() => {
  voiceStore.reset()
})
</script>

<template>
  <div class="mobile-mindmate flex flex-col h-full overflow-hidden bg-white">
    <!-- Single top bar -->
    <header class="mobile-mm-header flex items-center h-12 px-3 border-b border-gray-200 shrink-0">
      <div class="flex items-center gap-1">
        <button
          class="flex items-center justify-center w-8 h-8 rounded-lg active:bg-gray-100 transition-colors"
          :aria-label="t('mobile.navHome', 'Home')"
          @click="goHome"
        >
          <Home
            :size="18"
            class="text-gray-500"
          />
        </button>
        <button
          class="flex items-center justify-center w-8 h-8 rounded-lg active:bg-gray-100 transition-colors"
          :aria-label="t('sidebar.diagramHistory.title', 'History')"
          @click="toggleHistory"
        >
          <Menu
            :size="18"
            class="text-gray-600"
          />
        </button>
      </div>

      <h1
        class="flex-1 text-center text-base font-semibold text-gray-800 truncate"
        :class="{ 'typing-cursor': isTypingTitle }"
      >
        {{ displayTitle }}
      </h1>

      <button
        class="flex items-center justify-center w-8 h-8 rounded-lg active:bg-gray-100 transition-colors"
        :disabled="!authStore.isAuthenticated"
        :aria-label="t('mindmate.newChat', 'New chat')"
        @click="startNewConversation"
      >
        <Plus
          :size="18"
          class="text-gray-600"
        />
      </button>
    </header>

    <!-- Conversation History Drawer -->
    <ElDrawer
      v-model="showHistoryDrawer"
      :title="t('mindmate.historyTitle')"
      direction="ltr"
      size="80%"
      append-to-body
      class="history-drawer"
    >
      <ChatHistory />
    </ElDrawer>

    <!-- Welcome mode: single scrollable page (avatar + suggestions + input together) -->
    <div
      v-if="showWelcome"
      class="mobile-welcome-scroll flex-1 min-h-0 overflow-y-auto"
    >
      <!-- Welcome content — avatar + text, centered -->
      <div class="flex flex-col items-center justify-center px-6 pt-16 pb-6">
        <MindmateAgentAvatar :size="64" />
        <div class="text-center mt-4">
          <div class="text-lg font-medium text-gray-800">{{ displayName }}</div>
          <div class="text-sm text-gray-500 mt-1">
            <I18nText
              k="mindmate.welcome"
              :params="welcomeMessageParams"
              align="center"
            />
          </div>
        </div>
      </div>

      <!-- Suggestions + input -->
      <div class="px-4 pb-8">
        <MindmateInput
          v-model:input-text="inputText"
          mode="fullpage"
          :is-loading="isLoading"
          :is-streaming="mindMate.isStreaming.value"
          :is-uploading="mindMate.isUploading.value"
          :pending-files="mindMate.pendingFiles.value"
          :show-suggestions="true"
          :show-file-upload="true"
          @send="sendMessage"
          @stop="stopGeneration"
          @upload="handleFileSelect"
          @remove-file="mindMate.removeFile"
          @suggestion-select="handleSuggestionSelect"
        />
      </div>
    </div>

    <!-- Chat mode: scrolling messages + fixed input at bottom -->
    <template v-else>
      <MindmateDeleteSelectChrome
        v-if="deleteSelectMode"
        :disabled="selectedMessageIds.length === 0"
        @cancel="cancelLibrarySelect"
        @confirm="confirmDeleteSelected"
      />
      <MindmateMessages
        mode="fullpage"
        :messages="mindMate.messages.value"
        :user-avatar="userAvatar"
        :show-welcome="false"
        :is-loading="mindMate.isLoading.value"
        :is-streaming="mindMate.isStreaming.value"
        :load-phase="mindMateLoadPhase"
        :is-loading-history="mindMate.isLoadingHistory.value"
        :editing-message-id="editingMessageId"
        :editing-content="editingContent"
        :hovered-message-id="hoveredMessageId"
        :is-last-assistant-message="isLastAssistantMessage"
        :has-previous-user-message="hasPreviousUserMessage"
        :exporting-word-template-id="exportingWordTemplateId"
        :archiving-teaching-design-id="archivingMessageId"
        :saving-to-library-id="savingToLibraryId"
        :select-mode="messageSelectMode"
        :selected-message-ids="selectedMessageIds"
        @edit="startEdit"
        @cancel-edit="cancelEdit"
        @save-edit="saveEdit"
        @copy="copyMessage"
        @regenerate="regenerateMessage"
        @feedback="handleFeedback"
        @share="showShareModal = true"
        @export-word-template="exportWordTemplate"
        @archive-teaching-design="archiveTeachingDesign"
        @toggle-select="toggleLibrarySelect"
        @save-to-library="beginLibrarySelect"
        @delete="beginDeleteSelect"
        @message-hover="hoveredMessageId = $event"
      />

      <div
        v-if="librarySelectMode"
        class="mobile-mm-select-bar"
      >
        <span
          ><I18nText
            k="mindmate.bubble.selected"
            :params="{ n: selectedMessageIds.length }"
        /></span>
        <button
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
          @click="cancelLibrarySelect"
        >
          <X
            :size="14"
            aria-hidden="true"
          />
          <I18nText k="mindmate.bubble.cancelSelect" />
        </button>
      </div>

      <div
        class="mobile-mm-input shrink-0"
      >
        <MindmateInput
          v-model:input-text="inputText"
          mode="fullpage"
          :is-loading="isLoading"
          :is-streaming="mindMate.isStreaming.value"
          :is-uploading="mindMate.isUploading.value"
          :pending-files="mindMate.pendingFiles.value"
          :show-suggestions="false"
          :show-file-upload="true"
          @send="sendMessage"
          @stop="stopGeneration"
          @upload="handleFileSelect"
          @remove-file="mindMate.removeFile"
          @suggestion-select="handleSuggestionSelect"
        />
      </div>
    </template>

    <ShareExportModal
      v-model:visible="showShareModal"
      :messages="mindMate.messages.value"
      :conversation-title="mindMate.conversationTitle.value"
    />
  </div>
</template>

<style scoped>
.mobile-mm-header {
  -webkit-user-select: none;
  user-select: none;
  z-index: 10;
  padding-top: env(safe-area-inset-top);
}

.typing-cursor::after {
  content: '|';
  animation: blink 0.8s step-end infinite;
}

@keyframes blink {
  50% {
    opacity: 0;
  }
}

.mobile-welcome-scroll {
  -webkit-overflow-scrolling: touch;
}

.mobile-mm-input {
  padding-bottom: env(safe-area-inset-bottom);
}

.mobile-mm-select-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  color: #44403c;
  font-size: 13px;
}

.mobile-mm-select-bar button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 28px;
  padding: 0 10px;
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  color: #44403c;
  font-size: 12px;
}

/* Shrink avatars in conversation bubbles */
.mobile-mindmate :deep(.message .el-avatar) {
  width: 28px !important;
  height: 28px !important;
  min-width: 28px !important;
  font-size: 14px !important;
  line-height: 28px !important;
}

.mobile-mindmate :deep(.message .el-avatar img) {
  width: 28px !important;
  height: 28px !important;
}

/* Widen message bubbles to use more screen */
.mobile-mindmate :deep(.message-content) {
  max-width: 88% !important;
}

.mobile-mindmate :deep(.edit-input-wrapper) {
  max-width: 88% !important;
}

/* Tighten gap between avatar and bubble */
.mobile-mindmate :deep(.message) {
  gap: 8px !important;
}

/* Remove bottom padding on input so it touches screen edge */
.mobile-mindmate :deep(.input-area-fullpage) {
  padding-bottom: 8px !important;
  padding-left: 12px !important;
  padding-right: 12px !important;
  max-width: 100% !important;
}

.mobile-mindmate :deep(.suggestions-above-input) {
  padding-left: 12px !important;
  padding-right: 12px !important;
  max-width: 100% !important;
}
</style>

<style>
/* Global styles for ElDrawer (teleported to body, can't use scoped) */
.el-drawer.history-drawer .el-drawer__body {
  display: flex !important;
  flex-direction: column;
  overflow: hidden !important;
  padding: 0 !important;
  background: #ffffff !important;
}

.el-drawer.history-drawer .chat-history {
  flex: 1 1 auto;
  min-height: 0;
  border-top: none;
}

.el-drawer.history-drawer .folder-btn,
.el-drawer.history-drawer .more-btn,
.el-drawer.history-drawer .folder-actions {
  opacity: 1 !important;
  pointer-events: auto !important;
}

.el-drawer.history-drawer .folder-count {
  visibility: hidden;
}

@media (max-width: 640px) {
  .el-drawer.history-drawer {
    width: 80vw !important;
    max-width: 320px !important;
    background: #ffffff !important;
  }

  .el-drawer.history-drawer .el-drawer__header {
    padding: 16px !important;
    margin-bottom: 0 !important;
    border-bottom: 1px solid #e5e7eb !important;
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
  }

  .el-drawer.history-drawer .el-drawer__header span {
    font-size: 16px !important;
    font-weight: 600 !important;
    color: #1f2937 !important;
  }

  .el-drawer.history-drawer .el-drawer__header .el-drawer__close-btn {
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    order: 1 !important;
    width: 32px !important;
    height: 32px !important;
    padding: 0 !important;
    border-radius: 8px !important;
    margin: 0 !important;
  }

  .el-overlay {
    background-color: rgba(0, 0, 0, 0.4) !important;
  }
}
</style>

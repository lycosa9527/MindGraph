<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import { useResizeObserver } from '@vueuse/core'

import { ElButton, ElIcon, ElLoading, ElScrollbar } from 'element-plus'

import { Bottom } from '@element-plus/icons-vue'

import { useLanguage } from '@/composables'
import type { MindMateMessage } from '@/composables/mindmate/useMindMate'
import { useUIStore } from '@/stores'
import type { ModelLoadPhase } from '@/stores/llmResults'

import MessageBubble from './MessageBubble.vue'
import MindmateAgentAvatar from './MindmateAgentAvatar.vue'
import MindmateWelcome from './MindmateWelcome.vue'

// v-loading directive
const vLoading = ElLoading.directive

const { t } = useLanguage()
const uiStore = useUIStore()

// Loading background color (dark mode aware)
const loadingBackground = computed(() =>
  uiStore.isDark ? 'rgba(31, 41, 55, 0.9)' : 'rgba(255, 255, 255, 0.9)'
)

const props = defineProps<{
  mode?: 'panel' | 'fullpage'
  messages: MindMateMessage[]
  userAvatar: string
  showWelcome?: boolean
  showModeSwitch?: boolean
  homeMode?: 'dialogue' | 'seminar'
  isLoading?: boolean
  isStreaming?: boolean
  loadPhase?: ModelLoadPhase
  isLoadingHistory?: boolean
  editingMessageId?: string | null
  editingContent?: string
  hoveredMessageId?: string | null
  isLastAssistantMessage?: (messageId: string) => boolean
  hasPreviousUserMessage?: (messageId: string) => boolean
  exportingWordTemplateId?: string | null
  archivingTeachingDesignId?: string | null
  savingToLibraryId?: string | null
  selectMode?: boolean
  selectedMessageIds?: string[]
}>()

const emit = defineEmits<{
  (e: 'update:homeMode', mode: 'dialogue' | 'seminar'): void
  (e: 'openSeminarDemo'): void
  (e: 'edit', message: MindMateMessage): void
  (e: 'cancelEdit'): void
  (e: 'saveEdit', content: string): void
  (e: 'copy', content: string): void
  (e: 'regenerate', messageId: string): void
  (e: 'feedback', messageId: string, rating: 'like' | 'dislike' | null): void
  (e: 'share', messageId: string): void
  (e: 'toggleSelect', messageId: string): void
  (e: 'exportWordTemplate', message: MindMateMessage): void
  (e: 'archiveTeachingDesign', message: MindMateMessage): void
  (e: 'saveToLibrary', message: MindMateMessage): void
  (e: 'delete', messageId: string): void
  (e: 'messageHover', messageId: string | null): void
  (e: 'scrollToBottom', force?: boolean): void
}>()

const scrollbarRef = ref<InstanceType<typeof ElScrollbar> | null>(null)
const messagesWrapperRef = ref<HTMLElement | null>(null)
const userAtBottom = ref(true) // Track if user is at/near bottom for smart auto-scroll

// Use VueUse's useResizeObserver for automatic cleanup
// Auto-scroll when content height changes (e.g., images load) if user is at bottom
useResizeObserver(messagesWrapperRef, () => {
  if (userAtBottom.value) {
    scrollToBottom()
  }
})

// Show scroll-to-bottom button when user is scrolled up and has messages
const showScrollButton = computed(() => {
  return !userAtBottom.value && props.messages.length > 0
})

// Check if user is near bottom (within 100px threshold)
function isNearBottom(): boolean {
  if (!scrollbarRef.value) return true
  const scrollContainer = scrollbarRef.value.$el.querySelector('.el-scrollbar__wrap')
  if (!scrollContainer) return true
  const threshold = 100
  const distanceFromBottom =
    scrollContainer.scrollHeight - scrollContainer.scrollTop - scrollContainer.clientHeight
  return distanceFromBottom <= threshold
}

// Handle scroll events to track user position
function handleScroll() {
  userAtBottom.value = isNearBottom()
}

// Scroll to bottom of messages (only if user is at bottom or forced)
async function scrollToBottom(force = false) {
  await nextTick()
  if (!scrollbarRef.value) return

  // Only auto-scroll if user is already at bottom or force is true
  if (!force && !userAtBottom.value) return

  const scrollContainer = scrollbarRef.value.$el.querySelector('.el-scrollbar__wrap')
  if (scrollContainer) {
    scrollContainer.scrollTop = scrollContainer.scrollHeight
    userAtBottom.value = true
  }
}

// Force scroll to bottom (for button click)
function forceScrollToBottom() {
  scrollToBottom(true)
  emit('scrollToBottom', true)
}

// Set up scroll listener for smart auto-scroll
// Note: ResizeObserver is handled by VueUse's useResizeObserver above (auto-cleanup)
onMounted(() => {
  nextTick(() => {
    if (scrollbarRef.value) {
      const scrollContainer = scrollbarRef.value.$el.querySelector('.el-scrollbar__wrap')
      if (scrollContainer) {
        scrollContainer.addEventListener('scroll', handleScroll, { passive: true })
      }
    }
  })
})

// Clean up scroll listener (VueUse's useResizeObserver auto-cleans up)
onUnmounted(() => {
  if (scrollbarRef.value) {
    const scrollContainer = scrollbarRef.value.$el.querySelector('.el-scrollbar__wrap')
    if (scrollContainer) {
      scrollContainer.removeEventListener('scroll', handleScroll)
    }
  }
})

// Watch for new messages - force scroll when a new message is added
watch(
  () => props.messages.length,
  async (newLen, oldLen) => {
    // Force scroll when user sends a message (new message added)
    const isNewUserMessage = newLen > oldLen && props.messages[newLen - 1]?.role === 'user'
    await scrollToBottom(isNewUserMessage)
  }
)

// Scroll when streaming updates content (respects user scroll position)
watch(
  () => props.messages[props.messages.length - 1]?.content,
  async () => {
    if (props.isStreaming) {
      await scrollToBottom()
    }
  }
)
</script>

<template>
  <div
    v-loading="isLoadingHistory ?? false"
    :element-loading-text="t('common.loading')"
    :element-loading-background="loadingBackground"
    class="messages-container"
  >
    <div
      v-if="showWelcome"
      class="messages-wrapper messages-wrapper--welcome"
    >
      <MindmateWelcome
        :mode="mode"
        :show-mode-switch="showModeSwitch"
        :home-mode="homeMode"
        @update:home-mode="emit('update:homeMode', $event)"
        @open-seminar-demo="emit('openSeminarDemo')"
      />
    </div>

    <template v-else>
      <ElScrollbar
        ref="scrollbarRef"
        class="messages-scrollbar"
      >
        <div
          ref="messagesWrapperRef"
          class="messages-wrapper p-4"
        >
          <MessageBubble
            v-for="message in messages"
            :key="message.id"
            :message="message"
            :user-avatar="userAvatar"
            :agent-load-phase="message.isStreaming ? (loadPhase ?? 'idle') : 'idle'"
            :is-editing="editingMessageId === message.id"
            :editing-content="editingContent"
            :is-hovered="hoveredMessageId === message.id"
            :is-last-assistant="isLastAssistantMessage?.(message.id) ?? false"
            :has-previous-user-message="hasPreviousUserMessage?.(message.id) ?? false"
            :is-loading="isLoading"
            :exporting-word-template="exportingWordTemplateId === message.id"
            :archiving-teaching-design="archivingTeachingDesignId === message.id"
            :saving-to-library="savingToLibraryId === message.id"
            :select-mode="selectMode"
            :selected="selectedMessageIds?.includes(message.id) ?? false"
            @edit="emit('edit', $event)"
            @cancel-edit="emit('cancelEdit')"
            @save-edit="emit('saveEdit', $event)"
            @copy="emit('copy', $event)"
            @regenerate="emit('regenerate', $event)"
            @feedback="
              (messageId: string, rating: 'like' | 'dislike' | null) =>
                emit('feedback', messageId, rating)
            "
            @share="emit('share', $event)"
            @toggle-select="emit('toggleSelect', message.id)"
            @export-word-template="emit('exportWordTemplate', $event)"
            @archive-teaching-design="emit('archiveTeachingDesign', $event)"
            @save-to-library="emit('saveToLibrary', $event)"
            @delete="emit('delete', $event)"
            @mouseenter="emit('messageHover', message.id)"
            @mouseleave="emit('messageHover', null)"
          />

          <div
            v-if="loadPhase === 'sending'"
            class="flex items-start gap-2.5"
          >
            <MindmateAgentAvatar
              :size="36"
              avatar-class="mindmate-avatar"
              phase="sending"
            />
          </div>
        </div>
      </ElScrollbar>

      <transition name="fade">
        <ElButton
          v-if="showScrollButton"
          class="scroll-to-bottom-btn"
          circle
          @click="forceScrollToBottom"
        >
          <ElIcon><Bottom /></ElIcon>
        </ElButton>
      </transition>
    </template>
  </div>
</template>

<style scoped>
@import './mindmate.css';

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>

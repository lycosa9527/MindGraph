<script setup lang="ts">
/**
 * Mind map one-sentence panel — Kitty chat (text-only).
 */
import { computed, inject, onMounted, onUnmounted, ref } from 'vue'

import { ElAvatar } from 'element-plus'

import { Camera, Mic, Send } from '@lucide/vue'

import AiGenerateGlassHero from '@/components/canvas/AiGenerateGlassHero.vue'
import OneSentenceKittyAvatar from '@/components/canvas/OneSentenceKittyAvatar.vue'
import OneSentenceNodeActionGuide from '@/components/canvas/OneSentenceNodeActionGuide.vue'
import KittyBlackCatMascot from '@/components/kitty/KittyBlackCatMascot.vue'
import KittyTtsToggleButton from '@/components/kitty/KittyTtsToggleButton.vue'
import { useLanguage } from '@/composables'
import { resolveMessageClarifyChoices } from '@/composables/canvasToolbar/oneSentenceClarifyChoices'
import { useMindMapOneSentenceChat } from '@/composables/canvasToolbar/useMindMapOneSentenceChat'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { KITTY_CANVAS_OWNER_KEY } from '@/composables/kitty/kittyCanvasOwnerKey'
import { buildConceptMapOneSentenceSuggestions } from '@/config/conceptMapOneSentenceSuggestions'
import {
  ONE_SENTENCE_SUGGESTION_ROTATE_MS,
  oneSentenceSuggestionKeysForDiagram,
} from '@/config/oneSentenceNodeActionSuggestions'
import { useAuthStore } from '@/stores'
import type { OneSentenceChatMessage, OneSentenceClarifyChoice } from '@/stores/oneSentence'
import { resolveUserAvatarEmoji, userAvatarImageSrc } from '@/utils/userAvatarEmoji'

const emit = defineEmits<{
  (e: 'close'): void
}>()

const { t, isZh } = useLanguage()
const authStore = useAuthStore()
const diagramStore = useDiagramSession()
const canvasOwner = inject(KITTY_CANVAS_OWNER_KEY, null)
if (canvasOwner === null) {
  throw new Error('MindMapOneSentencePanel requires Kitty canvas owner from CanvasPage')
}

const {
  draft,
  messages,
  isInputBlocked,
  mobileKittyOwnsEditInput,
  kittySessionDivergence,
  kittyAgentState,
  asrListening,
  sendDraft,
  uploadConversationImage,
  selectClarifyChoice,
  toggleMic,
  bindChatScroll,
} = useMindMapOneSentenceChat()

const userAvatar = computed(() => resolveUserAvatarEmoji(authStore.user?.avatar))
const userAvatarSrc = computed(() => userAvatarImageSrc(authStore.user?.avatar))
const photoInputRef = ref<HTMLInputElement | null>(null)
const photoUploading = ref(false)

function messageChoices(msg: OneSentenceChatMessage): OneSentenceClarifyChoice[] {
  return resolveMessageClarifyChoices(messages.value, msg)
}

const inputDisabled = computed(() => isInputBlocked.value)

const sendDisabled = computed(() => inputDisabled.value || !draft.value.trim())

const isConceptMap = computed(() => diagramStore.type === 'concept_map')
const suggestionKeys = computed(() => oneSentenceSuggestionKeysForDiagram(diagramStore.type))
const conceptMapSuggestions = computed(() =>
  isConceptMap.value
    ? buildConceptMapOneSentenceSuggestions(diagramStore.data?.nodes, isZh.value)
    : []
)
const activeSuggestionIndex = ref(0)
const nodeActionGuideOpen = ref(false)
let suggestionRotateTimer: ReturnType<typeof setInterval> | null = null

const showSuggestionBubble = computed(
  () => !inputDisabled.value && !draft.value.trim() && !nodeActionGuideOpen.value
)

const showFallbackThinking = computed(
  () => kittyAgentState.value === 'thinking' && !messages.value.some((row) => row.thinking)
)

const activeSuggestionKey = computed(
  () => suggestionKeys.value[activeSuggestionIndex.value] ?? suggestionKeys.value[0]
)

const activeConceptMapSuggestion = computed(() => {
  if (!isConceptMap.value || conceptMapSuggestions.value.length === 0) return ''
  const idx = activeSuggestionIndex.value % conceptMapSuggestions.value.length
  return conceptMapSuggestions.value[idx] ?? conceptMapSuggestions.value[0] ?? ''
})

const activeSuggestionTransitionKey = computed(() =>
  isConceptMap.value ? `cm-${activeConceptMapSuggestion.value}` : activeSuggestionKey.value
)

function startSuggestionRotation(): void {
  if (suggestionRotateTimer) {
    return
  }
  suggestionRotateTimer = setInterval(() => {
    const count = isConceptMap.value
      ? conceptMapSuggestions.value.length
      : suggestionKeys.value.length
    if (count === 0) return
    activeSuggestionIndex.value = (activeSuggestionIndex.value + 1) % count
  }, ONE_SENTENCE_SUGGESTION_ROTATE_MS)
}

function stopSuggestionRotation(): void {
  if (!suggestionRotateTimer) {
    return
  }
  clearInterval(suggestionRotateTimer)
  suggestionRotateTimer = null
}

function applyActiveSuggestion(): void {
  if (inputDisabled.value) {
    return
  }
  draft.value = isConceptMap.value ? activeConceptMapSuggestion.value : t(activeSuggestionKey.value)
}

function toggleNodeActionGuide(): void {
  nodeActionGuideOpen.value = !nodeActionGuideOpen.value
}

function applyNodeActionExample(example: string): void {
  if (inputDisabled.value) {
    return
  }
  draft.value = example
  nodeActionGuideOpen.value = false
}

function openPhotoPicker(): void {
  if (inputDisabled.value || photoUploading.value) {
    return
  }
  photoInputRef.value?.click()
}

async function onPhotoSelected(ev: Event): Promise<void> {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) {
    return
  }
  photoUploading.value = true
  try {
    await uploadConversationImage(file)
  } finally {
    photoUploading.value = false
  }
}

function setChatScrollEl(el: unknown): void {
  const node = el instanceof HTMLElement ? el : null
  bindChatScroll(node)
}

const inputPlaceholder = computed(() => {
  if (mobileKittyOwnsEditInput.value) {
    return t('canvas.mindMapOneSentence.mobileKittyOwnsInputPlaceholder')
  }
  if (asrListening.value) {
    return t('canvas.mindMapOneSentence.listeningPlaceholder')
  }
  return t('canvas.mindMapOneSentence.inputPlaceholder')
})

function handleClose(): void {
  emit('close')
}

function handleSend(): void {
  void sendDraft()
}

function handleMic(): void {
  void toggleMic()
}

function handleInputKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    event.stopPropagation()
    if (!sendDisabled.value) {
      handleSend()
    }
  }
}

onMounted(() => {
  startSuggestionRotation()
})

onUnmounted(() => {
  stopSuggestionRotation()
})
</script>

<template>
  <aside
    class="mind-map-side-rail-panel mind-map-one-sentence-panel pointer-events-auto w-104 max-w-[calc(100%-1.5rem)] ai-gen-shell ai-gen-shell--oneSentence"
    :aria-label="t('canvas.mindMapSideToolbar.oneSentence')"
  >
    <AiGenerateGlassHero
      variant="oneSentence"
      @close="handleClose"
    />

    <div
      :ref="setChatScrollEl"
      class="one-sentence-chat-scroll flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-3 py-3"
    >
      <div
        v-for="msg in messages"
        :key="msg.id"
        class="one-sentence-chat-row"
        :class="
          msg.role === 'user' ? 'one-sentence-chat-row--user' : 'one-sentence-chat-row--kitty'
        "
      >
        <div
          class="one-sentence-chat-message flex items-start gap-2"
          :class="msg.role === 'user' ? 'flex-row-reverse' : ''"
        >
          <OneSentenceKittyAvatar
            v-if="msg.role === 'kitty'"
            :size="32"
          />
          <ElAvatar
            v-else
            :size="32"
            :src="userAvatarSrc || undefined"
            class="one-sentence-user-avatar shrink-0"
          >
            {{ userAvatar }}
          </ElAvatar>

          <div
            class="one-sentence-chat-bubble"
            :class="{
              'one-sentence-chat-bubble--user': msg.role === 'user',
              'one-sentence-chat-bubble--kitty': msg.role === 'kitty',
              'one-sentence-chat-bubble--streaming': msg.streaming && !msg.thinking,
              'one-sentence-chat-bubble--thinking': msg.thinking,
              'one-sentence-chat-bubble--queued': msg.status === 'queued',
              'one-sentence-chat-bubble--failed': msg.status === 'failed',
            }"
            :data-request-status="msg.status || undefined"
          >
            <p class="one-sentence-chat-text">{{ msg.text }}</p>
            <p
              v-if="msg.role === 'user' && msg.status === 'queued'"
              class="one-sentence-chat-status"
            >
              <I18nText k="canvas.mindMapOneSentence.requestQueued" />
            </p>
            <p
              v-else-if="msg.role === 'user' && msg.status === 'failed'"
              class="one-sentence-chat-status one-sentence-chat-status--failed"
            >
              <I18nText k="canvas.mindMapOneSentence.requestFailed" />
            </p>
            <div
              v-if="messageChoices(msg).length"
              class="one-sentence-choices"
              role="group"
              :aria-label="t('canvas.mindMapOneSentence.clarifyChoices')"
            >
              <button
                v-for="choice in messageChoices(msg)"
                :key="`${msg.id}-${choice.index}`"
                type="button"
                class="one-sentence-choice"
                :class="`one-sentence-choice--${((choice.index - 1) % 3) + 1}`"
                :disabled="inputDisabled"
                @click="selectClarifyChoice(choice)"
              >
                <span class="one-sentence-choice-index">{{ choice.index }}</span>
                <span class="one-sentence-choice-label">{{ choice.label }}</span>
              </button>
            </div>
          </div>
        </div>
      </div>

      <div
        v-if="showFallbackThinking"
        class="one-sentence-chat-row one-sentence-chat-row--kitty"
        role="status"
        aria-live="polite"
      >
        <div class="one-sentence-chat-message flex items-start gap-2">
          <OneSentenceKittyAvatar :size="32" />
          <div
            class="one-sentence-chat-bubble one-sentence-chat-bubble--kitty one-sentence-chat-bubble--thinking"
          >
            <p class="one-sentence-chat-text"><I18nText k="canvas.kittyAnchor.thinking" /></p>
          </div>
        </div>
      </div>
    </div>

    <footer class="one-sentence-footer shrink-0 px-3 pb-3 pt-2">
      <p
        v-if="kittySessionDivergence"
        class="one-sentence-scope-divergence mb-2 rounded-xl border border-sky-200 bg-sky-50 px-3 py-2 text-[11px] leading-snug text-sky-950"
        role="status"
      >
        <I18nText k="canvas.mindMapOneSentence.scopeDivergenceHint" />
      </p>
      <p
        v-if="mobileKittyOwnsEditInput"
        class="one-sentence-mobile-lock mb-2 rounded-xl border border-violet-200 bg-violet-50 px-3 py-2 text-[11px] leading-snug text-violet-900"
        role="status"
      >
        <I18nText k="canvas.mindMapOneSentence.mobileKittyOwnsInput" />
      </p>
      <div class="one-sentence-input-stack">
        <OneSentenceNodeActionGuide
          v-model:open="nodeActionGuideOpen"
          class="one-sentence-node-action-guide-anchor"
          exclude-selector=".one-sentence-input-kitty"
          @select="applyNodeActionExample"
        />

        <div
          class="one-sentence-input-container"
          :class="{ 'one-sentence-input-container--disabled': inputDisabled }"
        >
          <button
            type="button"
            class="one-sentence-input-kitty"
            :class="{ 'one-sentence-input-kitty--active': nodeActionGuideOpen }"
            :aria-expanded="nodeActionGuideOpen"
            :aria-label="t('canvas.mindMapOneSentence.nodeActionGuide.title')"
            @click.stop="toggleNodeActionGuide"
          >
            <KittyBlackCatMascot :agent-state="kittyAgentState" />
          </button>

          <div
            v-if="showSuggestionBubble"
            class="one-sentence-suggestion-rotator"
            :aria-label="t('canvas.mindMapOneSentence.examplesTitle')"
          >
            <Transition
              name="one-sentence-suggestion-rotate"
              mode="out-in"
            >
              <button
                :key="activeSuggestionTransitionKey"
                type="button"
                class="one-sentence-suggestion-bubble"
                :disabled="inputDisabled"
                @click="applyActiveSuggestion"
              >
                <template v-if="isConceptMap">{{ activeConceptMapSuggestion }}</template>
                <I18nText
                  v-else
                  :k="activeSuggestionKey"
                />
              </button>
            </Transition>
          </div>

          <textarea
            v-model="draft"
            class="one-sentence-input-field"
            :placeholder="inputPlaceholder"
            rows="2"
            :disabled="inputDisabled"
            :aria-disabled="inputDisabled"
            @keydown="handleInputKeydown"
          />
          <div class="one-sentence-input-actions">
            <input
              ref="photoInputRef"
              type="file"
              accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
              class="one-sentence-photo-input"
              @change="onPhotoSelected"
            />
            <button
              type="button"
              class="one-sentence-input-icon"
              :aria-label="t('canvas.mindMapOneSentence.photoButton', 'Upload photo')"
              :disabled="inputDisabled || photoUploading"
              @click="openPhotoPicker"
            >
              <Camera
                class="h-4.5 w-4.5"
                :stroke-width="2"
              />
            </button>
            <KittyTtsToggleButton :apply="canvasOwner.kitty.setTtsEnabled" />
            <button
              type="button"
              class="one-sentence-input-icon"
              :class="{ 'one-sentence-input-icon--recording': asrListening }"
              :aria-label="t('canvas.mindMapOneSentence.micButton')"
              :disabled="inputDisabled || photoUploading"
              @click="handleMic"
            >
              <Mic
                class="h-4.5 w-4.5"
                :stroke-width="2"
              />
            </button>
            <button
              type="button"
              class="one-sentence-input-send"
              :disabled="sendDisabled || photoUploading"
              :aria-label="t('canvas.mindMapOneSentence.sendButton')"
              @click="handleSend"
            >
              <Send
                class="h-4.5 w-4.5"
                :stroke-width="2"
              />
            </button>
          </div>
        </div>
      </div>
    </footer>
  </aside>
</template>

<style scoped>
.mind-map-one-sentence-panel {
  overflow: hidden;
}

.one-sentence-footer {
  overflow: visible;
}

.one-sentence-input-stack {
  position: relative;
  padding-top: 2.5rem;
}

.one-sentence-node-action-guide-anchor {
  position: absolute;
  left: 0;
  bottom: calc(100% + 4px);
  z-index: 6;
}

.one-sentence-input-kitty {
  position: absolute;
  left: 6px;
  bottom: calc(100% - 6px);
  z-index: 5;
  display: block;
  width: 2.75rem;
  max-height: 3.5rem;
  aspect-ratio: 272 / 344;
  margin: 0;
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
  pointer-events: auto;
  border-radius: 10px;
  transition: transform 0.15s ease;
}

.one-sentence-input-kitty:hover {
  transform: translateY(-1px);
}

.one-sentence-input-kitty--active {
  transform: translateY(-1px);
}

.one-sentence-input-kitty:focus-visible {
  outline: 2px solid rgb(124 58 237 / 0.55);
  outline-offset: 2px;
}

.one-sentence-input-kitty:deep(.kitty-black-cat-mascot) {
  width: 100%;
  max-width: none;
  max-height: none;
  aspect-ratio: 272 / 344;
  margin: 0;
}

.one-sentence-input-kitty:deep(.black-cat-container) {
  width: 100%;
  height: 100%;
}

.one-sentence-input-kitty:deep(.black-cat-container .kitty-svg) {
  width: 100%;
  height: 100%;
  overflow: visible;
  filter: drop-shadow(0 2px 4px rgb(15 23 42 / 0.12));
}

.one-sentence-suggestion-rotator {
  position: absolute;
  left: 3.15rem;
  bottom: calc(100% + 10px);
  z-index: 4;
  display: flex;
  align-items: center;
  max-width: calc(100% - 3.5rem);
  height: 1.75rem;
  overflow: hidden;
  pointer-events: auto;
}

.one-sentence-suggestion-bubble {
  display: inline-block;
  max-width: 100%;
  padding: 4px 10px;
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  color: #57534e;
  font-size: 11px;
  line-height: 1.35;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  cursor: pointer;
  box-shadow: 0 1px 2px rgb(15 23 42 / 0.06);
  transition:
    background 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.one-sentence-suggestion-bubble:hover:not(:disabled) {
  background: #f5f5f4;
  border-color: #c4b5fd;
  color: #44403c;
}

.one-sentence-suggestion-bubble:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.one-sentence-suggestion-rotate-enter-active,
.one-sentence-suggestion-rotate-leave-active {
  transition:
    opacity 0.4s ease,
    transform 0.4s ease;
}

.one-sentence-suggestion-rotate-leave-active {
  position: absolute;
}

.one-sentence-suggestion-rotate-enter-from {
  opacity: 0;
  transform: translateX(28px);
}

.one-sentence-suggestion-rotate-leave-to {
  opacity: 0;
  transform: translateX(-28px);
}

.one-sentence-chat-row {
  width: 100%;
}

.one-sentence-chat-row--user {
  display: flex;
  justify-content: flex-end;
}

.one-sentence-chat-row--kitty {
  display: flex;
  justify-content: flex-start;
}

.one-sentence-chat-message {
  max-width: 100%;
}

.one-sentence-chat-row--user .one-sentence-chat-message {
  max-width: 88%;
}

.one-sentence-chat-row--kitty .one-sentence-chat-message {
  max-width: 92%;
}

.one-sentence-user-avatar {
  --el-avatar-bg-color: #fafafa;
  border: 2px solid #303133;
  font-size: 14px;
}

.one-sentence-chat-bubble {
  min-width: 0;
  padding: 8px 11px;
  border-radius: 14px;
  font-size: 12px;
  line-height: 1.55;
  word-break: break-word;
}

.one-sentence-chat-text {
  margin: 0;
  white-space: pre-wrap;
}

.one-sentence-chat-status {
  margin: 4px 0 0;
  font-size: 10px;
  line-height: 1.3;
  color: #64748b;
}

.one-sentence-chat-status--failed {
  color: #b45309;
}

.one-sentence-chat-bubble--queued {
  opacity: 0.92;
}

.one-sentence-chat-bubble--failed {
  box-shadow: inset 0 0 0 1px rgba(180, 83, 9, 0.25);
}

.one-sentence-choices {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
}

.one-sentence-choice {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  width: 100%;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: 10px;
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    background 0.15s ease,
    transform 0.15s ease;
}

.one-sentence-choice:hover:not(:disabled) {
  transform: translateY(-1px);
}

.one-sentence-choice:disabled {
  opacity: 0.55;
  cursor: not-allowed;
  transform: none;
}

.one-sentence-choice-index {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  min-width: 1.25rem;
  height: 1.25rem;
  padding: 0 4px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 650;
  line-height: 1;
}

.one-sentence-choice-label {
  min-width: 0;
  font-size: 12px;
  line-height: 1.45;
  white-space: pre-wrap;
  word-break: break-word;
}

/* Option 1 — teal */
.one-sentence-choice--1 {
  background: rgb(240 253 250);
  border-color: rgb(153 246 228);
  color: rgb(19 78 74);
}

.one-sentence-choice--1 .one-sentence-choice-index {
  background: rgb(45 212 191);
  color: rgb(19 78 74);
}

.one-sentence-choice--1:hover:not(:disabled) {
  background: rgb(204 251 241);
  border-color: rgb(94 234 212);
}

/* Option 2 — amber */
.one-sentence-choice--2 {
  background: rgb(255 251 235);
  border-color: rgb(253 230 138);
  color: rgb(120 53 15);
}

.one-sentence-choice--2 .one-sentence-choice-index {
  background: rgb(251 191 36);
  color: rgb(120 53 15);
}

.one-sentence-choice--2:hover:not(:disabled) {
  background: rgb(254 243 199);
  border-color: rgb(252 211 77);
}

/* Option 3 — rose */
.one-sentence-choice--3 {
  background: rgb(255 241 242);
  border-color: rgb(254 205 211);
  color: rgb(136 19 55);
}

.one-sentence-choice--3 .one-sentence-choice-index {
  background: rgb(251 113 133);
  color: rgb(136 19 55);
}

.one-sentence-choice--3:hover:not(:disabled) {
  background: rgb(255 228 230);
  border-color: rgb(253 164 175);
}

.one-sentence-chat-bubble--user {
  border-bottom-right-radius: 4px;
  background: #606266;
  color: white;
}

.one-sentence-chat-bubble--kitty {
  border-bottom-left-radius: 4px;
  border: 1px solid rgb(241 245 249);
  background: rgb(248 250 252);
  color: rgb(51 65 85);
}

.one-sentence-chat-bubble--streaming::after {
  content: '…';
  display: inline-block;
  margin-left: 2px;
  animation: one-sentence-stream-pulse 1s ease-in-out infinite;
}

.one-sentence-chat-bubble--thinking {
  color: rgb(100 116 139);
  font-style: italic;
}

.one-sentence-chat-bubble--thinking .one-sentence-chat-text::after {
  content: '…';
  display: inline-block;
  margin-left: 2px;
  animation: one-sentence-stream-pulse 1s ease-in-out infinite;
}

.one-sentence-input-container {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 11px 12px;
  background: #fff;
  border: 2px solid #e5e7eb;
  border-radius: 16px;
  overflow: visible;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease;
}

.one-sentence-input-container:focus-within {
  border-color: rgb(124 58 237);
  box-shadow: 0 0 0 3px rgb(124 58 237 / 0.12);
}

.one-sentence-input-container--disabled {
  opacity: 0.65;
}

.one-sentence-input-field {
  width: 100%;
  min-width: 0;
  min-height: 2.625rem;
  max-height: 5.5rem;
  padding: 2px 0;
  border: none;
  background: transparent;
  resize: none;
  font-size: 14px;
  line-height: 1.5;
  color: rgb(30 41 59);
  outline: none;
  text-align: left;
}

.one-sentence-input-field::placeholder {
  color: #9ca3af;
}

.one-sentence-input-field:disabled {
  cursor: not-allowed;
}

.one-sentence-input-actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.one-sentence-photo-input {
  display: none;
}

.one-sentence-input-icon {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border: none;
  border-radius: 10px;
  background: transparent;
  color: #64748b;
  cursor: pointer;
  transition:
    color 0.15s ease,
    background 0.15s ease;
}

.one-sentence-input-icon:hover:not(:disabled) {
  color: #334155;
  background: #f1f5f9;
}

.one-sentence-input-icon--recording {
  color: #dc2626;
  background: #fef2f2;
}

.one-sentence-input-icon:disabled {
  color: #cbd5e1;
  cursor: not-allowed;
}

.one-sentence-input-send {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border: 1px solid var(--swiss-ink, #1c1917);
  border-radius: 10px;
  background: var(--swiss-ink, #1c1917);
  color: #fafaf9;
  cursor: pointer;
  transition:
    opacity 0.15s ease,
    background 0.15s ease,
    border-color 0.15s ease;
}

.one-sentence-input-send:hover:not(:disabled) {
  background: #292524;
  border-color: #292524;
}

.one-sentence-input-send:disabled {
  border-color: var(--swiss-border, #e7e5e4);
  background: var(--swiss-inset, #fafaf9);
  color: var(--swiss-subtle, #a8a29e);
  cursor: not-allowed;
}

@keyframes one-sentence-stream-pulse {
  0%,
  100% {
    opacity: 0.35;
  }
  50% {
    opacity: 1;
  }
}
</style>

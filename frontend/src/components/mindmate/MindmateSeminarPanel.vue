<script setup lang="ts">
/**
 * MindmateSeminarPanel — shared AI chatroom entry (invite code + library start).
 * Landing / welcome: join by invite code, or start one from the library.
 * In an open conversation: launch only.
 */
import { onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ElButton, ElDialog, ElPopover } from 'element-plus'

import { ArrowLeft, Loader2 } from '@lucide/vue'
import UserGroup from 'kubai-icons-vue/line/icons/user-group'

import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import MindmateSeminarBriefForm from '@/components/mindmate/MindmateSeminarBriefForm.vue'
import MindmateSeminarStartPicker from '@/components/mindmate/MindmateSeminarStartPicker.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import type { MindmateSeminarMessage } from '@/composables/mindmate/useMindmateSeminar'
import { authFetch } from '@/utils/api'
import type { SeminarBrief } from '@/utils/mindmateSeminarBrief'
import { seminarTitleFromTopic } from '@/utils/mindmateSeminarHome'
import { notifyMindmateSeminarLibraryChanged } from '@/utils/mindmateSeminarLibrarySave'
import {
  formatMindmateSeminarCode,
  trackLocalMindmateSeminarSession,
} from '@/utils/mindmateSeminarSessions'

const props = withDefaults(
  defineProps<{
    inConversation?: boolean
    conversationTitle?: string
    embedInPanel?: boolean
    getSeedMessages?: () => MindmateSeminarMessage[]
  }>(),
  {
    inConversation: false,
    conversationTitle: '',
    embedInPanel: false,
    getSeedMessages: undefined,
  }
)

const emit = defineEmits<{
  (
    e: 'sessionStarted',
    payload: {
      code: string
      visibility?: 'organization' | 'network'
      ownerUserId?: number
      seedThread?: boolean
      title?: string
      seedMessages?: Array<{ role: string; content: string }>
    }
  ): void
  (e: 'launchBrief', brief: SeminarBrief): void
}>()

const CODE_SAFE_RE = /[^2-9A-HJ-KM-NP-Z]/g

const { t } = useLanguage()
const notify = useNotifications()
const router = useRouter()
const collabPopoverVisible = ref(false)
const briefDialogOpen = ref(false)
const collabPanelMode = ref<'network' | 'start'>('network')
const joinCode = ref(['', '', '', '', '', ''])
const isJoining = ref(false)
const codeInputRefs = ref<(HTMLInputElement | null)[]>([])
let autoJoinTimeout: ReturnType<typeof setTimeout> | null = null

function sanitizeChar(raw: string): string {
  return raw.toUpperCase().replace(CODE_SAFE_RE, '')
}

function handleCharInput(index: number, event: Event) {
  const target = event.target as HTMLInputElement
  const cleaned = sanitizeChar(target.value)
  if (cleaned.length > 0) {
    joinCode.value[index] = cleaned[cleaned.length - 1]
    if (index < 5 && codeInputRefs.value[index + 1]) {
      codeInputRefs.value[index + 1]?.focus()
    }
  } else {
    joinCode.value[index] = ''
  }
  target.value = joinCode.value[index]
}

function handleKeyDown(index: number, event: KeyboardEvent) {
  if (event.key === 'Backspace' && !joinCode.value[index] && index > 0) {
    codeInputRefs.value[index - 1]?.focus()
  }
}

function handlePaste(event: ClipboardEvent) {
  event.preventDefault()
  const pasted = event.clipboardData?.getData('text') || ''
  const chars = sanitizeChar(pasted).slice(0, 6)
  chars.split('').forEach((ch, index) => {
    if (index < 6) joinCode.value[index] = ch
  })
  const nextEmptyIndex = chars.length < 6 ? chars.length : 5
  codeInputRefs.value[nextEmptyIndex]?.focus()
}

function getFormattedCode(): string {
  const code = joinCode.value.join('')
  return code.length === 6 ? `${code.slice(0, 3)}-${code.slice(3, 6)}` : code
}

function navigateToRoom(
  code: string,
  sessionMeta?: Record<string, unknown>,
  options?: {
    seedThread?: boolean
    title?: string
    seedMessages?: Array<{ role: string; content: string }>
  }
) {
  collabPopoverVisible.value = false
  const formatted = formatMindmateSeminarCode(code)
  if (props.embedInPanel) {
    if (sessionMeta) {
      trackLocalMindmateSeminarSession({
        session_id: String(sessionMeta.session_id || ''),
        code: String(sessionMeta.code || formatted),
        title: String(sessionMeta.title || props.conversationTitle || t('mindmate.collabPill')),
        owner_user_id: Number(sessionMeta.owner_user_id || 0),
        visibility: String(sessionMeta.visibility || 'organization'),
      })
    }
    emit('sessionStarted', {
      code: formatted,
      visibility: (sessionMeta?.visibility as 'organization' | 'network') || 'organization',
      ownerUserId: Number(sessionMeta?.owner_user_id || 0) || undefined,
      seedThread: Boolean(options?.seedThread),
      title: options?.title,
      seedMessages: options?.seedMessages,
    })
    return
  }
  void router.push({ path: '/mindmate/seminar', query: { code: formatted } })
}

async function joinByCode() {
  const code = getFormattedCode()
  if (code.length !== 7) {
    notify.warningKey('mindgraphLanding.codeIncomplete')
    return
  }
  if (!/^[2-9A-HJ-KM-NP-Z]{3}-[2-9A-HJ-KM-NP-Z]{3}$/i.test(code)) {
    notify.warningKey('mindgraphLanding.codeFormatInvalid')
    return
  }
  isJoining.value = true
  try {
    navigateToRoom(code)
  } finally {
    isJoining.value = false
  }
}

async function startSeminar(
  visibility: 'organization' | 'network',
  source?: {
    title?: string
    seedMessages?: Array<{ role: string; content: string }>
  }
): Promise<{ code: string; sessionId: string } | null> {
  const fromLibrary = source != null
  if (!fromLibrary && !props.inConversation) {
    return null
  }
  isJoining.value = true
  try {
    const seedMessages = fromLibrary
      ? (source.seedMessages ?? [])
      : (props.getSeedMessages?.() ?? []).map((message) => ({
          role: message.role,
          content: message.content,
        }))
    const title = fromLibrary ? source.title : props.conversationTitle || undefined
    const response = await authFetch('/api/mindmate/seminar/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        visibility,
        title: title || undefined,
        seed_messages: seedMessages,
      }),
    })
    if (response.ok) {
      const data = (await response.json()) as Record<string, unknown>
      applyThinkingCoinMutation(extractThinkingCoinsFooter(data))
      notify.successKey('mindmate.collabStarted')
      notifyMindmateSeminarLibraryChanged()
      const code = String(data.code || '')
      const sessionId = String(data.session_id || '')
      navigateToRoom(code, data, {
        seedThread: !fromLibrary,
        title: fromLibrary ? title : undefined,
        seedMessages: fromLibrary ? seedMessages : undefined,
      })
      if (!code) {
        return null
      }
      return { code, sessionId }
    } else {
      const err = await response.json().catch(() => ({}))
      const detail = (err as { detail?: string }).detail
      if (detail) {
        notify.error(detail)
      } else {
        notify.errorKey('mindmate.collabStartFailed')
      }
    }
  } catch {
    notify.errorKey('mindmate.collabStartFailed')
  } finally {
    isJoining.value = false
  }
  return null
}

async function startFromTopic(
  topic: string,
  visibility: 'organization' | 'network' = 'organization'
): Promise<{ code: string; sessionId: string } | null> {
  const text = topic.trim()
  if (!text) {
    return null
  }
  return startSeminar(visibility, {
    title: seminarTitleFromTopic(text),
    seedMessages: [{ role: 'user', content: text }],
  })
}

async function startSharedThread(source: {
  visibility: 'organization' | 'network'
  title: string
  seedMessages: Array<{ role: string; content: string }>
}): Promise<{ code: string; sessionId: string } | null> {
  return startSeminar(source.visibility, {
    title: source.title,
    seedMessages: source.seedMessages,
  })
}

function openJoinPanel(): void {
  collabPanelMode.value = 'network'
  collabPopoverVisible.value = true
}

function openStartPanel(): void {
  collabPanelMode.value = 'start'
  collabPopoverVisible.value = true
}

function onStartFromLibrary(payload: {
  visibility: 'organization' | 'network'
  title: string
  seedMessages: Array<{ role: string; content: string }>
}) {
  void startSeminar(payload.visibility, payload)
}

function onLaunchBrief(brief: SeminarBrief): void {
  briefDialogOpen.value = false
  emit('launchBrief', brief)
}

function closeCollabPopover() {
  collabPopoverVisible.value = false
}

function prefillAndAutoJoin(rawCode: string) {
  const chars = sanitizeChar(rawCode).slice(0, 6)
  if (props.inConversation && props.embedInPanel && chars.length === 6) {
    emit('sessionStarted', { code: formatMindmateSeminarCode(chars) })
    return
  }
  chars.split('').forEach((ch, index) => {
    if (index < 6) joinCode.value[index] = ch
  })
  collabPanelMode.value = 'network'
  collabPopoverVisible.value = true
  autoJoinTimeout = setTimeout(() => {
    autoJoinTimeout = null
    void joinByCode()
  }, 500)
}

onUnmounted(() => {
  if (autoJoinTimeout !== null) {
    clearTimeout(autoJoinTimeout)
    autoJoinTimeout = null
  }
})

defineExpose({
  prefillAndAutoJoin,
  startFromTopic,
  startSharedThread,
  openJoinPanel,
  openStartPanel,
})
</script>

<template>
  <template v-if="inConversation">
    <I18nTooltip
      k="mindmate.collabLaunchTooltip"
      placement="bottom"
    >
      <button
        type="button"
        class="join-workshop-btn join-workshop-btn--icon"
        :aria-label="t('mindmate.collabLaunchTooltip')"
        @click="briefDialogOpen = true"
      >
        <UserGroup
          class="join-workshop-btn__icon"
          :size="20"
          trigger="parent"
        />
      </button>
    </I18nTooltip>
    <ElDialog
      v-model="briefDialogOpen"
      append-to-body
      :title="t('mindmate.collabLaunchTooltip')"
      width="min(760px, 94vw)"
      class="mm-launch-brief mm-seminar-swiss"
      :close-on-click-modal="false"
    >
      <p class="mm-launch-brief__hint"><I18nText k="mindmate.collabLaunchHistoryHint" /></p>
      <MindmateSeminarBriefForm
        v-if="briefDialogOpen"
        @start="onLaunchBrief"
      />
    </ElDialog>
  </template>
  <ElPopover
    v-else
    v-model:visible="collabPopoverVisible"
    :trigger="'manual' as 'click'"
    placement="bottom-end"
    width="min(360px, calc(100vw - 48px))"
    popper-class="collab-panel-popper"
    :hide-after="0"
    @click-outside="closeCollabPopover"
  >
    <template #reference>
      <div
        class="collab-trigger-wrap collab-trigger-wrap--hidden inline-flex"
        aria-hidden="true"
      >
        <span class="collab-trigger-anchor" />
      </div>
    </template>

    <MindmateSeminarStartPicker
      v-if="collabPanelMode === 'start'"
      :starting="isJoining"
      @back="closeCollabPopover"
      @start="onStartFromLibrary"
    />

    <div
      v-else
      class="sw-panel sw-panel--join-code"
    >
      <div class="sw-panel__header">
        <button
          type="button"
          class="sw-panel__back"
          @click="closeCollabPopover"
        >
          <ArrowLeft
            class="sw-panel__back-icon"
            aria-hidden="true"
          />
          <I18nText k="mindmate.collabSharedPanelTitle" />
        </button>
      </div>

      <p class="sw-panel__hint">
        <I18nText k="mindmate.collabSharedCodeHint" />
      </p>

      <div class="code-input-container">
        <div class="code-input-boxes">
          <input
            v-for="(_, index) in joinCode.slice(0, 3)"
            :id="`mindmate-seminar-code-${index}`"
            :key="index"
            :ref="
              (el) => {
                codeInputRefs[index] = el as HTMLInputElement | null
              }
            "
            v-model="joinCode[index]"
            type="text"
            :name="`mindmate-seminar-code-${index}`"
            :aria-label="`${index + 1} / 6`"
            inputmode="text"
            autocomplete="off"
            maxlength="1"
            class="code-input-box"
            @input="handleCharInput(index, $event)"
            @keydown="handleKeyDown(index, $event)"
            @paste="handlePaste"
          />
          <span class="code-dash">-</span>
          <input
            v-for="(_, index) in joinCode.slice(3, 6)"
            :id="`mindmate-seminar-code-${index + 3}`"
            :key="index + 3"
            :ref="
              (el) => {
                codeInputRefs[index + 3] = el as HTMLInputElement | null
              }
            "
            v-model="joinCode[index + 3]"
            type="text"
            :name="`mindmate-seminar-code-${index + 3}`"
            :aria-label="`${index + 4} / 6`"
            inputmode="text"
            autocomplete="off"
            maxlength="1"
            class="code-input-box"
            @input="handleCharInput(index + 3, $event)"
            @keydown="handleKeyDown(index + 3, $event)"
            @paste="handlePaste"
          />
        </div>
      </div>

      <button
        type="button"
        class="sw-join-btn"
        :disabled="isJoining"
        @click="joinByCode"
      >
        <Loader2
          v-if="isJoining"
          class="sw-join-btn__spinner"
          aria-hidden="true"
        />
        <I18nText
          k="mindgraphLanding.join"
          dense
        />
      </button>
    </div>
  </ElPopover>
</template>

<style scoped>
.join-workshop-btn.join-workshop-btn--icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: #6d5efc;
  cursor: pointer;
  overflow: visible;
}

.join-workshop-btn.join-workshop-btn--icon:hover {
  color: #5b4eeb;
  background: #f5f3ff;
}

.join-workshop-btn__icon {
  display: block;
  overflow: visible;
  color: inherit;
}

.dark .join-workshop-btn.join-workshop-btn--icon {
  color: #c4b5fd;
}

.dark .join-workshop-btn.join-workshop-btn--icon:hover {
  color: #ede9fe;
  background: #4c1d95;
}

.collab-trigger-wrap--hidden {
  width: 0;
  height: 0;
  overflow: hidden;
  opacity: 0;
  pointer-events: none;
}

.collab-trigger-anchor {
  display: inline-block;
  width: 1px;
  height: 1px;
}

.collab-trigger-wrap {
  vertical-align: middle;
}

.sw-panel {
  padding: 4px 0 2px;
}

.sw-panel__header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-bottom: 12px;
  margin-bottom: 12px;
  border-bottom: 1px solid #e7e5e4;
}

.sw-panel__back {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 0;
  border: none;
  background: none;
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
  color: #57534e;
  line-height: 1.25;
  transition: color 0.15s;
}

.sw-panel__back:hover {
  color: #1c1917;
}

.sw-panel__back-icon {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
}

@keyframes mmc-collab-spin {
  to {
    transform: rotate(360deg);
  }
}

.sw-panel__hint {
  font-size: 12px;
  color: #78716c;
  margin: 0 0 12px;
  line-height: 1.5;
}

.sw-panel--join-code {
  container-type: inline-size;
  container-name: collab-join-panel;
}

.sw-join-btn {
  width: 100%;
  margin-top: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: auto;
  min-height: 36px;
  padding: 7px 16px;
  background: #ede9fe;
  color: #5b21b6;
  font-size: 13px;
  font-weight: 500;
  border: 1px solid #c4b5fd;
  border-radius: 9999px;
  cursor: pointer;
  transition:
    background 0.15s,
    color 0.15s,
    border-color 0.15s;
}

.sw-join-btn:hover:not(:disabled) {
  background: #ddd6fe;
  color: #4c1d95;
  border-color: #a78bfa;
}

.sw-join-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.sw-join-btn__spinner {
  width: 14px;
  height: 14px;
  animation: mmc-collab-spin 0.8s linear infinite;
  flex-shrink: 0;
}

.code-input-container {
  width: 100%;
  min-width: 0;
  margin-block: 16px;
}

.code-input-boxes {
  display: grid;
  width: 100%;
  min-width: 0;
  align-items: center;
  justify-items: stretch;
  grid-template-columns: repeat(3, minmax(0, 1fr)) auto repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.code-input-box {
  min-width: 0;
  width: 100%;
  aspect-ratio: 1;
  height: auto;
  padding: 0;
  box-sizing: border-box;
  text-align: center;
  font-weight: 600;
  line-height: 1;
  font-size: clamp(13px, 4vmin, 18px);
  border: 2px solid #d1d5db;
  border-radius: 8px;
  background: #fff;
  color: #1f2937;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    background 0.2s ease;
  outline: none;
}

.code-input-box:focus {
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1);
  background: #f9fafb;
}

.code-dash {
  display: flex;
  align-self: stretch;
  align-items: center;
  justify-content: center;
  margin: 0;
  justify-self: center;
  line-height: 1;
  font-size: clamp(12px, 3.5vmin, 17px);
  font-weight: 600;
  color: #6b7280;
  user-select: none;
}

@supports (container-type: inline-size) {
  .sw-panel--join-code .code-input-container {
    margin-block: clamp(12px, 4cqi, 22px);
  }

  .sw-panel--join-code .code-input-boxes {
    gap: clamp(4px, 2cqi, 10px);
  }

  .sw-panel--join-code .code-input-box {
    font-size: clamp(13px, 7cqi, 24px);
    border-radius: clamp(6px, 2.25cqi, 10px);
  }

  .sw-panel--join-code .code-input-box:focus {
    box-shadow: 0 0 0 clamp(2px, 1cqi, 4px) rgba(59, 130, 246, 0.14);
  }

  .sw-panel--join-code .code-dash {
    font-size: clamp(12px, 6cqi, 20px);
  }
}
</style>

<style>
.collab-panel-popper.el-popper {
  padding: 12px !important;
  box-sizing: border-box;
  max-width: calc(100vw - 24px);
}

.mm-launch-brief.el-dialog {
  border-radius: 12px;
}

.mm-launch-brief .el-dialog__body {
  max-height: min(72vh, 760px);
  overflow: auto;
  padding-top: 8px;
}

.mm-launch-brief__hint {
  margin: 0 0 12px;
  padding: 8px 12px;
  border-radius: 8px;
  background: #e7edfb;
  color: #5c6eb5;
  font-size: 13px;
  line-height: 1.45;
}
</style>

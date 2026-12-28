<script setup lang="ts">
/**
 * OnlineCollabModal — canvas online collaboration (org vs network visibility).
 * Not the separate Workshop Chat module.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import { ElPopover, ElRadioButton, ElRadioGroup, ElTag } from 'element-plus'

import { Copy, Loader2, Settings, Users } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useDiagramSpecForPersist, useLanguage, useNotifications } from '@/composables'
import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { useUIStore } from '@/stores/ui'
import { authFetch } from '@/utils/api'
import { resolveDiagramTitleForSave } from '@/utils/diagramTitleForSave'

function generateQRCodeUrl(text: string): string {
  const encodedText = encodeURIComponent(text)
  return `/api/qrcode?data=${encodedText}&size=150`
}

interface Props {
  visible: boolean
  diagramId: string | null
  /**
   * Authoritative session diagram ID provided by the WebSocket layer.
   * When set, stop/status calls use this ID instead of `diagramId` or
   * `resolvedDiagramId` so the correct session is addressed even if the
   * host has navigated to a different diagram mid-session.
   */
  sessionDiagramId?: string | null
  /** organization = 校内, network = 共同 (VooV-style code share) */
  mode: 'organization' | 'network'
}

interface Emits {
  (e: 'update:visible', value: boolean): void
  (
    e: 'collabSession',
    payload: { code: string | null; visibility: 'organization' | 'network' | null }
  ): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const { t, promptLanguage } = useLanguage()
const notify = useNotifications()
const diagramStore = useDiagramStore()
const savedDiagramsStore = useSavedDiagramsStore()
const uiStore = useUIStore()
const authStore = useAuthStore()

const workshopCode = ref<string | null>(null)
/** Matches server ``diagram.workshop_visibility``; drives canvas banner UX. */
const sessionVisibility = ref<'organization' | 'network' | null>(null)
const resolvedDiagramId = ref<string | null>(null)
const isActive = ref(false)
const participantCount = ref(0)
const isLoading = ref(false)
/** Session window preset for next start (校内: 1h|today|2d; 校外: today|2d) */
const sessionDurationPreset = ref<'1h' | 'today' | '2d'>('today')
const remainingSeconds = ref<number | null>(null)
let countdownTimer: ReturnType<typeof setInterval> | null = null

const isNetworkMode = computed(() => props.mode === 'network')

const durationOptions = computed(() => {
  if (isNetworkMode.value) {
    return [
      { value: 'today' as const, labelKey: 'collab.durationToday' },
      { value: '2d' as const, labelKey: 'collab.duration2d' },
    ]
  }
  return [
    { value: '1h' as const, labelKey: 'collab.duration1h' },
    { value: 'today' as const, labelKey: 'collab.durationToday' },
    { value: '2d' as const, labelKey: 'collab.duration2d' },
  ]
})

watch(isNetworkMode, (net) => {
  if (net && sessionDurationPreset.value === '1h') {
    sessionDurationPreset.value = 'today'
  }
})

function formatRemaining(): string {
  const sec = remainingSeconds.value
  if (sec === null || sec < 0) return ''
  const h = Math.floor(sec / 3600)
  const m = Math.floor((sec % 3600) / 60)
  const s = sec % 60
  if (h > 0) {
    return t('collab.countdown.hoursMinutes', { h, m })
  }
  return t('collab.countdown.minutesSeconds', { m, s })
}

function startCountdown() {
  stopCountdown()
  countdownTimer = setInterval(() => {
    if (remainingSeconds.value !== null && remainingSeconds.value > 0) {
      remainingSeconds.value--
    }
  }, 1000)
}

function stopCountdown() {
  if (countdownTimer) {
    clearInterval(countdownTimer)
    countdownTimer = null
  }
}

onUnmounted(() => {
  stopCountdown()
})

const qrCodeUrl = computed(() => {
  if (!workshopCode.value || !isNetworkMode.value) return null
  const joinUrl = `${window.location.origin}/mindgraph?join_workshop=${workshopCode.value}`
  return generateQRCodeUrl(joinUrl)
})

const joinLinkDisplay = computed(() => {
  if (!workshopCode.value || !isNetworkMode.value) return ''
  return `${window.location.origin}/mindgraph?join_workshop=${encodeURIComponent(workshopCode.value)}`
})

const showDialog = computed({
  get: () => props.visible,
  set: (value) => emit('update:visible', value),
})

function parseApiVisibility(raw: unknown): 'organization' | 'network' | null {
  if (raw === 'network') return 'network'
  if (raw === 'organization') return 'organization'
  return null
}

function emitCollabSessionFromModal() {
  if (!workshopCode.value) {
    return
  }
  const vis = sessionVisibility.value ?? (props.mode === 'network' ? 'network' : 'organization')
  emit('collabSession', { code: workshopCode.value, visibility: vis })
}

function emitClearCollabSession() {
  emit('collabSession', { code: null, visibility: null })
}

const getDiagramSpecForPersist = useDiagramSpecForPersist()

function getDiagramTitle(): string {
  return resolveDiagramTitleForSave(
    diagramStore.effectiveTitle,
    diagramStore.type,
    uiStore.language
  )
}

async function ensureDiagramSaved(): Promise<string | null> {
  if (props.diagramId) {
    resolvedDiagramId.value = props.diagramId
    return props.diagramId
  }
  if (savedDiagramsStore.activeDiagramId) {
    resolvedDiagramId.value = savedDiagramsStore.activeDiagramId
    return savedDiagramsStore.activeDiagramId
  }
  if (!diagramStore.type || !diagramStore.data) {
    notify.warningKey('collab.noDiagramToSave')
    return null
  }
  const spec = getDiagramSpecForPersist()
  if (!spec) {
    notify.warningKey('collab.invalidDiagramData')
    return null
  }
  isLoading.value = true
  try {
    const result = await savedDiagramsStore.manualSaveDiagram(
      getDiagramTitle(),
      diagramStore.type,
      spec,
      promptLanguage.value,
      null
    )
    if (result.success && result.diagramId) {
      savedDiagramsStore.setActiveDiagram(result.diagramId)
      resolvedDiagramId.value = result.diagramId
      notify.successKey('collab.diagramSavedStarting')
      await new Promise((resolve) => setTimeout(resolve, 100))
      return result.diagramId
    }
    if (result.needsSlotClear) {
      notify.warningKey('collab.galleryFull')
      return null
    }
    notify.error(result.error || t('collab.saveFailed'))
    return null
  } catch (error) {
    console.error('Failed to save diagram:', error)
    notify.errorKey('collab.networkErrorSave')
    return null
  } finally {
    isLoading.value = false
  }
}

watch(
  () => props.visible,
  async (visible) => {
    if (visible) {
      const diagramId = await ensureDiagramSaved()
      if (diagramId) {
        await checkWorkshopStatusWithId(diagramId)
        if (!workshopCode.value) {
          await startWorkshopWithId(diagramId)
        }
        if (workshopCode.value) {
          emitCollabSessionFromModal()
        }
      }
    } else {
      workshopCode.value = null
      sessionVisibility.value = null
      isActive.value = false
      participantCount.value = 0
      remainingSeconds.value = null
      stopCountdown()
    }
  }
)

watch(
  () => props.diagramId,
  (id) => {
    if (id) {
      resolvedDiagramId.value = id
    }
  },
  { immediate: true }
)

async function checkWorkshopStatusWithId(diagramId: string) {
  if (!diagramId) return
  try {
    const response = await authFetch(`/api/diagrams/${diagramId}/canvas-collab/status`)
    if (response.ok) {
      const data = await response.json()
      isActive.value = data.active || false
      workshopCode.value = data.code || null
      participantCount.value = data.participant_count || 0
      if (data.active && data.code) {
        const visParsed = parseApiVisibility(data.workshop_visibility)
        sessionVisibility.value = visParsed ?? 'organization'
      } else {
        sessionVisibility.value = null
      }
      if (typeof data.remaining_seconds === 'number') {
        remainingSeconds.value = data.remaining_seconds
        if (data.active && workshopCode.value) {
          startCountdown()
        }
      } else {
        remainingSeconds.value = null
      }
    } else if (response.status !== 404) {
      notify.warningKey('collab.networkError')
    }
  } catch {
    notify.warningKey('collab.networkError')
  }
}

async function startWorkshopWithId(diagramId: string) {
  if (!diagramId) return
  if (isLoading.value) {
    return
  }
  const visibility = props.mode === 'network' ? 'network' : 'organization'
  const duration =
    isNetworkMode.value && sessionDurationPreset.value === '1h'
      ? 'today'
      : sessionDurationPreset.value
  const rawSchoolId = authStore.user?.schoolId
  const orgId = rawSchoolId ? parseInt(rawSchoolId, 10) || null : null
  isLoading.value = true
  try {
    const body: Record<string, unknown> = { visibility, duration }
    if (orgId !== null) {
      body.org_id = orgId
    }
    const response = await authFetch(`/api/diagrams/${diagramId}/canvas-collab/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (response.ok) {
      const data = await response.json()
      applyThinkingCoinMutation(extractThinkingCoinsFooter(data as Record<string, unknown>))
      workshopCode.value = data.code
      sessionVisibility.value = visibility
      isActive.value = true
      participantCount.value = 1
      const stopped =
        typeof data.stopped_previous_sessions === 'number' ? data.stopped_previous_sessions : 0
      // Signal that this user is the host so role detection is immediate,
      // before the WebSocket `joined` message arrives.
      eventBus.emit('workshop:host-started', {})
      await checkWorkshopStatusWithId(diagramId)
      if (stopped > 0) {
        notify.infoKey('collab.previousSessionsStopped', { n: stopped })
      }
      if (isNetworkMode.value) {
        notify.successKey('collab.codeGenerated')
      } else {
        notify.successKey('collab.schoolStarted')
      }
    } else {
      const error = await response.json().catch(() => ({}))
      const errorMessage = error.detail || error.message || `HTTP ${response.status}`
      notify.errorKey('collab.startFailed', { msg: String(errorMessage) })
    }
  } catch (error) {
    console.error('Start collaboration failed:', error)
    notify.errorKey('collab.networkErrorStart')
  } finally {
    isLoading.value = false
  }
}

async function handleGenerateCode() {
  const diagramId = await ensureDiagramSaved()
  if (!diagramId) return
  // Check for an existing session first — the user may have navigated away
  // and back without explicitly stopping the session.  Starting a new one
  // without this check creates a zombie session for every re-entry.
  await checkWorkshopStatusWithId(diagramId)
  if (!workshopCode.value) {
    await startWorkshopWithId(diagramId)
  }
  if (workshopCode.value) {
    emitCollabSessionFromModal()
  }
}

/**
 * Start the collab session immediately without showing the dialog.
 * Called programmatically by CanvasCollabOverlay when the user picks a mode
 * from the ribbon or classic ZoomControls menu while no session is active.
 */
async function startNow() {
  await handleGenerateCode()
}

/** Called by the toolbar dropdown "stop" action — skips the modal entirely. */
async function stopNow() {
  await endCollaboration()
}

defineExpose({ startNow, stopNow })

async function copyCode() {
  if (!workshopCode.value) return
  try {
    await navigator.clipboard.writeText(workshopCode.value)
    notify.successKey('collab.codeCopied')
  } catch (error) {
    console.error('Copy failed:', error)
    notify.errorKey('collab.copyFailed')
  }
}

async function copyJoinLink() {
  if (!joinLinkDisplay.value) return
  try {
    await navigator.clipboard.writeText(joinLinkDisplay.value)
    notify.successKey('collab.linkCopied')
  } catch (error) {
    console.error('Copy failed:', error)
    notify.errorKey('collab.copyFailed')
  }
}

async function endCollaboration() {
  const diagramId = props.sessionDiagramId ?? props.diagramId ?? resolvedDiagramId.value
  if (!diagramId) return
  resolvedDiagramId.value = diagramId
  isLoading.value = true
  try {
    const response = await authFetch(`/api/diagrams/${diagramId}/canvas-collab/stop`, {
      method: 'POST',
    })
    if (response.ok || response.status === 404) {
      // 404: session already gone (ended, partial stop, or DB clear lagged).
      // Clear local state so the host is not left on a socket that keeps 4011.
      workshopCode.value = null
      sessionVisibility.value = null
      isActive.value = false
      participantCount.value = 0
      emitClearCollabSession()
      showDialog.value = false
      notify.successKey('collab.ended')
    } else {
      const error = await response.json().catch(() => ({}))
      const detail = typeof error.detail === 'string' ? error.detail : ''
      notify.error(detail || t('collab.endFailed'))
    }
  } catch (error) {
    console.error('Stop collaboration failed:', error)
    notify.errorKey('collab.networkError')
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <SwissGlassDialog
    v-model="showDialog"
    :ribbon="t('canvas.hero.collab.ribbon')"
    ribbon-key="canvas.hero.collab.ribbon"
    :title="t('canvas.hero.collab.title')"
    title-key="canvas.hero.collab.title"
    :line1="t('canvas.hero.collab.line1')"
    line1-key="canvas.hero.collab.line1"
    :icon="Users"
    width="min(500px, 92vw)"
    :close-on-click-modal="false"
    above-canvas-chrome
  >
    <div class="online-collab-modal">
      <div
        v-if="resolvedDiagramId"
        class="collab-section"
      >
        <h3
          v-if="!(workshopCode && !isNetworkMode)"
          class="section-title"
        >
          <I18nText :k="isNetworkMode ? 'collab.sectionNetwork' : 'collab.sectionSchool'" />
        </h3>

        <p
          v-if="isNetworkMode && workshopCode && remainingSeconds !== null && remainingSeconds >= 0"
          class="session-remaining text-sm text-gray-500 mb-3"
        >
          <I18nText k="collab.sessionRemaining" />: {{ formatRemaining() }}
        </p>

        <div v-if="workshopCode && isNetworkMode">
          <p class="description mb-4">
            <I18nText k="collab.shareDescNetwork" />
          </p>
          <div class="share-container">
            <div class="qr-code-section">
              <div class="qr-code-wrapper">
                <img
                  v-if="qrCodeUrl"
                  :src="qrCodeUrl"
                  :alt="t('workshopCanvas.joinQrAlt')"
                  class="qr-code-image"
                />
              </div>
              <p class="qr-code-hint"><I18nText k="collab.scanToJoin" /></p>
            </div>
            <div class="code-section">
              <div class="code-display">
                <ElTag
                  type="success"
                  size="large"
                  class="workshop-code-tag"
                >
                  {{ workshopCode }}
                </ElTag>
                <button
                  type="button"
                  class="mind-map-side-rail-btn mind-map-side-rail-btn--ghost"
                  @click="copyCode"
                >
                  <Copy class="w-4 h-4" />
                  <I18nText k="collab.copy" />
                </button>
              </div>
              <p class="code-hint text-xs break-all px-2">{{ joinLinkDisplay }}</p>
              <button
                type="button"
                class="mind-map-side-rail-btn mind-map-side-rail-btn--ghost mt-1"
                @click="copyJoinLink"
              >
                <I18nText k="collab.copyLink" />
              </button>
            </div>
          </div>
          <div
            v-if="participantCount > 0"
            class="participants-info mt-4"
          >
            <Users class="w-4 h-4" />
            <span>
              <I18nText
                k="collab.participants"
                :params="{ n: participantCount }"
              />
            </span>
          </div>
          <div class="mt-4 flex justify-end">
            <button
              type="button"
              class="mind-map-side-rail-btn mind-map-side-rail-btn--danger"
              :disabled="isLoading"
              @click="endCollaboration"
            >
              <Loader2
                v-if="isLoading"
                class="w-4 h-4 animate-spin"
              />
              <I18nText k="collab.end" />
            </button>
          </div>
        </div>

        <div v-else-if="workshopCode && !isNetworkMode">
          <div
            v-if="participantCount > 0"
            class="participants-info"
          >
            <Users class="w-4 h-4" />
            <span>
              <I18nText
                k="collab.participants"
                :params="{ n: participantCount }"
              />
            </span>
          </div>
          <div class="mt-4 flex justify-end">
            <button
              type="button"
              class="mind-map-side-rail-btn mind-map-side-rail-btn--danger"
              :disabled="isLoading"
              @click="endCollaboration"
            >
              <Loader2
                v-if="isLoading"
                class="w-4 h-4 animate-spin"
              />
              <I18nText k="collab.end" />
            </button>
          </div>
        </div>

        <div
          v-else
          class="inactive-workshop"
        >
          <div class="duration-row mb-3 flex items-center gap-2">
            <span class="text-sm text-gray-600"><I18nText k="collab.sessionDuration" /></span>
            <ElPopover
              placement="bottom"
              :width="280"
              trigger="click"
              :teleported="false"
            >
              <template #reference>
                <button
                  type="button"
                  class="mind-map-side-rail-btn mind-map-side-rail-btn--ghost"
                  :aria-label="t('collab.durationAria')"
                >
                  <Settings class="w-4 h-4" />
                </button>
              </template>
              <div class="p-2">
                <ElRadioGroup
                  v-model="sessionDurationPreset"
                  size="small"
                  class="flex flex-col gap-2"
                >
                  <ElRadioButton
                    v-for="opt in durationOptions"
                    :key="opt.value"
                    :label="opt.value"
                  >
                    <I18nText :k="opt.labelKey" />
                  </ElRadioButton>
                </ElRadioGroup>
              </div>
            </ElPopover>
          </div>
          <p class="description">
            <I18nText
              v-if="isNetworkMode"
              k="collab.hintNetworkInactive"
            /><I18nText
              v-else
              k="collab.hintSchoolInactive"
            />
          </p>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--primary"
            :disabled="isLoading"
            @click="handleGenerateCode"
          >
            <Loader2
              v-if="isLoading"
              class="w-4 h-4 animate-spin"
            />
            <I18nText k="collab.start" />
          </button>
        </div>
      </div>
    </div>
  </SwissGlassDialog>
</template>

<style scoped>
.online-collab-modal {
  padding: 4px 0;
}

.collab-section {
  margin-bottom: 24px;
}

.section-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 16px;
  color: var(--el-text-color-primary);
}

.description {
  font-size: 14px;
  color: var(--el-text-color-regular);
  margin-bottom: 24px;
  line-height: 1.6;
  text-align: center;
}

.participants-info {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--el-text-color-regular);
  font-size: 14px;
}

.inactive-workshop {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.share-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 24px;
  padding: 20px 0;
}

.qr-code-section {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.qr-code-wrapper {
  padding: 16px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}

.qr-code-image {
  width: 150px;
  height: 150px;
  display: block;
}

.qr-code-hint {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  text-align: center;
  margin: 0;
}

.code-section {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.code-display {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  width: 100%;
}

.workshop-code-tag {
  font-size: 24px;
  font-weight: 600;
  letter-spacing: 4px;
  padding: 12px 24px;
  font-family: ui-monospace, monospace;
  background: #f0f9ff;
  border-color: #93c5fd;
  color: #1e40af;
}

.code-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  text-align: center;
  margin: 0;
}
</style>

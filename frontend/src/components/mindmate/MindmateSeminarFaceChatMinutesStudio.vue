<script setup lang="ts">
/**
 * After recording: left transcript playback, right minutes generation.
 */
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, toRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  ArrowLeft,
  Check,
  ChevronDown,
  Copy,
  Download,
  LayoutTemplate,
  Pause,
  Play,
  Share2,
  Volume2,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import MindmateSeminarFaceChatMindmapChrome from '@/components/mindmate/MindmateSeminarFaceChatMindmapChrome.vue'
import MindmateSeminarFaceChatMinutesBody from '@/components/mindmate/MindmateSeminarFaceChatMinutesBody.vue'
import MindmateSeminarFaceChatStudioSpeakers from '@/components/mindmate/MindmateSeminarFaceChatStudioSpeakers.vue'
import ShowcaseInlineDiagramPreview from '@/components/showcase/ShowcaseInlineDiagramPreview.vue'
import {
  confirmCanvasLibraryDiagramOpen,
  decideCanvasLibraryDiagramOpen,
} from '@/composables/canvasPage/canvasLibraryDiagramOpen'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { upsertSeminarServerArtifact } from '@/composables/mindmate/mindmateSeminarChrome'
import { useFaceChatMindmapSummary } from '@/composables/mindmate/useFaceChatMindmapSummary'
import { useFaceChatReviewDrafts } from '@/composables/mindmate/useFaceChatReviewDrafts'
import type { LocaleCode } from '@/i18n/locales'
import { intlLocaleForUiCode } from '@/i18n/locales'
import { useAuthStore, useSavedDiagramsStore } from '@/stores'
import { formatInBeijing } from '@/utils/beijingClock'
import { canvasEditorPathForRoute } from '@/utils/canvasBackNavigation'
import { restoreFaceChatTurnClock } from '@/utils/faceChatTurnClock'
import {
  type SeminarSummaryCardModel,
  parseSeminarSummaryCard,
  seminarSummaryPlainText,
} from '@/utils/mindmateSeminarCards'
import { renameSeminarBackgroundFile } from '@/utils/mindmateSeminarFolder'
import { faceChatRecordFilename } from '@/utils/seminarFaceChatDocument'
import {
  type FaceChatStudioTab,
  faceChatActiveTurnIndex,
  faceChatGeneratePercent,
  faceChatGenerateSteps,
  faceChatMinutesMarkdown,
  faceChatMinutesPlainText,
  faceChatStudioSpeakers,
  faceChatStudioTurns,
} from '@/utils/seminarFaceChatMinutesView'
import {
  FACE_CHAT_PICKER_TEMPLATE_IDS,
  type FaceChatTemplateId,
  faceChatTemplateLabelKey,
  faceChatTimeline,
  formatFaceChatLiveStamp,
  repairFaceChatTimelineStamps,
} from '@/utils/seminarFaceChatReview'
import {
  readFaceChatStudioSpeakerNames,
  readFaceChatStudioTitle,
  writeFaceChatStudioSpeakerNames,
  writeFaceChatStudioTitle,
} from '@/utils/seminarFaceChatStudioCache'
import { fetchDiagramSpecPngBlob } from '@/utils/showcaseDiagramThumbnail'
import { type VoiceNotesTurn, speakerDisplayName } from '@/utils/voiceNotesTranscript'

import './MindmateSeminarFaceChatMinutesStudio.css'

const props = withDefaults(
  defineProps<{
    turns: VoiceNotesTurn[]
    sessionId: string
    fileId?: string
    topic: string
    startedAt: string
    elapsedMs: number
    generating: boolean
    draft: SeminarSummaryCardModel | null
    playbackWav: Blob | null
    labelForSpeakerId: (speakerId: number) => string
    canShare?: boolean
    canRename?: boolean
  }>(),
  { canShare: true, canRename: true, fileId: '' }
)

const emit = defineEmits<{
  back: []
  generate: []
  cancel: []
  send: []
  share: []
  close: []
  renameSpeaker: [speakerId: number, name: string]
}>()

const { t, currentLanguage } = useLanguage()
const notify = useNotifications()
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const savedDiagrams = useSavedDiagramsStore()
const seminarMessages = inject<{ value: Array<{ content: string }> } | undefined>(
  'mindmateSeminarMessages',
  undefined
)
const tab = ref<FaceChatStudioTab>('minutes')
const speakerFilter = ref<number | null>(null)
const playing = ref(false)
const currentMs = ref(0)
const durationMs = ref(props.elapsedMs)
const rate = ref(1)
const audioRef = ref<HTMLAudioElement | null>(null)
const objectUrl = ref('')
const copyOpen = ref(false)
const minutesCopyOpen = ref(false)
const downloadOpen = ref(false)
const templateOpen = ref(false)
const template = ref<FaceChatTemplateId>('graphic')
const copyRoot = ref<HTMLElement | null>(null)
const minutesCopyRoot = ref<HTMLElement | null>(null)
const downloadRoot = ref<HTMLElement | null>(null)
const templateRoot = ref<HTMLElement | null>(null)
const mapPane = ref<HTMLElement | null>(null)
const transcriptEl = ref<HTMLElement | null>(null)
const playerCollapsed = ref(false)
const bodyEl = ref<HTMLElement | null>(null)
const splitRatio = ref(readSplitRatio())
const splitting = ref(false)
let stopSplit: (() => void) | null = null
const openingCanvas = ref(false)
const speakersBar = ref<{ openEditor: (speakerId: number) => void } | null>(null)
const cacheScope = computed(() => ({
  sessionId: props.sessionId,
  fileId: props.fileId ?? '',
}))
const speakerNames = ref<Record<number, string>>(readFaceChatStudioSpeakerNames(cacheScope.value))
const savedTitle = readFaceChatStudioTitle(cacheScope.value)
const recordTitle = ref(savedTitle?.title || '')
const titleLocked = ref(savedTitle?.locked === true)
const editingTitle = ref(false)
const titleDraft = ref('')
const titleInput = ref<HTMLInputElement | null>(null)
const clockTurns = computed(() => restoreFaceChatTurnClock(props.turns, props.elapsedMs))
const showShare = computed(() => {
  if (props.canShare === false) return false
  const fileId = (props.fileId ?? '').trim()
  if (!fileId) return true
  const rows = seminarMessages?.value ?? []
  return !rows.some((message) => parseSeminarSummaryCard(message.content)?.fileId === fileId)
})

function studioLabel(speakerId: number): string {
  const named = speakerNames.value[speakerId]
  if (named && named.trim()) return named.trim()
  return props.labelForSpeakerId(speakerId)
}

const { drafted, drafting, timelineDraft, timelineDrafting, retryDrafts } = useFaceChatReviewDrafts(
  {
    turns: clockTurns,
    sessionId: toRef(props, 'sessionId'),
    fileId: computed(() => props.fileId ?? ''),
    template,
    labelForSpeakerId: studioLabel,
    includeVerbatim: false,
  }
)
const titleLine = computed(() => {
  const custom = recordTitle.value.trim()
  if (custom) return custom
  const topic = props.topic.trim()
  return topic || t('mindmate.faceChat.notesTitle')
})
const mindmapTitle = computed(() => titleLine.value)
const { mindmapSpec, mindmapGenerating, mindmapFailed, retryMindmap } = useFaceChatMindmapSummary({
  turns: clockTurns,
  sessionId: toRef(props, 'sessionId'),
  fileId: computed(() => props.fileId ?? ''),
  title: mindmapTitle,
  labelForSpeakerId: studioLabel,
})

const speakers = computed(() => faceChatStudioSpeakers(clockTurns.value, studioLabel))
const visibleTurns = computed(() => faceChatStudioTurns(clockTurns.value, speakerFilter.value))
const activeIndex = computed(() => faceChatActiveTurnIndex(visibleTurns.value, currentMs.value))
const lastStamp = computed(() => {
  const last = visibleTurns.value[visibleTurns.value.length - 1]
  return last ? formatFaceChatLiveStamp(last.startTime) : '00:00'
})
const minutesBusy = computed(() => props.generating || drafting.value)
const minutesReady = computed(() => Boolean(drafted.value) && !minutesBusy.value)
const timelineCards = computed(() =>
  repairFaceChatTimelineStamps(
    timelineDraft.value ?? faceChatTimeline(clockTurns.value),
    clockTurns.value
  )
)
const timelineReady = computed(() => !timelineDrafting.value && timelineCards.value.length > 0)
const mindmapReady = computed(() => Boolean(mindmapSpec.value) && !mindmapGenerating.value)
const steps = computed(() =>
  faceChatGenerateSteps({
    generating: minutesBusy.value || mindmapGenerating.value,
    minutesReady: minutesReady.value,
    timelineReady: timelineReady.value || (!minutesBusy.value && minutesReady.value),
    mindmapReady: mindmapReady.value,
  })
)
const percent = computed(() => faceChatGeneratePercent(steps.value))
const minutesPlain = computed(() =>
  faceChatMinutesPlainText(
    drafted.value,
    (titleKey, titleText) => titleText || (titleKey ? t(titleKey) : '')
  )
)
const minutesMarkdown = computed(() =>
  faceChatMinutesMarkdown(
    drafted.value,
    (titleKey, titleText) => titleText || (titleKey ? t(titleKey) : '')
  )
)
const splitStyle = computed(() => ({
  '--studio-left': `${splitRatio.value * 100}%`,
}))
const durationLabel = computed(() => formatClock(durationMs.value || props.elapsedMs))
const currentLabel = computed(() => formatClock(currentMs.value))
const waveBars = computed(() => Array.from({ length: 56 }, (_, index) => 18 + ((index * 17) % 62)))
const playedRatio = computed(() => {
  const total = durationMs.value || props.elapsedMs
  if (!total) return 0
  return Math.min(1, currentMs.value / total)
})
const metaLine = computed(() => {
  const stamp = formatInBeijing(
    props.startedAt,
    intlLocaleForUiCode(currentLanguage.value as LocaleCode),
    {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }
  )
  const duration = durationLabel.value
    ? `${t('mindmate.faceChat.duration')} ${durationLabel.value}`
    : ''
  return [t('mindmate.faceChat.scope'), stamp, duration].filter(Boolean).join(' · ')
})

function formatClock(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000))
  const minutes = Math.floor(total / 60)
  const seconds = total % 60
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
}

function speakerLabel(speakerId: number): string {
  if (speakerId < 0) return ''
  return speakerDisplayName(studioLabel(speakerId))
}

async function persistRecordTitle(title: string, locked: boolean): Promise<void> {
  const next = title.trim()
  if (!next) return
  recordTitle.value = next
  titleLocked.value = locked
  writeFaceChatStudioTitle(cacheScope.value, { title: next, locked })
  const fileId = (props.fileId ?? '').trim()
  if (!props.canRename || !props.sessionId.trim() || !fileId) return
  try {
    const saved = await renameSeminarBackgroundFile(
      props.sessionId,
      fileId,
      faceChatRecordFilename(next)
    )
    upsertSeminarServerArtifact(saved)
  } catch {
    notify.warningKey('mindmate.faceChat.saveFailed')
  }
}

function startRenameTitle(): void {
  if (!props.canRename) return
  titleDraft.value = titleLine.value
  editingTitle.value = true
  void nextTick(() => titleInput.value?.focus())
}

function saveRenameTitle(): void {
  if (!editingTitle.value) return
  editingTitle.value = false
  const next = titleDraft.value.trim()
  if (!next || next === titleLine.value) return
  void persistRecordTitle(next, true)
}

function renameSpeaker(speakerId: number, name: string): void {
  const next = name.trim()
  if (!next) return
  speakerNames.value = { ...speakerNames.value, [speakerId]: next }
  writeFaceChatStudioSpeakerNames(cacheScope.value, speakerNames.value)
  emit('renameSpeaker', speakerId, next)
}

watch(
  () => [props.sessionId, props.fileId] as const,
  () => {
    speakerNames.value = readFaceChatStudioSpeakerNames(cacheScope.value)
    const cached = readFaceChatStudioTitle(cacheScope.value)
    recordTitle.value = cached?.title || recordTitle.value
    titleLocked.value = cached?.locked === true || titleLocked.value
    editingTitle.value = false
    if (recordTitle.value) void persistRecordTitle(recordTitle.value, titleLocked.value)
  }
)

function toneFor(speakerId: number): string {
  const tones = ['blue', 'green', 'violet', 'amber']
  return tones[Math.abs(speakerId) % tones.length] ?? 'blue'
}

function bindAudio(): void {
  if (objectUrl.value) URL.revokeObjectURL(objectUrl.value)
  objectUrl.value = props.playbackWav ? URL.createObjectURL(props.playbackWav) : ''
  playing.value = false
  currentMs.value = 0
}

watch(() => props.playbackWav, bindAudio, { immediate: true })

function onLoaded(): void {
  const audio = audioRef.value
  if (!audio || !Number.isFinite(audio.duration)) return
  durationMs.value = Math.round(audio.duration * 1000)
}

function onTime(): void {
  const audio = audioRef.value
  if (!audio) return
  currentMs.value = Math.round(audio.currentTime * 1000)
}

function togglePlay(): void {
  const audio = audioRef.value
  if (!audio || !objectUrl.value) {
    notify.warningKey('mindmate.faceChat.noAudio')
    return
  }
  if (audio.paused) {
    audio.playbackRate = rate.value
    void audio.play()
    playing.value = true
    return
  }
  audio.pause()
  playing.value = false
}

function cycleRate(): void {
  const next = rate.value === 1 ? 1.5 : rate.value === 1.5 ? 2 : 1
  rate.value = next
  if (audioRef.value) audioRef.value.playbackRate = next
}

function seekTurn(turn: VoiceNotesTurn): void {
  const audio = audioRef.value
  currentMs.value = turn.startTime
  if (!audio || !objectUrl.value) return
  audio.currentTime = turn.startTime / 1000
}

function downloadText(filename: string, text: string): void {
  const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

function transcriptText(): string {
  return clockTurns.value
    .filter((turn) => turn.text.trim())
    .map((turn) => {
      const speaker = speakerLabel(turn.speakerId)
      const stamp = formatFaceChatLiveStamp(turn.startTime)
      return speaker ? `${stamp} ${speaker} ${turn.text.trim()}` : `${stamp} ${turn.text.trim()}`
    })
    .join('\n')
}

function transcriptMarkdown(): string {
  return clockTurns.value
    .filter((turn) => turn.text.trim())
    .map((turn) => {
      const speaker = speakerLabel(turn.speakerId)
      const stamp = formatFaceChatLiveStamp(turn.startTime)
      const head = speaker ? `${stamp} ${speaker}` : stamp
      return `- **${head}** ${turn.text.trim()}`
    })
    .join('\n')
}

function timelineText(): string {
  return timelineCards.value
    .map((card) => [card.stamp, card.title, card.body].filter(Boolean).join('\n'))
    .join('\n\n')
}

function readSplitRatio(): number {
  try {
    const raw = Number(localStorage.getItem('mg_face_studio_split'))
    if (Number.isFinite(raw) && raw >= 0.28 && raw <= 0.72) return raw
  } catch {
    /* Keep the default split. */
  }
  return 0.54
}

function minutesText(): string {
  if (minutesPlain.value.trim()) return minutesPlain.value
  return props.draft ? seminarSummaryPlainText(props.draft) : ''
}

async function copyText(text: string): Promise<void> {
  const next = text.trim()
  if (!next) return
  try {
    await navigator.clipboard.writeText(next)
    notify.successKey('auth.voiceNotes.copied')
  } catch {
    notify.warningKey('auth.voiceNotes.genericError')
  }
}

async function copyTranscript(markdown: boolean): Promise<void> {
  copyOpen.value = false
  await copyText(markdown ? transcriptMarkdown() : transcriptText())
}

async function copyMinutes(markdown: boolean): Promise<void> {
  minutesCopyOpen.value = false
  const source = markdown ? minutesMarkdown.value : minutesText()
  const text = (source.trim() || minutesText()).trim()
  if (!text) {
    notify.warningKey('mindmate.faceChat.minutesEmpty')
    return
  }
  await copyText(text)
}

function onTranscriptScroll(): void {
  const top = transcriptEl.value?.scrollTop ?? 0
  if (top > 12) playerCollapsed.value = true
  else if (top <= 1) playerCollapsed.value = false
}

watch(visibleTurns, () => {
  void nextTick(() => onTranscriptScroll())
})

watch(
  () => drafted.value?.title.trim() || '',
  (title) => {
    if (!title || titleLocked.value) return
    if (title === recordTitle.value) return
    void persistRecordTitle(title, false)
  }
)

function onSplitPointerDown(event: PointerEvent): void {
  const body = bodyEl.value
  if (!body) return
  event.preventDefault()
  stopSplit?.()
  splitting.value = true
  const move = (next: PointerEvent) => {
    const rect = body.getBoundingClientRect()
    if (rect.width <= 0) return
    const ratio = (next.clientX - rect.left) / rect.width
    splitRatio.value = Math.min(0.72, Math.max(0.28, ratio))
  }
  const stop = () => {
    splitting.value = false
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', stop)
    stopSplit = null
    try {
      localStorage.setItem('mg_face_studio_split', String(splitRatio.value))
    } catch {
      /* Ignore storage failures. */
    }
  }
  stopSplit = stop
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', stop)
  move(event)
}

function exportMinutes(): void {
  downloadOpen.value = false
  const text = minutesText().trim()
  if (!text) {
    notify.warningKey('mindmate.faceChat.minutesEmpty')
    return
  }
  downloadText(`${t('mindmate.faceChat.summaryTitle')}.md`, text)
}

function downloadTimeline(): void {
  downloadOpen.value = false
  const text = timelineText().trim()
  if (!text) {
    notify.warningKey('mindmate.faceChat.minutesEmpty')
    return
  }
  downloadText(`${t('mindmate.faceChat.tab.timeline')}.md`, text)
}

function downloadAudio(): void {
  downloadOpen.value = false
  if (!props.playbackWav) {
    notify.warningKey('mindmate.faceChat.noAudio')
    return
  }
  const url = URL.createObjectURL(props.playbackWav)
  const link = document.createElement('a')
  link.href = url
  link.download = `${t('mindmate.faceChat.notesTitle')}.wav`
  link.click()
  URL.revokeObjectURL(url)
}

async function downloadMindmap(): Promise<void> {
  downloadOpen.value = false
  const spec = mindmapSpec.value
  if (!spec) {
    notify.warningKey('mindmate.faceChat.mindmapFailed')
    return
  }
  const blob = await fetchDiagramSpecPngBlob(spec.spec, spec.diagramType)
  if (!blob) {
    notify.warningKey('mindmate.faceChat.mindmapFailed')
    return
  }
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${mindmapTitle.value}.png`
  link.click()
  URL.revokeObjectURL(url)
}

function shareStudio(): void {
  if (!showShare.value) return
  emit('share')
}

async function toggleMapFullscreen(): Promise<void> {
  const pane = mapPane.value
  if (!pane) return
  try {
    if (document.fullscreenElement === pane) await document.exitFullscreen()
    else await pane.requestFullscreen()
  } catch {
    notify.warningKey('notification.fullscreenFailed')
  }
}

async function openMindmapInCanvas(): Promise<void> {
  const spec = mindmapSpec.value
  if (!spec || openingCanvas.value) return
  if (!authStore.isAuthenticated) {
    notify.warningKey('mindmate.openCanvasLoginRequired')
    await router.push({ path: '/auth', query: { redirect: route.fullPath } })
    return
  }
  openingCanvas.value = true
  try {
    const saved = await savedDiagrams.saveDiagram(
      mindmapTitle.value,
      spec.diagramType === 'mind_map' ? 'mindmap' : spec.diagramType,
      spec.spec,
      currentLanguage.value
    )
    const diagramId = saved?.id?.trim() ?? ''
    if (!diagramId) {
      notify.errorKey('mindmate.openCanvasFailed')
      return
    }
    await savedDiagrams.saveDiagramToLibrary(diagramId)
    const currentId = savedDiagrams.activeDiagramId?.trim() ?? ''
    const decision = decideCanvasLibraryDiagramOpen(route.path, currentId, diagramId)
    if (decision === 'confirm') {
      const accepted = await confirmCanvasLibraryDiagramOpen({
        title: t('mindmate.openCanvasSwitchTitle'),
        message: t('mindmate.openCanvasSwitchBody', {
          target: mindmapTitle.value,
          current: currentId,
        }),
        confirmButtonText: t('mindmate.openCanvasSwitchOk'),
        cancelButtonText: t('common.cancel'),
      })
      if (!accepted) return
    }
    emit('close')
    await router.push({
      path: canvasEditorPathForRoute(route.path),
      query: { diagramId },
    })
  } catch {
    notify.errorKey('mindmate.openCanvasFailed')
  } finally {
    openingCanvas.value = false
  }
}

function stepLabel(status: 'done' | 'running' | 'queued'): string {
  if (status === 'done') return t('mindmate.faceChat.stepDone')
  if (status === 'running') return t('mindmate.faceChat.stepRunning')
  return t('mindmate.faceChat.stepQueued')
}

function pickTemplate(next: FaceChatTemplateId): void {
  template.value = next
  templateOpen.value = false
}

function retryMinutes(): void {
  retryDrafts()
  retryMindmap()
  emit('generate')
}

function onDocPointer(event: PointerEvent): void {
  const target = event.target
  if (!(target instanceof Node)) return
  if (copyOpen.value && copyRoot.value && !copyRoot.value.contains(target)) copyOpen.value = false
  if (minutesCopyOpen.value && minutesCopyRoot.value && !minutesCopyRoot.value.contains(target)) {
    minutesCopyOpen.value = false
  }
  if (downloadOpen.value && downloadRoot.value && !downloadRoot.value.contains(target)) {
    downloadOpen.value = false
  }
  if (templateOpen.value && templateRoot.value && !templateRoot.value.contains(target)) {
    templateOpen.value = false
  }
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocPointer)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointer)
  stopSplit?.()
  audioRef.value?.pause()
  if (objectUrl.value) URL.revokeObjectURL(objectUrl.value)
})
</script>

<template>
  <div class="mm-face-studio">
    <header class="mm-face-studio__top">
      <button
        type="button"
        class="mm-face-studio__icon"
        :aria-label="t('mindmate.faceChat.backLive')"
        @click="emit('back')"
      >
        <ArrowLeft
          :size="18"
          :stroke-width="2"
        />
      </button>
      <div class="mm-face-studio__heading">
        <input
          v-if="editingTitle"
          ref="titleInput"
          v-model="titleDraft"
          class="mm-face-studio__title-input"
          maxlength="40"
          :aria-label="t('mindmate.faceChat.renameTitle')"
          @keydown.enter.prevent="saveRenameTitle"
          @keydown.esc.prevent="editingTitle = false"
          @blur="saveRenameTitle"
        />
        <button
          v-else-if="canRename"
          type="button"
          class="mm-face-studio__title-btn"
          :aria-label="t('mindmate.faceChat.renameTitle')"
          :title="t('mindmate.faceChat.renameTitle')"
          @click="startRenameTitle"
        >
          {{ titleLine }}
        </button>
        <h2 v-else>{{ titleLine }}</h2>
        <p>{{ metaLine }}</p>
      </div>
      <div class="mm-face-studio__top-actions">
        <div
          ref="downloadRoot"
          class="mm-face-studio__download"
          @mouseenter="downloadOpen = true"
          @mouseleave="downloadOpen = false"
        >
          <button
            type="button"
            class="mm-face-studio__primary"
            :aria-expanded="downloadOpen"
            @click="downloadOpen = !downloadOpen"
          >
            <Download
              :size="15"
              :stroke-width="2"
            />
            <I18nText
              k="mindmate.faceChat.download"
              primary-only
              dense
            />
            <ChevronDown
              :size="14"
              :stroke-width="2.2"
            />
          </button>
          <div
            v-if="downloadOpen"
            class="mm-face-studio__menu is-right"
          >
            <button
              type="button"
              @click="downloadAudio"
            >
              <I18nText k="mindmate.faceChat.downloadAudio" />
            </button>
            <button
              type="button"
              :disabled="!minutesReady"
              @click="exportMinutes"
            >
              <I18nText k="mindmate.faceChat.downloadMinutesText" />
            </button>
            <button
              type="button"
              @click="downloadTimeline"
            >
              <I18nText k="mindmate.faceChat.downloadTimelineText" />
            </button>
            <button
              type="button"
              :disabled="!mindmapReady"
              @click="downloadMindmap"
            >
              <I18nText k="mindmate.faceChat.downloadMindmapImage" />
            </button>
          </div>
        </div>
        <button
          v-if="showShare"
          type="button"
          class="mm-face-studio__ghost"
          @click="shareStudio"
        >
          <Share2
            :size="14"
            :stroke-width="2"
          />
          <I18nText
            k="mindmate.faceChat.shareToSeminar"
            primary-only
            dense
          />
        </button>
        <button
          type="button"
          class="mm-face-studio__icon"
          :aria-label="t('common.close')"
          @click="emit('close')"
        >
          <X
            :size="18"
            :stroke-width="2"
          />
        </button>
      </div>
    </header>

    <div
      ref="bodyEl"
      class="mm-face-studio__body"
      :class="{ 'is-splitting': splitting }"
      :style="splitStyle"
    >
      <section
        class="mm-face-studio__left"
        :class="{ 'is-reading': playerCollapsed }"
      >
        <div class="mm-face-studio__pane-head">
          <div>
            <strong><I18nText k="mindmate.faceChat.recordingTranscript" /></strong>
            <span class="mm-face-studio__badge"><I18nText k="mindmate.faceChat.aiLive" /></span>
          </div>
          <div
            ref="copyRoot"
            class="mm-face-studio__pane-tools"
          >
            <button
              type="button"
              class="mm-face-studio__icon"
              :aria-label="t('mindmate.faceChat.copyTranscript')"
              :aria-expanded="copyOpen"
              @click="copyOpen = !copyOpen"
            >
              <Copy
                :size="16"
                :stroke-width="2"
              />
            </button>
            <div
              v-if="copyOpen"
              class="mm-face-studio__menu"
            >
              <button
                type="button"
                @click="copyTranscript(false)"
              >
                <I18nText k="mindmate.faceChat.copyPlain" />
              </button>
              <button
                type="button"
                @click="copyTranscript(true)"
              >
                <I18nText k="mindmate.faceChat.copyMarkdown" />
              </button>
            </div>
          </div>
        </div>

        <div
          class="mm-face-studio__player"
          :class="{ 'is-collapsed': playerCollapsed }"
          :aria-hidden="playerCollapsed"
        >
          <button
            type="button"
            class="mm-face-studio__play"
            :aria-label="
              playing ? t('trainingCenter.player.pause') : t('trainingCenter.player.play')
            "
            @click="togglePlay"
          >
            <Pause
              v-if="playing"
              :size="16"
              :stroke-width="2.2"
            />
            <Play
              v-else
              :size="16"
              :stroke-width="2.2"
            />
          </button>
          <div class="mm-face-studio__wave">
            <span
              v-for="(height, index) in waveBars"
              :key="index"
              class="mm-face-studio__bar"
              :class="{ 'is-played': index / waveBars.length <= playedRatio }"
              :style="{ height: `${height}%` }"
            />
          </div>
          <span class="mm-face-studio__clock">{{ currentLabel }} / {{ durationLabel }}</span>
          <button
            type="button"
            class="mm-face-studio__rate"
            @click="cycleRate"
          >
            {{ rate.toFixed(1) }}x
          </button>
          <Volume2
            class="mm-face-studio__volume"
            :size="15"
            :stroke-width="2"
            aria-hidden="true"
          />
          <button
            type="button"
            class="mm-face-studio__icon"
            :aria-label="t('mindmate.faceChat.downloadAudio')"
            @click="downloadAudio"
          >
            <Download
              :size="15"
              :stroke-width="2"
            />
          </button>
        </div>
        <audio
          v-if="objectUrl"
          ref="audioRef"
          :src="objectUrl"
          @loadedmetadata="onLoaded"
          @timeupdate="onTime"
          @ended="playing = false"
        />

        <MindmateSeminarFaceChatStudioSpeakers
          ref="speakersBar"
          :speakers="speakers"
          :speaker-filter="speakerFilter"
          :utterance-total="visibleTurns.length"
          @filter="speakerFilter = $event"
          @rename="renameSpeaker"
        />

        <div
          ref="transcriptEl"
          class="mm-face-studio__transcript"
          @scroll.passive="onTranscriptScroll"
        >
          <article
            v-for="(turn, index) in visibleTurns"
            :key="`${turn.sentenceId}-${turn.startTime}`"
            class="mm-face-studio__line"
            :class="{ 'is-active': index === activeIndex && playing }"
            @click="seekTurn(turn)"
          >
            <time>{{ formatFaceChatLiveStamp(turn.startTime) }}</time>
            <div>
              <p class="mm-face-studio__who">
                <button
                  v-if="speakerLabel(turn.speakerId)"
                  type="button"
                  class="mm-face-studio__speaker"
                  :data-tone="toneFor(turn.speakerId)"
                  :aria-label="t('mindmate.faceChat.renameSpeaker')"
                  @click.stop="speakersBar?.openEditor(turn.speakerId)"
                >
                  {{ speakerLabel(turn.speakerId) }}
                </button>
                <span
                  v-if="index === activeIndex && playing"
                  class="mm-face-studio__playing"
                >
                  <I18nText k="mindmate.faceChat.nowPlaying" />
                </span>
              </p>
              <p>{{ turn.text }}</p>
            </div>
          </article>
        </div>
        <p class="mm-face-studio__scroll-hint">
          <I18nText k="mindmate.faceChat.scrollHint" :params="{ stamp: lastStamp }" />
        </p>
      </section>

      <button
        type="button"
        class="mm-face-studio__split"
        :aria-label="t('mindmate.faceChat.resizePanes')"
        :aria-valuenow="Math.round(splitRatio * 100)"
        aria-valuemin="28"
        aria-valuemax="72"
        role="separator"
        aria-orientation="vertical"
        @pointerdown="onSplitPointerDown"
      />

      <section class="mm-face-studio__right">
        <div
          class="mm-face-studio__tabs"
          role="tablist"
        >
          <button
            type="button"
            role="tab"
            :class="{ 'is-on': tab === 'minutes' }"
            @click="tab = 'minutes'"
          >
            <I18nText k="mindmate.faceChat.tab.minutes" />
          </button>
          <button
            type="button"
            role="tab"
            :class="{ 'is-on': tab === 'timeline' }"
            @click="tab = 'timeline'"
          >
            <I18nText k="mindmate.faceChat.tab.timeline" />
          </button>
          <button
            type="button"
            role="tab"
            :class="{ 'is-on': tab === 'mindmap' }"
            @click="tab = 'mindmap'"
          >
            <I18nText k="mindmate.faceChat.tab.mindmap" />
          </button>
        </div>

        <div
          v-if="tab === 'minutes' && (minutesBusy || !drafted)"
          class="mm-face-studio__generating"
        >
          <div class="mm-face-studio__gen-head">
            <strong><I18nText k="mindmate.faceChat.generatingContent" /></strong>
            <span class="mm-face-studio__badge"><I18nText k="mindmate.faceChat.inProgress" /></span>
            <span class="mm-face-studio__eta"><I18nText k="mindmate.faceChat.etaSeconds" :params="{ n: 10 }" /></span>
          </div>
          <div
            class="mm-face-studio__ring"
            :style="{ '--p': `${percent}%` }"
          >
            <strong>{{ percent }}%</strong>
            <span><I18nText k="mindmate.faceChat.generatingNow" /></span>
          </div>
          <p class="mm-face-studio__hint"><I18nText k="mindmate.faceChat.generatingHint" /></p>
          <ul class="mm-face-studio__steps">
            <li
              v-for="step in steps"
              :key="step.id"
            >
              <Check
                v-if="step.status === 'done'"
                :size="14"
                :stroke-width="2.4"
              />
              <span
                v-else
                class="mm-face-studio__dot"
                :class="`is-${step.status}`"
              />
              <span><I18nText :k="`mindmate.faceChat.step.${step.id}`" /></span>
              <em :class="`is-${step.status}`">{{ stepLabel(step.status) }}</em>
            </li>
          </ul>
          <div class="mm-face-studio__skeleton" />
          <div class="mm-face-studio__skeleton is-short" />
          <div class="mm-face-studio__gen-foot">
            <span><I18nText k="mindmate.faceChat.generateReadyHint" /></span>
            <div class="mm-face-studio__foot-actions">
              <button
                v-if="generating"
                type="button"
                class="mm-face-studio__ghost"
                @click="emit('cancel')"
              >
                <I18nText k="mindmate.faceChat.cancelGenerate" />
              </button>
              <button
                v-else-if="!minutesBusy"
                type="button"
                class="mm-face-studio__primary"
                @click="retryMinutes"
              >
                <I18nText k="mindmate.faceChat.retryGenerate" />
              </button>
            </div>
          </div>
        </div>

        <div
          v-else-if="tab === 'minutes' && drafted"
          class="mm-face-studio__minutes"
        >
          <div class="mm-face-studio__minutes-head">
            <div
              ref="templateRoot"
              class="mm-face-studio__template"
            >
              <button
                type="button"
                class="mm-face-studio__template-btn"
                :aria-expanded="templateOpen"
                :aria-label="t('mindmate.faceChat.switchTemplate')"
                @click="templateOpen = !templateOpen"
              >
                <LayoutTemplate
                  :size="13"
                  :stroke-width="2.1"
                />
                <span
                  ><I18nText
                    :k="faceChatTemplateLabelKey(template)"
                    primary-only
                    dense
                /></span>
                <ChevronDown
                  :size="12"
                  :stroke-width="2.2"
                />
              </button>
              <div
                v-if="templateOpen"
                class="mm-face-studio__menu"
              >
                <button
                  v-for="item in FACE_CHAT_PICKER_TEMPLATE_IDS"
                  :key="item"
                  type="button"
                  :class="{ 'is-on': item === template }"
                  @click="pickTemplate(item)"
                >
                  <I18nText :k="faceChatTemplateLabelKey(item)" />
                </button>
              </div>
            </div>
            <div
              ref="minutesCopyRoot"
              class="mm-face-studio__pane-tools"
            >
              <button
                type="button"
                class="mm-face-studio__icon"
                :aria-label="t('mindmate.faceChat.copyMinutes')"
                :title="t('mindmate.faceChat.copyMinutes')"
                :aria-expanded="minutesCopyOpen"
                @click="minutesCopyOpen = !minutesCopyOpen"
              >
                <Copy
                  :size="15"
                  :stroke-width="2"
                />
              </button>
              <div
                v-if="minutesCopyOpen"
                class="mm-face-studio__menu"
              >
                <button
                  type="button"
                  @click="copyMinutes(false)"
                >
                  <I18nText k="mindmate.faceChat.copyPlain" />
                </button>
                <button
                  type="button"
                  @click="copyMinutes(true)"
                >
                  <I18nText k="mindmate.faceChat.copyMarkdown" />
                </button>
              </div>
            </div>
          </div>
          <MindmateSeminarFaceChatMinutesBody :minutes="drafted" />
          <section
            v-if="draft?.quotes.length"
            class="mm-face-studio__quotes"
          >
            <h3><I18nText k="mindmate.faceChat.keyQuotes" /></h3>
            <blockquote
              v-for="(quote, index) in draft.quotes"
              :key="`q-${index}`"
            >
              {{ quote }}
            </blockquote>
          </section>
          <div class="mm-face-studio__minutes-foot">
            <span><I18nText k="mindmate.faceChat.aiDisclaimer" /></span>
            <div
              v-if="canShare !== false"
              class="mm-face-studio__foot-actions"
            >
              <button
                type="button"
                class="mm-face-studio__ghost"
                :disabled="!draft"
                @click="emit('send')"
              >
                <I18nText k="mindmate.summary.send" />
              </button>
            </div>
          </div>
        </div>

        <div
          v-else-if="tab === 'timeline'"
          class="mm-face-studio__timeline"
        >
          <article
            v-for="card in timelineCards"
            :key="card.stamp + card.title"
            class="mm-face-studio__time"
          >
            <p>
              <span>{{ card.stamp }}</span>
              <strong>{{ card.title }}</strong>
            </p>
            <p v-if="card.body">{{ card.body }}</p>
          </article>
        </div>

        <div
          v-else
          class="mm-face-studio__map-pane"
        >
          <p
            v-if="mindmapGenerating"
            class="mm-face-studio__map-status"
          >
            <I18nText k="mindmate.faceChat.mindmapGenerating" />
          </p>
          <div
            v-else-if="mindmapFailed || !mindmapSpec"
            class="mm-face-studio__map-status"
          >
            <p>
              <I18nText
                :k="
                  turns.length
                    ? 'mindmate.faceChat.mindmapFailed'
                    : 'mindmate.faceChat.mindmapEmpty'
                "
              />
            </p>
            <button
              type="button"
              class="mm-face-studio__primary"
              @click="retryMindmap"
            >
              <I18nText k="mindmate.faceChat.retryGenerate" />
            </button>
          </div>
          <div
            v-else
            ref="mapPane"
            class="mm-face-studio__map-stage"
          >
            <ShowcaseInlineDiagramPreview
              :spec="mindmapSpec.spec"
              :diagram-type="mindmapSpec.diagramType"
              browse
              tight-fit
              empty-label-key="mindmate.faceChat.mindmapFailed"
            >
              <template #chrome>
                <MindmateSeminarFaceChatMindmapChrome
                  @fullscreen="toggleMapFullscreen"
                  @open="openMindmapInCanvas"
                />
              </template>
            </ShowcaseInlineDiagramPreview>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

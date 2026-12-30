<script setup lang="ts">
/**
 * After recording: left transcript playback, right minutes generation.
 */
import { computed, inject, nextTick, ref, toRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import MindmateSeminarFaceChatStudioHeader from '@/components/mindmate/MindmateSeminarFaceChatStudioHeader.vue'
import MindmateSeminarFaceChatStudioLeft from '@/components/mindmate/MindmateSeminarFaceChatStudioLeft.vue'
import MindmateSeminarFaceChatStudioRight from '@/components/mindmate/MindmateSeminarFaceChatStudioRight.vue'
import {
  confirmCanvasLibraryDiagramOpen,
  decideCanvasLibraryDiagramOpen,
} from '@/composables/canvasPage/canvasLibraryDiagramOpen'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { upsertSeminarServerArtifact } from '@/composables/mindmate/mindmateSeminarChrome'
import { useFaceChatMindmapSummary } from '@/composables/mindmate/useFaceChatMindmapSummary'
import { useFaceChatReviewDrafts } from '@/composables/mindmate/useFaceChatReviewDrafts'
import { useFaceChatStudioPlayback } from '@/composables/mindmate/useFaceChatStudioPlayback'
import type { LocaleCode } from '@/i18n/locales'
import { intlLocaleForUiCode } from '@/i18n/locales'
import { useAuthStore, useSavedDiagramsStore } from '@/stores'
import { formatInBeijing } from '@/utils/beijingClock'
import { canvasEditorPathForRoute } from '@/utils/canvasBackNavigation'
import {
  downloadFaceChatBlob,
  downloadFaceChatText,
  faceChatTimelineText,
  faceChatTranscriptMarkdown,
  faceChatTranscriptText,
} from '@/utils/faceChatStudioExport'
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
  type FaceChatTemplateId,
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
import './MindmateSeminarFaceChatMinutesStudio.panes.css'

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
const template = ref<FaceChatTemplateId>('graphic')
const mapPane = ref<HTMLElement | null>(null)
const openingCanvas = ref(false)
const headerRef = ref<{ titleInput: HTMLInputElement | null } | null>(null)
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
const clockTurns = computed(() => restoreFaceChatTurnClock(props.turns, props.elapsedMs))
const {
  audioRef,
  objectUrl,
  playing,
  currentMs,
  rate,
  playerCollapsed,
  bodyEl,
  splitRatio,
  splitting,
  splitStyle,
  durationLabel,
  currentLabel,
  waveBars,
  playedRatio,
  togglePlay,
  cycleRate,
  seekTurn,
  onLoaded,
  onTime,
  onSplitPointerDown,
  collapsePlayerFromScroll,
} = useFaceChatStudioPlayback({
  playbackWav: toRef(props, 'playbackWav'),
  elapsedMs: toRef(props, 'elapsedMs'),
})

function setBodyEl(el: unknown): void {
  bodyEl.value = el instanceof HTMLElement ? el : null
}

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
  void nextTick(() => headerRef.value?.titleInput?.focus())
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

watch(visibleTurns, () => {
  void nextTick(() => {
    collapsePlayerFromScroll(0)
  })
})

watch(
  () => drafted.value?.title.trim() || '',
  (title) => {
    if (!title || titleLocked.value) return
    if (title === recordTitle.value) return
    void persistRecordTitle(title, false)
  }
)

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
  await copyText(
    markdown
      ? faceChatTranscriptMarkdown(clockTurns.value, speakerLabel)
      : faceChatTranscriptText(clockTurns.value, speakerLabel)
  )
}

async function copyMinutes(markdown: boolean): Promise<void> {
  const source = markdown ? minutesMarkdown.value : minutesText()
  const text = (source.trim() || minutesText()).trim()
  if (!text) {
    notify.warningKey('mindmate.faceChat.minutesEmpty')
    return
  }
  await copyText(text)
}

function exportMinutes(): void {
  const text = minutesText().trim()
  if (!text) {
    notify.warningKey('mindmate.faceChat.minutesEmpty')
    return
  }
  downloadFaceChatText(`${t('mindmate.faceChat.summaryTitle')}.md`, text)
}

function downloadTimeline(): void {
  const text = faceChatTimelineText(timelineCards.value).trim()
  if (!text) {
    notify.warningKey('mindmate.faceChat.minutesEmpty')
    return
  }
  downloadFaceChatText(`${t('mindmate.faceChat.tab.timeline')}.md`, text)
}

function downloadAudio(): void {
  if (!props.playbackWav) {
    notify.warningKey('mindmate.faceChat.noAudio')
    return
  }
  downloadFaceChatBlob(`${t('mindmate.faceChat.notesTitle')}.wav`, props.playbackWav)
}

async function downloadMindmap(): Promise<void> {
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
  downloadFaceChatBlob(`${mindmapTitle.value}.png`, blob)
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

function retryMinutes(): void {
  retryDrafts()
  retryMindmap()
  emit('generate')
}

function bindAudio(el: HTMLAudioElement | null): void {
  audioRef.value = el
}
</script>

<template>
  <div class="mm-face-studio">
    <MindmateSeminarFaceChatStudioHeader
      ref="headerRef"
      :title-line="titleLine"
      :meta-line="metaLine"
      :can-rename="canRename"
      :editing-title="editingTitle"
      :title-draft="titleDraft"
      :show-share="showShare"
      :minutes-ready="minutesReady"
      :mindmap-ready="mindmapReady"
      @back="emit('back')"
      @close="emit('close')"
      @start-rename="startRenameTitle"
      @save-rename="saveRenameTitle"
      @cancel-rename="editingTitle = false"
      @update:title-draft="titleDraft = $event"
      @download-audio="downloadAudio"
      @export-minutes="exportMinutes"
      @download-timeline="downloadTimeline"
      @download-mindmap="downloadMindmap"
      @share="shareStudio"
    />

    <div
      :ref="setBodyEl"
      class="mm-face-studio__body"
      :class="{ 'is-splitting': splitting }"
      :style="splitStyle"
    >
      <MindmateSeminarFaceChatStudioLeft
        :player-collapsed="playerCollapsed"
        :playing="playing"
        :object-url="objectUrl"
        :wave-bars="waveBars"
        :played-ratio="playedRatio"
        :current-label="currentLabel"
        :duration-label="durationLabel"
        :rate="rate"
        :speakers="speakers"
        :speaker-filter="speakerFilter"
        :visible-turns="visibleTurns"
        :active-index="activeIndex"
        :last-stamp="lastStamp"
        :speaker-label="speakerLabel"
        :tone-for="toneFor"
        @toggle-play="togglePlay"
        @cycle-rate="cycleRate"
        @download-audio="downloadAudio"
        @seek-turn="seekTurn"
        @filter="speakerFilter = $event"
        @rename="renameSpeaker"
        @copy-transcript="copyTranscript"
        @loaded="onLoaded"
        @time="onTime"
        @ended="playing = false"
        @scroll="collapsePlayerFromScroll"
        @bind-audio="bindAudio"
      />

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

      <MindmateSeminarFaceChatStudioRight
        :tab="tab"
        :minutes-busy="minutesBusy"
        :drafted="drafted"
        :generating="generating"
        :percent="percent"
        :steps="steps"
        :template="template"
        :draft="draft"
        :can-share="canShare !== false"
        :timeline-cards="timelineCards"
        :mindmap-generating="mindmapGenerating"
        :mindmap-failed="mindmapFailed"
        :mindmap-spec="mindmapSpec"
        :turn-count="turns.length"
        @update:tab="tab = $event"
        @cancel="emit('cancel')"
        @retry-minutes="retryMinutes"
        @pick-template="template = $event"
        @copy-minutes="copyMinutes"
        @send="emit('send')"
        @retry-mindmap="retryMindmap"
        @fullscreen="toggleMapFullscreen"
        @open-mindmap="openMindmapInCanvas"
        @bind-map-pane="mapPane = $event"
      />
    </div>
  </div>
</template>

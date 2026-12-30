/**
 * Voice Notes — DashScope Fun-ASR realtime → Document Summary markdown.
 *
 * Session stoppers: max 60m duration, 2m silence auto-stop, mic lost,
 * WS drop / auth fail / started timeout, pagehide. Soft pause freezes silence.
 */
import { computed, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'

import { defineStore } from 'pinia'

import { eventBus } from '@/composables/core/useEventBus'
import { useNotifications } from '@/composables/core/useNotifications'
import { getDefaultDiagramName } from '@/composables/editor/useDiagramLabels'
import {
  VOICE_NOTES_INGEST_SOURCE,
  VOICE_NOTES_LIVE_SAVE_MS,
  isCanvasVoiceNotesPath,
  resolveVoiceNotesCanvasPath,
  shouldWarnEmptyVoiceTranscript,
} from '@/composables/voiceNotes/mobileVoiceNotesFinish'
import {
  resolveCanvasDiagramId,
  shouldBlockDiagramRebind,
  shouldReuseBoundVoiceNotes,
} from '@/composables/voiceNotes/voiceNotesBind'
import {
  DOC_SUMMARY_API_BASE,
  DOC_SUMMARY_MAX_INPUT_CHARS,
  DOC_SUMMARY_PACKAGES_BASE,
} from '@/config/docSummaryApi'
import { SAVE } from '@/config/saveConfig'
import { i18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import { useDiagramStore } from '@/stores/diagram'
import { useKittySessionStore } from '@/stores/kittySession'
import { useLiveSubtitlesStore } from '@/stores/liveSubtitles'
import { useLiveTranslationStore } from '@/stores/liveTranslation'
import { useLLMResultsStore } from '@/stores/llmResults'
import { attachLlmResultsWithinSizeLimit } from '@/stores/llmResultsPersist'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { defaultTemplateForUi } from '@/stores/specLoader'
import { useUIStore } from '@/stores/ui'
import { apiRequestJson } from '@/utils/apiClient'
import { beijingWallClock } from '@/utils/beijingClock'
import {
  getDiagramPersistBaseSpec,
  shouldStampLiveCanvasOntoLlmResult,
} from '@/utils/diagramPersistBaseSpec'
import {
  diagramSourceLockMessage,
  fetchLockedDiagramSourceKind,
  isDiagramSourceKindLocked,
} from '@/utils/diagramSourceKind'
import { faceChatAudioCaptureActive, noteFaceChatPcm } from '@/utils/faceChatAudioCapture'
import { faceChatPersonNamesMatch, nextFaceChatSpeakerId } from '@/utils/faceChatSpeakerMap'
import {
  VOICE_NOTES_SPEECH_RMS_THRESHOLD,
  VOICE_NOTES_TARGET_SAMPLE_RATE,
  arrayBufferToBase64,
  float32Rms,
  float32ToPcm16,
} from '@/utils/voiceNotesAudio'
import { loadVoiceNotesConversation } from '@/utils/voiceNotesConversationRestore'
import { serializeVoiceNotesMarkdown } from '@/utils/voiceNotesMarkdown'
import {
  VOICE_NOTES_MIN_SPEAKER_SLOTS,
  type VoiceNotesTurn,
  applySpeakerRemaps,
  coalesceConsecutiveSpeakerTurns,
  collectSnapshotSpeakerIds,
  commitLiveTurns,
  defaultSpeakerSlot,
  findTurnIndexByStartTime,
  mergeCaptureSnapshotTurns,
  mergeSpeakerSlots,
  preserveAssignedSpeakerIds,
  remainingVoiceNotesDurationMs,
  resolveCustomSpeakerLabel,
  resolveSpeakerRemap,
  shouldStopVoiceNotesOnServerError,
  speakerIdsWithRemaps,
  speakerLabelSuffix,
  transcriptFromTurns,
  turnsFromSnapshot,
  voiceNotesErrorI18nKey,
} from '@/utils/voiceNotesTranscript'

const SCRIPT_PROCESS_BUFFER_SIZE = 2048
/** Hard session cap. */
const MAX_SESSION_MS = 60 * 60 * 1000
/** Auto-stop when no speech energy / ASR text for this long (active recording only). */
const SILENCE_AUTO_STOP_MS = 2 * 60 * 1000
const SILENCE_CHECK_MS = 5_000
/** Wait for server ``started`` after WS open. */
const STARTED_TIMEOUT_MS = 15_000

export type VoiceNotesStopReason =
  | 'user'
  | 'silence'
  | 'max_duration'
  | 'mic_lost'
  | 'ws_error'
  | 'ws_closed'
  | 'auth'
  | 'started_timeout'
  | 'upstream_error'
  | 'pagehide'
  | 'exit'

type DocSummaryPackage = {
  id: number
  diagram_id?: string | null
  title?: string | null
}

function buildVoiceNotesWebSocketUrl(): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}/api/ws/voice-notes`
}

function formatVoiceNoteTitle(date = new Date()): string {
  const wall = beijingWallClock(date)
  return `voice recording_${wall.year}${wall.month}${wall.day}${wall.hour}${wall.minute}`
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

export const useVoiceNotesStore = defineStore('voiceNotes', () => {
  const router = useRouter()
  const notify = useNotifications()
  const uiStore = useUIStore()
  const authStore = useAuthStore()
  const savedDiagramsStore = useSavedDiagramsStore()

  const enabled = ref(false)
  const bootstrapping = ref(false)
  const modalOpen = ref(false)
  const recording = ref(false)
  const paused = ref(false)
  const connecting = ref(false)
  const ingesting = ref(false)
  const stopping = ref(false)
  const turns = ref<VoiceNotesTurn[]>([])
  const elapsedMs = ref(0)
  const packageId = ref<number | null>(null)
  const diagramId = ref<string | null>(null)
  const error = ref<string | null>(null)
  const lastStopReason = ref<VoiceNotesStopReason | null>(null)
  const sessionReady = ref(false)
  /** Smoothed mic level 0–1 for FAB volume wave (active recording only). */
  const inputLevel = ref(0)
  const speakerIds = ref<number[]>(mergeSpeakerSlots([], []))
  const speakerNames = ref<Record<number, string>>({})
  const speakerRemaps = ref<Record<number, number>>({})
  const turnSpeakerByStart = new Map<number, number>()
  let speakerContextId = ''
  let captureTurnOffset = 0
  const transcriptDirty = ref(false)
  const lastSavedAt = ref<number | null>(null)
  const sessionTitle = ref('')
  let transcriptSaveTimer: number | null = null
  let recordingIngestTimer: number | null = null

  let currentSessionStamp = 0
  let removeVisibilityListener: (() => void) | null = null
  let removePageHideListener: (() => void) | null = null
  let removeTrackEndedListener: (() => void) | null = null
  let elapsedTimer: number | null = null
  let maxDurationTimer: number | null = null
  let silenceCheckTimer: number | null = null
  let startedTimeoutTimer: number | null = null
  let recordingStartedAt = 0
  let pausedAccumulatedMs = 0
  let lastSpeechAt = 0
  let intentionalClose = false
  let bootstrapPromise: Promise<boolean> | null = null
  /** When set, live markdown goes here instead of a mindmap document package. */
  let transcriptSink: ((markdown: string) => Promise<void>) | null = null
  let smoothedInputLevel = 0
  let lastInputLevelUiAt = 0

  const wsRef = shallowRef<WebSocket | null>(null)
  const audioContextRef = shallowRef<AudioContext | null>(null)
  const micStreamRef = shallowRef<MediaStream | null>(null)
  const processorRef = shallowRef<ScriptProcessorNode | null>(null)
  const mediaSourceRef = shallowRef<MediaStreamAudioSourceNode | null>(null)

  const transcriptText = computed(() =>
    transcriptFromTurns(turns.value, (speakerId) => labelForSpeakerId(speakerId))
  )

  const transcriptMarkdown = computed(() =>
    serializeVoiceNotesMarkdown({
      turns: turns.value,
      speakerNames: speakerNames.value,
      speakerIds: speakerIds.value,
      speakerRemaps: speakerRemaps.value,
      speakerContextId,
      savedAt: lastSavedAt.value ?? Date.now(),
      elapsedMs: elapsedMs.value,
      labelForSpeakerId,
    })
  )

  const hasActiveCapture = computed(() => recording.value || paused.value)
  const canEditTranscript = computed(
    () =>
      !recording.value && !paused.value && !connecting.value && !stopping.value && !ingesting.value
  )

  const sessionStatus = computed(() => {
    if (ingesting.value) return 'ingesting'
    if (stopping.value) return 'stopping'
    if (connecting.value) return 'connecting'
    if (paused.value) return 'paused'
    if (recording.value && sessionReady.value) return 'recording'
    if (recording.value) return 'starting'
    return 'idle'
  })

  function t(key: string, named?: Record<string, string | number>): string {
    if (named) {
      return i18n.global.t(key, named) as string
    }
    return i18n.global.t(key) as string
  }

  function openModal(): void {
    modalOpen.value = true
  }

  function closeModal(): void {
    modalOpen.value = false
  }

  function markSpeechActivity(): void {
    lastSpeechAt = Date.now()
  }

  function resetInputLevel(): void {
    smoothedInputLevel = 0
    lastInputLevelUiAt = 0
    inputLevel.value = 0
  }

  /** Map RMS → 0–1 and publish a smoothed level for the FAB (~30 fps). */
  function publishInputLevel(rms: number): void {
    const instant = Math.min(1, Math.max(0, rms / 0.18))
    smoothedInputLevel = smoothedInputLevel * 0.72 + instant * 0.28
    const now = Date.now()
    if (now - lastInputLevelUiAt < 32 && instant < 0.95) return
    lastInputLevelUiAt = now
    inputLevel.value = smoothedInputLevel
  }

  function clearWatchTimers(): void {
    if (elapsedTimer !== null) {
      window.clearInterval(elapsedTimer)
      elapsedTimer = null
    }
    if (maxDurationTimer !== null) {
      window.clearTimeout(maxDurationTimer)
      maxDurationTimer = null
    }
    if (silenceCheckTimer !== null) {
      window.clearInterval(silenceCheckTimer)
      silenceCheckTimer = null
    }
    if (startedTimeoutTimer !== null) {
      window.clearTimeout(startedTimeoutTimer)
      startedTimeoutTimer = null
    }
    if (recordingIngestTimer !== null) {
      window.clearInterval(recordingIngestTimer)
      recordingIngestTimer = null
    }
  }

  function startSessionWatchers(): void {
    clearWatchTimers()
    recordingStartedAt = Date.now()
    pausedAccumulatedMs = elapsedMs.value
    markSpeechActivity()

    elapsedTimer = window.setInterval(() => {
      if (!recording.value || paused.value) return
      elapsedMs.value = pausedAccumulatedMs + (Date.now() - recordingStartedAt)
    }, 250)

    maxDurationTimer = window.setTimeout(
      () => {
        notify.warningKey('auth.voiceNotes.maxDuration')
        void stopRecording('max_duration')
      },
      remainingVoiceNotesDurationMs(elapsedMs.value, MAX_SESSION_MS)
    )

    silenceCheckTimer = window.setInterval(() => {
      if (!recording.value || paused.value || stopping.value) return
      if (Date.now() - lastSpeechAt >= SILENCE_AUTO_STOP_MS) {
        notify.warningKey('auth.voiceNotes.silenceAutoStop')
        void stopRecording('silence')
      }
    }, SILENCE_CHECK_MS)

    recordingIngestTimer = window.setInterval(() => {
      if ((!recording.value && !paused.value) || ingesting.value || stopping.value) return
      if (!transcriptText.value.trim()) return
      void ingestTranscript()
    }, VOICE_NOTES_LIVE_SAVE_MS)
  }

  function clearStartedTimeout(): void {
    if (startedTimeoutTimer !== null) {
      window.clearTimeout(startedTimeoutTimer)
      startedTimeoutTimer = null
    }
  }

  function armStartedTimeout(sessionStamp: number): void {
    clearStartedTimeout()
    startedTimeoutTimer = window.setTimeout(() => {
      if (sessionStamp !== currentSessionStamp) return
      if (sessionReady.value) return
      notify.warningKey('auth.voiceNotes.startedTimeout')
      void abortSession('started_timeout')
    }, STARTED_TIMEOUT_MS)
  }

  function routeDiagramId(): string | null {
    const raw = router.currentRoute.value.query.diagramId
    return typeof raw === 'string' && raw.trim() ? raw.trim() : null
  }

  function titleForDiagram(id: string): string {
    const row = savedDiagramsStore.diagrams.find((item) => item.id === id)
    if (row?.title.trim()) return row.title.trim()
    const cached = savedDiagramsStore.getCachedDiagram(id)
    if (cached?.title.trim()) return cached.title.trim()
    return sessionTitle.value.trim() || formatVoiceNoteTitle()
  }

  function applyRestoredConversation(
    restored: Awaited<ReturnType<typeof loadVoiceNotesConversation>>,
    title: string
  ): void {
    diagramId.value = restored.diagramId
    packageId.value = restored.packageId
    sessionTitle.value = title
    captureTurnOffset = restored.turns.length
    transcriptDirty.value = false
    lastSavedAt.value = restored.savedAt ?? (restored.hasTranscript ? Date.now() : null)
    elapsedMs.value = restored.elapsedMs
    error.value = null
    if (hasActiveCapture.value) return
    turns.value = restored.turns
    speakerNames.value = restored.speakerNames
    speakerIds.value = mergeSpeakerSlots([], restored.speakerIds)
    speakerRemaps.value = restored.speakerRemaps
    speakerContextId = restored.speakerContextId
    turnSpeakerByStart.clear()
  }

  async function persistUnsavedCanvasDiagram(): Promise<string | null> {
    const diagramStore = useDiagramStore()
    const llmResultsStore = useLLMResultsStore()
    const specBase = getDiagramPersistBaseSpec()
    if (!specBase) return null
    if (shouldStampLiveCanvasOntoLlmResult()) {
      llmResultsStore.updateCurrentModelSpec(specBase)
    }
    const spec = attachLlmResultsWithinSizeLimit(
      specBase,
      llmResultsStore.getResultsForPersistence(),
      SAVE.MAX_SPEC_WITH_LLM_RESULTS_KB
    )
    const lang = String(uiStore.promptLanguage || 'zh')
    const diagramType = diagramStore.type || 'mindmap'
    const title = getDefaultDiagramName(diagramType, uiStore.language)
    const saved = await savedDiagramsStore.saveDiagram(title, diagramType, spec, lang)
    if (!saved?.id) return null
    savedDiagramsStore.setActiveDiagram(saved.id)
    return saved.id
  }

  function notifyDiagramSourceLocked(kind: 'doc' | 'web' | 'voice'): void {
    notify.warning(diagramSourceLockMessage((key, named) => t(key, named), kind))
  }

  async function resolvePackageIdForSourceLock(): Promise<number | null> {
    if (packageId.value !== null) {
      return packageId.value
    }
    const targetId = resolveCanvasDiagramId({
      routeDiagramId: routeDiagramId(),
      activeDiagramId: savedDiagramsStore.activeDiagramId,
    })
    if (!targetId) {
      return null
    }
    const pkg = await apiRequestJson<DocSummaryPackage>(`${DOC_SUMMARY_API_BASE}/session/start`, {
      method: 'POST',
      body: JSON.stringify({
        diagram_id: targetId,
        diagram_title: titleForDiagram(targetId),
        create_if_missing: false,
      }),
    })
    return pkg.id
  }

  async function rejectIfForeignDiagramSource(): Promise<boolean> {
    try {
      const pkgId = await resolvePackageIdForSourceLock()
      if (pkgId === null) return false
      const locked = await fetchLockedDiagramSourceKind(pkgId)
      if (!isDiagramSourceKindLocked(locked, 'voice')) {
        return false
      }
      if (locked) {
        notifyDiagramSourceLocked(locked)
      }
      return true
    } catch {
      return false
    }
  }

  async function bindToDiagram(targetId: string, title: string): Promise<boolean> {
    if (
      shouldReuseBoundVoiceNotes({
        boundDiagramId: diagramId.value,
        targetDiagramId: targetId,
        hasActiveCapture: hasActiveCapture.value,
        hasLocalTurns: turns.value.length > 0,
      }) &&
      packageId.value
    ) {
      return true
    }
    if (
      shouldBlockDiagramRebind({
        boundDiagramId: diagramId.value,
        targetDiagramId: targetId,
        hasActiveCapture: hasActiveCapture.value,
      })
    ) {
      notify.warningKey('auth.voiceNotes.sessionBusy')
      return false
    }
    try {
      const restored = await loadVoiceNotesConversation(
        targetId,
        title,
        speakerLabelTemplate(),
        VOICE_NOTES_INGEST_SOURCE
      )
      applyRestoredConversation(restored, title)
      return true
    } catch (exc) {
      const msg = exc instanceof Error ? exc.message : t('auth.voiceNotes.restoreFailed')
      notify.warning(msg)
      return false
    }
  }

  async function ensureMindmapSession(): Promise<boolean> {
    if (diagramId.value && packageId.value) return true
    if (bootstrapPromise) return bootstrapPromise

    bootstrapPromise = (async () => {
      bootstrapping.value = true
      error.value = null
      try {
        const preferred = resolveCanvasDiagramId({
          routeDiagramId: routeDiagramId(),
          activeDiagramId: savedDiagramsStore.activeDiagramId,
        })
        if (preferred) {
          return bindToDiagram(preferred, titleForDiagram(preferred))
        }
        const lang = String(uiStore.promptLanguage || 'zh')
        const template = defaultTemplateForUi('mindmap', uiStore)
        if (!template) {
          notify.warningKey('auth.voiceNotes.bootstrapFailed')
          return false
        }
        const title = formatVoiceNoteTitle()
        sessionTitle.value = title
        const saved = await savedDiagramsStore.saveDiagram(
          title,
          'mindmap',
          template,
          lang,
          null,
          'voice_notes'
        )
        if (!saved?.id) {
          notify.warningKey('auth.voiceNotes.saveFailed')
          return false
        }
        const pkgId = await ensureDocSummaryPackage(saved.id, title)
        diagramId.value = saved.id
        packageId.value = pkgId
        return true
      } catch (exc) {
        const msg = exc instanceof Error ? exc.message : t('auth.voiceNotes.bootstrapFailed')
        error.value = msg
        notify.warning(msg)
        return false
      } finally {
        bootstrapping.value = false
        bootstrapPromise = null
      }
    })()

    return bootstrapPromise
  }

  async function jumpToMindmap(): Promise<void> {
    await flushTranscriptIfEdited()
    const ok = await ensureMindmapSession()
    if (!ok || !diagramId.value) return
    await router.push({
      path: resolveVoiceNotesCanvasPath(router.currentRoute.value.path),
      query: { diagramId: diagramId.value },
    })
  }

  async function openSavedConversation(savedId: string, title: string): Promise<boolean> {
    if (hasActiveCapture.value || connecting.value || stopping.value || ingesting.value) {
      notify.warningKey('auth.voiceNotes.sessionBusy')
      return false
    }
    if (transcriptDirty.value) await ingestTranscript()
    if (transcriptDirty.value) return false
    try {
      const restored = await loadVoiceNotesConversation(
        savedId,
        title,
        String(i18n.global.t('auth.voiceNotes.speakerLabel')),
        VOICE_NOTES_INGEST_SOURCE
      )
      diagramId.value = restored.diagramId
      packageId.value = restored.packageId
      turns.value = restored.turns
      speakerNames.value = restored.speakerNames
      speakerIds.value = mergeSpeakerSlots([], restored.speakerIds)
      speakerRemaps.value = restored.speakerRemaps
      speakerContextId = restored.speakerContextId
      turnSpeakerByStart.clear()
      sessionTitle.value = title
      captureTurnOffset = restored.turns.length
      transcriptDirty.value = false
      lastSavedAt.value = restored.savedAt ?? (restored.hasTranscript ? Date.now() : null)
      elapsedMs.value = restored.elapsedMs
      error.value = null
      return true
    } catch (exc) {
      const msg = exc instanceof Error ? exc.message : t('auth.voiceNotes.bootstrapFailed')
      notify.warning(msg)
      return false
    }
  }

  function unregisterVisibilityListener(): void {
    if (removeVisibilityListener) {
      removeVisibilityListener()
      removeVisibilityListener = null
    }
  }

  function registerVisibilityListener(): void {
    unregisterVisibilityListener()
    const handler = () => {
      const ctx = audioContextRef.value
      if (!ctx || ctx.state === 'closed') return
      if (document.visibilityState === 'visible' && ctx.state === 'suspended') {
        void ctx.resume().catch(() => {})
      }
    }
    document.addEventListener('visibilitychange', handler)
    removeVisibilityListener = () => document.removeEventListener('visibilitychange', handler)
  }

  function unregisterPageHideListener(): void {
    if (removePageHideListener) {
      removePageHideListener()
      removePageHideListener = null
    }
  }

  function registerPageHideListener(): void {
    unregisterPageHideListener()
    const handler = () => {
      if (recording.value || paused.value) {
        void stopRecording('pagehide')
      }
    }
    window.addEventListener('pagehide', handler)
    removePageHideListener = () => window.removeEventListener('pagehide', handler)
  }

  function unregisterTrackEndedListener(): void {
    if (removeTrackEndedListener) {
      removeTrackEndedListener()
      removeTrackEndedListener = null
    }
  }

  function registerTrackEndedListener(stream: MediaStream): void {
    unregisterTrackEndedListener()
    const track = stream.getAudioTracks()[0]
    if (!track) return
    const onEnded = () => {
      if (!recording.value && !paused.value) return
      notify.warningKey('auth.voiceNotes.micLost')
      void stopRecording('mic_lost')
    }
    track.addEventListener('ended', onEnded)
    removeTrackEndedListener = () => track.removeEventListener('ended', onEnded)
  }

  function stopMicrophoneGraph(): void {
    unregisterTrackEndedListener()
    if (processorRef.value) {
      try {
        processorRef.value.disconnect()
      } catch {
        /* ignore */
      }
      processorRef.value.onaudioprocess = null
      processorRef.value = null
    }
    if (mediaSourceRef.value) {
      try {
        mediaSourceRef.value.disconnect()
      } catch {
        /* ignore */
      }
      mediaSourceRef.value = null
    }
    if (micStreamRef.value) {
      micStreamRef.value.getTracks().forEach((track) => track.stop())
      micStreamRef.value = null
    }
    const ctx = audioContextRef.value
    if (ctx && ctx.state !== 'closed') {
      void ctx.close().catch(() => {})
    }
    audioContextRef.value = null
    unregisterVisibilityListener()
  }

  function closeSocket(sendStop: boolean): void {
    const sock = wsRef.value
    wsRef.value = null
    if (!sock) return
    intentionalClose = true
    try {
      if (sendStop && sock.readyState === WebSocket.OPEN) {
        sock.send(JSON.stringify({ type: 'stop' }))
      }
    } catch {
      /* ignore */
    }
    try {
      sock.close()
    } catch {
      /* ignore */
    }
  }

  function applyEditedTurn(index: number, text: string): void {
    if (!canEditTranscript.value) return
    const current = turns.value[index]
    if (!current || current.live) return
    const next = [...turns.value]
    next[index] = { ...current, text }
    turns.value = next
    transcriptDirty.value = true
  }

  function clearTranscriptSaveTimer(): void {
    if (transcriptSaveTimer === null) return
    window.clearTimeout(transcriptSaveTimer)
    transcriptSaveTimer = null
  }

  function scheduleTranscriptSave(): void {
    clearTranscriptSaveTimer()
    if (!transcriptDirty.value) return
    if (recording.value || paused.value || connecting.value || stopping.value || ingesting.value) {
      return
    }
    transcriptSaveTimer = window.setTimeout(() => {
      transcriptSaveTimer = null
      void flushTranscriptIfEdited()
    }, SAVE.AUTO_SAVE_DEBOUNCE_MS)
  }

  async function flushTranscriptIfEdited(): Promise<void> {
    if (!transcriptDirty.value) return
    await ingestTranscript()
  }

  function rememberSpeakerContext(data: Record<string, unknown>): void {
    const contextId = data.speaker_context_id
    if (typeof contextId === 'string' && contextId.trim()) {
      speakerContextId = contextId.trim()
    }
  }

  function handleServerPayload(data: Record<string, unknown>, sessionStamp: number): void {
    if (sessionStamp !== currentSessionStamp) return
    const typ = String(data.type ?? '')
    if (typ === 'started') {
      connecting.value = false
      sessionReady.value = true
      clearStartedTimeout()
      rememberSpeakerContext(data)
      return
    }
    if (typ === 'snapshot') {
      const parsed = preserveAssignedSpeakerIds(
        turns.value.slice(captureTurnOffset),
        turnsFromSnapshot(data.sentences)
      )
      speakerIds.value = speakerIdsWithRemaps(
        speakerIds.value,
        collectSnapshotSpeakerIds(parsed.map((turn) => ({ speaker_id: turn.speakerId }))),
        speakerRemaps.value
      )
      const incoming = applyTurnSpeakerOverrides(applySpeakerRemaps(parsed, speakerRemaps.value))
      turns.value = mergeCaptureSnapshotTurns(turns.value.slice(0, captureTurnOffset), incoming)
      rememberSpeakerContext(data)
      if (turns.value.length > 0) markSpeechActivity()
      return
    }
    if (typ === 'stopped') {
      connecting.value = false
      sessionReady.value = false
      return
    }
    if (typ === 'error') {
      const code = String(data.code ?? '')
      const i18nKey = voiceNotesErrorI18nKey(code)
      const msg = i18nKey ? t(i18nKey) : String(data.message ?? t('auth.voiceNotes.genericError'))
      error.value = msg
      if (code === 'thinking_coin') {
        eventBus.emit('thinking_coins:insufficient', {})
        void stopRecording('upstream_error')
        return
      }
      if (code === 'daily_token_cap' || code === 'budget') {
        notify.warning(msg || t('auth.voiceNotes.budgetExceeded'))
        void stopRecording('upstream_error')
        return
      }
      if (code === 'connection_limit') {
        notify.warningKey('auth.voiceNotes.sessionBusy')
        void abortSession('ws_error')
        return
      }
      notify.warning(msg)
      if (shouldStopVoiceNotesOnServerError(code)) {
        void stopRecording('upstream_error')
      }
    }
  }

  function micConflictActive(): boolean {
    const kitty = useKittySessionStore()
    const liveTranslation = useLiveTranslationStore()
    const liveSubtitles = useLiveSubtitlesStore()
    return (
      kitty.asrListening ||
      liveTranslation.enabled ||
      liveTranslation.connecting ||
      liveSubtitles.enabled ||
      liveSubtitles.connecting
    )
  }

  async function startMicrophoneAndAttach(sessionStamp: number): Promise<void> {
    const AudioCtx =
      window.AudioContext ||
      (window as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!AudioCtx) {
      throw new Error('AudioContext not supported')
    }

    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        sampleRate: VOICE_NOTES_TARGET_SAMPLE_RATE,
      },
    })

    if (sessionStamp !== currentSessionStamp || !recording.value) {
      stream.getTracks().forEach((track) => track.stop())
      return
    }

    const ctx = new AudioCtx()
    audioContextRef.value = ctx
    micStreamRef.value = stream
    registerTrackEndedListener(stream)

    if (ctx.state === 'suspended') {
      await ctx.resume()
    }

    if (sessionStamp !== currentSessionStamp || !recording.value || ctx.state === 'closed') {
      stream.getTracks().forEach((track) => track.stop())
      micStreamRef.value = null
      void ctx.close().catch(() => {})
      audioContextRef.value = null
      return
    }

    const source = ctx.createMediaStreamSource(stream)
    mediaSourceRef.value = source
    const processor = ctx.createScriptProcessor(SCRIPT_PROCESS_BUFFER_SIZE, 1, 1)
    processorRef.value = processor

    processor.onaudioprocess = (event: AudioProcessingEvent) => {
      if (paused.value || stopping.value) return
      const inputData = event.inputBuffer.getChannelData(0)
      const rms = float32Rms(inputData)
      publishInputLevel(rms)
      if (rms >= VOICE_NOTES_SPEECH_RMS_THRESHOLD) {
        markSpeechActivity()
      }
      const sock = wsRef.value
      if (!sock || sock.readyState !== WebSocket.OPEN || !sessionReady.value) return
      const pcm = float32ToPcm16(inputData, ctx.sampleRate)
      if (faceChatAudioCaptureActive()) noteFaceChatPcm(pcm)
      try {
        sock.send(
          JSON.stringify({ type: 'append', audio: arrayBufferToBase64(pcm.buffer as ArrayBuffer) })
        )
      } catch {
        /* ignore */
      }
    }

    source.connect(processor)
    processor.connect(ctx.destination)
    registerVisibilityListener()
  }

  async function ensureDocSummaryPackage(savedId: string, title: string): Promise<number> {
    const pkg = await apiRequestJson<DocSummaryPackage>(`${DOC_SUMMARY_API_BASE}/session/start`, {
      method: 'POST',
      body: JSON.stringify({
        diagram_id: savedId,
        diagram_title: title,
        create_if_missing: true,
      }),
    })
    return pkg.id
  }

  async function enableAndOpen(): Promise<void> {
    if (!authStore.isAuthenticated) {
      notify.warningKey('auth.voiceNotes.loginRequired')
      return
    }
    enabled.value = true
    modalOpen.value = false
    error.value = null
    registerPageHideListener()
  }

  /** Enable the recorder session and show the transcript modal (canvas / page). */
  async function enableAndShowModal(): Promise<void> {
    await enableAndOpen()
    if (!enabled.value) return
    if (isCanvasVoiceNotesPath(router.currentRoute.value.path)) {
      let targetId = resolveCanvasDiagramId({
        routeDiagramId: routeDiagramId(),
        activeDiagramId: savedDiagramsStore.activeDiagramId,
      })
      if (!targetId) {
        targetId = await persistUnsavedCanvasDiagram()
      }
      if (!targetId) {
        notify.warningKey('auth.voiceNotes.noCurrentDiagram')
        return
      }
      const bound = await bindToDiagram(targetId, titleForDiagram(targetId))
      if (!bound) return
      if (await rejectIfForeignDiagramSource()) {
        return
      }
    }
    modalOpen.value = true
  }

  async function abortSession(reason: VoiceNotesStopReason): Promise<void> {
    clearStartedTimeout()
    clearWatchTimers()
    resetInputLevel()
    connecting.value = false
    sessionReady.value = false
    recording.value = false
    paused.value = false
    stopMicrophoneGraph()
    closeSocket(false)
    lastStopReason.value = reason
    currentSessionStamp += 1
  }

  async function startRecording(): Promise<void> {
    if (
      !enabled.value ||
      connecting.value ||
      recording.value ||
      stopping.value ||
      ingesting.value
    ) {
      return
    }
    if (transcriptDirty.value) {
      await flushTranscriptIfEdited()
    }
    if (transcriptDirty.value) {
      notify.warningKey('auth.voiceNotes.ingestFailed')
      return
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      notify.warningKey('auth.voiceNotes.micUnavailable')
      return
    }
    if (micConflictActive()) {
      notify.warningKey('auth.voiceNotes.micConflict')
      return
    }
    if (!transcriptSink && (await rejectIfForeignDiagramSource())) {
      return
    }

    connecting.value = true
    recording.value = true
    paused.value = false
    sessionReady.value = false
    error.value = null
    lastStopReason.value = null
    intentionalClose = false
    turns.value = commitLiveTurns(turns.value)
    captureTurnOffset = turns.value.length
    const sessionStamp = ++currentSessionStamp
    const socket = new WebSocket(buildVoiceNotesWebSocketUrl())
    wsRef.value = socket
    armStartedTimeout(sessionStamp)

    socket.onopen = () => {
      try {
        socket.send(
          JSON.stringify({
            type: 'start',
            diarization_enabled: true,
            ...(speakerContextId ? { speaker_context_id: speakerContextId } : {}),
          })
        )
      } catch {
        notify.warningKey('auth.voiceNotes.wsError')
        void abortSession('ws_error')
        return
      }

      startSessionWatchers()
      void startMicrophoneAndAttach(sessionStamp).catch(() => {
        notify.warningKey('auth.voiceNotes.micFailed')
        void abortSession('mic_lost')
      })
    }

    socket.onmessage = (event: MessageEvent) => {
      try {
        const data = JSON.parse(event.data as string) as Record<string, unknown>
        handleServerPayload(data, sessionStamp)
      } catch {
        /* ignore */
      }
    }

    socket.onclose = (event: CloseEvent) => {
      if (sessionStamp !== currentSessionStamp) return
      wsRef.value = null
      const wasIntentional = intentionalClose
      intentionalClose = false
      if (wasIntentional || stopping.value) {
        connecting.value = false
        return
      }
      if (event.code === 4001) {
        notify.warningKey('auth.voiceNotes.authFailed')
        void stopRecording('auth')
        return
      }
      if (connecting.value || !sessionReady.value) {
        notify.warningKey('auth.voiceNotes.wsError')
        void abortSession('ws_error')
        return
      }
      if (recording.value || paused.value) {
        notify.warningKey('auth.voiceNotes.wsClosed')
        void stopRecording('ws_closed')
        return
      }
      connecting.value = false
      sessionReady.value = false
      stopMicrophoneGraph()
      clearWatchTimers()
    }
  }

  function pauseRecording(): void {
    if (!recording.value || !sessionReady.value || paused.value || stopping.value) return
    pausedAccumulatedMs = elapsedMs.value
    paused.value = true
    resetInputLevel()
    // Freeze silence clock while paused — intentional quiet time.
    markSpeechActivity()
  }

  function resumeRecording(): void {
    if (!recording.value || !paused.value || stopping.value) return
    recordingStartedAt = Date.now()
    paused.value = false
    markSpeechActivity()
    const ctx = audioContextRef.value
    if (ctx && ctx.state === 'suspended') {
      void ctx.resume().catch(() => {})
    }
  }

  function setTranscriptSink(sink: ((markdown: string) => Promise<void>) | null): void {
    transcriptSink = sink
  }

  async function ingestTranscript(): Promise<void> {
    const text = transcriptText.value.trim()
    if (!text) return

    const savedAt = Date.now()
    const content = serializeVoiceNotesMarkdown({
      turns: turns.value,
      speakerNames: speakerNames.value,
      speakerIds: speakerIds.value,
      speakerRemaps: speakerRemaps.value,
      speakerContextId,
      savedAt,
      elapsedMs: elapsedMs.value,
      labelForSpeakerId,
      maxChars: DOC_SUMMARY_MAX_INPUT_CHARS,
    })
    const sink = transcriptSink
    if (sink) {
      ingesting.value = true
      try {
        await sink(content)
        transcriptDirty.value = false
        lastSavedAt.value = savedAt
      } catch (exc) {
        const msg = exc instanceof Error ? exc.message : t('auth.voiceNotes.ingestFailed')
        error.value = msg
        notify.warning(msg)
      } finally {
        ingesting.value = false
        if (transcriptDirty.value) scheduleTranscriptSave()
      }
      return
    }

    const ok = await ensureMindmapSession()
    if (!ok) return

    const pkgId = packageId.value
    if (!pkgId) return

    ingesting.value = true
    try {
      const lang = String(uiStore.promptLanguage || 'zh')
      await apiRequestJson(`${DOC_SUMMARY_PACKAGES_BASE}/${pkgId}/documents/ingest-text`, {
        method: 'POST',
        body: JSON.stringify({
          content,
          title: sessionTitle.value.trim() || formatVoiceNoteTitle(),
          language: lang,
          source_kind: VOICE_NOTES_INGEST_SOURCE,
        }),
      })
      transcriptDirty.value = false
      lastSavedAt.value = savedAt
    } catch (exc) {
      const msg = exc instanceof Error ? exc.message : t('auth.voiceNotes.ingestFailed')
      error.value = msg
      notify.warning(msg)
    } finally {
      ingesting.value = false
      if (transcriptDirty.value) scheduleTranscriptSave()
    }
  }

  async function stopRecording(reason: VoiceNotesStopReason = 'user'): Promise<void> {
    if (stopping.value) return
    if (!recording.value && !paused.value) return
    stopping.value = true
    lastStopReason.value = reason
    paused.value = false
    recording.value = false
    sessionReady.value = false
    resetInputLevel()
    clearWatchTimers()
    clearStartedTimeout()
    stopMicrophoneGraph()

    if (turns.value.some((turn) => turn.live)) {
      turns.value = commitLiveTurns(turns.value)
    }

    const sock = wsRef.value
    if (sock && sock.readyState === WebSocket.OPEN) {
      intentionalClose = true
      try {
        sock.send(JSON.stringify({ type: 'stop' }))
      } catch {
        /* ignore */
      }
      await sleep(400)
    }
    closeSocket(false)
    connecting.value = false
    try {
      if (reason !== 'pagehide') {
        await ingestTranscript()
      }
      if (
        shouldWarnEmptyVoiceTranscript({
          lastStopReason: reason,
          transcript: transcriptText.value,
        })
      ) {
        notify.warningKey('auth.voiceNotes.emptyTranscript')
      }
    } finally {
      stopping.value = false
    }
  }

  async function exit(): Promise<void> {
    if (recording.value || paused.value) {
      await stopRecording('exit')
    } else {
      clearWatchTimers()
      clearStartedTimeout()
      stopMicrophoneGraph()
      closeSocket(false)
    }
    unregisterPageHideListener()
    enabled.value = false
    modalOpen.value = false
    connecting.value = false
    paused.value = false
    recording.value = false
    sessionReady.value = false
    stopping.value = false
    packageId.value = null
    diagramId.value = null
    turns.value = []
    elapsedMs.value = 0
    error.value = null
    transcriptDirty.value = false
    lastSavedAt.value = null
    clearTranscriptSaveTimer()
    speakerIds.value = mergeSpeakerSlots([], [])
    speakerNames.value = {}
    speakerRemaps.value = {}
    turnSpeakerByStart.clear()
    speakerContextId = ''
    sessionTitle.value = ''
    captureTurnOffset = 0
    resetInputLevel()
    transcriptSink = null
    currentSessionStamp += 1
  }

  function speakerLabelTemplate(): string {
    return String(t('auth.voiceNotes.speakerLabel', { n: 1 }))
  }

  function labelForSpeakerId(speakerId: number): string {
    return resolveCustomSpeakerLabel(
      speakerNames.value[speakerId] ?? '',
      String(t('auth.voiceNotes.speakerLabel', { n: speakerId + 1 })),
      speakerLabelSuffix(speakerLabelTemplate())
    )
  }

  function renameSpeaker(speakerId: number, name: string): void {
    if (!Number.isInteger(speakerId) || speakerId < 0) return
    const oldLabel = labelForSpeakerId(speakerId)
    speakerNames.value = { ...speakerNames.value, [speakerId]: name }
    speakerIds.value = mergeSpeakerSlots(speakerIds.value, [speakerId])
    const newLabel = labelForSpeakerId(speakerId)
    if (oldLabel !== newLabel) transcriptDirty.value = true
  }

  function mergeSpeakers(fromId: number, intoId: number): void {
    if (fromId === intoId || fromId < 0 || intoId < 0) return
    const target = resolveSpeakerRemap(intoId, speakerRemaps.value)
    if (fromId === target) return
    const nextRemaps = { ...speakerRemaps.value, [fromId]: target }
    speakerRemaps.value = nextRemaps
    turns.value = coalesceConsecutiveSpeakerTurns(applySpeakerRemaps(turns.value, nextRemaps))
    const nextNames = { ...speakerNames.value }
    delete nextNames[fromId]
    speakerNames.value = nextNames
    speakerIds.value = speakerIdsWithRemaps(speakerIds.value, [], nextRemaps)
    transcriptDirty.value = true
  }

  function applyTurnSpeakerOverrides(nextTurns: VoiceNotesTurn[]): VoiceNotesTurn[] {
    if (turnSpeakerByStart.size === 0) return nextTurns
    return nextTurns.map((turn) => {
      const speakerId = turnSpeakerByStart.get(turn.startTime)
      if (typeof speakerId !== 'number') return turn
      return speakerId === turn.speakerId ? turn : { ...turn, speakerId }
    })
  }

  function speakerIdForDisplayName(name: string): number | null {
    const target = name.trim()
    if (!target) return null
    for (const speakerId of speakerIds.value) {
      const custom = speakerNames.value[speakerId] ?? ''
      if (faceChatPersonNamesMatch(custom, target)) return speakerId
    }
    for (const turn of turns.value) {
      if (turn.speakerId < 0) continue
      const custom = speakerNames.value[turn.speakerId] ?? ''
      if (faceChatPersonNamesMatch(custom, target)) return turn.speakerId
    }
    return null
  }

  function resolveTurnIndex(options?: { turnIndex?: number; startTime?: number }): number {
    if (typeof options?.startTime === 'number') {
      const byStart = findTurnIndexByStartTime(turns.value, options.startTime)
      if (byStart >= 0) return byStart
    }
    return typeof options?.turnIndex === 'number' ? options.turnIndex : -1
  }

  function assignSpeakerName(
    speakerId: number,
    name: string,
    options?: { turnIndex?: number; startTime?: number; replaceAll?: boolean }
  ): void {
    const nextName = name.trim()
    if (!nextName || !Number.isInteger(speakerId) || speakerId < 0) return
    const resolvedId = resolveSpeakerRemap(speakerId, speakerRemaps.value)
    const replaceAll = options?.replaceAll !== false
    const turnIndex = resolveTurnIndex(options)
    if (replaceAll || turnIndex < 0) {
      const hostId = speakerIdForDisplayName(nextName)
      renameSpeaker(resolvedId, nextName)
      if (hostId !== null && hostId !== resolvedId) mergeSpeakers(resolvedId, hostId)
      turnSpeakerByStart.clear()
      return
    }
    const current = turns.value[turnIndex]
    if (!current) return
    let targetId = speakerIdForDisplayName(nextName)
    if (targetId === null) {
      targetId = nextFaceChatSpeakerId(speakerIds.value, turns.value)
      renameSpeaker(targetId, nextName)
    }
    turnSpeakerByStart.set(current.startTime, targetId)
    const nextTurns = [...turns.value]
    nextTurns[turnIndex] = { ...current, speakerId: targetId }
    turns.value = coalesceConsecutiveSpeakerTurns(nextTurns)
    speakerIds.value = mergeSpeakerSlots(speakerIds.value, [targetId])
    transcriptDirty.value = true
  }

  function resetSpeaker(speakerId: number): void {
    if (!Number.isInteger(speakerId) || speakerId < 0) return
    if (speakerId >= VOICE_NOTES_MIN_SPEAKER_SLOTS) {
      mergeSpeakers(speakerId, defaultSpeakerSlot(speakerId))
      return
    }
    if (!(speakerId in speakerNames.value)) return
    const nextNames = { ...speakerNames.value }
    delete nextNames[speakerId]
    speakerNames.value = nextNames
    transcriptDirty.value = true
  }

  watch(transcriptDirty, (dirty) => {
    if (dirty) {
      scheduleTranscriptSave()
      return
    }
    clearTranscriptSaveTimer()
  })

  watch(
    () => authStore.isAuthenticated,
    (isAuth, wasAuth) => {
      if (wasAuth && !isAuth && enabled.value) {
        void exit()
      }
    }
  )

  return {
    enabled,
    bootstrapping,
    modalOpen,
    recording,
    paused,
    connecting,
    ingesting,
    stopping,
    sessionReady,
    sessionStatus,
    inputLevel,
    turns,
    elapsedMs,
    packageId,
    diagramId,
    error,
    lastStopReason,
    transcriptText,
    transcriptMarkdown,
    hasActiveCapture,
    canEditTranscript,
    applyEditedTurn,
    flushTranscriptIfEdited,
    speakerIds,
    speakerNames,
    transcriptDirty,
    lastSavedAt,
    labelForSpeakerId,
    renameSpeaker,
    mergeSpeakers,
    resetSpeaker,
    assignSpeakerName,
    enableAndOpen,
    enableAndShowModal,
    setTranscriptSink,
    openModal,
    closeModal,
    jumpToMindmap,
    openSavedConversation,
    startRecording,
    pauseRecording,
    resumeRecording,
    stopRecording,
    exit,
  }
})

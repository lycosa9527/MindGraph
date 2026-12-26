<script setup lang="ts">
/**
 * Document Summary (文档总结) — Knowledge Space portal on the mind map canvas.
 *
 * Resumes an existing session package on open; creates one only on first ingest
 * or when the user requests a chat pairing code.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import { ElProgress } from 'element-plus'

import {
  ChevronDown,
  ChevronUp,
  Download,
  FileText,
  Link2,
  Loader2,
  MessageSquare,
  Trash2,
  Upload,
  X,
} from '@lucide/vue'

import AiBusyGenerateButton from '@/components/canvas/AiBusyGenerateButton.vue'
import AiGenerateGlassHero from '@/components/canvas/AiGenerateGlassHero.vue'
import MindMapSidePanelHeader from '@/components/canvas/MindMapSidePanelHeader.vue'
import '@/components/canvas/aiGenerateGlass.css'
import { useLanguage, useNotifications } from '@/composables'
import { useSchoolTierFeatures } from '@/composables/auth/useSchoolTierFeatures'
import { useBrowserPluginInstalled } from '@/composables/browserPluginPresence'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { eventBus } from '@/composables/core/useEventBus'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useFileCenterMutations, usePackageDetail } from '@/composables/fileCenter/useFileCenter'
import { useFileCenterActivePackage } from '@/composables/fileCenter/useFileCenterActivePackage'
import { useChatHandoff } from '@/composables/mindMap/useChatHandoff'
import {
  docSummaryLiteIntent,
  isLiteSourceReadyStatus,
  resolveLiteDraftKind,
  waitForDocSummarySourceReady,
} from '@/composables/mindMap/useDocSummaryLiteSaveAndGenerate'
import { useMindMapDocumentSummary } from '@/composables/mindMap/useMindMapDocumentSummary'
import { useMindMapV2Chrome } from '@/composables/mindMap/useMindMapV2Chrome'
import { DOC_SUMMARY_MAX_INPUT_CHARS } from '@/config/docSummaryApi'
import { DOC_SUMMARY_LITE_UI } from '@/config/docSummaryLite'
import { urlRequiresBrowserFileExtract } from '@/utils/browserFileExtractUrl'
import { diagramSourceKindFromDocument } from '@/utils/diagramSourceKind'
import { docSummarySourceLabel, toDocSummaryMarkdownName } from '@/utils/docSummaryMarkdownName'

type SummaryTab = 'file' | 'paste' | 'chat' | 'document' | 'image' | 'web'

const emit = defineEmits<{
  (e: 'close'): void
}>()

const { t } = useLanguage()
const notify = useNotifications()
const diagramStore = useDiagramSession()
const { featureKnowledgeSpace } = useFeatureFlags()
const { canUseChromeExtension } = useSchoolTierFeatures()
const browserPluginInstalled = useBrowserPluginInstalled()
const useMindMapV2 = useMindMapV2Chrome()

// Lite Document Summary is split from Knowledge Space; only need mind-map v2.
const featureEnabled = computed(() =>
  DOC_SUMMARY_LITE_UI ? useMindMapV2.value : featureKnowledgeSpace.value && useMindMapV2.value
)

const {
  linkedPackage,
  activePackageId,
  activeDiagramId,
  resolveSession,
  ensureSession,
  sessionStarting,
} = useFileCenterActivePackage(featureEnabled)

const detailQuery = usePackageDetail(activePackageId, {
  enabled: featureEnabled,
  apiMode: 'doc_summary',
})
const { uploadFile, ingestText, ingestWebUrl, deleteSource, updatePackage } =
  useFileCenterMutations({
    apiMode: 'doc_summary',
  })
const {
  isGenerating,
  isIndexingCorpus,
  isAdding,
  generateFromPackage,
  rebuildFromImageFile,
  prepareImageUploadFile,
  validateUploadFile,
  isImageUploadFile,
  extractStageLabel,
  DOC_SUMMARY_UPLOAD_ACCEPT,
  MAX_CONTENT_LENGTH,
} = useMindMapDocumentSummary()

const { pairingCode, handoffStatus, expiresInSeconds, isMinting, mintError, mintPairingCode } =
  useChatHandoff(activePackageId)

const activeTab = ref<SummaryTab>(
  DOC_SUMMARY_LITE_UI ? (docSummaryLiteIntent.value === 'web' ? 'web' : 'file') : 'document'
)
const corpusExpanded = ref(true)
const pastedText = ref('')
const uploadedFileName = ref('')
const uploadedFile = ref<File | null>(null)
const filePreviewUrl = ref<string | null>(null)
const webUrl = ref('')
const editingName = ref(false)
const nameDraft = ref('')

const fileInputRef = ref<HTMLInputElement | null>(null)

const liteEntry = ref<'doc' | 'web'>(docSummaryLiteIntent.value)

const tabs = computed<Array<{ id: SummaryTab; labelKey: string }>>(() => {
  if (!DOC_SUMMARY_LITE_UI) {
    return [
      { id: 'document', labelKey: 'canvas.mindMapDocumentSummary.tabDocument' },
      { id: 'image', labelKey: 'canvas.mindMapDocumentSummary.tabImage' },
      { id: 'web', labelKey: 'canvas.mindMapDocumentSummary.tabWeb' },
      { id: 'chat', labelKey: 'canvas.mindMapDocumentSummary.tabChat' },
    ]
  }
  if (liteEntry.value === 'web') return []
  return [
    { id: 'file', labelKey: 'canvas.mindMapDocumentSummary.tabFileUpload' },
    { id: 'paste', labelKey: 'canvas.mindMapDocumentSummary.tabPaste' },
  ]
})

const docSummaryLiteUi = DOC_SUMMARY_LITE_UI

const { aiBlockedByCollab, notifyCollabGuestAiBlocked } = useCollabGuestAiGate()
const collabActive = computed(() => diagramStore.collabSessionActive)
const documents = computed(() => detailQuery.data.value?.documents ?? [])
const completedCount = computed(
  () => documents.value.filter((doc) => doc.status === 'completed').length
)
const isIndexing = computed(
  () => isIndexingCorpus.value || documents.value.some((doc) => doc.status === 'processing')
)
/** Lite mode keeps a single active source per diagram session. */
const activeSource = computed(() => documents.value[0] ?? null)
const hasActiveSource = computed(() => activeSource.value !== null)

function applyLiteChromeForSource(): void {
  if (!docSummaryLiteUi || !activeSource.value) {
    return
  }
  const kind = diagramSourceKindFromDocument(activeSource.value)
  if (kind === 'web') {
    liteEntry.value = 'web'
    activeTab.value = 'web'
    return
  }
  liteEntry.value = 'doc'
  if (activeTab.value === 'web') {
    activeTab.value = 'file'
  }
}

watch(
  activeSource,
  () => {
    applyLiteChromeForSource()
  },
  { immediate: true }
)

const isSourceProcessing = computed(
  () => activeSource.value?.status === 'processing' || activeSource.value?.status === 'pending'
)
const isSourceReady = computed(() => activeSource.value?.status === 'completed')
const isSourceFailed = computed(() => activeSource.value?.status === 'failed')
const extractPercent = computed(() => {
  const doc = activeSource.value
  if (!doc || !isSourceProcessing.value) return 0
  return Math.max(0, Math.min(100, doc.processing_progress_percent ?? 0))
})
const extractStageText = computed(() => {
  const doc = activeSource.value
  if (!doc || !isSourceProcessing.value) return ''
  return extractStageLabel(doc.processing_progress)
})
/** User-facing markdown name, e.g. report.pptx → report.md */
const markdownDisplayName = computed(() => toDocSummaryMarkdownName(activeSource.value?.file_name))
const originalSourceLabel = computed(() => docSummarySourceLabel(activeSource.value?.file_name))
const showOriginalSource = computed(() => {
  const original = originalSourceLabel.value
  if (!original) return false
  return original.toLowerCase() !== markdownDisplayName.value.toLowerCase()
})
const isDeletingSource = computed(() => deleteSource.isPending.value)
const sourceExceedsModelInput = computed(() => {
  const chars = activeSource.value?.extract_char_count
  return typeof chars === 'number' && chars > DOC_SUMMARY_MAX_INPUT_CHARS
})
/** Local file picked but not yet ingested — replaces dropzone + paste. */
const hasPendingUpload = computed(() => uploadedFile.value !== null)
const pendingUploadSizeLabel = computed(() => {
  const file = uploadedFile.value
  if (!file) return ''
  return formatPendingFileSize(file.size)
})

const hasPendingLiteDraft = computed(
  () =>
    resolveLiteDraftKind({
      hasActiveSource: hasActiveSource.value,
      activeTab: activeTab.value,
      uploadedFile: uploadedFile.value,
      pastedText: pastedText.value,
      webUrl: webUrl.value,
    }) !== 'none'
)

function formatPendingFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

const pipelineBusy = ref(false)
const generateBusy = computed(() => pipelineBusy.value || isGenerating.value || isAdding.value)

const canGenerate = computed(() => {
  if (
    generateBusy.value ||
    sessionStarting.value ||
    aiBlockedByCollab.value ||
    isSourceProcessing.value ||
    sourceExceedsModelInput.value
  ) {
    return false
  }
  if (docSummaryLiteUi) {
    if (isSourceReady.value && activePackageId.value !== null) return true
    return hasPendingLiteDraft.value
  }
  return isSourceReady.value && activePackageId.value !== null
})

/** Track async extract so we toast once when it finishes (not on upload accept). */
const watchedExtractDocId = ref<number | null>(null)
/** When Generate owns ingest→wait→generate, skip extract watcher toasts (success + errors). */
const suppressExtractWatchToasts = ref(false)

watch(
  () => {
    const doc = activeSource.value
    if (!doc || !docSummaryLiteUi) return null
    return { id: doc.id, status: doc.status, error: doc.error_message ?? null }
  },
  (next, prev) => {
    if (!next) {
      watchedExtractDocId.value = null
      return
    }
    if (next.status === 'processing' || next.status === 'pending') {
      watchedExtractDocId.value = next.id
      return
    }
    if (watchedExtractDocId.value !== next.id) return
    if (prev && (prev.status === 'processing' || prev.status === 'pending')) {
      if (!suppressExtractWatchToasts.value) {
        if (next.status === 'completed') {
          const chars = activeSource.value?.extract_char_count
          if (typeof chars === 'number' && chars > DOC_SUMMARY_MAX_INPUT_CHARS) {
            notify.errorKey('canvas.mindMapDocumentSummary.extractTooLongForModel')
          } else {
            notify.successKey('canvas.mindMapDocumentSummary.ingestSuccessLite')
          }
        } else if (next.status === 'failed') {
          const err = next.error || ''
          if (err.includes('model input limit')) {
            notify.errorKey('canvas.mindMapDocumentSummary.extractTooLongForModel')
          } else {
            notify.error(err || t('canvas.mindMapDocumentSummary.extractFailed'))
          }
        }
      }
      watchedExtractDocId.value = null
    }
  }
)

const pairingMinutes = computed(() => Math.max(1, Math.round(expiresInSeconds.value / 60)))

const fileReaderDownloadUrl = '/api/downloads/mindgraph-file-reader'

async function bootstrapSession(): Promise<void> {
  await resolveSession()
}

async function startChatPairing(): Promise<void> {
  if (collabActive.value || isMinting.value) {
    return
  }
  try {
    if (activePackageId.value === null) {
      await ensureSession()
    }
    const code = await mintPairingCode()
    if (!code && mintError.value) {
      notify.errorKey('canvas.mindMapDocumentSummary.chatMintFailed')
    }
  } catch (error) {
    console.error('[DocumentSummary] chat pairing failed:', error)
    notify.errorKey('canvas.mindMapDocumentSummary.chatMintFailed')
  }
}

onMounted(() => {
  if (featureEnabled.value) {
    void bootstrapSession()
  }
  const stopTab = eventBus.on('mindmap:doc_summary_tab', ({ tab }) => {
    if (DOC_SUMMARY_LITE_UI && tab === 'web') {
      liteEntry.value = 'web'
      activeTab.value = 'web'
      return
    }
    if (DOC_SUMMARY_LITE_UI && (tab === 'file' || tab === 'document' || tab === 'paste')) {
      liteEntry.value = 'doc'
      activeTab.value = tab === 'paste' ? 'paste' : 'file'
      return
    }
    if (tabs.value.some((item) => item.id === tab)) {
      activeTab.value = tab
    }
  })
  const stopVoice = eventBus.on('mindmap:doc_summary_voice_requested', ({ kind, text, url }) => {
    if (kind === 'web' && url) {
      liteEntry.value = 'web'
      activeTab.value = 'web'
      webUrl.value = url
    } else if (text) {
      liteEntry.value = 'doc'
      activeTab.value = DOC_SUMMARY_LITE_UI ? 'paste' : 'document'
      pastedText.value = text
    }
    void nextTick(() => {
      void handleGenerate()
    })
  })
  onUnmounted(stopTab)
  onUnmounted(stopVoice)
})

watch(featureEnabled, (enabled) => {
  if (enabled) {
    void bootstrapSession()
  }
})

onUnmounted(() => {
  if (filePreviewUrl.value) {
    URL.revokeObjectURL(filePreviewUrl.value)
  }
})

function handleClose(): void {
  emit('close')
}

async function closeIfGenerated(ok: boolean): Promise<void> {
  if (!ok) return
  await nextTick()
  handleClose()
}

async function generateAndShowDiagram(packageId?: number | null): Promise<boolean> {
  const ok = await generateFromPackage({
    packageId,
    diagramId: activeDiagramId.value,
    topicHint: diagramStore.effectiveTitle || undefined,
  })
  await closeIfGenerated(ok)
  return ok
}

function switchTab(tab: SummaryTab): void {
  activeTab.value = tab
}

function statusLabel(status: string): string {
  switch (status) {
    case 'completed':
      return t('canvas.mindMapDocumentSummary.statusReady')
    case 'failed':
      return t('canvas.mindMapDocumentSummary.statusFailed')
    case 'processing':
      return t(
        docSummaryLiteUi
          ? 'canvas.mindMapDocumentSummary.statusExtracting'
          : 'canvas.mindMapDocumentSummary.statusIndexing'
      )
    default:
      return t('canvas.mindMapDocumentSummary.statusPending')
  }
}

function startEditName(): void {
  if (collabActive.value) return
  nameDraft.value = linkedPackage.value?.name ?? ''
  editingName.value = true
}

async function commitName(): Promise<void> {
  if (collabActive.value) return
  editingName.value = false
  const id = activePackageId.value
  const name = nameDraft.value.trim()
  if (id === null || !name || name === linkedPackage.value?.name) return
  await updatePackage.mutateAsync({ packageId: id, name })
}

async function handleDeleteSource(documentId: number): Promise<void> {
  if (collabActive.value) {
    notify.warningKey('canvas.mindMapDocumentSummary.collabDisabled')
    return
  }
  const id = activePackageId.value
  if (id === null) return
  try {
    await deleteSource.mutateAsync({ packageId: id, documentId })
    watchedExtractDocId.value = null
    clearUploadedFile()
    pastedText.value = ''
    notify.successKey('canvas.mindMapDocumentSummary.sourceDeleted')
  } catch (error) {
    console.error('[DocumentSummary] delete source failed:', error)
  }
}

function openFilePicker(): void {
  fileInputRef.value?.click()
}

function clearUploadedFile(): void {
  if (filePreviewUrl.value) {
    URL.revokeObjectURL(filePreviewUrl.value)
  }
  uploadedFile.value = null
  uploadedFileName.value = ''
  filePreviewUrl.value = null
}

function handleFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!validateUploadFile(file)) return

  if (filePreviewUrl.value) {
    URL.revokeObjectURL(filePreviewUrl.value)
    filePreviewUrl.value = null
  }
  uploadedFile.value = file
  uploadedFileName.value = file.name
  pastedText.value = ''
  if (isImageUploadFile(file)) {
    filePreviewUrl.value = URL.createObjectURL(file)
  }
}

function openDocPicker(): void {
  fileInputRef.value?.click()
}

function openImagePicker(): void {
  fileInputRef.value?.click()
}

async function handleDocFileChange(event: Event): Promise<void> {
  handleFileChange(event)
}

function handleImageFileChange(event: Event): void {
  handleFileChange(event)
}

function clearImage(): void {
  clearUploadedFile()
}

async function ensureLitePackageId(): Promise<number> {
  if (activePackageId.value !== null) return activePackageId.value
  const pkg = await ensureSession()
  return pkg.id
}

/**
 * Ingest pending lite draft. Returns whether the source is ready for generate.
 * visionApplied: hand-drawn rebuild already replaced the canvas.
 */
async function ingestPendingLiteDraft(): Promise<{
  packageId: number
  ready: boolean
  visionApplied: boolean
}> {
  const kind = resolveLiteDraftKind({
    hasActiveSource: hasActiveSource.value,
    activeTab: activeTab.value,
    uploadedFile: uploadedFile.value,
    pastedText: pastedText.value,
    webUrl: webUrl.value,
  })
  const id = await ensureLitePackageId()

  if (kind === 'file' && uploadedFile.value) {
    const rawFile = uploadedFile.value
    const tryVision = isImageUploadFile(rawFile)
    const fileForVision = tryVision ? await prepareImageUploadFile(rawFile) : rawFile
    // Vision first: hand-drawn rebuild must not leave an orphan async extract source.
    if (tryVision) {
      const vision = await rebuildFromImageFile(fileForVision)
      if (vision.applied) {
        clearUploadedFile()
        return { packageId: id, ready: false, visionApplied: true }
      }
    }
    const uploaded = await uploadFile.mutateAsync({
      packageId: id,
      file: fileForVision,
    })
    clearUploadedFile()
    if (uploaded.status === 'processing' || uploaded.status === 'pending') {
      watchedExtractDocId.value = uploaded.id
      if (!suppressExtractWatchToasts.value) {
        notify.infoKey('canvas.mindMapDocumentSummary.extractStarted')
      }
      return { packageId: id, ready: false, visionApplied: false }
    }
    return {
      packageId: id,
      ready: isLiteSourceReadyStatus(uploaded.status),
      visionApplied: false,
    }
  }

  if (kind === 'paste') {
    const content = pastedText.value.trim()
    if (content.length > MAX_CONTENT_LENGTH) {
      notify.warningKey('canvas.mindMapDocumentSummary.pasteTooLong')
      throw new Error('paste_too_long')
    }
    const uploaded = await ingestText.mutateAsync({
      packageId: id,
      payload: { content, title: uploadedFileName.value.trim() || undefined },
    })
    pastedText.value = ''
    return {
      packageId: id,
      ready: isLiteSourceReadyStatus(uploaded.status),
      visionApplied: false,
    }
  }

  if (kind === 'web') {
    const url = webUrl.value.trim()
    if (urlRequiresBrowserFileExtract(url)) {
      notify.warningKey('canvas.mindMapDocumentSummary.webChromeExtensionHint')
      throw new Error('browser_file_extract')
    }
    notify.infoKey('canvas.mindMapDocumentSummary.webFetchStarted')
    const uploaded = await ingestWebUrl.mutateAsync({ packageId: id, payload: { page_url: url } })
    webUrl.value = ''
    return {
      packageId: id,
      ready: isLiteSourceReadyStatus(uploaded.status),
      visionApplied: false,
    }
  }

  return { packageId: id, ready: isSourceReady.value, visionApplied: false }
}

async function handleAddToCorpus(): Promise<void> {
  if (collabActive.value) {
    notify.warningKey('canvas.mindMapDocumentSummary.collabDisabled')
    return
  }
  if (docSummaryLiteUi) return

  isAdding.value = true
  try {
    let id = activePackageId.value
    if (id === null) {
      const pkg = await ensureSession()
      id = pkg.id
    }

    if (activeTab.value === 'document') {
      if (uploadedFile.value) {
        await uploadFile.mutateAsync({ packageId: id, file: uploadedFile.value })
        clearUploadedFile()
      } else {
        const content = pastedText.value.trim()
        if (!content) {
          notify.warningKey('canvas.mindMapDocumentSummary.emptyDocument')
          return
        }
        if (content.length > MAX_CONTENT_LENGTH) {
          notify.warningKey('canvas.mindMapDocumentSummary.pasteTooLong')
          return
        }
        await ingestText.mutateAsync({
          packageId: id,
          payload: { content, title: uploadedFileName.value.trim() || undefined },
        })
        pastedText.value = ''
      }
    } else if (activeTab.value === 'image' && uploadedFile.value) {
      const fileForVision = await prepareImageUploadFile(uploadedFile.value)
      const vision = await rebuildFromImageFile(fileForVision)
      if (vision.applied) {
        clearUploadedFile()
        handleClose()
        return
      }
      await uploadFile.mutateAsync({ packageId: id, file: fileForVision })
      clearUploadedFile()
    } else if (activeTab.value === 'web') {
      const url = webUrl.value.trim()
      if (!url) {
        notify.warningKey('canvas.mindMapDocumentSummary.emptyUrl')
        return
      }
      if (urlRequiresBrowserFileExtract(url)) {
        notify.warningKey('canvas.mindMapDocumentSummary.webChromeExtensionHint')
        return
      }
      await ingestWebUrl.mutateAsync({ packageId: id, payload: { page_url: url } })
      webUrl.value = ''
    } else {
      return
    }
    notify.successKey('canvas.mindMapDocumentSummary.ingestSuccess')
  } catch (error) {
    console.error('[DocumentSummary] ingest failed:', error)
  } finally {
    isAdding.value = false
  }
}

async function waitUntilLiteSourceReady(): Promise<boolean> {
  const waitResult = await waitForDocSummarySourceReady({
    detailQuery,
    documents,
  })
  if (waitResult === 'failed') {
    notify.errorKey('canvas.mindMapDocumentSummary.extractFailed')
    return false
  }
  if (waitResult === 'timeout') {
    notify.errorKey('canvas.mindMapDocumentSummary.generateFailed')
    return false
  }
  if (sourceExceedsModelInput.value) {
    notify.errorKey('canvas.mindMapDocumentSummary.extractTooLongForModel')
    return false
  }
  return true
}

async function handleLiteSaveAndGenerate(): Promise<void> {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  if (generateBusy.value || sessionStarting.value || isSourceProcessing.value) {
    return
  }

  pipelineBusy.value = true
  let packageId = activePackageId.value
  if (isSourceReady.value && packageId !== null && !hasPendingLiteDraft.value) {
    try {
      await generateAndShowDiagram(packageId)
    } finally {
      pipelineBusy.value = false
    }
    return
  }

  if (!hasPendingLiteDraft.value) {
    pipelineBusy.value = false
    notify.warningKey('canvas.mindMapDocumentSummary.generateNoCorpusLite')
    return
  }

  isAdding.value = true
  suppressExtractWatchToasts.value = true
  try {
    const ingest = await ingestPendingLiteDraft()
    packageId = ingest.packageId
    if (ingest.visionApplied) {
      await closeIfGenerated(true)
      return
    }

    if (!ingest.ready && !(await waitUntilLiteSourceReady())) {
      return
    }

    await generateAndShowDiagram(packageId)
  } catch (error) {
    if (
      error instanceof Error &&
      (error.message === 'paste_too_long' || error.message === 'browser_file_extract')
    ) {
      return
    }
    console.error('[DocumentSummary] lite save-and-generate failed:', error)
  } finally {
    isAdding.value = false
    suppressExtractWatchToasts.value = false
    pipelineBusy.value = false
  }
}

async function handleGenerate(): Promise<void> {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  if (docSummaryLiteUi) {
    await handleLiteSaveAndGenerate()
    return
  }
  if (!canGenerate.value) return
  pipelineBusy.value = true
  try {
    await generateAndShowDiagram(activePackageId.value)
  } finally {
    pipelineBusy.value = false
  }
}

const webNeedsBrowserExtract = computed(() => urlRequiresBrowserFileExtract(webUrl.value))

const canAdd = computed(() => {
  if (docSummaryLiteUi) return false
  if (collabActive.value || isAdding.value || sessionStarting.value) return false
  if (activeTab.value === 'chat') return false
  if (activeTab.value === 'document') {
    return pastedText.value.trim().length > 0 || uploadedFile.value !== null
  }
  if (activeTab.value === 'image') {
    return uploadedFile.value !== null
  }
  if (activeTab.value === 'web') {
    return webUrl.value.trim().length > 0
  }
  return false
})

const liteSourceBound = computed(
  () =>
    docSummaryLiteUi &&
    hasActiveSource.value &&
    (activeTab.value === 'file' || activeTab.value === 'paste' || activeTab.value === 'web')
)

const glassHeroVariant = computed<'doc' | 'web' | 'chat'>(() => {
  if (activeTab.value === 'web') return 'web'
  if (activeTab.value === 'chat') return 'chat'
  return 'doc'
})
</script>

<template>
  <aside
    class="mind-map-side-rail-panel mind-map-document-summary-panel pointer-events-auto w-80"
    :class="docSummaryLiteUi ? `ai-gen-shell ai-gen-shell--${glassHeroVariant}` : undefined"
    :aria-label="t('canvas.mindMapSideToolbar.documentSummary')"
  >
    <AiGenerateGlassHero
      v-if="docSummaryLiteUi"
      :variant="glassHeroVariant"
      @close="handleClose"
    />
    <MindMapSidePanelHeader
      v-else
      :title="t('canvas.mindMapSideToolbar.documentSummary')"
      :intro="featureEnabled ? t('canvas.mindMapDocumentSummary.intro') : undefined"
      @close="handleClose"
    />

    <div
      v-if="featureEnabled && !docSummaryLiteUi"
      class="shrink-0 border-b border-slate-100 px-3 py-2"
    />

    <div
      v-if="!featureEnabled"
      class="flex flex-1 flex-col items-center justify-center gap-2 px-6 text-center"
    >
      <p class="text-sm font-medium text-slate-600">
        <I18nText k="canvas.mindMapDocumentSummary.featureDisabledTitle" />
      </p>
      <p class="text-xs leading-relaxed text-slate-400">
        <I18nText k="canvas.mindMapDocumentSummary.featureDisabledHint" />
      </p>
    </div>

    <template v-else>
      <div
        v-if="sessionStarting"
        class="flex items-center justify-center gap-2 border-b border-slate-100 px-3 py-2 text-xs text-slate-500"
      >
        <Loader2
          class="h-3.5 w-3.5 animate-spin"
          :stroke-width="2"
        />
        …
      </div>

      <div
        v-if="!activeDiagramId && !docSummaryLiteUi"
        class="border-b border-amber-100 bg-amber-50 px-3 py-2 text-[11px] leading-relaxed text-amber-800"
      >
        <I18nText k="canvas.mindMapDocumentSummary.saveDiagramHint" />
      </div>

      <!-- Corpus header (full RAG mode only) -->
      <div
        v-if="!docSummaryLiteUi"
        class="mx-3 mt-2 shrink-0 rounded-xl border border-slate-100 bg-slate-50/80"
      >
        <button
          type="button"
          class="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left"
          @click="corpusExpanded = !corpusExpanded"
        >
          <div class="min-w-0 flex-1">
            <div
              v-if="!editingName"
              class="truncate text-xs font-semibold text-slate-800"
              @click.stop="startEditName"
            >
              <template v-if="linkedPackage?.name">{{ linkedPackage?.name }}</template><I18nText
                v-else
                k="canvas.mindMapDocumentSummary.noPackageYet"
              />
            </div>
            <input
              v-else
              v-model="nameDraft"
              type="text"
              class="w-full rounded border border-blue-300 bg-white px-2 py-1 text-xs"
              @blur="commitName"
              @keyup.enter="commitName"
              @click.stop
            />
            <div class="mt-1 flex items-center gap-1.5 text-[10px] text-slate-500">
              <span
                class="inline-block h-1.5 w-1.5 rounded-full"
                :class="completedCount > 0 ? 'bg-emerald-500' : 'bg-slate-300'"
              />
              <I18nText
                k="canvas.mindMapDocumentSummary.corpusStatus"
                :params="{
                  completed: completedCount,
                  total: documents.length,
                }"
              />
              <Loader2
                v-if="isIndexing"
                class="h-3 w-3 animate-spin text-blue-500"
                :stroke-width="2"
              />
            </div>
          </div>
          <component
            :is="corpusExpanded ? ChevronUp : ChevronDown"
            class="h-4 w-4 shrink-0 text-slate-400"
            :stroke-width="2"
          />
        </button>

        <div
          v-if="corpusExpanded"
          class="max-h-28 overflow-y-auto border-t border-slate-100 px-2 py-2"
        >
          <p
            v-if="documents.length === 0"
            class="px-1 py-1 text-[11px] text-slate-400"
          >
            <I18nText k="canvas.mindMapDocumentSummary.noSources" />
          </p>
          <div
            v-for="doc in documents"
            :key="doc.id"
            class="group flex items-center gap-2 rounded-lg px-1.5 py-1.5 hover:bg-white"
          >
            <FileText
              class="h-3.5 w-3.5 shrink-0 text-slate-400"
              :stroke-width="2"
            />
            <div class="min-w-0 flex-1">
              <p class="truncate text-[11px] font-medium text-slate-700">
                {{ doc.file_name }}
              </p>
              <p
                class="text-[10px]"
                :class="{
                  'text-emerald-600': doc.status === 'completed',
                  'text-rose-500': doc.status === 'failed',
                  'text-blue-500': doc.status !== 'completed' && doc.status !== 'failed',
                }"
              >
                {{ statusLabel(doc.status) }}
              </p>
            </div>
            <button
              type="button"
              class="shrink-0 text-slate-300 opacity-0 transition-opacity hover:text-rose-500 group-hover:opacity-100"
              :aria-label="t('common.delete')"
              @click="handleDeleteSource(doc.id)"
            >
              <Trash2
                class="h-3 w-3"
                :stroke-width="2"
              />
            </button>
          </div>
        </div>
      </div>

      <!-- Lite: single source card (md) with delete — replaces upload zone -->
      <div
        v-if="docSummaryLiteUi && hasActiveSource && activeSource"
        class="doc-summary-source-card mx-3 mt-3 shrink-0"
        :class="{
          'doc-summary-source-card--processing': isSourceProcessing,
          'doc-summary-source-card--ready': isSourceReady,
          'doc-summary-source-card--failed': isSourceFailed,
        }"
      >
        <div class="flex items-start gap-2.5">
          <div class="doc-summary-source-icon shrink-0">
            <span class="doc-summary-md-badge">.md</span>
          </div>
          <div class="min-w-0 flex-1">
            <p
              class="doc-summary-md-name truncate"
              :title="markdownDisplayName"
            >
              {{ markdownDisplayName }}
            </p>
            <p
              v-if="showOriginalSource"
              class="mt-0.5 truncate text-[11px] text-(--swiss-muted,#78716c)"
              :title="originalSourceLabel || undefined"
            >
              <I18nText
                k="canvas.mindMapDocumentSummary.fromSource"
                :params="{ name: originalSourceLabel }"
              />
            </p>
            <p
              v-if="isSourceProcessing"
              class="mt-1.5 text-[11px] text-(--swiss-geek-cyan-ui,#0e7490)"
            >
              {{ extractStageText }}
              <span class="tabular-nums"> · {{ extractPercent }}%</span>
            </p>
            <p
              v-else-if="isSourceReady"
              class="mt-1.5 text-[11px] text-(--swiss-geek-teal-ui,#0f766e)"
            >
              <I18nText k="canvas.mindMapDocumentSummary.statusReady" />
            </p>
            <p
              v-else-if="isSourceFailed"
              class="mt-1.5 text-[11px] text-(--swiss-geek-red-ui,#e30613)"
            >
              <template v-if="activeSource.error_message">{{
                activeSource.error_message
              }}</template><I18nText
                v-else
                k="canvas.mindMapDocumentSummary.statusFailed"
              />
            </p>
          </div>
          <button
            type="button"
            class="doc-summary-delete-btn shrink-0"
            :disabled="
              isDeletingSource || collabActive || isAdding || isGenerating || isSourceProcessing
            "
            :aria-label="t('common.delete')"
            :title="t('canvas.mindMapDocumentSummary.deleteSource')"
            @click="handleDeleteSource(activeSource.id)"
          >
            <Trash2
              class="h-3.5 w-3.5"
              :stroke-width="2"
            />
          </button>
        </div>
        <ElProgress
          v-if="isSourceProcessing"
          class="doc-summary-progress mt-2.5"
          :percentage="extractPercent"
          :stroke-width="3"
          :show-text="false"
          color="var(--swiss-geek-cyan-ui, #0e7490)"
        />
      </div>

      <div
        v-if="tabs.length"
        class="doc-summary-tab-strip mx-3 mt-3 shrink-0"
      >
        <button
          v-for="tab in tabs"
          :key="tab.id"
          type="button"
          class="doc-summary-tab"
          :class="{ 'doc-summary-tab--active': activeTab === tab.id }"
          @click="switchTab(tab.id)"
        >
          <I18nText :k="tab.labelKey" />
        </button>
      </div>

      <div class="flex min-h-0 flex-1 flex-col overflow-hidden px-3 py-3">
        <!-- Lite: upload zone only when no source yet -->
        <div
          v-if="docSummaryLiteUi && activeTab === 'file' && !hasActiveSource"
          class="doc-summary-fill-stage"
        >
          <div
            v-if="hasPendingUpload"
            class="doc-summary-source-card"
          >
            <div class="flex items-start gap-2.5">
              <div
                v-if="filePreviewUrl"
                class="doc-summary-pending-thumb shrink-0 overflow-hidden"
              >
                <img
                  :src="filePreviewUrl"
                  alt=""
                  class="h-full w-full object-cover"
                />
              </div>
              <div
                v-else
                class="doc-summary-source-icon shrink-0"
              >
                <FileText
                  class="h-4 w-4"
                  :stroke-width="2"
                />
              </div>
              <div class="min-w-0 flex-1">
                <p
                  class="doc-summary-md-name truncate"
                  :title="uploadedFileName"
                >
                  {{ uploadedFileName }}
                </p>
                <p
                  v-if="pendingUploadSizeLabel"
                  class="mt-0.5 text-[11px] text-(--swiss-muted,#78716c)"
                >
                  {{ pendingUploadSizeLabel }}
                </p>
              </div>
              <button
                type="button"
                class="doc-summary-delete-btn shrink-0"
                :disabled="isAdding || isGenerating || collabActive"
                :aria-label="t('common.delete')"
                :title="t('common.delete')"
                @click="clearUploadedFile"
              >
                <X
                  class="h-3.5 w-3.5"
                  :stroke-width="2"
                />
              </button>
            </div>
          </div>
          <template v-else>
            <button
              type="button"
              class="doc-summary-upload-box doc-summary-upload-box--fill"
              @click="openFilePicker"
            >
              <Upload
                class="mb-2 h-5 w-5 text-(--swiss-subtle,#a8a29e)"
                :stroke-width="1.75"
              />
              <span class="text-sm font-medium text-(--swiss-ink,#1c1917)">
                <I18nText k="canvas.mindMapDocumentSummary.uploadFileHint" />
              </span>
              <span class="mt-1 text-[11px] leading-relaxed text-(--swiss-muted,#78716c)">
                <I18nText k="canvas.mindMapDocumentSummary.uploadFileSubhint" />
              </span>
            </button>
          </template>
          <input
            ref="fileInputRef"
            type="file"
            class="hidden"
            :accept="DOC_SUMMARY_UPLOAD_ACCEPT"
            @change="handleFileChange"
          />
        </div>

        <div
          v-else-if="docSummaryLiteUi && activeTab === 'paste' && !hasActiveSource"
          class="doc-summary-fill-stage"
        >
          <textarea
            v-model="pastedText"
            class="doc-summary-textarea doc-summary-textarea--fill w-full resize-none rounded-xl border border-(--swiss-border,#e7e5e4) bg-white px-3 py-2.5 text-sm leading-relaxed text-(--swiss-ink,#1c1917) placeholder:text-(--swiss-subtle,#a8a29e) focus:border-(--swiss-border-strong,#d6d3d1) focus:outline-none focus:ring-2 focus:ring-(--swiss-geek-cyan-soft,#ecfeff)"
            :placeholder="t('canvas.mindMapDocumentSummary.pastePlaceholder')"
          />
        </div>

        <div
          v-else-if="liteSourceBound"
          class="flex flex-1 flex-col justify-center px-1 py-6 text-center"
        >
          <p class="text-[11px] leading-relaxed text-(--swiss-muted,#78716c)">
            <I18nText
              v-if="isSourceFailed"
              k="canvas.mindMapDocumentSummary.deleteToRetry"
            /><I18nText
              v-else
              k="canvas.mindMapDocumentSummary.sourceBoundHint"
            />
          </p>
        </div>

        <!-- Document (legacy) -->
        <div
          v-else-if="activeTab === 'document'"
          class="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto"
        >
          <button
            type="button"
            class="doc-summary-upload-box"
            @click="openDocPicker"
          >
            <Upload
              class="mb-2 h-5 w-5 text-slate-400"
              :stroke-width="1.75"
            />
            <span class="text-sm font-medium text-slate-700">
              <I18nText k="canvas.mindMapDocumentSummary.uploadDocHint" />
            </span>
            <span
              v-if="uploadedFileName"
              class="mt-2 max-w-full truncate text-xs font-medium text-blue-600"
            >
              {{ uploadedFileName }}
            </span>
          </button>
          <input
            ref="fileInputRef"
            type="file"
            class="hidden"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            @change="handleDocFileChange"
          />
          <textarea
            v-model="pastedText"
            class="doc-summary-textarea w-full resize-none rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm leading-relaxed text-slate-800 placeholder:text-slate-400 focus:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-100"
            :placeholder="t('canvas.mindMapDocumentSummary.pastePlaceholder')"
            rows="4"
          />
        </div>

        <!-- Image (legacy) -->
        <div
          v-else-if="activeTab === 'image'"
          class="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto"
        >
          <button
            v-if="!filePreviewUrl"
            type="button"
            class="doc-summary-upload-box"
            @click="openImagePicker"
          >
            <Upload
              class="mb-2 h-5 w-5 text-slate-400"
              :stroke-width="1.75"
            />
            <span class="text-sm font-medium text-slate-700">
              <I18nText k="canvas.mindMapDocumentSummary.uploadImageHint" />
            </span>
          </button>
          <div
            v-else
            class="relative overflow-hidden rounded-xl border border-slate-200 bg-slate-50"
          >
            <img
              :src="filePreviewUrl"
              alt=""
              class="max-h-32 w-full object-contain"
            />
            <button
              type="button"
              class="absolute right-2 top-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-white/90 text-slate-500 shadow-sm"
              @click="clearImage"
            >
              <X
                class="h-3.5 w-3.5"
                :stroke-width="2"
              />
            </button>
          </div>
          <input
            ref="fileInputRef"
            type="file"
            class="hidden"
            accept="image/jpeg,image/png,.jpg,.jpeg,.png"
            @change="handleImageFileChange"
          />
        </div>

        <!-- Web link — paste URL, server crawls page text → markdown -->
        <div
          v-else-if="activeTab === 'web'"
          class="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto"
        >
          <div class="relative">
            <Link2
              class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-(--swiss-subtle,#a8a29e)"
              :stroke-width="2"
            />
            <input
              v-model="webUrl"
              type="url"
              inputmode="url"
              autocomplete="url"
              class="w-full rounded-xl border border-(--swiss-border,#e7e5e4) bg-white py-2.5 pl-9 pr-3 text-sm text-(--swiss-ink,#1c1917) placeholder:text-(--swiss-subtle,#a8a29e) focus:border-(--swiss-border-strong,#d6d3d1) focus:outline-none focus:ring-2 focus:ring-(--swiss-geek-cyan-soft,#ecfeff)"
              :placeholder="t('canvas.mindMapDocumentSummary.webUrlPlaceholder')"
              :disabled="isAdding || collabActive"
            />
          </div>
          <p class="text-[11px] leading-relaxed text-(--swiss-muted,#78716c)">
            <I18nText
              :k="
                docSummaryLiteUi
                  ? 'canvas.mindMapDocumentSummary.webLinkHintLite'
                  : 'canvas.mindMapDocumentSummary.webLinkHint'
              "
            />
          </p>
          <p
            v-if="docSummaryLiteUi || webNeedsBrowserExtract"
            class="text-[11px] leading-relaxed text-(--swiss-muted,#78716c)"
          >
            <I18nText k="canvas.mindMapDocumentSummary.webChromeExtensionHint" />
            <router-link
              v-if="canUseChromeExtension && !browserPluginInstalled"
              to="/browser-plugin"
              class="ml-1 font-medium text-(--swiss-ink,#1c1917) underline decoration-(--swiss-border-strong,#d6d3d1) underline-offset-2 hover:decoration-(--swiss-ink,#1c1917)"
            >
              <I18nText k="canvas.mindMapDocumentSummary.webChromeExtensionLink" />
            </router-link>
          </p>
        </div>

        <!-- Chat -->
        <div
          v-else-if="activeTab === 'chat'"
          class="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto"
        >
          <p class="text-[11px] leading-relaxed text-slate-500">
            <I18nText
              :k="
                docSummaryLiteUi
                  ? 'canvas.mindMapDocumentSummary.chatIntroLite'
                  : 'canvas.mindMapDocumentSummary.chatIntro'
              "
            />
          </p>
          <a
            :href="fileReaderDownloadUrl"
            class="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs font-medium text-blue-700 hover:bg-blue-50"
          >
            <Download
              class="h-4 w-4"
              :stroke-width="2"
            />
            <I18nText k="canvas.mindMapDocumentSummary.downloadReader" />
          </a>
          <div
            class="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-4 text-center"
          >
            <MessageSquare
              class="mx-auto mb-2 h-5 w-5 text-slate-400"
              :stroke-width="1.75"
            />
            <p class="text-xs font-medium text-slate-600">
              <I18nText k="canvas.mindMapDocumentSummary.pairingCode" />
            </p>
            <p
              v-if="pairingCode"
              class="mt-2 font-mono text-2xl font-bold tracking-[0.3em] text-slate-800"
            >
              {{ pairingCode }}
            </p>
            <p
              v-else-if="isMinting"
              class="mt-2 text-xs text-slate-400"
            >
              …
            </p>
            <p
              v-if="pairingCode"
              class="mt-1 text-[10px] text-slate-400"
            >
              <I18nText
                k="canvas.mindMapDocumentSummary.pairingExpires"
                :params="{ minutes: pairingMinutes }"
              />
            </p>
            <p
              v-if="handoffStatus === 'waiting'"
              class="mt-2 text-[11px] text-blue-600"
            >
              <I18nText k="canvas.mindMapDocumentSummary.chatWaiting" />
            </p>
            <p
              v-else-if="handoffStatus === 'received'"
              class="mt-2 text-[11px] font-medium text-emerald-600 animate-pulse"
            >
              <I18nText
                :k="
                  docSummaryLiteUi
                    ? 'canvas.mindMapDocumentSummary.chatReceivedLite'
                    : 'canvas.mindMapDocumentSummary.chatReceived'
                "
              />
            </p>
            <p
              v-else-if="handoffStatus === 'indexing'"
              class="mt-2 text-[11px] text-blue-600"
            >
              <I18nText
                :k="
                  docSummaryLiteUi
                    ? 'canvas.mindMapDocumentSummary.statusExtracting'
                    : 'canvas.mindMapDocumentSummary.chatIndexing'
                "
              />
            </p>
            <p
              v-else-if="handoffStatus === 'done'"
              class="mt-2 text-[11px] text-emerald-600"
            >
              <I18nText
                :k="
                  docSummaryLiteUi
                    ? 'canvas.mindMapDocumentSummary.chatDoneLite'
                    : 'canvas.mindMapDocumentSummary.chatDone'
                "
              />
            </p>
            <p
              v-else-if="handoffStatus === 'failed'"
              class="mt-2 text-[11px] text-rose-500"
            >
              <I18nText k="canvas.mindMapDocumentSummary.chatHandoffFailed" />
            </p>
            <p
              v-else-if="handoffStatus === 'expired'"
              class="mt-2 text-[11px] text-rose-500"
            >
              <I18nText k="canvas.mindMapDocumentSummary.chatExpired" />
            </p>
            <button
              v-if="!pairingCode && handoffStatus !== 'done'"
              type="button"
              class="mt-3 rounded-lg bg-blue-600 px-3 py-1.5 text-[11px] font-medium text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="isMinting || collabActive"
              @click="startChatPairing()"
            >
              <template v-if="isMinting">{{ '…' }}</template><I18nText
                v-else
                k="canvas.mindMapDocumentSummary.startPairingCode"
              />
            </button>
            <button
              v-if="handoffStatus === 'expired' || handoffStatus === 'failed' || mintError"
              type="button"
              class="mt-2 text-[11px] font-medium text-blue-600 hover:underline"
              :disabled="isMinting || collabActive"
              @click="startChatPairing()"
            >
              <I18nText k="canvas.mindMapDocumentSummary.refreshPairingCode" />
            </button>
          </div>
        </div>

        <button
          v-if="!docSummaryLiteUi && activeTab !== 'chat'"
          type="button"
          class="doc-summary-add-btn mt-3 w-full shrink-0"
          :disabled="!canAdd"
          @click="handleAddToCorpus"
        >
          <I18nText k="canvas.mindMapDocumentSummary.addToCorpus" />
        </button>
      </div>

      <div
        class="doc-summary-generate-bar shrink-0 border-t border-(--swiss-border,#e7e5e4) px-3 py-3"
        @click.capture="aiBlockedByCollab && notifyCollabGuestAiBlocked()"
      >
        <AiBusyGenerateButton
          :busy="generateBusy"
          :disabled="!canGenerate"
          :label="
            generateBusy
              ? t('canvas.toolbar.aiGenerating')
              : t('canvas.mindMapDocumentSummary.generateButton')
          "
          :title="aiBlockedByCollab ? t('canvas.toolbar.collabAiBlocked') : undefined"
          :block="false"
          @click="handleGenerate"
        />
      </div>
    </template>
  </aside>
</template>

<style scoped>
.doc-summary-source-card {
  padding: 12px 12px 11px;
  border: 1px solid var(--swiss-border, #e7e5e4);
  border-radius: 12px;
  background: var(--swiss-inset, #fafaf9);
}

.doc-summary-source-card--processing {
  border-color: color-mix(
    in srgb,
    var(--swiss-geek-cyan-ui, #0e7490) 28%,
    var(--swiss-border, #e7e5e4)
  );
  background: var(--swiss-geek-cyan-soft, #ecfeff);
}

.doc-summary-source-card--ready {
  border-color: color-mix(
    in srgb,
    var(--swiss-geek-teal-ui, #0f766e) 24%,
    var(--swiss-border, #e7e5e4)
  );
  background: var(--swiss-geek-teal-soft, #f0fdfa);
}

.doc-summary-source-card--failed {
  border-color: color-mix(
    in srgb,
    var(--swiss-geek-red-ui, #e30613) 24%,
    var(--swiss-border, #e7e5e4)
  );
  background: var(--swiss-geek-red-soft, #fef2f2);
}

.doc-summary-source-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border: 1px solid var(--swiss-border, #e7e5e4);
  border-radius: 8px;
  background: var(--swiss-surface, #ffffff);
  color: var(--swiss-body, #44403c);
}

.doc-summary-pending-thumb {
  width: 36px;
  height: 36px;
  border: 1px solid var(--swiss-border, #e7e5e4);
  border-radius: 8px;
  background: var(--swiss-surface, #ffffff);
}

.doc-summary-md-badge {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: var(--swiss-geek-teal-ui, #0f766e);
}

.doc-summary-md-name {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--swiss-ink, #1c1917);
}

.doc-summary-delete-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--swiss-subtle, #a8a29e);
  cursor: pointer;
  transition:
    color 0.15s ease,
    background 0.15s ease,
    border-color 0.15s ease;
}

.doc-summary-delete-btn:hover:not(:disabled) {
  color: var(--swiss-geek-red-ui, #e30613);
  background: var(--swiss-geek-red-soft, #fef2f2);
  border-color: color-mix(in srgb, var(--swiss-geek-red-ui, #e30613) 18%, transparent);
}

.doc-summary-delete-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.doc-summary-progress :deep(.el-progress-bar__outer) {
  background: color-mix(in srgb, var(--swiss-geek-cyan-ui, #0e7490) 12%, white);
}

.doc-summary-tab-strip {
  display: flex;
  gap: 4px;
  padding: 3px;
  overflow-x: auto;
  border: 1px solid var(--swiss-border, #e7e5e4);
  border-radius: 10px;
  background: var(--swiss-inset, #fafaf9);
  scrollbar-width: thin;
}

.doc-summary-tab {
  flex: 1 0 auto;
  min-width: 0;
  padding: 7px 8px;
  border: none;
  border-radius: 7px;
  background: transparent;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--swiss-muted, #78716c);
  cursor: pointer;
  white-space: nowrap;
  transition:
    background 0.15s ease,
    color 0.15s ease;
}

.doc-summary-tab--active {
  background: var(--swiss-surface, #ffffff);
  color: var(--swiss-ink, #1c1917);
  box-shadow: 0 1px 2px rgb(28 25 23 / 0.06);
}

.doc-summary-fill-stage {
  display: flex;
  flex: 1 1 auto;
  min-height: 0;
  height: 100%;
  flex-direction: column;
}

.doc-summary-upload-box--fill,
.doc-summary-textarea--fill {
  flex: 1 1 auto;
  min-height: 0;
  height: 100%;
}

.doc-summary-upload-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 100px;
  padding: 14px;
  border: 1px dashed var(--swiss-border-strong, #d6d3d1);
  border-radius: 12px;
  background: var(--swiss-inset, #fafaf9);
  text-align: center;
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    background 0.15s ease;
}

.doc-summary-upload-box:hover {
  border-color: var(--swiss-geek-cyan-ui, #0e7490);
  background: var(--swiss-geek-cyan-soft, #ecfeff);
}

.doc-summary-textarea {
  min-height: 88px;
}

.doc-summary-add-btn {
  padding: 9px 14px;
  border: 1px solid var(--swiss-border-strong, #d6d3d1);
  border-radius: 10px;
  background: var(--swiss-surface, #ffffff);
  font-size: 13px;
  font-weight: 500;
  color: var(--swiss-body, #44403c);
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    background 0.15s ease;
}

.doc-summary-add-btn:hover:not(:disabled) {
  border-color: var(--swiss-body, #44403c);
  background: var(--swiss-hover, #f5f5f4);
}

.doc-summary-add-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.doc-summary-generate-bar {
  display: flex;
  justify-content: flex-end;
}
</style>

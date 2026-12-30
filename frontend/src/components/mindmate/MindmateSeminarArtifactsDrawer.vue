<script setup lang="ts">
/**
 * Seminar artifact sidebar: documents, diagrams, and files produced in the seminar.
 * Shared-folder uploads that were never sent in the chat stay under Resources.
 */
import { computed, ref, watch } from 'vue'

import { ElButton, ElDropdown, ElDropdownItem, ElDropdownMenu, ElMessageBox } from 'element-plus'

import { ChevronDown, ExternalLink, FileText, MoreHorizontal, Quote, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import MindmateSeminarSummaryCard from '@/components/mindmate/MindmateSeminarSummaryCard.vue'
import ShowcaseInlineDiagramPreview from '@/components/showcase/ShowcaseInlineDiagramPreview.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  applySeminarFileRename,
  bumpSeminarFolderReload,
  citeSeminarFile,
  closeSeminarDoc,
  dropSeminarServerArtifact,
  openSeminarDoc,
  seminarDiagramDocId,
  seminarFileDocId,
  seminarServerArtifacts,
  seminarSpectator,
  seminarTranscriptDiagrams,
  seminarTranscriptDocuments,
  upsertSeminarServerArtifact,
} from '@/composables/mindmate/mindmateSeminarChrome'
import type { MindmateSeminarMessage } from '@/composables/mindmate/useMindmateSeminar'
import { useAuthStore, useSavedDiagramsStore } from '@/stores'
import { formatInBeijing } from '@/utils/beijingClock'
import {
  type SeminarDiagramArtifact,
  type SeminarDocumentArtifact,
  collectSeminarDiagramArtifacts,
  collectSeminarDocumentArtifacts,
  mergeSeminarDiagramArtifacts,
  mergeSeminarDocumentArtifacts,
  seminarDiagramCanvasId,
  seminarDiagramSaveTarget,
} from '@/utils/mindmateSeminarArtifacts'
import { type SeminarSummaryCardModel, emptySeminarSummary } from '@/utils/mindmateSeminarCards'
import {
  collabDiagramSaveFailureKey,
  peekSharedCanvasDiagramPreview,
  saveCollabDiagramToLibrary,
  saveSharedCanvasDiagram,
} from '@/utils/mindmateSeminarDiagramLibrary'
import {
  type SeminarBackgroundFile,
  deleteSeminarBackgroundFile,
  pinSeminarBackgroundFile,
  promptSeminarBackgroundRename,
  readSeminarFaceChatText,
  rememberSeminarBackgroundFile,
  renameSeminarBackgroundFile,
  seminarFileFailureMessage,
} from '@/utils/mindmateSeminarFolder'
import {
  faceChatRecordName,
  faceChatSummaryText,
  isSeminarFaceChatFile,
} from '@/utils/seminarFaceChatDocument'

const props = withDefaults(
  defineProps<{
    sessionId: string
    messages: MindmateSeminarMessage[]
    /** Hide chrome when mounted inside the seminar task pane. */
    embedded?: boolean
  }>(),
  {
    embedded: false,
  }
)

const emit = defineEmits<{
  (e: 'close'): void
}>()

const { t, promptLanguage } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()
const savedDiagrams = useSavedDiagramsStore()
const savingId = ref('')
const savedIds = ref<string[]>([])
const openSections = ref({ files: true, diagrams: true, transcripts: true })

const brokenThumbs = ref<string[]>([])

watch(
  () => props.sessionId,
  () => {
    brokenThumbs.value = []
  }
)

const diagrams = computed(() => {
  const shelved: SeminarDiagramArtifact[] = seminarServerArtifacts.value.flatMap((file) => {
    const diagramId = (file.diagramId || '').trim().toLowerCase()
    if (!diagramId) {
      return []
    }
    return [
      {
        previewId: diagramId,
        label: file.filename,
        messageId: file.sourceMessageId,
        imagePath: '',
        diagramId,
      },
    ]
  })
  const extras = [
    ...seminarTranscriptDiagrams.value,
    ...collectSeminarDiagramArtifacts(props.messages),
  ]
  return mergeSeminarDiagramArtifacts(shelved, extras)
})
const documents = computed(() => {
  const archived = seminarServerArtifacts.value
    .filter((file) => !file.diagramId && !isSeminarFaceChatFile(file))
    .map((file) => ({
      id: `artifact:${file.id}`,
      title: file.filename,
      url: '',
      messageId: file.sourceMessageId,
      backgroundFileId: file.id,
    }))
  const extras = [
    ...seminarTranscriptDocuments.value,
    ...collectSeminarDocumentArtifacts(props.messages),
  ]
  return mergeSeminarDocumentArtifacts(archived, extras)
})

const transcriptFiles = computed(() =>
  seminarServerArtifacts.value.filter((file) => isSeminarFaceChatFile(file))
)
const transcriptCards = ref<SeminarSummaryCardModel[]>([])

function artifactCard(file: SeminarBackgroundFile, markdown = ''): SeminarSummaryCardModel {
  const model = emptySeminarSummary(t('mindmate.faceChat.scope'))
  model.topic = faceChatRecordName(file.filename, t('mindmate.faceChat.notesTitle'))
  model.fileId = file.id
  model.startedAt = file.createdAt
  model.timeRange = formatInBeijing(file.createdAt, undefined, {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
  model.body = faceChatSummaryText(markdown)
  model.structured = false
  model.author = file.uploaderName
  return model
}

watch(
  transcriptFiles,
  (files) => {
    transcriptCards.value = files.map((file) => artifactCard(file))
    const sessionId = props.sessionId.trim()
    if (!sessionId) return
    void Promise.all(
      files.map(async (file) => {
        try {
          const markdown = await readSeminarFaceChatText(sessionId, file.id)
          return artifactCard(file, markdown)
        } catch {
          return artifactCard(file)
        }
      })
    ).then((cards) => {
      transcriptCards.value = cards
    })
  },
  { immediate: true }
)

function diagramLabel(label: string): string {
  return label || t('mindmate.artifacts.diagramFallback')
}

function thumbBroken(previewId: string): boolean {
  return brokenThumbs.value.includes(previewId)
}

function onThumbError(previewId: string): void {
  if (thumbBroken(previewId)) {
    return
  }
  brokenThumbs.value = [...brokenThumbs.value, previewId]
}

function isSaved(previewId: string): boolean {
  return savedIds.value.includes(previewId)
}

function toggleSection(key: 'files' | 'diagrams' | 'transcripts'): void {
  openSections.value = { ...openSections.value, [key]: !openSections.value[key] }
}

function diagramThumb(item: SeminarDiagramArtifact) {
  const diagramId = (item.diagramId || '').trim()
  if (!diagramId || item.imagePath) {
    return null
  }
  return peekSharedCanvasDiagramPreview(diagramId)
}

function openDocument(doc: SeminarDocumentArtifact): void {
  if (doc.backgroundFileId) {
    const file = artifactFile(doc)
    openSeminarDoc({
      id: seminarFileDocId(doc.backgroundFileId),
      kind: 'file',
      title: doc.title,
      fileId: doc.backgroundFileId,
      filename: file?.filename || doc.title,
      contentType: file?.contentType || '',
    })
    return
  }
  if (doc.url && typeof window !== 'undefined') {
    window.open(doc.url, '_blank', 'noopener,noreferrer')
  }
}

function artifactFile(doc: SeminarDocumentArtifact): SeminarBackgroundFile | null {
  if (!doc.backgroundFileId) {
    return null
  }
  return seminarServerArtifacts.value.find((file) => file.id === doc.backgroundFileId) || null
}

function showRenamedArtifact(file: SeminarBackgroundFile, filename: string): void {
  const next = { ...file, filename }
  upsertSeminarServerArtifact(next)
  applySeminarFileRename(file.id, filename)
  rememberSeminarBackgroundFile(props.sessionId, next)
}

async function renameArtifact(file: SeminarBackgroundFile): Promise<void> {
  const next = await promptSeminarBackgroundRename(t, file.filename)
  if (!next) {
    return
  }
  const previous = file.filename
  showRenamedArtifact(file, next)
  try {
    const saved = await renameSeminarBackgroundFile(props.sessionId, file.id, next)
    showRenamedArtifact(saved, saved.filename)
    bumpSeminarFolderReload()
  } catch (error) {
    showRenamedArtifact(file, previous)
    notify.error(seminarFileFailureMessage(error, 'rename'))
  }
}

async function pinArtifact(file: SeminarBackgroundFile): Promise<void> {
  try {
    const saved = await pinSeminarBackgroundFile(props.sessionId, file.id, !file.pinned)
    upsertSeminarServerArtifact(saved)
    bumpSeminarFolderReload()
  } catch (error) {
    notify.error(seminarFileFailureMessage(error, 'pin'))
  }
}

async function deleteArtifact(file: SeminarBackgroundFile): Promise<void> {
  try {
    await ElMessageBox.confirm(
      t('mindmate.folder.deleteConfirm', { name: file.filename }),
      t('mindmate.folder.delete'),
      {
        type: 'warning',
        confirmButtonText: t('common.confirm'),
        cancelButtonText: t('common.cancel'),
      }
    )
    await deleteSeminarBackgroundFile(props.sessionId, file.id)
    dropSeminarServerArtifact(file.id)
    closeSeminarDoc(seminarFileDocId(file.id))
    bumpSeminarFolderReload()
  } catch (error) {
    if (error === 'cancel' || error === 'close') {
      return
    }
    notify.error(seminarFileFailureMessage(error, 'delete'))
  }
}

async function onArtifactCommand(command: string, doc: SeminarDocumentArtifact): Promise<void> {
  const file = artifactFile(doc)
  if (!file) {
    return
  }
  if (command === 'rename') {
    await renameArtifact(file)
    return
  }
  if (command === 'pin') {
    await pinArtifact(file)
    return
  }
  if (command === 'delete') {
    await deleteArtifact(file)
  }
}

function citeDocument(doc: SeminarDocumentArtifact): void {
  const fileId = doc.backgroundFileId
  if (!fileId) {
    return
  }
  citeSeminarFile({
    fileId,
    filename: doc.title,
    contentType: 'application/octet-stream',
    sizeBytes: 0,
  })
  notify.successKey('mindmate.docViewer.cited')
}

function openDiagram(item: SeminarDiagramArtifact): void {
  const label = diagramLabel(item.label)
  const canvasId = seminarDiagramCanvasId(item)
  if (canvasId) {
    openSeminarDoc({
      id: `canvas:${canvasId}`,
      kind: 'diagram',
      title: label,
      diagramId: canvasId,
      previewId: item.previewId,
      imagePath: item.imagePath,
    })
    return
  }
  openSeminarDoc({
    id: seminarDiagramDocId(item.previewId),
    kind: 'diagram',
    title: label,
    previewId: item.previewId,
    imagePath: item.imagePath,
  })
}

function citeDiagram(item: SeminarDiagramArtifact): void {
  const ref = item.imagePath || seminarDiagramCanvasId(item)
  if (!ref) {
    return
  }
  citeSeminarFile({
    fileId: `diagram:${ref}`,
    filename: diagramLabel(item.label),
    contentType: 'image/png',
    sizeBytes: 0,
    diagramId: ref,
  })
  notify.successKey('mindmate.docViewer.cited')
}

function diagramSaveId(item: SeminarDiagramArtifact): string {
  return seminarDiagramSaveTarget(item)?.id || ''
}

async function saveDiagram(item: SeminarDiagramArtifact): Promise<void> {
  const target = seminarDiagramSaveTarget(item)
  if (!props.sessionId || !target || savingId.value) {
    return
  }
  savingId.value = target.id
  try {
    const local = target.kind === 'canvas' ? peekSharedCanvasDiagramPreview(target.id) : null
    if (local) {
      if (!authStore.isAuthenticated) {
        notify.warningKey('mindmate.openCanvasLoginRequired')
        return
      }
      const saved = await savedDiagrams.saveDiagram(
        local.title || diagramLabel(item.label),
        local.diagramType,
        local.spec,
        promptLanguage.value,
        null,
        'mindmate'
      )
      if (!saved) {
        notify.errorKey('mindmate.openCanvasFailed')
        return
      }
      savedIds.value = [...savedIds.value, target.id]
      notify.successKey('mindmate.artifacts.saved')
      return
    }
    const result =
      target.kind === 'canvas'
        ? await saveSharedCanvasDiagram(props.sessionId, target.id)
        : await saveCollabDiagramToLibrary(props.sessionId, target.id)
    if (result.ok) {
      savedIds.value = [...savedIds.value, target.id]
      notify.successKey('mindmate.artifacts.saved')
      return
    }
    notify.errorKey(collabDiagramSaveFailureKey(result.reason))
  } finally {
    savingId.value = ''
  }
}
</script>

<template>
  <aside
    class="mm-artifact-side"
    :class="{ 'is-embedded': embedded }"
    :aria-label="t('mindmate.artifacts.title')"
  >
    <header
      v-if="!embedded"
      class="mm-artifact-side__header"
    >
      <h2 class="mm-artifact-side__title">
        <I18nText k="mindmate.artifacts.title" />
      </h2>
      <button
        type="button"
        class="mm-artifact-side__close"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X
          :size="16"
          aria-hidden="true"
        />
      </button>
    </header>
    <p
      v-if="seminarSpectator"
      class="mm-artifact-side__hint"
    >
      <I18nText k="mindmate.seminar.spectatorFiles" />
    </p>

    <section class="mm-artifact-side__section">
      <button
        type="button"
        class="mm-artifact-side__heading"
        :aria-expanded="openSections.files"
        @click="toggleSection('files')"
      >
        <I18nText
          k="mindmate.artifacts.files"
          dense
        />
        <ChevronDown
          :size="14"
          class="mm-artifact-side__chevron"
          :class="{ 'is-closed': !openSections.files }"
        />
      </button>
      <p
        v-if="openSections.files && documents.length === 0"
        class="mm-artifact-side__empty"
      >
        <I18nText k="mindmate.artifacts.emptyFiles" />
      </p>
      <ul
        v-else-if="openSections.files"
        class="mm-artifact-side__list"
      >
        <li
          v-for="doc in documents"
          :key="doc.id"
          class="mm-artifact-side__file-row"
        >
          <button
            type="button"
            class="mm-artifact-side__file"
            @click="openDocument(doc)"
          >
            <FileText
              :size="15"
              class="mm-artifact-side__file-icon"
              aria-hidden="true"
            />
            <span class="mm-artifact-side__file-meta">
              <span class="mm-artifact-side__name">{{ doc.title }}</span>
            </span>
            <ExternalLink
              v-if="doc.url"
              :size="13"
              class="mm-artifact-side__ext"
              aria-hidden="true"
            />
          </button>
          <button
            v-if="doc.backgroundFileId && !seminarSpectator"
            type="button"
            class="mm-artifact-side__cite"
            :aria-label="t('mindmate.docViewer.cite')"
            :title="t('mindmate.docViewer.cite')"
            @click="citeDocument(doc)"
          >
            <Quote
              :size="15"
              aria-hidden="true"
            />
          </button>
          <ElDropdown
            v-if="artifactFile(doc) && !seminarSpectator"
            trigger="click"
            @command="(command: string) => onArtifactCommand(command, doc)"
          >
            <button
              type="button"
              class="mm-artifact-side__cite"
              :aria-label="t('mindmate.folder.more')"
              @click.stop
            >
              <MoreHorizontal
                :size="16"
                aria-hidden="true"
              />
            </button>
            <template #dropdown>
              <ElDropdownMenu>
                <ElDropdownItem command="rename">
                  <I18nText k="mindmate.folder.rename" />
                </ElDropdownItem>
                <ElDropdownItem command="pin">
                  <I18nText
                    :k="artifactFile(doc)?.pinned ? 'mindmate.folder.unpin' : 'mindmate.folder.pin'"
                  />
                </ElDropdownItem>
                <ElDropdownItem
                  command="delete"
                  divided
                >
                  <I18nText k="mindmate.folder.delete" />
                </ElDropdownItem>
              </ElDropdownMenu>
            </template>
          </ElDropdown>
        </li>
      </ul>
    </section>

    <section class="mm-artifact-side__section">
      <button
        type="button"
        class="mm-artifact-side__heading"
        :aria-expanded="openSections.diagrams"
        @click="toggleSection('diagrams')"
      >
        <I18nText
          k="mindmate.artifacts.diagrams"
          dense
        />
        <ChevronDown
          :size="14"
          class="mm-artifact-side__chevron"
          :class="{ 'is-closed': !openSections.diagrams }"
        />
      </button>
      <p
        v-if="openSections.diagrams && diagrams.length === 0"
        class="mm-artifact-side__empty"
      >
        <I18nText k="mindmate.artifacts.emptyDiagrams" />
      </p>
      <ul
        v-else-if="openSections.diagrams"
        class="mm-artifact-side__list"
      >
        <li
          v-for="item in diagrams"
          :key="item.previewId"
          class="mm-artifact-side__row"
        >
          <button
            type="button"
            class="mm-artifact-side__open"
            @click="openDiagram(item)"
          >
            <ShowcaseInlineDiagramPreview
              v-if="diagramThumb(item)"
              class="mm-artifact-side__thumb mm-artifact-side__thumb--live"
              browse
              tight-fit
              :spec="diagramThumb(item)?.spec || null"
              :diagram-type="diagramThumb(item)?.diagramType"
            />
            <img
              v-else-if="item.imagePath && !thumbBroken(item.previewId)"
              class="mm-artifact-side__thumb"
              :src="item.imagePath"
              alt=""
              @error="onThumbError(item.previewId)"
            />
            <span class="mm-artifact-side__name">{{ diagramLabel(item.label) }}</span>
          </button>
          <button
            v-if="!seminarSpectator"
            type="button"
            class="mm-artifact-side__cite"
            :aria-label="t('mindmate.docViewer.cite')"
            :title="t('mindmate.docViewer.cite')"
            @click="citeDiagram(item)"
          >
            <Quote
              :size="15"
              aria-hidden="true"
            />
          </button>
          <ElButton
            size="small"
            text
            :disabled="
              !diagramSaveId(item) ||
              isSaved(diagramSaveId(item)) ||
              savingId === diagramSaveId(item)
            "
            @click="saveDiagram(item)"
          >
            <I18nText
              v-if="isSaved(diagramSaveId(item))"
              k="mindmate.artifacts.saved"
              dense
            />
            <I18nText
              v-else
              k="mindmate.artifacts.saveToLibrary"
              dense
            />
          </ElButton>
        </li>
      </ul>
    </section>

    <section class="mm-artifact-side__section">
      <button
        type="button"
        class="mm-artifact-side__heading"
        :aria-expanded="openSections.transcripts"
        @click="toggleSection('transcripts')"
      >
        <I18nText
          k="mindmate.artifacts.transcripts"
          dense
        />
        <ChevronDown
          :size="14"
          class="mm-artifact-side__chevron"
          :class="{ 'is-closed': !openSections.transcripts }"
        />
      </button>
      <p
        v-if="openSections.transcripts && transcriptCards.length === 0"
        class="mm-artifact-side__empty"
      >
        <I18nText k="mindmate.artifacts.emptyTranscripts" />
      </p>
      <div
        v-else-if="openSections.transcripts"
        class="mm-artifact-side__cards"
      >
        <MindmateSeminarSummaryCard
          v-for="card in transcriptCards"
          :key="card.fileId"
          :model="card"
          :session-id="sessionId"
        />
      </div>
    </section>
  </aside>
</template>

<style scoped>
.mm-artifact-side {
  display: flex;
  flex-direction: column;
  width: 300px;
  max-width: 38vw;
  min-width: 0;
  min-height: 0;
  height: 100%;
  border-left: 1px solid #e9e5ff;
  background: #fff;
  overflow: auto;
  box-shadow: -8px 0 24px rgba(109, 94, 252, 0.05);
}

.mm-artifact-side.is-embedded {
  width: 100%;
  max-width: none;
  border-left: none;
  box-shadow: none;
  background: transparent;
}

.mm-artifact-side__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 16px 16px 12px;
  border-bottom: 1px solid #f3f0ff;
}

.mm-artifact-side__hint {
  margin: 0;
  padding: 12px 16px 0;
  font-size: 12px;
  line-height: 1.5;
  color: #a8a29e;
}

.mm-artifact-side__title {
  margin: 0;
  font-size: 15px;
  font-weight: 650;
  color: #1c1917;
}

.mm-artifact-side__close {
  width: 28px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 10px;
  background: transparent;
  color: #78716c;
  cursor: pointer;
}

.mm-artifact-side__close:hover {
  background: #f5f3ff;
  color: #6d5efc;
}

.mm-artifact-side__section {
  padding: 10px 16px 14px;
  border-top: 1px solid #f5f3ff;
}

.mm-artifact-side__heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  margin: 0 0 8px;
  padding: 0;
  border: none;
  background: transparent;
  color: #57534e;
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 0.02em;
  cursor: pointer;
}

.mm-artifact-side__chevron {
  transition: transform 0.15s ease;
}

.mm-artifact-side__chevron.is-closed {
  transform: rotate(-90deg);
}

.mm-artifact-side__cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 0 12px 12px;
}

.mm-artifact-side__empty {
  margin: 0;
  padding: 8px 0;
  color: #a8a29e;
  font-size: 12px;
  line-height: 1.4;
}

.mm-artifact-side__list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.mm-artifact-side__file-row,
.mm-artifact-side__row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  min-width: 0;
}

.mm-artifact-side__file,
.mm-artifact-side__open {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border: none;
  border-radius: 10px;
  background: #fafaf9;
  color: #1c1917;
  text-align: left;
  cursor: pointer;
}

.mm-artifact-side__file:hover,
.mm-artifact-side__open:hover {
  background: #f5f3ff;
}

.mm-artifact-side__file-icon {
  flex-shrink: 0;
  color: #6d5efc;
}

.mm-artifact-side__file-meta {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.mm-artifact-side__name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  font-weight: 500;
}

.mm-artifact-side__ext {
  flex-shrink: 0;
  color: #a8a29e;
}

.mm-artifact-side__thumb {
  flex-shrink: 0;
  width: 56px;
  height: 40px;
  object-fit: contain;
  object-position: center;
  border-radius: 7px;
  background: #fff;
  border: 1px solid #e7e5e4;
}

.mm-artifact-side__thumb--live {
  overflow: hidden;
  pointer-events: none;
}

.mm-artifact-side__thumb--live :deep(.showcase-inline-diagram-preview) {
  width: 56px;
  height: 40px;
  min-height: 0;
  background: #fff;
}

.mm-artifact-side__row :deep(.el-button) {
  flex: 0 0 auto;
  margin: 0;
}

.mm-artifact-side__cite {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #78716c;
  cursor: pointer;
}

.mm-artifact-side__cite:hover {
  background: #f5f3ff;
  color: #6d5efc;
}

.mm-artifact-side__more {
  flex-shrink: 0;
  height: 28px;
  padding: 0 8px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #6d5efc;
  font-size: 12px;
  cursor: pointer;
}

.mm-artifact-side__more:hover {
  background: #f5f3ff;
  color: #1c1917;
}
</style>

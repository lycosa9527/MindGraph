<script setup lang="ts">
/**
 * Seminar chat file chip: folded-corner docs, image thumbs, shelf + download.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { Download } from '@lucide/vue'

import ImagePreviewModal from '@/components/common/ImagePreviewModal.vue'
import MindmateFileChip from '@/components/mindmate/MindmateFileChip.vue'
import MindmateSeminarShelfMenu from '@/components/mindmate/MindmateSeminarShelfMenu.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  openSeminarDoc,
  seminarFileDocId,
  seminarSpectator,
} from '@/composables/mindmate/mindmateSeminarChrome'
import { mindMateFileTypeFromMimeAndName } from '@/utils/mindmateComposerUpload'
import {
  type SeminarBackgroundFile,
  downloadSeminarBackgroundFile,
  fetchSeminarBackgroundBlob,
  fetchSeminarBackgroundFile,
  seminarFileFailureMessage,
  seminarFilePreviewMode,
  seminarLiveFilename,
  shelveSeminarItem,
} from '@/utils/mindmateSeminarFolder'
import { formatCollabMessageStamp } from '@/utils/mindmateSeminarRead'

const props = defineProps<{
  sessionId: string
  fileId: string
  filename: string
  sentAt?: string
}>()

const { t } = useLanguage()
const notify = useNotifications()

const meta = ref<SeminarBackgroundFile | null>(null)
const thumbUrl = ref('')
const enlarged = ref(false)
const downloading = ref(false)
const shelving = ref(false)

const displayName = computed(() =>
  seminarLiveFilename(props.sessionId, props.fileId, props.filename)
)

const previewKind = computed(() =>
  seminarFilePreviewMode(meta.value?.contentType || '', displayName.value)
)
const isImage = computed(() => previewKind.value === 'image')

const fileType = computed(() =>
  mindMateFileTypeFromMimeAndName(meta.value?.contentType || '', displayName.value)
)

const metaExtra = computed(() => formatCollabMessageStamp(props.sentAt))

watch(
  () => [props.sessionId, props.fileId] as const,
  () => {
    void loadMeta()
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  revokeThumb()
})

function revokeThumb(): void {
  if (thumbUrl.value.startsWith('blob:')) {
    URL.revokeObjectURL(thumbUrl.value)
  }
  thumbUrl.value = ''
}

async function loadMeta(): Promise<void> {
  meta.value = await fetchSeminarBackgroundFile(props.sessionId, props.fileId)
  if (isImage.value) {
    void loadThumb()
  }
}

async function loadThumb(): Promise<void> {
  if (!props.sessionId || !props.fileId || thumbUrl.value) {
    return
  }
  try {
    const blob = await fetchSeminarBackgroundBlob(props.sessionId, props.fileId)
    revokeThumb()
    thumbUrl.value = URL.createObjectURL(blob)
  } catch {
    thumbUrl.value = ''
  }
}

function openDocument(): void {
  openSeminarDoc({
    id: seminarFileDocId(props.fileId),
    kind: 'file',
    title: displayName.value,
    fileId: props.fileId,
    contentType: meta.value?.contentType || '',
    filename: displayName.value,
  })
}

function enlargeImage(): void {
  if (!thumbUrl.value) {
    void loadThumb().then(() => {
      if (thumbUrl.value) {
        enlarged.value = true
      }
    })
    return
  }
  enlarged.value = true
}

function onActivate(): void {
  if (isImage.value) {
    enlargeImage()
    return
  }
  openDocument()
}

async function downloadFile(): Promise<void> {
  if (downloading.value || !props.sessionId) {
    return
  }
  downloading.value = true
  try {
    await downloadSeminarBackgroundFile(props.sessionId, {
      id: props.fileId,
      filename: displayName.value,
      contentType: meta.value?.contentType || 'application/octet-stream',
      sizeBytes: meta.value?.sizeBytes || 0,
      uploaderName: meta.value?.uploaderName || '',
      pinned: false,
      pinnedAt: null,
      createdAt: meta.value?.createdAt || '',
      sourceMessageId: meta.value?.sourceMessageId ?? null,
      listed: meta.value?.listed ?? false,
      artifact: meta.value?.artifact ?? false,
      kind: meta.value?.kind ?? '',
      diagramId: meta.value?.diagramId ?? null,
    })
  } catch (error) {
    notify.error(seminarFileFailureMessage(error, 'download'))
  } finally {
    downloading.value = false
  }
}

async function shelveFile(destination: 'resource' | 'artifact'): Promise<void> {
  if (shelving.value || !props.sessionId) {
    return
  }
  shelving.value = true
  try {
    meta.value = await shelveSeminarItem(props.sessionId, {
      kind: 'file',
      destination,
      fileId: props.fileId,
    })
    notify.successKey(
      destination === 'resource' ? 'mindmate.shelf.savedResource' : 'mindmate.shelf.savedArtifact'
    )
  } catch (error) {
    notify.error(seminarFileFailureMessage(error, 'shelf'))
  } finally {
    shelving.value = false
  }
}
</script>

<template>
  <div class="mm-seminar-file">
    <MindmateFileChip
      :name="displayName"
      :size="meta?.sizeBytes || 0"
      :type="fileType"
      :file-id="fileId"
      :content-type="meta?.contentType || ''"
      :diagram-id="meta?.diagramId"
      :preview-url="isImage ? thumbUrl : ''"
      :meta-extra="metaExtra"
      clickable
      @activate="onActivate"
    >
      <template
        v-if="!seminarSpectator && !isImage"
        #actions
      >
        <MindmateSeminarShelfMenu
          :busy="shelving"
          @pick="shelveFile"
        />
        <button
          type="button"
          class="mm-seminar-file__download"
          :aria-label="t('mindmate.docViewer.download')"
          :disabled="downloading"
          @click.stop="downloadFile"
        >
          <Download
            :size="16"
            aria-hidden="true"
          />
        </button>
      </template>
    </MindmateFileChip>
    <ImagePreviewModal
      v-model:visible="enlarged"
      :title="displayName"
      :image-url="thumbUrl"
    />
  </div>
</template>

<style scoped>
.mm-seminar-file {
  width: max-content;
  max-width: 100%;
}

.mm-seminar-file__download {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  border: none;
  border-radius: 999px;
  background: #f5f3ff;
  color: #7c3aed;
  cursor: pointer;
}

.mm-seminar-file__download:disabled {
  opacity: 0.6;
  cursor: default;
}
</style>

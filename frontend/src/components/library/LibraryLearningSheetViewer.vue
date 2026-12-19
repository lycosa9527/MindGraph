<script setup lang="ts">
/**
 * In-page reader for a saved learning sheet.
 * PDF is drawn with pdf.js so the browser does not have to open a blob URL.
 */
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

import {
  learningSheetPdfBytesLookValid,
  maybeGunzipLearningSheetBytes,
  previewLearningSheetDocx,
} from '@/utils/libraryLearningSheetPreview'
import { renderPdfFromBytes } from '@/utils/renderPdfPreview'

const props = defineProps<{
  title: string
  format: 'pdf' | 'docx'
  blob: Blob
}>()

const emit = defineEmits<{
  close: []
  failed: []
}>()

const loading = ref(true)
const pdfHost = ref<HTMLElement | null>(null)
const docxLines = ref<string[]>([])
const docxImageUrls = ref<string[]>([])
let pdfCleanup: (() => void) | null = null
let abort: AbortController | null = null

function revokeDocxImages(): void {
  for (const url of docxImageUrls.value) {
    URL.revokeObjectURL(url)
  }
  docxImageUrls.value = []
}

function clearPdf(): void {
  if (pdfCleanup) {
    pdfCleanup()
    pdfCleanup = null
  }
  pdfHost.value?.replaceChildren()
}

async function waitForPdfHost(): Promise<HTMLElement | null> {
  for (let attempt = 0; attempt < 8; attempt += 1) {
    await nextTick()
    if (pdfHost.value) {
      return pdfHost.value
    }
  }
  return pdfHost.value
}

async function loadPdf(bytes: Uint8Array): Promise<void> {
  const host = await waitForPdfHost()
  if (!host || abort?.signal.aborted) {
    if (!abort?.signal.aborted) {
      emit('failed')
    }
    return
  }
  clearPdf()
  pdfCleanup = await renderPdfFromBytes(bytes, host, {
    scale: 1.35,
    signal: abort?.signal,
  })
}

async function loadFile(): Promise<void> {
  loading.value = true
  abort = new AbortController()
  try {
    const bytes = maybeGunzipLearningSheetBytes(new Uint8Array(await props.blob.arrayBuffer()))
    if (abort.signal.aborted) {
      return
    }
    if (props.format === 'pdf') {
      if (!learningSheetPdfBytesLookValid(bytes)) {
        emit('failed')
        return
      }
      await loadPdf(bytes)
      return
    }
    const preview = previewLearningSheetDocx(bytes)
    docxLines.value = preview.lines
    revokeDocxImages()
    docxImageUrls.value = preview.images.map((image) => URL.createObjectURL(image))
    if (preview.lines.length === 0 && preview.images.length === 0) {
      emit('failed')
    }
  } catch {
    if (!abort?.signal.aborted) {
      emit('failed')
    }
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadFile()
})

onBeforeUnmount(() => {
  abort?.abort()
  clearPdf()
  revokeDocxImages()
})
</script>

<template>
  <Teleport to="body">
    <div
      class="sheet-viewer"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
    >
      <header class="sheet-viewer-head">
        <h2 class="sheet-viewer-title">{{ title }}</h2>
        <button
          type="button"
          class="sheet-viewer-close"
          @click="emit('close')"
        >
          <I18nText k="common.close" />
        </button>
      </header>
      <p
        v-if="loading"
        class="sheet-viewer-status"
      >
        <I18nText k="common.loading" />
      </p>
      <div
        v-show="format === 'pdf'"
        ref="pdfHost"
        class="sheet-viewer-pdf"
      />
      <div
        v-if="format === 'docx' && !loading"
        class="sheet-viewer-docx"
      >
        <img
          v-for="url in docxImageUrls"
          :key="url"
          class="sheet-viewer-docx-image"
          :src="url"
          alt=""
        />
        <p
          v-for="(line, index) in docxLines"
          :key="`${index}-${line}`"
        >
          {{ line }}
        </p>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.sheet-viewer {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: flex;
  flex-direction: column;
  background: #fff;
}

.sheet-viewer-head {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
  padding: 12px 16px;
  border-bottom: 1px solid #eef0f3;
}

.sheet-viewer-title {
  flex: 1 1 auto;
  min-width: 0;
  margin: 0;
  overflow: hidden;
  color: #111827;
  font-size: 16px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sheet-viewer-close {
  border: 0;
  background: transparent;
  color: #2563eb;
  font-size: 14px;
  cursor: pointer;
}

.sheet-viewer-status {
  margin: 16px;
  color: #6b7280;
  font-size: 13px;
}

.sheet-viewer-pdf,
.sheet-viewer-docx {
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;
  background: #f8fafc;
}

.sheet-viewer-pdf {
  padding: 16px;
}

.sheet-viewer-pdf :deep(canvas) {
  display: block;
  max-width: 100%;
  height: auto;
  margin: 0 auto 16px;
  background: #fff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}

.sheet-viewer-docx {
  max-width: 860px;
  width: 100%;
  margin: 0 auto;
  padding: 24px 20px 48px;
  background: #fff;
  color: #111827;
  font-size: 16px;
  line-height: 1.6;
}

.sheet-viewer-docx p {
  margin: 0 0 10px;
  white-space: pre-wrap;
}

.sheet-viewer-docx-image {
  display: block;
  max-width: 100%;
  height: auto;
  margin: 0 0 16px;
}
</style>

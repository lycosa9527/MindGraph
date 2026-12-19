<script setup lang="ts">
/**
 * WPS-style send tab: file, image, PDF, and clipboard actions.
 */
import { computed } from 'vue'

import { storeToRefs } from 'pinia'

import { ClipboardCopy, FileImage, FileJson, FileText } from '@lucide/vue'

import { diagramRibbonCapabilities } from '@/canvas-ribbon/diagramRibbonCapabilities'
import I18nText from '@/components/common/I18nText.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { useMindMapV2Chrome } from '@/composables/mindMap/useMindMapV2Chrome'
import { useDiagramStore } from '@/stores'
import { useCanvasExportStore } from '@/stores/canvasExport'

const emit = defineEmits<{
  done: []
}>()

const diagramStore = useDiagramStore()
const mindMapV2 = useMindMapV2Chrome()
const canvasExportStore = useCanvasExportStore()
const { mergedExportOptions } = storeToRefs(canvasExportStore)

const standardExport = computed(
  () => diagramRibbonCapabilities(diagramStore.type, mindMapV2.value).standardExport
)
const sendFileHintKey = computed(() =>
  standardExport.value ? 'canvas.share.sendFileMg' : 'canvas.share.sendFileDocx'
)

function runExport(format: string): void {
  emit('done')
  eventBus.emit('toolbar:export_requested', {
    format,
    options: { ...mergedExportOptions.value },
  })
}

function sendFile(): void {
  if (standardExport.value) {
    runExport('mg')
    return
  }
  emit('done')
  eventBus.emit('toolbar:worksheet_text_requested', {})
}

function exportPdf(): void {
  if (standardExport.value) {
    runExport('pdf_landscape')
    return
  }
  emit('done')
  eventBus.emit('toolbar:worksheet_text_requested', {})
}
</script>

<template>
  <div class="share-send-tab">
    <button
      type="button"
      class="share-send-tile"
      @click="sendFile"
    >
      <span class="share-send-tile__icon">
        <FileJson
          v-if="standardExport"
          class="share-send-tile__glyph"
        />
        <FileText
          v-else
          class="share-send-tile__glyph"
        />
      </span>
      <span class="share-send-tile__label">
        <I18nText k="canvas.share.sendFile" />
        <span class="share-send-tile__hint"><I18nText :k="sendFileHintKey" /></span>
      </span>
    </button>
    <button
      type="button"
      class="share-send-tile"
      @click="runExport('png')"
    >
      <span class="share-send-tile__icon">
        <FileImage class="share-send-tile__glyph" />
      </span>
      <span class="share-send-tile__label">
        <I18nText k="canvas.topBar.exportPng" />
      </span>
    </button>
    <button
      type="button"
      class="share-send-tile"
      @click="exportPdf"
    >
      <span class="share-send-tile__icon">
        <FileText class="share-send-tile__glyph" />
      </span>
      <span class="share-send-tile__label">
        <I18nText k="canvas.topBar.exportPdf" />
      </span>
    </button>
    <button
      type="button"
      class="share-send-tile"
      @click="runExport('clipboard')"
    >
      <span class="share-send-tile__icon">
        <ClipboardCopy class="share-send-tile__glyph" />
      </span>
      <span class="share-send-tile__label">
        <I18nText k="canvas.topBar.exportClipboard" />
      </span>
    </button>
  </div>
</template>

/**
 * Canvas export preferences + worksheet document export modal lifecycle.
 * Persisted in sessionStorage; toolbar open/export stay event-bus driven.
 */
import { computed, ref, watch } from 'vue'

import { defineStore } from 'pinia'

import { eventBus } from '@/composables/core/useEventBus'
import {
  type CanvasExportAnswerMode,
  type CanvasExportColorMode,
  type CanvasExportLayout,
  type CanvasExportOptions,
  DEFAULT_CANVAS_EXPORT_OPTIONS,
  loadCanvasExportOptions,
  saveCanvasExportOptions,
} from '@/config/canvasExportOptions'
import {
  type CanvasWorksheetTextOptions,
  DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS,
  loadCanvasWorksheetTextOptions,
  saveCanvasWorksheetTextOptions,
} from '@/config/canvasWorksheetText'
import { mergeCanvasExportOptions } from '@/utils/mergeCanvasExportOptions'

export const useCanvasExportStore = defineStore('canvasExport', () => {
  const exportOptions = ref<CanvasExportOptions>(loadCanvasExportOptions())
  const worksheetTextOptions = ref<CanvasWorksheetTextOptions>(loadCanvasWorksheetTextOptions())
  const worksheetTextModalOpen = ref(false)
  const worksheetModalPreferLearningSheet = ref(false)
  const exportSessionActive = ref(false)
  /** Serializes preview capture + PDF export so viewport fit/restore cannot race. */
  let exportSessionChain: Promise<unknown> = Promise.resolve()

  /** Plain export payload — never injects worksheet headers. */
  const mergedExportOptions = computed(() => mergeCanvasExportOptions(exportOptions.value))

  /** Worksheet DOCX/PDF payload — includes persisted worksheet header/placement. */
  const worksheetExportOptions = computed(() =>
    mergeCanvasExportOptions(exportOptions.value, worksheetTextOptions.value)
  )

  watch(
    exportOptions,
    (value) => {
      saveCanvasExportOptions(value)
    },
    { deep: true }
  )

  watch(
    worksheetTextOptions,
    (value) => {
      saveCanvasWorksheetTextOptions(value)
    },
    { deep: true }
  )

  function setExportOptions(next: CanvasExportOptions): void {
    exportOptions.value = { ...next }
  }

  function patchExportOptions(patch: Partial<CanvasExportOptions>): void {
    exportOptions.value = { ...exportOptions.value, ...patch }
  }

  function resetExportOptions(): void {
    exportOptions.value = { ...DEFAULT_CANVAS_EXPORT_OPTIONS }
  }

  function setWorksheetTextOptions(next: CanvasWorksheetTextOptions): void {
    worksheetTextOptions.value = { ...next }
  }

  function resetWorksheetTextOptions(): void {
    worksheetTextOptions.value = { ...DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS }
  }

  function openWorksheetTextModal(preferLearningSheet = false): void {
    worksheetModalPreferLearningSheet.value = preferLearningSheet
    worksheetTextModalOpen.value = true
  }

  function closeWorksheetTextModal(): void {
    worksheetTextModalOpen.value = false
    worksheetModalPreferLearningSheet.value = false
  }

  function setWorksheetTextModalOpen(open: boolean): void {
    worksheetTextModalOpen.value = open
    if (!open) {
      worksheetModalPreferLearningSheet.value = false
    }
  }

  function runExportSession<T>(fn: () => Promise<T>): Promise<T> {
    const result = exportSessionChain.then(async () => {
      exportSessionActive.value = true
      try {
        return await fn()
      } finally {
        exportSessionActive.value = false
      }
    })
    exportSessionChain = result.then(
      () => undefined,
      () => undefined
    )
    return result
  }

  function commitWorksheetAndExport(
    worksheetText: CanvasWorksheetTextOptions,
    colorMode: CanvasExportColorMode,
    format: 'pdf' | 'worksheet_docx' = 'pdf',
    layout?: CanvasExportLayout,
    answerMode?: CanvasExportAnswerMode,
    comparePair?: CanvasExportOptions['comparePair'],
    librarySave?: CanvasExportOptions['librarySave']
  ): void {
    setWorksheetTextOptions(worksheetText)
    const nextLayout = layout ?? exportOptions.value.layout
    const nextAnswerMode = answerMode ?? exportOptions.value.answerMode
    patchExportOptions({ colorMode, layout: nextLayout, answerMode: nextAnswerMode })
    closeWorksheetTextModal()
    eventBus.emit('toolbar:export_requested', {
      format,
      options: mergeCanvasExportOptions(
        {
          ...exportOptions.value,
          colorMode,
          layout: nextLayout,
          answerMode: nextAnswerMode,
          worksheetText,
          comparePair,
          librarySave,
        },
        worksheetText
      ),
    })
  }

  function hydrate(): void {
    exportOptions.value = loadCanvasExportOptions()
    worksheetTextOptions.value = loadCanvasWorksheetTextOptions()
  }

  return {
    exportOptions,
    worksheetTextOptions,
    worksheetTextModalOpen,
    worksheetModalPreferLearningSheet,
    exportSessionActive,
    mergedExportOptions,
    worksheetExportOptions,
    setExportOptions,
    patchExportOptions,
    resetExportOptions,
    setWorksheetTextOptions,
    resetWorksheetTextOptions,
    openWorksheetTextModal,
    closeWorksheetTextModal,
    setWorksheetTextModalOpen,
    runExportSession,
    commitWorksheetAndExport,
    hydrate,
  }
})

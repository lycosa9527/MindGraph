<script setup lang="ts">
/**
 * Learning-sheet files saved from canvas export, shown under 图示学习单.
 */
import { computed, onBeforeUnmount, ref } from 'vue'

import { ElMessageBox } from 'element-plus'

import LibraryLearningSheetViewer from '@/components/library/LibraryLearningSheetViewer.vue'
import MyLibraryListHeader from '@/components/library/MyLibraryListHeader.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import MyLibraryScrollSentinel from '@/components/library/MyLibraryScrollSentinel.vue'
import { useLanguage, useNotifications } from '@/composables'
import { matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import { useLibraryVisibleWindow } from '@/composables/sidebar/useLibraryVisibleWindow'
import { useMyLibraryListView } from '@/composables/sidebar/useMyLibraryViewMode'
import { learningSheetLibraryMeta } from '@/utils/learningSheetLibraryMeta'
import {
  type LibraryLearningSheet,
  deleteLibraryLearningSheet,
  downloadLibraryLearningSheet,
  fetchLibraryLearningSheetBlob,
} from '@/utils/libraryLearningSheets'

const props = withDefaults(
  defineProps<{
    searchQuery?: string
    showHeading?: boolean
    sheets?: LibraryLearningSheet[]
    loading?: boolean
    loadFailed?: boolean
  }>(),
  { searchQuery: '', showHeading: false, sheets: () => [], loading: false, loadFailed: false }
)

const emit = defineEmits<{
  deleted: [sheetId: string]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const isListView = useMyLibraryListView()
const openingId = ref('')
const viewerTitle = ref('')
const viewerFormat = ref<'pdf' | 'docx'>('pdf')
const viewerBlob = ref<Blob | null>(null)

function formatStamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  const pad = (value: number): string => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function kindLabel(): string {
  return t('sidebar.resource.learningSheetKind')
}

function itemMeta(sheet: LibraryLearningSheet): string {
  return learningSheetLibraryMeta(kindLabel(), sheet.file_format, formatStamp(sheet.updated_at))
}

function haystack(sheet: LibraryLearningSheet): string {
  return [sheet.title, sheet.filename, kindLabel()].join(' ')
}

function closeViewer(): void {
  viewerTitle.value = ''
  viewerBlob.value = null
}

function onViewerFailed(): void {
  closeViewer()
  notify.errorKey('sidebar.resource.learningSheetOpenFailed')
}

const visibleSheets = computed(() =>
  props.sheets.filter((sheet) => matchesSearchQuery(haystack(sheet), props.searchQuery))
)
const {
  visibleItems: windowedSheets,
  hasMoreVisible: sheetsHaveMore,
  revealMore: revealSheets,
} = useLibraryVisibleWindow(
  () => visibleSheets.value,
  () => props.searchQuery
)

async function openSheet(sheet: LibraryLearningSheet): Promise<void> {
  if (openingId.value) {
    return
  }
  openingId.value = sheet.id
  try {
    const blob = await fetchLibraryLearningSheetBlob(sheet.id)
    if (!blob) {
      notify.errorKey('sidebar.resource.learningSheetOpenFailed')
      return
    }
    closeViewer()
    viewerTitle.value = sheet.title
    viewerFormat.value = sheet.file_format
    viewerBlob.value = blob
  } catch {
    notify.errorKey('sidebar.resource.learningSheetOpenFailed')
  } finally {
    openingId.value = ''
  }
}

async function downloadSheet(sheet: LibraryLearningSheet): Promise<void> {
  const result = await downloadLibraryLearningSheet(sheet)
  if (result === 'failed') {
    notify.errorKey('sidebar.resource.learningSheetDownloadFailed')
  }
}

async function deleteSheet(sheet: LibraryLearningSheet): Promise<void> {
  try {
    await ElMessageBox.confirm(
      t('sidebar.resource.learningSheetDeleteConfirm'),
      t('sidebar.resource.learningSheetDeleteTitle'),
      {
        confirmButtonText: t('common.ok'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  const ok = await deleteLibraryLearningSheet(sheet.id)
  if (!ok) {
    notify.errorKey('sidebar.resource.learningSheetDeleteFailed')
    return
  }
  emit('deleted', sheet.id)
  notify.successKey('sidebar.resource.learningSheetDeleted')
}

function onSheetCommand(sheet: LibraryLearningSheet, command: string): void {
  if (command === 'download') {
    void downloadSheet(sheet)
    return
  }
  if (command === 'delete') {
    void deleteSheet(sheet)
  }
}

onBeforeUnmount(() => {
  closeViewer()
})
</script>

<template>
  <section
    class="sheet-pane"
    :class="{ 'sheet-pane--flush': !showHeading, 'is-list': isListView }"
  >
    <h2
      v-if="showHeading"
      class="sheet-pane-title"
    >
      <I18nText k="sidebar.resource.diagramLearningSheet" />
    </h2>
    <p
      v-if="props.loading && visibleSheets.length === 0"
      class="sheet-pane-empty"
    >
      <I18nText k="common.loading" />
    </p>
    <p
      v-if="props.loadFailed"
      class="sheet-pane-empty"
    >
      <I18nText k="sidebar.resource.learningSheetLoadFailed" />
    </p>
    <p
      v-else-if="!props.loading && visibleSheets.length === 0"
      class="sheet-pane-empty"
    >
      <I18nText
        v-if="props.searchQuery.trim()"
        k="sidebar.resource.searchEmpty"
      /><I18nText
        v-else
        k="sidebar.resource.learningSheetEmpty"
      />
    </p>
    <div
      v-else-if="visibleSheets.length > 0"
      class="sheet-pane-list"
    >
      <MyLibraryListHeader v-if="isListView" />
      <MyLibraryResourceCard
        v-for="sheet in windowedSheets"
        :key="sheet.id"
        kind="learning_sheet"
        :title="sheet.title"
        :updated-at="Date.parse(sheet.updated_at) || Date.parse(sheet.created_at) || 0"
        :meta="itemMeta(sheet)"
        members=""
        icon-class="is-learning_sheet"
        icon-label=""
        :can-manage="true"
        :pinned="false"
        sheet-actions
        @open="openSheet(sheet)"
        @command="(command: string) => onSheetCommand(sheet, command)"
      />
      <MyLibraryScrollSentinel
        v-if="sheetsHaveMore"
        :stamp="windowedSheets.length"
        @visible="revealSheets"
      />
    </div>
    <LibraryLearningSheetViewer
      v-if="viewerBlob"
      :title="viewerTitle"
      :format="viewerFormat"
      :blob="viewerBlob"
      @close="closeViewer"
      @failed="onViewerFailed"
    />
  </section>
</template>

<style scoped>
.sheet-pane {
  margin-top: 28px;
}

.sheet-pane--flush {
  margin-top: 20px;
}

.sheet-pane-title {
  margin: 0 0 12px;
  color: #111827;
  font-size: 15px;
  font-weight: 600;
}

.sheet-pane-empty {
  margin: 18px 0 0;
  color: #a8a29e;
  font-size: 13px;
}

.sheet-pane-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 14px;
}

.sheet-pane.is-list .sheet-pane-list {
  grid-template-columns: minmax(0, 1fr);
  gap: 0;
}
</style>

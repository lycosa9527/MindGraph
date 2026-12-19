<script setup lang="ts">
/**
 * Learning-sheet files saved from canvas export, shown under 图示学习单.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import { ElMessageBox } from 'element-plus'

import LibraryLearningSheetViewer from '@/components/library/LibraryLearningSheetViewer.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import { useLanguage, useNotifications } from '@/composables'
import { matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import {
  type LibraryLearningSheet,
  deleteLibraryLearningSheet,
  downloadLibraryLearningSheet,
  fetchLibraryLearningSheetBlob,
  listLibraryLearningSheets,
} from '@/utils/libraryLearningSheets'

const props = withDefaults(
  defineProps<{
    searchQuery?: string
    showHeading?: boolean
  }>(),
  { searchQuery: '', showHeading: false }
)

const { t } = useLanguage()
const notify = useNotifications()
const sheets = ref<LibraryLearningSheet[]>([])
const loading = ref(false)
const loadFailed = ref(false)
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
  const time = formatStamp(sheet.updated_at)
  const label = kindLabel()
  return time ? `${label} | ${time}` : label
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
  sheets.value.filter((sheet) => matchesSearchQuery(haystack(sheet), props.searchQuery))
)

async function loadSheets(): Promise<void> {
  loading.value = true
  loadFailed.value = false
  try {
    sheets.value = await listLibraryLearningSheets()
  } catch {
    sheets.value = []
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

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
  const ok = await downloadLibraryLearningSheet(sheet)
  if (!ok) {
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
  sheets.value = sheets.value.filter((item) => item.id !== sheet.id)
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

onMounted(() => {
  void loadSheets()
})

onBeforeUnmount(() => {
  closeViewer()
})

defineExpose({ reload: loadSheets })
</script>

<template>
  <section
    class="sheet-pane"
    :class="{ 'sheet-pane--flush': !showHeading }"
  >
    <h2
      v-if="showHeading"
      class="sheet-pane-title"
    >
      <I18nText k="sidebar.resource.diagramLearningSheet" />
    </h2>
    <p
      v-if="loading"
      class="sheet-pane-empty"
    >
      <I18nText k="common.loading" />
    </p>
    <p
      v-else-if="loadFailed"
      class="sheet-pane-empty"
    >
      <I18nText k="sidebar.resource.learningSheetLoadFailed" />
    </p>
    <p
      v-else-if="visibleSheets.length === 0"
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
      v-else
      class="sheet-pane-list"
    >
      <MyLibraryResourceCard
        v-for="sheet in visibleSheets"
        :key="sheet.id"
        kind="learning_sheet"
        :title="sheet.title"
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
</style>

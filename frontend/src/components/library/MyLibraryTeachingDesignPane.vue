<script setup lang="ts">
/**
 * Teaching-design Word files archived from MindMate, shown under 教学设计.
 */
import { computed, onBeforeUnmount, ref } from 'vue'

import { ElMessageBox } from 'element-plus'

import LibraryTeachingDesignViewer from '@/components/library/LibraryTeachingDesignViewer.vue'
import MyLibraryListHeader from '@/components/library/MyLibraryListHeader.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import MyLibraryScrollSentinel from '@/components/library/MyLibraryScrollSentinel.vue'
import { useLanguage, useNotifications } from '@/composables'
import { matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useLibraryVisibleWindow } from '@/composables/sidebar/useLibraryVisibleWindow'
import { useMyLibraryListView } from '@/composables/sidebar/useMyLibraryViewMode'
import {
  type LibraryTeachingDesign,
  deleteLibraryTeachingDesign,
  downloadLibraryTeachingDesign,
  fetchLibraryTeachingDesignBlob,
  renameLibraryTeachingDesign,
} from '@/utils/libraryTeachingDesigns'

const props = withDefaults(
  defineProps<{
    searchQuery?: string
    designs?: LibraryTeachingDesign[]
    loading?: boolean
    loadFailed?: boolean
  }>(),
  { searchQuery: '', designs: () => [], loading: false, loadFailed: false }
)

const emit = defineEmits<{
  deleted: [designId: string]
  renamed: [design: LibraryTeachingDesign]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const isListView = useMyLibraryListView()
const openingId = ref('')
const exporting = ref(false)
const viewerTitle = ref('')
const viewerBlob = ref<Blob | null>(null)
const viewerDesign = ref<LibraryTeachingDesign | null>(null)

function formatStamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  const pad = (value: number): string => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function itemMeta(design: LibraryTeachingDesign): string {
  const source = t('sidebar.resource.teachingDesign')
  const time = formatStamp(design.updated_at || design.created_at)
  return time ? `${source} | ${time}` : source
}

function haystack(design: LibraryTeachingDesign): string {
  return [design.title, design.filename, t('sidebar.resource.teachingDesign')].join(' ')
}

function closeViewer(): void {
  viewerTitle.value = ''
  viewerBlob.value = null
  viewerDesign.value = null
}

function onViewerFailed(): void {
  closeViewer()
  notify.errorKey('sidebar.resource.teachingDesignOpenFailed')
}

const visibleDesigns = computed(() =>
  props.designs.filter((design) => matchesSearchQuery(haystack(design), props.searchQuery))
)
const {
  visibleItems: windowedDesigns,
  hasMoreVisible: designsHaveMore,
  revealMore: revealDesigns,
} = useLibraryVisibleWindow(
  () => visibleDesigns.value,
  () => props.searchQuery
)

async function openDesign(design: LibraryTeachingDesign): Promise<void> {
  if (openingId.value) {
    return
  }
  openingId.value = design.id
  try {
    const blob = await fetchLibraryTeachingDesignBlob(design.id)
    if (!blob) {
      notify.errorKey('sidebar.resource.teachingDesignOpenFailed')
      return
    }
    closeViewer()
    viewerTitle.value = design.title
    viewerBlob.value = blob
    viewerDesign.value = design
  } catch {
    notify.errorKey('sidebar.resource.teachingDesignOpenFailed')
  } finally {
    openingId.value = ''
  }
}

async function downloadDesign(design: LibraryTeachingDesign): Promise<void> {
  if (exporting.value) {
    return
  }
  exporting.value = true
  try {
    const result = await downloadLibraryTeachingDesign(design)
    if (result === 'failed') {
      notify.errorKey('sidebar.resource.teachingDesignDownloadFailed')
    }
  } finally {
    exporting.value = false
  }
}

function exportOpenDesign(): void {
  if (viewerDesign.value) {
    void downloadDesign(viewerDesign.value)
  }
}

async function renameDesign(design: LibraryTeachingDesign): Promise<void> {
  const name = await promptLibraryName(
    t,
    t('sidebar.resource.teachingDesignRenameTitle'),
    t('sidebar.resource.teachingDesignRenamePrompt'),
    design.title
  )
  if (!name || name === design.title.trim()) {
    return
  }
  const ok = await renameLibraryTeachingDesign(design.id, name)
  if (!ok) {
    notify.errorKey('sidebar.resource.teachingDesignRenameFailed')
    return
  }
  emit('renamed', { ...design, title: name, updated_at: new Date().toISOString() })
}

async function deleteDesign(design: LibraryTeachingDesign): Promise<void> {
  try {
    await ElMessageBox.confirm(
      t('sidebar.resource.teachingDesignDeleteConfirm'),
      t('sidebar.resource.teachingDesignDeleteTitle'),
      {
        confirmButtonText: t('common.ok'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  const ok = await deleteLibraryTeachingDesign(design.id)
  if (!ok) {
    notify.errorKey('sidebar.resource.teachingDesignDeleteFailed')
    return
  }
  emit('deleted', design.id)
  notify.successKey('sidebar.resource.teachingDesignDeleted')
}

function onDesignCommand(design: LibraryTeachingDesign, command: string): void {
  if (command === 'download') {
    void downloadDesign(design)
    return
  }
  if (command === 'rename') {
    void renameDesign(design)
    return
  }
  if (command === 'delete') {
    void deleteDesign(design)
  }
}

onBeforeUnmount(() => {
  closeViewer()
})
</script>

<template>
  <section
    class="design-pane"
    :class="{ 'is-list': isListView }"
  >
    <p
      v-if="props.loading && visibleDesigns.length === 0"
      class="design-pane-empty"
    >
      <I18nText k="common.loading" />
    </p>
    <p
      v-if="props.loadFailed"
      class="design-pane-empty"
    >
      <I18nText k="sidebar.resource.teachingDesignLoadFailed" />
    </p>
    <p
      v-else-if="!props.loading && visibleDesigns.length === 0"
      class="design-pane-empty"
    >
      <I18nText
        v-if="props.searchQuery.trim()"
        k="sidebar.resource.searchEmpty"
      /><I18nText
        v-else
        k="sidebar.resource.teachingDesignEmpty"
      />
    </p>
    <div
      v-else-if="visibleDesigns.length > 0"
      class="design-pane-list"
    >
      <MyLibraryListHeader v-if="isListView" />
      <MyLibraryResourceCard
        v-for="design in windowedDesigns"
        :key="design.id"
        kind="teaching_design"
        :title="design.title"
        :updated-at="Date.parse(design.updated_at) || Date.parse(design.created_at) || 0"
        :meta="itemMeta(design)"
        members=""
        icon-class="is-teaching_design"
        icon-label=""
        :can-manage="true"
        :pinned="false"
        design-actions
        @open="openDesign(design)"
        @command="(command: string) => onDesignCommand(design, command)"
      />
      <MyLibraryScrollSentinel
        v-if="designsHaveMore"
        :stamp="windowedDesigns.length"
        @visible="revealDesigns"
      />
    </div>
    <LibraryTeachingDesignViewer
      v-if="viewerBlob"
      :title="viewerTitle"
      :blob="viewerBlob"
      :exporting="exporting"
      @close="closeViewer"
      @failed="onViewerFailed"
      @export-word="exportOpenDesign"
    />
  </section>
</template>

<style scoped>
.design-pane {
  margin-top: 20px;
}

.design-pane-empty {
  margin: 18px 0 0;
  color: #a8a29e;
  font-size: 13px;
}

.design-pane-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 14px;
}

.design-pane.is-list .design-pane-list {
  grid-template-columns: minmax(0, 1fr);
  gap: 0;
}
</style>

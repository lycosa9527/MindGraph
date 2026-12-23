<script setup lang="ts">
/**
 * AI course resources uploaded as a WorkBuddy zip or a single HTML file.
 */
import { computed, ref } from 'vue'

import { ElMessageBox } from 'element-plus'

import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import MyLibraryScrollSentinel from '@/components/library/MyLibraryScrollSentinel.vue'
import { useLanguage, useNotifications } from '@/composables'
import { matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useLibraryVisibleWindow } from '@/composables/sidebar/useLibraryVisibleWindow'
import { useMyLibraryListView } from '@/composables/sidebar/useMyLibraryViewMode'
import {
  type LibraryCourseResource,
  copyLibraryCourseResourceLink,
  deleteLibraryCourseResource,
  openLibraryCourseResource,
  renameLibraryCourseResource,
  replaceLibraryCourseResource,
  saveLibraryCourseResource,
} from '@/utils/libraryCourseResources'

const props = withDefaults(
  defineProps<{
    searchQuery?: string
    courses?: LibraryCourseResource[]
    loading?: boolean
    loadFailed?: boolean
  }>(),
  { searchQuery: '', courses: () => [], loading: false, loadFailed: false }
)

const emit = defineEmits<{
  saved: [row: LibraryCourseResource]
  deleted: [resourceId: string]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const isListView = useMyLibraryListView()
const uploadInput = ref<HTMLInputElement | null>(null)
const replaceInput = ref<HTMLInputElement | null>(null)
const replaceId = ref('')
const uploading = ref(false)

function formatStamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return ''
  }
  const pad = (value: number): string => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function kindLabel(): string {
  return t('sidebar.resource.courseResource')
}

function itemMeta(row: LibraryCourseResource): string {
  const time = formatStamp(row.updated_at)
  return time ? `${kindLabel()} | ${time}` : kindLabel()
}

function haystack(row: LibraryCourseResource): string {
  return [row.title, row.filename, kindLabel()].join(' ')
}

const visibleCourses = computed(() =>
  props.courses.filter((row) => matchesSearchQuery(haystack(row), props.searchQuery))
)
const {
  visibleItems: windowedCourses,
  hasMoreVisible: coursesHaveMore,
  revealMore: revealCourses,
} = useLibraryVisibleWindow(
  () => visibleCourses.value,
  () => props.searchQuery
)

function pickUpload(): void {
  uploadInput.value?.click()
}

function pickReplace(resourceId: string): void {
  replaceId.value = resourceId
  replaceInput.value?.click()
}

async function onUploadPicked(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || uploading.value) {
    return
  }
  uploading.value = true
  try {
    const saved = await saveLibraryCourseResource({ file })
    if (!saved) {
      notify.errorKey('sidebar.resource.courseResourceUploadFailed')
      return
    }
    emit('saved', saved)
    notify.successKey('sidebar.resource.courseResourceUploaded')
  } finally {
    uploading.value = false
  }
}

async function onReplacePicked(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  const resourceId = replaceId.value
  input.value = ''
  replaceId.value = ''
  if (!file || !resourceId) {
    return
  }
  const saved = await replaceLibraryCourseResource(resourceId, file)
  if (!saved) {
    notify.errorKey('sidebar.resource.courseResourceReplaceFailed')
    return
  }
  emit('saved', saved)
  notify.successKey('sidebar.resource.courseResourceReplaced')
}

async function copyLink(row: LibraryCourseResource): Promise<void> {
  const ok = await copyLibraryCourseResourceLink(row.share_path)
  if (!ok) {
    notify.errorKey('sidebar.resource.courseResourceCopyFailed')
    return
  }
  notify.successKey('sidebar.resource.courseResourceCopied')
}

async function renameCourse(row: LibraryCourseResource): Promise<void> {
  const title = await promptLibraryName(
    t,
    t('sidebar.resource.courseResourceRenameTitle'),
    t('sidebar.resource.courseResourceRenamePrompt'),
    row.title
  )
  if (!title) {
    return
  }
  const saved = await renameLibraryCourseResource(row.id, title)
  if (!saved) {
    notify.errorKey('sidebar.resource.courseResourceRenameFailed')
    return
  }
  emit('saved', saved)
}

async function deleteCourse(row: LibraryCourseResource): Promise<void> {
  try {
    await ElMessageBox.confirm(
      t('sidebar.resource.courseResourceDeleteConfirm'),
      t('sidebar.resource.courseResourceDeleteTitle'),
      {
        confirmButtonText: t('common.ok'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  const ok = await deleteLibraryCourseResource(row.id)
  if (!ok) {
    notify.errorKey('sidebar.resource.courseResourceDeleteFailed')
    return
  }
  emit('deleted', row.id)
  notify.successKey('sidebar.resource.courseResourceDeleted')
}

function onCourseCommand(row: LibraryCourseResource, command: string): void {
  if (command === 'copy-link') {
    void copyLink(row)
    return
  }
  if (command === 'rename') {
    void renameCourse(row)
    return
  }
  if (command === 'replace') {
    pickReplace(row.id)
    return
  }
  if (command === 'delete') {
    void deleteCourse(row)
  }
}
</script>

<template>
  <section
    class="course-pane"
    :class="{ 'is-list': isListView }"
  >
    <div class="course-pane-toolbar">
      <button
        type="button"
        class="course-pane-upload"
        :disabled="uploading"
        @click="pickUpload"
      >
        <I18nText k="sidebar.resource.courseResourceUpload" />
      </button>
      <input
        ref="uploadInput"
        class="course-pane-file"
        type="file"
        accept=".zip,.html,.htm,application/zip,text/html"
        @change="onUploadPicked"
      />
      <input
        ref="replaceInput"
        class="course-pane-file"
        type="file"
        accept=".zip,.html,.htm,application/zip,text/html"
        @change="onReplacePicked"
      />
    </div>
    <p
      v-if="props.loading && visibleCourses.length === 0"
      class="course-pane-empty"
    >
      <I18nText k="common.loading" />
    </p>
    <p
      v-if="props.loadFailed"
      class="course-pane-empty"
    >
      <I18nText k="sidebar.resource.courseResourceLoadFailed" />
    </p>
    <p
      v-else-if="!props.loading && visibleCourses.length === 0"
      class="course-pane-empty"
    >
      <I18nText
        v-if="props.searchQuery.trim()"
        k="sidebar.resource.searchEmpty"
      /><I18nText
        v-else
        k="sidebar.resource.courseResourceEmpty"
      />
    </p>
    <div
      v-else-if="visibleCourses.length > 0"
      class="course-pane-list"
    >
      <MyLibraryResourceCard
        v-for="row in windowedCourses"
        :key="row.id"
        kind="course_resource"
        :title="row.title"
        :meta="itemMeta(row)"
        members=""
        icon-class="is-course_resource"
        icon-label=""
        :can-manage="true"
        :pinned="false"
        course-actions
        @open="openLibraryCourseResource(row.share_path)"
        @command="(command: string) => onCourseCommand(row, command)"
      />
      <MyLibraryScrollSentinel
        v-if="coursesHaveMore"
        :stamp="windowedCourses.length"
        @visible="revealCourses"
      />
    </div>
  </section>
</template>

<style scoped>
.course-pane {
  margin-top: 8px;
}

.course-pane-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 16px;
}

.course-pane-upload {
  border: 1px solid #dbe3ee;
  background: #fff;
  color: #1d4ed8;
  border-radius: 10px;
  padding: 8px 14px;
  font-size: 13px;
  cursor: pointer;
}

.course-pane-upload:disabled {
  opacity: 0.6;
  cursor: default;
}

.course-pane-file {
  display: none;
}

.course-pane-empty {
  margin: 18px 0 0;
  color: #a8a29e;
  font-size: 13px;
}

.course-pane-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 14px;
}

.course-pane.is-list .course-pane-list {
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}
</style>

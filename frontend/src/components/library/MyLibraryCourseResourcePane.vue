<script setup lang="ts">
/**
 * Interactive pages uploaded as a zip, a folder package, or a single HTML file.
 */
import { computed, ref } from 'vue'

import { ElDropdown, ElDropdownItem, ElDropdownMenu, ElMessageBox } from 'element-plus'

import MyLibraryCourseShareDialog from '@/components/library/MyLibraryCourseShareDialog.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import MyLibraryScrollSentinel from '@/components/library/MyLibraryScrollSentinel.vue'
import { useLanguage, useNotifications } from '@/composables'
import { matchesSearchQuery } from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useLibraryVisibleWindow } from '@/composables/sidebar/useLibraryVisibleWindow'
import { useMyLibraryListView } from '@/composables/sidebar/useMyLibraryViewMode'
import { coursePackEntriesFromDrop } from '@/utils/courseResourceDrop'
import { CourseFolderPackError, coursePackEntriesFromFiles } from '@/utils/courseResourceFolderPack'
import {
  type LibraryCourseResource,
  deleteLibraryCourseResource,
  openLibraryCourseResource,
  renameLibraryCourseResource,
  replaceLibraryCourseUpload,
  saveLibraryCourseUpload,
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
const folderInput = ref<HTMLInputElement | null>(null)
const replaceInput = ref<HTMLInputElement | null>(null)
const replaceFolderInput = ref<HTMLInputElement | null>(null)
const replaceId = ref('')
const uploading = ref(false)
const shareOpen = ref(false)
const shareCourse = ref<LibraryCourseResource | null>(null)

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

function pickFolderUpload(): void {
  folderInput.value?.click()
}

function onUploadCommand(command: string): void {
  if (command === 'folder') {
    pickFolderUpload()
    return
  }
  pickUpload()
}

function pickReplace(resourceId: string): void {
  replaceId.value = resourceId
  replaceInput.value?.click()
}

function pickReplaceFolder(resourceId: string): void {
  replaceId.value = resourceId
  replaceFolderInput.value?.click()
}

async function uploadEntries(
  entries: ReturnType<typeof coursePackEntriesFromFiles>
): Promise<void> {
  if (entries.length === 0 || uploading.value) {
    return
  }
  uploading.value = true
  try {
    const saved = await saveLibraryCourseUpload(entries)
    if (!saved) {
      notify.errorKey('sidebar.resource.courseResourceUploadFailed')
      return
    }
    emit('saved', saved)
    notify.successKey('sidebar.resource.courseResourceUploaded')
  } catch (error) {
    if (error instanceof CourseFolderPackError) {
      notify.errorKey('sidebar.resource.courseResourceFolderInvalid')
      return
    }
    notify.errorKey('sidebar.resource.courseResourceUploadFailed')
  } finally {
    uploading.value = false
  }
}

async function onUploadPicked(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  await uploadEntries(coursePackEntriesFromFiles(files))
}

async function onFolderPicked(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  await uploadEntries(coursePackEntriesFromFiles(files))
}

async function onDrop(event: DragEvent): Promise<void> {
  event.preventDefault()
  const entries = await coursePackEntriesFromDrop(event)
  await uploadEntries(entries)
}

async function replaceEntries(
  resourceId: string,
  entries: ReturnType<typeof coursePackEntriesFromFiles>
): Promise<void> {
  if (entries.length === 0 || !resourceId) {
    return
  }
  try {
    const saved = await replaceLibraryCourseUpload(resourceId, entries)
    if (!saved) {
      notify.errorKey('sidebar.resource.courseResourceReplaceFailed')
      return
    }
    emit('saved', saved)
    notify.successKey('sidebar.resource.courseResourceReplaced')
  } catch (error) {
    if (error instanceof CourseFolderPackError) {
      notify.errorKey('sidebar.resource.courseResourceFolderInvalid')
      return
    }
    notify.errorKey('sidebar.resource.courseResourceReplaceFailed')
  }
}

async function onReplacePicked(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  const resourceId = replaceId.value
  input.value = ''
  replaceId.value = ''
  await replaceEntries(resourceId, coursePackEntriesFromFiles(files))
}

async function onReplaceFolderPicked(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  const resourceId = replaceId.value
  input.value = ''
  replaceId.value = ''
  await replaceEntries(resourceId, coursePackEntriesFromFiles(files))
}

function openShareDialog(row: LibraryCourseResource): void {
  shareCourse.value = row
  shareOpen.value = true
}

function onShareSaved(row: LibraryCourseResource): void {
  shareCourse.value = row
  emit('saved', row)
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
    openShareDialog(row)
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
  if (command === 'replace-folder') {
    pickReplaceFolder(row.id)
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
    @dragover.prevent
    @drop.prevent="onDrop"
  >
    <div class="course-pane-toolbar">
      <ElDropdown
        trigger="click"
        placement="bottom-end"
        popper-class="user-dropdown-popper"
        :disabled="uploading"
        @command="onUploadCommand"
      >
        <button
          type="button"
          class="course-pane-upload"
          :disabled="uploading"
        >
          <I18nText k="sidebar.resource.courseResourceUpload" />
        </button>
        <template #dropdown>
          <ElDropdownMenu>
            <ElDropdownItem command="file">
              <I18nText k="sidebar.resource.courseResourcePickFile" />
            </ElDropdownItem>
            <ElDropdownItem command="folder">
              <I18nText k="sidebar.resource.courseResourcePickFolder" />
            </ElDropdownItem>
          </ElDropdownMenu>
        </template>
      </ElDropdown>
      <input
        ref="uploadInput"
        class="course-pane-file"
        type="file"
        accept=".zip,.html,.htm,application/zip,text/html"
        @change="onUploadPicked"
      />
      <input
        ref="folderInput"
        class="course-pane-file"
        type="file"
        webkitdirectory
        multiple
        @change="onFolderPicked"
      />
      <input
        ref="replaceInput"
        class="course-pane-file"
        type="file"
        accept=".zip,.html,.htm,application/zip,text/html"
        @change="onReplacePicked"
      />
      <input
        ref="replaceFolderInput"
        class="course-pane-file"
        type="file"
        webkitdirectory
        multiple
        @change="onReplaceFolderPicked"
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
    <MyLibraryCourseShareDialog
      v-model="shareOpen"
      :course="shareCourse"
      @saved="onShareSaved"
    />
  </section>
</template>

<style scoped>
.course-pane {
  margin-top: 8px;
}

.course-pane-toolbar {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-bottom: 16px;
}

.course-pane-upload {
  border: 1px solid #e7e5e4;
  background: #fff;
  color: #44403c;
  border-radius: 10px;
  padding: 8px 14px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}

.course-pane-upload:hover:not(:disabled) {
  background: #f5f5f4;
  color: #1c1917;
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
